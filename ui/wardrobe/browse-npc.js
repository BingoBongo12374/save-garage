// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// NPC clothes (1.65.0, npcclothesui): a dedicated view inside Browse (lane D's private file, mounted and shown by
// browse.js) that lists the garments the game's other people wear. It is fed by GET /api/npc-clothes (engine
// npcclothes.py), NOT by the 3D catalogue's facets: the web3d manifest only carries exported garments, so a facet
// filter would hide every NPC garment that was never exported. The character toggle picks the body (Lucia shows the
// female garments, Jason the male ones), the pieces are grouped by slot, and a search (ui/garmentsearch.js, in the
// page's language and English) narrows them.
//
// Trying one on reuses the builder's own flow: it emits item:try with the garment's real worn StateName, which the
// builder wears into the draft. Writing it to a save uses the Outfit editor's existing allowUnwritten override (the
// Wearing strip's "Allow pieces the game hasn't given" switch), so no try-on table is touched. This file never writes.
//
// Honest limits are surfaced, never hidden: a garment with no exported drawable shows an icon and its hash (no 3D
// model), and once it is tried on the builder's own check decides the outcome, which this view reads back and explains
// (bad_state: the game has no wearable state for it on this character; not_compatible: made for another character, a
// PS5 may drop it from a saved outfit, GitHub #312; not_shown: an Xbox save never showed it, GitHub #297; unwritten:
// Experimental options are needed to write it). It does not promise a render for the whole catalogue.
export const NAME = 'browse-npc';
export const LANE = 'D';
export const SLOT_LABELS = Object.freeze([['tops', 'Tops'], ['bottoms', 'Bottoms'], ['feet', 'Feet'], ['acc', 'Accessories'],
  ['under', 'Underwear'], ['full', 'Full outfits'], ['other', 'Other'], ['unknown', 'Other']]);
const SLOT_ICON = {tops: 'shirt', bottoms: 'pants', feet: 'shoe', acc: 'gem', under: 'tag', full: 'hanger', other: 'bag', unknown: 'bag'};
export const SLOT_CAP = 48;                            // tiles drawn per slot before "Show all"; keeps the DOM bounded
// a worn garment's builder status code -> the honest line this view shows (the engine's own refusals, mapped to words)
export const LIMIT_MSG = Object.freeze({
  bad_state: 'The game has no wearable state for this on your character.',
  not_compatible: 'Made for another character. A PS5 may drop it from a saved outfit.',
  not_shown: 'Your Xbox save never shows this one.',
  hides_outfit: 'This one can’t be written to your save.',
  garment_dropped: 'This one can’t be written to your save.',
  unverified_garment: 'Turn on Experimental options to write this one.',
  unowned_garment: 'Turn on Experimental options to write this one.',
  unwritten_garment: 'Turn on Experimental options to write this one.'});
const HEX8 = /^[0-9a-f]{8}$/;
const escHtml = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const icon = (name, cls = '') => `<svg class="icon${cls ? ' ' + cls : ''}" aria-hidden="true"><use href="#i-${name}"/></svg>`;

export function create(ctx = {}) {
  const bus = ctx.bus, host = ctx.host || {};
  const esc = typeof ctx.esc === 'function' ? ctx.esc : escHtml;
  const tr = (s, ...a) => (typeof ctx.t === 'function' ? ctx.t(s, ...a) : String(s).replace(/\{(\d+)\}/g, (m, i) => a[i] ?? m));
  const emit = (n, d) => { try { return bus?.emit(n, d); } catch { return 0; } };
  let el = null, box = null, offs = [], active = false, loaded = false, catalog = null, q = '', open = {}, reqId = 0;

  const who = () => (typeof host.who === 'function' ? host.who() : 'lucia');       // the Wardrobe's character
  const body = () => (who() === 'jason' ? 'male' : 'female');                      // its NPC-garment body
  const search = () => (typeof window !== 'undefined' ? window.SGSearch : globalThis.SGSearch) || null;

  // the garment's exported drawable for this character, from the page's 3D manifest (host.models3d; the spec's
  // models3d().manifest.items[who][id]), or the loaded catalogue the browse data keeps. Null when nothing has it.
  function drawable(id, w) {
    try {
      const m = typeof host.models3d === 'function' ? host.models3d() : null;
      if (m?.manifest?.items?.[w]?.[id]) return true;
    } catch { /* no 3D state */ }
    try { if (ctx.data?.item?.(id, w)) return true; } catch { /* no catalogue */ }
    return false;
  }
  function thumb(id, w) {
    try { return ctx.data?.thumb?.(id, w) || null; } catch { return null; }
  }

  // GET /api/npc-clothes once (static, no save). {version, count, slots, bodies, counts, items: {female, male, both}}.
  async function load() {
    if (loaded) return catalog;
    loaded = true;
    try {
      const out = typeof host.api === 'function' ? await host.api('/api/npc-clothes') : null;
      catalog = out && !out.refused && out.items ? out : null;
    } catch { catalog = null; }
    return catalog;
  }
  // the current body's entries, newest shape {hash, state, slot, name}, with the body-neutral 'both' ones folded in
  function entries() {
    if (!catalog) return [];
    const b = body();
    return [...(catalog.items[b] || []), ...(catalog.items.both || [])];
  }
  // entries kept by the search, grouped by slot in SLOT_LABELS order
  function grouped() {
    const S = search(), compiled = q && S ? S.compile(q, {partial: true}) : null, out = {};
    for (const e of entries()) {
      if (compiled) {
        const label = (SLOT_LABELS.find(([k]) => k === e.slot) || [])[1] || '';
        if (!compiled.test([e.name || '', e.hash, label, tr(label)])) continue;
      }
      (out[e.slot] ||= []).push(e);
    }
    return out;
  }

  function tileHtml(e) {
    const w = who(), has = drawable(e.hash, w), th = has ? thumb(e.hash, w) : null;
    const name = e.name || e.hash;
    const pic = th?.url
      ? `<span class="wdx-npc-pic"><img src="${esc(th.url)}" alt="" loading="lazy" decoding="async" draggable="false" width="256" height="256"></span>`
      : th?.sheet
        ? `<span class="wdx-npc-pic"><span class="wdx-npc-cell" style="background-image: url(&quot;${esc(th.sheet)}&quot;)"></span></span>`
        : `<span class="wdx-npc-pic wdx-is-icon">${icon(SLOT_ICON[e.slot] || 'bag', 'wdx-npc-ic')}</span>`;
    const no3d = has ? '' : `<span class="wdx-npc-pill wdx-npc-pill-no3d">${icon('eyeoff')}<span>No 3D</span></span>`;
    return `<li class="wdx-npc-tile" data-wdx-npc-tile="${esc(e.hash)}:${esc(e.state)}">
      <button type="button" class="wdx-npc-b" data-wdx-npc-try data-wdx-id="${esc(e.hash)}" data-wdx-state="${esc(e.state)}" title="${esc(tr('Try on'))}: ${esc(name)}" data-no-i18n>
        ${pic}
        <span class="wdx-npc-txt"><span class="wdx-npc-name" data-no-i18n>${esc(name)}</span><span class="wdx-npc-hash" data-no-i18n>${esc(e.hash)}</span></span>
        <span class="wdx-npc-marks">${no3d}<span class="wdx-npc-limit" data-wdx-npc-limit hidden></span></span>
      </button>
    </li>`;
  }
  function sectionHtml(slot, list) {
    const label = (SLOT_LABELS.find(([k]) => k === slot) || ['', 'Other'])[1];
    const cap = open[slot] ? list.length : SLOT_CAP, shown = list.slice(0, cap), more = list.length - shown.length;
    const foot = list.length > SLOT_CAP
      ? `<button type="button" class="btn small wdx-npc-more" data-wdx-npc-more="${esc(slot)}">${open[slot] ? esc(tr('Show fewer')) : esc(tr('Show all {0}', list.length))}</button>`
      : '';
    return `<section class="wdx-npc-sec">
      <h3 class="wdx-npc-h">${icon(SLOT_ICON[slot] || 'bag', 'wdx-npc-hic')}<span>${esc(tr(label))}</span><span class="wdx-npc-n" data-no-i18n>${list.length}</span></h3>
      <ul class="wdx-npc-grid" role="list">${shown.map(tileHtml).join('')}</ul>
      ${more > 0 || foot ? `<div class="wdx-npc-secfoot">${foot}</div>` : ''}
    </section>`;
  }
  function draw() {
    if (!box) return;
    const list = box.querySelector('[data-wdx-npc-list]');
    if (!catalog) { list.innerHTML = `<p class="wdx-npc-empty">${esc(tr('Loading the wardrobe…'))}</p>`; return; }
    const groups = grouped(), order = SLOT_LABELS.map(([k]) => k).filter((k, i, a) => a.indexOf(k) === i);
    const html = order.filter(s => (groups[s] || []).length).map(s => sectionHtml(s, groups[s])).join('');
    list.innerHTML = html || `<p class="wdx-npc-empty">${esc(tr('Nothing matches. Try fewer words, another category or fewer filters.'))}</p>`;
    markWorn();
  }
  // reflect the builder's outcome for garments on view: a refused or experimental tried-on piece shows its honest line
  function markWorn() {
    if (!box || typeof ctx.builder?.status !== 'function') return;
    const w = who();
    let codes = {};
    try { for (const b of (ctx.builder.blockers?.(w) || [])) for (const id of (b.ids || [])) codes[id] = b.code; } catch { codes = {}; }
    for (const t of box.querySelectorAll('[data-wdx-npc-try]')) {
      const id = t.dataset.wdxId, limit = t.parentElement.querySelector('[data-wdx-npc-limit]');
      let st = 'unknown';
      try { st = ctx.builder.status(id, w) || 'unknown'; } catch { st = 'unknown'; }
      t.closest('.wdx-npc-tile')?.classList.toggle('wdx-is-worn', st !== 'unknown' && st !== 'safe' && isWorn(id, w));
      const code = codes[id];
      const msg = code && LIMIT_MSG[code] ? tr(LIMIT_MSG[code]) : (st === 'refused' ? tr('This one can’t be written to your save.') : '');
      if (msg) { limit.textContent = msg; limit.hidden = false; limit.dataset.wdxState = st; }
      else { limit.textContent = ''; limit.hidden = true; }
    }
  }
  function isWorn(id, w) {
    try { return (ctx.builder.diff?.(w)?.added || []).includes(id) || !!ctx.store?.get?.().status?.[w]?.[id]; } catch { return false; }
  }

  function tryOn(id, state) {
    if (!HEX8.test(id || '')) return;
    emit('item:try', {id, who: who(), state: HEX8.test(state || '') ? state : undefined});
    setTimeout(() => markWorn(), 0);                    // after the builder has worn and (a)synchronously checked it
  }
  function onClick(e) {
    const more = e.target.closest?.('[data-wdx-npc-more]');
    if (more) { const s = more.dataset.wdxNpcMore; open[s] = !open[s]; draw(); return; }
    const t = e.target.closest?.('[data-wdx-npc-try]');
    if (t) { tryOn(t.dataset.wdxId, t.dataset.wdxState); }
  }
  function onInput(e) {
    if (!e.target.matches?.('[data-wdx-npc-q]')) return;
    q = e.target.value || '';
    box.querySelector('[data-wdx-npc-qx]').hidden = !q;
    draw();
  }

  function mount(hostEl) {
    el = hostEl;
    if (!el || typeof document === 'undefined') return;
    ctx.css?.('browse-npc.css');
    el.insertAdjacentHTML('beforeend', `<div class="wdx-npc" data-wdx-npc-root hidden>
      <p class="wdx-npc-intro">These are clothes the game’s other characters wear. Try them on. Some have no 3D model yet, and some need Experimental options turned on to write.</p>
      <div class="wdx-npc-search">${icon('search', 'wdx-npc-sicon')}
        <input type="search" class="wdx-npc-q" data-wdx-npc-q placeholder="Search every piece" aria-label="Search every piece" autocomplete="off" spellcheck="false" enterkeyhint="search">
        <button type="button" class="wdx-npc-qx" data-wdx-npc-qx aria-label="Clear the search" hidden>${icon('x')}</button>
      </div>
      <div class="wdx-npc-list" data-wdx-npc-list></div>
    </div>`);
    box = el.querySelector('[data-wdx-npc-root]');
    const sig = ctx.signal ? {signal: ctx.signal} : {};
    const on = (t, n, f) => { t.addEventListener(n, f, sig); offs.push(() => t.removeEventListener(n, f)); };
    on(box, 'click', onClick);
    on(box, 'input', onInput);
    if (box.querySelector('[data-wdx-npc-q]')) {
      const qin = box.querySelector('[data-wdx-npc-q]');
      on(qin, 'search', () => { if (!qin.value) { q = ''; box.querySelector('[data-wdx-npc-qx]').hidden = true; draw(); } });
    }
    if (bus) {
      offs.push(bus.on('char:change', () => { q = ''; open = {}; const i = box?.querySelector('[data-wdx-npc-q]'); if (i) i.value = ''; if (active) draw(); }));
      offs.push(bus.on('host:update', () => { if (active) draw(); }));
      offs.push(bus.on('check:result', () => { if (active) markWorn(); }));
      offs.push(bus.on('outfit:change', () => { if (active) markWorn(); }));
    }
  }
  // browse.js shows and hides this view with the source toggle
  async function activate() {
    active = true;
    if (box) box.hidden = false;
    const my = ++reqId;
    if (!loaded) { draw(); await load(); if (my !== reqId) return; }
    try { if (ctx.data && !ctx.data.ready?.(who())) await ctx.data.load?.(who()); } catch { /* no catalogue, icons then */ }
    if (my === reqId && active) draw();
  }
  function deactivate() { active = false; if (box) box.hidden = true; }
  function focusSearch() { try { box?.querySelector('[data-wdx-npc-q]')?.focus(); } catch { /* gone */ } }
  function refresh() { if (active) draw(); }
  function dispose() {
    for (const f of offs.splice(0)) { try { f(); } catch { /* gone */ } }
    box?.remove?.();
    el = box = null;
    active = false;
  }
  return {NAME, mount, activate, deactivate, refresh, focusSearch, dispose};
}
