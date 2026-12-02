/* =====================================================================
   Card layout: drag a card by its title to put it somewhere else.
   Mouse: press the title and drag. Touch: press and hold the title for a
   moment, then drag. The detail tiles in basic mode move the same way,
   inside their own block. Orders are saved in S.layout (null = default).
   ===================================================================== */
const Layout = {
  DEF: {
    basic: [['hourly', 'daily'], ['outlook', 'details', 'activities']],
    adv: ['advNow', 'advMap', 'advMeteo', 'advAstro', 'advMarine', 'advModels', 'advAQ', 'advEns', 'advVerify', 'advTable', 'advSources'],
    tiles: ['feels', 'wind', 'humidity', 'uv', 'sun', 'pressure', 'vis', 'precip', 'aq', 'moon', 'sea', 'clouds']
  },
  HOLD_MS: 420, LINE: 4,
  pend: null, drag: null, dropAt: -1e9, hooked: new WeakSet(),   /* dropAt: when the last drag ended (clicks right after it are ignored) */

  init() {
    this.onMove = e => this.move(e); this.onUp = e => this.up(e); this.onCancel = e => this.cancel(e);
    /* once a touch drag has started, the finger must not scroll the page */
    this.onTouchMove = e => { if (this.drag && e.cancelable) e.preventDefault(); };
    this.apply('basic');
    const det = $('#details'); if (det) det.addEventListener('touchmove', this.onTouchMove, { passive: false });
    document.addEventListener('pointerdown', e => this.down(e));
    document.addEventListener('contextmenu', e => { if (this.pend || this.drag) e.preventDefault(); });
    /* a drop must not also count as a click on whatever is under the pointer */
    document.addEventListener('click', e => { if (performance.now() - this.dropAt < 400) { e.preventDefault(); e.stopPropagation(); } }, true);
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && this.drag) { e.preventDefault(); e.stopPropagation(); this.end(false); } }, true);
    window.addEventListener('blur', () => this.end(false));
    window.addEventListener('scroll', () => { if (this.drag) this.track(); }, { passive: true });
    /* cards re-render their contents; give each new title bar the touch listener */
    new MutationObserver(list => { for (const m of list) { const c = m.target; if (c.nodeType === 1 && c.classList.contains('movable')) this.hook(c); } })
      .observe(document.body, { childList: true, subtree: true });
  },
  hook(c) {
    const h = c.querySelector(':scope > .card-h');
    if (h && !this.hooked.has(h)) { this.hooked.add(h); h.addEventListener('touchmove', this.onTouchMove, { passive: false }); }
  },

  /* ---------- saved order ---------- */
  merge(saved, def) {
    const out = Array.isArray(saved) ? saved.filter((k, i, a) => typeof k === 'string' && def.includes(k) && a.indexOf(k) === i) : [];
    def.forEach((k, i) => { if (!out.includes(k)) out.splice(Math.min(i, out.length), 0, k); });
    return out;
  },
  order(kind) {
    const L = S.layout || {}, def = this.DEF[kind];
    /* the forecast-accuracy card took the place of the climate-normals card (Dec 2026) */
    if (kind === 'adv') return this.merge(Array.isArray(L.adv) ? L.adv.map(k => (k === 'advClimate' ? 'advVerify' : k)) : L.adv, def);
    if (kind !== 'basic') return this.merge(L[kind], def);
    const all = def.flat(), seen = new Set();
    const cols = def.map((_, i) => (Array.isArray(L.basic) && Array.isArray(L.basic[i]) ? L.basic[i] : []).filter(k => typeof k === 'string' && all.includes(k) && !seen.has(k) && seen.add(k)));
    def.forEach((c, ci) => c.forEach((k, i) => { if (!seen.has(k)) { seen.add(k); cols[ci].splice(Math.min(i, cols[ci].length), 0, k); } }));
    return cols;
  },
  tileOrder() { return this.merge(S.layout && S.layout.tiles, this.DEF.tiles); },
  isDefault() { const L = S.layout || {}; return !L.basic && !L.adv && !L.tiles; },
  apply(kind) {
    if (kind === 'basic') {
      const cols = $$('#basicView > .col'); if (cols.length !== 2) return;
      this.order('basic').forEach((ids, i) => ids.forEach(id => { const el = document.getElementById(id); if (el) { cols[i].appendChild(el); this.mark(el); } }));
      return;
    }
    const g = $('#advView .adv-grid'); if (!g) return;
    this.order('adv').forEach(id => { const el = document.getElementById(id); if (el) { g.appendChild(el); this.mark(el); } });
    this.pack(g);
  },
  mark(el) { el.classList.add('movable'); this.hook(el); },
  /* advanced grid: a half-width card left without a neighbour takes the whole row, so no hole is left */
  pack(g) {
    if (!g) return;
    let open = null;
    for (const c of g.children) {
      if (!c.classList.contains('card')) continue;
      c.classList.remove('solo');
      if (c.hidden) continue;
      if (c.classList.contains('span2')) { if (open) open.classList.add('solo'); open = null; }
      else open = open ? null : c;
    }
    if (open) open.classList.add('solo');
  },
  save(view) {
    if (!S.layout) S.layout = { basic: null, adv: null, tiles: null };
    if (view.id === 'basicView') {
      const v = $$(':scope > .col', view).map(col => [...col.children].filter(el => el.classList.contains('movable')).map(el => el.id));
      S.layout.basic = JSON.stringify(v) === JSON.stringify(this.DEF.basic) ? null : v;
    } else {
      const g = $('.adv-grid', view), v = [...g.children].filter(el => el.classList.contains('movable')).map(el => el.id);
      S.layout.adv = v.join() === this.DEF.adv.join() ? null : v;
    }
    saveSettings(); this.syncReset();
  },
  /* tiles that are not shown right now (air quality, sea) keep their place in the saved order */
  saveTiles(item) {
    if (!S.layout) S.layout = { basic: null, adv: null, tiles: null };
    const k = item.dataset.k, out = this.tileOrder().filter(x => x !== k);
    const prev = item.previousElementSibling, next = item.nextElementSibling;
    let i = prev && prev.dataset.k ? out.indexOf(prev.dataset.k) + 1 : next && next.dataset.k ? out.indexOf(next.dataset.k) : 0;
    if (i < 0) i = out.length;
    out.splice(i, 0, k);
    S.layout.tiles = out.join() === this.DEF.tiles.join() ? null : out;
    saveSettings(); this.syncReset();
  },
  reset() {
    const before = new Map(); $$('.movable, #details .dc').forEach(el => before.set(el, el.getBoundingClientRect()));
    S.layout = { basic: null, adv: null, tiles: null }; saveSettings();
    this.apply('basic'); this.apply('adv');
    const g = $('#details .dgrid');
    if (g) this.DEF.tiles.forEach(k => { const el = g.querySelector(`:scope > [data-k="${k}"]`); if (el) g.appendChild(el); });
    this.flip(before); this.settle();
    this.syncReset();
  },
  syncReset() { const b = $('[data-act="layoutreset"]'); if (b) b.disabled = this.isDefault(); },

  /* ---------- dragging ---------- */
  down(e) {
    if (this.pend || this.drag || !e.isPrimary || (e.pointerType === 'mouse' && e.button !== 0)) return;
    const tg = e.target; if (!(tg instanceof Element)) return;
    let item, view;
    const th = tg.closest('.dc > .h3');
    if (th) {
      item = th.parentElement;
      if (!item.dataset.k || !item.parentElement || !item.parentElement.classList.contains('dgrid')) return;
      view = item.closest('#basicView');
    } else {
      const h = tg.closest('.card-h'); if (!h) return;
      item = h.parentElement;
      if (!item || !item.classList.contains('movable') || !item.classList.contains('card') || item.classList.contains('is-full')) return;
      if (tg.closest('button,a,input,select,textarea,label,summary,[role="group"],.chips-wrap')) return;
      view = item.closest('#basicView,#advView');
    }
    if (!view || view.hidden || document.documentElement.classList.contains('fs-open')) return;
    const p = this.pend = { id: e.pointerId, x: e.clientX, y: e.clientY, item, view, tile: !!th, touch: e.pointerType !== 'mouse', timer: 0 };
    if (p.touch) p.timer = setTimeout(() => { if (this.pend === p) this.begin(p.x, p.y); }, this.HOLD_MS);
    window.addEventListener('pointermove', this.onMove);
    window.addEventListener('pointerup', this.onUp);
    window.addEventListener('pointercancel', this.onCancel);
  },
  move(e) {
    const d = this.drag;
    if (d) {
      if (e.pointerId !== d.id) return;
      if (!d.touch && e.buttons === 0) return this.end(false);      /* the button came up outside the window */
      d.x = e.clientX; d.y = e.clientY; this.track(); return;
    }
    const p = this.pend; if (!p || e.pointerId !== p.id) return;
    const dist = Math.hypot(e.clientX - p.x, e.clientY - p.y);
    if (p.touch) { if (dist > 10) this.end(false); }                  /* the finger is scrolling, not holding */
    else if (dist > 6) this.begin(e.clientX, e.clientY);
  },
  up(e) { const a = this.drag || this.pend; if (a && e.pointerId === a.id) this.end(!!this.drag); },
  cancel(e) { const a = this.drag || this.pend; if (a && e.pointerId === a.id) this.end(false); },
  unlisten() {
    window.removeEventListener('pointermove', this.onMove);
    window.removeEventListener('pointerup', this.onUp);
    window.removeEventListener('pointercancel', this.onCancel);
  },
  begin(x, y) {
    const p = this.pend; this.pend = null; clearTimeout(p.timer);
    if (!p.item.isConnected) return this.unlisten();
    const src = p.tile ? p.item.querySelector(':scope > .h3') : p.item.querySelector(':scope > .card-h > .card-t');
    const ghost = document.createElement('div'); ghost.className = 'drag-ghost'; ghost.setAttribute('aria-hidden', 'true');
    ghost.innerHTML = src ? src.innerHTML : '';
    const line = document.createElement('div'); line.className = 'drop-line'; line.hidden = true;
    document.body.append(ghost, line);
    this.drag = { id: p.id, item: p.item, view: p.view, tile: p.tile, touch: p.touch, x, y, ghost, line, gw: ghost.offsetWidth, gh: ghost.offsetHeight, target: null, raf: 0 };
    p.item.classList.add('drag-src');
    document.documentElement.classList.add('card-dragging');
    if (!p.touch) document.documentElement.classList.add('drag-mouse');
    try { const sel = window.getSelection(); if (sel) sel.removeAllRanges(); } catch (err) { /* ignore */ }
    if (p.touch && navigator.vibrate && (!navigator.userActivation || navigator.userActivation.hasBeenActive)) { try { navigator.vibrate(10); } catch (err) { /* ignore */ } }
    this.track(); this.loop();
  },
  /* ghost follows the pointer (above the finger on touch screens); the line shows where the card will land */
  track() {
    const d = this.drag; if (!d) return;
    const gx = d.touch ? d.x - d.gw / 2 : d.x + 16, gy = d.touch ? d.y - d.gh - 34 : d.y + 14;
    d.ghost.style.transform = `translate(${Math.round(clamp(gx, 6, innerWidth - d.gw - 6))}px,${Math.round(clamp(gy, 6, innerHeight - d.gh - 6))}px)`;
    const tg = d.target = this.find(d), ln = d.line;
    ln.hidden = !tg;
    if (tg) { ln.className = 'drop-line' + (tg.v ? ' v' : ''); ln.style.left = tg.l + 'px'; ln.style.top = tg.t + 'px'; ln.style.width = tg.w + 'px'; ln.style.height = tg.h + 'px'; }
  },
  /* near the top or bottom edge the page scrolls by itself */
  loop() {
    const d = this.drag; if (!d) return;
    const bar = $('#topbar'), top = bar ? Math.max(0, bar.getBoundingClientRect().bottom) : 0, Z = 72, H = innerHeight;
    let v = 0;
    if (d.y < top + Z) v = -(top + Z - d.y) / Z; else if (d.y > H - Z) v = (d.y - (H - Z)) / Z;
    if (v) { const y0 = scrollY; scrollBy(0, Math.round(clamp(v, -1.5, 1.5) * 18)); if (scrollY !== y0) this.track(); }
    d.raf = requestAnimationFrame(() => this.loop());
  },
  zones(d) {
    if (d.tile) { const g = d.item.parentElement; return g && g.isConnected ? [{ cont: g, grid: true }] : []; }
    if (d.view.id === 'basicView') return $$(':scope > .col', d.view).map(c => ({ cont: c, grid: false }));
    const g = $('.adv-grid', d.view); return g ? [{ cont: g, grid: true }] : [];
  },
  dist(r, x, y) {
    const dx = x < r.left ? r.left - x : x > r.right ? x - r.right : 0, dy = y < r.top ? r.top - y : y > r.bottom ? y - r.bottom : 0;
    return dx * dx + dy * dy;
  },
  nextVis(n) { while (n && n.offsetParent === null) n = n.nextElementSibling; return n; },
  /* where would the item land? The card nearest the pointer decides: above or below it, or beside it in a grid */
  find(d) {
    const x = d.x, y = d.y, src = d.item, T = this.LINE;
    let best = null, bd = Infinity;
    for (const z of this.zones(d)) {
      const zr = z.cont.getBoundingClientRect();
      const items = [...z.cont.children].filter(el => (d.tile ? el.classList.contains('dc') : el.classList.contains('movable')) && el.offsetParent !== null);
      if (!items.length) {                                               /* an emptied column still takes a card */
        if (zr.width > 20 && zr.height > 20) { const dd = this.dist(zr, x, y); if (dd < bd) { bd = dd; best = { z, el: null, r: zr, zr, items }; } }
        continue;
      }
      for (const el of items) { const r = el.getBoundingClientRect(), dd = this.dist(r, x, y); if (dd < bd) { bd = dd; best = { z, el, r, zr, items }; } }
    }
    if (!best) return null;
    const { z, el, r, zr, items } = best, cs = getComputedStyle(z.cont);
    const hg = (parseFloat(cs.rowGap) || 14) / 2, vg = (parseFloat(cs.columnGap) || 14) / 2;
    const H = (l, rt, yy) => ({ l, t: yy - T / 2, w: rt - l, h: T, v: false }), V = (xx, tp, bt) => ({ l: xx - T / 2, t: tp, w: T, h: bt - tp, v: true });
    let ref, line;
    if (!el) {
      const above = [...z.cont.children].filter(c => c.offsetParent !== null).pop();
      ref = null; line = H(r.left, r.right, above ? above.getBoundingClientRect().bottom + hg : r.top + T);
    } else {
      if (el === src) return null;
      const two = z.grid && cs.gridTemplateColumns.trim().split(/\s+/).length > 1, full = rr => rr.width > zr.width * 0.75;
      const srcWide = !d.tile && src.classList.contains('span2');
      if (!two || (full(r) && (srcWide || el.classList.contains('span2')))) {
        const after = y > r.top + r.height / 2;                         /* above or below a full-width card */
        ref = after ? el.nextElementSibling : el; line = H(r.left, r.right, after ? r.bottom + hg : r.top - hg);
      } else if (srcWide) {                                              /* a wide card goes above or below a row of two */
        const mate = items.find(o => o !== el && Math.abs(o.getBoundingClientRect().top - r.top) < 4), mr = mate && mate.getBoundingClientRect();
        const row = mr ? { left: Math.min(r.left, mr.left), right: Math.max(r.right, mr.right), top: Math.min(r.top, mr.top), bottom: Math.max(r.bottom, mr.bottom) } : r;
        const first = mr && mr.left < r.left ? mate : el, last = mr && first === el ? mate : el;
        const after = y > (row.top + row.bottom) / 2;
        ref = after ? last.nextElementSibling : first; line = H(row.left, row.right, after ? row.bottom + hg : row.top - hg);
      } else {                                                           /* a half-width card or a tile goes beside another one */
        const after = x > r.left + r.width / 2;
        ref = after ? el.nextElementSibling : el; line = V(after ? r.right + vg : r.left - vg, r.top, r.bottom);
      }
    }
    if (z.cont === src.parentElement) { const nx = this.nextVis(ref); if (nx === src || nx === this.nextVis(src.nextElementSibling)) return null; }
    return { cont: z.cont, ref, ...line };
  },
  end(commit) {
    const p = this.pend, d = this.drag;
    if (p) { clearTimeout(p.timer); this.pend = null; }
    this.unlisten();
    if (!d) return;
    this.drag = null; cancelAnimationFrame(d.raf);
    d.ghost.remove(); d.line.remove();
    d.item.classList.remove('drag-src');
    document.documentElement.classList.remove('card-dragging', 'drag-mouse');
    this.dropAt = performance.now();
    if (!commit || !d.item.isConnected) return;
    const tg = this.find(d); if (!tg) return;
    const before = new Map(); (d.tile ? [...d.item.parentElement.children] : $$('.movable', d.view)).forEach(el => before.set(el, el.getBoundingClientRect()));
    tg.cont.insertBefore(d.item, tg.ref);
    if (d.tile) this.saveTiles(d.item);
    else { if (d.view.id === 'advView') this.pack(tg.cont); this.save(d.view); }
    this.flip(before); this.settle();
    if (!Store.get('layoutTip', false)) { Store.set('layoutTip', true); toast(t('layoutTip'), 5000); }
  },
  /* cards glide from their old place to the new one */
  flip(before) {
    if (!S.anim || REDUCED || !Element.prototype.animate) return;
    before.forEach((r0, el) => {
      if (!el.isConnected || !r0.width) return;
      const r1 = el.getBoundingClientRect(); if (!r1.width) return;
      const dx = r0.left - r1.left, dy = r0.top - r1.top;
      if (Math.abs(dx) < 1 && Math.abs(dy) < 1) return;
      el.animate([{ transform: `translate(${dx}px,${dy}px)` }, { transform: 'none' }], { duration: 300, easing: 'cubic-bezier(.2,.8,.2,1)' });
    });
  },
  settle() { if (App.mode === 'advanced' && typeof MapView !== 'undefined' && MapView.map) MapView.map.invalidateSize(); }
};
