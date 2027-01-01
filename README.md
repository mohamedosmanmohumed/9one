# 9ONE CAFÉ

Django app: customer menu and table ordering, mobile-money payment page, and a staff area (orders, menu, stock, expenses, team, branches).

## Run locally
    python -m venv .venv && . .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env   # or create .env with DEBUG=True (local only; already gitignored)
    python manage.py migrate
    python manage.py seed_menu     # the real menu
    python manage.py seed          # demo branches, staff and orders (never on a live site)
    python manage.py runserver

## Test
    python manage.py test demo

## Styles
Edit `src/styles.css` or the templates, then `npm install && npm run css` to rebuild `static/css/styles.css`.

## How ordering works
- Customers browse freely, but can only order after scanning a table QR code (Staff > Branches).
- Prices are stored on each order when it is placed, so later menu changes don't alter receipts.
- Unpaid, unfinished orders can be cancelled by cashiers, managers and admins.
- A payment page opens only for the person who ordered, signed-in staff, or the QR on the receipt.

## Before going live
- Set `DEBUG` off, a long random `SECRET_KEY`, and `ALLOWED_HOSTS` to your domain.
- Serve static and media files from the web server, over HTTPS, with secure cookies.
- Don't run `seed` on the live database. If you already did, change those passwords.
