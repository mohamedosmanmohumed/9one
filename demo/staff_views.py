"""Staff dashboard: server-rendered pages + POST actions (replaces the old
JSON API + staff.js SPA). Roles: admin sees everything; manager gets
overview/orders/menu/team; cashier orders+menu; waiter orders only."""
import datetime
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps
from urllib.parse import urlencode

from django.core.cache import cache
from django.db import transaction
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django import forms
from django.db.models import Avg, Count, Prefetch, Sum
from django.db.models.functions import Coalesce
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_POST

from . import customer
from . import ops
from . import stock
from .models import (Asset, AssetEvent, Branch, BranchTable, BranchTax,
                     Expense, MenuCategory, MenuItem, MenuItemIngredient,
                     Order, OrderFeedback, PaymentMethod, SiteFeedback,
                     StaffProfile, Stock, StockItem, StockLevel,
                     StockTransaction, Supplier)

PAGES = {
    StaffProfile.ROLE_ADMIN: [('overview', 'Overview'),
                              ('order', 'Take order'),
                              ('orders', 'Orders'), ('menu', 'Menu'),
                              ('inventory', 'Stock'), ('assets', 'Equipment'),
                              ('team', 'Team'), ('branches', 'Branches'),
                              ('expenses', 'Expenses'), ('income', 'Income')],
    StaffProfile.ROLE_MANAGER: [('overview', 'Overview'),
                                ('order', 'Take order'),
                                ('orders', 'Orders'), ('menu', 'Menu'),
                                ('inventory', 'Stock'), ('assets', 'Equipment'),
                                ('team', 'Team'), ('branches', 'My branch'),
                                ('expenses', 'Expenses'), ('income', 'Income')],
    StaffProfile.ROLE_CASHIER: [('order', 'Counter sale'), ('orders', 'Orders'),
                                ('menu', 'Menu')],
    StaffProfile.ROLE_WAITER: [('order', 'Take order'), ('orders', 'Orders')],
}


def staff_profile(request):
    if not request.user.is_authenticated:
        return None
    try:
        return request.user.profile
    except (StaffProfile.DoesNotExist, AttributeError):
        return None


def staff_page(view):
    """Require a signed-in staff profile; pass it as `p`."""
    @wraps(view)
    def wrap(request, *a, **kw):
        p = staff_profile(request)
        if p is None or not p.on_shift:
            return redirect('staff_login')
        return view(request, p, *a, **kw)
    return wrap


def page_context(request, p, page):
    """Shared context: allowed pages, current page, branch scope (`at`)."""
    pages = PAGES.get(p.role, PAGES[StaffProfile.ROLE_WAITER])
    if page not in [name for name, _ in pages]:
        page = pages[0][0]
    all_branches = list(Branch.objects.all())
    if p.sees_all_branches:
        at = request.GET.get('at') or request.session.get('staff_at') or 'all'
        if at != 'all' and not any(str(b.id) == str(at) for b in all_branches):
            at = 'all'
        scope = all_branches if at == 'all' else \
            [b for b in all_branches if str(b.id) == str(at)]
    else:
        at = str(p.branch_id) if p.branch_id else 'none'
        scope = [p.branch] if p.branch else []
    request.session['staff_at'] = at
    return {
        'me': {
            'name': p.user.get_full_name() or p.user.username,
            'role': p.role, 'role_label': p.get_role_display(),
            'branch_name': p.branch.name if p.branch else 'All branches',
            'sees_all': p.sees_all_branches, 'staff_id': p.id,
            'initial': (p.user.get_full_name() or p.user.username or '?')[0].upper(),
        },
        'pages': pages, 'page': page, 'at': at,
        'at_branches': scope, 'all_branches': all_branches,
        'nav_style': ('sidebar' if p.role in (StaffProfile.ROLE_ADMIN,
                                              StaffProfile.ROLE_MANAGER)
                      else 'compact'),
        'hours': list(range(24)),
    }


def _back(request, page, at=None):
    url = f'/staff/{page}/'
    scope = at if at is not None else request.session.get('staff_at')
    params = []
    if page == 'orders':
        params += list((request.session.get('orders_filter') or {}).items())
    if scope and scope != 'all':
        params.append(('at', scope))
    if params:
        url += '?' + urlencode(params)
    return redirect(url)


# ---------- Auth ----------

def staff_index(request):
    p = staff_profile(request)
    if p and p.role in (StaffProfile.ROLE_ADMIN, StaffProfile.ROLE_MANAGER):
        return redirect('staff_overview')
    if p and p.role == StaffProfile.ROLE_CASHIER:
        return redirect('staff_order')
    return redirect('staff_orders')


def staff_login(request):
    off_shift = 'You are off shift. Ask a manager to put you on shift.'
    current = staff_profile(request)
    if current and current.on_shift:
        return redirect('staff')
    error = off_shift if current else ''
    key = 'login-fail:%s:%s' % (
        request.META.get('REMOTE_ADDR'),
        request.POST.get('username', '').strip().lower()[:60].replace(' ', '_'))
    if request.method == 'POST' and cache.get(key, 0) >= 5:
        error = 'Too many attempts. Try again in 10 minutes.'
    elif request.method == 'POST':
        user = authenticate(request,
                            username=request.POST.get('username', '').strip(),
                            password=request.POST.get('password', ''))
        p = getattr(user, 'profile', None) if user else None
        if user and p and p.on_shift:
            cache.delete(key)
            login(request, user)
            return redirect('staff_overview'
                            if p.role in (StaffProfile.ROLE_ADMIN,
                                          StaffProfile.ROLE_MANAGER)
                            else ('staff_order'
                                  if p.role == StaffProfile.ROLE_CASHIER
                                  else 'staff_orders'))
        if not user:
            cache.set(key, cache.get(key, 0) + 1, 600)
        error = off_shift if p else 'Invalid username or password'
    return render(request, 'staff_login.html', {'error': error})


@require_POST
def staff_logout(request):
    logout(request)
    return redirect('staff_login')


# ---------- Take order (staff-side ordering) ----------
#
# Waiters (and other staff) can build an order for a customer who didn't
# scan a table QR: pick the table, tap items/options, submit. The cart
# lives in the session keyed by staff user id, separate from the
# customer-facing cart.

STAFF_ORDER_SESSION = '9one-staff-order'


def _order_state(request, p):
    """(session key, state dict) for this staff member's draft order."""
    key = f'{STAFF_ORDER_SESSION}-{p.user_id}'
    state = request.session.get(key)
    if state is None:
        state = {'table': None, 'cart': []}
    return key, state


def _order_save(request, key, state):
    request.session[key] = state
    request.session.modified = True


def _order_context(request, p):
    """Shared context for the take-order page and its POST actions:
    (ctx, key, state, table, branch, scope)."""
    ctx = page_context(request, p, 'order')
    scope = ctx['at_branches']
    key, state = _order_state(request, p)
    table = None
    if state.get('table'):
        table = BranchTable.objects.select_related('branch').filter(
            pk=state['table'], branch__in=scope).first()
        if table is None:
            state['table'] = None
    if p.role == StaffProfile.ROLE_CASHIER:
        # Cashiers serve walk-up customers: never attach the draft to a table.
        if state.get('table') or state.get('append'):
            state['table'] = None
            state['append'] = None
            _order_save(request, key, state)
        table = None
    branch = table.branch if table else (scope[0] if len(scope) == 1 else None)
    return ctx, key, state, table, branch, scope


def _money(cents):
    return f'${cents / 100:,.2f}'


def _decimal(value, default=Decimal('0')):
    try:
        d = Decimal(str(value).strip())
        return d if d.is_finite() and abs(d) < 100_000_000 else default
    except (InvalidOperation, ValueError, AttributeError):
        return default


def _qty(value):
    """Display-friendly quantity: int when whole, else the Decimal."""
    d = _decimal(value)
    return int(d) if d == d.to_integral_value() else d


def _usd_to_cents(value):
    try:
        cents = int(round(float(value) * 100))
        return cents if 0 <= cents <= 100_000_000 else None
    except (TypeError, ValueError, OverflowError):
        return None


def _is_ajax(request):
    return request.headers.get('X-Requested-With') == 'XMLHttpRequest'


def _order_cart_ctx(request, p):
    """Context for the cart sidebar partial (also merged into the page)."""
    pctx, _, state, table, branch, _ = _order_context(request, p)
    entries = state.get('cart') or []
    totals = (customer.cart_totals(request, branch, entries=entries)
              if branch is not None else
              {'lines': [], 'subtotal': 0, 'tax': 0,
               'taxes': [], 'total': 0})
    append_order = None
    aid = state.get('append')
    if aid and table is not None:
        append_order = Order.objects.filter(
            pk=aid, table=table, paid=False,
        ).exclude(status__in=Order.CLOSED).first()
        if append_order is None:
            state['append'] = None
    # Every open order at this table — customer QR orders and staff-taken
    # ones alike — so the waiter can add extras to any of them.
    open_orders = []
    if table is not None:
        for o in (Order.objects.filter(table=table, paid=False)
                  .exclude(status__in=Order.CLOSED)
                  .select_related('branch')
                  .order_by('created_at')[:6]):
            olines = o.lines or []
            open_orders.append({
                'order': o,
                'is_append': append_order is not None
                            and o.id == append_order.id,
                'lines': customer.cart_lines(request, branch,
                                             entries=olines)[:8],
                'more': len(olines) > 8,
            })
    return {
        'at': pctx['at'],
        'table': table, 'order_branch': branch,
        'totals': totals, 'lines': totals['lines'],
        'cart_count': sum(l['qty'] for l in totals['lines']),
        'can_order': branch is not None and not branch.paused,
        'branch_paused': branch is not None and branch.paused,
        'customer_ordering_off': (branch is not None
                                  and not branch.customer_ordering),
        'append_order': append_order, 'open_orders': open_orders,
        'counter_sale': p.role == StaffProfile.ROLE_CASHIER,
        'append_lines': (customer.cart_lines(request, branch,
                                             entries=append_order.lines)
                         if append_order else []),
    }


def _cart_reply(request, p):
    """Ajax cart actions get the re-rendered sidebar; plain posts redirect."""
    if _is_ajax(request):
        html = render_to_string('staff_order_cart.html',
                                _order_cart_ctx(request, p), request=request)
        return JsonResponse({'ok': True, 'html': html})
    return redirect('staff_order')


def _merge_order_lines(entries):
    """Merge [{id, choice, qty}] rows (see customer.merge_order_lines)."""
    return customer.merge_order_lines(entries)


def _cart_error(request, message):
    """Error for a cart action: JSON for ajax, message+redirect otherwise."""
    if _is_ajax(request):
        return JsonResponse({'ok': False, 'error': message}, status=400)
    messages.error(request, message)
    return redirect('staff_order')


@staff_page
def staff_order(request, p):
    ctx, key, state, table, branch, scope = _order_context(request, p)

    # Table picker submits here as ?table=<id> ('' clears the selection).
    if p.role != StaffProfile.ROLE_CASHIER and 'table' in request.GET:
        raw = request.GET['table']
        if raw == '':
            state['table'] = None
            state['append'] = None
        else:
            t = BranchTable.objects.filter(pk=raw, branch__in=scope).first()
            if t is None:
                messages.error(request, 'Unknown table — pick one from the list.')
            else:
                if state.get('table') != t.id:
                    state['append'] = None   # new table = new order context
                state['table'] = t.id
        _order_save(request, key, state)
        return redirect('staff_order')

    # ?add=<order id> attaches the cart to that table's open order (one
    # receipt); ?add=0 detaches it so the next submit starts a new order.
    if p.role != StaffProfile.ROLE_CASHIER and 'add' in request.GET:
        raw = request.GET['add']
        oid = None
        if raw not in ('', '0') and state.get('table'):
            oid = Order.objects.filter(
                pk=raw, table_id=state['table'], paid=False,
            ).exclude(status__in=Order.CLOSED).values_list(
                'id', flat=True).first()
            if oid is None:
                messages.error(request, 'That order is closed or already paid.')
        state['append'] = oid
        _order_save(request, key, state)
        return redirect('staff_order')

    tables = BranchTable.objects.filter(branch__in=scope) \
        .select_related('branch').order_by('branch__name', 'label')

    cards = []
    if branch is not None:
        sold_out = customer.sold_out_slugs(branch)
        for item in MenuItem.objects.filter(is_available=True) \
                .prefetch_related('sizes'):
            groups = customer.option_groups(item)
            for g in groups:
                for ch in g['choices']:
                    e = ch['extra']
                    ch['extra_label'] = ('' if not e else
                                         ('+' if e > 0 else '−')
                                         + _money(abs(e)))
            choice = customer.default_choice(item)
            cards.append({
                'item': item, 'groups': groups,
                'price': customer.unit_price(item, choice),
                'sold_out': item.slug in sold_out,
            })
    sections = []
    for cat in sorted({c['item'].category for c in cards}):
        sections.append({'cat': cat,
                         'cards': [c for c in cards
                                   if c['item'].category == cat]})
    categories = ['All'] + [s['cat'] for s in sections]
    ctx.update(_order_cart_ctx(request, p))
    ctx.update({
        'tables': tables, 'sections': sections, 'categories': categories,
    })
    return render(request, 'staff_order.html', ctx)


@require_POST
@staff_page
def staff_order_add(request, p):
    _, key, state, table, branch, _ = _order_context(request, p)
    item = MenuItem.objects.filter(slug=request.POST.get('item'),
                                   is_available=True).first()
    if branch is None:
        return _cart_error(request, 'Choose a table first.')
    if item is None:
        return _cart_error(request, 'Item not found.')
    if branch.paused:
        return _cart_error(request,
                           f'{branch.name} is not taking orders right now.')
    if item.slug in customer.sold_out_slugs(branch):
        return _cart_error(request,
                           f'{item.name} is sold out at {branch.name}.')
    groups = customer.option_groups(item)
    choice = {}
    for i, g in enumerate(groups):
        allowed = {c['value'] for c in g['choices']}
        v = (request.POST.get(f'g{i}') or '').strip()[:30]
        choice[g['name']] = (v if v in allowed else
                             next(c['value'] for c in g['choices']
                                  if c['selected']))
    try:
        qty = max(1, min(20, int(request.POST.get('qty') or 1)))
    except (TypeError, ValueError):
        qty = 1
    cart = state.setdefault('cart', [])
    text = customer.describe(choice)
    for line in cart:
        if (line.get('id') == item.slug
                and customer.describe(line.get('choice')) == text):
            line['qty'] = min(20, int(line.get('qty') or 1) + qty)
            break
    else:
        cart.append({'id': item.slug, 'choice': choice, 'qty': qty})
    _order_save(request, key, state)
    if _is_ajax(request):
        html = render_to_string('staff_order_cart.html',
                                _order_cart_ctx(request, p), request=request)
        return JsonResponse({'ok': True, 'html': html, 'item': item.name})
    messages.success(request, f'{item.name} added')
    return redirect('staff_order')


@require_POST
@staff_page
def staff_order_update(request, p):
    """Adjust a cart line's quantity; qty < 1 removes it. Lines are matched
    by slug + option text so hidden/deleted items can't shift indexes."""
    _, key, state, _, _, _ = _order_context(request, p)
    cart = state.get('cart') or []
    slug = request.POST.get('item', '')
    text = request.POST.get('choice', '')
    line = next((l for l in cart
                 if l.get('id') == slug
                 and customer.describe(l.get('choice')) == text), None)
    if line is not None:
        try:
            qty = int(request.POST.get('qty') or 0)
        except (TypeError, ValueError):
            qty = 0
        if qty < 1:
            cart.remove(line)
        else:
            line['qty'] = min(20, qty)
        _order_save(request, key, state)
    return _cart_reply(request, p)


@require_POST
@staff_page
def staff_order_clear(request, p):
    _, key, state, _, _, _ = _order_context(request, p)
    state['cart'] = []
    _order_save(request, key, state)
    return _cart_reply(request, p)


@require_POST
@staff_page
def staff_order_submit(request, p):
    """Create the Order from the staff cart and send it to the kitchen."""
    _, key, state, table, branch, _ = _order_context(request, p)
    cart = state.get('cart') or []
    if branch is None:
        messages.error(request, ('No branch assigned to this cashier.'
                                 if p.role == StaffProfile.ROLE_CASHIER
                                 else 'Choose a table first.'))
    elif branch.paused:
        messages.error(request, f'{branch.name} is not taking orders right now.')
    elif not cart:
        messages.error(request, 'Add at least one item to the order.')
    else:
        totals = customer.cart_totals(request, branch, entries=cart)
        lines = totals['lines']
        gone = next((l for l in lines if l['sold_out']), None)
        if gone:
            messages.error(request,
                           f'{gone["name"]} is sold out at {branch.name}.')
        else:
            # If the waiter attached this cart to the table's open order,
            # merge the new lines into it — same order number, one receipt.
            aid = state.get('append')
            target = (Order.objects.filter(
                pk=aid, table=table, branch=branch, paid=False)
                .exclude(status__in=Order.CLOSED).first()
                if aid and table is not None else None)
            if aid and target is None:
                state['append'] = None
                _order_save(request, key, state)
            if target is not None:
                # Keep what was already sold at its original price; only
                # legacy lines without a stored price are priced today.
                old = [e if 'unit' in e else
                       (customer.snapshot(customer.cart_lines(
                           request, branch, entries=[e])) or [e])[0]
                       for e in (target.lines or [])]
                tagged = [dict(e, fresh=int(e.get('qty') or 1))
                          for e in customer.snapshot(lines)]
                target.lines = _merge_order_lines(old + tagged)
                base = sum(l.get('unit', 0) * l['qty'] for l in target.lines)
                target.tax_lines, target.tax = customer.taxes_for(branch, base)
                target.total = base + target.tax
                fields = ['lines', 'total', 'tax', 'tax_lines']
                if target.status == Order.STATUS_READY:
                    # There's something new to make.
                    target.status = Order.STATUS_BREWING
                    fields.append('status')
                target.save(update_fields=fields)
                state['cart'] = []
                _order_save(request, key, state)
                messages.success(
                    request,
                    f'Order #{target.number} updated — extras added '
                    f'({len(lines)} new line{"s" if len(lines) != 1 else ""}).')
                return redirect('staff_orders')
            mark_paid = (request.POST.get('mark_paid') == '1'
                         and p.role == StaffProfile.ROLE_CASHIER)
            name = (request.POST.get('name', '').strip()[:80]
                    or ('Counter' if p.role == StaffProfile.ROLE_CASHIER
                        else 'Guest'))
            number = customer.create_order(
                branch=branch, table=table, customer=name,
                lines=customer.snapshot(lines),
                total=totals['total'], tax=totals['tax'],
                tax_lines=totals['taxes'], paid=mark_paid,
                actors={'0': {'by': p.user.get_full_name() or p.user.username,
                              'at': timezone.now().isoformat()}}).number
            state['cart'] = []
            _order_save(request, key, state)
            where = f' · Table {table.label}' if table else ''
            paid_note = ' and marked paid' if mark_paid else ''
            messages.success(request,
                             f'Order #{number} sent to the kitchen{where}{paid_note}.')
            return redirect('staff_order'
                            if p.role == StaffProfile.ROLE_CASHIER
                            else 'staff_orders')
    return redirect('staff_order')


# ---------- Orders ----------

ORDER_FILTER_KEYS = ('range', 'date_from', 'date_to')


def _orders_window(rng, date_from, date_to):
    """(start, end) aware datetimes bounding the orders date filter."""
    now = timezone.localtime()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if rng == 'yesterday':
        return today - timedelta(days=1), today
    if rng == 'all':
        return None, None
    if rng == 'custom':
        try:
            d1 = datetime.date.fromisoformat(date_from or '')
            d2 = datetime.date.fromisoformat(date_to or date_from or '')
        except ValueError:
            d1 = d2 = now.date()
        if d2 < d1:
            d1, d2 = d2, d1
        start = datetime.datetime.combine(d1, datetime.time.min)
        end = datetime.datetime.combine(d2 + timedelta(days=1), datetime.time.min)
        return timezone.make_aware(start), timezone.make_aware(end)
    return today, today + timedelta(days=1)


@staff_page
def staff_orders(request, p):
    ctx = page_context(request, p, 'orders')
    scope = ctx['at_branches']
    filt = request.session.get('orders_filter')
    if filt is None or any(k in request.GET for k in ORDER_FILTER_KEYS):
        filt = {k: request.GET[k] for k in ORDER_FILTER_KEYS if request.GET.get(k)}
        request.session['orders_filter'] = filt
    rng = filt.get('range', 'today')
    start, end = _orders_window(rng, filt.get('date_from', ''),
                                filt.get('date_to', ''))
    qs = Order.objects.select_related('branch', 'table')
    if not (p.sees_all_branches and ctx['at'] == 'all'):
        qs = qs.filter(branch__in=scope)
    if start:
        qs = qs.filter(created_at__gte=start)
    if end:
        qs = qs.filter(created_at__lt=end)
    orders = sorted(qs, key=lambda o: o.created_at)
    closed_orders = [o for o in orders if o.status in Order.CLOSED]
    # Cancelled orders are listed, but never counted as money or items.
    orders = [o for o in orders if o.status != Order.STATUS_CANCELLED]
    open_orders = [o for o in orders if o.status not in Order.CLOSED]
    paid_orders = [o for o in orders if o.paid]
    earned = sum(o.total for o in paid_orders)
    items_sold = sum(l.get('qty') or 1 for o in orders for l in o.lines)
    # Revenue KPIs are for cash-handling roles; waiters just work the queue.
    ctx['show_kpis'] = p.role != StaffProfile.ROLE_WAITER
    ctx['kpis'] = {
        'earned': earned,
        'dues': sum(o.total for o in orders if not o.paid),
        'orders': len(orders),
        'open': len(open_orders),
        'items': items_sold,
        'avg': round(earned / len(paid_orders)) if paid_orders else 0,
    }
    items = {i.slug: i for i in MenuItem.objects.all()}
    now = timezone.now()
    columns = [
        {'title': 'New', 'dot': 'bg-gold', 'next': 'Start preparing', 'items': []},
        {'title': 'Preparing', 'dot': 'bg-forest-light', 'next': 'Mark as ready', 'items': []},
        {'title': 'Ready', 'dot': 'bg-emerald-500', 'next': 'Hand over', 'items': []},
    ]
    for o in open_orders:
        col = columns[min(o.status, 2)]
        # Split each line into what was on the original order vs what a
        # waiter added later ('fresh'), so the card shows both clearly.
        lines, added = [], []
        for l in o.lines:
            qty = l.get('qty', 1)
            fresh = min(qty, l.get('fresh') or 0)
            name = l.get('name') or (items[l['id']].name
                                     if l.get('id') in items
                                     else 'Removed item')
            choice = ', '.join((l.get('choice') or {}).values())
            if qty - fresh:
                lines.append({'qty': qty - fresh, 'name': name,
                              'choice': choice})
            if fresh:
                added.append({'qty': fresh, 'name': name,
                              'choice': choice})
        col['items'].append({
            'order': o, 'lines': lines, 'added': added,
            'mins': max(0, int((now - o.created_at).total_seconds() // 60)),
            'is_new': o.status == Order.STATUS_NEW,
        })
    ctx['columns'] = columns
    # Completed list is LIFO: newest handover on top.
    ctx['done_orders'] = [{
        'order': o,
        'when': timezone.localtime(o.created_at).strftime('%d %b, %H:%M'),
    } for o in sorted(closed_orders, key=lambda o: o.created_at,
                     reverse=True)[:100]]
    ctx['order_range'] = rng
    ctx['order_range_label'] = {
        'today': 'today', 'yesterday': 'yesterday',
        'all': 'all time',
    }.get(rng, 'selected dates')
    ctx['date_from'] = filt.get('date_from', '')
    ctx['date_to'] = filt.get('date_to', '')
    return render(request, 'staff_orders.html', ctx)


@require_POST
@staff_page
def staff_order_advance(request, p, number):
    ctx = page_context(request, p, 'orders')
    scope_ids = [b.id for b in ctx['at_branches']]
    o = Order.objects.filter(number=number, branch_id__in=scope_ids).first()
    # `from` is the stage the button was pressed on: a double tap or a stale
    # screen must not skip a stage.
    seen = request.POST.get('from')
    if o is not None and o.status not in Order.CLOSED \
            and seen in (None, str(o.status)):
        new_status = o.status + 1
        actors = dict(o.actors or {})
        actors[str(new_status)] = {
            'by': p.user.get_full_name() or p.user.username,
            'at': timezone.now().isoformat()}
        Order.objects.filter(pk=o.pk, status=o.status).update(
            status=new_status, actors=actors)
    return _back(request, 'orders')


@require_POST
@staff_page
def staff_order_cancel(request, p, number):
    """Void an unpaid order that hasn't been handed over."""
    if p.role == StaffProfile.ROLE_WAITER:
        messages.error(request, 'Ask a cashier or manager to cancel an order.')
        return _back(request, 'orders')
    ctx = page_context(request, p, 'orders')
    scope_ids = [b.id for b in ctx['at_branches']]
    o = Order.objects.filter(number=number, branch_id__in=scope_ids).first()
    if o is not None:
        actors = dict(o.actors or {})
        actors['cancelled'] = {'by': p.user.get_full_name() or p.user.username,
                               'at': timezone.now().isoformat()}
        changed = (Order.objects.filter(pk=o.pk, paid=False)
                   .exclude(status__in=Order.CLOSED)
                   .update(status=Order.STATUS_CANCELLED, actors=actors))
        if changed:
            # o.status is the stage before cancelling
            if o.status == Order.STATUS_NEW:
                stock.return_order(o)
            messages.success(request, f'Order #{o.number} cancelled')
        else:
            messages.error(request, f'Order #{o.number} is paid or already '
                                    'closed, so it can’t be cancelled.')
    return _back(request, 'orders')


@staff_page
def staff_order_receipt(request, p, number):
    """Thermal-style receipt for one order (cashier print view)."""
    ctx = page_context(request, p, 'orders')
    scope_ids = [b.id for b in ctx['at_branches']]
    o = Order.objects.select_related('branch', 'table').filter(
        number=number, branch_id__in=scope_ids).first()
    if o is None:
        return redirect('staff_orders')
    items = {i.slug: i for i in MenuItem.objects.all()}
    lines = []
    for l in o.lines:
        item = items.get(l.get('id'))
        choice = l.get('choice') or {}
        qty = max(1, int(l.get('qty') or 1))
        unit = l.get('unit', customer.unit_price(item, choice) if item else 0)
        lines.append({
            'name': l.get('name') or (item.name if item else 'Removed item'),
            'choice': customer.describe(choice),
            'qty': qty, 'unit': unit, 'total': unit * qty,
        })
    lines_total = sum(l['total'] for l in lines)
    pay_url = (request.build_absolute_uri(
        f'/pay/{o.number}/?k={customer.pay_key(o.number)}')
        if not o.paid and o.status != Order.STATUS_CANCELLED else None)
    total_slsh = f'{customer.slsh_rounded(o.total, o.branch.usd_to_slsh):,.0f}'
    pay_merchants = []
    seen = set()
    for pm in customer.payment_methods_for(o.branch):
        merch = pm.merchant or o.branch.merchant
        if merch not in seen:
            seen.add(merch)
            pay_merchants.append({'name': pm.name, 'merchant': merch})
    return render(request, 'staff_receipt.html', {
        'order': o,
        'lines': lines,
        'lines_total': lines_total,
        # total = subtotal - discount + tax  →  discount = lines_total + tax - total
        'discount': max(0, lines_total + o.tax - o.total),
        'when': timezone.localtime(o.created_at),
        'pay_qr': mark_safe(customer.qr_svg(pay_url)) if pay_url else None,
        'total_slsh': total_slsh,
        'pay_merchants': pay_merchants,
    })


@require_POST
@staff_page
def staff_order_paid(request, p, number):
    """Cashier marks an order as paid — counts as earned revenue."""
    if p.role == StaffProfile.ROLE_WAITER:
        messages.error(request, 'Waiters cannot mark orders as paid')
        return _back(request, 'orders')
    ctx = page_context(request, p, 'orders')
    scope_ids = [b.id for b in ctx['at_branches']]
    o = Order.objects.filter(number=number, branch_id__in=scope_ids).first()
    if o is not None and customer.settle(o):
        messages.success(request, f'Order #{o.number} marked as paid')
    return _back(request, 'orders')


# ---------- Overview ----------

@staff_page
def staff_overview(request, p):
    ctx = page_context(request, p, 'overview')
    branches = ctx['at_branches']
    ids = [b.id for b in branches]
    today = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    week_ago = today - timedelta(days=6)
    todays = Order.objects.filter(
        branch_id__in=ids, created_at__gte=today
    ).exclude(status=Order.STATUS_CANCELLED)
    paid_today = todays.filter(paid=True)
    sales = paid_today.aggregate(s=Sum('total'))['s'] or 0
    count = todays.count()
    paid_count = paid_today.count()

    daily = {d.date(): 0 for d in
             (week_ago + timedelta(days=i) for i in range(7))}
    for o in Order.objects.filter(branch_id__in=ids, created_at__gte=week_ago,
                                  paid=True).only('total', 'created_at'):
        key = timezone.localtime(o.created_at).date()
        if key in daily:
            daily[key] += o.total

    sold = {}
    items = {i.slug: i for i in MenuItem.objects.all()}
    for o in todays.only('lines'):
        for l in o.lines:
            sold[l.get('id')] = sold.get(l.get('id'), 0) + (l.get('qty') or 1)
    top = sorted(sold.items(), key=lambda kv: -kv[1])[:5]

    by_branch = []
    if p.sees_all_branches and ctx['at'] == 'all':
        for b in Branch.objects.all():
            own = Order.objects.filter(
                branch=b, created_at__gte=today
            ).exclude(status=Order.STATUS_CANCELLED)
            by_branch.append({
                'name': b.name, 'orders': own.count(),
                'open': own.exclude(status__in=Order.CLOSED).count(),
                'sales': own.filter(paid=True).aggregate(s=Sum('total'))['s'] or 0})

    daily_vals = [daily[k] for k in sorted(daily)]
    daily_max = max(daily_vals) or 1
    ctx.update({
        'sales_today': sales, 'orders_today': count,
        'avg_order': round(sales / paid_count) if paid_count else 0,
        'open_orders': Order.objects.filter(branch_id__in=ids)
        .exclude(status__in=Order.CLOSED).count(),
        'chart': [{
            'label': timezone.localtime(week_ago + timedelta(days=i)).strftime('%a'),
            'dollars': round(v / 100),
            'height': round(v / daily_max * 75),
            'today': i == 6,
        } for i, v in enumerate(daily_vals)],
        'top': [{'name': items[s].name if s in items else s, 'qty': q}
                for s, q in top],
        'by_branch': by_branch,
    })
    fb_qs = (OrderFeedback.objects
             .filter(order__branch__in=branches)
             .select_related('order__branch').order_by('-created_at'))
    stats = fb_qs.aggregate(avg=Avg('rating'), n=Count('id'))
    ctx['feedback'] = [{
        'order': f.order.number, 'branch': f.order.branch.name,
        'stars': '★' * f.rating + '☆' * (5 - f.rating),
        'text': f.text, 'when': f.created_at,
    } for f in fb_qs[:10]]
    ctx['feedback_avg'] = stats['avg']
    ctx['feedback_count'] = stats['n']
    sf_qs = (SiteFeedback.objects
             .filter(branch__in=branches)
             .select_related('branch').order_by('-created_at'))
    ctx['site_feedback'] = [{
        'stars': ('★' * f.rating + '☆' * (5 - f.rating)) if f.rating else '',
        'page': f.page, 'branch': f.branch.name if f.branch else '',
        'text': f.text, 'when': f.created_at,
    } for f in sf_qs[:10]]
    ctx['site_feedback_count'] = sf_qs.count()
    if p.role in (StaffProfile.ROLE_ADMIN, StaffProfile.ROLE_MANAGER):
        rows = ops.attention(branches)
        ctx['attention'] = rows[:12]
        ctx['attention_more'] = max(0, len(rows) - 12)
        ctx['show_attention'] = True
    return render(request, 'staff_overview.html', ctx)


# ---------- Income statement ----------

INCOME_FILTER_KEYS = ('range', 'date_from', 'date_to')


@staff_page
def staff_income(request, p):
    if p.role not in (StaffProfile.ROLE_ADMIN, StaffProfile.ROLE_MANAGER):
        return redirect('staff_orders')
    ctx = page_context(request, p, 'income')
    filt = request.session.get('income_filter')
    if filt is None or any(k in request.GET for k in INCOME_FILTER_KEYS):
        filt = {k: request.GET[k] for k in INCOME_FILTER_KEYS if request.GET.get(k)}
        request.session['income_filter'] = filt
    rng = filt.get('range', 'today')
    start, end = _orders_window(rng, filt.get('date_from', ''),
                                filt.get('date_to', ''))
    branches = ctx['at_branches']
    orders = Order.objects.filter(paid=True, branch__in=branches)
    expenses = Expense.objects.filter(branch__in=branches)
    if start:
        orders = orders.filter(created_at__gte=start)
        expenses = expenses.filter(
            spent_on__gte=timezone.localtime(start).date())
    if end:
        orders = orders.filter(created_at__lt=end)
        expenses = expenses.filter(
            spent_on__lt=timezone.localtime(end).date())
    order_rows = list(orders.only('total', 'tax_lines'))
    revenue = sum(o.total for o in order_rows)
    tax_by_name = {}
    for o in order_rows:
        for tl in o.tax_lines or []:
            name = tl.get('name') or 'Tax'
            tax_by_name[name] = tax_by_name.get(name, 0) + (tl.get('amount') or 0)
    expense_total = sum(e.amount for e in expenses.only('amount'))
    by_cat = {}
    for e in expenses.only('category', 'custom_category', 'amount'):
        label = (e.custom_category or
                 dict(Expense.CATEGORY_CHOICES).get(e.category, e.category))
        by_cat[label] = by_cat.get(label, 0) + e.amount
    ctx.update({
        'income_range': rng,
        'income_range_label': {
            'today': 'today', 'yesterday': 'yesterday',
            'all': 'all time',
        }.get(rng, 'selected dates'),
        'date_from': filt.get('date_from', ''),
        'date_to': filt.get('date_to', ''),
        'revenue': revenue,
        'expense_total': expense_total,
        'net': revenue - sum(tax_by_name.values()) - expense_total,
        'tax_by_name': sorted(tax_by_name.items(), key=lambda kv: -kv[1]),
        'tax_total': sum(tax_by_name.values()),
        'by_category': sorted(by_cat.items(), key=lambda kv: -kv[1]),
    })
    if p.sees_all_branches and ctx['at'] == 'all':
        rows = []
        for b in Branch.objects.all():
            oq = Order.objects.filter(paid=True, branch=b)
            eq = Expense.objects.filter(branch=b)
            if start:
                oq = oq.filter(created_at__gte=start)
                eq = eq.filter(spent_on__gte=timezone.localtime(start).date())
            if end:
                oq = oq.filter(created_at__lt=end)
                eq = eq.filter(spent_on__lt=timezone.localtime(end).date())
            paid = list(oq.only('total', 'tax'))
            r_ = sum(o.total for o in paid)
            x_ = sum(e.amount for e in eq.only('amount'))
            rows.append({'name': b.name, 'revenue': r_,
                         'expenses': x_,
                         'net': r_ - sum(o.tax for o in paid) - x_})
        ctx['by_branch'] = rows
    return render(request, 'staff_income.html', ctx)


# ---------- Expenses ----------

def _expense_scope(request, p, ctx):
    """Queryset of expenses visible to this staff member."""
    qs = Expense.objects.select_related('branch', 'created_by')
    if p.role == StaffProfile.ROLE_MANAGER:
        return qs.filter(branch=p.branch)
    return qs.filter(branch__in=ctx['at_branches'])


@staff_page
def staff_expenses(request, p):
    if p.role not in (StaffProfile.ROLE_ADMIN, StaffProfile.ROLE_MANAGER):
        return redirect('staff_orders')
    ctx = page_context(request, p, 'expenses')
    expenses = list(_expense_scope(request, p, ctx)[:300])
    ctx.update({
        'expenses': expenses,
        'expenses_total': _expense_scope(request, p, ctx).aggregate(
            t=Sum('amount'))['t'] or 0,
        'categories': Expense.CATEGORY_CHOICES,
        'form_branches': (ctx['all_branches'] if p.role == StaffProfile.ROLE_ADMIN
                          else []),
    })
    return render(request, 'staff_expenses.html', ctx)


@require_POST
@staff_page
def staff_expense_add(request, p):
    if p.role not in (StaffProfile.ROLE_ADMIN, StaffProfile.ROLE_MANAGER):
        messages.error(request, 'Admins and managers only')
        return _back(request, 'expenses')
    if p.role == StaffProfile.ROLE_MANAGER:
        branch = p.branch
    else:
        branch = Branch.objects.filter(pk=request.POST.get('branch')).first()
    if branch is None:
        messages.error(request, 'Choose a branch for this expense')
        return _back(request, 'expenses')
    try:
        amount = int(round(float(request.POST.get('amount', 0)) * 100))
    except (TypeError, ValueError):
        amount = 0
    if not 1 <= amount <= 100000000:
        messages.error(request, 'Enter a valid amount')
        return _back(request, 'expenses')
    category = request.POST.get('category')
    if category not in dict(Expense.CATEGORY_CHOICES):
        category = Expense.CATEGORY_OTHER
    custom_category = ''
    if category == Expense.CATEGORY_OTHER:
        custom_category = request.POST.get('custom', '').strip()[:40]
    try:
        spent_on = datetime.date.fromisoformat(request.POST.get('date') or '')
    except ValueError:
        spent_on = timezone.localdate()
    Expense.objects.create(
        branch=branch, category=category, custom_category=custom_category,
        amount=amount,
        note=request.POST.get('note', '').strip()[:200],
        spent_on=spent_on, created_by=p.user)
    messages.success(request, f'Expense of ${amount / 100:,.2f} recorded')
    return _back(request, 'expenses')


@require_POST
@staff_page
def staff_expense_delete(request, p, expense_id):
    if p.role not in (StaffProfile.ROLE_ADMIN, StaffProfile.ROLE_MANAGER):
        messages.error(request, 'Admins and managers only')
        return _back(request, 'expenses')
    e = get_object_or_404(Expense, pk=expense_id)
    if p.role == StaffProfile.ROLE_MANAGER and e.branch_id != p.branch_id:
        messages.error(request, 'That expense belongs to another branch')
        return _back(request, 'expenses')
    e.delete()
    messages.success(request, 'Expense deleted')
    return _back(request, 'expenses')


# ---------- Menu ----------

def _stock_branch(request, p, ctx):
    """Which branch's stock flags the menu page manages."""
    if not p.sees_all_branches:
        return p.branch
    at = ctx['at']
    if at != 'all':
        return next((b for b in ctx['at_branches'] if str(b.id) == str(at)), None)
    menu_at = request.session.get('staff_menu_at')
    branches = ctx['all_branches']
    b = next((b for b in branches if str(b.id) == str(menu_at)), None)
    return b or (branches[0] if branches else None)


def _thumbnail(request):
    """The uploaded picture, None if none was sent, False if it isn't one."""
    upload = request.FILES.get('thumbnail')
    if not upload:
        return None
    try:
        return forms.ImageField().clean(upload)
    except ValidationError:
        messages.error(request, 'The picture must be a JPG, PNG or WebP image, '
                                'so it was not uploaded.')
        return False


def _can_manage_menu(p):
    return p.role in (StaffProfile.ROLE_ADMIN, StaffProfile.ROLE_MANAGER)


@staff_page
def staff_menu_categories(request, p):
    """Admins/managers register, rename and delete menu categories."""
    if not _can_manage_menu(p):
        messages.error(request, 'Admins and managers only')
        return _back(request, 'menu')
    ctx = page_context(request, p, 'menu')
    if request.method == 'POST':
        action = request.POST.get('action', 'add')
        if action == 'add':
            name = request.POST.get('name', '').strip()[:40]
            if name:
                _, created = MenuCategory.objects.get_or_create(name=name)
                messages.success(request, f'Category “{name}” '
                                 + ('added' if created else 'already exists'))
            else:
                messages.error(request, 'Category name is required')
        else:
            category = get_object_or_404(
                MenuCategory, pk=request.POST.get('category_id'))
            if action == 'rename':
                name = request.POST.get('name', '').strip()[:40]
                if not name:
                    messages.error(request, 'Category name is required')
                elif MenuCategory.objects.filter(name=name).exclude(
                        pk=category.pk).exists():
                    messages.error(request, f'Category “{name}” already exists')
                else:
                    old = category.name
                    category.name = name
                    category.save(update_fields=['name'])
                    MenuItem.objects.filter(category=old).update(category=name)
                    messages.success(request, f'Category renamed to “{name}”')
            elif action == 'delete':
                used = MenuItem.objects.filter(category=category.name).count()
                if used:
                    messages.error(request,
                                   f'Cannot delete “{category.name}” — it is '
                                   f'used by {used} menu item{"s" if used != 1 else ""}. '
                                   'Move those items first.')
                else:
                    name = category.name
                    category.delete()
                    messages.success(request, f'Category “{name}” deleted')
        return redirect('staff_menu_categories')
    categories = list(MenuCategory.objects.all())
    counts = {row['category']: row['n'] for row in
              MenuItem.objects.values('category').annotate(n=Count('id'))}
    for category in categories:
        category.used = counts.get(category.name, 0)
    ctx['categories'] = categories
    return render(request, 'staff_menu_categories.html', ctx)


@staff_page
def staff_menu(request, p):
    ctx = page_context(request, p, 'menu')
    if request.GET.get('menu_at'):
        request.session['staff_menu_at'] = request.GET['menu_at']
    if p.role == StaffProfile.ROLE_WAITER:
        return redirect('staff_orders')
    stock_branch = _stock_branch(request, p, ctx)
    stock = {(s.item_id, s.branch_id): s.sold_out
             for s in Stock.objects.filter(branch__in=ctx['all_branches'])}
    items = []
    for i in MenuItem.objects.all():
        items.append({
            'item': i,
            'hidden': not i.is_available,
            'sold_out': stock.get((i.id, stock_branch.id), False) if stock_branch else False,
        })
    ctx.update({
        'items': items, 'stock_branch': stock_branch,
        'can_price': _can_manage_menu(p),
        'can_stock': p.role != StaffProfile.ROLE_WAITER,
        'stock_branches': ctx['all_branches'] if p.sees_all_branches else [],
        'menu_at': str(stock_branch.id) if stock_branch else '',
    })
    low_stock = []
    if stock_branch is not None:
        levels = {l.item_id: l.quantity for l in
                  StockLevel.objects.filter(branch=stock_branch,
                                            item__active=True,
                                            item__low_stock__gt=0)}
        for it in StockItem.objects.filter(active=True,
                                           low_stock__gt=0):
            on_hand = _decimal(levels.get(it.id, Decimal('0')))
            if on_hand <= it.low_stock:
                low_stock.append({'name': it.name, 'qty': _qty(on_hand),
                                  'unit': it.unit,
                                  'threshold': _qty(it.low_stock)})
    ctx['low_stock'] = low_stock
    return render(request, 'staff_menu.html', ctx)


@require_POST
@staff_page
def staff_stock(request, p):
    if p.role == StaffProfile.ROLE_WAITER:
        messages.error(request, 'Waiters cannot change availability')
        return _back(request, 'menu')
    branch_id = request.POST.get('branch')
    branch = None
    if p.sees_all_branches:
        branch = Branch.objects.filter(pk=branch_id).first() if branch_id else None
    elif p.branch_id:
        branch = p.branch
    item = MenuItem.objects.filter(slug=request.POST.get('item')).first()
    if branch and item:
        s, _ = Stock.objects.get_or_create(branch=branch, item=item)
        s.sold_out = request.POST.get('sold_out') == '1'
        s.save()
        request.session['staff_menu_at'] = str(branch.id)
    return _back(request, 'menu')


@require_POST
@staff_page
def staff_price(request, p, slug):
    if not _can_manage_menu(p):
        messages.error(request, 'Admins and managers only')
        return _back(request, 'menu')
    try:
        price = int(round(float(request.POST.get('price', 0)) * 100))
    except (TypeError, ValueError):
        price = 0
    item = MenuItem.objects.filter(slug=slug).first()
    if item and 50 <= price <= 99999:
        item.price = price
        item.save(update_fields=['price'])
        messages.success(request, 'Price updated')
    return _back(request, 'menu')


@staff_page
def staff_item_new(request, p):
    if not _can_manage_menu(p):
        messages.error(request, 'Admins and managers only')
        return _back(request, 'menu')
    if request.method == 'GET':
        ctx = page_context(request, p, 'menu')
        ctx['categories'] = list(MenuCategory.objects.values_list(
            'name', flat=True))
        ctx['kind_choices'] = MenuItem.KIND_CHOICES
        return render(request, 'staff_item_form.html', ctx)
    name = request.POST.get('name', '').strip()
    if name:
        slug = ''.join(c if c.isalnum() else '-' for c in name.lower()).strip('-')[:40]
        base, n = slug, 2
        while MenuItem.objects.filter(slug=slug).exists():
            slug = f'{base}-{n}'
            n += 1
        try:
            price = max(50, min(99999, int(round(float(request.POST.get('price', 0)) * 100))))
        except (TypeError, ValueError):
            price = 1500
        cat = request.POST.get('cat', '').strip()[:40]
        category = MenuCategory.objects.filter(name=cat).first()
        if category is None:
            messages.error(request, 'Choose a registered category')
            return redirect('staff_item_new')
        kind = request.POST.get('kind')
        if kind not in dict(MenuItem.KIND_CHOICES):
            kind = MenuItem.KIND_FOOD
        MenuItem.objects.create(
            slug=slug, name=name[:80], category=category.name, kind=kind,
            price=price,
            description=request.POST.get('desc', '').strip()[:250],
            image=request.POST.get('image', '').strip()[:500],
            thumbnail=_thumbnail(request) or None,
            art='glass', color='#A8324A', opt='none')
        messages.success(request, f'{name} added to the menu')
    return _back(request, 'menu')


@staff_page
def staff_item_edit(request, p, slug):
    """Edit a menu item's details; the slug stays fixed because order
    lines reference items by slug."""
    if not _can_manage_menu(p):
        messages.error(request, 'Admins and managers only')
        return _back(request, 'menu')
    item = get_object_or_404(MenuItem, slug=slug)
    if request.method == 'GET':
        ctx = page_context(request, p, 'menu')
        ctx['item'] = item
        categories = list(MenuCategory.objects.values_list('name', flat=True))
        if item.category not in categories:
            categories.append(item.category)
        ctx['categories'] = sorted(categories)
        ctx['kind_choices'] = MenuItem.KIND_CHOICES
        return render(request, 'staff_item_edit.html', ctx)
    name = request.POST.get('name', '').strip()
    if not name:
        messages.error(request, 'Name is required')
        return redirect('staff_item_edit', slug=slug)
    try:
        price = max(50, min(99999,
                            int(round(float(request.POST.get('price', 0)) * 100))))
    except (TypeError, ValueError):
        price = item.price
    item.name = name[:80]
    cat = request.POST.get('cat', '').strip()[:40]
    if MenuCategory.objects.filter(name=cat).exists():
        item.category = cat
    kind = request.POST.get('kind')
    if kind in dict(MenuItem.KIND_CHOICES):
        item.kind = kind
    item.price = price
    item.description = request.POST.get('desc', '').strip()[:250]
    item.image = request.POST.get('image', '').strip()[:500]
    thumb = _thumbnail(request)
    if thumb:
        item.thumbnail = thumb
    item.is_available = request.POST.get('available') == 'on'
    item.save()
    messages.success(request, f'{item.name} updated')
    return _back(request, 'menu')


@require_POST
@staff_page
def staff_item_delete(request, p, slug):
    """Hide an item from the customer menu (restorable) — a hard delete
    would break order history that references the slug."""
    if not _can_manage_menu(p):
        messages.error(request, 'Admins and managers only')
        return _back(request, 'menu')
    item = get_object_or_404(MenuItem, slug=slug)
    item.is_available = not item.is_available
    item.save(update_fields=['is_available'])
    messages.success(request, f'{item.name} '
                     + ('hidden from the menu' if not item.is_available
                        else 'restored to the menu'))
    return _back(request, 'menu')


# ---------- Inventory & assets ----------

def _can_manage_ops(p):
    return p.role in (StaffProfile.ROLE_ADMIN, StaffProfile.ROLE_MANAGER)


def _ops_branch(request, p, ctx, session_key='staff_ops_at'):
    """Concrete branch used for stock quantities on ops pages."""
    if not p.sees_all_branches:
        return p.branch
    if ctx['at'] != 'all':
        return next((b for b in ctx['at_branches']
                     if str(b.id) == str(ctx['at'])), None)
    branches = list(ctx['all_branches'])
    bid = request.session.get(session_key)
    return next((b for b in branches if str(b.id) == str(bid)), None) \
        or (branches[0] if branches else None)


def _ops_context(request, p, ctx, page):
    if request.GET.get('ops_at'):
        request.session['staff_ops_at'] = request.GET.get('ops_at')
    ops_branch = _ops_branch(request, p, ctx)
    ctx.update({
        'ops_branch': ops_branch,
        'ops_at': str(ops_branch.id) if ops_branch else '',
        'ops_branches': (ctx['all_branches']
                         if p.sees_all_branches and ctx['at'] == 'all' else []),
    })
    return ctx


def _date_or_none(value):
    try:
        return datetime.date.fromisoformat(value or '')
    except ValueError:
        return None


@transaction.atomic
def _record_movement(branch, item, ttype, qty, cost, supplier, note, user):
    """Stock movement plus, for purchases, average cost and the expense."""
    purchase = ttype == StockTransaction.TYPE_PURCHASE
    if purchase and cost:
        held = max(Decimal('0'), sum(
            (l.quantity for l in StockLevel.objects.filter(item=item)),
            Decimal('0')))
        if item.unit_cost is None:
            held = Decimal('0')
        item.unit_cost = round((held * (item.unit_cost or 0) + cost) / (held + qty))
        item.save(update_fields=['unit_cost'])
        Expense.objects.create(
            branch=branch, amount=cost, created_by=user,
            category=(Expense.CATEGORY_INGREDIENTS
                      if item.category == StockItem.CATEGORY_INGREDIENTS
                      else Expense.CATEGORY_SUPPLIES),
            note=f'Stock purchase: {item.name}'[:200])
    stock.move(branch, item, ttype, qty, cost=cost, supplier=supplier,
               note=note, created_by=user)


def _count_stock(branch, item, counted, user):
    """A stock take: record the difference between the books and the shelf."""
    with transaction.atomic():
        level, _ = StockLevel.objects.get_or_create(branch=branch, item=item)
        diff = counted - level.quantity
        if diff:
            stock.move(branch, item,
                       StockTransaction.TYPE_ADJUSTMENT_IN if diff > 0
                       else StockTransaction.TYPE_ADJUSTMENT_OUT,
                       abs(diff), note=f'Stock count: {_qty(counted)} {item.unit}',
                       created_by=user)
    return diff


def _transfer_stock(source, target, item, qty, user):
    with transaction.atomic():
        stock.move(source, item, StockTransaction.TYPE_ADJUSTMENT_OUT, qty,
                   note=f'Moved to {target.name}', created_by=user)
        stock.move(target, item, StockTransaction.TYPE_ADJUSTMENT_IN, qty,
                   note=f'Moved from {source.name}', created_by=user)


def _stock_item_fields(request):
    category = request.POST.get('category')
    if category not in dict(StockItem.CATEGORY_CHOICES):
        category = StockItem.CATEGORY_OTHER
    return {
        'name': request.POST.get('name', '').strip()[:80],
        'category': category,
        'unit': request.POST.get('unit', '').strip()[:20] or 'pcs',
        'low_stock': max(Decimal('0'),
                         _decimal(request.POST.get('low_stock', '0'))),
        'par_level': max(Decimal('0'),
                         _decimal(request.POST.get('par_level', '0'))),
        'unit_cost': _usd_to_cents(request.POST.get('unit_cost', '').strip()),
    }


@staff_page
def staff_inventory(request, p):
    """What's on the shelf, what to buy, and what changed."""
    if p.role == StaffProfile.ROLE_WAITER:
        return redirect('staff_orders')
    if not _can_manage_ops(p):
        messages.error(request, 'Admins and managers only')
        return redirect('staff_menu')
    ctx = page_context(request, p, 'inventory')
    ctx = _ops_context(request, p, ctx, 'inventory')
    # Owners on "All branches" see every branch side by side.
    branches = (list(ctx['at_branches']) if p.sees_all_branches
                else [p.branch] if p.branch else [])

    def posted_branch(field='branch'):
        raw = request.POST.get(field)
        if raw:
            return next((b for b in branches if str(b.id) == raw), None)
        return ctx['ops_branch']

    if request.method == 'POST':
        action = request.POST.get('action', '')
        if (action in ('edit_item', 'delete_item', 'add_recipe',
                       'remove_recipe', 'transfer')
                and not p.sees_all_branches):
            messages.error(request, 'Only the owner can change the shared '
                                    'stock list and recipes, or move stock '
                                    'between branches')
        elif action == 'add_supplier':
            name = request.POST.get('name', '').strip()[:80]
            if name:
                _, created = Supplier.objects.get_or_create(
                    name=name, defaults={
                        'phone': request.POST.get('phone', '').strip()[:40]})
                messages.success(request, f'Supplier “{name}” '
                                 + ('added' if created else 'already exists'))
            else:
                messages.error(request, 'Supplier name is required')
        elif action == 'add_item':
            data = _stock_item_fields(request)
            if not data['name']:
                messages.error(request, 'Stock item name is required')
            elif StockItem.objects.filter(name__iexact=data['name']).exists():
                messages.error(request, f'“{data["name"]}” is already on the list')
            else:
                StockItem.objects.create(**data)
                messages.success(request, f'Stock item “{data["name"]}” added. '
                                          'Count it to set the quantity.')
        elif action == 'edit_item':
            item = get_object_or_404(StockItem, pk=request.POST.get('item_id'))
            data = _stock_item_fields(request)
            if not data['name']:
                messages.error(request, 'Stock item name is required')
            elif (data['unit'] != item.unit
                  and (item.stock_transactions.exists()
                       or item.recipe_uses.exists())):
                messages.error(request, f'The unit of “{item.name}” can’t change '
                               'once it has history or recipes: every saved '
                               'quantity would mean something else. Add a new '
                               'item instead.')
            else:
                for field, value in data.items():
                    setattr(item, field, value)
                item.active = request.POST.get('active') == 'on'
                item.save()
                messages.success(request, f'Stock item “{item.name}” updated')
        elif action == 'delete_item':
            item = get_object_or_404(StockItem, pk=request.POST.get('item_id'))
            if StockTransaction.objects.filter(item=item).exists():
                messages.error(request,
                               f'Cannot delete “{item.name}” — it has stock '
                               'movements. Mark it inactive instead.')
            else:
                name = item.name
                item.delete()
                messages.success(request, f'Stock item “{name}” deleted')
        elif action in ('transaction', 'count', 'transfer'):
            item = get_object_or_404(StockItem, pk=request.POST.get('item_id'))
            branch = posted_branch()
            if branch is None:
                messages.error(request, 'Choose a branch first')
            elif action == 'count':
                counted = _decimal(request.POST.get('counted', ''), None)
                if counted is None or counted < 0:
                    messages.error(request, 'Enter the quantity you counted')
                else:
                    diff = _count_stock(branch, item, counted, p.user)
                    change = ('matches the records' if not diff else
                              f'{"+" if diff > 0 else "−"}{_qty(abs(diff))} '
                              f'{item.unit} corrected')
                    messages.success(request, f'{item.name}, {branch.name}: '
                                              f'{change}')
            else:
                ttype = request.POST.get('type')
                qty = _decimal(request.POST.get('quantity', '0'))
                target = (posted_branch('to') if action == 'transfer'
                          and request.POST.get('to') else None)
                cost_raw = request.POST.get('cost', '').strip()
                cost = _usd_to_cents(cost_raw) if cost_raw else None
                if qty <= 0:
                    messages.error(request, 'Enter a quantity greater than zero')
                elif action == 'transfer' and (target is None or target == branch):
                    messages.error(request, 'Choose two different branches')
                elif action == 'transaction' and \
                        ttype not in dict(StockTransaction.TYPE_CHOICES):
                    messages.error(request, 'Choose a movement type')
                elif cost_raw and cost is None:
                    messages.error(request, 'Enter a valid cost')
                else:
                    supplier_id = request.POST.get('supplier', '')
                    supplier = Supplier.objects.filter(pk=supplier_id).first() \
                        if supplier_id.isdigit() else None
                    note = ': '.join(filter(None, [
                        request.POST.get('reason', '').strip()[:40],
                        request.POST.get('note', '').strip()]))[:200]
                    try:
                        if action == 'transfer':
                            _transfer_stock(branch, target, item, qty, p.user)
                        else:
                            _record_movement(branch, item, ttype, qty, cost,
                                             supplier, note, p.user)
                    except stock.NotEnoughStock as e:
                        messages.error(request, str(e))
                    else:
                        messages.success(request, f'{item.name}: {_qty(qty)} '
                                                  f'{item.unit} recorded')
        elif action == 'add_recipe':
            stock_item = get_object_or_404(
                StockItem, pk=request.POST.get('stock_item_id'))
            item_id = request.POST.get('item_id') or None
            menu_item = MenuItem.objects.filter(pk=item_id).first() \
                if item_id else None
            qty = _decimal(request.POST.get('quantity', '0'))
            if menu_item is None:
                messages.error(request, 'Choose a menu item')
            elif qty <= 0:
                messages.error(request, 'Enter a quantity greater than zero')
            else:
                use, created = MenuItemIngredient.objects.get_or_create(
                    item=menu_item, stock_item=stock_item,
                    defaults={'quantity': qty})
                if not created:
                    use.quantity = qty
                    use.save(update_fields=['quantity'])
                messages.success(request,
                                 f'{stock_item.name} linked to {menu_item.name}')
        elif action == 'remove_recipe':
            use = get_object_or_404(MenuItemIngredient,
                                    pk=request.POST.get('use_id'))
            use.delete()
            messages.success(request, 'Recipe link removed')
        return redirect('staff_inventory')

    items = list(StockItem.objects.all())
    levels = ops.levels_for(branches)
    uses_map = {}
    for use in MenuItemIngredient.objects.filter(
            stock_item__in=items).select_related('item'):
        uses_map.setdefault(use.stock_item_id, []).append({
            'id': use.id, 'name': use.item.name, 'qty': _qty(use.quantity)})
    rows = []
    for item in items:
        cells = []
        for b in branches:
            qty = levels.get((b.id, item.id))
            state = (ops.status_of(qty, item.low_stock)
                     if item.active else 'none')
            cells.append({'branch': b, 'state': state,
                          'label': ops.STATUS[state][0],
                          'css': ops.STATUS[state][1],
                          'qty': _qty(qty or 0)})
        worst = min((c['state'] for c in cells), key=ops.RANK.index,
                    default='none')
        rows.append({'item': item, 'cells': cells, 'state': worst,
                     'uses': uses_map.get(item.id, [])})
    # Problems first, then alphabetical.
    rows.sort(key=lambda r: (not r['item'].active,
                             r['state'] not in ('negative', 'out', 'low'),
                             r['item'].name.lower()))
    history = [{'t': t, 'label': ops.movement_label(t),
                'sign': '−' if t.type in StockTransaction.OUT_TYPES else '+',
                'qty': _qty(t.quantity)}
               for t in StockTransaction.objects.filter(branch__in=branches)
               .select_related('item', 'supplier', 'created_by', 'branch')[:40]]
    shopping = ops.shopping_list(branches, items, levels)
    for r in shopping:
        r['qty'], r['buy'] = _qty(r['qty']), _qty(r['buy'])
    menu_items = list(MenuItem.objects.filter(is_available=True)
                      .order_by('name').values('id', 'name'))
    with_recipe = (MenuItem.objects.filter(is_available=True,
                                           ingredients__isnull=False)
                   .distinct().count())
    ctx.update({
        'rows': rows, 'branches_shown': branches,
        'many': len(branches) > 1,
        'menu_items': menu_items,
        'no_recipe': len(menu_items) - with_recipe,
        'suppliers': list(Supplier.objects.all()),
        'history': history,
        'shopping': shopping,
        'shopping_cost': sum(r['cost'] or 0 for r in shopping),
        'stock_value': ops.stock_value(items, levels),
        'waste_cost': ops.waste_this_month(branches),
        'categories': StockItem.CATEGORY_CHOICES,
        'can_edit_shared': p.sees_all_branches,
        'can_transfer': p.sees_all_branches and len(branches) > 1,
        'ops_branches': [],
    })
    return render(request, 'staff_inventory.html', ctx)


def _asset_fields(request, status):
    category = request.POST.get('category')
    if category not in dict(Asset.CATEGORY_CHOICES):
        category = Asset.CATEGORY_OTHER
    new_status = request.POST.get('status')
    if new_status not in dict(Asset.STATUS_CHOICES):
        new_status = status
    every = request.POST.get('service_every_months', '').strip()
    every = min(120, int(every)) if every.isdigit() else 0
    bought = _date_or_none(request.POST.get('purchase_date'))
    due = _date_or_none(request.POST.get('next_service'))
    if every and due is None:
        due = ops.add_months(timezone.localdate(), every)
    text = lambda key, n: request.POST.get(key, '').strip()[:n]
    return {
        'name': text('name', 80), 'category': category, 'status': new_status,
        'brand_model': text('brand_model', 80),
        'serial_number': text('serial_number', 80),
        'purchase_date': bought,
        'purchase_cost': _usd_to_cents(request.POST.get('purchase_cost', '').strip()),
        'warranty_until': _date_or_none(request.POST.get('warranty_until')),
        'location': text('location', 120), 'notes': text('notes', 300),
        'service_every_months': every, 'next_service': due,
    }


def _log_asset_event(asset, etype, when, cost, note, user):
    AssetEvent.objects.create(asset=asset, type=etype, event_date=when,
                              cost=cost, note=note, created_by=user)
    if cost:
        label = dict(AssetEvent.TYPE_CHOICES).get(etype, etype)
        Expense.objects.create(
            branch=asset.branch, amount=cost, created_by=user, spent_on=when,
            category=Expense.CATEGORY_MAINTENANCE,
            note=f'{asset.name}: {label}'[:200])


@staff_page
def staff_assets(request, p):
    """Equipment: what's broken, what's due, and its history."""
    if p.role == StaffProfile.ROLE_WAITER:
        return redirect('staff_orders')
    if not _can_manage_ops(p):
        messages.error(request, 'Admins and managers only')
        return redirect('staff_menu')
    ctx = page_context(request, p, 'assets')
    branches = (list(ctx['at_branches']) if p.sees_all_branches
                else [p.branch] if p.branch else [])
    allowed = {str(b.id): b for b in branches}
    today = timezone.localdate()

    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'add_asset':
            branch = (allowed.get(request.POST.get('branch'))
                      if p.sees_all_branches else p.branch)
            data = _asset_fields(request, Asset.STATUS_WORKING)
            if branch is None:
                messages.error(request, 'Choose a branch for this equipment')
            elif not data['name']:
                messages.error(request, 'Give the equipment a name')
            else:
                Asset.objects.create(branch=branch, **data)
                messages.success(request, f'“{data["name"]}” added')
            return redirect('staff_assets')
        asset = get_object_or_404(Asset.objects.select_related('branch'),
                                  pk=request.POST.get('asset_id'))
        if str(asset.branch_id) not in allowed:
            messages.error(request, 'That equipment belongs to another branch')
            return redirect('staff_assets')
        note = request.POST.get('note', '').strip()[:300]
        cost_raw = request.POST.get('cost', '').strip()
        cost = _usd_to_cents(cost_raw) if cost_raw else None
        when = _date_or_none(request.POST.get('event_date')) or today
        if cost_raw and cost is None:
            messages.error(request, 'Enter a valid cost')
        elif action == 'edit_asset':
            data = _asset_fields(request, asset.status)
            if not data['name']:
                messages.error(request, 'Give the equipment a name')
            else:
                for field, value in data.items():
                    setattr(asset, field, value)
                asset.save()
                messages.success(request, f'“{asset.name}” updated')
        elif action == 'delete_asset':
            if asset.events.exists():
                messages.error(request, f'Cannot delete “{asset.name}” — it has '
                                        'a history. Mark it retired instead.')
            else:
                messages.success(request, f'“{asset.name}” deleted')
                asset.delete()
        elif action == 'report_problem':
            if not note:
                messages.error(request, 'Say what is wrong')
            else:
                stopped = request.POST.get('stopped') == 'on'
                asset.status = (Asset.STATUS_OUT_OF_SERVICE if stopped
                                else Asset.STATUS_NEEDS_REPAIR)
                asset.save(update_fields=['status', 'updated_at'])
                _log_asset_event(asset, AssetEvent.TYPE_NOTE, today, None,
                                 f'Problem: {note}'[:300], p.user)
                messages.success(request, f'{asset.name}: problem reported')
        elif action == 'mark_fixed':
            if asset.status == Asset.STATUS_RETIRED:
                messages.error(request, f'“{asset.name}” is retired — '
                                        'set its condition back with the '
                                        'edit form instead.')
            else:
                asset.status = Asset.STATUS_WORKING
                asset.save(update_fields=['status', 'updated_at'])
                _log_asset_event(asset, AssetEvent.TYPE_REPAIR, when, cost,
                                 note or 'Fixed', p.user)
                messages.success(request, f'{asset.name}: working again')
        elif action == 'serviced':
            if asset.service_every_months:
                asset.next_service = ops.add_months(
                    when, asset.service_every_months)
            else:
                asset.next_service = None
            asset.save(update_fields=['next_service', 'updated_at'])
            _log_asset_event(asset, AssetEvent.TYPE_MAINTENANCE, when, cost,
                             note or 'Serviced', p.user)
            messages.success(request, f'{asset.name}: service recorded')
        elif action == 'add_event':
            etype = request.POST.get('type')
            if etype not in dict(AssetEvent.TYPE_CHOICES):
                messages.error(request, 'Choose an event type')
            else:
                _log_asset_event(asset, etype, when, cost, note, p.user)
                messages.success(request, f'{asset.name}: event logged')
        return redirect('staff_assets')

    assets = list(Asset.objects.filter(branch__in=branches)
                  .select_related('branch')
                  .annotate(repair_spend=Coalesce(Sum('events__cost'), 0))
                  .prefetch_related(
                      Prefetch('events',
                               AssetEvent.objects.select_related('created_by')[:6],
                               to_attr='recent_events')))
    for a in assets:
        a.flags = ops.asset_flags(a, today)
        a.broken = a.status in (Asset.STATUS_NEEDS_REPAIR,
                                Asset.STATUS_OUT_OF_SERVICE)
    assets.sort(key=lambda a: (a.status == Asset.STATUS_RETIRED, not a.flags,
                               a.name.lower()))
    live = [a for a in assets if a.status != Asset.STATUS_RETIRED]
    ctx.update({
        'assets': assets,
        'total': len(live),
        'broken': sum(a.broken for a in live),
        'service_due': sum(any('Service' in t for _, t in a.flags)
                           for a in live),
        'value': sum(a.purchase_cost or 0 for a in live),
        'repair_total': sum(a.repair_spend for a in assets),
        'many': len(branches) > 1,
        'form_branches': branches if p.sees_all_branches else [],
        'status_choices': Asset.STATUS_CHOICES,
        'category_choices': Asset.CATEGORY_CHOICES,
        'today': today,
    })
    return render(request, 'staff_assets.html', ctx)


# ---------- Team ----------

@staff_page
def staff_team(request, p):
    ctx = page_context(request, p, 'team')
    if p.role == StaffProfile.ROLE_WAITER or p.role == StaffProfile.ROLE_CASHIER:
        return redirect('staff_orders' if p.role == StaffProfile.ROLE_WAITER else 'staff_menu')
    qs = StaffProfile.objects.select_related('user', 'branch')
    if not p.sees_all_branches:
        qs = qs.filter(branch=p.branch)
    at = request.GET.get('at')
    if p.sees_all_branches and at and at != 'all':
        qs = qs.filter(branch_id=at)
    ctx['staff'] = [{
        'id': s.id, 'name': s.user.get_full_name() or s.user.username,
        'role': s.role, 'role_label': s.get_role_display(),
        'branch': s.branch_id,
        'branch_name': s.branch.name if s.branch else 'All branches',
        'on_shift': s.on_shift,
    } for s in qs]
    ctx['can_manage'] = p.role in (StaffProfile.ROLE_ADMIN,
                                   StaffProfile.ROLE_MANAGER)
    return render(request, 'staff_team.html', ctx)


@staff_page
def staff_member_new(request, p):
    if p.role not in (StaffProfile.ROLE_ADMIN, StaffProfile.ROLE_MANAGER):
        messages.error(request, 'Admins and managers only')
        return _back(request, 'team')
    is_manager = p.role == StaffProfile.ROLE_MANAGER
    if request.method == 'GET':
        ctx = page_context(request, p, 'team')
        ctx['is_manager'] = is_manager
        return render(request, 'staff_member_form.html', ctx)
    username = request.POST.get('username', '').strip()
    password = request.POST.get('password', '')
    name = request.POST.get('name', '').strip()
    role = request.POST.get('role')
    if not username or not password:
        messages.error(request, 'Username and password are required')
    elif len(password) < 6:
        messages.error(request, 'Password must be at least 6 characters')
    elif role not in dict(StaffProfile.ROLE_CHOICES):
        messages.error(request, 'Unknown role')
    elif is_manager and role == StaffProfile.ROLE_ADMIN:
        messages.error(request, 'Managers cannot create admins')
    elif User.objects.filter(username=username).exists():
        messages.error(request, 'That username is taken')
    else:
        if is_manager:
            branch = p.branch
            if branch is None:
                messages.error(request, 'No branch assigned to your account')
                return _back(request, 'team')
        elif role != StaffProfile.ROLE_ADMIN:
            branch = Branch.objects.filter(pk=request.POST.get('branch')).first()
            if branch is None:
                messages.error(request, 'Choose a branch for this staff member')
                return _back(request, 'team')
        else:
            branch = None
        first, _, last = name.partition(' ')
        user = User.objects.create_user(username=username, password=password,
                                        first_name=first, last_name=last)
        StaffProfile.objects.create(user=user, role=role, branch=branch)
        messages.success(request, f'{name or username} added')
    return _back(request, 'team')


@staff_page
def staff_member_edit(request, p, staff_id):
    """Admin edits a team member's details; an optional new password
    resets a forgotten one."""
    if p.role not in (StaffProfile.ROLE_ADMIN, StaffProfile.ROLE_MANAGER):
        messages.error(request, 'Admins and managers only')
        return _back(request, 'team')
    is_manager = p.role == StaffProfile.ROLE_MANAGER
    s = get_object_or_404(StaffProfile.objects.select_related('user', 'branch'),
                          pk=staff_id)
    if is_manager and (s.branch_id != p.branch_id
                       or s.role == StaffProfile.ROLE_ADMIN):
        messages.error(request, 'You can only manage staff in your own branch')
        return _back(request, 'team')
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        username = request.POST.get('username', '').strip()
        role = request.POST.get('role')
        password = request.POST.get('password', '')
        user = s.user
        error = None
        if not name or not username:
            error = 'Name and username are required'
        elif role not in dict(StaffProfile.ROLE_CHOICES):
            error = 'Unknown role'
        elif is_manager and role == StaffProfile.ROLE_ADMIN:
            error = 'Managers cannot assign the admin role'
        elif p.role == StaffProfile.ROLE_ADMIN and s.user_id == p.user_id \
                and role != StaffProfile.ROLE_ADMIN:
            error = "You can't remove your own admin role"
        elif User.objects.exclude(pk=user.pk).filter(username=username).exists():
            error = 'That username is taken'
        elif password and len(password) < 6:
            error = 'Password must be at least 6 characters'
        elif role != StaffProfile.ROLE_ADMIN and not is_manager and \
                not Branch.objects.filter(pk=request.POST.get('branch')).exists():
            error = 'Choose a branch for this staff member'
        if error:
            messages.error(request, error)
        else:
            first, _, last = name.partition(' ')
            user.first_name, user.last_name = first, last
            user.username = username
            if password:
                user.set_password(password)
            user.save()
            s.role = role
            s.branch = (p.branch if is_manager else
                        (Branch.objects.filter(pk=request.POST.get('branch')).first()
                         if role != StaffProfile.ROLE_ADMIN else None))
            s.on_shift = request.POST.get('on_shift') == 'on'
            s.save()
            messages.success(request, f'{name} updated'
                             + (' · password reset' if password else ''))
            return _back(request, 'team')
    ctx = page_context(request, p, 'team')
    ctx.update({
        'member': s,
        'm_name': s.user.get_full_name() or s.user.username,
        'm_username': s.user.username,
        'roles': ([r for r in StaffProfile.ROLE_CHOICES
                   if r[0] != StaffProfile.ROLE_ADMIN] if is_manager
                  else StaffProfile.ROLE_CHOICES),
        'is_manager': is_manager,
    })
    return render(request, 'staff_member_edit.html', ctx)


@require_POST
@staff_page
def staff_member_update(request, p, staff_id):
    if p.role not in (StaffProfile.ROLE_ADMIN, StaffProfile.ROLE_MANAGER):
        messages.error(request, 'Admins and managers only')
        return _back(request, 'team')
    is_manager = p.role == StaffProfile.ROLE_MANAGER
    s = get_object_or_404(StaffProfile, pk=staff_id)
    if is_manager and (s.branch_id != p.branch_id
                       or s.role == StaffProfile.ROLE_ADMIN):
        messages.error(request, 'You can only manage staff in your own branch')
        return _back(request, 'team')
    field = request.POST.get('field')
    if field == 'role' and s.user_id != p.user_id:
        role = request.POST.get('value')
        if role in dict(StaffProfile.ROLE_CHOICES) and \
                not (is_manager and role == StaffProfile.ROLE_ADMIN):
            s.role = role
            s.save(update_fields=['role'])
    elif field == 'branch':
        if is_manager:
            s.branch = p.branch
        else:
            value = request.POST.get('value')
            s.branch = Branch.objects.filter(pk=value).first() if value else None
        s.save(update_fields=['branch'])
    elif field == 'on_shift':
        s.on_shift = request.POST.get('value') == '1'
        s.save(update_fields=['on_shift'])
    return _back(request, 'team')


@require_POST
@staff_page
def staff_member_delete(request, p, staff_id):
    if p.role not in (StaffProfile.ROLE_ADMIN, StaffProfile.ROLE_MANAGER):
        messages.error(request, 'Admins and managers only')
        return _back(request, 'team')
    is_manager = p.role == StaffProfile.ROLE_MANAGER
    s = get_object_or_404(StaffProfile, pk=staff_id)
    if is_manager and (s.branch_id != p.branch_id
                       or s.role == StaffProfile.ROLE_ADMIN):
        messages.error(request, 'You can only manage staff in your own branch')
        return _back(request, 'team')
    if s.user_id == p.user_id:
        messages.error(request, "You can't delete your own account")
    elif s.role == StaffProfile.ROLE_ADMIN and not StaffProfile.objects.filter(
            role=StaffProfile.ROLE_ADMIN).exclude(pk=s.pk).exists():
        messages.error(request, 'Cannot delete the last admin')
    else:
        name = s.user.get_full_name() or s.user.username
        s.user.delete()
        messages.success(request, f'{name} deleted')
    return _back(request, 'team')


# ---------- Branches ----------

def _can_manage_branch(p, branch):
    """Admins manage every branch; managers only their own."""
    return (p.role == StaffProfile.ROLE_ADMIN or
            (p.role == StaffProfile.ROLE_MANAGER and p.branch_id == branch.id))


@staff_page
def staff_branches(request, p):
    ctx = page_context(request, p, 'branches')
    if p.role not in (StaffProfile.ROLE_ADMIN, StaffProfile.ROLE_MANAGER):
        return redirect('staff_orders')
    qs = Branch.objects.prefetch_related('tables')
    if p.role == StaffProfile.ROLE_MANAGER:
        qs = qs.filter(pk=p.branch_id)
    ctx['branches'] = qs
    ctx['can_add'] = p.role == StaffProfile.ROLE_ADMIN
    return render(request, 'staff_branches.html', ctx)


def _branch_fields(request):
    try:
        return {
            'name': request.POST.get('name', '').strip()[:60],
            'area': request.POST.get('area', '').strip()[:120],
            'open_hour': int(request.POST.get('open', 7)) % 24,
            'close_hour': int(request.POST.get('close', 23)) % 24,
            'late_hour': int(request.POST.get('late', 1)) % 24,
            'paused': request.POST.get('paused') == 'on',
            'hidden': request.POST.get('hidden') == 'on',
            'customer_ordering': request.POST.get('customer_ordering') == 'on',
            'phones': request.POST.get('phones', '').strip()[:120],
            'usd_to_slsh': Decimal(request.POST.get('usd_to_slsh') or '570'),
        }
    except (TypeError, ValueError, InvalidOperation):
        return None


@staff_page
def staff_branch_save(request, p, branch_id=None):
    if p.role not in (StaffProfile.ROLE_ADMIN, StaffProfile.ROLE_MANAGER):
        messages.error(request, 'Admins and managers only')
        return _back(request, 'branches')
    limited = p.role == StaffProfile.ROLE_MANAGER
    if limited:
        # Managers only ever touch their own branch.
        if p.branch_id is None:
            messages.error(request, 'No branch assigned to your account')
            return _back(request, 'branches')
        if branch_id is None:
            return redirect('staff_branch_save', branch_id=p.branch_id)
        if str(branch_id) != str(p.branch_id):
            messages.error(request, 'That branch is not yours')
            return _back(request, 'branches')
        branch_id = p.branch_id
    if request.method == 'GET':
        branch = get_object_or_404(Branch, pk=branch_id) if branch_id else None
        ctx = page_context(request, p, 'branches')
        ctx['branch'] = branch
        ctx['limited'] = limited
        ctx['tables'] = [{'table': t, 'token': customer.table_token(t)}
                         for t in branch.tables.all()] if branch else []
        ctx['taxes'] = list(branch.taxes.all()) if branch else []
        ctx['pay_merchants'] = ({m.name.lower(): m.merchant
                                 for m in branch.payment_methods.all()}
                                if branch else {})
        return render(request, 'staff_branch_form.html', ctx)
    if limited:
        # Managers may only change the exchange rate.
        branch = get_object_or_404(Branch, pk=branch_id)
        try:
            branch.usd_to_slsh = Decimal(request.POST.get('usd_to_slsh') or '570')
        except InvalidOperation:
            messages.error(request, 'Enter a valid exchange rate')
        else:
            branch.save(update_fields=['usd_to_slsh'])
            messages.success(request, f'{branch.name} exchange rate saved')
        return redirect('staff_branch_save', branch_id=branch.id)
    data = _branch_fields(request)
    if data is None or not data['name']:
        messages.error(request, 'Branch name is required')
        return _back(request, 'branches')
    if branch_id:
        b = get_object_or_404(Branch, pk=branch_id)
        for k, v in data.items():
            setattr(b, k, v)
        b.save()
        _save_branch_merchants(b, request.POST)
        messages.success(request, f'{b.name} saved')
    else:
        b = Branch.objects.create(**data)
        _save_branch_merchants(b, request.POST)
        messages.success(request, f'{data["name"]} added')
    return _back(request, 'branches')


# Default USSD templates per payment method (merchant + amount are
# placeholders filled at pay time). Zaad covers USD; eDahab has a
# separate *223* template for Somaliland Shilling payments.
PAY_METHOD_DEFAULTS = {
    'zaad': ('*883*{merchant}*{amount}#', '*223*{merchant}*{amount}#'),
    'edahab': ('*883*{merchant}*{amount}#', '*223*{merchant}*{amount}#'),
}
PAY_METHOD_NAMES = {'zaad': 'Zaad', 'edahab': 'eDahab'}


def _save_branch_merchants(branch, post):
    """Every branch gets one Zaad and one eDahab payment method; the
    branch form edits each method's merchant number."""
    for key, (tpl, tpl_slsh) in PAY_METHOD_DEFAULTS.items():
        pm, _ = PaymentMethod.objects.get_or_create(
            branch=branch, name=PAY_METHOD_NAMES[key],
            defaults={'ussd_template': tpl, 'ussd_template_slsh': tpl_slsh,
                      'enabled': key == 'zaad'})
        pm.merchant = post.get(f'merchant_{key}', '').strip()[:20]
        if pm.merchant:
            pm.enabled = True      # a configured merchant goes live
        pm.save(update_fields=['merchant', 'enabled'])


def _branch_or_404(branch_id):
    return get_object_or_404(Branch, pk=branch_id)


@require_POST
@staff_page
def staff_table_add(request, p, branch_id):
    branch = _branch_or_404(branch_id)
    if not _can_manage_branch(p, branch):
        messages.error(request, 'Admins and branch managers only')
        return _back(request, 'branches')
    label = request.POST.get('label', '').strip()[:20]
    if label:
        BranchTable.objects.get_or_create(branch=branch, label=label)
        messages.success(request, f'Table {label} added to {branch.name}')
    return redirect('staff_branch_save', branch_id=branch.id)


@require_POST
@staff_page
def staff_table_delete(request, p, branch_id, table_id):
    table = get_object_or_404(BranchTable, pk=table_id, branch_id=branch_id)
    if not _can_manage_branch(p, table.branch):
        messages.error(request, 'Admins and branch managers only')
        return _back(request, 'branches')
    label = table.label
    table.delete()
    messages.success(request, f'Table {label} deleted')
    return redirect('staff_branch_save', branch_id=branch_id)


@require_POST
@staff_page
def staff_tax_add(request, p, branch_id):
    if p.role != StaffProfile.ROLE_ADMIN:
        messages.error(request, 'Admins only')
        return _back(request, 'branches')
    branch = _branch_or_404(branch_id)
    name = request.POST.get('name', '').strip()[:40]
    try:
        percent = Decimal(request.POST.get('percent') or '0')
    except InvalidOperation:
        percent = Decimal('0')
    if name and 0 < percent <= 100:
        BranchTax.objects.create(branch=branch, name=name, percent=percent)
        messages.success(request, f'{name} tax added to {branch.name}')
    else:
        messages.error(request, 'Enter a tax name and a percent between 0 and 100')
    return redirect('staff_branch_save', branch_id=branch.id)


@require_POST
@staff_page
def staff_tax_delete(request, p, branch_id, tax_id):
    if p.role != StaffProfile.ROLE_ADMIN:
        messages.error(request, 'Admins only')
        return _back(request, 'branches')
    tax = get_object_or_404(BranchTax, pk=tax_id, branch_id=branch_id)
    name = tax.name
    tax.delete()
    messages.success(request, f'{name} tax deleted')
    return redirect('staff_branch_save', branch_id=branch_id)


@staff_page
def staff_table_qr(request, p, branch_id, table_id):
    """SVG QR code that opens the menu with this table pre-selected."""
    table = get_object_or_404(BranchTable, pk=table_id, branch_id=branch_id)
    if not _can_manage_branch(p, table.branch):
        return redirect('staff_orders')
    url = request.build_absolute_uri(f'/menu/?t={customer.table_token(table)}')
    return HttpResponse(customer.qr_svg(url), content_type='image/svg+xml')


@staff_page
def staff_branch_qr_sheet(request, p, branch_id):
    """Printable sheet with every table QR code for one branch."""
    branch = _branch_or_404(branch_id)
    if not _can_manage_branch(p, branch):
        return redirect('staff_orders')
    tables = [{'table': t, 'token': customer.table_token(t)}
              for t in branch.tables.all()]
    return render(request, 'staff_branch_qr.html', {'branch': branch,
                                                    'tables': tables})
