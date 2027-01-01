/* Staff console: server-rendered pages; this only handles the theme toggle. */
(() => {
'use strict';
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const systemDark = matchMedia('(prefers-color-scheme: dark)');
const calm = matchMedia('(prefers-reduced-motion: reduce)');
const savedTheme = () => { try { return localStorage.getItem('9one-theme'); } catch (e) { return null; } };
let themeChoice = savedTheme() || 'system';
function setTheme(choice, origin) {
  themeChoice = choice;
  try { choice === 'system' ? localStorage.removeItem('9one-theme') : localStorage.setItem('9one-theme', choice); } catch (e) {}
  const apply = () => {
    const dark = choice === 'system' ? systemDark.matches : choice === 'dark';
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  };
  if (!origin || !document.startViewTransition || calm.matches) return apply();
  const r = origin.getBoundingClientRect(), root = document.documentElement;
  root.style.setProperty('--x', r.left + r.width / 2 + 'px');
  root.style.setProperty('--y', r.top + r.height / 2 + 'px');
  root.classList.add('theme-swap');
  document.startViewTransition(apply).finished.finally(() => root.classList.remove('theme-swap')).catch(() => {});
}
systemDark.addEventListener('change', () => themeChoice === 'system' && setTheme('system'));
document.addEventListener('click', (e) => {
  const el = e.target.closest('button[data-theme]');
  if (el) setTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark', el);
});
setTheme(themeChoice);

/* ---------- Mobile staff navigation ---------- */
(() => {
  const toggle = document.querySelector('[data-nav-toggle]');
  if (!toggle) return;
  const target = document.getElementById(toggle.getAttribute('aria-controls'));
  const sidebar = target && target.hasAttribute('data-sidebar');
  const overlay = document.querySelector('[data-nav-overlay]');
  let open = false;

  const setOpen = (value) => {
    open = value;
    toggle.setAttribute('aria-expanded', String(value));
    if (sidebar) {
      target.style.translate = value ? '0 0' : '';
      target.toggleAttribute('inert', !value && window.innerWidth < 768);
      if (overlay) overlay.classList.toggle('hidden', !value);
    } else if (target) {
      target.classList.toggle('hidden', !value);
    }
    document.body.style.overflow = value && sidebar ? 'hidden' : '';
  };

  window.addEventListener('resize', () => {
    if (open && window.innerWidth >= 768) setOpen(false);
    else if (sidebar) target.toggleAttribute('inert', !open && window.innerWidth < 768);
  });
  setOpen(false);
  toggle.addEventListener('click', () => setOpen(!open));
  if (overlay) overlay.addEventListener('click', () => setOpen(false));
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') setOpen(false);
  });
  document.addEventListener('click', (e) => {
    if (!open || sidebar || !target) return;
    if (!target.contains(e.target) && !toggle.contains(e.target)) setOpen(false);
  });
  if (target) target.querySelectorAll('a').forEach((a) =>
    a.addEventListener('click', () => setOpen(false)));
})();

/* ---------- New-order alert (orders page) ---------- */
// Beeps until staff acknowledge a newly arrived order. Order numbers are
// tracked in localStorage, and a lightweight poll catches new orders within
// a few seconds instead of waiting for the 30s page refresh.
(() => {
  const banner = document.getElementById('new-order-alert');
  if (!banner) return;

  const KEY = '9one-seen-orders';
  const raw = localStorage.getItem(KEY);
  const seen = new Set(raw ? JSON.parse(raw) : []);
  let primed = raw !== null;

  const persist = () =>
    localStorage.setItem(KEY, JSON.stringify([...seen].slice(-200)));

  let actx = null, timer = null;
  const beep = () => {
    try {
      actx = actx || new (window.AudioContext || window.webkitAudioContext)();
      if (actx.state === 'suspended') actx.resume();
      const o = actx.createOscillator(), g = actx.createGain();
      o.type = 'sine';
      o.frequency.setValueAtTime(880, actx.currentTime);
      o.frequency.setValueAtTime(660, actx.currentTime + 0.18);
      g.gain.setValueAtTime(0.18, actx.currentTime);
      g.gain.exponentialRampToValueAtTime(0.001, actx.currentTime + 0.35);
      o.connect(g).connect(actx.destination);
      o.start();
      o.stop(actx.currentTime + 0.36);
    } catch (e) { /* audio unavailable */ }
  };

  function alertFor(fresh) {
    if (banner.hidden === false) return;   // already alerting
    document.getElementById('new-order-text').textContent =
      fresh.length === 1 ? `New order #${fresh[0]} received` :
      `${fresh.length} new orders received (#${fresh.join(', #')})`;
    banner.hidden = false;
    document.getElementById('ack-order').onclick = () => {
      clearInterval(timer);
      banner.hidden = true;
      fresh.forEach((n) => seen.add(n));
      persist();
    };
    beep();
    timer = setInterval(beep, 1000);
  }

  function ingest(numbers) {
    if (!primed) {
      // First visit: seed silently so existing orders don't all ding.
      numbers.forEach((n) => seen.add(n));
      primed = true;
      persist();
      return;
    }
    const fresh = numbers.filter((n) => !seen.has(n));
    if (fresh.length) alertFor(fresh);
  }

  // Seed from the orders already rendered, then poll for new ones.
  ingest($$('[data-order]').map((c) => +c.dataset.order));
  setInterval(async () => {
    try {
      const r = await fetch('/api/staff/orders');
      if (r.ok) ingest((await r.json()).orders || []);
    } catch (e) { /* network hiccup — try again next tick */ }
  }, 5000);
})();

/* ---------- Take-order page: live option pricing ---------- */
// Each item form carries data-base-price (item price in cents); every
// option radio carries data-extra (its surcharge). The shown price is
// base + the surcharges of the currently selected options.
document.addEventListener('change', (e) => {
  const input = e.target.closest('input[type="radio"][data-extra]');
  if (!input) return;
  const form = input.closest('form[data-base-price]');
  const priceEl = form && form.querySelector('[data-live-price]');
  if (!priceEl) return;
  let extra = 0;
  form.querySelectorAll('input[type="radio"]:checked[data-extra]')
    .forEach((r) => { extra += +r.dataset.extra || 0; });
  const cents = (+form.dataset.basePrice || 0) + extra;
  priceEl.textContent = '$' + (cents / 100).toFixed(2);
});

/* ---------- Take-order page: search + category filter ---------- */
(() => {
  const wrap = document.getElementById('order-wrap');
  if (!wrap) return;
  const sections = $$('[data-order-section]', wrap);
  const search = document.getElementById('order-search');
  const pills = $$('.order-cat-pill');
  const empty = document.getElementById('order-no-results');
  const reset = document.getElementById('order-reset');
  let cat = 'All';

  function apply() {
    const q = (search && search.value || '').trim().toLowerCase();
    let shown = 0;
    sections.forEach((sec) => {
      if (cat !== 'All' && sec.dataset.cat !== cat) {
        sec.hidden = true;
        return;
      }
      let secShown = 0;
      $$('[data-order-card]', sec).forEach((card) => {
        const ok = !q || (card.dataset.name || '').includes(q);
        card.hidden = !ok;
        if (ok) secShown++;
      });
      sec.hidden = secShown === 0;
      shown += secShown;
    });
    if (empty) empty.hidden = shown !== 0;
  }

  pills.forEach((p) => p.addEventListener('click', () => {
    cat = p.dataset.cat;
    pills.forEach((x) => x.setAttribute('aria-pressed', x === p ? 'true' : 'false'));
    apply();
  }));
  if (search) search.addEventListener('input', apply);
  if (reset) reset.addEventListener('click', () => {
    if (search) search.value = '';
    const all = pills.find((p) => p.dataset.cat === 'All');
    if (all) all.click(); else apply();
  });
})();

/* ---------- Take-order page: cart updates without page reload ---------- */
(() => {
  const parts = () => [...document.querySelectorAll('[id^="order-cart-"]')];
  if (!parts().length) return;

  let toast = null, toastTimer = null;
  function showToast(text, bad) {
    if (!toast) {
      toast = document.createElement('div');
      toast.className = 'fixed bottom-4 left-1/2 z-50 -translate-x-1/2 rounded-full px-4 py-2 text-sm font-semibold text-white shadow-lg ' +
        (bad ? 'bg-red-600' : 'bg-forest');
      document.body.appendChild(toast);
    }
    toast.textContent = text;
    toast.className = 'fixed bottom-4 left-1/2 z-50 -translate-x-1/2 rounded-full px-4 py-2 text-sm font-semibold text-white shadow-lg ' +
      (bad ? 'bg-red-600' : 'bg-forest');
    toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toast.hidden = true; }, 2200);
  }

  document.addEventListener('submit', async (e) => {
    const form = e.target.closest('form[data-cart]');
    if (!form || form.dataset.busy) return;
    e.preventDefault();
    form.dataset.busy = '1';
    const isAdd = form.action.endsWith('/add/');
    const submitter = isAdd && e.submitter;
    const oldLabel = submitter ? submitter.textContent : null;
    try {
      const currents = parts();
      const nameInput = currents
        .map((el) => el.querySelector('input[name="name"]')).find(Boolean);
      const nameValue = nameInput ? nameInput.value : '';
      const det = currents
        .map((el) => el.querySelector('details')).find(Boolean);
      const wasOpen = det ? det.open : false;
      const res = await fetch(form.action, {
        method: 'POST',
        body: new FormData(form),
        headers: { 'X-Requested-With': 'XMLHttpRequest' },
      });
      const data = await res.json().catch(() => null);
      if (!res.ok || !data || data.ok === false) {
        showToast((data && data.error) || 'Could not update the order', true);
        return;
      }
      const fresh = document.createElement('div');
      fresh.innerHTML = data.html;
      fresh.querySelectorAll('[id^="order-cart-"]').forEach((el) => {
        const old = document.getElementById(el.id);
        if (old) old.replaceWith(el);
      });
      if (nameValue) {
        document.querySelectorAll(
          '#order-cart-desktop input[name="name"], #order-cart-mobile input[name="name"]')
          .forEach((ni) => { ni.value = nameValue; });
      }
      const nd = document.querySelector('#order-cart-mobile details');
      if (nd && wasOpen) nd.open = true;
      if (data.item) showToast(`${data.item} added`);
    } catch (err) {
      form.submit();   // no JS/network — fall back to a normal post
      return;
    } finally {
      delete form.dataset.busy;
    }
    if (oldLabel !== null && submitter && submitter.isConnected) {
      submitter.textContent = 'Added ✓';
      setTimeout(() => { submitter.textContent = oldLabel; }, 900);
    }
  });
})();
})();
