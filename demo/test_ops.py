import datetime
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone

from .models import (Asset, Branch, Expense, MenuCategory, MenuItem,
                     StaffProfile, StockItem, StockLevel, StockTransaction)
from .ops import add_months


class OpsTests(TestCase):
    def setUp(self):
        self.a = Branch.objects.create(name='Alpha')
        self.b = Branch.objects.create(name='Bravo')
        self.owner = self.login('owner', 'admin', None)
        self.manager = self.login('manager', 'manager', self.a)
        self.milk = StockItem.objects.create(name='Milk', unit='L',
                                             low_stock=5, par_level=20)

    def login(self, name, role, branch):
        user = User.objects.create_user(name, password='x')
        StaffProfile.objects.create(user=user, role=role, branch=branch)
        client = self.client_class()
        client.force_login(user)
        return client

    def stock(self, client, action, **data):
        return client.post('/staff/inventory/', {
            'action': action, 'item_id': self.milk.id, **data})

    def qty(self, branch):
        level = StockLevel.objects.filter(branch=branch, item=self.milk).first()
        return level.quantity if level else None

    def equip(self, client, action, asset, **data):
        return client.post('/staff/assets/', {
            'action': action, 'asset_id': asset.id, **data})

    def test_count_records_only_the_difference(self):
        self.stock(self.manager, 'count', counted='8')
        self.stock(self.manager, 'count', counted='3')
        self.stock(self.manager, 'count', counted='')
        self.assertEqual(self.qty(self.a), Decimal('3'))
        self.assertEqual(StockTransaction.objects.count(), 2)

    def test_owner_sees_both_branches_manager_only_theirs(self):
        page = self.owner.get('/staff/inventory/')
        self.assertEqual(len(page.context['rows'][0]['cells']), 2)
        self.assertEqual([r['buy'] for r in page.context['shopping']], [20, 20])
        page = self.manager.get('/staff/inventory/')
        self.assertNotContains(page, 'Bravo')
        self.stock(self.manager, 'count', counted='9', branch=self.b.id)
        self.assertIsNone(self.qty(self.b))

    def test_only_owner_moves_stock_and_never_more_than_there_is(self):
        self.stock(self.owner, 'count', counted='10', branch=self.a.id)
        move = {'branch': self.a.id, 'to': self.b.id, 'quantity': '4'}
        self.stock(self.manager, 'transfer', **move)
        self.assertIsNone(self.qty(self.b))
        self.stock(self.owner, 'transfer', **move)
        self.stock(self.owner, 'transfer', **{**move, 'quantity': '99'})
        self.assertEqual((self.qty(self.a), self.qty(self.b)), (6, 4))

    def test_unit_is_locked_once_there_is_history(self):
        self.stock(self.owner, 'count', counted='2', branch=self.a.id)
        self.stock(self.owner, 'edit_item', name='Milk', unit='ml', active='on')
        self.milk.refresh_from_db()
        self.assertEqual(self.milk.unit, 'L')

    def test_report_fix_and_service(self):
        machine = Asset.objects.create(branch=self.a, name='Espresso machine',
                                       service_every_months=3)
        self.equip(self.manager, 'report_problem', machine, note='Leaks',
                   stopped='on')
        self.assertContains(self.owner.get('/staff/overview/'), 'Not working')
        self.equip(self.manager, 'mark_fixed', machine, cost='25')
        self.equip(self.manager, 'serviced', machine, event_date='2027-01-31')
        machine.refresh_from_db()
        self.assertEqual(machine.status, Asset.STATUS_WORKING)
        self.assertEqual(machine.next_service, datetime.date(2027, 4, 30))
        self.assertEqual(Expense.objects.get().amount, 2500)
        self.assertEqual(machine.events.count(), 3)

    def test_manager_cannot_touch_another_branch(self):
        fridge = Asset.objects.create(branch=self.b, name='Fridge')
        self.equip(self.manager, 'report_problem', fridge, note='x')
        fridge.refresh_from_db()
        self.assertEqual(fridge.status, Asset.STATUS_WORKING)

    def test_overdue_service_is_flagged(self):
        Asset.objects.create(
            branch=self.a, name='Grinder',
            next_service=timezone.localdate() - datetime.timedelta(days=1))
        self.assertContains(self.manager.get('/staff/assets/'), 'Service overdue')

    def test_month_end(self):
        self.assertEqual(add_months(datetime.date(2026, 11, 30), 3),
                         datetime.date(2027, 2, 28))

    def test_only_real_pictures_upload(self):
        MenuCategory.objects.create(name='Tea')
        self.owner.post('/staff/menu/new/', {
            'name': 'Bad', 'price': '3', 'cat': 'Tea',
            'thumbnail': SimpleUploadedFile('x.html', b'<script>1</script>')})
        self.assertFalse(MenuItem.objects.get(name='Bad').thumbnail)
