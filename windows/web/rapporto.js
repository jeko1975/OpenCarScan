// Storico dei guasti, batteria nel tempo e rapporto in PDF. Gemello di FaultText.kt, BatteryText.kt, ReportContent.kt e ReportLayout.kt.
'use strict';

const dayAt = s => new Date(s * 1000).toLocaleDateString(start.lang, {dateStyle: 'medium'}), timeAt = s => when(s * 1000);
/** Un giorno contato dal 1970, com'e' nello storico della batteria. */
const dayNumber = (n, style = {dateStyle: 'medium'}) => new Date(n * 864e5).toLocaleDateString(start.lang, {...style, timeZone: 'UTC'});
const kmLabel = km => `${Math.round(imperial() ? km / KM_MILE : km).toLocaleString(start.lang)} ${imperial() ? 'mi' : 'km'}`;
const kmText = o => o && (o[1] ? T('fh_km_about', kmLabel(o[0])) : kmLabel(o[0]));
const dots = (...parts) => parts.filter(Boolean).join(' · ');
const v2 = v => num(v, 2);

// ---- parole dello storico ----

const KINDS = {stored: 'fh_kind_stored', pending: 'fh_kind_pending', maker: 'obd_diag_maker', permanent: 'fh_kind_permanent'};
const firstSeen = r => T(r.before ? 'fh_first_new' : 'fh_first_seen', dayAt(r.first));
const returned = r => r.returns > 0 && plural('fh_returns', r.returns);
const afterClear = r => r.cleared && (r.after?.[0] === 'back' ? T('fh_after_back', dayAt(r.cleared), dayAt(r.after[1])) : T(r.after ? 'fh_after_still' : r.unchecked ? 'fh_after_unknown' : 'fh_after_none', dayAt(r.cleared)));
const faultBrief = r => dots(firstSeen(r), returned(r), afterClear(r));
const faultStatus = r => r.present.length ? Object.keys(KINDS).filter(k => r.present.includes(k)).map(k => T(KINDS[k])).join(', ') : r.unchecked ? T('fh_is_cleared')
  : T('fh_gone_on', dayAt(r.events.findLast(e => e[0] === 'gone')?.[1] ?? Math.max(...Object.values(r.kinds).map(k => k.at))));
/** Prima quelli che ci sono (i solo «in attesa» dopo quelli confermati), poi i piu' recenti. */
const faultOrder = log => { const only = r => r.active && r.present.join() === 'pending'; return Object.entries(log.faults).map(([code, r]) => ({code, ...r})).sort((a, b) => b.active - a.active || only(a) - only(b) || b.last - a.last || (a.code < b.code ? -1 : 1)); };
const lastFull = (log, kind) => Math.max(0, ...Object.values(log.reads[kind] || {}));
const freezeRows = values => common.pids.filter(p => !p.did && values[p.pid] != null).map(p => [name(p), written(p, values[p.pid])]);
const pauseText = m => m < 60 ? T('hist_dur_min', m) : m < 2880 ? T('hist_dur_h', Math.floor(m / 60), m % 60) : T('hist_dur_d', Math.floor(m / 1440), Math.floor(m % 1440 / 60));
const trendText = t => ({drop: () => T('bat_drop', t.days, v2(t.volts), t.readings), hybrid: () => T('bat_hybrid'), old: () => T('bat_old', 14), few: () => T('bat_few', 5, t.readings), stable: () => T('bat_stable', 60)})[t.kind]();

// ---- pagine ----

const bigRow = (title, lines, cls, onclick) => el(onclick ? 'button' : 'div', {className: 'big', onclick}, el('b', {textContent: title, className: cls || ''}), ...lines.filter(Boolean).map(t => el('small', {textContent: t})));
const keepSwitch = (key, on, off) => { const b = button('', async () => { state[key] = !state[key]; fill(); await api('save', {[key]: state[key]}); }), fill = () => { b.className = state[key] ? 'on' : ''; b.replaceChildren(`${T('bat_keep')}: ${T(state[key] ? 'win_yes' : 'win_no')}`, el('small', {textContent: ' · ' + T(state[key] ? on : off)})); }; fill(); return b; };
const forget = (what, ask, again) => button(T('bat_clear'), async () => { if (await confirm2(T('bat_clear'), T(ask), T('hist_delete'), true)) { await api('history_clear', {what}); again(); } }, 'danger');

async function faultlog(page) {
  const h = await api('history');
  if (!page.isConnected) return;
  const all = faultOrder(h.log), read = lastFull(h.log, 'stored');
  const again = () => { page.replaceChildren(); faultlog(page); };
  const list = (title, some) => some.length ? [el('h2', {textContent: T(title)}), el('div', {className: 'list'}, ...some.map(r =>
    bigRow(r.code, [h.names[r.code], faultBrief(r), faultStatus(r)], !r.active ? 'off' : r.returns || r.after ? 'bad' : 'wait', () => faultDetail(page, h, r, again))))] : [];
  page.replaceChildren(h.sim ? line(T('hist_sim')) : '', all.length ? '' : line(read ? T('fh_none_seen', timeAt(read)) : T('fh_empty')),
    ...list('fh_active', all.filter(r => r.active)), ...list('fh_past', all.filter(r => !r.active)), all.length && read ? line(T('fh_read_at', timeAt(read))) : '',
    el('h2', {textContent: T('fh_how')}), keepSwitch('faultHistory', 'fh_keep_on', 'fh_keep_off'), line(T('fh_how_text')),
    all.length || read ? forget('faults', 'fh_clear_ask', again) : '');
}
function faultDetail(page, h, r, again) {
  const stamp = (at, km) => dots(timeAt(at), kmText(km)), f = h.log.freeze[r.code], values = f && freezeRows(f.values);
  const color = {gone: 'ok', still: 'bad', back: 'bad', cleared: ''}, note = {new: r.before && T('fh_before', timeAt(r.before)), seen: T('fh_seen_note'), still: T('fh_still_note')};
  page.replaceChildren(el('div', {className: 'bar'}, button('‹ ' + T('fh_title'), again), el('b', {textContent: r.code}), button(T('fh_search'), () => api('search', {code: r.code}))), plain(h.names[r.code] || ''),
    el('h2', {textContent: T('fh_status')}), ...Object.keys(KINDS).filter(k => r.kinds[k]).map(k => row(T(KINDS[k]), T('fh_state_at', T('fh_is_' + r.kinds[k].is), timeAt(r.kinds[k].at)), r.kinds[k].is === 'present' ? 'wait' : 'off')),
    el('h2', {textContent: T('fh_timeline')}), el('div', {className: 'list'}, r.active ? bigRow(T('fh_last'), [stamp(r.last, r.lastKm)], 'wait') : '',
      ...[...r.events].reverse().map(([e, at, km]) => bigRow(T('fh_ev_' + e), [stamp(at, km), note[e]], color[e] ?? 'wait'))), returned(r) ? line(returned(r)) : '',
    ...(values?.length ? [el('h2', {textContent: T('obd_diag_freeze')}), line(T('fh_freeze_read', timeAt(f.at))), ...values.map(v => row(...v))] : []));
}

const SERIES = [['#338CED', 'bat_rest', 1], ['#E76624', 'bat_charge', 2]];
let period = 90;
async function battery(page) {
  const h = await api('history');
  if (!page.isConnected) return;
  const b = h.battery, again = () => { page.replaceChildren(); battery(page); }, out = [h.sim ? line(T('hist_sim')) : ''];
  if (!b.days.length) out.push(line(T(b.trend.kind === 'hybrid' ? 'bat_hybrid' : 'bat_empty')));
  else out.push(el('h2', {textContent: T('bat_trend')}), plain(trendText(b.trend), {drop: 'wait', stable: 'ok'}[b.trend.kind] || 'off'), b.trend.kind === 'drop' ? line(T('bat_drop_note')) : '', ...batteryChart(b), line(T(b.source === 'e' ? 'bat_src_ecu' : 'bat_src_adapter')));
  if (b.starts.length) out.push(el('h2', {textContent: T('bat_starts')}), el('div', {className: 'list'}, ...b.starts.map(i => {
    const v = i.volts[b.source] || {}, rest = v.rest && v2(v.rest);
    return bigRow(timeAt(i.start), [!rest ? T(i.offCharging ? 'bat_rest_charging' : 'bat_rest_missing') : i.pause == null ? T('bat_rest_unknown', rest) : T(i.rested ? 'bat_rest_v' : 'bat_rest_short', rest, pauseText(i.pause)),
      v.low && T('bat_low_v', v2(v.low)), v.charge ? T('bat_charge_v', v2(v.charge)) : T('bat_charge_missing')]);
  })));
  page.replaceChildren(...out, el('h2', {textContent: T('bat_how')}), keepSwitch('batteryHistory', 'bat_keep_on', 'bat_keep_off'), line(T('bat_how_text')), b.starts.length ? forget('battery', 'bat_clear_ask', again) : '');
}
/** Tensioni giorno per giorno, stessa scala per tutte e due le serie; i giorni senza misura restano vuoti. */
function batteryChart(b) {
  const said = el('p', {className: 'legend'}), c = el('canvas', {className: 'volts'}), spans = el('div', {className: 'bar'});
  let picked = null, days = [], from = 0, to = 1;
  const draw = () => {
    if (!c.isConnected) return;
    const [x, w, h] = canvasOf(c), all = days.flatMap(d => [d[1], d[2]]).filter(v => v != null);
    let low = Math.floor(((all.length ? Math.min(...all) : 12) - 0.2) * 2) / 2, high = Math.ceil(((all.length ? Math.max(...all) : 14.5) + 0.2) * 2) / 2;
    if (high - low < 1.5) low = high - 1.5;
    const X = d => 48 + (w - 62) * (d - from) / (to - from), Y = v => h - 26 - (h - 38) * (v - low) / (high - low);
    c.at = px => days.reduce((a, d) => !a || Math.abs(X(d[0]) - px) < Math.abs(X(a[0]) - px) ? d : a, null);
    x.clearRect(0, 0, w, h); x.font = '11px "Segoe UI",sans-serif'; x.lineWidth = 1;
    for (let g = low; g <= high + 1e-6; g += high - low > 3 ? 1 : 0.5) { x.strokeStyle = GRID; x.beginPath(); x.moveTo(44, Y(g)); x.lineTo(w - 12, Y(g)); x.stroke(); x.fillStyle = INK; x.textAlign = 'right'; x.fillText(num(g, 1), 38, Y(g) + 4); }
    const short = {day: 'numeric', month: 'short'};
    x.textAlign = 'left'; x.fillText(dayNumber(from, short), 44, h - 6); x.textAlign = 'right'; x.fillText(dayNumber(to, short), w - 12, h - 6);
    if (picked) { x.strokeStyle = '#ffffff99'; x.beginPath(); x.moveTo(X(picked[0]), 12); x.lineTo(X(picked[0]), h - 26); x.stroke(); }
    for (const [color, , k] of [...SERIES].reverse()) {
      const p = days.filter(d => d[k] != null);
      x.strokeStyle = x.fillStyle = color; x.lineWidth = 2; x.lineJoin = 'round'; x.beginPath();
      // Un vuoto di piu' di due settimane non si unisce: in mezzo non si sa.
      p.forEach((d, i) => !i || d[0] - p[i - 1][0] > 14 ? x.moveTo(X(d[0]), Y(d[k])) : x.lineTo(X(d[0]), Y(d[k])));
      x.stroke();
      for (const d of p) { x.beginPath(); x.arc(X(d[0]), Y(d[k]), (p.length > 60 ? 2 : 4) * (d === picked ? 1.6 : 1), 0, 7); x.fill(); }
    }
    said.replaceChildren(picked ? dayNumber(picked[0]) + '   ' : '', ...SERIES.flatMap(([color, label, k]) => [el('span', {textContent: '● ', style: `color:${color}`}), T(label) + (picked ? ` ${picked[k] ? v2(picked[k]) + ' V' : '–'}` : '') + '   ']));
  };
  const show = () => {
    to = b.today; from = period ? to - period + 1 : Math.min(b.days[0][0], to - 7); days = b.days.filter(d => d[0] >= from); picked = null;
    spans.replaceChildren(...[30, 90, 0].map(p => button(p ? T('hist_days', p) : T('hist_all'), () => { period = p; show(); }, p === period ? 'on' : '')));
    draw();
  };
  c.onpointermove = e => { picked = c.at?.(e.offsetX); draw(); };
  c.onpointerleave = () => { picked = null; draw(); };
  new ResizeObserver(draw).observe(c);
  show();
  return [el('h2', {textContent: T('chart_title')}), said, c, spans];
}

// ---- cosa va nel rapporto ----

const PAPER = {text: '#1B1F24', muted: '#5B6570', accent: '#9A4B00', bad: '#B3261E', good: '#1B6E3C', rule: '#C9CED4', shade: '#F1F3F5'};
/** Blocchi del rapporto. [h]: gli storici; [check]: il controllo rapido di adesso, null ad auto scollegata; il telaio solo con [vin]. */
function reportBlocks(h, {vin = false, check = null, now = Date.now() / 1000} = {}) {
  const {log, battery: b, car} = h, out = [], add = (type, x) => out.push({type, ...x});
  const heading = text => add('heading', {text}), field = (label, value, color) => add('field', {label, value, color}), text = (text, color, style = 'body') => add('text', {text, color, style}), small = t => text(t, 'muted', 'small');
  const cell = (text, color = 'text') => ({text, color});
  /** Esito dell'ultima lettura; [full] = quando e' riuscita per intero l'ultima volta. */
  const result = (key, full, ok) => {
    const t = log.tries[key];
    if (!t) return cell(T('rp_never'), 'bad');
    if (t.full) return ok();
    return cell((PROBLEM[t.is] ? T(PROBLEM[t.is]) : T('obd_diag_partial')) + (full ? '\n' + T('rp_last_full', timeAt(full)) : ''), t.is === 'unsupported' ? 'muted' : 'bad');
  };
  add('title', {text: T('rp_title')});
  if (h.sim) text(T('rp_sim'), 'bad', 'strong');

  // Auto. Il nome non si scrive se contiene il telaio.
  if (car) {
    const flat = s => s.toUpperCase().replace(/[^\p{L}\p{N}]/gu, ''), code = flat(car.vin || ''), own = car.name.trim(), called = own && (code.length < 4 || !flat(own).includes(code)) ? own : '';
    const model = [h.make, car.model, h.year || ''].filter(Boolean).join(' ');
    if (called || !model) field(T('rp_car'), called || T('car_unnamed'));
    if (model) field(T('rp_model'), model);
    if (vin && car.vin) field(T('rp_vin'), car.vin);
  }
  field(T('km_title'), !car?.km ? T('rp_km_unknown') : car.kmAt ? T(car.kmRead ? 'km_from_car' : 'km_by_hand', kmLabel(car.km), dayAt(car.kmAt)) : kmLabel(car.km), car?.km ? 'text' : 'muted');
  field(T('rp_date'), timeAt(now));

  if (check) {
    const ink = ['good', 'accent', 'bad'], worst = check[0]?.level || 0;
    heading(T('qc_title'));
    text(T(VERDICT[worst]), ink[worst], 'strong');
    for (const f of check) text((f.level ? '! ' : '') + quickText(f).slice(3), f.level ? ink[f.level] : 'text');
  }

  // Cosa si e' letto
  const line3 = (label, key, full, ok) => [cell(label), result(key, full, ok), cell(log.tries[key] ? timeAt(log.tries[key].at) : '—', 'muted')];
  const kind = (label, k) => line3(T(label), k, lastFull(log, k), () => { const n = Object.values(log.faults).filter(r => r.present.includes(k)).length; return n ? cell(plural('rp_codes', n)) : cell(T('obd_diag_no_codes'), 'good'); });
  const ready = log.ready, done = (ready?.clear || []).filter(e => e.done.length), frozen = Object.entries(log.freeze);
  heading(T('rp_readings'));
  add('table', {head: ['rp_col_reading', 'rp_col_result', 'rp_col_when'].map(k => T(k)), weights: [1.25, 1.5, 0.95], rows: [
    line3(T('obd_mil'), 'ready', ready?.at, () => ready?.mil == null ? cell(T('rp_never'), 'bad') : ready.mil ? cell(T('obd_mil_on'), 'bad') : cell(T('obd_mil_off'))),
    kind('rp_r_stored', 'stored'), ...(h.psa ? [kind('obd_diag_maker', 'maker')] : []), kind('rp_r_pending', 'pending'), kind('rp_r_permanent', 'permanent'),
    line3(T('obd_diag_freeze'), 'freeze', 0, () => cell(T(frozen.length ? 'rp_read' : 'obd_diag_freeze_none'))),
    line3(T('obd_diag_readiness'), 'ready', ready?.at, () => cell(T(done.length ? 'rp_read' : 'obd_diag_readiness_none')))]});
  small(T('rp_dates'));

  // Guasti
  const all = faultOrder(log), on = all.filter(r => r.active), off = all.filter(r => !r.active), read = lastFull(log, 'stored');
  const fault = (r, color) => {
    const ecus = [...new Set(Object.values(r.kinds).flatMap(k => k.ecus))].filter(Boolean).sort();
    add('fault', {code: r.code, status: faultStatus(r), color, text: h.names[r.code] || '', notes: [dots(firstSeen(r), kmText(r.firstKm)), r.before && T('fh_before', timeAt(r.before)), dots(T('rp_last_seen', timeAt(r.last)), kmText(r.lastKm)),
      dots(returned(r), afterClear(r)), ecus.length && T('obd_diag_ecu', ecus.join(', '))].filter(Boolean)});
  };
  heading(T('fh_active'));
  if (!on.length) read ? text(T('rp_none', timeAt(read)), 'good') : text(T('rp_unknown'), 'bad');
  for (const r of on) fault(r, 'bad');
  if (off.length) { heading(T('fh_past')); for (const r of off) fault(r, 'muted'); }

  // Dati salvati al guasto, nell'ordine dei codici
  heading(T('obd_diag_freeze'));
  const order = all.map(r => r.code), at = c => order.includes(c) ? order.indexOf(c) : order.length, kept = frozen.map(([c, f]) => [c, f, freezeRows(f.values)]).filter(f => f[2].length).sort((x, y) => at(x[0]) - at(y[0]));
  if (!kept.length) { const c = result('freeze', 0, () => cell(T('obd_diag_freeze_none'))); text(c.text, c.color); }
  for (const [c, f, rows] of kept) add('values', {title: T('obd_diag_freeze_code', c), note: T('fh_freeze_read', timeAt(f.at)), pairs: rows});

  // Batteria di trazione: per chi compra o vende un'elettrica usata
  const e = log.ev.at(-1);
  if (e) {
    const v = i => e.values[i], one = (i, color) => v(i) != null && field(name(PID[i]), written(PID[i], v(i)), color), soh = v('EV_SOH'), old = log.ev.find(x => x.values.EV_SOH != null), volts = Object.entries(e.cells).map(([n, x]) => [+n, x]);
    heading(T('rp_ev'));
    one('EV_SOH', soh >= 80 ? 'good' : soh >= 70 ? 'accent' : 'bad');
    if (soh != null && e.at - old.at > 30 * 86_400) field(T('rp_ev_before'), dots(written(PID.EV_SOH, old.values.EV_SOH), dayAt(old.at), kmText(old.km)));
    ['EV_SOC', 'EV_RANGE', 'EV_VOLTAGE'].forEach(i => one(i));
    if (volts.length) field(T('cells_title'), cellsText(volts)); else ['EV_CELL_MIN', 'EV_CELL_MAX', 'EV_CELL_DELTA'].forEach(i => one(i));
    ['EV_TEMP', 'EV_TEMP_MIN', 'EV_TEMP_MAX', 'EV_ENERGY_IN', 'EV_ENERGY_OUT'].forEach(i => one(i));
    // Da nuova: energia uscita su tutti i chilometri. Fuori da questi limiti uno dei due numeri non e' quello che sembra.
    const life = v('EV_ENERGY_OUT') / e.km?.[0] * 100;
    if (e.km?.[0] >= 1000 && life >= 5 && life <= 60) field(T('rp_ev_life'), energyUse(life));
    small(T('fh_freeze_read', timeAt(e.at)));
    small(T('rp_ev_note'));
  }

  // Batteria a 12 V
  heading(T('rp_battery'));
  if (!b.days.length) text(T(b.trend.kind === 'hybrid' ? 'bat_hybrid' : 'rp_bat_none'), 'muted');
  else {
    for (const [, label, k] of SERIES) { const d = b.days.findLast(x => x[k] != null); field(T(label), d ? T('rp_volts', v2(d[k]), dayNumber(d[0])) : T('rp_never'), d ? 'text' : 'muted'); }
    field(T('bat_trend'), trendText(b.trend));
    if (b.trend.kind === 'drop') small(T('bat_drop_note'));
    small(T(b.source === 'e' ? 'bat_src_ecu' : 'bat_src_adapter'));
  }

  // Controlli sulle emissioni
  heading(T('obd_diag_readiness'));
  if (!done.length) { const c = result('ready', 0, () => cell(T('obd_diag_readiness_none'))); text(c.text, c.color); }
  else {
    const said = x => x == null ? cell('—', 'muted') : x ? cell(T('obd_diag_done'), 'good') : cell(T('obd_diag_not_done'), 'accent');
    done.forEach((x, i) => {
      // Senza sapere chi risponde, le due letture si abbinano solo con una centralina.
      const t = done.length === 1 || x.ecu ? ready.trip.find(y => y.ecu === x.ecu && y.done.length) : null, today = Object.fromEntries(t?.done || []), left = x.done.filter(m => !m[1]).length;
      add('sub', {text: dots(done.length > 1 && T('obd_diag_ecu', x.ecu || i + 1), T(x.diesel ? 'obd_diag_diesel' : 'obd_diag_spark'), left ? plural('obd_diag_left', left) : T('obd_diag_all_done')), note: T('fh_freeze_read', timeAt(ready.at))});
      add('table', {head: ['obd_diag_check', 'obd_diag_since_clear', ...(t ? ['obd_diag_this_trip'] : [])].map(k => T(k)), weights: t ? [1.8, 1, 1] : [1.8, 1], rows: x.done.map(([m, ok]) => [cell(T('obd_mon_' + m)), said(ok), ...(t ? [said(today[m])] : [])])});
    });
    small(T('obd_diag_readiness_note'));
  }
  add('box', {text: T('rp_limit')});
  return out;
}

// ---- impaginazione, in punti (1/72 di pollice), y verso il basso ----

const STYLE = {title: [20, 'F2'], heading: [12.5, 'F2'], code: [13, 'F3'], strong: [10, 'F2'], body: [10, 'F1'], small: [8.5, 'F1']};
const FACE = {F1: 'Arial, Helvetica', F2: 'Arial, Helvetica', F3: '"Courier New", Courier'};
const [PAGE_W, PAGE_H, EDGE, PAGE_TOP, PAGE_END] = [595, 842, 44, 46, 784], WIDE = PAGE_W - EDGE * 2, high = s => STYLE[s][0] * 1.32;
const ruler = document.createElement('canvas').getContext('2d');
const face = s => `${STYLE[s][1] === 'F1' ? '' : 'bold '}${STYLE[s][0]}px ${FACE[STYLE[s][1]]}`;
/** Arial e Courier New hanno le stesse larghezze di Helvetica e Courier, che ogni lettore di PDF ha gia'. */
const wide = (text, style) => { if (STYLE[style][1] === 'F3') return text.length * STYLE[style][0] * 0.6; ruler.font = face(style); ruler.fontKerning = 'none'; return ruler.measureText(text).width; };
/** A capo fra le parole; una parola piu' lunga della riga si spezza. Mai una lista vuota. */
function wrap(text, style, width) {
  const out = [];
  for (const part of text.split('\n')) {
    let now = '';
    for (const word of part.split(' ').filter(Boolean)) {
      const joined = now ? now + ' ' + word : word;
      if (wide(joined, style) <= width) { now = joined; continue; }
      if (now) out.push(now);
      now = word;
      while (now.length > 1 && wide(now, style) > width) { let n = now.length - 1; while (n > 1 && wide(now.slice(0, n), style) > width) n--; out.push(now.slice(0, n)); now = now.slice(n); }
    }
    out.push(now);
  }
  return out;
}
/** I segni di ogni pagina: {x, y, text, style, color} o {x, y, w, h, color}. */
function layout(blocks) {
  const piece = (h, ops = [], next = false) => ({h, ops, next}), space = (h, next) => piece(h, [], next), base = (s, i) => i * high(s) + STYLE[s][0];
  const lines = (text, style, color, next) => wrap(text, style, WIDE).map(t => piece(high(style), [{x: EDGE, y: STYLE[style][0], text: t, style, color}], next));
  // Celle affiancate, ognuna a capo per conto suo: la riga e' alta come la piu' lunga e non si divide.
  const cells = (texts, columns, style, colors, pad, shade, next) => {
    const all = texts.map((t, i) => wrap(t, style, columns[i][1])), h = Math.max(...all.map(l => l.length)) * high(style) + pad * 2;
    return piece(h, [...(shade ? [{x: EDGE, y: 0, w: WIDE, h, color: 'shade'}] : []), ...all.flatMap((l, i) => l.map((text, n) => ({x: columns[i][0], y: pad + base(style, n), text, style, color: colors[i]})))], next);
  };
  const sub = (text, note) => [space(6, true), ...lines(text, 'strong', 'text', true), ...(note ? lines(note, 'small', 'muted', true) : []), space(3, true)];
  const pieces = {
    title: b => [...lines(b.text, 'title', 'text'), space(4)],
    heading: b => [space(14, true), ...lines(b.text, 'heading', 'accent', true), piece(6, [{x: EDGE, y: 2, w: WIDE, h: 0.8, color: 'rule'}], true)],
    text: b => [...lines(b.text, b.style, b.color), space(2)],
    field: b => [cells([b.label, b.value], [[EDGE, WIDE * 0.36 - 8], [EDGE + WIDE * 0.36, WIDE * 0.64]], 'body', ['muted', b.color || 'text'], 1.5)],
    sub: b => sub(b.text, b.note),
    table: b => {
      const total = b.weights.reduce((a, w) => a + w);
      let x = EDGE;
      const columns = b.weights.map(w => { const all = WIDE * w / total, c = [x + 6, all - 12]; x += all; return c; });
      return [cells(b.head, columns, 'strong', b.head.map(() => 'text'), 3, true, true), ...b.rows.map(r => { const p = cells(r.map(c => c.text), columns, 'body', r.map(c => c.color), 2.5); p.ops.push({x: EDGE, y: p.h - 0.5, w: WIDE, h: 0.5, color: 'rule'}); return p; }), space(3)];
    },
    values: b => {
      const half = WIDE / 2, rows = [];
      for (let i = 0; i < b.pairs.length; i += 2) {
        const two = b.pairs.slice(i, i + 2);
        rows.push(cells(two.flat(), two.flatMap((_, k) => [[EDGE + half * k, half * 0.68 - 8], [EDGE + half * (k + 0.68), half * 0.32 - 8]]), 'body', two.flatMap(() => ['muted', 'text']), 1.5));
      }
      return [...sub(b.title, b.note), ...rows];
    },
    fault: b => {
      const code = wide(b.code, 'code') + 14, status = wrap(b.status, 'strong', WIDE - code);
      return [space(5, true), piece(Math.max(high('code'), status.length * high('strong') + 2), [{x: EDGE, y: STYLE.code[0], text: b.code, style: 'code', color: 'text'}, ...status.map((text, i) => ({x: EDGE + code, y: 2.5 + base('strong', i), text, style: 'strong', color: b.color}))], true),
        ...lines(b.text, 'body', 'text'), ...b.notes.flatMap(n => lines(n, 'small', 'muted')), piece(6, [{x: EDGE, y: 4, w: WIDE, h: 0.5, color: 'rule'}])];
    },
    box: b => {
      const inner = wrap(b.text, 'body', WIDE - 20), h = inner.length * high('body') + 16;
      return [space(12), piece(h, [{x: EDGE, y: 0, w: WIDE, h, color: 'shade'}, {x: EDGE, y: 0, w: 3, h, color: 'accent'}, ...inner.map((text, i) => ({x: EDGE + 12, y: 8 + base('body', i), text, style: 'body', color: 'text'}))])];
    },
  };
  const pages = [[]], tall = l => l.reduce((n, p) => n + p.h, 0);
  let y = PAGE_TOP, waiting = [];
  const put = group => { for (const p of group) if (y > PAGE_TOP || p.ops.length) { pages.at(-1).push(...p.ops.map(o => ({...o, y: o.y + y}))); y += p.h; } };
  for (const b of blocks) {
    waiting.push(...pieces[b.type](b));
    if (waiting.at(-1).next) continue;  // un titolo aspetta quello che viene dopo
    while (waiting.length) {
      // Il titolo con almeno il primo pezzo del blocco; un blocco corto (un codice) tutto insieme.
      const first = waiting.findIndex(p => !p.next), group = (b.type === 'fault' || b.type === 'values') && tall(waiting) <= PAGE_END - PAGE_TOP ? waiting : waiting.slice(0, first < 0 ? waiting.length : first + 1);
      if (y > PAGE_TOP && y + tall(group) > PAGE_END && group.some(p => p.ops.length)) { pages.push([]); y = PAGE_TOP; }
      put(group);
      waiting = waiting.slice(group.length);
    }
  }
  put(waiting);
  pages.forEach((ops, i) => {
    const number = T('rp_page', i + 1, pages.length), w = wide(number, 'small');
    ops.push({x: EDGE, y: PAGE_H - 48, w: WIDE, h: 0.6, color: 'rule'}, {x: EDGE, y: PAGE_H - 34, text: wrap(T('rp_footer'), 'small', WIDE - w - 16)[0], style: 'small', color: 'muted'}, {x: PAGE_W - EDGE - w, y: PAGE_H - 34, text: number, style: 'small', color: 'muted'});
  });
  return pages;
}

// ---- PDF ----

const WIN = '€\0‚ƒ„…†‡ˆ‰Š‹Œ\0Ž\0\0‘’“”•–—˜™š›œ\0žŸ';
/** I caratteri di Windows, un byte l'uno; gli spazi sottili diventano normali e quello che non c'e' un punto di domanda. */
const winAnsi = s => [...s.normalize('NFC')].map(c => { const n = c.codePointAt(0), k = WIN.indexOf(c); return n >= 32 && n < 127 || n >= 0xA0 && n < 256 ? c : n > 0 && k >= 0 ? String.fromCharCode(128 + k) : /\s/u.test(c) ? ' ' : '?'; }).join('');
/** Prima i segni che si possono scrivere in un altro modo. */
const printable = s => winAnsi(s.replace(/[−≤≥→]/g, c => ({'−': '-', '≤': '<=', '≥': '>=', '→': '->'})[c]).replace(/●/g, '•'));
/** Il file intero, un carattere per byte. */
function pdf(pages, title, now = new Date()) {
  const string = s => `(${printable(s).replace(/[\\()]/g, '\\$&')})`, n = v => String(+v.toFixed(2)), color = c => [1, 3, 5].map(i => n(parseInt(PAPER[c].slice(i, i + 2), 16) / 255)).join(' ');
  const objects = ['<< /Type /Catalog /Pages 2 0 R >>', `<< /Type /Pages /Kids [${pages.map((_, i) => `${7 + i * 2} 0 R`).join(' ')}] /Count ${pages.length} >>`,
    ...['Helvetica', 'Helvetica-Bold', 'Courier-Bold'].map(f => `<< /Type /Font /Subtype /Type1 /BaseFont /${f} /Encoding /WinAnsiEncoding >>`),
    `<< /Title ${string(title)} /Producer (OpenCarScan) /CreationDate (D:${now.toISOString().replace(/\D/g, '').slice(0, 14)}Z) >>`];
  pages.forEach((ops, i) => {
    const s = ops.map(o => o.text == null ? `${color(o.color)} rg ${n(o.x)} ${n(PAGE_H - o.y - o.h)} ${n(o.w)} ${n(o.h)} re f` : o.text && `BT ${color(o.color)} rg /${STYLE[o.style][1]} ${STYLE[o.style][0]} Tf ${n(o.x)} ${n(PAGE_H - o.y)} Td ${string(o.text)} Tj ET`).filter(Boolean).join('\n');
    objects.push(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${PAGE_W} ${PAGE_H}] /Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> >> /Contents ${8 + i * 2} 0 R >>`, `<< /Length ${s.length} >>\nstream\n${s}\nendstream`);
  });
  let out = '%PDF-1.4\n%\xE2\xE3\xCF\xD3\n';
  const places = objects.map((o, i) => { const at = out.length; out += `${i + 1} 0 obj\n${o}\nendobj\n`; return at; }), table = out.length;
  return out + `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n${places.map(p => String(p).padStart(10, '0') + ' 00000 n \n').join('')}trailer\n<< /Size ${objects.length + 1} /Root 1 0 R /Info 6 0 R >>\nstartxref\n${table}\n%%EOF\n`;
}

// ---- pagina del rapporto ----

/** Una pagina come nel PDF, disegnata qui. */
function paper(ops) {
  const c = el('canvas', {width: PAGE_W * 2, height: PAGE_H * 2, className: 'paper'}), x = c.getContext('2d');
  x.scale(2, 2); x.fillStyle = '#fff'; x.fillRect(0, 0, PAGE_W, PAGE_H); x.fontKerning = 'none';
  for (const o of ops) { x.fillStyle = PAPER[o.color]; if (o.text == null) x.fillRect(o.x, o.y, o.w, o.h); else { x.font = face(o.style); x.fillText(o.text, o.x, o.y); } }
  return c;
}
let withVin = false, sheetRead = false;
/** Il rapporto si aggiorna da solo a ogni lettura: quello che manca e' scritto dentro, con le date. */
function sheet(page) {
  let made = null, was = '', busy = false;
  const said = el('p', {className: 'note'}), box = el('div', {className: 'papers'}), vin = button('', () => { withVin = !withVin; was = ''; look(); });
  const save = button(T('win_save_pdf'), async () => { try { const {file} = await api('report', {pdf: btoa(pdf(made, T('rp_title')))}); if (file) toast(T('win_saved', file)); } catch { toast(T('rp_failed')); } }, 'strong');
  const again = button(T('rp_reread'), () => { state.reading = state.diagReading = sheetRead = true; api('ask', {what: ['codes', 'diagnosis', ...(state.hasCells && !state.cells ? ['cells'] : [])]}); look(); });
  const reading = () => state.reading || state.diagReading || state.cells?.running;
  const look = async () => {
    const on = state.status === 'CONNECTED', key = JSON.stringify([reading(), on, state.moving, state.past, state.diag?.sinceClear, state.cells?.at, state.car, withVin, state.temp, state.units]);
    if (key === was || busy) return;
    was = key; busy = true;
    try {
      const h = await api('history');
      if (!page.isConnected) return;
      made = layout(reportBlocks(h, {vin: withVin, check: on && !reading() && !state.moving && state.diag?.sinceClear ? quickCheck(state) : null}));
      box.replaceChildren(...made.map(paper));
      vin.hidden = !h.car?.vin; vin.className = withVin ? 'on' : '';
      vin.replaceChildren(`${T('rp_vin')}: ${T(withVin ? 'win_yes' : 'win_no')}`, el('small', {textContent: ' · ' + T(withVin ? 'rp_private_on' : 'rp_private_off')}));
      again.hidden = !on || reading();
      said.textContent = T(state.moving && on ? 'rp_st_moving' : reading() && on ? 'rp_st_reading' : on ? 'rp_st_done' : state.status === 'OFF' || !state.adapterKey ? 'rp_st_offline' : 'rp_st_connecting', timeAt(Math.max(0, ...Object.values(h.log.tries).map(t => t.at)) || Date.now() / 1000));
    } finally { busy = false; }
    if (JSON.stringify(state.past) !== JSON.stringify(JSON.parse(key)[3])) look();
  };
  page.append(said, el('div', {className: 'bar'}, save, again, vin, button(T('win_save_text'), report)), box);
  onState = look;
  if (state.status === 'CONNECTED' && !state.moving && !state.diag?.sinceClear && !reading()) again.onclick(); else look();
}
