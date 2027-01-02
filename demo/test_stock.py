from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase

from .models import *


class StockTests(TestCase):
    def setUp(self):
        self.b = Branch.objects.create(name='A')
        u = User.objects.create_user('m', password='x')
        StaffProfile.objects.create(user=u, role='manager', branch=self.b)
        self.client.force_login(u)
        self.beans = StockItem.objects.create(name='Beans', unit='kg')
        item = MenuItem.objects.create(slug='l', name='Latte', category='c', price=300)
        MenuItemIngredient.objects.create(item=item, stock_item=self.beans,
                                          quantity=Decimal('0.018'))

    def txn(self, **kw):
        data = dict(action='transaction', item_id=self.beans.id,
                    type='purchase', quantity='10', **{})
        data.update(kw)
        return self.client.post('/staff/inventory/', data)

    def level(self):
        return StockLevel.objects.get(item=self.beans).quantity

    def sell(self):
        self.client.post('/staff/order/add/', {'item': 'l', 'qty': '5'})
        self.client.post('/staff/order/submit/', {})
        return Order.objects.get()

    def test_sale_deducts_once_and_cancel_returns(self):
        self.txn(cost='80')
        order = self.sell()
        order.save()
        self.assertEqual(self.level(), Decimal('9.910'))
        self.client.post(f'/staff/orders/{order.number}/cancel/')
        self.assertEqual(self.level(), Decimal('10.000'))

    def test_purchase_sets_cost_and_expense(self):
        self.txn(cost='80')
        self.txn(cost='100')
        self.beans.refresh_from_db()
        self.assertEqual(self.beans.unit_cost, 900)
        self.assertEqual(sum(e.amount for e in Expense.objects.all()), 18000)

    def test_bad_input_changes_nothing(self):
        self.txn()
        for bad in ({'cost': '-5'}, {'quantity': 'NaN'},
                    {'type': 'usage', 'quantity': '999'}):
            self.assertEqual(self.txn(**bad).status_code, 302)
        self.assertEqual(self.level(), Decimal('10.000'))
        self.assertEqual(StockTransaction.objects.count(), 1)

    def test_manager_has_no_shared_edit_forms(self):
        page = self.client.get('/staff/inventory/').content.decode()
        for action in ('edit_item', 'delete_item', 'add_recipe', 'remove_recipe'):
            self.assertNotIn(f'value="{action}"', page)
