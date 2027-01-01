"""Shared helpers for the customer-facing site: identity, cart, pricing."""
import io
import secrets
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

import qrcode
from qrcode.image.svg import SvgPathImage

from django.core import signing
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone

from .models import Branch, BranchTable, CustomerState, MenuItem, Order, Stock


def qr_svg(data):
    """QR code for `data` as an SVG string with its own white backing,
    so it stays scannable in dark mode and when printed."""
    qr = qrcode.QRCode(border=2, box_size=8)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(image_factory=SvgPathImage)
    buf = io.BytesIO()
    img.save(buf)
    svg = buf.getvalue().decode()
    i = svg.index('<svg')
    j = svg.index('>', i)
    return (svg[:j] + ' shape-rendering="crispEdges">'
            '<rect width="100%" height="100%" fill="#ffffff"/>' + svg[j + 1:])


def payment_methods_for(branch):
    """Enabled payment methods for a branch: branch-specific rows first,
    then global rows (branch=NULL) whose name isn't already covered."""
    from .models import PaymentMethod
    rows = list(PaymentMethod.objects.filter(enabled=True).order_by('sort', 'id'))
    own = [m for m in rows if branch is not None and m.branch_id == branch.id]
    names = {m.name.lower() for m in own}
    glob = [m for m in rows if m.branch_id is None and m.name.lower() not in names]
    return own + glob


def slsh_rounded(usd_cents, usd_to_slsh):
    """SLSH amount rounded to the nearest 1000; a remainder of 500 or
    more rounds up (106,981 → 107,000 / 106,481 → 106,000)."""
    val = Decimal(usd_cents) / 100 * Decimal(usd_to_slsh)
    base = int(val // 1000)
    if val - base * 1000 >= 500:
        base += 1
    return Decimal(base * 1000)


def ussd_code(template, merchant, usd_cents, currency, usd_to_slsh):
    """Build a USSD string like *883*517777*11*50# — '*' is the decimal
    separator for USD; SLSH amounts are rounded to whole thousands."""
    if currency == 'SLSH':
        amount = str(int(slsh_rounded(usd_cents, usd_to_slsh)))
    else:
        amount = f'{Decimal(usd_cents) / 100:.2f}'.replace('.', '*')
    return template.replace('{merchant}', str(merchant)).replace('{amount}', amount)

# Non-size option surcharges in cents. Size variants are NOT here — they
# come from MenuItemSize rows, so the S/M/L selector only appears on items
# that actually have sizes configured.
MILKS = {'Whole': 0, 'Oat': 400, 'Almond': 400}
OPTIONS = {
    'milk': {'Milk': MILKS},
    'shot': {'Shot': {'Single': 0, 'Double': 400}},
    'warm': {'Serve': {'Warmed': 0, 'Room temp': 0}},
}

SESSION_BRANCH = '9one-branch'
SESSION_CART = '9one-cart'
SESSION_CUSTOMER = '9one-customer'
SESSION_TABLE = '9one-table'
SESSION_TABLE_AT = '9one-table-at'
TABLE_SESSION_TTL = 4 * 3600          # table link dies 4h after scanning
TABLE_QR_SALT = '9one-table-qr'
TABLE_QR_MAX_AGE = 365 * 24 * 3600    # printed QR codes live ~1 year


def _extras(item):
    """{group: {value: surcharge cents}} for an item.

    The 'Size' group is built from the item's MenuItemSize rows (absolute
    prices expressed as a surcharge over `item.price`); every other group
    comes from the static OPTIONS map keyed by `item.opt`.
    """
    groups = {}
    if item.has_sizes:
        groups['Size'] = {s.label: s.price - item.price for s in item.sizes.all()}
    for group, values in (OPTIONS.get(item.opt) or {}).items():
        if group == 'Size':
            continue
        groups[group] = dict(values)
    return groups


def option_groups(item):
    """[{name, choices: [{value, extra, selected}]}] with server-side defaults."""
    out = []
    for group, values in _extras(item).items():
        if group == 'Size':
            default = 'M' if 'M' in values else ('Medium' if 'Medium' in values
                                                 else next(iter(values)))
        else:
            default = next(iter(values))
        out.append({
            'name': group,
            'choices': [{'value': v, 'extra': e, 'selected': v == default}
                        for v, e in values.items()],
        })
    return out


def choice_from(groups):
    """Flatten rendered option groups into a {group: value} choice dict."""
    return {g['name']: next(c['value'] for c in g['choices'] if c['selected'])
            for g in groups}


def unit_price(item, choice):
    groups = _extras(item)
    extra = sum(groups.get(group, {}).get(value, 0)
                for group, value in (choice or {}).items())
    return item.price + extra


def default_choice(item, milk='Whole'):
    choice = {}
    for group, values in _extras(item).items():
        if group == 'Size':
            choice[group] = ('M' if 'M' in values else
                             'Medium' if 'Medium' in values else next(iter(values)))
        else:
            choice[group] = next(iter(values))
    if 'Milk' in choice:
        choice['Milk'] = milk if milk in MILKS else 'Whole'
    return choice


def describe(choice):
    return ', '.join((choice or {}).values())


def visible_branches():
    return Branch.objects.filter(hidden=False)


def current_branch(request):
    """The customer's selected branch, or the first visible one."""
    qs = visible_branches()
    bid = request.session.get(SESSION_BRANCH)
    b = qs.filter(pk=bid).first() if bid else None
    return b or qs.first()


def set_branch(request, branch_id):
    if visible_branches().filter(pk=branch_id).exists():
        request.session[SESSION_BRANCH] = branch_id
        # A table belongs to one branch; drop it if the branch changed.
        t = current_table(request)
        if t is not None and str(t.branch_id) != str(branch_id):
            _clear_table(request)
        request.session.modified = True
        return True
    return False


def _clear_table(request):
    request.session.pop(SESSION_TABLE, None)
    request.session.pop(SESSION_TABLE_AT, None)


def current_table(request):
    """The dine-in table the customer scanned in with, if still valid."""
    tid = request.session.get(SESSION_TABLE)
    ts = request.session.get(SESSION_TABLE_AT)
    if not tid or not ts:
        return None
    if timezone.now().timestamp() - float(ts) > TABLE_SESSION_TTL:
        _clear_table(request)
        request.session.modified = True
        return None
    return BranchTable.objects.select_related('branch').filter(pk=tid).first()


def set_table(request, table_id):
    """Attach a scanned table to the session and switch to its branch."""
    t = BranchTable.objects.select_related('branch').filter(pk=table_id).first()
    if t is None:
        return False
    request.session[SESSION_TABLE] = t.id
    request.session[SESSION_TABLE_AT] = timezone.now().timestamp()
    request.session.modified = True
    return set_branch(request, t.branch_id)


def pay_key(number):
    """Signature printed in a receipt's payment QR, so that order numbers
    alone (which are sequential) don't open other people's orders."""
    return signing.Signer(salt='9one-pay').signature(str(number))


def table_token(table):
    """Signed, unforgeable token embedded in the table's printed QR code."""
    return signing.dumps({'t': table.id}, salt=TABLE_QR_SALT)


def table_id_from_token(token):
    """Table id from a QR token, or None if invalid/expired."""
    try:
        return signing.loads(token, salt=TABLE_QR_SALT,
                             max_age=TABLE_QR_MAX_AGE).get('t')
    except (signing.BadSignature, AttributeError):
        return None


def get_customer(request):
    """Guest identity persisted via a session token + CustomerState row."""
    token = request.session.get(SESSION_CUSTOMER)
    if not token:
        token = secrets.token_hex(16)
        request.session[SESSION_CUSTOMER] = token
        request.session.modified = True
    cust, _ = CustomerState.objects.get_or_create(token=token)
    return cust


def get_cart(request):
    return request.session.get(SESSION_CART) or []


def save_cart(request, cart):
    request.session[SESSION_CART] = cart
    request.session.modified = True


def sold_out_slugs(branch):
    if branch is None:
        return set()
    return set(Stock.objects.filter(branch=branch, sold_out=True)
               .values_list('item__slug', flat=True))


def cart_lines(request, branch=None, entries=None):
    """Cart lines enriched with menu item data for display/checkout.
    `entries` overrides the session cart (used for staff drafts and for the
    lines of an existing order). Order lines carry the `unit` price and
    `name` they were sold at, which win over today's menu."""
    items = {i.slug: i for i in MenuItem.objects.prefetch_related('sizes')}
    sold_out = sold_out_slugs(branch)
    lines = []
    for entry in (get_cart(request) if entries is None else entries):
        item = items.get(entry.get('id'))
        sold = 'unit' in entry          # already part of a placed order
        if not sold and (item is None or not item.is_available):
            continue
        choice = entry.get('choice') or {}
        qty = max(1, min(50 if sold else 20, int(entry.get('qty') or 1)))
        unit = entry['unit'] if sold else unit_price(item, choice)
        name = entry.get('name') or (item.name if item else 'Removed item')
        lines.append({
            'id': entry.get('id'), 'name': name,
            'cat': item.category if item else '',
            'kind': item.kind if item else '',
            'art': item.art if item else '', 'color': item.color if item else '',
            'image': item.image if item else None,
            'choice': choice, 'choice_text': describe(choice),
            'qty': qty, 'unit': unit, 'total': unit * qty,
            'sold_out': entry.get('id') in sold_out,
        })
    return lines


def snapshot(lines):
    """What gets stored on an Order: prices are frozen at the time of sale."""
    return [{'id': l['id'], 'choice': l['choice'], 'qty': l['qty'],
             'unit': l['unit'], 'name': l['name']} for l in lines]


def taxes_for(branch, base):
    """([{name, percent, amount}], total tax) on `base` cents."""
    taxes, tax = [], 0
    if branch is not None:
        for tx in branch.taxes.all():
            amt = int((Decimal(base) * tx.percent / 100)
                      .quantize(Decimal('1'), rounding=ROUND_HALF_UP))
            taxes.append({'name': tx.name, 'percent': float(tx.percent),
                          'amount': amt})
            tax += amt
    return taxes, tax


def cart_totals(request, branch=None, entries=None):
    lines = cart_lines(request, branch, entries)
    subtotal = sum(l['total'] for l in lines)
    taxes, tax = taxes_for(branch, subtotal)
    return {'lines': lines, 'subtotal': subtotal, 'tax': tax, 'taxes': taxes,
            'total': subtotal + tax}


def prune_cart(request):
    """Drop cart entries whose item has left the menu, so line numbers in the
    drawer always match the stored cart. Returns True if anything went."""
    cart = get_cart(request)
    if not cart:
        return False
    live = set(MenuItem.objects.filter(is_available=True)
               .values_list('slug', flat=True))
    kept = [e for e in cart if e.get('id') in live]
    if len(kept) == len(cart):
        return False
    save_cart(request, kept)
    return True


def create_order(**fields):
    """Create an Order with the next number, retrying if two tills collide."""
    for attempt in range(5):
        number = (Order.objects.aggregate(m=Max('number'))['m'] or 1000) + 1
        try:
            with transaction.atomic():
                return Order.objects.create(number=number, **fields)
        except IntegrityError:
            if attempt == 4:
                raise


def settle(order):
    """Mark an order paid, once. Cancelled orders can't be paid."""
    return bool(Order.objects.filter(pk=order.pk, paid=False)
                .exclude(status=Order.STATUS_CANCELLED).update(paid=True))


def add_to_cart(request, item_slug, choice, qty=1, branch=None):
    """Merge into the session cart. Returns False if sold out/missing."""
    item = MenuItem.objects.filter(slug=item_slug, is_available=True).first()
    if item is None or item.slug in sold_out_slugs(branch):
        return False
    # Fill any missing option groups with defaults (quick-add sends partials).
    cust = get_customer(request)
    milk = (cust.profile or {}).get('milk') or 'Whole'
    merged = default_choice(item, milk)
    allowed = _extras(item)
    if isinstance(choice, dict):        # ignore anything the item doesn't offer
        merged.update({k: v for k, v in choice.items()
                       if isinstance(v, str) and v in allowed.get(k, {})})
    choice = merged
    cart = get_cart(request)
    text = describe(choice)
    for line in cart:
        if line.get('id') == item_slug and describe(line.get('choice')) == text:
            line['qty'] = min(20, int(line.get('qty') or 1) + qty)
            save_cart(request, cart)
            return True
    cart.append({'id': item_slug, 'choice': choice, 'qty': qty})
    save_cart(request, cart)
    return True


def _hour_text(n):
    return f'{n % 12 or 12} {"am" if n % 24 < 12 else "pm"}'


def open_status(branch):
    """Open/closed for the branch by Riyadh time (mirrors old JS logic)."""
    if branch is None:
        return None
    now = timezone.now().astimezone(ZoneInfo('Asia/Riyadh'))
    days = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
    weekday = now.strftime('%a')
    close_on = lambda d: branch.late_hour if d in ('Thu', 'Fri') else branch.close_hour
    today_close = close_on(weekday)
    last_close = close_on(days[(days.index(weekday) + 6) % 7])
    spill = last_close <= branch.open_hour and now.hour < last_close
    is_open = spill or (now.hour >= branch.open_hour
                        and (today_close <= branch.open_hour or now.hour < today_close))
    close = last_close if spill else today_close
    text = (f'Open now until {_hour_text(close)}' if is_open
            else f'Closed now, opens at {_hour_text(branch.open_hour)}')
    return {'open': is_open, 'text': text}


def open_table_order(table):
    """Latest open, unpaid, unfinished order at a table — the one a
    customer's (or waiter's) extra items get merged into."""
    if table is None:
        return None
    return (Order.objects.filter(table=table, paid=False)
            .exclude(status__in=Order.CLOSED)
            .order_by('-created_at').first())


def merge_order_lines(entries):
    """Merge [{id, choice, qty}] rows, combining duplicates so an order
    doesn't show '2 × Latte' and '1 × Latte' as separate receipt lines.
    Entries may carry 'fresh' = qty added after the order was first sent."""
    out = []
    for e in entries:
        eid = e.get('id')
        ech = e.get('choice') or {}
        eqty = int(e.get('qty') or 1)
        fresh = int(e.get('fresh') or 0)
        text = describe(ech)
        for m in out:
            if (m['id'] == eid and describe(m['choice']) == text
                    and m.get('unit') == e.get('unit')):
                m['qty'] = min(50, int(m.get('qty') or 1) + eqty)
                m['fresh'] = int(m.get('fresh') or 0) + fresh
                break
        else:
            row = {'id': eid, 'choice': ech, 'qty': eqty}
            row.update({k: e[k] for k in ('unit', 'name') if k in e})
            if fresh:
                row['fresh'] = fresh
            out.append(row)
    return out


def checkout(request, branch):
    """Turn the session cart into an Order. Returns (order, error)."""
    if branch is None:
        return None, 'Choose a pickup branch first.'
    if branch.paused:
        return None, f'{branch.name} is not taking online orders right now.'
    if not branch.customer_ordering:
        return None, f'{branch.name} is browse-only right now — our staff can take your order.'
    totals = cart_totals(request, branch)
    lines = totals['lines']
    if not lines:
        return None, 'Your order is empty.'
    gone = next((l for l in lines if l['sold_out']), None)
    if gone:
        return None, f'{gone["name"]} is sold out at {branch.name}. Remove it or change branch.'

    cust = get_customer(request)
    table = current_table(request)
    if table is not None and table.branch_id != branch.id:
        table = None
    order = create_order(
        branch=branch, table=table,
        customer=(cust.profile.get('name') or 'Guest').strip() or 'Guest',
        customer_token=cust.token, lines=snapshot(lines),
        total=totals['total'], tax=totals['tax'], tax_lines=totals['taxes'],
    )
    save_cart(request, [])
    _clear_table(request)   # the scan token is single-use
    request.session.modified = True
    return order, None
