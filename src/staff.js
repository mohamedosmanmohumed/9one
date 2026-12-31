/* Staff and admin dashboard (#staff). Real sign-in and role checks via /api/*.
   Roles: admin sees every branch; manager, cashier and waiter see only their
   assigned branch. Waiters see orders; cashiers add the menu; managers get the
   branch overview and team list; admins manage branches, staff and transfers. */
function initStaff(app) {
  const { $, esc } = app;
  const money = (n) => '$' + (n / 100).toFixed(2);
  const root = $('#staff-root');

  const PAGES = {
    admin: [['overview', 'Overview'], ['orders', 'Orders'], ['menu', 'Menu'], ['team', 'Team'], ['branches', 'Branches']],
    manager: [['overview', 'Overview'], ['orders', 'Orders'], ['menu', 'Menu'], ['team', 'Team']],
    cashier: [['orders', 'Orders'], ['menu', 'Menu']],
    waiter: [['orders', 'Orders']],
  };
  const ICONS = {
    overview: 'M4 20V10M10 20V4M16 20v-7M22 20H2', orders: 'M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6',
    menu: 'M5 9h11v5a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5zM16 10h1.5a2.5 2.5 0 0 1 0 5H16M8 3v3M12 3v3',
    team: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM2 21a7 7 0 0 1 14 0M16 4a4 4 0 0 1 0 7M18 14a7 7 0 0 1 4 7',
    branches: 'M3 21h18M5 21V8l7-5 7 5v13M9 21v-5h6v5',
    settings: 'M4 7h10M18 7h2M4 17h2M10 17h10M16 4v6M8 14v6',
  };
  const icon = (d) => `<svg class="size-5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;
  const NEXT = ['Start preparing', 'Mark as ready', 'Hand over'];

  let me = null;            // null = not signed in (or not checked yet)
  let checked = false;
  let page = (() => { try { return sessionStorage.getItem('9one-staff-page') || 'orders'; } catch (e) { return 'orders'; } })();
  let at = 'all';           // branch scope; staff roles are locked to their branch
  let data = { branches: [], orders: [], overview: null, menu: [], staff: [] };
  let busy = false;

  /* ---------- API ---------- */
  let menuAt = null;       // which branch's stock flags the menu page manages (admin, "all" view)

  const csrf = () => (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || '';
  async function api(path, method = 'GET', body) {
    const res = await fetch('/api/' + path, {
      method,
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf() },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const json = await res.json().catch(() => ({}));
    if (!res.ok) throw Object.assign(new Error(json.error || 'Request failed'), { status: res.status });
    return json;
  }
  const branchQuery = () => {
    if (!me.sees_all) return '';
    return at === 'all' ? 'branch=all' : `branch=${at}`;
  };
  const qs = (extra = '') => [branchQuery(), extra].filter(Boolean).join('&');

  async function refresh() {
    if (busy) return;
    busy = true;
    try {
      if (!me) {
        const { me: who } = await api('me');
        me = who;
        if (!me.sees_all) at = String(me.branch);
        else if (at !== 'all' && !data.branches.some((b) => String(b.id) === at)) at = 'all';
      }
      const branches = await api('branches?scope=' + (me.sees_all ? 'all' : 'own'));
      data.branches = branches.branches;
      if (me.sees_all && at !== 'all' && !data.branches.some((b) => String(b.id) === at)) at = 'all';
      if (!data.branches.some((b) => String(b.id) === String(menuAt))) menuAt = null;
      const jobs = [];
      if (page === 'orders') jobs.push(api('orders?' + qs('done=0')).then((r) => (data.orders = r.orders)));
      if (page === 'overview') jobs.push(api('overview?' + qs()).then((r) => (data.overview = r)));
      if (page === 'menu') { const mb = menuBranch(); jobs.push(api('menu' + (mb ? '?branch=' + mb : '')).then((r) => (data.menu = r.menu))); }
      if (page === 'team') jobs.push(api('staff?' + qs()).then((r) => (data.staff = r.staff)));
      await Promise.all(jobs);
    } catch (e) {
      if (e.status === 401) { me = null; }
      else app.toast(e.message);
    } finally {
      busy = false;
      checked = true;
      render();
    }
  }

  /* ---------- Pieces ---------- */
  const branchName = (id) => esc((data.branches.find((b) => String(b.id) === String(id)) || {}).name || '—');
  const branchOptions = (selected) => data.branches.map((b) =>
    `<option value="${b.id}" ${String(b.id) === String(selected) ? 'selected' : ''}>${esc(b.name)}${b.hidden ? ' (hidden)' : ''}</option>`).join('');
  const choiceText = (l) => Object.values(l.choice || {}).join(', ');

  function loginView() {
    const logo = $('#logo-src')?.dataset.onDark || '';
    return `<div class="flex min-h-dvh items-center justify-center bg-forest-deep p-4">
      <div class="pointer-events-none absolute inset-0 opacity-[.07]" style="background-image:radial-gradient(circle at 1px 1px, #C5A049 1px, transparent 0);background-size:26px 26px"></div>
      <form id="staff-login" class="card relative w-full max-w-sm space-y-5 p-7 sm:p-9">
        <div class="text-center">
          ${logo ? `<img src="${logo}" alt="9ONE CAFÉ" class="mx-auto h-10 w-auto">` : '<p class="font-display text-3xl font-semibold">9ONE CAFÉ</p>'}
          <p class="mt-3 text-sm font-semibold tracking-wide text-muted uppercase">Staff sign in</p>
          <p class="mt-1 text-sm text-muted">Owners, managers, cashiers and waiters each see only what their role allows.</p>
        </div>
        <label class="block text-sm font-semibold">Username<input name="username" required autocomplete="username" class="field mt-1.5"></label>
        <label class="block text-sm font-semibold">Password<input name="password" type="password" required autocomplete="current-password" class="field mt-1.5"></label>
        <p id="login-error" role="alert" class="hidden text-sm font-semibold text-red-600"></p>
        <button class="btn-gold min-h-12 w-full">Sign in</button>
      </form></div>`;
  }

  const NAV_CLS = 'flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-semibold transition-colors';
  const navBtn = (id, label, mobile) => {
    const active = id === page;
    const inner = `${icon(ICONS[id])}<span class="${mobile ? '' : 'truncate'}">${label}</span>`;
    return mobile
      ? `<button class="flex shrink-0 items-center gap-2 rounded-full px-4 py-2 text-sm font-semibold whitespace-nowrap ${active ? 'bg-forest text-white' : 'bg-surface text-muted border border-line'}" data-staff="page" data-v="${id}" ${active ? 'aria-current="page"' : ''}>${inner}</button>`
      : `<button class="${NAV_CLS} ${active ? 'bg-white/10 text-white' : 'text-white/60 hover:bg-white/5 hover:text-white'}" data-staff="page" data-v="${id}" ${active ? 'aria-current="page"' : ''}>${inner}</button>`;
  };

  function shell() {
    const tabs = PAGES[me.role] || [['orders', 'Orders']];
    if (!tabs.some(([id]) => id === page)) page = tabs[0][0];
    const title = tabs.find(([id]) => id === page)[1];
    const allOpt = me.sees_all ? `<option value="all" ${at === 'all' ? 'selected' : ''}>All branches</option>` : '';
    const branchSelect = me.sees_all
      ? `<label class="flex items-center gap-2 text-sm font-semibold text-muted max-md:hidden">Branch
          <select data-at class="field min-h-10 w-auto min-w-36 px-3 py-1.5 text-sm">${allOpt}${branchOptions(at)}</select></label>`
      : `<span class="hidden text-sm font-semibold text-muted md:inline">${esc(me.branch_name || 'No branch assigned')}</span>`;
    const initial = esc((me.name || '?').trim()[0].toUpperCase());
    return `<div class="flex min-h-dvh bg-page text-ink">
      <aside class="fixed inset-y-0 left-0 z-40 hidden w-60 flex-col bg-forest-deep text-white md:flex">
        <div class="flex items-center gap-3 border-b border-white/10 px-5 py-5">
          <span class="flex size-10 items-center justify-center rounded-xl bg-gold font-display text-lg font-semibold text-on-gold">9</span>
          <div><p class="font-display text-lg leading-tight font-semibold">9ONE</p><p class="text-[11px] tracking-widest text-white/60 uppercase">Staff console</p></div>
        </div>
        <nav class="flex-1 space-y-1 overflow-y-auto p-3" aria-label="Dashboard">${tabs.map(([id, label]) => navBtn(id, label, false)).join('')}</nav>
        <div class="border-t border-white/10 p-3">
          <div class="flex items-center gap-3 rounded-xl px-2 py-2">
            <span class="flex size-9 shrink-0 items-center justify-center rounded-full bg-gold font-bold text-on-gold">${initial}</span>
            <div class="min-w-0 flex-1"><p class="truncate text-sm font-semibold">${esc(me.name)}</p><p class="truncate text-xs text-white/60">${esc(me.role_label)}</p></div>
          </div>
          <div class="mt-2 grid grid-cols-3 gap-1">
            <button class="inline-flex size-9 items-center justify-center justify-self-center rounded-lg text-white/70 hover:bg-white/10 hover:text-white" data-staff="theme" aria-label="Switch light or dark theme" title="Theme">${icon('M12 3a9 9 0 1 0 0 18ZM12 3a9 9 0 0 1 0 18')}</button>
            <a class="inline-flex size-9 items-center justify-center justify-self-center rounded-lg text-white/70 hover:bg-white/10 hover:text-white" href="#home" aria-label="Back to the cafe site" title="Cafe site">${icon('M10 5l-7 7 7 7M3 12h18')}</a>
            <button class="inline-flex size-9 items-center justify-center justify-self-center rounded-lg text-white/70 hover:bg-white/10 hover:text-white" data-staff="logout" aria-label="Sign out" title="Sign out">${icon('M15 4h4v16h-4M11 8l4 4-4 4M15 12H3')}</button>
          </div>
        </div>
      </aside>
      <div class="flex min-w-0 flex-1 flex-col md:ml-60">
        <header class="glass sticky top-0 z-30 border-b">
          <div class="flex min-h-16 items-center gap-2 px-4 sm:px-6">
            <p class="font-display text-lg font-semibold md:hidden">9ONE <span class="text-accent">Staff</span></p>
            <div class="mr-auto md:hidden"></div>
            ${branchSelect}
            <button class="icon-btn md:hidden" data-staff="theme" aria-label="Switch light or dark theme">${icon('M12 3a9 9 0 1 0 0 18ZM12 3a9 9 0 0 1 0 18')}</button>
            <button class="icon-btn md:hidden" data-staff="logout" aria-label="Sign out">${icon('M15 4h4v16h-4M11 8l4 4-4 4M15 12H3')}</button>
            <a class="icon-btn max-md:hidden" href="#home" aria-label="Back to the cafe site" title="Cafe site">${icon('M10 5l-7 7 7 7M3 12h18')}</a>
          </div>
          <div class="no-bar flex gap-2 overflow-x-auto border-t border-line px-4 py-2 md:hidden" role="group" aria-label="Dashboard">${tabs.map(([id, label]) => navBtn(id, label, true)).join('')}</div>
        </header>
        <main class="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 sm:py-8">
          <div class="mb-6 flex flex-wrap items-end justify-between gap-3">
            <div><h1 class="text-3xl font-semibold sm:text-4xl">${title}</h1>
              <p class="mt-1 text-sm text-muted">${esc(me.name)} · ${esc(me.role_label)}${me.sees_all ? '' : ' · ' + esc(me.branch_name || 'no branch')}</p></div>
            ${me.sees_all ? `<label class="text-sm font-semibold text-muted md:hidden">Branch
                <select data-at class="field mt-1 w-auto min-w-36 px-3 py-1.5 text-sm">${allOpt}${branchOptions(at)}</select></label>` : ''}
          </div>
          ${VIEWS[page]()}
        </main>
      </div></div>`;
  }

  function ordersView() {
    const list = data.orders.filter((o) => o.status < 3).sort((a, b) => a.at.localeCompare(b.at));
    const dots = ['bg-gold', 'bg-forest-light', 'bg-emerald-500'];
    return `<div class="grid items-start gap-4 md:grid-cols-3">${['New', 'Preparing', 'Ready'].map((title, s) => {
      const items = list.filter((o) => o.status === s);
      return `<section class="min-w-0"><h2 class="mb-3 flex items-center gap-2 text-sm font-bold tracking-wide text-muted uppercase"><span class="size-2.5 rounded-full ${dots[s]}"></span>${title} <span class="rounded-full bg-surface px-2 py-0.5 text-xs text-ink">${items.length}</span></h2><div class="space-y-3">${items.map((o) => {
        const mins = Math.max(0, Math.round((Date.now() - new Date(o.at)) / 60000));
        return `<article class="card p-4 ${s === 0 ? 'border-gold' : ''}">
          <div class="flex items-center justify-between gap-2"><h3 class="text-lg font-semibold">#${o.no}</h3><span class="text-xs font-semibold text-muted">${mins} min ago</span></div>
          <p class="mt-0.5 text-sm font-semibold break-words">${esc(o.customer || 'Guest')}${me.sees_all ? ` · <span class="text-accent">${branchName(o.branch)}</span>` : ''}</p>
          <ul class="mt-2 space-y-1 text-sm">${o.lines.map((l) => `<li>${l.qty} × ${esc(l.name)}${choiceText(l) ? ` <span class="text-muted">(${esc(choiceText(l))})</span>` : ''}</li>`).join('')}</ul>
          <div class="mt-3 flex items-center justify-between gap-2 border-t border-line pt-3">
            <span class="font-bold">${money(o.total)}</span>
            <button class="${s === 2 ? 'btn-line' : 'btn-green'} px-4" data-staff="advance" data-v="${o.no}">${NEXT[s]}</button></div></article>`;
      }).join('') || '<p class="card p-4 text-sm text-muted">No orders here.</p>'}</div></section>`;
    }).join('')}</div>`;
  }

  function overviewView() {
    const v = data.overview;
    if (!v) return '<p class="card p-6 text-muted">Loading…</p>';
    const max = Math.max(1, ...v.daily);
    const statIcons = ['M12 2v20M17 6.5c0-2-2.5-3-5-3s-5 1-5 3 2 2.8 5 3.5 5 1.5 5 3.5-2.5 3-5 3-5-1-5-3', 'M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6', 'M4 20V10M10 20V4M16 20v-7M22 20H2', 'M12 8v5l3 2M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z'];
    return `<dl class="grid grid-cols-2 gap-3 xl:grid-cols-4">${[['Sales today', money(v.sales_today)], ['Orders today', v.orders_today], ['Average order', money(v.avg_order)], ['Open orders', v.open_orders]]
      .map(([k, val], i) => `<div class="card flex min-w-0 items-center gap-3 p-4"><span class="flex size-10 shrink-0 items-center justify-center rounded-xl bg-forest/10 text-forest dark:bg-gold/15 dark:text-gold"><svg class="size-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${statIcons[i]}"/></svg></span>
        <div class="min-w-0"><dt class="truncate text-xs font-semibold text-muted">${k}</dt><dd class="font-display text-2xl break-words text-accent">${val}</dd></div></div>`).join('')}</dl>
      <div class="mt-4 grid gap-4 lg:grid-cols-[3fr_2fr]">
        <section class="card min-w-0 p-4"><h2 class="text-xl font-semibold">Sales, last 7 days (USD)</h2>
          <ol class="mt-4 flex h-52 items-end gap-1.5">${v.daily.map((val, i) => `<li class="flex h-full min-w-0 flex-1 flex-col justify-end text-center"><span class="text-[11px] font-semibold">${val}</span>
            <span class="rounded-t-md ${i === 6 ? 'bg-gold' : 'bg-forest-light'}" style="height:${(val / max) * 75}%"></span><span class="mt-1 text-[11px] text-muted">${v.daily_labels[i]}</span></li>`).join('')}</ol></section>
        <section class="card p-4"><h2 class="text-xl font-semibold">Top sellers today</h2><ol class="mt-3 divide-y divide-line">${v.top.map((t) => `<li class="flex justify-between gap-3 py-2.5"><span>${esc(t.name)}</span><b>${t.qty}</b></li>`).join('') || '<li class="py-2 text-muted">No sales yet today.</li>'}</ol></section></div>
      ${v.by_branch.length ? `<section class="card mt-4 p-4"><h2 class="text-xl font-semibold">Branches today</h2><ul class="mt-2 divide-y divide-line">${v.by_branch.map((b) =>
        `<li class="flex flex-wrap items-center justify-between gap-2 py-3"><div><p class="font-semibold break-words">${esc(b.name)}</p><p class="text-sm text-muted">${b.orders} orders, ${b.open} open</p></div><b>${money(b.sales)}</b></li>`).join('')}</ul></section>` : ''}`;
  }

  const menuBranch = () => {
    if (!me.sees_all) return me.branch;
    if (at !== 'all') return at;
    return menuAt || (data.branches[0] && data.branches[0].id) || '';
  };

  function menuView() {
    const canEditPrice = me.role === 'admin';
    const mb = menuBranch();
    const stockNote = me.sees_all && at === 'all'
      ? `Sold-out flags apply per branch. Managing stock for ${branchName(mb)}.`
      : me.sees_all ? `Sold out applies to ${branchName(at)} only.` : `Sold out applies to ${esc(me.branch_name)} only.`;
    const stockPicker = me.sees_all && at === 'all' && data.branches.length > 1
      ? `<label class="mb-3 block max-w-xs text-sm font-semibold">Stock branch<select data-menuat class="field mt-1">${branchOptions(mb)}</select></label>` : '';
    return `${stockPicker}<p class="mb-3 text-sm font-semibold">${stockNote}${canEditPrice ? ' Prices apply to every branch.' : ''}</p>
      <ul class="card divide-y divide-line">${data.menu.map((m) => `<li class="flex flex-wrap items-center gap-3 p-3">
        <div class="min-w-40 flex-1"><p class="font-semibold break-words">${esc(m.name)}</p><p class="text-sm text-muted">${esc(m.cat)}${canEditPrice ? '' : ', ' + money(m.price)}</p></div>
        ${me.role === 'admin' ? `<label class="flex items-center gap-2 text-sm">USD<input type="number" min="0.5" max="999" step="0.5" value="${(m.price / 100).toFixed(2)}" data-price-for="${m.id}" aria-label="Price of ${esc(m.name)}" class="field w-24"></label>` : ''}
        ${mb ? `<button class="pill w-28 ${m.sold_out ? 'border-gold' : ''}" data-staff="sold" data-v="${m.id}" aria-pressed="${!m.sold_out}" aria-label="${esc(m.name)}: ${m.sold_out ? 'sold out' : 'available'}">${m.sold_out ? 'Sold out' : 'Available'}</button>` : ''}</li>`).join('')}</ul>
      ${me.role === 'admin' ? `<form data-form="item" class="card mt-4 grid gap-3 p-4 sm:grid-cols-2"><h2 class="text-xl font-semibold sm:col-span-2">Add a menu item</h2>
        <label class="text-sm font-semibold">Name<input name="name" required maxlength="40" class="field mt-1"></label>
        <label class="text-sm font-semibold">Category<select name="cat" class="field mt-1"><option>Hot Coffee</option><option>Iced Coffee</option><option>Espresso</option><option>Pastries</option><option>Tea &amp; Cold Drinks</option></select></label>
        <label class="text-sm font-semibold">Price in USD<input name="price" type="number" min="1" max="999" required class="field mt-1"></label>
        <label class="text-sm font-semibold">Short description<input name="desc" required maxlength="80" class="field mt-1"></label>
        <button class="btn-gold sm:justify-self-start">Add item</button></form>` : ''}`;
  }

  function teamView() {
    const canManage = me.role === 'admin';
    return `<ul class="card divide-y divide-line">${data.staff.map((t) => `<li class="flex flex-wrap items-center gap-3 p-3">
        <div class="min-w-40 flex-1"><p class="font-semibold break-words">${esc(t.name)}</p>
          <p class="text-sm text-muted">${esc(t.role_label)} · ${esc(t.branch_name)}${t.on_shift ? '' : ' · off shift'}</p></div>
        ${canManage ? `<label class="flex items-center gap-2 text-sm">Branch
            <select data-transfer="${t.id}" class="field w-40" aria-label="Branch for ${esc(t.name)}">
              ${t.role === 'admin' ? '<option value="" selected>All branches</option>' : `<option value="" ${!t.branch ? 'selected' : ''}>— choose —</option>`}${branchOptions(t.branch)}</select></label>
          <button class="pill w-28" data-staff="shift" data-v="${t.id}" aria-pressed="${t.on_shift}">${t.on_shift ? 'On shift' : 'Off shift'}</button>
          ${t.id !== me.staff_id ? `<button class="inline-flex min-h-11 w-24 items-center justify-center rounded-full border border-red-300 px-3 text-sm font-semibold text-red-600 transition-colors hover:border-red-500 hover:bg-red-50" data-staff="del" data-v="${t.id}" data-name="${esc(t.name)}">Delete</button>` : ''}` : ''}</li>`).join('') || '<li class="card p-4 text-sm text-muted">No staff found.</li>'}</ul>
      ${canManage ? `<form data-form="member" class="card mt-4 grid gap-3 p-4 sm:grid-cols-2 sm:items-end">
        <h2 class="text-xl font-semibold sm:col-span-2">Add a staff member</h2>
        <label class="text-sm font-semibold">Full name<input name="name" required maxlength="60" class="field mt-1"></label>
        <label class="text-sm font-semibold">Username<input name="username" required maxlength="30" autocomplete="off" class="field mt-1"></label>
        <label class="text-sm font-semibold">Password<input name="password" type="password" required minlength="6" autocomplete="new-password" class="field mt-1"></label>
        <label class="text-sm font-semibold">Role<select name="role" class="field mt-1"><option value="manager">Manager</option><option value="cashier" selected>Cashier</option><option value="waiter">Waiter</option><option value="admin">Admin (owner)</option></select></label>
        <label class="text-sm font-semibold">Branch<select name="branch" class="field mt-1">${branchOptions('')}</select></label>
        <button class="btn-gold">Add to team</button></form>` : ''}`;
  }

  function branchForm(b) {
    const hours = (name, label, value) => `<label class="text-sm font-semibold">${label}<select name="${name}" class="field mt-1">${[...Array(24).keys()].map((n) => `<option value="${n}" ${n === value ? 'selected' : ''}>${n % 12 || 12} ${n % 24 < 12 ? 'am' : 'pm'}</option>`).join('')}</select></label>`;
    return `<label class="text-sm font-semibold">Branch name<input name="name" required maxlength="30" value="${esc(b.name)}" class="field mt-1"></label>
      <label class="text-sm font-semibold">Address<input name="area" required maxlength="80" value="${esc(b.area)}" class="field mt-1"></label>
      <div class="grid grid-cols-3 gap-2 sm:col-span-2">${hours('open', 'Opens', b.open)}${hours('close', 'Sat to Wed', b.close)}${hours('late', 'Thu, Fri', b.late)}</div>
      <label class="flex min-h-11 items-center gap-2 text-sm"><input type="checkbox" name="paused" ${b.paused ? 'checked' : ''} class="size-5 accent-forest">Pause ordering</label>
      <label class="flex min-h-11 items-center gap-2 text-sm"><input type="checkbox" name="hidden" ${b.hidden ? 'checked' : ''} class="size-5 accent-forest">Hide from customers</label>`;
  }

  function branchesView() {
    return `<div class="max-w-2xl space-y-4">${data.branches.map((b) => `<form data-form="branch" data-id="${b.id}" class="card grid gap-3 p-4 sm:grid-cols-2">
        <h2 class="text-xl font-semibold break-words sm:col-span-2">${esc(b.name)}${b.hidden ? ' (hidden from customers)' : ''}</h2>${branchForm(b)}
        <div class="sm:col-span-2"><button class="btn-green">Save changes</button></div></form>`).join('')}
      <form data-form="newbranch" class="card grid gap-3 p-4 sm:grid-cols-2"><h2 class="text-xl font-semibold sm:col-span-2">Add a branch</h2>${branchForm({ name: '', area: '', open: 7, close: 23, late: 1, paused: false, hidden: false })}
        <button class="btn-gold sm:justify-self-start">Add branch</button></form></div>`;
  }

  const VIEWS = { overview: overviewView, orders: ordersView, menu: menuView, team: teamView, branches: branchesView };

  /* ---------- Render ---------- */
  function render() {
    if (root.closest('[data-view]').hidden) return;
    if (!checked) { root.innerHTML = '<p class="wrap py-16 text-center text-muted">Loading…</p>'; return refresh(); }
    if (!me) return void (root.innerHTML = loginView());
    root.innerHTML = shell();
  }

  /* ---------- Events ---------- */
  const act = {
    page: (v) => { page = v; try { sessionStorage.setItem('9one-staff-page', v); } catch (e) {} window.scrollTo(0, 0); render(); refresh(); },
    advance: async (v) => {
      try { await api(`orders/${v}/advance`, 'POST'); app.toast('Order updated'); refresh(); }
      catch (e) { app.toast(e.message); }
    },
    sold: async (v, el) => {
      const branch = menuBranch();
      if (!branch) return app.toast('Choose a branch first');
      const m = data.menu.find((x) => x.id === v);
      try {
        const r = await api('stock', 'POST', { branch, item: v, sold_out: !(m && m.sold_out) });
        if (m) m.sold_out = r.sold_out;
        render();
      } catch (e) { app.toast(e.message); }
    },
    shift: async (v) => {
      const t = data.staff.find((x) => String(x.id) === String(v));
      try { await api(`staff/${v}`, 'PATCH', { on_shift: !t.on_shift }); refresh(); }
      catch (e) { app.toast(e.message); }
    },
    del: async (v, el) => {
      const name = el.dataset.name || 'this user';
      if (!confirm(`Delete ${name}? They will no longer be able to sign in. This cannot be undone.`)) return;
      try { await api(`staff/${v}/delete`, 'DELETE'); app.toast(`${name} deleted`); refresh(); }
      catch (e) { app.toast(e.message); }
    },
    theme: (v, el) => app.toggleTheme(el),
    logout: async () => {
      try { await api('logout', 'POST'); } catch (e) {}
      me = null; checked = false; data = { branches: [], orders: [], overview: null, menu: [], staff: [] };
      render(); refresh();
    },
  };

  root.addEventListener('click', (e) => {
    const el = e.target.closest('[data-staff]');
    if (el) { act[el.dataset.staff]?.(el.dataset.v, el); return; }
    if (e.target.closest('#staff-login')) return;   // handled by submit below
  });
  root.addEventListener('submit', async (e) => {
    e.preventDefault();
    const form = e.target;
    if (form.id === 'staff-login') {
      const dataIn = Object.fromEntries(new FormData(form));
      try {
        const r = await api('login', 'POST', dataIn);
        me = r.me; checked = true;
        if (!me.sees_all) at = String(me.branch);
        app.toast(`Welcome, ${me.name}`);
        refresh();
      } catch (err) {
        const box = $('#login-error', form) || root.querySelector('#login-error');
        if (box) { box.textContent = err.message; box.classList.remove('hidden'); }
      }
      return;
    }
    const kind = form.dataset.form;
    const d = Object.fromEntries(new FormData(form));
    try {
      if (kind === 'member') {
        await api('staff/new', 'POST', {
          name: d.name.trim(), username: d.username.trim(), password: d.password,
          role: d.role, branch: d.role === 'admin' ? '' : d.branch });
        app.toast(`${d.name.trim()} added`);
      } else if (kind === 'item') {
        await api('menu/new', 'POST', { name: d.name.trim(), cat: d.cat, price: Math.round(+d.price * 100), desc: d.desc.trim() });
        app.toast(`${d.name.trim()} added to the menu`);
      } else if (kind === 'branch') {
        const body = { name: d.name.trim(), area: d.area.trim(), open: +d.open, close: +d.close, late: +d.late, paused: form.elements.paused.checked, hidden: form.elements.hidden.checked };
        if (form.dataset.id && form.dataset.id !== 'new') await api(`branches/${form.dataset.id}`, 'PATCH', body);
        else await api('branches/new', 'POST', body);
        app.toast(`${body.name} saved`);
      }
      refresh();
    } catch (err) { app.toast(err.message); }
  });
  root.addEventListener('change', (e) => {
    if (e.target.matches('[data-at]')) { at = e.target.value; refresh(); }
    else if (e.target.matches('[data-menuat]')) { menuAt = e.target.value; refresh(); }
    else if (e.target.dataset.transfer) {
      const id = e.target.dataset.transfer;
      const branch = e.target.value;
      api(`staff/${id}`, 'PATCH', { branch: branch || null }).then(() => { app.toast('Branch updated'); refresh(); })
        .catch((err) => { app.toast(err.message); refresh(); });
    } else if (e.target.dataset.priceFor) {
      const price = Math.round(+e.target.value * 100);
      api(`menu/${e.target.dataset.priceFor}`, 'PATCH', { price })
        .then(() => app.toast('Price updated'))
        .catch((err) => { app.toast(err.message); e.target.value = data.menu.find((m) => m.id === e.target.dataset.priceFor)?.price; });
    }
  });

  setInterval(() => {
    if (me && page === 'orders' && !root.contains(document.activeElement)) refresh();
  }, 30000);

  return () => { checked = false; render(); refresh(); };
}
