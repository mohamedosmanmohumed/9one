# Consolidates the legacy per-size pizza rows (chicken-pizza-small etc.)
# into single menu items backed by MenuItemSize variants, and clears the
# obsolete 'size' opt value so option buttons are strictly data-driven.
import re

from django.db import migrations

PIZZAS = {
    'chicken-pizza': 'Chicken Pizza',
    'fish-pizza': 'Fish Pizza',
    'tuna-pizza': 'Tuna Pizza',
    'meat-pizza': 'Meat Pizza',
    'hawaiian-pizza': 'Hawaiian Pizza',
    'margherita-pizza': 'Margherita Pizza',
}
SIZES = [('S', 'small'), ('M', 'medium'), ('L', 'large')]
FALLBACK_PRICES = {
    'meat-pizza': {'S': 600, 'M': 900, 'L': 1200},
}
DEFAULT_PRICES = {'S': 500, 'M': 800, 'L': 1000}


def consolidate_pizzas(apps, schema_editor):
    MenuItem = apps.get_model('demo', 'MenuItem')
    MenuItemSize = apps.get_model('demo', 'MenuItemSize')

    for slug, name in PIZZAS.items():
        variants = {}
        for label, suffix in SIZES:
            row = MenuItem.objects.filter(slug=f'{slug}-{suffix}').first()
            if row is not None:
                variants[label] = row
        prices = FALLBACK_PRICES.get(slug, DEFAULT_PRICES)
        base_price = next((v.price for k, v in variants.items() if k == 'S'),
                          prices['S'])
        description = ''
        if 'S' in variants:
            description = re.sub(r'\s*(Small|Medium|Large) size\.\s*$', '.',
                                 variants['S'].description or '').strip()

        item, _ = MenuItem.objects.update_or_create(
            slug=slug,
            defaults={
                'name': name,
                'category': 'Pizza',
                'price': base_price,
                'description': description,
                'art': 'pizza',
                'opt': 'none',
                'is_available': True,
            })
        MenuItemSize.objects.filter(item=item).delete()
        for sort, (label, _) in enumerate(SIZES):
            MenuItemSize.objects.create(
                item=item, label=label, sort=sort,
                price=(variants[label].price if label in variants
                       else prices[label]))

    # Retire the legacy per-size rows but keep them for order history.
    MenuItem.objects.filter(
        slug__regex=r'-(small|medium|large)$', category='Pizza'
    ).update(is_available=False)

    # 'size' is no longer a valid opt — sizes come from MenuItemSize rows.
    MenuItem.objects.filter(opt='size').update(opt='none')


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('demo', '0004_alter_menuitem_opt_menuitemsize'),
    ]

    operations = [
        migrations.RunPython(consolidate_pizzas, noop),
    ]
