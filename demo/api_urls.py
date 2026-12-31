from django.urls import path

from . import api

urlpatterns = [
    path('cart', api.api_cart),
    path('cart/add', api.api_cart_add),
    path('cart/update', api.api_cart_update),
    path('cart/remove', api.api_cart_remove),
    path('cart/reward', api.api_cart_reward),
    path('cart/checkout', api.api_cart_checkout),
    path('order/track', api.api_order_track),
    path('staff/orders', api.api_staff_orders_ping),
    path('branch', api.api_branch),
    path('favorite', api.api_favorite),
]
