"""Small JSON endpoints for the cart drawer and favorites (pages are
server-rendered; these only handle dynamic cart/fav state)."""
import json

from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from . import customer
from .models import MenuItem, Order
from .staff_views import staff_profile


def jbody(request):
    try:
        data = json.loads(request.body or b'{}')
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def to_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def err(message, status=400):
    return JsonResponse({'error': message}, status=status)


def cart_payload(request):
    branch = customer.current_branch(request)
    removed = customer.prune_cart(request)
    totals = customer.cart_totals(request, branch)
    lines = totals['lines']
    block = ''
    if branch is not None and branch.paused:
        block = f'{branch.name} is not taking online orders right now. Choose another branch.'
    elif branch is not None and not branch.customer_ordering:
        block = f'{branch.name} is browse-only right now — our staff can take your order.'
    gone = next((l for l in lines if l['sold_out']), None)
    if gone:
        block = f'{gone["name"]} is sold out at {branch.name}. Remove it or change branch.'
    count = sum(l['qty'] for l in lines)
    table = customer.current_table(request)
    return {
        'count': count,
        'table': ({'label': table.label, 'branch': table.branch.name}
                  if table else None),
        'branch': {'id': branch.id, 'name': branch.name} if branch else None,
        'lines': [{**{k: l[k] for k in ('id', 'name', 'cat', 'choice', 'choice_text',
                                       'qty', 'unit', 'total')},
                   'art': _art_for(l['id'])} for l in lines],
        'subtotal': totals['subtotal'],
        'tax': totals['tax'],
        'total': totals['total'],
        'block': block,
        'notice': ('Something in your order is no longer on the menu, '
                   'so we removed it.' if removed else ''),
    }


def _art_for(slug):
    from .templatetags.menu_extras import menu_art
    item = MenuItem.objects.filter(slug=slug).first()
    return str(menu_art(item)) if item else ''


@require_GET
def api_cart(request):
    return JsonResponse(cart_payload(request))


def require_table(request):
    """Orders are only allowed from a scanned table QR code."""
    if customer.current_table(request) is None:
        return err('Scan the QR code on your table to place an order', 403)
    return None


@require_POST
def api_cart_add(request):
    blocked = require_table(request)
    if blocked:
        return blocked
    d = jbody(request)
    item = MenuItem.objects.filter(slug=d.get('id'), is_available=True).first()
    if item is None:
        return err('Item not found', 404)
    branch = customer.current_branch(request)
    if branch is not None and (branch.paused or not branch.customer_ordering):
        return err(f'{branch.name} is not taking online orders right now.', 409)
    qty = max(1, min(20, to_int(d.get('qty'), 1)))
    if not customer.add_to_cart(request, item.slug, d.get('choice') or {}, qty, branch):
        return err('That item is sold out', 409)
    return JsonResponse(cart_payload(request))


@require_POST
def api_cart_update(request):
    d = jbody(request)
    cart = customer.get_cart(request)
    i = to_int(d.get('i'), -1)
    if not 0 <= i < len(cart):
        return err('Item not found', 404)
    qty = to_int(d.get('qty'), 0)
    if qty < 1:
        cart.pop(i)
    else:
        cart[i]['qty'] = min(20, qty)
    customer.save_cart(request, cart)
    return JsonResponse(cart_payload(request))


@require_POST
def api_cart_remove(request):
    d = jbody(request)
    cart = customer.get_cart(request)
    i = to_int(d.get('i'), -1)
    if 0 <= i < len(cart):
        cart.pop(i)
    customer.save_cart(request, cart)
    return JsonResponse(cart_payload(request))


@require_POST
def api_cart_checkout(request):
    blocked = require_table(request)
    if blocked:
        return blocked
    branch = customer.current_branch(request)
    if customer.prune_cart(request):
        return err('Something in your order is no longer on the menu. '
                   'Check your order and send it again.', 409)
    order, message = customer.checkout(request, branch)
    if order is None:
        return err(message)
    messages.success(request, f'Order #{order.number} placed — see you at {order.branch.name}.')
    return JsonResponse({'ok': True, 'number': order.number,
                         'url': '/order/'})


@require_GET
def api_order_track(request):
    """Live order-tracking payload for the customer's /order/ page."""
    from .views import tracking_data
    rows, _table = tracking_data(request)
    return JsonResponse({'orders': rows})


@require_GET
def api_staff_orders_ping(request):
    """Order numbers currently on the staff board, for the sound alert."""
    p = staff_profile(request)
    if p is None or not p.on_shift:
        return err('Forbidden', 403)
    at = request.session.get('staff_at', 'all')
    if p.sees_all_branches and at == 'all':
        qs = Order.objects.all()
    elif p.sees_all_branches:
        qs = Order.objects.filter(branch_id=at)
    else:
        qs = Order.objects.filter(branch=p.branch)
    numbers = list(qs.exclude(status__in=Order.CLOSED)
                   .values_list('number', flat=True))
    return JsonResponse({'orders': numbers})


@require_POST
def api_branch(request):
    d = jbody(request)
    if customer.set_branch(request, d.get('id')):
        return JsonResponse({'ok': True})
    return err('Unknown branch', 404)


@require_POST
def api_favorite(request):
    d = jbody(request)
    slug = d.get('id')
    item = MenuItem.objects.filter(slug=slug, is_available=True).first()
    if item is None:
        return err('Item not found', 404)
    cust = customer.get_customer(request)
    favs = list(cust.favorites or [])
    if slug in favs:
        favs.remove(slug)
    else:
        favs.append(slug)
    cust.favorites = favs
    cust.save(update_fields=['favorites'])
    return JsonResponse({'ok': True, 'fav': slug in favs})
