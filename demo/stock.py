"""All stock changes go through here, so every change has a history record."""
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum

from .models import (MenuItem, MenuItemIngredient, Order, StockLevel,
                     StockTransaction)


class NotEnoughStock(Exception):
    pass


@transaction.atomic
def move(branch, item, type, qty, allow_negative=False, **extra):
    StockLevel.objects.get_or_create(branch=branch, item=item)
    level = StockLevel.objects.select_for_update().get(branch=branch, item=item)
    out = type in StockTransaction.OUT_TYPES
    new = level.quantity + (-qty if out else qty)
    if out and new < 0 and not allow_negative:
        raise NotEnoughStock(f'Only {level.quantity.normalize():f} {item.unit} of {item.name} left')
    level.quantity = new
    level.save(update_fields=['quantity', 'updated_at'])
    return StockTransaction.objects.create(
        branch=branch, item=item, type=type, quantity=qty, **extra)


def _recorded(order):
    """{stock item id: net quantity already taken for this order}."""
    net = {}
    for row in (StockTransaction.objects.filter(order=order)
                .values('item_id', 'type').annotate(q=Sum('quantity'))):
        sign = 1 if row['type'] in StockTransaction.OUT_TYPES else -1
        net[row['item_id']] = net.get(row['item_id'], 0) + sign * row['q']
    return net


def _needed(order):
    sold = {}
    for line in order.lines or []:
        sold[line.get('id')] = sold.get(line.get('id'), 0) + int(line.get('qty') or 1)
    need = {}
    for use in (MenuItemIngredient.objects.filter(item__slug__in=sold)
                .select_related('item', 'stock_item')):
        qty, _ = need.get(use.stock_item_id, (Decimal('0'), None))
        need[use.stock_item_id] = (qty + use.quantity * sold[use.item.slug],
                                   use.stock_item)
    return need


@transaction.atomic
def sync_order(order):
    """Take only what hasn't been taken yet (safe to call repeatedly).
    A sale is never blocked: a negative level means the count needs fixing."""
    if order.status == Order.STATUS_CANCELLED:
        return
    done = _recorded(order)
    for item_id, (qty, item) in _needed(order).items():
        extra = qty - done.get(item_id, 0)
        if extra > 0:
            move(order.branch, item, StockTransaction.TYPE_USAGE, extra,
                 allow_negative=True, order=order, note=f'Order #{order.number}')


@transaction.atomic
def return_order(order):
    """Put stock back for an order cancelled before preparation started."""
    from .models import StockItem
    for item_id, qty in _recorded(order).items():
        if qty > 0:
            move(order.branch, StockItem.objects.get(pk=item_id),
                 StockTransaction.TYPE_ADJUSTMENT_IN, qty, order=order,
                 note=f'Order #{order.number} cancelled')
