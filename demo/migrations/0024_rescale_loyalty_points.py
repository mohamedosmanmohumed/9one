from django.db import migrations
from django.db.models import F


def rescale(apps, schema_editor):
    """Points used to be counted in cents (100 per $1); they are now 10 per $1."""
    apps.get_model('demo', 'CustomerState').objects.update(points=F('points') / 10)


class Migration(migrations.Migration):
    dependencies = [('demo', '0023_order_discount')]
    operations = [migrations.RunPython(rescale, migrations.RunPython.noop)]
