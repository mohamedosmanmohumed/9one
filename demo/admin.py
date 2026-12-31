from django.contrib import admin

from .models import (Branch, BranchTable, BranchTax, MenuItem, MenuItemSize,
                     Order, OrderFeedback, PaymentMethod, Stock)


class MenuItemSizeInline(admin.TabularInline):
    model = MenuItemSize
    extra = 0
    fields = ('label', 'price', 'sort')


@admin.register(MenuItem)
class MenuItemAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'price', 'opt', 'has_sizes',
                    'is_available', 'is_featured')
    list_filter = ('category', 'is_available', 'is_featured')
    search_fields = ('name', 'slug')
    inlines = [MenuItemSizeInline]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('sizes')


class BranchTaxInline(admin.TabularInline):
    model = BranchTax
    extra = 1
    fields = ('name', 'percent', 'sort')


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    inlines = [BranchTaxInline]


admin.site.register(BranchTable)
admin.site.register(Stock)
admin.site.register(Order)
admin.site.register(OrderFeedback)
admin.site.register(PaymentMethod)
