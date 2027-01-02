"""Plain-language summaries of stock and equipment for managers and owners.

Nothing here writes to the database; quantities still change only through
`stock.move`.
"""
import calendar
import datetime
from decimal import Decimal

from django.utils import timezone

from .models import Asset, Order, StockItem, StockLevel, StockTransaction

ZERO = Decimal('0')
SOON_DAYS = 30

# worst first
STATUS = {
    'negative': ('Check count', 'bg-red-100 text-red-600'),
    'out': ('Out', 'bg-red-100 text-red-600'),
    'low': ('Order soon', 'bg-amber-100 text-amber-700'),
    'ok': ('OK', 'bg-forest/10 text-forest'),
    'none': ('Not counted', 'bg-line text-muted'),
}
RANK = list(STATUS)


def status_of(qty, minimum):
    """`qty` is None when the branch has never had this item."""
    if qty is None:
        return 'out' if minimum else 'none'
    if qty < 0:
        return 'negative'
    if qty == 0:
        return 'out'
    return 'low' if minimum and qty <= minimum else 'ok'


def to_buy(item, qty):
    """How much to order to fill back up (twice the minimum if no target)."""
    target = item.par_level or item.low_stock * 2
    return max(ZERO, target - max(qty or ZERO, ZERO))


def levels_for(branches):
    return {(l.branch_id, l.item_id): l.quantity
            for l in StockLevel.objects.filter(branch__in=branches)}


def shopping_list(branches, items, levels):
    rows = []
    for branch in branches:
        for item in items:
            if not item.active or not item.low_stock:
                continue
            qty = levels.get((branch.id, item.id), ZERO)
            buy = to_buy(item, qty)
            if qty <= item.low_stock and buy > 0:
                rows.append({'branch': branch, 'item': item, 'qty': qty,
                             'buy': buy,
                             'cost': round(buy * item.unit_cost)
                             if item.unit_cost else None})
    return rows


def stock_value(items, levels):
    costs = {i.id: i.unit_cost or 0 for i in items}
    return round(sum(max(q, ZERO) * costs.get(item_id, 0)
                     for (_, item_id), q in levels.items()))


def waste_this_month(branches):
    start = timezone.localtime().replace(day=1, hour=0, minute=0, second=0,
                                         microsecond=0)
    rows = (StockTransaction.objects
            .filter(branch__in=branches, type=StockTransaction.TYPE_WASTE,
                    created_at__gte=start).select_related('item'))
    return round(sum(t.quantity * (t.item.unit_cost or 0) for t in rows))


def movement_label(t):
    if t.order_id:
        return 'Sold' if t.type == StockTransaction.TYPE_USAGE else 'Returned'
    if t.note.startswith('Stock count'):
        return 'Count correction'
    if t.note.startswith('Moved '):
        return 'Moved'
    return {'purchase': 'Delivery', 'usage': 'Used', 'waste': 'Thrown away',
            'adjustment_in': 'Added', 'adjustment_out': 'Removed'}[t.type]


def add_months(day, months):
    y, m = divmod(day.month - 1 + months, 12)
    year, month = day.year + y, m + 1
    return datetime.date(year, month,
                         min(day.day, calendar.monthrange(year, month)[1]))


def asset_flags(asset, today=None):
    """[(css class, text)] explaining why a piece of equipment needs a look."""
    today = today or timezone.localdate()
    soon = today + datetime.timedelta(days=SOON_DAYS)
    red, amber = 'bg-red-100 text-red-600', 'bg-amber-100 text-amber-700'
    flags = []
    if asset.status == Asset.STATUS_RETIRED:
        return flags
    if asset.status == Asset.STATUS_OUT_OF_SERVICE:
        flags.append((red, 'Not working'))
    elif asset.status == Asset.STATUS_NEEDS_REPAIR:
        flags.append((amber, 'Needs repair'))
    if asset.next_service:
        if asset.next_service < today:
            flags.append((red, 'Service overdue'))
        elif asset.next_service <= soon:
            flags.append((amber, 'Service due soon'))
    if asset.warranty_until and today <= asset.warranty_until <= soon:
        flags.append((amber, 'Warranty ending'))
    return flags


def attention(branches):
    """Everything a manager or owner should act on today."""
    items = list(StockItem.objects.filter(active=True))
    levels = levels_for(branches)
    rows = []
    for branch in branches:
        for item in items:
            qty = levels.get((branch.id, item.id))
            state = status_of(qty, item.low_stock)
            if state in ('negative', 'out', 'low'):
                shown = f'{(qty or ZERO).normalize():f} {item.unit} left'
                rows.append({'css': STATUS[state][1], 'tag': STATUS[state][0],
                             'title': item.name,
                             'detail': f'{branch.name} · {shown}',
                             'url': 'staff_inventory'})
    for a in (Asset.objects.filter(branch__in=branches)
              .select_related('branch')):
        for css, text in asset_flags(a):
            rows.append({'css': css, 'tag': text, 'title': a.name,
                         'detail': a.branch.name, 'url': 'staff_assets'})
    for o in (Order.objects.filter(branch__in=branches, paid=False,
                                   status=Order.STATUS_DONE)
              .select_related('branch')[:20]):
        rows.append({'css': 'bg-red-100 text-red-600', 'tag': 'Not paid',
                     'title': f'Order #{o.number}',
                     'detail': f'{o.branch.name} · served, ${o.total / 100:,.2f}',
                     'url': 'staff_orders'})
    rows.sort(key=lambda r: 'red' not in r['css'])
    return rows
