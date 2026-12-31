/* 9ONE CAFÉ: vanilla JS. Sections: data, art, state, render, events, router. */
(() => {
'use strict';
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const money = (n) => '$' + (n / 100).toFixed(2);

const calm = matchMedia('(prefers-reduced-motion: reduce)');
/* Cross-fade between states where the browser supports View Transitions */
const transition = (update) => (document.startViewTransition && !calm.matches ? document.startViewTransition(update) : update());

/* A small cup whose coffee level moves from one value (0 to 1) to another */
function meterCup(from, to, steaming) {
  const y = (v) => (1 - v) * 44;
  return `<svg viewBox="0 0 80 80" class="size-20 shrink-0 text-accent" aria-hidden="true">
    ${steaming ? '<g fill="none" stroke="#C5A049" stroke-width="3" stroke-linecap="round"><path class="wisp" d="M30 20q-6-7 0-14"/><path class="wisp" d="M44 20q-6-7 0-14"/></g>' : ''}
    <clipPath id="cup-clip"><path d="M14 28h46v22q0 22-23 22T14 50Z"/></clipPath>
    <g clip-path="url(#cup-clip)"><rect class="level" x="14" y="28" width="46" height="44" fill="#C5A049" style="--from:${y(from)}px;--to:${y(to)}px"/></g>
    <path d="M14 28h46v22q0 22-23 22T14 50ZM60 34h4q9 2 7 11t-13 9" fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="round"/></svg>`;
}
const shownLevels = new Map();   // so a cup only animates when its level changes
function levelCup(key, to, steaming) {
  const from = shownLevels.get(key) ?? 0;
  if (current === 'account') shownLevels.set(key, to);
  return meterCup(from, to, steaming).replaceAll('cup-clip', 'clip-' + key);
}

/* The item's picture flies into the cart, then the badge bumps */
function flyToCart(button) {
  const picture = button.closest('article')?.querySelector('svg[role="img"]');
  if (!picture || calm.matches || button.closest('dialog')) return;
  const a = picture.parentElement.getBoundingClientRect();
  const target = $('#cart-tab').offsetParent || innerWidth < 768 ? $('#cart-tab') : $('#cart-btn');
  const b = target.getBoundingClientRect();
  const ghost = document.createElement('div');
  ghost.setAttribute('aria-hidden', 'true');
  ghost.className = 'pointer-events-none fixed z-50 size-20 overflow-hidden rounded-full ring-2 ring-gold';
  ghost.style.cssText = `left:${a.left + a.width / 2 - 40}px;top:${a.top + a.height / 2 - 40}px`;
  ghost.append(picture.cloneNode(true));
  document.body.append(ghost);
  const dx = b.left + b.width / 2 - (a.left + a.width / 2);
  const dy = b.top + b.height / 2 - (a.top + a.height / 2);
  ghost.animate([{ transform: 'none' }, { transform: `translate(${dx * 0.5}px, ${dy * 0.5 - 70}px) scale(.8)`, offset: .5 }, { transform: `translate(${dx}px, ${dy}px) scale(.2)`, opacity: .4 }],
    { duration: 650, easing: 'cubic-bezier(.4,0,.2,1)' }).finished.then(() => {
    ghost.remove();
    target.querySelector('[data-badge]').animate([{ transform: 'scale(1)' }, { transform: 'scale(1.6)' }, { transform: 'scale(1)' }], 350);
  });
}

/* Open or closed for the chosen branch, by Riyadh time */
function renderOpenStatus() {
  const b = branch();
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone: 'Asia/Riyadh', weekday: 'short', hour: 'numeric', hourCycle: 'h23' }).formatToParts(new Date()).map((p) => [p.type, p.value]));
  const hour = +parts.hour;
  const days = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  const closeOn = (d) => (d === 'Thu' || d === 'Fri' ? b.late : b.close);
  const todayClose = closeOn(parts.weekday);
  const lastClose = closeOn(days[(days.indexOf(parts.weekday) + 6) % 7]);
  const spill = lastClose <= b.open && hour < lastClose;               // still open from last night
  const open = spill || (hour >= b.open && (todayClose <= b.open || hour < todayClose));
  const text = open ? `Open now until ${hourText(spill ? lastClose : todayClose)}` : `Closed now, opens at ${hourText(b.open)}`;
  $('#open-status').innerHTML = `<span class="size-2 rounded-full ${open ? 'bg-gold motion-safe:animate-pulse' : 'bg-white/50'}"></span>${text} (sample hours)`;
}

function updateCartBar() {
  const count = state.cart.reduce((s, l) => s + l.qty, 0);
  const show = count > 0 && current !== 'account' && current !== 'staff';
  $('#cart-bar').hidden = !show;
  const { subtotal, discount } = totals();
  $('#cart-bar').innerHTML = `<span>View order (${count})</span><span>${money(subtotal - discount)}</span>`;
  // keep the footer clear of the tablet cart bar (phones: see .pb-16 on the footer)
  $('#footer').classList.toggle('md:pb-24', show);
  $('#footer').classList.toggle('lg:pb-0', show);
}

/* ---------- Data (fetched from API) ---------- */
let CATEGORIES = ['All'];
const SIZES = { S: 0, M: 300, L: 600 };        // cents
const MILKS = { Whole: 0, Oat: 400, Almond: 400 };
const OPTIONS = {
  milk:  { Size: SIZES, Milk: MILKS },
  size:  { Size: SIZES },
  shot:  { Shot: { Single: 0, Double: 400 } },
  warm:  { Serve: { Warmed: 0, 'Room temp': 0 } },
};
// Menu will be populated from API
let MENU = [];
const byId = Object.fromEntries(MENU.map((m) => [m.id, m]));
const BASE = MENU.map((m) => ({ ...m }));
/* Rebuild the menu from the base list plus admin changes held in state */
function applyMenu() {
  MENU.splice(0, MENU.length, ...[...BASE, ...state.custom].map((m) => ({ ...m, price: state.prices[m.id] ?? m.price })));
  Object.keys(byId).forEach((k) => delete byId[k]);
  MENU.forEach((m) => (byId[m.id] = m));
}
const isOut = (id) => (state.soldOut[branch()?.id ?? branchId] || []).includes(id);

/* ---------- Branches ---------- */
// The customer's choice is stored apart from shared data, so another tab cannot overwrite it
let branchId;
try { branchId = localStorage.getItem('9one-branch'); } catch (e) {}
const liveBranches = () => state.branches.filter((b) => !b.hidden);
const branch = (id = branchId) => state.branches.find((b) => b.id === id) || liveBranches()[0];
const hourText = (n) => `${n % 12 || 12} ${n % 24 < 12 ? 'am' : 'pm'}`;
const hoursText = (b) => `Sat to Wed ${hourText(b.open)} to ${hourText(b.close)}, Thu and Fri ${hourText(b.open)} to ${hourText(b.late)}`;
function renderBranches() {
  if (!liveBranches().some((b) => b.id === branchId)) branchId = liveBranches()[0].id;
  $$('[data-branch-select]').forEach((el) => {
    el.innerHTML = liveBranches().map((b) => `<option value="${b.id}">${esc(b.name)}</option>`).join('');
    el.value = branchId;
  });
  $('#footer-branches').innerHTML = liveBranches().map((b) => `<li><p class="font-semibold text-white">${esc(b.name)}</p><p>${esc(b.area)}</p><p>${hoursText(b)}</p></li>`).join('');
}
function chooseBranch(id) {
  branchId = id;
  try { localStorage.setItem('9one-branch', id); } catch (e) {}
  renderBranches(); renderOpenStatus(); renderSignatures(); renderMenu(); renderCart(); renderDashboard();
}
const SIGNATURE = [];   // populated from featured items after the menu loads

/* ---------- Illustrations (inline SVG, no external images) ---------- */
function art(item) {
  if (item.image) {
    return `<img src="${esc(item.image)}" alt="" loading="lazy" class="h-full w-full object-cover">`;
  }
  const c = item.color;
  const shapes = {
    cup: `<ellipse cx="150" cy="166" rx="92" ry="13" fill="#F4EFE4"/><path d="M207 92q38-2 34 24t-42 27" fill="none" stroke="#F4EFE4" stroke-width="12"/><path d="M85 78h130q-3 84-65 86-62-2-65-86Z" fill="#F4EFE4"/><ellipse cx="150" cy="78" rx="65" ry="15" fill="#F4EFE4"/><ellipse cx="150" cy="79" rx="57" ry="11" fill="${c}"/><path d="M150 72c22 0 22 12 0 13-22-1-22-13 0-13Z" fill="#F7E9CF" opacity=".85"/>`,
    glass: `<path d="M167 74l30-56" stroke="#C5A049" stroke-width="8" stroke-linecap="round"/><path d="M105 46h90l-12 122q-1 7-9 7h-48q-8 0-9-7Z" fill="#fff" opacity=".28"/><path d="M110 74h80l-10 93q-1 4-5 4h-50q-4 0-5-4Z" fill="${c}"/><g fill="#fff" opacity=".4"><rect x="120" y="80" width="26" height="26" rx="5" transform="rotate(-12 133 93)"/><rect x="152" y="94" width="24" height="24" rx="5" transform="rotate(14 164 106)"/><rect x="128" y="118" width="22" height="22" rx="5" transform="rotate(8 139 129)"/></g><path d="M105 46h90" stroke="#fff" stroke-width="4" opacity=".8"/>`,
    demi: `<ellipse cx="150" cy="158" rx="70" ry="11" fill="#F4EFE4"/><path d="M188 110q28-1 24 17t-31 18" fill="none" stroke="#F4EFE4" stroke-width="9"/><path d="M106 98h88q-3 56-44 58-41-2-44-58Z" fill="#F4EFE4"/><ellipse cx="150" cy="98" rx="44" ry="11" fill="#F4EFE4"/><ellipse cx="150" cy="99" rx="37" ry="7" fill="${c}"/>`,
    croissant: `<ellipse cx="150" cy="150" rx="108" ry="18" fill="#F4EFE4"/><path d="M55 145q4-62 62-78 33-12 66 0 58 16 62 78-22 6-38-16-24 20-57 20t-57-20q-16 22-38 16Z" fill="${c}"/><path d="M93 82q-6 30 0 47M121 67q-12 40-5 80M179 67q12 40 5 80M207 82q6 30 0 47" fill="none" stroke="#8F5A24" stroke-width="5" stroke-linecap="round"/>`,
    roll: `<ellipse cx="150" cy="150" rx="100" ry="20" fill="#F4EFE4"/><ellipse cx="150" cy="112" rx="72" ry="52" fill="${c}"/><path d="M150 112q14-4 10 8t-24 5q-18-14 6-27t46 3q22 22-10 39t-66 0q-32-26-2-52t80-13" fill="none" stroke="#6F4019" stroke-width="7" stroke-linecap="round"/><path d="M98 92q22 16 34-6t36 0q14 22 40 6" fill="none" stroke="#FBF3E2" stroke-width="8" stroke-linecap="round"/>`,
    cake: `<ellipse cx="150" cy="160" rx="100" ry="15" fill="#F4EFE4"/><path d="M80 100l130-32 14 26v62H80Z" fill="#E8D7A6"/><path d="M80 100l130-32 14 26-144 26Z" fill="${c}"/><path d="M80 138l144-10v12L80 150Z" fill="${c}"/><g fill="#5F7A33"><circle cx="140" cy="94" r="5"/><circle cx="170" cy="85" r="6"/><circle cx="197" cy="90" r="4"/></g>`,
    cookie: `<ellipse cx="150" cy="158" rx="96" ry="14" fill="#F4EFE4"/><circle cx="150" cy="102" r="62" fill="${c}"/><g fill="#5A2F17"><circle cx="126" cy="80" r="9"/><circle cx="172" cy="90" r="11"/><circle cx="135" cy="125" r="10"/><circle cx="178" cy="128" r="7"/><circle cx="150" cy="103" r="6"/></g>`,
    plate: `<ellipse cx="150" cy="160" rx="105" ry="16" fill="#F4EFE4"/><ellipse cx="150" cy="150" rx="86" ry="24" fill="#fff"/><ellipse cx="150" cy="146" rx="62" ry="16" fill="${c}"/><path d="M110 138q10-10 24-4M140 132q14-8 26 2M168 136q12-4 18 6" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" opacity=".7"/>`,
    burger: `<ellipse cx="150" cy="162" rx="100" ry="13" fill="#F4EFE4"/><path d="M60 150h180q-6-34-40-44l-4-18q-46-12-92 0l-4 18q-34 10-40 44Z" fill="${c}"/><path d="M62 128q44-14 88-2t88 2q-40 12-88 10t-88-10Z" fill="#7A4A22"/><path d="M70 108h160q4 8-2 12H72q-6-4-2-12Z" fill="#F2C14E"/><g fill="#5F7A33"><circle cx="120" cy="96" r="4"/><circle cx="160" cy="92" r="4"/><circle cx="182" cy="100" r="4"/></g>`,
    pizza: `<ellipse cx="150" cy="160" rx="100" ry="14" fill="#F4EFE4"/><path d="M150 62a88 88 0 0 1 76 44L96 178A88 88 0 0 1 150 62Z" fill="#E8B04B"/><path d="M150 62a88 88 0 0 1 76 44L150 150Z" fill="#D89A3E"/><circle cx="160" cy="110" r="13" fill="#C0392B"/><circle cx="140" cy="140" r="11" fill="#C0392B"/><circle cx="176" cy="132" r="10" fill="#C0392B"/><g fill="#5F7A33"><circle cx="150" cy="86" r="5"/><circle cx="128" cy="116" r="5"/><circle cx="168" cy="152" r="5"/></g>`,
    salad: `<ellipse cx="150" cy="160" rx="100" ry="14" fill="#F4EFE4"/><path d="M70 118h160q-4 44-42 52H112q-38-8-42-52Z" fill="#fff"/><g><ellipse cx="120" cy="112" rx="20" ry="9" fill="#5F7A33" transform="rotate(-14 120 112)"/><ellipse cx="152" cy="106" rx="22" ry="10" fill="#7A9A44" transform="rotate(8 152 106)"/><ellipse cx="180" cy="116" rx="18" ry="8" fill="#5F7A33" transform="rotate(20 180 116)"/><circle cx="140" cy="118" r="7" fill="#C0392B"/><circle cx="170" cy="112" r="6" fill="#E8A13C"/></g>`,
    soup: `<ellipse cx="150" cy="162" rx="98" ry="13" fill="#F4EFE4"/><path d="M76 108h148v44q0 18-20 20H96q-20-2-20-20Z" fill="#fff"/><ellipse cx="150" cy="108" rx="74" ry="14" fill="${c}"/><path d="M120 100q10-12 22-2M160 96q12-10 20 2" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" opacity=".8"/><path d="M196 96h14a8 8 0 0 1 0 16h-12" fill="none" stroke="#fff" stroke-width="7"/>`,
    sandwich: `<ellipse cx="150" cy="162" rx="100" ry="13" fill="#F4EFE4"/><path d="M70 92l80 34 80-34v44q0 10-10 10H80q-10 0-10-10Z" fill="#E8C07A"/><path d="M76 104l74 30 74-30v-8L150 128 76 96Z" fill="#8A5A34"/><path d="M96 138h108q4 4 0 8H96q-4-4 0-8Z" fill="#5F7A33"/><path d="M104 146h92" stroke="#C0392B" stroke-width="6" stroke-linecap="round"/>`,
    wrap: `<ellipse cx="150" cy="162" rx="100" ry="13" fill="#F4EFE4"/><path d="M70 118q40-30 80-8t80 8q-30 26-80 24t-80-24Z" fill="#E8C07A"/><path d="M92 112q30-18 58-4t58 6" fill="none" stroke="#8A5A34" stroke-width="6" stroke-linecap="round"/><circle cx="130" cy="122" r="6" fill="#5F7A33"/><circle cx="165" cy="118" r="6" fill="#C0392B"/>`,
  };
  // Backdrop tint varies by category, inside the brand greens
  const bg = { 'Hot Coffee': '#395736', 'Iced Coffee': '#4A6F46', Espresso: '#2A4128', Pastries: '#54704A', 'Tea & Cold Drinks': '#3F6148',
               'Breakfast': '#4A5D3A', 'Sweet Breakfast': '#6B5636', 'Hot Tea': '#3F6148', 'Iced Tea': '#4A6F46', Hibiscus: '#5C3A4A',
               'Cakes & Croissants': '#6B5636', Mojitos: '#3E5C46', 'Signature Refreshers': '#4A6F46', 'Fresh Juice': '#54704A',
               'Main Course': '#3E4A34', Burgers: '#54402C', 'Sandwiches & Wraps': '#5A4A2E', Pasta: '#54402C',
               'Salads': '#3E5C3A', Pizza: '#6B3A2E', 'Side Sauces & Dressings': '#54402C', Soups: '#4A5D3A' }[item.cat] || '#395736';
  return `<svg viewBox="0 0 300 200" class="h-full w-full" role="img" aria-label="Illustration of ${esc(item.name)}" preserveAspectRatio="xMidYMid slice"><rect width="300" height="200" fill="${bg}"/><circle cx="150" cy="105" r="88" fill="#fff" opacity=".07"/>${shapes[item.art]}</svg>`;
}

/* Hero cup with the logo's twin flame wisps as steam */
$('#hero-art').innerHTML = `<svg viewBox="0 0 400 400" class="w-full">
  <circle cx="200" cy="215" r="170" fill="none" stroke="#C5A049" stroke-width="1.500" opacity=".6"/>
  <g class="steam" fill="#C5A049"><path class="wisp" d="M208 40c-34 36-6 56 8 75 13 18 12 36-6 52 8-24-3-37-19-55-20-23-18-50 17-72Z"/><path class="wisp" d="M164 90c-23 25-4 39 5 52s8 25-4 35c5-16-2-25-13-37-13-16-12-35 12-50Z"/></g>
  <ellipse cx="198" cy="342" rx="140" ry="20" fill="#F4EFE4"/>
  <path d="M290 224q58-4 50 38t-70 40" fill="none" stroke="#F4EFE4" stroke-width="18"/>
  <path d="M98 198h204q-6 132-102 140-96-8-102-140Z" fill="#F4EFE4"/>
  <ellipse cx="200" cy="198" rx="102" ry="24" fill="#F4EFE4"/><ellipse cx="200" cy="200" rx="90" ry="17" fill="#8A5A34"/>
  <path class="pour" d="M200 -10V198" pathLength="1" fill="none" stroke="#B9854F" stroke-width="9" stroke-linecap="round"/>
  <path class="foam" d="M200 190c36 0 40 17 0 20-40-3-36-20 0-20Z" fill="#E9CFA4"/></svg>`;

/* ---------- State (persisted per browser) ---------- */
const KEY = '9one-state-v1';
const DAY = 864e5;
const line = (id, choice = {}, qty = 1) => ({ id, choice: { ...defaults(byId[id]), ...choice }, qty });
function defaults(item) {
  if (!item) return {};
  const d = Object.fromEntries(Object.entries(OPTIONS[item.opt]).map(([g, v]) => [g, Object.keys(v)[0]]));
  if (d.Size) d.Size = 'M';
  return d;
}
const unit = (l) => {
  const it = byId[l.id];
  if (!it) return 0;
  return it.price + Object.entries(l.choice).reduce((s, [g, v]) => s + (OPTIONS[it.opt]?.[g]?.[v] ?? 0), 0);
};
const sum = (lines) => lines.reduce((s, l) => s + unit(l) * l.qty, 0);

function seed() {
  const now = Date.now();
  const order = (no, ago, lines, extra = {}) => ({ no, at: now - ago, lines, total: sum(lines), done: true, ...extra });
  return {
    soldOut: {}, prices: {}, custom: [],
    branches: [                                          // sample branches; hours are 24h clock
      { id: 'b1', name: 'Olaya', area: 'Address to be confirmed', open: 7, close: 23, late: 1, week: [1180, 1345, 990, 1520, 1875, 1640] },
      { id: 'b2', name: 'Al Nakheel', area: 'Address to be confirmed', open: 8, close: 0, late: 2, week: [860, 940, 780, 1110, 1490, 1205] },
    ],
    team: [{ name: 'Sara', role: 'Shift lead', on: true, branch: 'b1' }, { name: 'Omar', role: 'Barista', on: true, branch: 'b1' }, { name: 'Lina', role: 'Cashier', on: false, branch: 'b2' }],
    shop: [                                              // other customers' sample orders
      { ...order(1045, 26 * 60000, [line('v60'), line('coconut-cake')]), customer: 'Faisal', done: false, status: 2 },
      { ...order(1046, 14 * 60000, [line('spanish', {}, 2)]), customer: 'Noura', done: false, status: 1, branch: 'b2' },
      { ...order(1047, 9 * 60000, [line('flat', { Milk: 'Oat' }), line('cookies')]), customer: 'Khalid', done: false, status: 0, branch: 'b2' },
      { ...order(1044, 70 * 60000, [line('latte', {}, 2), line('cookies')]), customer: 'Reem' },
    ],
    cart: [], points: 460, favorites: ['latte', 'spanish', 'croissant'],
    profile: { name: 'Guest', email: '', milk: 'Whole' },
    orders: [
      order(1048, 5000, [line('latte'), line('croissant')], { done: false }),
      order(1041, 2 * DAY, [line('spanish', { Size: 'L', Milk: 'Oat' }, 2)]),
      order(1033, 6 * DAY, [line('espresso', { Shot: 'Double' }), line('cookies')]),
      order(1019, 13 * DAY, [line('matcha-latte', { Milk: 'Almond' }), line('cookies', {}, 2)]),
    ],
  };
}
const fillMissing = () => {
  const fresh = seed();
  Object.keys(fresh).forEach((k) => (state[k] ??= fresh[k]));
  // Upgrade data saved before branches existed
  const first = state.branches[0].id;
  if (Array.isArray(state.soldOut)) state.soldOut = { [first]: state.soldOut };
  [...state.orders, ...state.shop, ...state.team].forEach((x) => (x.branch ??= first));
  delete state.paused; delete state.week;
  applyMenu();
};
let state;
function initState() {
  try { state = JSON.parse(localStorage.getItem(KEY)); } catch (e) { /* storage unavailable */ }
  if (!state || !Array.isArray(state.orders)) state = seed();
  fillMissing();
}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} };

const picks = {};                       // current size/milk choice per menu card
const pick = (item) => (picks[item.id] ||= { ...defaults(item), ...(OPTIONS[item.opt].Milk ? { Milk: state.profile.milk } : {}) });
let category = 'All';
let tab = 'overview';

/* ---------- Theme ---------- */
const systemDark = matchMedia('(prefers-color-scheme: dark)');
const savedTheme = () => { try { return localStorage.getItem('9one-theme'); } catch (e) { return null; } };
let themeChoice = savedTheme() || 'system';
function setTheme(choice, origin) {
  themeChoice = choice;
  try { choice === 'system' ? localStorage.removeItem('9one-theme') : localStorage.setItem('9one-theme', choice); } catch (e) {}
  if (!origin || !document.startViewTransition || calm.matches) return applyTheme(choice);
  const r = origin.getBoundingClientRect(), root = document.documentElement;
  root.style.setProperty('--x', r.left + r.width / 2 + 'px');
  root.style.setProperty('--y', r.top + r.height / 2 + 'px');
  root.classList.add('theme-swap');
  document.startViewTransition(() => applyTheme(choice)).finished.finally(() => root.classList.remove('theme-swap'));
}
function applyTheme(choice) {
  const dark = choice === 'system' ? systemDark.matches : choice === 'dark';
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  $('#theme-btn').setAttribute('aria-label', dark ? 'Switch to light theme' : 'Switch to dark theme');
  $$('[data-theme-choice]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.themeChoice === choice));
}
systemDark.addEventListener('change', () => themeChoice === 'system' && setTheme('system'));

/* ---------- Rendering ---------- */
const heart = (id) => {
  const on = state.favorites.includes(id);
  return `<button class="icon-btn absolute top-2 right-2 bg-surface/90 ${on ? 'text-accent' : 'text-muted'}" data-action="fav" data-id="${id}" aria-pressed="${on}" aria-label="Favorite ${esc(byId[id].name)}"><svg class="size-5" viewBox="0 0 24 24" fill="${on ? 'currentColor' : 'none'}" stroke="currentColor" stroke-width="1.8"><path d="M12 20s-8-4.7-8-10.500A4.500 4.500 0 0 1 12 7a4.500 4.500 0 0 1 8 2.500C20 15.300 12 20 12 20Z"/></svg></button>`;
};

function card(item) {
  const choice = pick(item);
  const groups = Object.entries(OPTIONS[item.opt]).map(([group, values]) =>
    `<div class="flex flex-wrap gap-1.5" role="group" aria-label="${group} for ${esc(item.name)}">${Object.entries(values).map(([v, extra]) =>
      `<button class="pill" data-action="pick" data-id="${item.id}" data-group="${group}" data-value="${v}" aria-pressed="${choice[group] === v}"${extra ? ` title="+${money(extra)}"` : ''}>${v}</button>`).join('')}</div>`).join('');
  return `<article class="card group flex min-w-0 flex-col overflow-hidden" data-card="${item.id}">
    <div class="relative aspect-3/2 overflow-hidden"><div class="h-full transition-transform duration-500 group-hover:scale-105">${art(item)}</div>${heart(item.id)}</div>
    <div class="flex flex-1 flex-col gap-3 p-4">
      <div><h3 class="text-xl font-semibold">${esc(item.name)}</h3><p class="mt-1 text-sm text-muted">${esc(item.desc)}</p></div>
      <div class="mt-auto space-y-1.5">${groups}</div>
      <div class="flex items-center justify-between gap-2 border-t border-line pt-3">
        <span class="text-lg font-bold" data-price>${money(unit({ id: item.id, choice }))}</span>
        <button class="btn-gold" data-action="add" data-id="${item.id}" ${isOut(item.id) ? 'disabled' : ''}>${isOut(item.id) ? 'Sold out' : 'Add to order'}</button>
      </div></div></article>`;
}

function renderSignatures() {
  const featured = MENU.filter((m) => m.is_featured).slice(0, 4);
  $('#signatures').innerHTML = featured.map((m) => {
    return `<article class="card group flex flex-col overflow-hidden hover:-translate-y-1 hover:border-gold motion-safe:transition-transform">
      <div class="relative aspect-4/3">${art(m)}${heart(m.id)}</div>
      <div class="flex flex-1 flex-col p-4"><h3 class="text-xl font-semibold">${esc(m.name)}</h3><p class="mt-1 flex-1 text-sm text-muted">${esc(m.desc)}</p>
      <div class="mt-4 flex items-center justify-between gap-2"><span class="font-bold">${money(unit(line(m.id)))}</span><button class="btn-green" data-action="quick-add" data-id="${m.id}" aria-label="Add ${esc(m.name)} to your order, medium" ${isOut(m.id) ? 'disabled' : ''}>${isOut(m.id) ? 'Sold out' : 'Add'}</button></div></div></article>`;
  }).join('');
}

function renderMenu() {
  const q = $('#search').value.trim().toLowerCase();
  const list = MENU.filter((m) => (category === 'All' || m.cat === category) && `${m.name} ${m.desc} ${m.cat}`.toLowerCase().includes(q));
  $('#filters').innerHTML = CATEGORIES.map((c) => `<button class="pill shrink-0 px-4 text-sm" data-action="category" data-value="${c}" aria-pressed="${c === category}">${c}</button>`).join('');
  $('#grid').innerHTML = list.map(card).join('');
  $('#no-results').hidden = list.length > 0;
  $('#count').textContent = `${list.length} items shown`;
}

const describe = (l) => Object.values(l.choice).join(', ');

function renderCart() {
  const count = state.cart.reduce((s, l) => s + l.qty, 0);
  $$('[data-badge]').forEach((b) => { b.hidden = !count; b.textContent = count > 99 ? '99+' : count; });
  ['#cart-btn', '#cart-tab'].forEach((s) => $(s).setAttribute('aria-label', `View your order, ${count} item${count === 1 ? '' : 's'}`));
  $('#cart-foot').hidden = !count;
  $('#cart-items').innerHTML = count ? state.cart.map((l, i) => `<li class="flex gap-3 py-4">
      <div class="size-16 shrink-0 overflow-hidden rounded-xl">${art(byId[l.id])}</div>
      <div class="min-w-0 flex-1"><div class="flex justify-between gap-2"><p class="font-semibold">${esc(byId[l.id].name)}</p><p class="shrink-0 text-sm font-bold">${money(unit(l) * l.qty)}</p></div>
        <p class="text-sm text-muted">${describe(l)}</p>
        <div class="mt-2 flex items-center gap-1">
          <button class="pill" data-action="qty" data-i="${i}" data-d="-1" aria-label="Decrease quantity">−</button>
          <span class="w-8 text-center font-semibold">${l.qty}</span>
          <button class="pill" data-action="qty" data-i="${i}" data-d="1" aria-label="Increase quantity">+</button>
          <button class="btn ml-auto px-2 text-muted underline" data-action="remove" data-i="${i}">Remove</button>
        </div></div></li>`).join('')
    : `<li class="py-12 text-center"><p class="font-display text-2xl">Your order is empty</p><p class="mt-2 text-muted">Add a drink or a pastry to get started.</p><a href="#menu" class="btn-green mt-4" data-action="close">Browse the menu</a></li>`;

  const hasPastry = state.cart.some((l) => byId[l.id].cat === 'Pastries');
  if (count && !hasPastry && !isOut('croissant')) {
    $('#cart-items').insertAdjacentHTML('beforeend', `<li class="py-4"><div class="flex items-center gap-3 rounded-2xl border border-dashed border-gold p-3">
      <div class="size-14 shrink-0 overflow-hidden rounded-xl">${art(byId.croissant)}</div>
      <div class="min-w-0 flex-1"><p class="text-sm text-muted">Goes well with your drink</p><p class="font-semibold">Butter Croissant, ${money(byId.croissant.price)}</p></div>
      <button class="btn-green px-4" data-action="pair">Add</button></div></li>`);
  }

  const { subtotal, discount } = totals();
  const eligible = state.points >= 200 && state.cart.some((l) => byId[l.id].cat !== 'Pastries');
  $('#reward-row').hidden = !eligible;
  if (!eligible) $('#use-reward').checked = false;
  $('#subtotal').textContent = money(subtotal);
  $('#discount-row').hidden = !discount;
  $('#discount').textContent = '− ' + money(discount);
  $('#total').textContent = money(subtotal - discount);
  const gone = state.cart.find((l) => isOut(l.id));
  const block = branch().paused ? `${branch().name} is not taking online orders right now. Choose another branch.` : gone ? `${byId[gone.id].name} is sold out at ${branch().name}. Remove it or change branch.` : '';
  $('#checkout').disabled = !!block;
  $('#cart-note').textContent = block;
  $('#cart-note').hidden = !block;
  updateCartBar();
}
function totals() {
  const drinks = state.cart.filter((l) => byId[l.id].cat !== 'Pastries').map(unit);
  const discount = $('#use-reward').checked && state.points >= 200 && drinks.length ? Math.min(...drinks) : 0;
  return { subtotal: sum(state.cart), discount };
}

/* Order status is set from the staff dashboard: 0 received, 1 brewing, 2 ready. */
const STEPS = ['Received', 'Brewing', 'Ready for Pickup'];
const stage = (o) => o.status || 0;
const summary = (o) => o.lines.map((l) => `${l.qty} × ${esc(byId[l.id].name)} (${describe(l)})`).join('; ');

function renderDashboard() {
  const active = state.orders.filter((o) => !o.done);
  const past = state.orders.filter((o) => o.done);
  $('#greeting').textContent = `Hello, ${state.profile.name}`;
  $$('[data-user-name]').forEach((el) => (el.textContent = state.profile.name));

  const tabs = [['overview', 'Overview', 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z'], ['orders', 'Orders', 'M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6'],
    ['favorites', 'Favorites', 'M12 20s-8-4.700-8-10.500A4.500 4.500 0 0 1 12 7a4.500 4.500 0 0 1 8 2.500C20 15.300 12 20 12 20Z'], ['settings', 'Settings', 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4 21a8 8 0 0 1 16 0']];
  $$('[data-tabs]').forEach((el) => {
    el.innerHTML = tabs.map(([id, label, d]) => `<button role="tab" class="${el.dataset.tabs === 'side' ? 'side' : 'subtab'}" data-action="tab" data-value="${id}" aria-selected="${tab === id}">${el.dataset.tabs === 'side' ? `<svg class="size-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><path d="${d}"/></svg>` : ''}${label}</button>`).join('');
  });
  $$('[data-panel]').forEach((p) => (p.hidden = p.dataset.panel !== tab));

  const rewards = Math.floor(state.points / 200);
  $('#stats').innerHTML = [['Loyalty points', state.points, `${200 - (state.points % 200)} to your next reward`], ['Active orders', active.length, 'Being prepared or waiting'], ['Total orders', state.orders.length, 'Since you joined'], ['Rewards available', rewards, 'Each is one free drink']]
    .map(([k, v, note]) => `<div class="card flex min-w-0 flex-col p-4"><dt class="text-sm font-semibold text-muted">${k}</dt><dd class="my-1 font-display text-4xl text-accent">${v}</dd><dd class="text-xs text-muted">${note}</dd></div>`).join('');

  const progress = (state.points % 200) / 200;
  $('#reward-meter').innerHTML = `${levelCup('reward', progress, false)}<div class="min-w-0 flex-1">
    <h2 class="text-xl font-semibold">Your next free drink</h2>
    <p class="mt-1 text-sm text-muted">${state.points % 200} of 200 points. ${rewards ? `You also have ${rewards} ready to use on your order.` : 'Every dollar earns one point.'}</p></div>`;

  $('#active').innerHTML = active.map((o) => {
    const s = stage(o);
    return `<article class="card p-4 sm:p-5"><div class="flex flex-wrap justify-between gap-2"><h3 class="text-xl font-semibold">Order #${o.no}</h3><p class="font-bold">${money(o.total)}</p></div>
      <p class="text-sm font-semibold text-accent">Pickup at ${esc(branch(o.branch).name)}</p>
      <div class="mt-2 flex items-center gap-3">${levelCup('o' + o.no, [.2, .6, 1][s], s > 0)}<div class="min-w-0"><p class="font-display text-lg">${['We have your order', 'Your drink is brewing', 'Ready at the counter'][s]}</p><p class="text-sm text-muted">${summary(o)}</p></div></div>
      <ol class="isolate mt-5 grid grid-cols-3" aria-label="Order progress">${STEPS.map((name, i) => `<li class="relative text-center" ${i === s ? 'aria-current="step"' : ''}>
        ${i ? `<span class="absolute top-4 right-1/2 h-1 w-full -translate-y-1/2 ${i <= s ? 'bg-gold' : 'bg-line'}"></span>` : ''}
        <span class="relative z-10 mx-auto flex size-8 items-center justify-center rounded-full text-sm font-bold ${i <= s ? 'bg-gold text-on-gold' : 'bg-line text-muted'}">${i < s ? '✓' : i + 1}</span>
        <span class="mt-2 block px-1 text-xs ${i === s ? 'font-bold' : 'text-muted'}">${name}</span></li>`).join('')}</ol>
      ${s === 2 ? `<button class="btn-green mt-4 w-full sm:w-auto" data-action="collect" data-no="${o.no}">I picked it up</button>` : ''}</article>`;
  }).join('') || `<div class="card p-6 text-center"><p class="text-muted">No orders in progress.</p><a href="#menu" class="btn-gold mt-3">Order something</a></div>`;

  $('#history').innerHTML = past.map((o) => `<article class="card flex flex-col gap-3 p-4 md:flex-row md:items-center">
      <div class="min-w-0 flex-1"><div class="flex flex-wrap items-center gap-2"><h3 class="text-lg font-semibold">Order #${o.no}</h3>
        <span class="rounded-full bg-forest px-2.5 py-0.5 text-xs font-bold text-white">Completed</span>
        <span class="text-xs text-muted">${new Date(o.at).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}, ${esc(branch(o.branch).name)}</span></div>
        <p class="mt-1 text-sm text-muted">${summary(o)}</p></div>
      <div class="flex items-center justify-between gap-4"><p class="font-bold">${money(o.total)}</p><button class="btn-line" data-action="reorder" data-no="${o.no}">Reorder</button></div></article>`).join('')
    || `<p class="card p-6 text-muted">Completed orders will appear here.</p>`;

  $('#favorites').innerHTML = state.favorites.filter((id) => byId[id]).map((id) => `<article class="card overflow-hidden"><div class="relative aspect-video">${art(byId[id])}${heart(id)}</div>
      <div class="flex items-center justify-between gap-2 p-3"><div class="min-w-0"><h3 class="font-semibold">${esc(byId[id].name)}</h3><p class="text-sm text-muted">${money(unit(line(id)))}</p></div>
      <button class="btn-gold shrink-0" data-action="quick-add" data-id="${id}" ${isOut(id) ? 'disabled' : ''}>${isOut(id) ? 'Sold out' : 'Add'}</button></div></article>`).join('')
    || `<p class="card p-6 text-muted sm:col-span-full">Tap the heart on any menu item to save it here.</p>`;
}

/* ---------- Actions ---------- */
let toastTimer;
function toast(msg) {
  const t = $('#toast');
  t.textContent = msg; t.style.opacity = 1;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.style.opacity = 0), 3200);
}
function addToCart(entry) {
  if (!byId[entry.id] || isOut(entry.id)) return false;
  const same = state.cart.find((l) => l.id === entry.id && describe(l) === describe(entry));
  if (same) same.qty += entry.qty; else state.cart.push({ ...entry, choice: { ...entry.choice } });
  save(); renderCart();
  return true;
}
const closeDrawers = () => $$('dialog[open]').forEach((d) => d.close());

const actions = {
  'toggle-theme': (el) => setTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark', el),
  'open-cart': () => { renderCart(); $('#cart').showModal(); },
  close: closeDrawers,
  category: (el) => { category = el.dataset.value; renderMenu(); $(`#filters [data-value="${category}"]`).focus(); },
  'reset-search': () => { $('#search').value = ''; category = 'All'; renderMenu(); },
  pick: (el) => {
    const { id, group, value } = el.dataset;
    pick(byId[id])[group] = value;
    $$(`[data-group="${group}"]`, el.parentElement).forEach((b) => b.setAttribute('aria-pressed', b === el));
    $('[data-price]', el.closest('[data-card]')).textContent = money(unit({ id, choice: picks[id] }));
  },
  add: (el) => { const m = byId[el.dataset.id]; addToCart({ id: m.id, choice: pick(m), qty: 1 }); flyToCart(el); toast(`${m.name} added to your order`); },
  'quick-add': (el) => { const m = byId[el.dataset.id]; addToCart(line(m.id, OPTIONS[m.opt].Milk ? { Milk: state.profile.milk } : {})); flyToCart(el); toast(`${m.name} added to your order`); },
  qty: (el) => {
    const i = +el.dataset.i;
    state.cart[i].qty = Math.min(20, state.cart[i].qty + +el.dataset.d);
    if (state.cart[i].qty < 1) state.cart.splice(i, 1);
    save(); renderCart();
    ($(`#cart [data-i="${i}"][data-d="${el.dataset.d}"]`) || $('#cart [data-action="close"]')).focus();
  },
  remove: (el) => { state.cart.splice(+el.dataset.i, 1); save(); renderCart(); $('#cart [data-action="close"]').focus(); },
  checkout: () => {
    if (!state.cart.length || branch().paused || state.cart.some((l) => isOut(l.id))) return renderCart();
    const { subtotal, discount } = totals();
    const total = subtotal - discount;
    const no = Math.max(1000, ...[...state.orders, ...state.shop].map((o) => o.no)) + 1;
    state.orders.unshift({ no, at: Date.now(), lines: state.cart, total, done: false, status: 0, customer: state.profile.name, branch: branchId });
    state.points += total - (discount ? 200 : 0);       // 1 point per dollar
    state.cart = []; $('#use-reward').checked = false;
    save(); closeDrawers(); renderCart(); tab = 'overview';
    location.hash = 'account'; renderDashboard();
    toast(`Order #${no} sent to ${branch().name}. Track it here.`);
  },
  reorder: (el) => {
    const lines = state.orders.find((o) => o.no === +el.dataset.no).lines;
    const skipped = lines.filter((l) => !addToCart(l)).length;
    actions['open-cart']();
    if (skipped) { $('#cart-note').textContent = 'Sold out items were left out.'; $('#cart-note').hidden = false; }
  },
  collect: (el) => { state.orders.find((o) => o.no === +el.dataset.no).done = true; save(); renderDashboard(); toast('Enjoy. The order moved to your history.'); },
  fav: (el) => {
    const id = el.dataset.id, f = state.favorites;
    f.includes(id) ? f.splice(f.indexOf(id), 1) : f.push(id);
    save(); renderSignatures(); renderMenu(); renderDashboard();
    if (!calm.matches) $$(`[data-action="fav"][data-id="${id}"] svg`).forEach((s) => s.animate([{ transform: 'scale(.6)' }, { transform: 'scale(1.35)' }, { transform: 'scale(1)' }], 350));
  },
  tab: (el) => { tab = el.dataset.value; transition(renderDashboard); window.scrollTo(0, 0); },
  'order-now': (el, e) => { if (state.cart.length) { e.preventDefault(); actions['open-cart'](); } },
  pair: () => { addToCart(line('croissant')); $('#cart [data-action="close"]').focus(); },
  story: () => { if (current !== 'home') { location.hash = 'home'; route(false); } $('#story').scrollIntoView(); },
};

document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-action], [data-theme-choice], a[href^="#"]');
  if (!el) return;
  if (el.id === 'skip') { e.preventDefault(); $('#main').focus(); return; }
  if (el.dataset.themeChoice) return setTheme(el.dataset.themeChoice, el);
  if (el.tagName === 'A') closeDrawers();
  actions[el.dataset.action]?.(el, e);
});
// Clicking the dimmed backdrop closes a drawer
$$('dialog').forEach((d) => d.addEventListener('click', (e) => e.target === d && d.close()));
$('#search').addEventListener('input', renderMenu);
$$('[data-branch-select]').forEach((el) => el.addEventListener('change', () => chooseBranch(el.value)));
$('#use-reward').addEventListener('change', renderCart);
$('#profile').addEventListener('submit', (e) => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(e.target));
  state.profile = { ...data, name: data.name.trim() || 'Guest' };
  Object.keys(picks).forEach((k) => delete picks[k]);
  save(); renderMenu(); renderDashboard(); toast('Profile saved');
});
$('#newsletter').addEventListener('submit', (e) => {
  e.preventDefault();   // connect your email provider here
  e.target.reset();
  $('#news-msg').textContent = 'Demo form: your address was not sent or stored.';
});

function renderAll() { renderBranches(); renderOpenStatus(); renderSignatures(); renderMenu(); renderCart(); renderDashboard(); renderStaff(); }
const renderStaff = initStaff({
  $, esc, money, describe, toast,
  get state() { return state; }, menu: MENU, categories: CATEGORIES,
  name: (id) => byId[id]?.name ?? 'Removed item',
  branch, hourText,
  toggleTheme: (el) => actions['toggle-theme'](el),
  commit: () => { applyMenu(); save(); renderBranches(); renderOpenStatus(); renderSignatures(); renderMenu(); renderCart(); renderDashboard(); },
  reset: () => { state = seed(); applyMenu(); save(); renderAll(); },
  addItem: ({ name, cat, price, desc }) => {
    const [opt, art, color] = { 'Hot Coffee': ['milk', 'cup', '#B9854F'], 'Iced Coffee': ['milk', 'glass', '#C8975F'], Espresso: ['shot', 'demi', '#4A2716'], Pastries: ['warm', 'cookie', '#B98046'] }[cat] || ['size', 'glass', '#A8324A'];
    state.custom.push({ id: 'c' + Date.now(), name, cat, price, opt, art, color, desc });
  },
});

/* ---------- Router: #home, #menu, #dashboard ---------- */
let current;
function route(animate = true) {
  const at = location.hash.match(/^#at-(\w+)$/);
  if (at) {
    if (liveBranches().some((b) => b.id === at[1])) chooseBranch(at[1]);
    history.replaceState(null, '', '#menu');
  }
  const hash = location.hash.slice(1) === 'dashboard' ? 'account' : location.hash.slice(1);   // old links
  const name = ['menu', 'account', 'staff'].includes(hash) ? hash : 'home';
  if (name === current) return;
  const first = current === undefined;
  current = name;
  closeDrawers();
  const show = () => {
    $$('[data-view]').forEach((v) => (v.hidden = v.dataset.view !== name));
    $$('[data-nav]').forEach((el) => (el.dataset.nav === name ? el.setAttribute('aria-current', 'page') : el.removeAttribute('aria-current')));
    document.title = name === 'home' ? '9ONE CAFÉ' : `${ { menu: 'Menu', account: 'My Account', staff: 'Dashboard' }[name]} | 9ONE CAFÉ`;
    updateCartBar();
    if (name === 'account') renderDashboard();
    // the staff area has its own header and navigation
    ['body > header', '#footer', '#tabbar'].forEach((s) => $(s).classList.toggle('!hidden', name === 'staff'));
    if (name === 'staff') renderStaff();
    if (!first) window.scrollTo({ top: 0, behavior: 'instant' });
  };
  first || animate === false ? show() : transition(show);
}
window.addEventListener('hashchange', () => route());

/* ---------- Menu API ---------- */
async function loadMenu() {
  try {
    const res = await fetch('/api/menu/public?branch=' + branchId);
    if (!res.ok) throw new Error('Failed to load menu');
    const data = await res.json();
    MENU.splice(0, MENU.length, ...data.menu.map((m) => ({
      id: m.id,
      name: m.name,
      cat: m.cat,
      price: m.price, // already in cents
      opt: m.opt || 'size',
      art: m.art || 'cup',
      color: m.color || '#B9854F',
      desc: m.desc || '',
      image: m.image || '',
      is_featured: m.is_featured || false,
      sold_out: m.sold_out || false,
    })));
    // Update categories (mutate so staff.js keeps the same reference)
    CATEGORIES.splice(0, CATEGORIES.length, 'All', ...new Set(MENU.map((m) => m.cat)));
    // Rebuild byId
    Object.keys(byId).forEach((k) => delete byId[k]);
    MENU.forEach((m) => (byId[m.id] = m));
    BASE.splice(0, BASE.length, ...MENU.map((m) => ({ ...m })));
    applyMenu();
    renderMenu(); renderSignatures(); renderCart(); renderDashboard();
  } catch (e) {
    console.error('Failed to load menu:', e);
    // Fallback to empty menu
    MENU.splice(0, MENU.length);
    CATEGORIES.splice(0, CATEGORIES.length, 'All');
  }
}

/* ---------- Boot ---------- */
const logos = $('#logo-src').dataset;
$$('[data-logo]').forEach((img) => (img.src = img.dataset.logo === 'dark' ? logos.onDark : logos.onLight));
$('#year').textContent = new Date().getFullYear();
setTheme(themeChoice);

// Call route immediately to show the correct section based on the URL hash
route();

// Load menu from API first (seed orders need byId), then init state and render
loadMenu().then(() => {
  initState();
  // Sync sold-out flags from the branch
  const bid = branch()?.id ?? branchId;
  state.soldOut = { ...state.soldOut, [bid]: MENU.filter((m) => m.sold_out).map((m) => m.id) };
  Object.assign($('#profile').elements.name, { value: state.profile.name });
  $('#profile').elements.email.value = state.profile.email;
  $('#profile').elements.milk.value = state.profile.milk;
  renderBranches(); renderSignatures(); renderMenu(); renderCart(); renderDashboard(); route();
  renderOpenStatus();
  setInterval(renderOpenStatus, 60000);
});

// The three craft steps light up in order, once, when scrolled into view
new IntersectionObserver(([entry], observer) => {
  if (entry.isIntersecting) { entry.target.classList.add('lit'); observer.disconnect(); }
}, { threshold: .5 }).observe($('#steps'));

// Changes made in another tab (for example the staff dashboard) show up here
window.addEventListener('storage', (e) => {
  if (e.key !== KEY || !e.newValue || !state) return;
  try { state = JSON.parse(e.newValue); } catch (err) { return; }
  fillMissing(); renderAll();
});
})();
