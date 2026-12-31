# 9ONE CAFÉ web app

Vanilla JS and Tailwind CSS v4 (CSS-first config). No framework.

## Run
- Open `dist/9one-cafe.html` directly, or upload it to any static host.
- To edit: change files in `src/`, then `npm install && npm run build`.

## Files
- `src/index.html`  markup for Home, Menu, My Account, drawers and footer
- `src/styles.css`  `@theme` tokens, light/dark variables, components
- `src/staff.js`    staff and admin dashboard (`#staff`)
- `src/app.js`      menu data, cart, dashboard, theme and router
- `assets/9one-logo.png`       your logo, cropped (white lettering, for green/dark surfaces)
- `assets/9one-logo-dark.png`  dark-lettered copy for the white navbar

## Replace before launch
- Menu items and prices (`MENU` in `app.js`), in SAR
- Branch names, addresses and hours (dashboard, Admin, Settings) and social profile links (footer)
- Story and tagline copy
- Sample account, points and orders (`seed()` in `app.js`)
- Drink illustrations, if you have product photos

## Needs a backend (demo behaviour today)
- Accounts and sign-in: none
- Orders: kept in this browser; staff move them along in the dashboard
- Payment: not collected
- Loyalty points: calculated in the browser, 1 per riyal, 200 per free drink
- Newsletter: the form sends nothing

Never trust prices or points from the browser: recalculate them on the server.

## Motion and extras
- Hero pour, foam and steam; fly-to-cart and badge bump; heart pop
- Page cross-fade and theme reveal (View Transitions API; browsers without it switch instantly)
- Brewing cup in the order tracker, loyalty progress cup, craft steps that light up once
- Phone bottom bar (Home, Menu, My order, Account), tablet cart bar, pastry suggestion in the cart, open/closed status
- Visitors who ask their device to reduce motion get a still version

## Staff and admin dashboard (`#staff`, linked in the footer)
- Staff: order queue, sold-out switches
- Admin: also sales overview, prices and new items, team, branches
- **Not secure:** there is no sign-in and the Staff/Admin switch is open to anyone.
  Before launch add authentication, server-side role checks and a shared database.

## Branches
- Shared: menu, prices, customer account, loyalty points
- Per branch: orders, sold-out items, team, hours, pause/hide
- `#at-<branch id>` (for example `#at-b2`) opens the menu with that branch selected, for QR codes
- Opening hours drive the status label only; ordering is not blocked outside them
- With a backend: a `branches` table, a `branch_id` on orders, availability and staff,
  and server rules so staff can only read and change their own branch
