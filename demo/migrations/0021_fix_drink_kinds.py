from django.db import migrations


DRINK_CATEGORIES = {
    'Fresh Juice', 'Hibiscus', 'Hot Coffee', 'Hot Tea', 'Iced Coffee',
    'Iced Tea', 'Mojitos', 'Signature Refreshers', 'Tea & Cold Drinks',
}


def fix_drink_kinds(apps, schema_editor):
    MenuItem = apps.get_model('demo', 'MenuItem')
    for item in MenuItem.objects.filter(category__in=DRINK_CATEGORIES):
        if item.kind != 'drink':
            item.kind = 'drink'
            item.save(update_fields=['kind'])


class Migration(migrations.Migration):

    dependencies = [
        ('demo', '0020_menucategory_menuitem_kind'),
    ]

    operations = [
        migrations.RunPython(fix_drink_kinds, migrations.RunPython.noop),
    ]
