import datetime
import random

from django.contrib import messages
from django.db.models import Q
from django.utils import timezone
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import customer
from .models import MenuCategory, MenuItem, Order, OrderFeedback

TRACK_STEPS = ['Order received', 'Being prepared', 'Ready', 'Enjoy!']


def tracking_data(request):
    """Serializable order-tracking rows for the customer: only their own
    orders (session token), limited to live ones plus anything finished
    in the last 2 hours — no table-mates' orders, no old history."""
    cust = customer.get_customer(request)
    recent_done = timezone.now() - datetime.timedelta(hours=2)
    live = Q(status__lt=Order.STATUS_DONE) | Q(created_at__gte=recent_done)
    orders = list(Order.objects
                  .filter(customer_token=cust.token)
                  .filter(live)
                  .select_related('branch', 'table')
                  .order_by('-created_at')[:5])
    table = customer.current_table(request)
    items = {i.slug: i for i in MenuItem.objects.all()}
    rows = []
    for o in orders:
        actors = o.actors or {}
        steps = []
        for i, label in enumerate(TRACK_STEPS):
            rec = actors.get(str(i)) or {}
            by = rec.get('by') if isinstance(rec, dict) else rec
            raw_at = rec.get('at') if isinstance(rec, dict) else None
            when = None
            if raw_at:
                try:
                    when = datetime.datetime.fromisoformat(raw_at)
                except ValueError:
                    pass
            if i == 0 or o.status == Order.STATUS_DONE or o.status > i:
                state = 'done'
            elif o.status == i:
                state = 'current'
            else:
                state = 'todo'
            steps.append({'label': label, 'state': state,
                          'by': by or '',
                          'at': when.isoformat() if when else None,
                          'at_label': when.strftime('%H:%M') if when else ''})
        lines = [{'qty': l.get('qty', 1),
                  'name': items[l['id']].name if l.get('id') in items
                  else 'Removed item',
                  'choice': ', '.join((l.get('choice') or {}).values())}
                 for l in o.lines]
        done = sum(1 for s in steps if s['state'] == 'done')
        has_now = any(s['state'] == 'current' for s in steps)
        fill = 100 if done == len(TRACK_STEPS) else round(
            (done + (0.5 if has_now else 0)) / len(TRACK_STEPS) * 100)
        rows.append({'id': o.id, 'number': o.number, 'status': o.status,
                     'paid': o.paid, 'total': float(o.total) / 100,
                     'created': o.created_at.isoformat(),
                     'created_label': o.created_at.strftime('%d %b, %H:%M'),
                     'branch': o.branch.name if o.branch else '',
                     'table': o.table.label if o.table else '',
                     'fill': fill, 'items': lines, 'steps': steps})
    return rows, table


def page_not_found(request, rest=''):
    """Catch-all for URLs that match nothing — always shows the branded
    404 page, even while DEBUG=True (which would otherwise show Django's
    technical page)."""
    return render(request, '404_claude.html', status=404)


def order_track(request):
    """Customer order tracking page. The JS polls /api/order/track for
    live updates; this render is the no-JS fallback."""
    rows, table = tracking_data(request)
    return render(request, 'track.html', {'rows': rows, 'table': table})


def _cards(request):
    """Menu items decorated for templates: option groups, defaults, stock."""
    branch = customer.current_branch(request)
    cust = customer.get_customer(request)
    milk = (cust.profile or {}).get('milk') or 'Whole'
    sold_out = customer.sold_out_slugs(branch)
    favs = set(cust.favorites or [])
    cards = []
    for item in MenuItem.objects.filter(is_available=True).prefetch_related('sizes'):
        choice = customer.default_choice(item, milk)
        cards.append({
            'item': item,
            'groups': customer.option_groups(item),
            'choice': choice,
            'price': customer.unit_price(item, choice),
            'sold_out': item.slug in sold_out,
            'fav': item.slug in favs,
        })
    present = {c['item'].category for c in cards}
    ordered = [mc.name for mc in MenuCategory.objects.all()
               if mc.name in present]
    extra = sorted(present - set(ordered))
    categories = ['All'] + ordered + extra
    return {'branch': branch, 'cards': cards, 'categories': categories,
            'open_status': customer.open_status(branch),
            'table': customer.current_table(request)}


def home(request):
    ctx = _cards(request)
    ctx['signatures'] = random.sample(ctx['cards'], min(4, len(ctx['cards'])))
    return render(request, 'home.html', ctx)


def menu(request):
    # A table QR scan lands here as /menu/?t=<signed token>; store it in the
    # session (and switch to that table's branch), then drop the param.
    token = request.GET.get('t')
    if token:
        table_id = customer.table_id_from_token(token)
        if table_id and customer.set_table(request, table_id):
            messages.success(request, 'Table selected — your order will be '
                                    'linked to it.')
        else:
            messages.error(request, 'That table code is invalid or has expired.')
        return redirect('menu')
    return render(request, 'menu.html', _cards(request))


def pay(request, number):
    """Customer payment page: pick a mobile-money method and currency,
    get the USSD code (e.g. *883*517777*11*50#) to dial or scan."""
    order = get_object_or_404(Order, number=number)
    if order.paid:
        return render(request, 'pay.html', {'order': order, 'paid': True})
    branch = order.branch
    methods = customer.payment_methods_for(branch)
    currency = request.GET.get('cur')
    if currency not in ('USD', 'SLSH'):
        currency = 'USD'
    mid = request.GET.get('m', '')
    method = next((m for m in methods if str(m.id) == mid), None)
    ussd = tel = None
    if method is not None:
        template = method.ussd_template
        if currency == 'SLSH' and method.ussd_template_slsh:
            template = method.ussd_template_slsh
        merchant = method.merchant or branch.merchant
        ussd = customer.ussd_code(template, merchant,
                                  order.total, currency, branch.usd_to_slsh)
        tel = 'tel:' + ussd.replace('#', '%23')
    slsh_total = f'{customer.slsh_rounded(order.total, branch.usd_to_slsh):,.0f}'
    return render(request, 'pay.html', {
        'order': order, 'branch': branch, 'methods': methods, 'currency': currency,
        'method': method, 'ussd': ussd, 'tel': tel,
        'merchant': branch.merchant, 'rate': branch.usd_to_slsh,
        'tax_names': ', '.join(t['name'] for t in order.tax_lines),
        'slsh_total': slsh_total,
    })


@require_POST
def pay_feedback(request, number):
    """Star rating + comment left from the pay page."""
    order = get_object_or_404(Order, number=number)
    try:
        rating = int(request.POST.get('rating') or 0)
    except (TypeError, ValueError):
        rating = 0
    text = request.POST.get('text', '').strip()[:500]
    if 1 <= rating <= 5:
        OrderFeedback.objects.update_or_create(
            order=order, defaults={'rating': rating, 'text': text})
        messages.success(request, 'Thanks for your feedback!')
    nxt = request.POST.get('next') or f'/pay/{order.number}/'
    sep = '&' if '?' in nxt else '?'
    return redirect(f'{nxt}{sep}fb=1')


@require_POST
def branch_select(request):
    customer.set_branch(request, request.POST.get('branch'))
    return redirect(request.POST.get('next') or 'menu')


@require_POST
def favorite_toggle(request, slug):
    """Non-JS fallback for the heart button (a small POST form)."""
    cust = customer.get_customer(request)
    favs = list(cust.favorites or [])
    if MenuItem.objects.filter(slug=slug, is_available=True).exists():
        if slug in favs:
            favs.remove(slug)
        else:
            favs.append(slug)
        cust.favorites = favs
        cust.save(update_fields=['favorites'])
    return redirect(request.META.get('HTTP_REFERER') or 'menu')
