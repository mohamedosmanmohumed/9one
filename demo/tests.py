import json

from django.contrib.auth.models import User
from django.test import TestCase

from . import customer
from .models import (Branch, BranchTable, CustomerState, MenuItem, Order,
                     OrderFeedback, SiteFeedback, StaffProfile)


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.branch = Branch.objects.create(name='Main')
        cls.table = BranchTable.objects.create(branch=cls.branch, label='1')
        cls.latte = MenuItem.objects.create(
            slug='latte', name='Latte', category='Coffee', kind='drink',
            price=300, opt='milk')
        cls.cake = MenuItem.objects.create(
            slug='cake', name='Cake', category='Cakes', kind='food', price=150)

    def scan(self, client=None):
        (client or self.client).get(
            '/menu/?t=' + customer.table_token(self.table))

    def api(self, path, **body):
        return self.client.post(f'/api/{path}', json.dumps(body),
                                content_type='application/json')

    def add(self, slug, **body):
        return self.api('cart/add', id=slug, **body)

    def me(self):
        return CustomerState.objects.get(
            token=self.client.session[customer.SESSION_CUSTOMER])

    def staff(self, role=StaffProfile.ROLE_CASHIER, on_shift=True):
        user = User.objects.create_user(f'{role}-{on_shift}', password='pw-123456')
        StaffProfile.objects.create(user=user, role=role, branch=self.branch,
                                    on_shift=on_shift)
        client = self.client_class()
        client.force_login(user)
        return client

    def place(self, *slugs):
        self.scan()
        for slug in slugs:
            self.add(slug)
        self.assertEqual(self.api('cart/checkout').status_code, 200)
        return Order.objects.latest('number')


class CartTests(Base):
    def test_first_line_can_be_changed_and_removed(self):
        self.scan()
        self.add('latte')
        self.add('cake')
        self.assertEqual(self.api('cart/update', i=0, qty=3).json()['count'], 4)
        self.assertEqual(self.api('cart/remove', i=0).json()['count'], 1)

    def test_bad_input_and_made_up_options_are_ignored(self):
        self.scan()
        data = self.add('latte', qty='lots',
                        choice={'Milk': 'FREE GOLD', 'x': 'y'}).json()
        self.assertEqual(data['lines'][0]['choice'], {'Milk': 'Whole'})
        self.assertEqual(self.api('cart/update', i='a').status_code, 404)

    def test_lines_stay_aligned_when_an_item_leaves_the_menu(self):
        self.scan()
        self.add('latte')
        self.add('cake')
        MenuItem.objects.filter(slug='latte').update(is_available=False)
        data = self.client.get('/api/cart').json()
        self.assertTrue(data['notice'])
        self.assertEqual(self.api('cart/remove', i=0).json()['count'], 0)


class PaymentTests(Base):
    def test_paying_twice_is_harmless_and_no_rewards_are_offered(self):
        order = self.place('latte')
        cashier = self.staff()
        cashier.post(f'/staff/orders/{order.number}/paid/')
        cashier.post(f'/staff/orders/{order.number}/paid/')
        order.refresh_from_db()
        self.assertTrue(order.paid)
        self.assertNotContains(self.client.get('/order/'), 'points')
        self.assertNotContains(self.client.get('/menu/'), 'reward')


class OrderTests(Base):
    def test_receipt_keeps_the_price_that_was_charged(self):
        order = self.place('latte')
        MenuItem.objects.filter(slug='latte').update(price=900, name='New')
        page = self.staff().get(f'/staff/orders/{order.number}/receipt/')
        self.assertEqual(page.context['lines'][0]['unit'], 300)
        self.assertEqual(page.context['lines'][0]['name'], 'Latte')
        self.assertEqual(page.context['discount'], 0)

    def test_double_tap_does_not_skip_a_stage(self):
        order = self.place('latte')
        cashier = self.staff()
        for _ in range(2):
            cashier.post(f'/staff/orders/{order.number}/advance/', {'from': 0})
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_BREWING)

    def test_cancel_closes_the_order(self):
        order = self.place('latte')
        cashier = self.staff()
        cashier.post(f'/staff/orders/{order.number}/cancel/')
        cashier.post(f'/staff/orders/{order.number}/advance/')
        cashier.post(f'/staff/orders/{order.number}/paid/')
        order.refresh_from_db()
        self.assertEqual((order.status, order.paid),
                         (Order.STATUS_CANCELLED, False))
        self.assertContains(self.client.get('/order/'), 'Cancelled.')
        board = cashier.get('/staff/orders/')
        self.assertEqual(board.context['kpis']['orders'], 0)
        self.assertContains(board, 'Cancelled')

    def test_paid_order_and_waiter_cannot_cancel(self):
        order = self.place('latte')
        waiter = self.staff(StaffProfile.ROLE_WAITER)
        waiter.post(f'/staff/orders/{order.number}/cancel/')
        cashier = self.staff()
        cashier.post(f'/staff/orders/{order.number}/paid/')
        cashier.post(f'/staff/orders/{order.number}/cancel/')
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_NEW)

    def test_extras_reopen_a_ready_order_and_keep_old_prices(self):
        order = self.place('latte')
        Order.objects.filter(pk=order.pk).update(status=Order.STATUS_READY)
        MenuItem.objects.filter(slug='latte').update(price=900,
                                                     is_available=False)
        waiter = self.staff(StaffProfile.ROLE_WAITER)
        waiter.get(f'/staff/order/?table={self.table.pk}')
        waiter.get(f'/staff/order/?add={order.pk}')
        waiter.post('/staff/order/add/', {'item': 'cake'})
        waiter.post('/staff/order/submit/')
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_BREWING)
        self.assertEqual(order.total, 450)
        self.assertEqual(len(order.lines), 2)


class AccessTests(Base):
    def test_strangers_cannot_open_or_rate_an_order(self):
        order = self.place('latte')
        url = f'/pay/{order.number}/'
        self.assertEqual(self.client.get(url).status_code, 200)
        stranger = self.client_class()
        self.assertEqual(stranger.get(url).status_code, 404)
        self.assertEqual(stranger.post(url + 'feedback/',
                                       {'rating': 1}).status_code, 404)
        self.assertFalse(OrderFeedback.objects.exists())
        key = customer.pay_key(order.number)          # receipt QR
        self.assertEqual(stranger.get(f'{url}?k={key}').status_code, 200)

    def test_no_redirects_off_site(self):
        evil = 'https://evil.example/'
        order = self.place('latte')
        for url in ('/branch/', f'/pay/{order.number}/feedback/'):
            response = self.client.post(url, {'next': evil})
            self.assertNotIn('evil.example', response['Location'])

    def test_off_shift_staff_see_a_message_not_a_loop(self):
        client = self.staff(on_shift=False)
        response = client.get('/staff/orders/', follow=True)
        self.assertContains(response, 'You are off shift')


class FeedbackTests(Base):
    def test_general_feedback_is_collected_from_any_page(self):
        self.scan()
        r = self.client.post('/feedback/', {
            'rating': '5', 'text': 'Loved the cardamom latte',
            'page': '/menu/', 'next': '/menu/'})
        self.assertEqual(r.status_code, 302)
        fb = SiteFeedback.objects.get()
        self.assertEqual((fb.rating, fb.text, fb.page),
                         (5, 'Loved the cardamom latte', '/menu/'))
        self.assertEqual(fb.branch, self.branch)

    def test_feedback_requires_text(self):
        self.client.post('/feedback/', {'text': '   ', 'next': '/'})
        self.assertFalse(SiteFeedback.objects.exists())

    def test_feedback_dialog_is_on_customer_pages(self):
        self.assertContains(self.client.get('/menu/'), 'feedback-dialog')

    def test_staff_overview_shows_general_feedback(self):
        SiteFeedback.objects.create(rating=4, text='Great coffee',
                                    page='/', branch=self.branch)
        admin = self.staff(StaffProfile.ROLE_ADMIN)
        self.assertContains(admin.get('/staff/overview/'), 'Great coffee')


class PageTests(Base):
    def test_default_options_are_marked_selected(self):
        page = self.client.get('/menu/')
        self.assertContains(page, 'data-value="Whole" data-extra="0" aria-pressed="true"')
        self.assertNotContains(page, 'aria-pressed="True"')

    def test_public_pages_load(self):
        for url in ('/', '/menu/', '/order/', '/staff/login/'):
            self.assertEqual(self.client.get(url).status_code, 200, url)
