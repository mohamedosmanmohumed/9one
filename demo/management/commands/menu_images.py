"""Assign unique Unsplash photos to menu items (one search per category).

python manage.py menu_images
"""
import json
import time
import urllib.parse
import urllib.request

from django.core.management.base import BaseCommand

from demo.models import MenuItem

API = 'https://api.unsplash.com/search/photos'
KEY = 'YdkBK81XsBch7826gTewe9g-s1RQ6h7atpBpd95FA9E'
PER_PAGE = 30

# category -> Unsplash search term
TERMS = {
    'Breakfast': 'breakfast food plate',
    'Sweet Breakfast': 'pancakes waffles dessert',
    'Hot Coffee': 'latte coffee cup',
    'Iced Coffee': 'iced coffee drink',
    'Hot Tea': 'tea cup chai',
    'Iced Tea': 'iced tea drink',
    'Hibiscus': 'hibiscus drink pink',
    'Cakes & Croissants': 'croissant cake pastry',
    'Mojitos': 'mojito cocktail mint',
    'Signature Refreshers': 'fruit drink refresher',
    'Fresh Juice': 'fresh juice fruit',
    'Main Course': 'gourmet food plate',
    'Burgers': 'burger fries',
    'Sandwiches & Wraps': 'sandwich wrap food',
    'Pasta': 'pasta italian food',
    'Salads': 'fresh salad bowl',
    'Pizza': 'pizza food',
    'Side Sauces & Dressings': 'sauce fries',
    'Soups': 'soup bowl',
}


def search(term):
    params = {'query': term, 'per_page': str(PER_PAGE), 'orientation': 'landscape'}
    url = API + '?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={'Authorization': f'Client-ID {KEY}'})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.load(r)
    return [res['urls']['regular'] for res in data.get('results', [])]


class Command(BaseCommand):
    help = 'Assign unique Unsplash photos to every menu item'

    def handle(self, *args, **opts):
        used = set()
        pool = {}   # category -> list of urls
        for cat in TERMS:
            try:
                pool[cat] = search(TERMS[cat])
                self.stdout.write(f'{cat}: {len(pool[cat])} photos')
            except Exception as e:
                self.stderr.write(f'{cat}: search failed ({e})')
                pool[cat] = []
            time.sleep(1.2)

        updated = kept = 0
        counters = {}
        for item in MenuItem.objects.all().order_by('category', 'id'):
            urls = pool.get(item.category) or []
            url = None
            # walk the pool for an unused photo
            for _ in range(len(urls)):
                i = counters.get(item.category, 0)
                counters[item.category] = i + 1
                cand = urls[i % len(urls)] if urls else None
                if cand and cand not in used:
                    url = cand
                    break
            if url:
                used.add(url)
                item.image = url
                item.save(update_fields=['image'])
                updated += 1
            else:
                kept += 1
        self.stdout.write(self.style.SUCCESS(f'Done: {updated} updated, {kept} kept existing'))
