"""Seed the complete 9ONE CAFÉ menu: python manage.py seed_menu"""
from django.core.management.base import BaseCommand

from demo.models import MenuCategory, MenuItem, MenuItemSize


DRINK_CATEGORIES = {
    'Fresh Juice', 'Hibiscus', 'Hot Coffee', 'Hot Tea', 'Iced Coffee',
    'Iced Tea', 'Mojitos', 'Signature Refreshers', 'Tea & Cold Drinks',
}


# High-quality food photography from Pexels (real photos, no watermarks)
# Using Pexels CDN URLs with high resolution
IMG = {
    # Breakfast
    'liver': 'https://images.pexels.com/photos/1640777/pexels-photo-1640777.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'spanish-omelette': 'https://images.pexels.com/photos/1606732/pexels-photo-1606732.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'cheese-omelet': 'https://images.pexels.com/photos/1606732/pexels-photo-1606732.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'oatmeal-bowl': 'https://images.pexels.com/photos/1490646/pexels-photo-1490646.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'suqaar': 'https://images.pexels.com/photos/1414235077428-338989a2e8c0/pexels-photo-1414235077428-338989a2e8c0.jpeg?auto=compress&cs=tinysrgb&w=1920',

    # Sweet Breakfast
    'pancakes-stack': 'https://images.pexels.com/photos/3085505/pexels-photo-3085505.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'waffles': 'https://images.pexels.com/photos/3085504/pexels-photo-3085504.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'malawax-honey-banana': 'https://images.pexels.com/photos/3085504/pexels-photo-3085504.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'french-toast': 'https://images.pexels.com/photos/1601422/pexels-photo-1601422.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'cambaabur': 'https://images.pexels.com/photos/3085505/pexels-photo-3085505.jpeg?auto=compress&cs=tinysrgb&w=1920',

    # Hot Coffee
    'espresso': 'https://images.pexels.com/photos/312418/pexels-photo-312418.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'espresso-macchiato': 'https://images.pexels.com/photos/312418/pexels-photo-312418.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'cortado': 'https://images.pexels.com/photos/312418/pexels-photo-312418.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'cappuccino': 'https://images.pexels.com/photos/312418/pexels-photo-312418.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'latte': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'americano': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'flat-white': 'https://images.pexels.com/photos/312418/pexels-photo-312418.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'doppio': 'https://images.pexels.com/photos/312418/pexels-photo-312418.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'lungo': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'vanilla-latte': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'caramel-latte': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'white-mocha-latte': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'mocha-latte': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'spanish-latte': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'salted-caramel-latte': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'chai-tea-latte': 'https://images.pexels.com/photos/312418/pexels-photo-312418.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'v60': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'affogato': 'https://images.pexels.com/photos/1601422/pexels-photo-1601422.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'coconut-latte': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',

    # Iced Coffee
    'iced-caramel-latte': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'iced-vanilla-latte': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'classic-iced-latte': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'iced-spanish-latte': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'iced-mocha': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'iced-coconut-latte': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'iced-white-mocha': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'iced-chai-tea-latte': 'https://images.pexels.com/photos/312418/pexels-photo-312418.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'iced-americano': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'iced-v60': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',

    # Hot Tea
    'somali-tea': 'https://images.pexels.com/photos/312418/pexels-photo-312418.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'camel-tea': 'https://images.pexels.com/photos/312418/pexels-photo-312418.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'karak-tea': 'https://images.pexels.com/photos/312418/pexels-photo-312418.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'masala-tea': 'https://images.pexels.com/photos/312418/pexels-photo-312418.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'spanish-tea': 'https://images.pexels.com/photos/312418/pexels-photo-312418.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'fresh-91-tea': 'https://images.pexels.com/photos/312418/pexels-photo-312418.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'matcha-latte': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'dawa-tea': 'https://images.pexels.com/photos/312418/pexels-photo-312418.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'hibiscus-tea': 'https://images.pexels.com/photos/312418/pexels-photo-312418.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'ginger-tea': 'https://images.pexels.com/photos/312418/pexels-photo-312418.jpeg?auto=compress&cs=tinysrgb&w=1920',

    # Iced Tea
    'raspberry-ice-tea': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'peach-ice-tea': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'blueberry-ice-tea': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'strawberry-ice-tea': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'lemonade-ice-tea': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',

    # Hibiscus
    'iced-strawberry-hibiscus': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'iced-passion-fruit-hibiscus': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'iced-blueberry-hibiscus': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'ice-berry-hibiscus': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',

    # Cakes & Croissants
    'basbusa': 'https://images.pexels.com/photos/1601422/pexels-photo-1601422.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'brownies': 'https://images.pexels.com/photos/1601422/pexels-photo-1601422.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'coconut-cake': 'https://images.pexels.com/photos/1601422/pexels-photo-1601422.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'date-cake': 'https://images.pexels.com/photos/1601422/pexels-photo-1601422.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'croissant': 'https://images.pexels.com/photos/1601422/pexels-photo-1601422.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'almond-croissant': 'https://images.pexels.com/photos/1601422/pexels-photo-1601422.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'cookies': 'https://images.pexels.com/photos/1601422/pexels-photo-1601422.jpeg?auto=compress&cs=tinysrgb&w=1920',

    # Mojitos
    'mango-mojito': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'passion-fruit-mojito': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'blueberry-mojito': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'strawberry-mojito': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'pineapple-mojito': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',

    # Signature Refreshers
    'iced-watermelon-refresher': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'iced-9-one-refresher': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'iced-peach-refresher': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'iced-mango-refresher': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',

    # Fresh Juice
    'orange-juice': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'watermelon-juice': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'mango-juice': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'papaya-juice': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'avocado-juice': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'fruit-cocktail-juice': 'https://images.pexels.com/photos/302899/pexels-photo-302899.jpeg?auto=compress&cs=tinysrgb&w=1920',

    # Main Course
    'sweet-sour-fish': 'https://images.pexels.com/photos/1414235077428-338989a2e8c0/pexels-photo-1414235077428-338989a2e8c0.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'butter-chicken': 'https://images.pexels.com/photos/1414235077428-338989a2e8c0/pexels-photo-1414235077428-338989a2e8c0.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'grilled-chicken-breast': 'https://images.pexels.com/photos/1414235077428-338989a2e8c0/pexels-photo-1414235077428-338989a2e8c0.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'grilled-fish': 'https://images.pexels.com/photos/1414235077428-338989a2e8c0/pexels-photo-1414235077428-338989a2e8c0.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'chicken-curry': 'https://images.pexels.com/photos/1414235077428-338989a2e8c0/pexels-photo-1414235077428-338989a2e8c0.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'fish-curry': 'https://images.pexels.com/photos/1414235077428-338989a2e8c0/pexels-photo-1414235077428-338989a2e8c0.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'goat-meat': 'https://images.pexels.com/photos/1414235077428-338989a2e8c0/pexels-photo-1414235077428-338989a2e8c0.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'somali-goat-hanid': 'https://images.pexels.com/photos/1414235077428-338989a2e8c0/pexels-photo-1414235077428-338989a2e8c0.jpeg?auto=compress&cs=tinysrgb&w=1920',

    # Burgers
    'bbq-chicken-burger': 'https://images.pexels.com/photos/1639557/pexels-photo-1639557.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'stacker-burger': 'https://images.pexels.com/photos/1639557/pexels-photo-1639557.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'grilled-chicken-burger': 'https://images.pexels.com/photos/1639557/pexels-photo-1639557.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'double-smash-burger': 'https://images.pexels.com/photos/1639557/pexels-photo-1639557.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'smash-burger': 'https://images.pexels.com/photos/1639557/pexels-photo-1639557.jpeg?auto=compress&cs=tinysrgb&w=1920',

    # Sandwiches & Wraps
    '9one-sandwich': 'https://images.pexels.com/photos/1639557/pexels-photo-1639557.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'fish-wrap': 'https://images.pexels.com/photos/1639557/pexels-photo-1639557.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'chicken-wrap': 'https://images.pexels.com/photos/1639557/pexels-photo-1639557.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'meat-wrap': 'https://images.pexels.com/photos/1639557/pexels-photo-1639557.jpeg?auto=compress&cs=tinysrgb&w=1920',

    # Pasta
    'spaghetti-matriciana': 'https://images.pexels.com/photos/1279330/pexels-photo-1279330.jpeg?auto=compress&cs=tinysrgb&w=1920',
    '9one-pasta': 'https://images.pexels.com/photos/1279330/pexels-photo-1279330.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'pasta-alfredo': 'https://images.pexels.com/photos/1279330/pexels-photo-1279330.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'pasta-bolognese': 'https://images.pexels.com/photos/1279330/pexels-photo-1279330.jpeg?auto=compress&cs=tinysrgb&w=1920',

    # Salads
    'fish-salad': 'https://images.pexels.com/photos/1640777/pexels-photo-1640777.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'chicken-breast-salad': 'https://images.pexels.com/photos/1640777/pexels-photo-1640777.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'tuna-light-salad': 'https://images.pexels.com/photos/1640777/pexels-photo-1640777.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'green-garden-salad': 'https://images.pexels.com/photos/1640777/pexels-photo-1640777.jpeg?auto=compress&cs=tinysrgb&w=1920',

    # Pizza
    'chicken-pizza-small': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'chicken-pizza-medium': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'chicken-pizza-large': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'fish-pizza-small': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'fish-pizza-medium': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'fish-pizza-large': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'tuna-pizza-small': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'tuna-pizza-medium': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'tuna-pizza-large': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'meat-pizza-small': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'meat-pizza-medium': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'meat-pizza-large': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'hawaiian-pizza-small': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'hawaiian-pizza-medium': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'hawaiian-pizza-large': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'margherita-pizza-small': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'margherita-pizza-medium': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'margherita-pizza-large': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',
    '9one-pizza': 'https://images.pexels.com/photos/825661/pexels-photo-825661.jpeg?auto=compress&cs=tinysrgb&w=1920',

    # Side Sauces & Dressings
    'chips-masala': 'https://images.pexels.com/photos/1639557/pexels-photo-1639557.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'cheesy-fries': 'https://images.pexels.com/photos/1639557/pexels-photo-1639557.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'french-fries': 'https://images.pexels.com/photos/1639557/pexels-photo-1639557.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'mayonnaise': 'https://images.pexels.com/photos/1414235077428-338989a2e8c0/pexels-photo-1414235077428-338989a2e8c0.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'attack-sauce': 'https://images.pexels.com/photos/1414235077428-338989a2e8c0/pexels-photo-1414235077428-338989a2e8c0.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'chilli-sauce': 'https://images.pexels.com/photos/1414235077428-338989a2e8c0/pexels-photo-1414235077428-338989a2e8c0.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'bbq-sauce': 'https://images.pexels.com/photos/1414235077428-338989a2e8c0/pexels-photo-1414235077428-338989a2e8c0.jpeg?auto=compress&cs=tinysrgb&w=1920',

    # Soups
    'chicken-soup': 'https://images.pexels.com/photos/1640777/pexels-photo-1640777.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'fish-soup': 'https://images.pexels.com/photos/1640777/pexels-photo-1640777.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'creamy-vegetable-soup': 'https://images.pexels.com/photos/1640777/pexels-photo-1640777.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'tomato-basil-soup': 'https://images.pexels.com/photos/1640777/pexels-photo-1640777.jpeg?auto=compress&cs=tinysrgb&w=1920',
    'lentil-soup': 'https://images.pexels.com/photos/1640777/pexels-photo-1640777.jpeg?auto=compress&cs=tinysrgb&w=1920',
}

# Fallback for any missing items
DEFAULT_IMG = 'https://images.pexels.com/photos/1414235077428-338989a2e8c0/pexels-photo-1414235077428-338989a2e8c0.jpeg?auto=compress&cs=tinysrgb&w=1920'

# Size variants (label, price in cents) for pizzas that offer S/M/L.
PIZZA_SIZES = {
    'chicken-pizza': [('S', 500), ('M', 800), ('L', 1000)],
    'fish-pizza': [('S', 500), ('M', 800), ('L', 1000)],
    'tuna-pizza': [('S', 500), ('M', 800), ('L', 1000)],
    'meat-pizza': [('S', 600), ('M', 900), ('L', 1200)],
    'hawaiian-pizza': [('S', 500), ('M', 800), ('L', 1000)],
    'margherita-pizza': [('S', 500), ('M', 800), ('L', 1000)],
}


MENU_DATA = [
    # 1. Breakfast
    ("liver", "Liver", "Breakfast", 450, "Tender beef liver sautéed with caramelized onions, mixed peppers, and garlic. Served with warm bread or traditional laxoox."),
    ("spanish-omelette", "Spanish Omelette", "Breakfast", 350, "Two fluffy eggs cooked with savory spices, served with toasted bread."),
    ("cheese-omelet", "Cheese Omelet", "Breakfast", 400, "Light and fluffy eggs folded with melted cheese, golden and satisfying."),
    ("oatmeal-bowl", "Oatmeal Bowl", "Breakfast", 400, "Creamy white oats layered with tangy yoghurt, fresh fruits, and a drizzle of honey."),
    ("suqaar", "Suqaar", "Breakfast", 400, "Tender beef cubes slow-cooked with aromatic Somali spices, served with freshly baked laxoox or bread."),

    # 2. Sweet Breakfast
    ("pancakes-stack", "Pancakes Stack", "Sweet Breakfast", 400, "Fluffy golden pancakes stacked high, served with butter, honey, fresh banana, and strawberries."),
    ("waffles", "Waffles", "Sweet Breakfast", 450, "Crispy waffles with your choice of fresh fruit, honey, or whipped cream."),
    ("malawax-honey-banana", "Malawax with Honey & Banana", "Sweet Breakfast", 350, "Soft Somali pancakes with honey and banana — a modern, sweet twist on tradition."),
    ("french-toast", "French Toast", "Sweet Breakfast", 400, "Golden-brown French toast dusted with cinnamon sugar and drizzled with honey."),
    ("cambaabur", "Cambaabur", "Sweet Breakfast", 400, "Traditional Somali festive pancake, sweet and satisfying for celebrations."),

    # 3. Hot Coffee
    ("espresso", "Espresso", "Hot Coffee", 150, "Pure, intense espresso shot — the heart of every great coffee."),
    ("espresso-macchiato", "Espresso Macchiato", "Hot Coffee", 150, "Espresso marked with a dollop of foamed milk."),
    ("cortado", "Cortado", "Hot Coffee", 150, "Equal parts espresso and warm milk for a balanced, smooth cup."),
    ("cappuccino", "Cappuccino", "Hot Coffee", 200, "Rich espresso with steamed milk and a thick layer of foam."),
    ("latte", "Latte", "Hot Coffee", 200, "Silky steamed milk poured over a double shot of espresso."),
    ("americano", "Americano", "Hot Coffee", 150, "Espresso diluted with hot water for a smooth, bold flavor."),
    ("flat-white", "Flat White", "Hot Coffee", 200, "Ristretto shots under a thin, glossy layer of microfoam."),
    ("doppio", "Doppio", "Hot Coffee", 100, "Double shot of pure espresso intensity."),
    ("lungo", "Lungo", "Hot Coffee", 100, "Long-pulled espresso with more water and a milder taste."),
    ("vanilla-latte", "Vanilla Latte", "Hot Coffee", 250, "Sweet vanilla syrup blended with steamed milk and espresso."),
    ("caramel-latte", "Caramel Latte", "Hot Coffee", 250, "Rich caramel swirl in a latte, sweet and indulgent."),
    ("white-mocha-latte", "White Mocha Latte", "Hot Coffee", 250, "White chocolate and espresso in a creamy, dreamy latte."),
    ("mocha-latte", "Mocha Latte", "Hot Coffee", 250, "Dark chocolate meets espresso for a decadent chocolate coffee."),
    ("spanish-latte", "Spanish Latte", "Hot Coffee", 250, "Sweet condensed milk and espresso over ice or hot."),
    ("salted-caramel-latte", "Salted Caramel Latte", "Hot Coffee", 250, "Sweet and salty caramel latte with a buttery finish."),
    ("chai-tea-latte", "Chai Tea Latte", "Hot Coffee", 250, "Spiced chai tea with steamed milk for a comforting cup."),
    ("v60", "V60", "Hot Coffee", 250, "Single-origin filter coffee, hand-poured for a clean, bright flavor."),
    ("affogato", "Affogato", "Hot Coffee", 200, "Hot espresso poured over vanilla ice cream — a perfect dessert."),
    ("coconut-latte", "Coconut Latte", "Hot Coffee", 250, "Creamy coconut milk latte with a tropical twist."),

    # 4. Iced Coffee
    ("iced-caramel-latte", "Iced Caramel Latte", "Iced Coffee", 250, "Sweet caramel latte over ice, refreshing and indulgent."),
    ("iced-vanilla-latte", "Iced Vanilla Latte", "Iced Coffee", 250, "Chilled vanilla latte with smooth, sweet notes."),
    ("classic-iced-latte", "Classic Iced Latte", "Iced Coffee", 250, "Simple, smooth iced latte with espresso and cold milk."),
    ("iced-spanish-latte", "Iced Spanish Latte", "Iced Coffee", 250, "Sweet condensed milk and espresso over ice."),
    ("iced-mocha", "Iced Mocha", "Iced Coffee", 250, "Iced chocolate coffee with a rich, decadent flavor."),
    ("iced-coconut-latte", "Iced Coconut Latte", "Iced Coffee", 250, "Tropical coconut milk latte served over ice."),
    ("iced-white-mocha", "Iced White Mocha", "Iced Coffee", 250, "Iced white chocolate latte, creamy and sweet."),
    ("iced-chai-tea-latte", "Iced Chai Tea Latte", "Iced Coffee", 250, "Chilled spiced chai with cold milk."),
    ("iced-americano", "Iced Americano", "Iced Coffee", 200, "Bold espresso over ice for a strong, refreshing kick."),
    ("iced-v60", "Iced V60", "Iced Coffee", 300, "Cold-brewed filter coffee, clean and refreshing."),

    # 5. Hot Tea
    ("somali-tea", "Somali Tea", "Hot Tea", 100, "Traditional Somali spiced tea, rich and aromatic."),
    ("camel-tea", "Camel Tea", "Hot Tea", 150, "Camel milk tea with a distinct, creamy flavor."),
    ("karak-tea", "Karak Tea", "Hot Tea", 150, "Strong, sweet Pakistani-style chai tea."),
    ("masala-tea", "Masala Tea", "Hot Tea", 100, "Spiced Indian chai with cardamom, cinnamon, and ginger."),
    ("spanish-tea", "Spanish Tea", "Hot Tea", 150, "Warm Spanish tea with condensed milk and spices."),
    ("fresh-91-tea", "Fresh 91 Tea", "Hot Tea", 100, "9ONE's signature tea blend — refreshing and aromatic.", True),
    ("matcha-latte", "Matcha Latte", "Hot Tea", 200, "Stone-ground matcha whisked into warm milk."),
    ("dawa-tea", "Dawa Tea", "Hot Tea", 150, "Healing ginger and lemon tea, soothing and bright."),
    ("hibiscus-tea", "Hibiscus Tea", "Hot Tea", 150, "Tart, floral hibiscus tea with a deep red color."),
    ("ginger-tea", "Ginger Tea", "Hot Tea", 100, "Spicy ginger tea to warm you up."),

    # 6. Iced Tea
    ("raspberry-ice-tea", "Raspberry Ice Tea", "Iced Tea", 250, "Refreshing raspberry tea over ice."),
    ("peach-ice-tea", "Peach Ice Tea", "Iced Tea", 250, "Sweet peach tea chilled and served over ice."),
    ("blueberry-ice-tea", "Blueberry Ice Tea", "Iced Tea", 250, "Tangy blueberry tea, crisp and cool."),
    ("strawberry-ice-tea", "Strawberry Ice Tea", "Iced Tea", 250, "Sweet strawberry tea, fruity and refreshing."),
    ("lemonade-ice-tea", "Lemonade Ice Tea", "Iced Tea", 300, "Bright lemonade mixed with iced tea."),

    # 7. Hibiscus (Iced)
    ("iced-strawberry-hibiscus", "Iced Strawberry Hibiscus", "Hibiscus", 300, "Strawberry-infused hibiscus cooler, tart and sweet."),
    ("iced-passion-fruit-hibiscus", "Iced Passion Fruit Hibiscus", "Hibiscus", 300, "Tropical passion fruit hibiscus, bold and fruity."),
    ("iced-blueberry-hibiscus", "Iced Blueberry Hibiscus", "Hibiscus", 300, "Blueberry hibiscus, deep purple and refreshing."),
    ("ice-berry-hibiscus", "Ice Berry Hibiscus", "Hibiscus", 250, "Mixed berry hibiscus cooler."),

    # 8. Cakes & Croissants
    ("basbusa", "Basbusa", "Cakes & Croissants", 300, "Traditional sweet semolina cake soaked in syrup."),
    ("brownies", "Brownies", "Cakes & Croissants", 300, "Rich, fudgy chocolate brownies."),
    ("coconut-cake", "Coconut Cake", "Cakes & Croissants", 300, "Moist coconut cake with a tropical sweetness."),
    ("date-cake", "Date Cake", "Cakes & Croissants", 250, "Sweet date cake, naturally caramelized and moist."),
    ("croissant", "Croissant", "Cakes & Croissants", 120, "Buttery, flaky croissant baked fresh each morning."),
    ("almond-croissant", "Almond Croissant", "Cakes & Croissants", 200, "Croissant filled with almond cream and topped with sliced almonds."),
    ("cookies", "Cookies", "Cakes & Croissants", 160, "Fresh-baked cookies, warm and crisp."),

    # 9. Mojitos
    ("mango-mojito", "Mango Mojito", "Mojitos", 250, "Fresh mango muddled with mint and lime."),
    ("passion-fruit-mojito", "Passion Fruit Mojito", "Mojitos", 250, "Tropical passion fruit mojito with mint."),
    ("blueberry-mojito", "Blueberry Mojito", "Mojitos", 250, "Blueberry mojito, sweet and tart."),
    ("strawberry-mojito", "Strawberry Mojito", "Mojitos", 250, "Fresh strawberry mojito with a hint of basil."),
    ("pineapple-mojito", "Pineapple Mojito", "Mojitos", 250, "Pineapple mojito, bright and tropical."),

    # 10. Signature Refreshers
    ("iced-watermelon-refresher", "Iced Watermelon Refresher", "Signature Refreshers", 300, "Cool watermelon refresher with a splash of lime."),
    ("iced-9-one-refresher", "Iced 9 One Refresher", "Signature Refreshers", 300, "9ONE's signature blend — refreshing and energizing.", True),
    ("iced-peach-refresher", "Iced Peach Refresher", "Signature Refreshers", 300, "Sweet peach refresher, chilled and revitalizing."),
    ("iced-mango-refresher", "Iced Mango Refresher", "Signature Refreshers", 300, "Tropical mango refresher, bold and sweet."),

    # 11. Fresh Juice
    ("orange-juice", "Orange Juice", "Fresh Juice", 200, "Freshly squeezed orange juice, bright and citrusy."),
    ("watermelon-juice", "Watermelon Juice", "Fresh Juice", 200, "Refreshing watermelon juice, naturally sweet."),
    ("mango-juice", "Mango Juice", "Fresh Juice", 200, "Smooth mango juice, rich and tropical."),
    ("papaya-juice", "Papaya Juice", "Fresh Juice", 200, "Creamy papaya juice, mild and sweet."),
    ("avocado-juice", "Avocado Juice", "Fresh Juice", 200, "Creamy avocado smoothie, rich and satisfying."),
    ("fruit-cocktail-juice", "Fruit Cocktail Juice", "Fresh Juice", 250, "Mixed fruit juice blend, tropical and refreshing."),

    # 12. Main Course
    ("sweet-sour-fish", "Sweet & Sour Fish", "Main Course", 900, "Crispy fish fillet tossed with sautéed onions, tomatoes, smoky paprika, and black pepper in a tangy-sweet sauce. Served with rice, chips, or tortilla wrap."),
    ("butter-chicken", "Butter Chicken", "Main Course", 750, "Tender chicken in a creamy tomato-butter sauce with basmati rice or naan and a side salad. Served with rice, chips, or tortilla wrap."),
    ("grilled-chicken-breast", "Grilled Chicken Breast", "Main Course", 800, "Tender, herb-marinated chicken breast grilled to perfection with steamed vegetables, rice, or muuf. Served with rice, chips, or tortilla wrap."),
    ("grilled-fish", "Grilled Fish", "Main Course", 800, "Tender fish fillet marinated with lemon, garlic, and herbs, served with rice or fresh salad. Served with rice, chips, or tortilla wrap."),
    ("chicken-curry", "Chicken Curry", "Main Course", 700, "Tender chicken pieces simmered in a rich, spiced curry sauce with onions, tomatoes, garlic, and fresh herbs. Served with rice or chapati. Served with rice, chips, or tortilla wrap."),
    ("fish-curry", "Fish Curry", "Main Course", 700, "Fresh fish fillets simmered in a spiced tomato-onion curry sauce with herbs and mild heat. Served with rice or chapati. Served with rice, chips, or tortilla wrap."),
    ("goat-meat", "Goat Meat", "Main Course", 800, "Tender, flavorful goat meat cooked to perfection and served with rice or bread. Served with rice, chips, or tortilla wrap."),
    ("somali-goat-hanid", "Somali Goat Hanid", "Main Course", 1000, "Slow-cooked perfection — a proud Somali classic. Served with rice, chips, or tortilla wrap.", True),

    # 13. Burgers
    ("bbq-chicken-burger", "BBQ Chicken Burger", "Burgers", 600, "Crispy chicken breast with tangy BBQ sauce, lettuce, and mayo. Served with French fries and a complimentary sauce."),
    ("stacker-burger", "Stacker Burger", "Burgers", 500, "Double chicken patty stacked with cheese and sauce. Served with French fries and a complimentary sauce."),
    ("grilled-chicken-burger", "Grilled Chicken Burger", "Burgers", 450, "Juicy grilled chicken breast with fresh vegetables. Served with French fries and a complimentary sauce."),
    ("double-smash-burger", "Double Smash Burger", "Burgers", 750, "Two smashed beef patties with cheese, pickles, and sauce. Served with French fries and a complimentary sauce."),
    ("smash-burger", "Smash Burger", "Burgers", 500, "Classic smashed beef burger with melted cheese. Served with French fries and a complimentary sauce."),

    # 14. Sandwiches & Wraps
    ("9one-sandwich", "9ONE Sandwich", "Sandwiches & Wraps", 650, "Classic toasted sandwich with chicken, cheese, fried egg, tomato, and lettuce.", True),
    ("fish-wrap", "Fish Wrap", "Sandwiches & Wraps", 600, "Strips of fish fillet in lemon and garlic, fried with peppers and onions in a tortilla wrap. Served with chips on the side."),
    ("chicken-wrap", "Chicken Wrap", "Sandwiches & Wraps", 600, "Well-marinated strips of chicken breast, cucumber pickles, and fries wrapped in a tortilla. Served with chips on the side."),
    ("meat-wrap", "Meat Wrap", "Sandwiches & Wraps", 600, "Well-marinated strips of beef, cucumber pickles, and fries wrapped in a tortilla. Served with chips on the side."),

    # 15. Pasta
    ("spaghetti-matriciana", "Spaghetti Matriciana", "Pasta", 650, "Spaghetti cooked in pomodoro sauce with beef strips."),
    ("9one-pasta", "9ONE Pasta", "Pasta", 600, "Spicy fried tomato sauce with strips of chicken. Served with your choice of pasta (penne or spaghetti).", True),
    ("pasta-alfredo", "Pasta Alfredo", "Pasta", 550, "Creamy pasta with strips of chicken, green peas, mushrooms, and cream."),
    ("pasta-bolognese", "Pasta Bolognese", "Pasta", 500, "Fried minced beef in pomodoro sauce, well-seasoned and served with spaghetti."),

    # 16. Salads
    ("fish-salad", "Fish Salad", "Salads", 400, "Grilled fish served over fresh greens, cucumber, tomatoes, and lemon dressing."),
    ("chicken-breast-salad", "Chicken Breast Salad", "Salads", 400, "Sliced grilled chicken on a bed of lettuce, tomato, cucumber, and sweet corn."),
    ("tuna-light-salad", "Tuna Light Salad", "Salads", 350, "Tuna, sweet corn, tomato, green pepper, and black olives with lemon-mustard dressing."),
    ("green-garden-salad", "Green Garden Salad", "Salads", 300, "Lettuce, spinach, cucumber, tomato, onion, and fresh parsley with lemon & olive oil or balsamic dressing."),

    # 17. Pizza (one item per pizza; sizes live in MenuItemSize rows)
    ("chicken-pizza", "Chicken Pizza", "Pizza", 500, "Chicken pizza with savory toppings."),
    ("fish-pizza", "Fish Pizza", "Pizza", 500, "Fish pizza with fresh toppings."),
    ("tuna-pizza", "Tuna Pizza", "Pizza", 500, "Tuna pizza with olives and capers."),
    ("meat-pizza", "Meat Pizza", "Pizza", 600, "Loaded meat pizza with beef and pepperoni."),
    ("hawaiian-pizza", "Hawaiian Pizza", "Pizza", 500, "Hawaiian pizza with ham and pineapple."),
    ("margherita-pizza", "Margherita Pizza", "Pizza", 500, "Classic margherita with tomato, mozzarella, and basil."),
    ("9one-pizza", "9ONE Pizza", "Pizza", 1500, "9ONE's signature pizza with premium toppings.", True),

    # 18. Side Sauces & Dressings
    ("chips-masala", "Chips Masala", "Side Sauces & Dressings", 500, "Crispy fries dusted with aromatic masala spices."),
    ("cheesy-fries", "Cheesy Fries", "Side Sauces & Dressings", 400, "Golden fries loaded with melted cheese."),
    ("french-fries", "French Fries", "Side Sauces & Dressings", 300, "Classic crispy French fries, golden and salted."),
    ("mayonnaise", "Mayonnaise", "Side Sauces & Dressings", 50, "Creamy mayonnaise for dipping."),
    ("attack-sauce", "Attack Sauce", "Side Sauces & Dressings", 50, "Spicy signature attack sauce."),
    ("chilli-sauce", "Chilli Sauce", "Side Sauces & Dressings", 50, "Hot chilli sauce for extra heat."),
    ("bbq-sauce", "BBQ Sauce", "Side Sauces & Dressings", 50, "Smoky BBQ sauce for dipping."),

    # 19. Soups
    ("chicken-soup", "Chicken Soup", "Soups", 350, "Shredded chicken in a light broth with vegetables. Served with bread or salad."),
    ("fish-soup", "Fish Soup", "Soups", 350, "Fresh fish fillet in a mildly spiced broth with potatoes and herbs. Served with chapati."),
    ("creamy-vegetable-soup", "Creamy Vegetable Soup", "Soups", 300, "Blended fresh vegetables with herbs and light cream. Served with bread or chapati."),
    ("tomato-basil-soup", "Tomato Basil Soup", "Soups", 300, "Fresh tomatoes simmered with basil and garlic. Served with toasted bread."),
    ("lentil-soup", "Lentil Soup", "Soups", 300, "Slow-cooked lentils with carrots, onions, and Somali spices. Served with chapati."),
]


class Command(BaseCommand):
    help = 'Seed the complete 9ONE CAFÉ menu with all 19 categories'

    def handle(self, *args, **opts):
        ART = {'Breakfast': 'plate', 'Sweet Breakfast': 'cake', 'Hot Coffee': 'cup',
               'Iced Coffee': 'glass', 'Hot Tea': 'cup', 'Iced Tea': 'glass',
               'Hibiscus': 'glass', 'Cakes & Croissants': 'croissant', 'Mojitos': 'glass',
               'Signature Refreshers': 'glass', 'Fresh Juice': 'glass', 'Main Course': 'plate',
               'Burgers': 'burger', 'Sandwiches & Wraps': 'sandwich', 'Pasta': 'plate',
               'Salads': 'salad', 'Pizza': 'pizza', 'Side Sauces & Dressings': 'plate',
               'Soups': 'soup'}

        created = 0
        updated = 0
        for slug, name, category, price, description, *rest in MENU_DATA:
            featured = rest[0] if rest else False
            item, created_flag = MenuItem.objects.update_or_create(
                slug=slug,
                defaults={
                    'name': name,
                    'category': category,
                    'price': price,
                    'description': description,
                    'image': '',
                    'is_featured': featured,
                    'is_available': True,
                    'kind': ('drink' if category in DRINK_CATEGORIES else 'food'),
                    'art': self._art(slug, category, ART),
                }
            )
            if created_flag:
                created += 1
            else:
                updated += 1

        # Sync size variants and retire legacy per-size pizza rows.
        for slug, sizes in PIZZA_SIZES.items():
            item = MenuItem.objects.filter(slug=slug).first()
            if item is None:
                continue
            item.sizes.all().delete()
            for sort, (label, price) in enumerate(sizes):
                MenuItemSize.objects.create(item=item, label=label,
                                            price=price, sort=sort)
        MenuItem.objects.filter(
            slug__regex=r'-(small|medium|large)$', category='Pizza'
        ).update(is_available=False)

        categories = list(MenuItem.objects.values_list('category', flat=True).distinct())
        for cat in categories:
            MenuCategory.objects.get_or_create(name=cat)
        total = MenuItem.objects.count()
        featured = MenuItem.objects.filter(is_featured=True).count()

        self.stdout.write(self.style.SUCCESS(
            f'Menu seeded: {created} created, {updated} updated. '
            f'Total items: {total} across {len(categories)} categories. '
            f'Featured items: {featured}'
        ))

    @staticmethod
    def _art(slug, category, ART):
        art = ART.get(category, 'cup')
        if category == 'Cakes & Croissants':
            if 'cookie' in slug:
                art = 'cookie'
            elif 'cake' in slug or 'basbusa' in slug or 'brownies' in slug or 'date' in slug:
                art = 'cake'
        if category == 'Sandwiches & Wraps' and slug.endswith('wrap'):
            art = 'wrap'
        return art
