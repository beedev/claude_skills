/* The prototype kit: router, one shared data store, roles, requirement footers, decision banners, states.
   Screens register themselves with P.screen({...}); see the skill's prompts/screens.md for the contract.
   Nothing here is project-specific: the project's data is in data.js, its look in tokens.css, its screens in screens/. */
(function () {
  const P = (window.P = window.P || {});
  const KEY = 'proto:' + (document.title || 'prototype');
  P.screens = [];
  P.acted = 0; // counts every handled action: the crawler uses it to tell a working control from a dead one

  // ---------- the shared data store (one copy for every screen; persisted until Reset) ----------
  const clone = (o) => JSON.parse(JSON.stringify(o));
  P.store = {
    data: null,
    load() {
      try { this.data = JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (e) { this.data = null; }
      if (!this.data) this.data = clone(window.SEED || {});
      return this.data;
    },
    save() { try { localStorage.setItem(KEY, JSON.stringify(this.data)); } catch (e) { /* private mode */ } },
    get(name) { return this.data[name]; },
    set(name, value) { this.data[name] = value; this.save(); },
    find(name, id) { return (this.data[name] || []).find((r) => String(r.id) === String(id)); },
    add(name, row) { (this.data[name] = this.data[name] || []).push(row); this.save(); return row; },
    update(name, id, patch) { const r = this.find(name, id); if (r) { Object.assign(r, patch); this.save(); } return r; },
    remove(name, id) { this.data[name] = (this.data[name] || []).filter((r) => String(r.id) !== String(id)); this.save(); },
    nextId(name, prefix) { const n = (this.data[name] || []).length + 1; return (prefix || '') + n + '-' + Date.now() % 10000; },
    log(text) { this.add('activity', { id: this.nextId('activity', 'A'), at: new Date().toISOString(), who: P.role().name, text }); },
    reset() { localStorage.removeItem(KEY); this.data = clone(window.SEED || {}); P.toast('Sample data reset'); P.go(location.hash || '#/'); },
  };

  // ---------- roles (the View-as switch) ----------
  P.roles = () => window.ROLES || [{ id: 'user', name: 'User' }];
  P.role = () => {
    const id = sessionStorage.getItem(KEY + ':role') || (P.roles()[0] || {}).id;
    return P.roles().find((r) => r.id === id) || P.roles()[0];
  };
  P.setRole = (id) => { sessionStorage.setItem(KEY + ':role', id); sessionStorage.removeItem(KEY + ':device'); P.go(P.home()); };

  // ---------- the form factor belongs to the persona ----------
  // Each role in data.js names the device its people mainly use (`device`: phone | tablet | desktop) and the ones they
  // also use (`devices`). A role opens in its own device; the Device switch shows only that role's devices. On a real
  // phone (a window under 600 px) it is always the phone layout. Phone and tablet are drawn in a device frame when the
  // window is wide enough, so a reviewer on a laptop sees what the crew member sees.
  const DEV = { phone: { w: 390, label: 'Phone' }, tablet: { w: 820, label: 'Tablet' }, desktop: { w: 1360, label: 'Desktop' } };
  P.devices = () => { const r = P.role(); const own = r.device || 'desktop';
    return (r.devices && r.devices.length ? r.devices : [own]).filter((d) => DEV[d]); };
  P.device = () => {
    if (window.innerWidth < 600) return 'phone';
    const d = sessionStorage.getItem(KEY + ':device');
    return P.devices().includes(d) ? d : (P.role().device || 'desktop');
  };
  P.setDevice = (d) => { sessionStorage.setItem(KEY + ':device', d); render(); };
  function applyDevice() {
    const d = P.device(), b = document.body;
    b.dataset.device = d;
    b.dataset.framed = d !== 'desktop' && window.innerWidth >= DEV[d].w + 80 ? '1' : '0';
  }

  // ---------- the connection switch (only when the requirements make offline work normal) ----------
  // window.CONNECTIONS = [{id, label, note}] in data.js; the first is the default. Screens read P.connection().
  P.connections = () => window.CONNECTIONS || [];
  P.connection = () => { const c = sessionStorage.getItem(KEY + ':conn'); const all = P.connections();
    return (all.find((x) => x.id === c) || all[0] || { id: 'online' }).id; };
  P.setConnection = (id) => { sessionStorage.setItem(KEY + ':conn', id); render(); };
  P.can = (roles) => !roles || !roles.length || roles.includes(P.role().id);
  P.home = () => { const s = P.screens.find((x) => x.home && !x.kit && P.can(x.roles)) || P.screens.find((x) => !x.kit && P.can(x.roles)); return '#' + (s ? s.route.replace(/:\w+/g, '1') : '/'); };

  // ---------- registering screens ----------
  P.screen = (def) => {
    def.roles = def.roles || [];
    def.reqs = def.reqs || [];
    def.decisions = def.decisions || [];
    def.states = def.states || {};
    const keys = [];
    def.rx = new RegExp('^' + def.route.replace(/:(\w+)/g, (_, k) => { keys.push(k); return '([^/?]+)'; }) + '$');
    def.keys = keys;
    P.screens.push(def);
    return def;
  };

  // ---------- small helpers screens use ----------
  P.esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  P.req = (ids) => `<span class="req-tag" data-req="${P.esc([].concat(ids).join(' '))}">${P.esc([].concat(ids).join(', '))}</span>`;
  P.toast = (msg) => {
    const t = document.getElementById('toast'); if (!t) return;
    t.textContent = msg; t.hidden = false; clearTimeout(P._tt); P._tt = setTimeout(() => (t.hidden = true), 2600);
  };
  P.go = (hash) => { if (location.hash === hash) render(); else location.hash = hash; };
  P.open = (html) => { const m = document.getElementById('modal'); m.querySelector('.modal-body').innerHTML = html; m.hidden = false; };
  P.close = () => { document.getElementById('modal').hidden = true; };
  P.decision = (id) => (window.DECISIONS || []).find((d) => d.id === id);

  // ---------- rendering ----------
  let current = null;
  function match() {
    const raw = (location.hash || '#/').slice(1);
    const path = raw.split('?')[0];
    const query = Object.fromEntries(new URLSearchParams(raw.split('?')[1] || ''));
    for (const s of P.screens) { const m = path.match(s.rx); if (m) { const params = {}; s.keys.forEach((k, i) => (params[k] = decodeURIComponent(m[i + 1]))); return { s, params, query }; } }
    return null;
  }
  // ---------- the menu: designed by the lead per role (ROLES[i].menu), around what that person does ----------
  // menu: [{label, icon, sub, to: '<screen id>'} | {label, icon, sub, items: ['<screen id>' | {screen, label, sub}]}]
  // Desktop: a side menu (an entry with items is a group). Phone and tablet: a bottom tab bar, one tab per entry; a tab
  // with items opens the kit's list page /menu/<n> (like "More").
  const byId = (id) => P.screens.find((x) => x.id === id);
  const hrefOf = (id) => { const s = byId(id); return '#' + (s ? s.route.replace(/:\w+/g, '1') : '/missing/' + id); };
  const itemOf = (i) => (typeof i === 'string' ? { screen: i } : i);
  const labelOf = (it) => { const s = byId(it.screen); return it.label || (s && s.nav && s.nav.label) || (s ? s.title : it.screen); };
  P.menu = () => P.role().menu || null;
  P.menuScreens = (e) => (e.to ? [e.to] : (e.items || []).map((i) => itemOf(i).screen));
  function currentId() { return current && current.s ? current.s.id : ''; }
  function sideMenu(menu) {
    const here = currentId();
    return menu.map((e) => e.to
      ? `<div class="nav-group"><a href="${hrefOf(e.to)}" class="${here === e.to ? 'on' : ''}">${e.icon ? `<span class="ico">${P.esc(e.icon)}</span>` : ''}${P.esc(e.label)}${e.sub ? `<small>${P.esc(e.sub)}</small>` : ''}</a></div>`
      : `<div class="nav-group"><div class="nav-title">${P.esc(e.label)}</div>${(e.items || []).map(itemOf).map((it) =>
          `<a href="${hrefOf(it.screen)}" class="${here === it.screen ? 'on' : ''}">${P.esc(labelOf(it))}${it.sub ? `<small>${P.esc(it.sub)}</small>` : ''}</a>`).join('')}</div>`).join('');
  }
  function tabs(menu) {
    const here = currentId(), path = (location.hash || '').slice(1).split('?')[0];
    // one tab is lit: the list page itself, else the first entry that holds this screen
    const lit = path.startsWith('/menu/') ? +path.slice(6) : menu.findIndex((e) => P.menuScreens(e).includes(here));
    return menu.map((e, n) => { const on = n === lit;
      return `<a href="${e.to ? hrefOf(e.to) : '#/menu/' + n}" class="${on ? 'on' : ''}"><span class="ico">${P.esc(e.icon || '•')}</span><span>${P.esc(e.label)}</span></a>`; }).join('');
  }
  P.screen({ id: '__menu', kit: true, title: 'Menu', route: '/menu/:n', render(params) {
    const e = (P.menu() || [])[+params.n];
    if (!e) return '<div class="state"><h2>Nothing here</h2></div>';
    return `<h1>${P.esc(e.label)}</h1>${e.sub ? `<p class="muted">${P.esc(e.sub)}</p>` : ''}<div class="menu-list">${(e.items || []).map(itemOf).map((it) =>
      `<a class="menu-row" href="${hrefOf(it.screen)}"><b>${P.esc(labelOf(it))}</b>${it.sub ? `<span>${P.esc(it.sub)}</span>` : ''}</a>`).join('')}</div>`; } });

  function nav() {
    const groups = {};
    P.screens.filter((s) => s.nav && P.can(s.roles)).forEach((s) => { (groups[s.nav.group || ''] = groups[s.nav.group || ''] || []).push(s); });
    const here = (location.hash || '#/').slice(1).split('?')[0];
    // the lead's menu order (window.NAV_ORDER: group names); groups it does not name follow in load order
    const order = window.NAV_ORDER || [];
    const rank = (g) => { const i = order.indexOf(g); return i < 0 ? order.length : i; };
    return Object.entries(groups).sort((a, b) => rank(a[0]) - rank(b[0])).map(([g, list]) => `<div class="nav-group">${g ? `<div class="nav-title">${P.esc(g)}</div>` : ''}${list.map((s) =>
      `<a href="#${s.route}" class="${here === s.route ? 'on' : ''}">${P.esc(s.nav.label || s.title)}</a>`).join('')}</div>`).join('');
  }
  function banners(s) {
    const open = s.decisions.map(P.decision).filter((d) => d && d.status !== 'settled' && d.status !== 'decided');
    return open.map((d) => `<div class="banner proposed" data-decision="${P.esc(d.id)}"><b>Proposed – not approved.</b> This screen depends on ${P.esc(d.id)}: ${P.esc(d.title)}. It shows our proposal until the customer decides.</div>`).join('');
  }
  function footer(s) {
    if (!s.reqs.length) return '';
    return `<footer class="req-footer"><b>Requirements on this screen:</b> ${s.reqs.map((r) => `<span class="req-id">${P.esc(r)}</span>`).join(' ')}</footer>`;
  }
  // the name people see in the bar and the browser title: the current company's brand when the project defines
  // window.brandName (white label: a tenant's people never see the vendor's name), else APP_NAME
  P.brand = () => { try { return (window.brandName && window.brandName(P)) || window.APP_NAME || 'Prototype'; } catch (e) { return window.APP_NAME || 'Prototype'; } };
  function render() {
    P.store.data || P.store.load();
    const bn = document.querySelector('.bar .brand'); if (bn) bn.textContent = P.brand();
    const m = match();
    const main = document.getElementById('main');
    applyDevice();
    const menu = P.menu();
    document.getElementById('nav').innerHTML = menu ? sideMenu(menu) : nav();
    document.getElementById('nav').classList.toggle('fallback', !menu);
    const tb = document.getElementById('tabs'); if (tb) { tb.innerHTML = menu ? tabs(menu) : ''; tb.hidden = !menu; }
    const dv = document.getElementById('device');
    if (dv) dv.innerHTML = P.devices().length > 1 ? `<span class="lbl">Device</span>` + P.devices().map((d) =>
      `<button class="seg ${d === P.device() ? 'on' : ''}" data-act="__device" data-device="${d}">${DEV[d].label}</button>`).join('') : `<span class="lbl">Device</span> <b>${DEV[P.device()].label}</b>`;
    const cn = document.getElementById('conn');
    if (cn) { cn.hidden = !P.connections().length; cn.querySelector('select').innerHTML = P.connections().map((c) =>
      `<option value="${P.esc(c.id)}" ${c.id === P.connection() ? 'selected' : ''}>${P.esc(c.label)}</option>`).join(''); }
    document.body.dataset.connection = P.connection();
    document.getElementById('role').innerHTML = P.roles().map((r) => `<option value="${P.esc(r.id)}" ${r.id === P.role().id ? 'selected' : ''}>${P.esc(r.name)}</option>`).join('');
    if (!m) { if ((location.hash || '#/') === '#/' || location.hash === '') { location.replace(P.home()); return; } current = null; main.innerHTML = `<section data-screen="Not found" class="state"><h1>Page not found</h1><p>This address is not part of the prototype.</p><a class="btn" href="${P.home()}">Go to the start</a></section>`; return; }
    const { s, params, query } = m;
    current = { s, params, query };
    let body;
    if (!P.can(s.roles)) {
      body = `<div class="state denied"><h2>Not available for ${P.esc(P.role().name)}</h2><p>${P.esc(s.denied || 'Your role cannot open this page.')}</p><a class="btn" href="${P.home()}">Back to your start page</a></div>`;
    } else if (query.state && s.states[query.state]) {
      body = s.states[query.state](params);
    } else if (query.state && ['empty', 'loading', 'error'].includes(query.state)) {
      body = { empty: '<div class="state"><h2>Nothing here yet</h2></div>', loading: '<div class="state"><div class="spinner"></div> Loading…</div>', error: '<div class="state error"><h2>Something went wrong</h2><p>The page could not load. Try again; your work is kept on this device.</p><button class="btn" data-act="__retry">Try again</button></div>' }[query.state];
    } else {
      try { body = s.render(params, query); } catch (e) { console.error(e); body = `<div class="state error"><h2>This screen failed</h2><pre>${P.esc(e.message)}</pre></div>`; }
    }
    document.getElementById('nav').innerHTML = menu ? sideMenu(menu) : nav();
    if (tb && menu) tb.innerHTML = tabs(menu);
    main.innerHTML = `<section data-screen="${P.esc(s.title)}" data-screen-id="${P.esc(s.id)}">${banners(s)}${body}${footer(s)}</section>`;
    document.title = s.title + ' · ' + P.brand();
    if (s.after) try { s.after(params, query); } catch (e) { console.error(e); }
    window.scrollTo(0, 0);
  }
  P.rerender = render;

  // ---------- one event handler for every control ----------
  document.addEventListener('click', (ev) => {
    const el = ev.target.closest('[data-act]');
    if (!el) return;
    ev.preventDefault();
    const act = el.getAttribute('data-act');
    const kit = { __reset: () => P.store.reset(), __retry: () => render(), __close: () => P.close(), __footers: () => document.body.classList.toggle('show-reqs'),
      __device: () => P.setDevice(el.dataset.device), __proto: () => document.querySelector('.proto-bar').classList.toggle('open') };
    const fn = kit[act] || (current && current.s.actions && current.s.actions[act]);
    if (!fn) { console.warn('dead control: ' + act); el.setAttribute('data-dead', '1'); return; }
    P.acted++;
    const r = fn(el.dataset, current && current.params, el);
    if (r !== false && !kit[act]) render();
  });
  document.addEventListener('submit', (ev) => {
    const f = ev.target.closest('form[data-form]');
    if (!f) return;
    ev.preventDefault();
    const name = f.getAttribute('data-form');
    const fn = current && current.s.actions && current.s.actions[name];
    if (!fn) { console.warn('dead form: ' + name); f.setAttribute('data-dead', '1'); return; }
    P.acted++;
    const r = fn(Object.fromEntries(new FormData(f)), current.params, f);
    if (r !== false) render();
  });
  document.addEventListener('change', (ev) => {
    if (ev.target.id === 'role') return P.setRole(ev.target.value);
    if (ev.target.id === 'conn-select') return P.setConnection(ev.target.value);
    const el = ev.target.closest('[data-change]');
    if (!el) return;
    const fn = current && current.s.actions && current.s.actions[el.getAttribute('data-change')];
    if (!fn) { el.setAttribute('data-dead', '1'); return; }
    P.acted++;
    if (fn(el.value, current.params, el) !== false) render();
  });
  window.addEventListener('hashchange', render);
  window.addEventListener('resize', () => { const d = document.body.dataset.device; applyDevice(); if (d !== document.body.dataset.device) render(); });
  window.addEventListener('DOMContentLoaded', () => { P.store.load(); render(); });
})();
