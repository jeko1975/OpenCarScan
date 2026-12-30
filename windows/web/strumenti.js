// Viaggi, grafici, avvisi, manutenzione, terminale e riflesso sul parabrezza. Usa gli attrezzi di app.js.
'use strict';

// ---- unita' imperiali: come Units.kt, solo per mostrare ----

const KM_MILE = 1.609344, LITRES_GALLON = 3.785411784;
const IMPERIAL = {obd_unit_kmh: ['val_unit_mph', 1 / KM_MILE, 0], psa_unit_km: ['val_unit_mile', 1 / KM_MILE, 0], obd_unit_kpa: ['val_unit_psi', 0.1450377, 1],
  val_unit_bar: ['val_unit_psi', 14.50377, 0], fuel_unit_lh: ['val_unit_galh', 1 / LITRES_GALLON, 1]};
const imperial = () => state?.units === 'imperial' || state?.units !== 'metric' && start.miles;
const other = p => imperial() ? IMPERIAL[p.unit] : null;
/** Dal valore mostrato a quello vero, per i limiti scritti a mano. */
const back = (p, v) => isTemp(p) ? (hot() ? (v - 32) * 5 / 9 : v) : other(p) ? v / other(p)[1] : v;
const far = km => imperial() ? `${num(km / KM_MILE, km < 160 ? 1 : 0)} ${T('val_unit_mile')}` : `${num(km, km < 100 ? 1 : 0)} ${T('psa_unit_km')}`;
const speedText = v => written(PID.SPEED, v);
const volume = l => imperial() ? `${num(l / LITRES_GALLON, 2)} gal` : `${num(l, 2)} l`;
/** Consumo per strada: litri per 100 km, o miglia per gallone americano. */
const use = per100 => imperial() ? `${num(100 / KM_MILE * LITRES_GALLON / per100, 1)} mpg (US)` : `${num(per100, 1)} l/100 km`;
/** Elettriche: kWh per 100 km, o per 100 miglia. */
const energyUse = per100 => imperial() ? `${num(per100 * KM_MILE, 1)} kWh/100 mi` : `${num(per100, 1)} kWh/100 km`;
const lasting = s => { s = Math.round(s); const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60; return h ? `${h} h ${String(m).padStart(2, '0')} min` : m ? `${m} min ${String(s % 60).padStart(2, '0')} s` : `${s} s`; };
const clock = ms => { const s = Math.round(ms / 1000), p = n => String(n).padStart(2, '0'); return (s >= 3600 ? Math.floor(s / 3600) + ':' : '') + `${p(Math.floor(s / 60) % 60)}:${p(s % 60)}`; };
const when = ms => new Date(ms).toLocaleString(start.lang, {dateStyle: 'medium', timeStyle: 'short'});
/** Un numero scritto con la virgola o col punto; null se vuoto. */
const typed = s => { const v = parseFloat(String(s).trim().replace(',', '.')); return Number.isFinite(v) ? v : null; };

// ---- gli ultimi minuti, per il grafico dal vivo ----

const KEEP = 10 * 60_000;
const recent = {start: 0, series: {}, codes: [], gaps: []};
function remember() {
  if (state.status !== 'CONNECTED') { if (recent.start && recent.gaps.at(-1) !== recent.ms) recent.gaps.push(recent.ms); return; }
  recent.start ||= Date.now();
  const t = recent.ms = Date.now() - recent.start;
  for (const [id, v] of Object.entries(state.values)) {
    const [ts, vs] = recent.series[id] ||= [[], []];
    if (ts.length && vs.at(-1) === v && t - ts.at(-1) < 1000) continue;
    ts.push(t); vs.push(v);
    if (ts.length > 500 && ts[250] < t - KEEP) { ts.splice(0, 250); vs.splice(0, 250); }
  }
}

// ---- grafico: una striscia per valore, ognuna con la sua scala, e il tempo in comune ----

const LINE = '#FF9F43', GRID = '#ffffff18', INK = '#9AA4B1';
/** Posizione dell'ultimo elemento <= t. */
const upTo = (ts, t) => { let a = 0, b = ts.length; while (a < b) { const m = (a + b) >> 1; ts[m] <= t ? a = m + 1 : b = m; } return a - 1; };
const GAP = 15_000;  // due letture piu' lontane non si uniscono
class Strips {
  /** [data]: {series, codes, gaps, ms}; [range]() -> [inizio, fine] in ms; [seek](ms): clic sul grafico. */
  constructor(data, range, seek) {
    this.data = data; this.range = range; this.cursor = null;
    this.box = el('div', {className: 'strips'});
    this.box.onpointermove = e => { this.cursor = this.time(e); this.draw(); };
    this.box.onpointerleave = () => { this.cursor = null; this.draw(); };
    if (seek) this.box.onclick = e => seek(this.time(e));
    this.size = new ResizeObserver(() => this.draw());
    this.size.observe(this.box);
  }
  time(e) {
    const r = this.box.getBoundingClientRect(), [a, b] = this.range();
    return Math.min(b, Math.max(a, a + (e.clientX - r.left - 52) / (r.width - 62) * (b - a)));
  }
  show(ids) {
    this.ids = ids;
    this.box.replaceChildren(...ids.map(id => el('div', {className: 'strip'}, el('div', {}, el('b', {textContent: name(PID[id])}), el('span')), el('canvas'))), el('canvas', {className: 'times'}));
    this.draw();
  }
  draw() {
    if (!this.ids || !this.box.isConnected) return;
    const [a, b] = this.range(), X = (t, w) => 52 + (t - a) / Math.max(1, b - a) * (w - 62), at = this.cursor ?? this.mark;
    this.ids.forEach((id, k) => {
      const strip = this.box.children[k], p = PID[id], [ts, vs] = this.data.series[id] || [[], []], [x, w, h] = canvasOf(strip.lastChild);
      x.clearRect(0, 0, w, h);
      const from = Math.max(0, upTo(ts, a)), to = Math.min(ts.length - 1, upTo(ts, b) + 1);
      let lo = Infinity, hi = -Infinity;
      for (let i = from; i <= to; i++) { lo = Math.min(lo, vs[i]); hi = Math.max(hi, vs[i]); }
      const i = at == null ? ts.length - 1 : upTo(ts, at), fresh = i >= 0 && (at == null || at - ts[i] < GAP);
      strip.firstChild.lastChild.textContent = hi < lo ? '--' : written(p, fresh ? vs[i] : null);
      if (hi < lo) return;
      const least = {SPEED: 20, RPM: 1000}[id] || Math.max(10 ** -p.decimals * 4, Math.abs(hi) * 0.02);
      let bottom = lo, top = hi;
      if (hi - lo < least) { const m = (hi + lo) / 2; bottom = m - least / 2; top = m + least / 2; if (lo >= 0 && bottom < 0) { top -= bottom; bottom = 0; } }
      const Y = v => h - 7 - (v - bottom) / (top - bottom) * (h - 14);
      x.font = '11px "Segoe UI",sans-serif'; x.textAlign = 'right'; x.lineWidth = 1;
      for (const v of [bottom, top]) {
        x.strokeStyle = GRID; x.beginPath(); x.moveTo(52, Y(v)); x.lineTo(w - 10, Y(v)); x.stroke();
        x.fillStyle = INK; x.fillText(format(p, v), 46, Y(v) + 4);
      }
      x.save(); x.beginPath(); x.rect(52, 0, w - 62, h); x.clip();
      x.strokeStyle = LINE; x.lineWidth = 2; x.lineJoin = 'round'; x.beginPath();
      let gap = this.data.gaps.findIndex(g => g >= ts[from]), before = null;
      for (let i = from; i <= to; i++) {
        let broken = before == null || ts[i] - before > GAP;
        while (gap >= 0 && gap < this.data.gaps.length && this.data.gaps[gap] < ts[i]) { broken = true; gap++; }
        broken ? x.moveTo(X(ts[i], w), Y(vs[i])) : x.lineTo(X(ts[i], w), Y(vs[i]));
        before = ts[i];
      }
      x.stroke();
      for (const [t, c, fresh] of this.data.codes) if (fresh && t >= a && t <= b) {
        x.strokeStyle = Cluster.RED; x.lineWidth = 1; x.beginPath(); x.moveTo(X(t, w), 0); x.lineTo(X(t, w), h); x.stroke();
        if (!k) { x.fillStyle = '#fff'; x.textAlign = X(t, w) > w - 70 ? 'right' : 'left'; x.fillText(c, X(t, w) + (x.textAlign === 'left' ? 4 : -4), 12); }
      }
      if (at != null) {
        x.strokeStyle = '#ffffff90'; x.lineWidth = 1; x.beginPath(); x.moveTo(X(at, w), 0); x.lineTo(X(at, w), h); x.stroke();
        if (fresh) { x.fillStyle = LINE; x.strokeStyle = '#13181F'; x.lineWidth = 2; x.beginPath(); x.arc(X(at, w), Y(vs[i]), 4.5, 0, 7); x.fill(); x.stroke(); }
      }
      x.restore();
    });
    const [x, w] = canvasOf(this.box.lastChild), step = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 14400].map(s => s * 1000).find(s => (b - a) / s <= Math.max(3, w / 90)) || 28_800_000;
    x.clearRect(0, 0, w, 40); x.font = '11px "Segoe UI",sans-serif'; x.fillStyle = INK; x.textAlign = 'center';
    for (let t = Math.ceil(a / step) * step; t <= b; t += step) x.fillText(this.live ? new Date(this.data.start + t).toLocaleTimeString(start.lang) : clock(t), Math.min(w - 26, Math.max(26, X(t, w))), 14);
  }
}
/** I valori da vedere nel grafico, fino a 6. */
function chips(all, chosen, change) {
  const box = el('details', {className: 'chips'}, el('summary', {textContent: T('chart_choose')})), list = el('div');
  box.append(list);
  const fill = () => list.replaceChildren(...all.map(id => el('button', {textContent: name(PID[id]), className: chosen.includes(id) ? 'on' : '', ariaPressed: chosen.includes(id), onclick: () => {
    if (chosen.includes(id)) { if (chosen.length > 1) chosen.splice(chosen.indexOf(id), 1); } else if (chosen.length < 6) chosen.push(id); else return;
    api('save', {chart: chosen}); fill(); change();
  }})));
  fill();
  return box;
}

// ---- riproduzione sul cruscotto ----

let replay = null;
const replayValues = () => Object.fromEntries(Object.entries(replay.r.series).map(([id, [ts, vs]]) => { const i = upTo(ts, replay.t); return [id, i >= 0 && replay.t - ts[i] < GAP ? vs[i] : null]; }).filter(x => x[1] != null));
const replayMil = () => replay.r.codes.some(c => c[0] <= replay.t);
function play(r, at = 0) {
  replay = {r, t: at, speed: 1, on: true, last: performance.now()};
  const slider = el('input', {type: 'range', min: 0, max: r.ms, step: 100, ariaLabel: T('rec_play'), oninput: () => { replay.t = +slider.value; wake(); }}), time = el('span');
  const go = button(T('rec_pause'), () => { if (!replay.on && replay.t >= r.ms) replay.t = 0; replay.on = !replay.on; replay.last = performance.now(); wake(); });
  const speed = button('1×', () => { replay.speed = {1: 2, 2: 5, 5: 20, 20: 1}[replay.speed]; speed.textContent = replay.speed + '×'; });
  $('replay').replaceChildren(el('b', {textContent: T('rec_of', when(r.start))}), go, slider, time, speed, button(T('rec_close'), endReplay));
  $('replay').hidden = false; $('message').hidden = true;
  replay.paint = () => { slider.value = replay.t; time.textContent = `${clock(replay.t)} / ${clock(r.ms)}`; go.textContent = T(replay.on ? 'rec_pause' : 'rec_play'); };
  $('dialog').close();
  values(); wake();
}
function stepReplay(now) {
  if (replay.on) { replay.t = Math.min(replay.r.ms, replay.t + (now - replay.last) * replay.speed); if (replay.t >= replay.r.ms) replay.on = false; }
  replay.last = now;
  replay.paint();
  if (now - (replay.tiles || 0) > 250) { replay.tiles = now; values(); }
  return replay.on;
}
function endReplay() { replay = null; $('replay').hidden = true; keys.values = ''; show(); }

// ---- finestra degli strumenti ----

let tab = 'trips', onState = null;
const input = (label, value, more = {}) => { const i = el('input', {value: value ?? '', spellcheck: false, ...more}); return [el('label', {}, el('small', {textContent: label}), i), i]; };
const form = (title, fields, go, extra) => modal('picker', done => [el('h1', {textContent: title}), el('div', {className: 'list'}, ...fields.map(f => f[0])),
  el('div', {className: 'end'}, extra && button(extra[0], () => done(extra[1]), 'danger'), button(T('obd_cancel'), () => done()), button(go, () => done(fields.map(f => f[1].value)), 'strong'))]);

function tools(which) {
  if (which) tab = which;
  const TABS = {trips: 'rec_title', chart: 'chart_title', alerts: 'alerts_title', upkeep: 'upkeep_title', faultlog: 'fh_title', battery: 'bat_title', sheet: 'rp_title', charging: 'charge_title', terminal: 'terminal_title', hud: 'hud_title'};
  const bar = el('div', {className: 'tabs', role: 'tablist'}), page = el('div', {className: 'page'});
  const open = k => {
    if (k === 'hud') { $('dialog').close(); return hud(); }
    tab = k; onState = null;
    bar.replaceChildren(...Object.entries(TABS).map(([i, t]) => el('button', {textContent: T(t), role: 'tab', ariaSelected: i === k, className: i === k ? 'on' : '', onclick: () => open(i)})));
    page.replaceChildren();
    ({trips, chart, alerts, upkeep, faultlog, battery, sheet, charging, terminal})[k](page);
  };
  refreshSettings = null;
  const closed = modal('dialog', done => [bar, page, el('div', {className: 'end'}, button(T('win_close'), () => done(), 'strong'))]);
  $('dialog').className = 'wide';
  open(tab);
  closed.then(() => { onState = null; });
}

// Viaggi

const cost = r => r.litres != null && r.price ? num(r.litres * r.price, 2) + ' ' + (start.currency || '') : '';
const per100 = r => r.litres != null && r.km >= 0.5 ? use(r.litres / r.km * 100) : '';
async function trips(page) {
  const head = el('div'), list = el('div', {className: 'list'});
  page.append(line(T('rec_hint')), head, list);
  const top = () => {
    const on = state.recording.on;
    head.replaceChildren(el('div', {className: 'pair'}, button(on ? T('rec_stop') : T('rec_start'), () => api('record', {on: !on}), on ? 'danger' : 'strong'),
      button(`${T('rec_auto')}: ${T(state.record ? 'win_yes' : 'win_no')}`, () => api('save', {record: !state.record}), state.record ? 'on' : ''),
      button(T('rec_import'), bring)),
      line(state.recording.problem ? T('rec_problem_write') : on ? `● ${T('rec_now')}${state.recording.start ? ' · ' + clock(Date.now() - state.recording.start) : ''}` : T('rec_auto_sub'), state.recording.problem || on ? 'bad' : ''));
  };
  const fill = async () => {
    const all = await api('recordings');
    if (!list.isConnected) return;
    const total = all.filter(r => r.car !== 'sim'), sum = k => total.reduce((n, r) => n + (r[k] || 0), 0), burnt = total.filter(r => r.litres != null);
    list.replaceChildren(...(all.length ? [] : [line(T('rec_none'))]),
      total.length > 1 ? row(T('rec_total'), [far(sum('km')), lasting(sum('moving')), burnt.length && volume(sum('litres')), burnt.length && total.some(r => r.price) && cost({litres: total.reduce((n, r) => n + (r.litres || 0) * r.price, 0), price: 1})].filter(Boolean).join(' · ')) : '',
      ...all.map(r => el('button', {onclick: () => trip(page, r)}, el('b', {textContent: `${when(r.start)}${r.keep ? ' ★' : ''}`}),
        el('small', {textContent: [r.car === 'sim' && T('rec_sim'), lasting(r.ms / 1000), far(r.km), per100(r), cost(r), r.newCodes && plural2(r.newCodes)].filter(Boolean).join(' · ')}))),
      line(T('rec_rule', 200)));
  };
  const bring = async () => {
    const {got} = await api('import'), n = k => got.filter(g => g === k).length;
    if (!got.length) return;
    toast([n('done') && T('rec_imported', n('done')), n('already') && T('rec_import_dup', n('already')), n('bad') && T('rec_import_bad', n('bad'))].filter(Boolean).join(' · '));
    fill();
  };
  const plural2 = n => `${T('rec_codes')}: ${n}`;
  let was = null;
  onState = () => { top(); if (was !== state.recording.on) { was = state.recording.on; fill(); } };
  onState();
}

async function trip(page, item) {
  onState = null;
  let r;
  try { r = await api('recording', {name: item.name}); } catch { return toast(T('rec_unreadable')); }
  const t = {...r.trip, price: r.price}, all = Object.keys(r.series), chosen = state.chart.filter(i => all.includes(i));
  if (!chosen.length) chosen.push(...all.slice(0, 3));
  let view = [0, r.ms];
  const strips = new Strips(r, () => view, ms => play(r, ms));
  // La rotella ingrandisce attorno al puntatore; con Maiusc scorre.
  strips.box.addEventListener('wheel', e => {
    if (!e.ctrlKey && !e.shiftKey) return;
    e.preventDefault();
    const [a, b] = view, at = strips.time(e), d = e.deltaY || e.deltaX, k = e.shiftKey ? 1 : d > 0 ? 1.25 : 0.8, wide = Math.min(r.ms, Math.max(5000, (b - a) * k));
    let from = e.shiftKey ? a + Math.sign(d) * (b - a) * 0.15 : at - (at - a) * wide / (b - a);
    from = Math.min(r.ms - wide, Math.max(0, from));
    view = [from, from + wide];
    strips.draw();
  }, {passive: false});
  const zoom = k => { const m = (view[0] + view[1]) / 2, w = Math.min(r.ms, Math.max(5000, (view[1] - view[0]) * k)), a = Math.min(r.ms - w, Math.max(0, m - w / 2)); view = [a, a + w]; strips.draw(); };
  const tile = (k, v) => v && el('div', {className: 'tile'}, el('small', {textContent: T(k)}), el('b', {textContent: v}));
  const keep = button('', async () => { item.keep = !item.keep; await api('keep', {name: item.name, on: item.keep}); keep.className = item.keep ? 'on' : ''; });
  keep.textContent = '★ ' + T('rec_keep'); keep.className = item.keep ? 'on' : '';
  page.replaceChildren(el('div', {className: 'bar'}, button('‹ ' + T('rec_title'), () => { page.replaceChildren(); trips(page); }), el('b', {textContent: when(r.start)})),
    el('div', {className: 'tiles'}, ...[tile('trip_distance', far(t.km)), tile('trip_moving', lasting(t.moving)), tile('trip_still', t.still >= 1 && lasting(t.still)), tile('trip_average', speedText(t.average)), tile('trip_max', speedText(t.max)),
      tile('trip_fuel', t.litres != null && volume(t.litres)), tile('trip_use', per100(t)), tile('trip_energy', t.energy >= 0.05 && `${num(t.energy, 1)} kWh`), tile('trip_energy_use', t.energy >= 0.05 && t.km >= 0.5 && energyUse(t.energy / t.km * 100)), tile('trip_cost', cost(t)), tile('rec_100', t.to100 && T('rec_100_value', num(t.to100[0], 1), num(t.to100[1], 1)))].filter(Boolean)),
    t.litres == null ? t.energy == null && line(T('trip_no_fuel')) : r.series.FUEL_RATE || r.series.FUEL_MASS ? '' : line(T('trip_estimate')),
    ...r.codes.map(([at, c, fresh]) => row(c, fresh ? T('rec_code_new', new Date(r.start + at).toLocaleTimeString(start.lang)) : T('rec_code_old'), fresh ? 'bad' : '')),
    el('div', {className: 'bar'}, button(T('rec_play'), () => play(r), 'strong'), button('−', () => zoom(2)), button('+', () => zoom(0.5)), keep, button(T('rec_export'), save), button(T('rec_send'), send), button(T('hist_delete'), remove, 'danger')),
    strips.box, chips(all, chosen, () => strips.show(chosen)));
  strips.show(chosen);
  async function save() {
    try {
      const {file} = await api('csv', {name: item.name, headers: [T('rec_csv_date'), T('rec_csv_time'), T('rec_csv_sec'), T('rec_codes')], names: Object.fromEntries(all.map(i => [i, `${name(PID[i])}${isTemp(PID[i]) ? ' (°C)' : PID[i].unit !== 'val_unit_none' ? ` (${T(PID[i].unit)})` : ''}`]))});
      if (file) toast(T('win_saved', file));
    } catch { toast(T('rec_export_error')); }
  }
  async function send() {
    try { const {file} = await api('send', {name: item.name}); if (file) toast(T('win_saved', file)); } catch { toast(T('rec_export_error')); }
  }
  async function remove() {
    if (!await confirm2(T('rec_delete'), T('rec_delete_ask'), T('hist_delete'), true)) return;
    await api('forget', {name: item.name});
    page.replaceChildren(); trips(page);
  }
}

// Grafico dal vivo

function chart(page) {
  const all = state.supported || Object.keys(recent.series), chosen = state.chart.filter(i => PID[i]);
  let minutes = 2;
  const strips = new Strips(recent, () => { const b = recent.ms || 0; return [b - minutes * 60_000, b]; });
  strips.live = true;
  const spans = el('div', {className: 'bar'}), fill = () => spans.replaceChildren(...[1, 2, 5, 10].map(m => button(T('chart_minutes', m), () => { minutes = m; fill(); strips.draw(); }, m === minutes ? 'on' : '')));
  fill();
  page.append(spans, state.status === 'CONNECTED' ? '' : line(T('obd_values_wait')), strips.box, all.length ? chips(all, chosen, () => strips.show(chosen)) : '');
  strips.show(chosen);
  onState = () => { if (strips.cursor == null) strips.draw(); };
}

// Avvisi

function alerts(page) {
  const fill = () => {
    const set = state.alerts, change = (id, v) => { const next = {...state.alerts}; v ? next[id] = v : delete next[id]; return api('save', {alerts: next}); };
    const edit = async id => {
      const p = PID[id], [lo, hi] = set[id] || [null, null], text = v => v == null ? '' : format(p, v);
      const v = await form(name(p), [input(`${T('alerts_min')} (${unit(p)})`, text(lo), {inputMode: 'decimal'}), input(`${T('alerts_max')} (${unit(p)})`, text(hi), {inputMode: 'decimal'})], T('obd_save'), set[id] && [T('hist_delete'), 'none']);
      if (!v) return;
      const n = v === 'none' ? [null, null] : v.map(x => { const y = typed(x); return y == null ? null : back(p, y); });
      change(id, n[0] == null && n[1] == null ? null : n);
    };
    const free = common.pids.filter(p => !(p.id in set) && (!state.supported || state.supported.includes(p.id)));
    page.replaceChildren(line(T('alerts_hint')), el('div', {className: 'list'}, ...Object.entries(set).filter(([id]) => PID[id]).map(([id, [lo, hi]]) => el('button', {onclick: () => edit(id)}, name(PID[id]),
      el('small', {textContent: [lo != null && `${T('alerts_min')} ${written(PID[id], lo)}`, hi != null && `${T('alerts_max')} ${written(PID[id], hi)}`].filter(Boolean).join(' · ')}))), Object.keys(set).length ? '' : line(T('alerts_none'))),
      el('div', {className: 'pair', style: 'margin-top:10px'}, button(T('alerts_add'), async () => { const v = await pick(T('alerts_add'), free.map(name), {none: T('obd_cancel')}); if (v) edit(free.find(p => name(p) === v).id); }, 'strong'),
        button(`${T('alerts_sound')}: ${T(state.sound ? 'win_yes' : 'win_no')}`, () => api('save', {sound: !state.sound}), state.sound ? 'on' : '')));
  };
  let was = '';
  onState = () => { const k = JSON.stringify([state.alerts, state.sound, state.supported, symbol(), imperial()]); if (k !== was) { was = k; fill(); } };
  onState();
}
const alertText = a => a[0] === 'code' ? T('alerts_code', a[1]) : T(a[3] === 'low' ? 'alerts_low' : 'alerts_high', name(PID[a[0]]), written(PID[a[0]], a[1]), written(PID[a[0]], a[2]));

// Manutenzione

/** Quanto manca: {km, days}, null dove non si sa. */
function due(u, km, today = Date.now()) {
  const left = u.everyKm && km ? u.lastKm + u.everyKm - km : null, d = u.everyMonths && u.lastDate ? new Date(u.lastDate + 'T12:00') : null;
  if (d) { const day = d.getDate(); d.setDate(1); d.setMonth(d.getMonth() + u.everyMonths); d.setDate(Math.min(day, new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate())); }
  return {km: left, date: d && !isNaN(d) ? d : null, over: left != null && left <= 0 || d && d <= today, near: left != null && left < 1500 || d && d - today < 30 * 864e5};
}
function upkeep(page) {
  const fill = () => {
    const k = imperial() ? KM_MILE : 1, u = T(imperial() ? 'val_unit_mile' : 'psa_unit_km'), show = v => v ? String(Math.round(v / k)) : '';
    const c = state.car, all = c?.upkeep || [], put = upkeep => api('car', {upkeep});
    const edit = async i => {
      const x = all[i] || {lastKm: c?.km || 0, lastDate: new Date().toLocaleDateString('sv')};
      const v = await form(x.name || T('upkeep_add'), [input(T('upkeep_name'), x.name), input(T('upkeep_every_km', u), show(x.everyKm), {inputMode: 'numeric'}), input(T('upkeep_every_months'), x.everyMonths || '', {inputMode: 'numeric'}),
        input(T('upkeep_last_km', u), show(x.lastKm), {inputMode: 'numeric'}), input(T('upkeep_last_date'), x.lastDate, {type: 'date'})], T('obd_save'), all[i] && [T('hist_delete'), 'none']);
      if (!v) return;
      const next = [...all];
      if (v === 'none') next.splice(i, 1);
      else if (!v[0].trim()) return;
      else next[i ?? all.length] = {name: v[0].trim(), everyKm: (typed(v[1]) || 0) * k, everyMonths: Math.round(typed(v[2]) || 0), lastKm: (typed(v[3]) || 0) * k, lastDate: v[4]};
      put(next);
    };
    const [label, km] = input(T('upkeep_km', u), show(c?.km), {inputMode: 'numeric', onchange: () => api('car', {km: (typed(km.value) || 0) * k})});
    page.replaceChildren(line(T('upkeep_hint')), label, el('div', {className: 'list'}, ...all.map((x, i) => {
      const d = due(x, c.km), text = d.over ? T('upkeep_over') : [d.km != null && T('upkeep_left', far(d.km)), d.date && T('upkeep_by', d.date.toLocaleDateString(start.lang, {dateStyle: 'medium'}))].filter(Boolean).join(' · ') || T('upkeep_unknown');
      return el('button', {onclick: () => edit(i)}, x.name, el('small', {textContent: text, className: d.over ? 'bad' : d.near ? 'wait' : ''}));
    })), el('div', {className: 'buttons'}, button(T('upkeep_add'), () => edit(), 'strong')));
  };
  let was = '';
  onState = () => { const now = JSON.stringify([state.car?.id, state.car?.km, state.car?.upkeep, imperial()]); if (now !== was) { was = now; fill(); } };
  onState();
}

// Terminale, solo lettura: il motore rifiuta tutto il resto

let said = '';
async function charging(page) {
  const box = el('div', {className: 'list'}, line(T('charge_wait')));
  page.append(line(T('charge_hint')), box);
  const {rows} = await api('charging');
  if (!box.isConnected) return;
  const told = (name, p) => p.map(([kw, v]) => kw ? T('charge_from', num(kw, 0), num(v, 2)) : `${name} ${num(v, 2)} €`);
  box.replaceChildren(...(rows ? rows.map(r => row(r.name, [...told('AC', r.ac), ...told('DC', r.dc), r.app && T('charge_app', r.app), new Date(r.day + 'T12:00').toLocaleDateString(start.lang)].filter(Boolean).join(' · '))) : [line(T('charge_none'))]));
}

function terminal(page) {
  const out = el('pre', {textContent: said, tabIndex: 0}), i = el('input', {placeholder: '010C', spellcheck: false, maxLength: 12, ariaLabel: T('terminal_title')});
  const send = async e => {
    e.preventDefault();
    const cmd = i.value.trim().toUpperCase();
    if (!cmd) return;
    i.select();
    const {lines} = await api('raw', {cmd});
    said += `> ${cmd}\n${lines == null ? T('terminal_refused') : lines.length ? lines.join('\n') : T('terminal_none')}\n\n`;
    said = said.slice(-20_000);
    out.textContent = said; out.scrollTop = out.scrollHeight;
  };
  page.append(line(T('terminal_hint')), out, el('form', {className: 'two', onsubmit: send}, i, button(T('terminal_send'), null, 'strong')));
  page.lastChild.style.gridTemplateColumns = '1fr auto';
  i.focus();
}

// Riflesso sul parabrezza

function hud() {
  document.documentElement.classList.add('mirror');
  if (!document.documentElement.classList.contains('full')) full();
  toast(T('hud_hint'));
}
