/* 9ONE CAFÉ: pages are server-rendered; this file only handles the theme
   toggle, the cart drawer and small menu interactions. */
(() => {
'use strict';
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const money = (n) => '$' + (n / 100).toFixed(2);

const configEl = $('#cafe-config');
const CONFIG = configEl ? JSON.parse(configEl.textContent) : { options: {}, milk: 'Whole', csrf: '' };
const calm = matchMedia('(prefers-reduced-motion: reduce)');

/* ---------- Toast ---------- */
let toastTimer;
function toast(msg) {
  const t = $('#toast');
  if (!t) return;
  t.textContent = msg; t.style.opacity = 1;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.style.opacity = 0), 3200);
}

/* ---------- API ---------- */
async function api(path, body) {
  const res = await fetch('/api/' + path, {
    method: body === undefined ? 'GET' : 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': CONFIG.csrf },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const json = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(json.error || 'Request failed');
  return json;
}

/* ---------- Theme ---------- */
const systemDark = matchMedia('(prefers-color-scheme: dark)');
const savedTheme = () => { try { return localStorage.getItem('9one-theme'); } catch (e) { return null; } };
let themeChoice = savedTheme() || 'system';
function setTheme(choice, origin) {
  themeChoice = choice;
  try { choice === 'system' ? localStorage.removeItem('9one-theme') : localStorage.setItem('9one-theme', choice); } catch (e) {}
  const apply = () => {
    const dark = choice === 'system' ? systemDark.matches : choice === 'dark';
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
    $$('[data-theme-choice]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.themeChoice === choice));
  };
  if (!origin || !document.startViewTransition || calm.matches) return apply();
  const r = origin.getBoundingClientRect(), root = document.documentElement;
  root.style.setProperty('--x', r.left + r.width / 2 + 'px');
  root.style.setProperty('--y', r.top + r.height / 2 + 'px');
  root.classList.add('theme-swap');
  document.startViewTransition(apply).finished.finally(() => root.classList.remove('theme-swap')).catch(() => {});
}
systemDark.addEventListener('change', () => themeChoice === 'system' && setTheme('system'));

/* ---------- Cart ---------- */
let cart = null;

function renderCart() {
  if (!cart) return;
  const count = cart.count || 0;
  $$('[data-badge]').forEach((b) => { b.hidden = !count; b.textContent = count > 99 ? '99+' : count; });
  ['#cart-btn', '#cart-tab'].forEach((s) => {
    const el = $(s);
    if (el) el.setAttribute('aria-label', `View your order, ${count} item${count === 1 ? '' : 's'}`);
  });
  const foot = $('#cart-foot'), empty = $('#cart-empty'), items = $('#cart-items');
  if (!items) return;
  if (foot) foot.hidden = !count;
  if (empty) empty.hidden = !!count;
  if (!count) { items.innerHTML = ''; updateCartBar(); return; }

  items.innerHTML = cart.lines.map((l, i) => `<li class="flex gap-3 py-4">
      <div class="size-16 shrink-0 overflow-hidden rounded-xl">${l.art || ''}</div>
      <div class="min-w-0 flex-1"><div class="flex justify-between gap-2"><p class="font-semibold">${esc(l.name)}</p><p class="shrink-0 text-sm font-bold">${money(l.total)}</p></div>
        <p class="text-sm text-muted">${esc(l.choice_text)}</p>
        <div class="mt-2 flex items-center gap-1">
          <button class="pill" data-cart="qty" data-i="${i}" data-d="-1" aria-label="Decrease quantity">−</button>
          <span class="w-8 text-center font-semibold">${l.qty}</span>
          <button class="pill" data-cart="qty" data-i="${i}" data-d="1" aria-label="Increase quantity">+</button>
          <button class="btn ml-auto px-2 text-muted underline" data-cart="remove" data-i="${i}">Remove</button>
        </div></div></li>`).join('');

  const tableEl = $('#cart-table');
  if (tableEl) {
    tableEl.hidden = !cart.table;
    if (cart.table) tableEl.textContent = `Table ${cart.table.label} · ${cart.table.branch}`;
  }
  const rewardRow = $('#reward-row'), useReward = $('#use-reward');
  if (rewardRow) rewardRow.hidden = !cart.discount_eligible;
  if (useReward && !cart.discount_eligible) useReward.checked = false;
  if (useReward) useReward.checked = !!cart.reward;
  $('#subtotal').textContent = money(cart.subtotal);
  $('#discount-row').hidden = !cart.discount;
  $('#discount').textContent = '− ' + money(cart.discount);
  const taxRow = $('#tax-row');
  if (taxRow) { taxRow.hidden = !cart.tax; $('#tax').textContent = money(cart.tax); }
  $('#total').textContent = money(cart.total);
  const checkoutBtn = $('#checkout');
  const needsTable = count > 0 && !cart.table;
  if (checkoutBtn) checkoutBtn.disabled = !!cart.block || needsTable;
  const note = $('#cart-note');
  const noteText = cart.block || (needsTable ? 'Scan the QR code on your table to place this order.' : '');
  if (note) { note.textContent = noteText; note.hidden = !noteText; }
  updateCartBar();
}

function updateCartBar() {
  const bar = $('#cart-bar'), footer = $('#footer');
  if (!bar || !footer || !cart) return;
  const count = cart.count || 0;
  const show = count > 0 && !location.pathname.startsWith('/staff');
  bar.hidden = !show;
  bar.innerHTML = show ? `<span>View order (${count})</span><span>${money(cart.total)}</span>` : '';
  footer.classList.toggle('md:pb-24', show);
  footer.classList.toggle('lg:pb-0', show);
}

async function refreshCart() {
  cart = await api('cart');
  renderCart();
}

async function cartAction(path, body) {
  cart = await api(path, body);
  renderCart();
}

/* ---------- Menu card picks ---------- */
function cardChoice(card) {
  const choice = {};
  card.querySelectorAll('[data-pick][aria-pressed="true"]').forEach((b) => {
    choice[b.dataset.group] = b.dataset.value;
  });
  return choice;
}
function cardPrice(card) {
  const base = +card.dataset.base || 0;
  let price = base;
  card.querySelectorAll('[data-pick][aria-pressed="true"]').forEach((b) => {
    price += +b.dataset.extra || 0;
  });
  return price;
}
function updateCardPrice(card) {
  const el = card.querySelector('[data-price]');
  if (el) el.textContent = money(cardPrice(card));
}

async function addItem(slug, choice) {
  try {
    cart = await api('cart/add', { id: slug, choice: choice || {} });
    renderCart();
    toast('Added to your order');
    return true;
  } catch (e) {
    toast(e.message);
    return false;
  }
}

/* ---------- Favorites ---------- */
async function toggleFav(btn) {
  const slug = btn.dataset.fav;
  try {
    const r = await api('favorite', { id: slug });
    const on = r.fav;
    btn.setAttribute('aria-pressed', on);
    btn.classList.toggle('text-accent', on);
    btn.classList.toggle('text-muted', !on);
    const svg = btn.querySelector('svg');
    if (svg) svg.setAttribute('fill', on ? 'currentColor' : 'none');
  } catch (e) { toast(e.message); }
}

/* ---------- Menu filter ---------- */
let activeCat = 'All';
let activeKind = 'all';
const kindMatches = (card) => activeKind === 'all' || card.dataset.kind === activeKind;
function syncCategoryFilters() {
  const cats = new Set(['All']);
  $$('#grid [data-card]').forEach((card) => {
    if (kindMatches(card)) cats.add(card.dataset.cat);
  });
  $$('[data-cat]').forEach((btn) => {
    const show = btn.dataset.cat === 'All' || cats.has(btn.dataset.cat);
    btn.hidden = !show;
    if (!show && btn.dataset.cat === activeCat) activeCat = 'All';
    btn.setAttribute('aria-pressed', btn.dataset.cat === activeCat ? 'true' : 'false');
  });
}
function filterMenu() {
  const q = ($('#search')?.value || '').trim().toLowerCase();
  let shown = 0;
  $$('#grid [data-card]').forEach((card) => {
    const ok = kindMatches(card)
      && (activeCat === 'All' || card.dataset.cat === activeCat)
      && (!q || card.dataset.name.includes(q));
    card.hidden = !ok;
    if (ok) shown++;
  });
  const noResults = $('#no-results');
  if (noResults) noResults.hidden = shown > 0;
  const count = $('#count');
  if (count) count.textContent = `${shown} items shown`;
}

/* ---------- Events ---------- */
document.addEventListener('click', async (e) => {
  const el = e.target.closest('[data-action], [data-theme-choice], [data-fav], [data-quick], [data-add], [data-pick], [data-cart], [data-cat], [data-kind]');
  if (!el) return;

  if (el.dataset.themeChoice) return setTheme(el.dataset.themeChoice, el);
  if (el.dataset.fav) return toggleFav(el);

  const action = el.dataset.action;
  if (action === 'toggle-theme') return setTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark', el);
  if (action === 'open-cart') { const d = $('#cart'); if (d && !d.open) d.showModal(); return; }
  if (action === 'close') { $$('dialog[open]').forEach((d) => d.close()); return; }
  if (action === 'reset-search') {
    const s = $('#search'); if (s) s.value = '';
    activeCat = 'All'; activeKind = 'all';
    $$('[data-kind]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.kind === 'all' ? 'true' : 'false'));
    syncCategoryFilters(); filterMenu(); return;
  }
  if (action === 'checkout') {
    const btn = el;
    btn.disabled = true;
    try {
      const r = await api('cart/checkout', {});
      location.href = r.url || '/menu/';
    } catch (err) {
      toast(err.message);
      btn.disabled = false;
      refreshCart();
    }
    return;
  }

  if (el.dataset.kind !== undefined && el.closest('#kind-filters')) {
    activeKind = el.dataset.kind;
    $$('[data-kind]', el.parentElement).forEach((b) => b.setAttribute('aria-pressed', b === el ? 'true' : 'false'));
    syncCategoryFilters();
    filterMenu();
    return;
  }

  if (el.dataset.cat !== undefined && el.closest('#filters')) {
    activeCat = el.dataset.cat;
    $$('[data-cat]', el.parentElement).forEach((b) => b.setAttribute('aria-pressed', b === el));
    filterMenu();
    return;
  }

  if (el.dataset.pick !== undefined) {
    const card = el.closest('[data-card]');
    if (!card) return;
    $$('[data-group="' + el.dataset.group + '"]', card).forEach((b) => b.setAttribute('aria-pressed', b === el));
    updateCardPrice(card);
    return;
  }

  if (el.dataset.quick) {
    // Quick add uses server-side defaults (size M, usual milk).
    const card = el.closest('article');
    const choice = card ? cardChoice(card) : {};
    await addItem(el.dataset.quick, choice);
    return;
  }

  if (el.dataset.add) {
    const card = el.closest('[data-card]');
    await addItem(el.dataset.add, card ? cardChoice(card) : {});
    return;
  }

  if (el.dataset.cart === 'qty') {
    const i = +el.dataset.i, d = +el.dataset.d;
    const line = cart?.lines?.[i];
    if (line) await cartAction('cart/update', { i, qty: line.qty + d });
    return;
  }
  if (el.dataset.cart === 'remove') {
    await cartAction('cart/remove', { i: +el.dataset.i });
    return;
  }
});

$('#search')?.addEventListener('input', filterMenu);
$$('dialog').forEach((d) => d.addEventListener('click', (e) => e.target === d && d.close()));

/* Cart drawer branch picker + reward checkbox */
$('#cart-branch')?.addEventListener('change', async (e) => {
  try {
    await api('branch', { id: e.target.value });
    await refreshCart();
  } catch (err) { toast(err.message); }
});
$('#use-reward')?.addEventListener('change', async (e) => {
  try {
    cart = await api('cart/reward', { on: e.target.checked });
    renderCart();
  } catch (err) { toast(err.message); }
});

/* Newsletter is a demo form */
$('#newsletter')?.addEventListener('submit', (e) => {
  e.preventDefault();
  e.target.reset();
  const msg = $('#news-msg');
  if (msg) msg.textContent = 'Demo form: your address was not sent or stored.';
});

/* Story steps light up once when scrolled into view */
const stepsEl = $('#steps');
if (stepsEl && 'IntersectionObserver' in window) {
  new IntersectionObserver(([entry], observer) => {
    if (entry.isIntersecting) { entry.target.classList.add('lit'); observer.disconnect(); }
  }, { threshold: .5 }).observe(stepsEl);
}

/* ---------- Boot ---------- */
$('#year').textContent = new Date().getFullYear();
setTheme(themeChoice);
refreshCart().catch(() => {});
})();
