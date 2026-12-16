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
    b.dataset.side = P.sideMenu() ? '1' : '0';
    b.dataset.navbrand = P.sideMenu() && P.foldMenu() ? '1' : '0';   // the brand moves into a fold-out menu only
    // the rail is remembered; with no choice yet a tablet starts folded (its content needs the width), a desktop open
    const rs = localStorage.getItem(KEY + ':rail');
    b.dataset.rail = P.sideMenu() && P.frame().collapse && (rs === '1' || (rs === null && d === 'tablet')) ? '1' : '0';
  }

  // ---------- the frame's options (window.FRAME in data.js; all optional, a design's page patterns turn them on) ----------
  // FRAME = { side: ['desktop', 'tablet'] (the devices that get the side menu; default desktop only, the others get
  //           the bottom tab bar), fold: true (the menu's groups fold out under a chevron, an accordion, and the
  //           brand sits atop the menu), collapse: true (a control in the top bar folds the side menu to an icon
  //           rail; the choice is remembered; implies fold) }. With none, the menu is the plain one, as before. A role's own `search: {placeholder, screen}` puts a search field in the top bar;
  // submitting it opens that screen with ?q=<words> (the screen reads query.q).
  P.frame = () => window.FRAME || {};
  P.sideMenu = () => (P.frame().side || ['desktop']).includes(P.device());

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
  // The bar's "Requirement ids" and "Changes": the footer they show sits at the end of the screen, often below the
  // window, so turning one on scrolls to it and marks it for a moment, the button shows it is on, and a screen with
  // nothing to show says so (Bharath, 16 Dec: "not clickable" - they worked, out of sight).
  function reveal(act, cls, sel, none) {
    const on = document.body.classList.toggle(cls);
    document.querySelectorAll(`[data-act="${act}"]`).forEach((b) => b.setAttribute('aria-pressed', String(on)));
    if (!on) return;
    const f = [...document.querySelectorAll(`#main ${sel}, main ${sel}`)].find((x) => x.offsetParent !== null);
    if (!f) { P.toast(none); return; }
    f.scrollIntoView({ behavior: 'smooth', block: 'center' });
    f.classList.remove('flash'); void f.offsetWidth; f.classList.add('flash');
  }
  P.toast = (msg) => {
    const t = document.getElementById('toast'); if (!t) return;
    t.textContent = msg; t.hidden = false; clearTimeout(P._tt); P._tt = setTimeout(() => (t.hidden = true), 2600);
  };
  P.go = (hash) => { if (location.hash === hash) render(); else location.hash = hash; };
  P.open = (html) => { const m = document.getElementById('modal'); m.querySelector('.modal-body').innerHTML = html; m.hidden = false; };
  P.close = () => { document.getElementById('modal').hidden = true; };
  P.decision = (id) => (window.DECISIONS || []).find((d) => d.id === id);

  // ---------- icons: one outlined line style (like Material Symbols Outlined), drawn inline so it works offline ----------
  // P.icon('school') returns an inline SVG at 1em; never use emoji as icons (the PHONE check fails them).
  const I = {
    home: 'M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z',
    task: 'M4 4h16v16H4zM8 12l3 3 5-6',
    school: 'M2 9l10-5 10 5-10 5zM6 11v5c3 2 9 2 12 0v-5M22 9v6',
    book: 'M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2zM4 19V5M8 7h7',
    sail: 'M12 3v14M12 4l7 11h-7M12 7l-5 8h5M3 19c3 2 15 2 18 0',
    anchor: 'M12 8a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM12 8v13M5 13a7 7 0 0 0 14 0M8 11h8',
    career: 'M4 18l6-6 4 4 6-8M14 8h6v6',
    trending: 'M3 17l6-6 4 4 8-8M15 7h6v6',
    star: 'M12 3l2.8 5.7 6.2.9-4.5 4.4 1 6.2L12 17.3 6.5 20.2l1-6.2L3 9.6l6.2-.9z',
    file: 'M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6',
    sign: 'M3 17c3-1 4-6 6-6s1 5 3 5 3-3 4-3 2 2 5 2M3 21h18',
    calendar: 'M4 6h16v15H4zM4 10h16M8 3v4M16 3v4',
    clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 3',
    bell: 'M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 20a2 2 0 0 0 4 0',
    award: 'M12 15a6 6 0 1 0 0-12 6 6 0 0 0 0 12zM8.5 14 7 22l5-3 5 3-1.5-8',
    message: 'M4 5h16v11H8l-4 4z',
    survey: 'M9 4h6v3H9zM6 5h3M15 5h3v16H6V5M9 12h6M9 16h4',
    user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c0-4 4-6 8-6s8 2 8 6',
    users: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21c0-4 3-6 7-6s7 2 7 6M16 3.5a4 4 0 0 1 0 7.5M18 15c2.5.6 4 2.6 4 6',
    team: 'M12 10a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM5 12a2.5 2.5 0 1 0 0-5M19 12a2.5 2.5 0 1 0 0-5M7 20c0-3 2-5 5-5s5 2 5 5M1 19c0-2 1.5-3.5 4-3.5M23 19c0-2-1.5-3.5-4-3.5',
    chart: 'M4 20h16M7 16v-5M12 16V6M17 16v-8',
    report: 'M5 3h14v18H5zM9 16v-3M12 16V9M15 16v-5',
    shield: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z',
    check: 'M5 12l5 5L20 7',
    'check-circle': 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM8 12l3 3 5-6',
    info: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 11v5M12 8h.01',
    warning: 'M12 3l10 18H2zM12 10v5M12 18h.01',
    error: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9 9l6 6M15 9l-6 6',
    search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM21 21l-5-5',
    plus: 'M12 5v14M5 12h14',
    close: 'M6 6l12 12M18 6 6 18',
    edit: 'M4 20h4L19 9l-4-4L4 16zM14 6l4 4',
    trash: 'M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14',
    upload: 'M12 16V4M7 9l5-5 5 5M4 20h16',
    download: 'M12 4v12M7 11l5 5 5-5M4 20h16',
    filter: 'M3 5h18l-7 8v6l-4 2v-8z',
    settings: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19 12a7 7 0 0 0-.1-1.2l2-1.6-2-3.4-2.4 1a7 7 0 0 0-2-1.2L14 3h-4l-.5 2.6a7 7 0 0 0-2 1.2l-2.4-1-2 3.4 2 1.6A7 7 0 0 0 5 12c0 .4 0 .8.1 1.2l-2 1.6 2 3.4 2.4-1a7 7 0 0 0 2 1.2L10 21h4l.5-2.6a7 7 0 0 0 2-1.2l2.4 1 2-3.4-2-1.6c.1-.4.1-.8.1-1.2z',
    menu: 'M4 6h16M4 12h16M4 18h16',
    dock: 'M4 4h16v16H4zM9 4v16M13 9l-2 3 2 3',
    logout: 'M14 4h5v16h-5M10 8l-4 4 4 4M6 12h11',
    more: 'M5 12h.01M12 12h.01M19 12h.01',
    chevron: 'M9 6l6 6-6 6',
    back: 'M15 6l-6 6 6 6',
    'wifi-off': 'M2 2l20 20M8.5 16.5a5 5 0 0 1 7 0M5 13a10 10 0 0 1 5-2.7M19 13a10 10 0 0 0-2.2-1.6M2 8.8a15 15 0 0 1 4.2-2.6M22 8.8A15 15 0 0 0 10.6 5M12 20h.01',
    cloud: 'M7 18a5 5 0 1 1 1-9.9A6 6 0 0 1 19 10a4 4 0 0 1 0 8z',
    sync: 'M4 12a8 8 0 0 1 14-5l2 2M20 4v5h-5M20 12a8 8 0 0 1-14 5l-2-2M4 20v-5h5',
    lock: 'M6 11h12v10H6zM8 11V7a4 4 0 0 1 8 0v4',
    flag: 'M5 21V4M5 4h11l-2 4 2 4H5',
    building: 'M4 21V5l8-2v18M12 7h8v14M7 8h2M7 12h2M7 16h2M15 11h2M15 15h2M2 21h20',
    ship: 'M3 15h18l-2 5H5zM6 15V9h12v6M12 9V4M9 6h6',
  };
  P.icons = Object.keys(I);
  P.icon = (name, cls) => I[name] ? `<svg class="icon ${cls || ''}" viewBox="0 0 24 24" width="1em" height="1em" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${I[name]}"/></svg>` : '';
  // the lead's menu may name an icon or (older data) an emoji: emoji map to the set, so the tab bar stays one style
  const EMOJI = { '🏠': 'home', '✅': 'task', '☑': 'task', '☑️': 'task', '🎓': 'school', '📚': 'book', '⛵': 'sail', '↗': 'career', '📈': 'trending',
    '⭐': 'star', '★': 'star', '📄': 'file', '📝': 'edit', '📅': 'calendar', '🗓': 'calendar', '🗓️': 'calendar', '🔔': 'bell', '🏅': 'award', '🎖': 'award',
    '💬': 'message', '👤': 'user', '👥': 'users', '📊': 'chart', '📋': 'survey', '⚙': 'settings', '⚙️': 'settings', '☰': 'menu', '≡': 'menu', '•••': 'more',
    '🛡': 'shield', '🏢': 'building', '🚢': 'ship', '⚓': 'anchor', '🔒': 'lock', '🔍': 'search', '#': 'menu', '=': 'menu' };
  P.menuIcon = (v) => P.icon(I[v] ? v : (EMOJI[v] || EMOJI[(v || '').trim()] || 'more'));
  // a phone list row: the whole row is one tap target; title, one meta line, then a status or a chevron
  P.row = ({ href, act, data, title, meta, status, icon, tone }) => {
    const attrs = act ? `data-act="${P.esc(act)}" ${Object.entries(data || {}).map(([k, v]) => `data-${k}="${P.esc(v)}"`).join(' ')}` : `href="${P.esc(href || '#')}"`;
    const tag = act ? 'button type="button"' : 'a';
    return `<${tag} class="row ${tone ? 'row-' + tone : ''}" ${attrs}>${icon ? `<span class="row-ico">${P.icon(icon)}</span>` : ''}<span class="row-main"><span class="row-title">${P.esc(title)}</span>${meta ? `<span class="row-meta">${P.esc(meta)}</span>` : ''}</span>${status ? `<span class="row-status">${status}</span>` : `<span class="row-go">${P.icon('chevron')}</span>`}</${act ? 'button' : 'a'}>`;
  };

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
  // the side menu: the brand at the top; each top entry an icon and a label; a group folds out under a chevron (open
  // when it holds this page or the person opened it), its items at level 2. Folded to a rail, only the icons show,
  // each with its label as a tooltip, and the area holding this page stays lit.
  const openKey = () => KEY + ':open:' + P.role().id;
  // {group number: true (opened) | false (closed)}: the person's own choice; with none, a group is open when it holds
  // this page. A click always flips what the person sees (LMS walk, 13 Dec: a lit group would not close).
  const opened = () => { try { const v = JSON.parse(sessionStorage.getItem(openKey()) || '{}'); return Array.isArray(v) ? {} : v; } catch (e) { return {}; } };
  // the old side menu: titled sections, every item shown. The default; a design's page patterns ask for the other.
  function plainMenu(menu) {
    const here = currentId();
    return menu.map((e) => e.to
      ? `<div class="nav-group"><a href="${hrefOf(e.to)}" class="${here === e.to ? 'on' : ''}">${e.icon ? `<span class="ico">${P.menuIcon(e.icon)}</span>` : ''}${P.esc(e.label)}${e.sub ? `<small>${P.esc(e.sub)}</small>` : ''}</a></div>`
      : `<div class="nav-group"><div class="nav-title">${P.esc(e.label)}</div>${(e.items || []).map(itemOf).map((it) =>
          `<a href="${hrefOf(it.screen)}" class="${here === it.screen ? 'on' : ''}">${P.esc(labelOf(it))}${it.sub ? `<small>${P.esc(it.sub)}</small>` : ''}</a>`).join('')}</div>`).join('');
  }
  // FRAME.fold (or FRAME.collapse, whose icon rail needs it): the brand atop the menu, fold-out groups (an accordion)
  P.foldMenu = () => !!(P.frame().fold || P.frame().collapse);
  function sideMenu(menu) {
    if (!P.foldMenu()) return plainMenu(menu);
    const here = currentId(), open = opened();
    const brand = `<div class="nav-brand"><span class="mark" aria-hidden="true">${P.esc((P.brand() || '?').trim().charAt(0))}</span><span class="lbl">${P.esc(P.brand())}</span></div>`;
    return brand + menu.map((e, n) => {
      const ico = `<span class="ico">${P.menuIcon(e.icon)}</span>`;
      if (e.to) return `<div class="nav-group"><a href="${hrefOf(e.to)}" data-level="1" title="${P.esc(e.label)}" class="${here === e.to ? 'on' : ''}">${ico}<span class="lbl">${P.esc(e.label)}${e.sub ? `<small>${P.esc(e.sub)}</small>` : ''}</span></a></div>`;
      const items = (e.items || []).map(itemOf), lit = items.some((it) => it.screen === here);
      const isOpen = n in open ? open[n] : lit;
      return `<div class="nav-group fold${isOpen ? ' open' : ''}${lit ? ' lit' : ''}"><button type="button" class="nav-head" data-act="__fold" data-n="${n}" aria-expanded="${isOpen}" title="${P.esc(e.label)}">${ico}<span class="lbl">${P.esc(e.label)}${e.sub ? `<small>${P.esc(e.sub)}</small>` : ''}</span><span class="chev">${P.icon('chevron')}</span></button>` +
        `<div class="nav-sub" data-level="2">${items.map((it) =>
          `<a href="${hrefOf(it.screen)}" class="${here === it.screen ? 'on' : ''}">${P.esc(labelOf(it))}${it.sub ? `<small>${P.esc(it.sub)}</small>` : ''}</a>`).join('')}</div></div>`;
    }).join('');
  }
  function fold(n) {
    const o = opened(), menu = P.menu() || [], e = menu[n] || {};
    const lit = (e.items || []).map(itemOf).some((it) => it.screen === currentId());
    const shown = n in o ? o[n] : lit;
    if (document.body.dataset.rail === '1') { localStorage.setItem(KEY + ':rail', '0'); o[n] = true; }   // from the rail: open it
    else o[n] = !shown;
    sessionStorage.setItem(openKey(), JSON.stringify(o));
    render();
  }

  function rail() { localStorage.setItem(KEY + ':rail', document.body.dataset.rail === '1' ? '0' : '1'); render(); }
  // the top bar: the fold control first (only where the side menu shows and FRAME.collapse is on), the brand (shown
  // only where there is no side menu: the side menu carries it), then the role's search
  function topBar() {
    const bar = document.querySelector('.bar'); if (!bar) return;
    let lead = bar.querySelector('.bar-lead');
    if (!lead) { lead = document.createElement('span'); lead.className = 'bar-lead'; bar.insertBefore(lead, bar.firstChild); }
    const r = document.body.dataset.rail === '1';
    lead.innerHTML = P.sideMenu() && P.frame().collapse && P.menu() ? `<button type="button" class="menu-toggle" data-act="__rail" data-pattern="menu-toggle" aria-label="${r ? 'Expand the menu' : 'Collapse the menu'}" title="${r ? 'Expand the menu' : 'Collapse the menu'}">${P.icon('dock')}</button>` : '';
    let sr = bar.querySelector('.bar-search');
    const s = P.role().search;
    if (!sr) { sr = document.createElement('span'); sr.className = 'bar-search'; const b = bar.querySelector('.brand'); bar.insertBefore(sr, b ? b.nextSibling : null); }
    const q = (current && current.query && current.query.q) || '';
    const keep = sr.querySelector('input') === document.activeElement;
    if (!keep) sr.innerHTML = P.sideMenu() && s && s.screen && byId(s.screen) ? `<form class="top-search" data-pattern="search" data-kit-search role="search"><span class="ico">${P.icon('search')}</span><input type="search" name="q" value="${P.esc(q)}" placeholder="${P.esc(s.placeholder || 'Search')}" aria-label="${P.esc(s.placeholder || 'Search')}"></form>` : '';
  }
  const isList = (e) => e.list === true || /^more$/i.test(e.label || '');
  // on phone and tablet, a screen inside a grouped tab (not "More") shows its sister screens as sub-tabs at the top
  function subtabs() {
    const menu = P.menu(); if (!menu || P.sideMenu()) return '';
    const here = currentId();
    const e = menu[litIndex(menu)];
    if (!e || e.to || isList(e)) return '';
    if (!e || (e.items || []).length < 2) return '';
    return `<nav class="subtabs" aria-label="${P.esc(e.label)}">${(e.items || []).map(itemOf).map((it) =>
      `<a href="${hrefOf(it.screen)}" class="${it.screen === here ? 'on' : ''}">${P.esc(labelOf(it))}</a>`).join('')}</nav>`;
  }
  // one tab is lit: the list page itself, else the tab last tapped if it holds this screen, else the first that does
  function litIndex(menu) {
    const here = currentId(), path = (location.hash || '').slice(1).split('?')[0];
    if (path.startsWith('/menu/')) return +path.slice(6);
    const last = +sessionStorage.getItem('proto-tab');
    if (menu[last] && P.menuScreens(menu[last]).includes(here)) return last;
    return menu.findIndex((e) => P.menuScreens(e).includes(here));
  }
  function tabs(menu) {
    const lit = litIndex(menu);
    return menu.map((e, n) => { const on = n === lit;
      const href = e.to ? hrefOf(e.to) : isList(e) ? '#/menu/' + n : hrefOf(itemOf((e.items || [])[0] || '').screen);
      return `<a href="${href}" class="${on ? 'on' : ''}" data-tab="${n}"><span class="ico">${P.menuIcon(e.icon)}</span><span>${P.esc(e.label)}</span></a>`; }).join('');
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
    if (open.length < 2) return open.map((d) => `<div class="banner proposed" data-decision="${P.esc(d.id)}"><b>Proposed – not approved.</b> This screen depends on ${P.esc(d.id)}: ${P.esc(d.title)}. It shows our proposal until the customer decides.</div>`).join('');
    // several open decisions fold into one banner, so the screen itself stays in the first view (LMS walk, 13 Dec)
    return `<details class="banner proposed" data-decision="${P.esc(open.map((d) => d.id).join(' '))}"><summary><b>Proposed – not approved.</b> This screen depends on ${open.length} open decisions; it shows our proposal until the customer decides.</summary><ul>${open.map((d) =>
      `<li data-decision="${P.esc(d.id)}">${P.esc(d.id)}: ${P.esc(d.title)}</li>`).join('')}</ul></details>`;
  }
  function footer(s) {
    const reqs = s.reqs.length ? `<footer class="req-footer"><b>Requirements on this screen:</b> ${s.reqs.map((r) => `<span class="req-id">${P.esc(r)}</span>`).join(' ')}</footer>` : '';
    return reqs + changes(s);
  }
  // "Changes on this screen": every prototype update that touched it, newest first, from changes.js, which
  // changes.py writes from the update's change list (never by hand). Prototype-only, hidden until "Changes" is on.
  const SOURCE = { requirement: 'Requirement', design: 'Design', review: 'Review', change: 'Your change' };
  // "Changes on this screen" (Bharath, 16 Dec): the screen's own changes in full; changes made once to a shared part
  // (a chart, the cards, the top bar) fold into one line, so the same list is not repeated on every screen; the whole
  // version is in "What's new". An item's scope is 'shared' or 'screen' (changes.py); its screens '*' means every one.
  const touches = (i, id) => (i.screens || []).includes(id) || (i.screens || []).includes('*');
  const itemLi = (i) => `<li class="chg-${P.esc(i.status || '')}"><span class="chg-src">${i.status === 'held' ? 'Held' : P.esc(SOURCE[i.source] || i.source)}</span>`
    + `<span class="chg-id">${P.esc(i.id)}</span> ${P.esc(i.what || '')}${i.status === 'held' ? ` <i>(${P.esc(i.why || 'waits for a requirement change')})</i>` : i.status === 'failed' ? ' <i>(not done)</i>' : ''}</li>`;
  const idRange = (items) => items.length > 2 ? `${items[0].id} to ${items[items.length - 1].id}` : items.map((i) => i.id).join(', ');
  function changes(s) {
    const ups = (window.CHANGES || []).map((u) => {
      const here = (u.items || []).filter((i) => touches(i, s.id));
      return { u, own: here.filter((i) => i.scope !== 'shared'), shared: here.filter((i) => i.scope === 'shared') };
    }).filter((x) => x.own.length || x.shared.length);
    if (!ups.length) return '';
    return `<footer class="chg-footer" data-proto-only="1"><b>Changes on this screen</b>${ups.map(({ u, own, shared }) =>
      `<div class="chg-up"><span class="chg-n">${P.esc(u.label || 'Version ' + u.n)}${u.at ? ' · ' + P.esc(u.at) : ''}</span>`
      + (own.length ? `<ul>${own.map(itemLi).join('')}</ul>` : '')
      + (shared.length ? `<details class="chg-shared"><summary>${own.length ? 'Also here: ' : ''}${shared.length} change${shared.length > 1 ? 's' : ''} to shared parts (${P.esc(idRange(shared))})</summary><ul>${shared.map(itemLi).join('')}</ul></details>` : '')
      + `</div>`).join('')}<button type="button" class="chg-all" data-act="__whatsnew">Everything that changed, version by version</button></footer>`;
  }
  // "What's new": every version's changes once, grouped by where they came from, each with the screens it touched
  function whatsNew() {
    const ups = window.CHANGES || [];
    if (!ups.length) { P.toast('No versions after the baseline yet'); return; }
    const order = ['requirement', 'design', 'review', 'change'];
    const scr = (id) => P.screens.find((x) => x.id === id);
    const link = (id) => { const x = scr(id); if (!x) return ''; const ok = !x.kit && P.can(x.roles) && !/:\w/.test(x.route);
      return ok ? `<a href="#${P.esc(x.route)}" data-act="__goto" data-to="#${P.esc(x.route)}">${P.esc(x.title || id)}</a>` : `<span>${P.esc(x.title || id)}</span>`; };
    const where = (i) => (i.screens || []).includes('*') ? 'every screen'
      : (i.screens || []).map(link).filter(Boolean).join(', ') || '';
    P.open(`<h2>What's new</h2>${ups.map((u) => `<section class="wn-up"><h3>${P.esc(u.label || 'Version ' + u.n)}${u.at ? ' · ' + P.esc(u.at) : ''}</h3>`
      + order.concat(Object.keys(SOURCE).filter((k) => !order.includes(k))).map((src) => {
        const items = (u.items || []).filter((i) => (i.source || '') === src);
        return items.length ? `<h4>${P.esc(SOURCE[src] || src)}</h4><ul class="wn-list">${items.map((i) =>
          `<li><span class="chg-id">${P.esc(i.id)}</span> ${P.esc(i.what || '')}${i.status === 'held' ? ` <i>(held: ${P.esc(i.why || 'waits for a requirement change')})</i>` : ''}`
          + `${where(i) ? `<div class="wn-where">${i.scope === 'shared' ? 'Shared part, seen on: ' : 'On: '}${where(i)}</div>` : ''}</li>`).join('')}</ul>` : '';
      }).join('') + `</section>`).join('')}`);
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
    topBar();
    main.innerHTML = `<section data-screen="${P.esc(s.title)}" data-screen-id="${P.esc(s.id)}">${subtabs()}${banners(s)}${body}${footer(s)}</section>`;
    document.title = s.title + ' · ' + P.brand();
    if (s.after) try { s.after(params, query); } catch (e) { console.error(e); }
    window.scrollTo(0, 0);
  }
  P.rerender = render;

  // ---------- one event handler for every control ----------
  document.addEventListener('click', (ev) => {
    // tablet: a menu entry tapped in the open drawer folds it away (the page then has its full width)
    if (ev.target.closest('#nav a') && P.device() === 'tablet' && P.sideMenu() && document.body.dataset.rail !== '1') localStorage.setItem(KEY + ':rail', '1');
    const tab = ev.target.closest('#tabs a[data-tab]');
    if (tab) {   // remember the tapped tab; the same address does not re-render by itself
      sessionStorage.setItem('proto-tab', tab.dataset.tab);
      if (tab.getAttribute('href') === location.hash) { ev.preventDefault(); render(); }
      return;
    }
    const el = ev.target.closest('[data-act]');
    if (!el) return;
    ev.preventDefault();
    const act = el.getAttribute('data-act');
    const kit = { __reset: () => P.store.reset(), __retry: () => render(), __close: () => P.close(), __whatsnew: () => whatsNew(), __goto: () => { P.close(); P.go(el.dataset.to); }, __footers: () => reveal('__footers', 'show-reqs', '.req-footer', 'No requirement ids on this screen'), __changes: () => reveal('__changes', 'show-changes', '.chg-footer', 'No changes on this screen yet'),
      __device: () => P.setDevice(el.dataset.device), __fold: () => fold(+el.dataset.n), __rail: () => rail(), __proto: () => document.querySelector('.proto-bar').classList.toggle('open') };
    const fn = kit[act] || (current && current.s.actions && current.s.actions[act]);
    if (!fn) { console.warn('dead control: ' + act); el.setAttribute('data-dead', '1'); return; }
    P.acted++;
    const r = fn(el.dataset, current && current.params, el);
    if (r !== false && !kit[act]) render();
  });
  document.addEventListener('submit', (ev) => {
    const ks = ev.target.closest('form[data-kit-search]');
    if (ks) { ev.preventDefault(); const s = byId((P.role().search || {}).screen); if (!s) return; P.acted++;
      const q = (new FormData(ks).get('q') || '').toString().trim(); ks.querySelector('input').blur();
      P.go('#' + s.route.replace(/:\w+/g, '1') + (q ? '?q=' + encodeURIComponent(q) : '')); return; }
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
