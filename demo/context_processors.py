"""Context shared by every public page: branches, cart count, JS config."""
from django.middleware.csrf import get_token

from . import customer


def site(request):
    cart = customer.get_cart(request)
    branch = customer.current_branch(request)
    cust = customer.get_customer(request)
    return {
        'branches': customer.visible_branches(),
        'cart_count': sum(int(l.get('qty') or 1) for l in cart),
        'current_branch': branch,
        'ordering': branch.customer_ordering if branch else True,
        'cafe_config': {
            'options': customer.OPTIONS,
            'milk': (cust.profile or {}).get('milk') or 'Whole',
            'csrf': get_token(request),
        },
    }
