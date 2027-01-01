"""Seed sample branches, menu, staff and orders: python manage.py seed"""
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from demo.models import (Branch, BranchTable, MenuCategory, MenuItem, Order,
                         StaffProfile)

DRINK_CATEGORIES = {'Hot Coffee', 'Iced Coffee', 'Espresso',
                    'Tea & Cold Drinks'}

MENU = [
    ('latte', '9ONE Signature Latte', 'Hot Coffee', 21, 'milk', 'cup', '#B9854F', 'Double shot, silky milk and a touch of date syrup.'),
    ('flat', 'Flat White', 'Hot Coffee', 19, 'milk', 'cup', '#9C6B3E', 'Ristretto shots under a thin, glossy layer of milk.'),
    ('saffron', 'Saffron Cardamom Latte', 'Hot Coffee', 24, 'milk', 'cup', '#D29A3C', 'Espresso and milk infused with saffron and cardamom.'),
    ('v60', 'V60 Pour Over', 'Hot Coffee', 22, 'none', 'cup', '#5B3420', 'Single-origin filter coffee, brewed by hand.'),
    ('spanish', 'Iced Spanish Latte', 'Iced Coffee', 23, 'milk', 'glass', '#C8975F', 'Sweet condensed milk and espresso over ice.'),
    ('cold', 'Slow Cold Brew', 'Iced Coffee', 20, 'none', 'glass', '#4A2A19', 'Steeped for 18 hours. Smooth and low in acidity.'),
    ('mocha', 'Iced Mocha', 'Iced Coffee', 24, 'milk', 'glass', '#7A4A30', 'Dark chocolate, espresso and cold milk.'),
    ('espresso', 'Espresso', 'Espresso', 12, 'shot', 'demi', '#4A2716', 'Our house blend: cocoa, caramel and a long finish.'),
    ('cortado', 'Cortado', 'Espresso', 16, 'shot', 'demi', '#A9713F', 'Equal parts espresso and warm milk.'),
    ('macchiato', 'Espresso Macchiato', 'Espresso', 15, 'shot', 'demi', '#6E3F22', 'A shot marked with a spoon of milk foam.'),
    ('croissant', 'Butter Croissant', 'Pastries', 14, 'warm', 'croissant', '#D99A45', 'Layered, flaky and baked each morning.'),
    ('cinnamon', 'Cinnamon Roll', 'Pastries', 18, 'warm', 'roll', '#B9742F', 'Soft swirl with a light cream glaze.'),
    ('cake', 'Pistachio Cake', 'Pastries', 26, 'warm', 'cake', '#A7B86A', 'Moist sponge with pistachio cream.'),
    ('cookie', 'Date and Walnut Cookie', 'Pastries', 11, 'warm', 'cookie', '#B98046', 'Chewy centre, crisp edge.'),
    ('mint', 'Fresh Mint Tea', 'Tea & Cold Drinks', 14, 'none', 'cup', '#A8B45A', 'Black tea with a generous bunch of mint.'),
    ('matcha', 'Iced Matcha Latte', 'Tea & Cold Drinks', 25, 'milk', 'glass', '#8DAA52', 'Stone-ground matcha whisked into cold milk.'),
    ('hibiscus', 'Hibiscus Cooler', 'Tea & Cold Drinks', 18, 'none', 'glass', '#A8324A', 'Tart, floral and caffeine free.'),
    ('lemon', 'Mint Lemonade', 'Tea & Cold Drinks', 17, 'none', 'glass', '#C9C956', 'Pressed lemon, blended mint and crushed ice.'),
]


def make_user(username, password, full_name, role, branch):
    user, created = User.objects.get_or_create(username=username)
    if created:
        user.set_password(password)
    first, _, last = full_name.partition(' ')
    user.first_name, user.last_name = first, last
    user.save()
    profile, _ = StaffProfile.objects.get_or_create(user=user)
    profile.role = role
    profile.branch = branch
    profile.save()
    return profile


class Command(BaseCommand):
    help = 'Create demo branches, menu, staff and orders'

    def handle(self, *args, **opts):
        b1, _ = Branch.objects.get_or_create(name='Olaya', defaults={
            'area': 'Address to be confirmed', 'open_hour': 7, 'close_hour': 23, 'late_hour': 1})
        b2, _ = Branch.objects.get_or_create(name='Al Nakheel', defaults={
            'area': 'Address to be confirmed', 'open_hour': 8, 'close_hour': 0, 'late_hour': 2})

        for b in (b1, b2):
            for n in range(1, 6):
                BranchTable.objects.get_or_create(branch=b, label=str(n))

        for slug, name, cat, price, opt, art, color, desc in MENU:
            MenuItem.objects.get_or_create(slug=slug, defaults={
                'name': name, 'category': cat, 'price': price * 100, 'opt': opt,
                'kind': 'drink' if cat in DRINK_CATEGORIES else 'food',
                'art': art, 'color': color, 'description': desc})
        for cat in MenuItem.objects.values_list('category', flat=True).distinct():
            MenuCategory.objects.get_or_create(name=cat)

        make_user('owner', '9one-owner', 'Noura Al-Otaibi', StaffProfile.ROLE_ADMIN, None)
        make_user('maya', '9one-maya', 'Maya Haddad', StaffProfile.ROLE_MANAGER, b1)
        make_user('noura', '9one-noura', 'Noura Saleh', StaffProfile.ROLE_CASHIER, b1)
        make_user('khalid', '9one-khalid', 'Khalid Faris', StaffProfile.ROLE_WAITER, b2)

        if not Order.objects.exists():
            now = timezone.now()
            items = {i.slug: i for i in MenuItem.objects.all()}
            specs = [
                (1045, 26, b1, 'Faisal', 2, [('v60', {}, 1), ('cake', {}, 1)]),
                (1046, 14, b2, 'Noura', 1, [('spanish', {}, 2)]),
                (1047, 9, b2, 'Khalid', 0, [('flat', {'Milk': 'Oat'}, 1), ('cookie', {}, 1)]),
                (1044, 70, b1, 'Reem', 3, [('latte', {}, 2), ('cinnamon', {}, 1)]),
            ]
            for no, mins, branch, customer, status, lines in specs:
                order_lines = [{'id': slug, 'choice': choice, 'qty': qty,
                                'unit': items[slug].price,
                                'name': items[slug].name}
                               for slug, choice, qty in lines]
                total = sum(l['unit'] * l['qty'] for l in order_lines)
                Order.objects.create(number=no, branch=branch, customer=customer,
                                     status=status, lines=order_lines, total=total,
                                     created_at=now - timedelta(minutes=mins))

        self.stdout.write(self.style.SUCCESS(
            'Seeded. Logins: owner/9one-owner (admin), maya/9one-maya (manager, Olaya), '
            'noura/9one-noura (cashier, Olaya), khalid/9one-khalid (waiter, Al Nakheel)'))
