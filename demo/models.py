from decimal import Decimal

from django.contrib.auth.models import User
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone


class Branch(models.Model):
    name = models.CharField(max_length=60)
    area = models.CharField(max_length=120, blank=True)
    open_hour = models.PositiveSmallIntegerField(default=7)    # 24h clock
    close_hour = models.PositiveSmallIntegerField(default=23)
    late_hour = models.PositiveSmallIntegerField(default=1)     # Thu/Fri close
    hidden = models.BooleanField(default=False)                 # hidden from customers
    paused = models.BooleanField(default=False)                 # not taking orders
    customer_ordering = models.BooleanField(default=True)        # customers may self-order
    phones = models.CharField(max_length=120, blank=True,
                              help_text="Contact numbers shown on receipts, e.g. 0638833831 · +252 568385")
    merchant = models.CharField(max_length=20, default='517777',
                                help_text="Mobile-money merchant number for USSD payments")
    usd_to_slsh = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('570'),
                                      help_text="Exchange rate: 1 USD = this many SLSH")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.name


class MenuItem(models.Model):
    KIND_FOOD = 'food'
    KIND_DRINK = 'drink'
    KIND_CHOICES = [(KIND_FOOD, 'Food'), (KIND_DRINK, 'Drink')]

    slug = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=80)
    category = models.CharField(max_length=40)
    kind = models.CharField(max_length=10, choices=KIND_CHOICES,
                            default=KIND_DRINK)
    price = models.PositiveIntegerField()
    description = models.CharField(max_length=250, blank=True)
    image = models.URLField(max_length=500, blank=True, help_text="URL to 4K thumbnail image")
    thumbnail = models.ImageField(upload_to='menu/', blank=True,
                                  help_text="Uploaded thumbnail image")
    is_featured = models.BooleanField(default=False)
    is_available = models.BooleanField(default=True)
    art = models.CharField(max_length=20, default='cup')
    color = models.CharField(max_length=10, default='#B9854F')
    opt = models.CharField(max_length=20, default='none',
                           help_text="Non-size option set (milk, shot, warm) or 'none'")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.name

    @property
    def has_sizes(self):
        return bool(self.sizes.all())


class MenuItemSize(models.Model):
    """A size variant with its own absolute price (in cents).

    If an item has any size rows, the storefront shows a size selector;
    otherwise it shows only the item's single `price`.
    """
    item = models.ForeignKey(MenuItem, on_delete=models.CASCADE, related_name='sizes')
    label = models.CharField(max_length=20)                # e.g. 'S', 'Small'
    price = models.PositiveIntegerField()                  # cents
    sort = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['sort', 'id']

    def __str__(self):
        return f'{self.item.name} {self.label}'


class MenuCategory(models.Model):
    """Categories admins/managers register before using them on menu items."""
    name = models.CharField(max_length=40, unique=True)
    sort = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['sort', 'name']

    def __str__(self):
        return self.name


class BranchTax(models.Model):
    """A named percentage tax applied to orders at a branch (VAT, levy…).
    Each tax is calculated on the order subtotal; a branch can
    have any number of them."""
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name='taxes')
    name = models.CharField(max_length=40)
    percent = models.DecimalField(max_digits=5, decimal_places=2)
    sort = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['sort', 'id']

    def __str__(self):
        return f'{self.branch.name} · {self.name} {self.percent}%'


class Expense(models.Model):
    """A daily operating expense recorded by a branch (admin sees all
    branches, a manager only their own)."""
    CATEGORY_SUPPLIES = 'supplies'
    CATEGORY_INGREDIENTS = 'ingredients'
    CATEGORY_UTILITIES = 'utilities'
    CATEGORY_RENT = 'rent'
    CATEGORY_SALARIES = 'salaries'
    CATEGORY_MAINTENANCE = 'maintenance'
    CATEGORY_MARKETING = 'marketing'
    CATEGORY_OTHER = 'other'
    CATEGORY_CHOICES = [
        (CATEGORY_SUPPLIES, 'Supplies'),
        (CATEGORY_INGREDIENTS, 'Ingredients'),
        (CATEGORY_UTILITIES, 'Utilities'),
        (CATEGORY_RENT, 'Rent'),
        (CATEGORY_SALARIES, 'Salaries'),
        (CATEGORY_MAINTENANCE, 'Maintenance'),
        (CATEGORY_MARKETING, 'Marketing'),
        (CATEGORY_OTHER, 'Other'),
    ]

    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name='expenses')
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES,
                                default=CATEGORY_OTHER)
    custom_category = models.CharField(max_length=40, blank=True,
                                       help_text="Free text when category is 'Other'")
    amount = models.PositiveIntegerField()          # cents
    note = models.CharField(max_length=200, blank=True)
    spent_on = models.DateField(default=timezone.localdate)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True,
                                   blank=True, related_name='expenses')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-spent_on', '-created_at']

    def __str__(self):
        return f'{self.branch.name} · {self.get_category_display()} {self.amount / 100:.2f}'


class Stock(models.Model):
    """Per-branch sold-out flag for a menu item."""
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name='stock')
    item = models.ForeignKey(MenuItem, on_delete=models.CASCADE, related_name='stock')
    sold_out = models.BooleanField(default=False)

    class Meta:
        unique_together = ('branch', 'item')


class Supplier(models.Model):
    """A supplier the cafe buys stock from."""
    name = models.CharField(max_length=80)
    phone = models.CharField(max_length=40, blank=True)
    notes = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class StockItem(models.Model):
    """A stock-keeping unit: ingredient, supply, packaging, cleaning item…"""
    CATEGORY_INGREDIENTS = 'ingredients'
    CATEGORY_SUPPLIES = 'supplies'
    CATEGORY_PACKAGING = 'packaging'
    CATEGORY_CLEANING = 'cleaning'
    CATEGORY_OTHER = 'other'
    CATEGORY_CHOICES = [
        (CATEGORY_INGREDIENTS, 'Ingredients'),
        (CATEGORY_SUPPLIES, 'Supplies'),
        (CATEGORY_PACKAGING, 'Packaging'),
        (CATEGORY_CLEANING, 'Cleaning'),
        (CATEGORY_OTHER, 'Other'),
    ]

    name = models.CharField(max_length=80)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES,
                                default=CATEGORY_OTHER)
    unit = models.CharField(max_length=20, default='pcs',
                            help_text="e.g. kg, L, pcs, box, pack")
    unit_cost = models.PositiveIntegerField(null=True, blank=True,
                                            help_text="Cost per unit in cents")
    low_stock = models.DecimalField(max_digits=12, decimal_places=3,
                                    default=0)   # reorder at or below this
    par_level = models.DecimalField(max_digits=12, decimal_places=3,
                                    default=0)   # fill back up to this
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class StockLevel(models.Model):
    """Current on-hand quantity of a stock item at one branch."""
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE,
                               related_name='stock_levels')
    item = models.ForeignKey(StockItem, on_delete=models.CASCADE,
                             related_name='stock_levels')
    quantity = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('branch', 'item')


class StockTransaction(models.Model):
    """A stock movement: purchase in, usage/waste out, or manual adjustment."""
    TYPE_PURCHASE = 'purchase'
    TYPE_USAGE = 'usage'
    TYPE_WASTE = 'waste'
    TYPE_ADJUSTMENT_IN = 'adjustment_in'
    TYPE_ADJUSTMENT_OUT = 'adjustment_out'
    TYPE_CHOICES = [
        (TYPE_PURCHASE, 'Purchase'),
        (TYPE_USAGE, 'Usage'),
        (TYPE_WASTE, 'Waste'),
        (TYPE_ADJUSTMENT_IN, 'Stock in'),
        (TYPE_ADJUSTMENT_OUT, 'Stock out'),
    ]
    OUT_TYPES = {TYPE_USAGE, TYPE_WASTE, TYPE_ADJUSTMENT_OUT}

    branch = models.ForeignKey(Branch, on_delete=models.CASCADE,
                               related_name='stock_transactions')
    item = models.ForeignKey(StockItem, on_delete=models.PROTECT,
                             related_name='stock_transactions')
    supplier = models.ForeignKey(Supplier, on_delete=models.SET_NULL,
                                 null=True, blank=True,
                                 related_name='stock_transactions')
    type = models.CharField(max_length=20, choices=TYPE_CHOICES,
                            default=TYPE_PURCHASE)
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    cost = models.PositiveIntegerField(null=True, blank=True,
                                       help_text="Total cost in cents")
    note = models.CharField(max_length=200, blank=True)
    order = models.ForeignKey('Order', on_delete=models.SET_NULL, null=True,
                              blank=True, related_name='stock_moves')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True,
                                   blank=True, related_name='stock_transactions')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.branch.name} · {self.item.name} {self.get_type_display()}'


class MenuItemIngredient(models.Model):
    """Recipe link: how much of a stock item one menu item uses."""
    item = models.ForeignKey(MenuItem, on_delete=models.CASCADE,
                             related_name='ingredients')
    stock_item = models.ForeignKey(StockItem, on_delete=models.CASCADE,
                                   related_name='recipe_uses')
    quantity = models.DecimalField(max_digits=10, decimal_places=3)

    class Meta:
        unique_together = ('item', 'stock_item')


class Asset(models.Model):
    """Equipment, furniture and other assets operated by a branch."""
    STATUS_WORKING = 'working'
    STATUS_NEEDS_REPAIR = 'needs_repair'
    STATUS_OUT_OF_SERVICE = 'out_of_service'
    STATUS_RETIRED = 'retired'
    STATUS_CHOICES = [
        (STATUS_WORKING, 'Working'),
        (STATUS_NEEDS_REPAIR, 'Needs repair'),
        (STATUS_OUT_OF_SERVICE, 'Out of service'),
        (STATUS_RETIRED, 'Retired'),
    ]
    CATEGORY_EQUIPMENT = 'equipment'
    CATEGORY_FURNITURE = 'furniture'
    CATEGORY_ELECTRONICS = 'electronics'
    CATEGORY_KITCHEN = 'kitchen'
    CATEGORY_OTHER = 'other'
    CATEGORY_CHOICES = [
        (CATEGORY_EQUIPMENT, 'Equipment'),
        (CATEGORY_FURNITURE, 'Furniture'),
        (CATEGORY_ELECTRONICS, 'Electronics'),
        (CATEGORY_KITCHEN, 'Kitchen'),
        (CATEGORY_OTHER, 'Other'),
    ]

    branch = models.ForeignKey(Branch, on_delete=models.CASCADE,
                               related_name='assets')
    name = models.CharField(max_length=80)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES,
                                default=CATEGORY_OTHER)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES,
                              default=STATUS_WORKING)
    brand_model = models.CharField(max_length=80, blank=True)
    serial_number = models.CharField(max_length=80, blank=True)
    purchase_date = models.DateField(null=True, blank=True)
    purchase_cost = models.PositiveIntegerField(null=True, blank=True,
                                                help_text="Cost in cents")
    warranty_until = models.DateField(null=True, blank=True)
    service_every_months = models.PositiveSmallIntegerField(default=0)
    next_service = models.DateField(null=True, blank=True)
    location = models.CharField(max_length=120, blank=True)
    notes = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f'{self.branch.name} · {self.name}'


class AssetEvent(models.Model):
    """Maintenance, repair, inspection or note logged against an asset."""
    TYPE_MAINTENANCE = 'maintenance'
    TYPE_REPAIR = 'repair'
    TYPE_INSPECTION = 'inspection'
    TYPE_NOTE = 'note'
    TYPE_CHOICES = [
        (TYPE_MAINTENANCE, 'Maintenance'),
        (TYPE_REPAIR, 'Repair'),
        (TYPE_INSPECTION, 'Inspection'),
        (TYPE_NOTE, 'Note'),
    ]

    asset = models.ForeignKey(Asset, on_delete=models.PROTECT,
                              related_name='events')
    type = models.CharField(max_length=20, choices=TYPE_CHOICES,
                            default=TYPE_NOTE)
    event_date = models.DateField(default=timezone.localdate)
    cost = models.PositiveIntegerField(null=True, blank=True,
                                       help_text="Cost in cents")
    note = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True,
                                   blank=True, related_name='asset_events')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-event_date', '-created_at']

    def __str__(self):
        return f'{self.asset.name} · {self.get_type_display()}'


class BranchTable(models.Model):
    """A dine-in table at a branch; each gets its own QR code."""
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name='tables')
    label = models.CharField(max_length=20)   # e.g. '1', 'T2', 'Patio 3'

    class Meta:
        ordering = ['label']
        unique_together = ('branch', 'label')

    def __str__(self):
        return f'{self.branch.name} · Table {self.label}'


class StaffProfile(models.Model):
    ROLE_ADMIN = 'admin'
    ROLE_MANAGER = 'manager'
    ROLE_CASHIER = 'cashier'
    ROLE_WAITER = 'waiter'
    ROLE_CHOICES = [
        (ROLE_ADMIN, 'Admin (owner)'),
        (ROLE_MANAGER, 'Manager'),
        (ROLE_CASHIER, 'Cashier'),
        (ROLE_WAITER, 'Waiter'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default=ROLE_WAITER)
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True,
                               related_name='staff')
    on_shift = models.BooleanField(default=True)
    phone = models.CharField(max_length=30, blank=True)

    def __str__(self):
        return f'{self.user.get_full_name() or self.user.username} ({self.get_role_display()})'

    @property
    def sees_all_branches(self):
        return self.role == self.ROLE_ADMIN


class Order(models.Model):
    STATUS_NEW = 0
    STATUS_BREWING = 1
    STATUS_READY = 2
    STATUS_DONE = 3
    STATUS_CANCELLED = 4
    CLOSED = (STATUS_DONE, STATUS_CANCELLED)   # nothing left to prepare

    number = models.PositiveIntegerField(unique=True)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name='orders')
    table = models.ForeignKey('BranchTable', on_delete=models.SET_NULL, null=True,
                              blank=True, related_name='orders')
    customer = models.CharField(max_length=80, blank=True)
    customer_token = models.CharField(max_length=64, blank=True, db_index=True)
    status = models.PositiveSmallIntegerField(default=0)
    lines = models.JSONField(default=list)   # [{id, choice, qty, unit, name}]
    total = models.PositiveIntegerField(default=0)
    tax = models.PositiveIntegerField(default=0)      # total tax portion of total, cents
    tax_lines = models.JSONField(default=list)        # [{name, percent, amount}]
    paid = models.BooleanField(default=False)   # cashier collected payment
    actors = models.JSONField(default=dict, blank=True)
    # {stage: {'by': staff name, 'at': iso ts}} — who moved the order
    # (0 = taken by staff, 1 = started preparing, 2 = marked ready,
    # 3 = handed over). Customers see this on the tracking page.
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Order #{self.number}'


class PaymentMethod(models.Model):
    """A mobile-money option (Zaad, eDahab…) shown on the pay page.
    USSD templates use {merchant} and {amount} placeholders; the amount
    is pre-formatted with '*' as the decimal separator (e.g. 11*50).
    `branch` empty means the method is offered at every branch."""
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, null=True, blank=True,
                               related_name='payment_methods')
    name = models.CharField(max_length=40)
    merchant = models.CharField(max_length=20, blank=True,
                                help_text="Merchant number for this method; empty = use the branch's")
    ussd_template = models.CharField(
        max_length=120,
        help_text="USD payments, e.g. *883*{merchant}*{amount}#")
    ussd_template_slsh = models.CharField(
        max_length=120, blank=True,
        help_text="SLSH payments; empty = same as the USD template")
    enabled = models.BooleanField(default=True)
    sort = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['sort', 'id']

    def __str__(self):
        return self.name


class OrderFeedback(models.Model):
    """Customer feedback left on the payment page (rating + comment)."""
    order = models.OneToOneField(Order, on_delete=models.CASCADE,
                                 related_name='feedback')
    rating = models.PositiveSmallIntegerField()      # 1-5 stars
    text = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Order #{self.order.number} · {self.rating}/5'


class SiteFeedback(models.Model):
    """General feedback left from any customer page (not tied to an order)."""
    rating = models.PositiveSmallIntegerField(null=True, blank=True)  # 1-5
    text = models.CharField(max_length=500)
    page = models.CharField(max_length=200, blank=True)
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True,
                               blank=True, related_name='site_feedback')
    customer_token = models.CharField(max_length=64, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Site feedback {self.pk} · {self.created_at:%Y-%m-%d}'


class CustomerState(models.Model):
    """Guest customer identity + saved choices, keyed by a session token."""
    token = models.CharField(max_length=64, unique=True)
    profile = models.JSONField(default=dict)    # {name, email, milk}
    favorites = models.JSONField(default=list)  # menu item slugs
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Customer {self.token[:8]}'


@receiver(post_save, sender=Order)
def _deduct_stock(sender, instance, raw=False, **kwargs):
    if not raw:
        from .stock import sync_order
        sync_order(instance)
