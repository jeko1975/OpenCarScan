'use strict';
const $ = id => document.getElementById(id);
const el = (tag, props = {}, ...inside) => { const e = Object.assign(document.createElement(tag), props); e.append(...inside.filter(x => x != null && x !== false)); return e; };
const api = async (name, body = {}) => {
  const r = await fetch('api/' + name, {method: 'POST', body: JSON.stringify(body)});
  const v = await r.json();
  if (!r.ok) throw new Error(v.error);
  return v;
};

let common, texts, skins, start, state = null;
const PID = {};
/** Testo tradotto, coi segnaposto di Android: %1$s, %d. */
const T = (key, ...v) => { let n = 0; return (texts[key] ?? key).replace(/%(?:(\d)\$)?(?:0(\d))?[sd]/g, (_, i, zeros) => String(v[i ? i - 1 : n++]).padStart(zeros || 0, '0')); };
const plural = (key, n) => T(key + (n === 1 ? '_one' : '_other'), n);

// ---- numeri ----

const hot = () => state?.temp === 'f' || state?.temp !== 'c' && start.fahrenheit;
const symbol = () => hot() ? '°F' : '°C';
const degrees = c => hot() ? c * 9 / 5 + 32 : c;
const num = (v, d) => { if (Math.abs(v) < 0.5 * 10 ** -d) v = 0; return v.toLocaleString(start.lang, {minimumFractionDigits: d, maximumFractionDigits: d, useGrouping: false}); };
const isTemp = p => p.unit === '';
const name = p => T(p.label, ...p.args || []);
const unit = p => isTemp(p) ? symbol() : T(other(p)?.[0] || p.unit);
const format = (p, v) => { if (p.id === 'EV_CHARGING') return T(v ? 'val_yes' : 'val_no'); const o = other(p); return num(isTemp(p) ? degrees(v) : o ? v * o[1] : v, p.decimals + (o ? o[2] : 0)); };
const written = (p, v) => `${v == null ? '--' : format(p, v)} ${unit(p)}`.trimEnd();

// ---- cruscotto ----

const needles = new Cluster.Needles();
const fuelText = key => 'car_' + key.replace('+', '_');
const SAMPLE = {SPEED: 87, RPM: 3230, COOLANT: 88, FUEL: 62, LOAD: 46, VOLTAGE: 14.1, OIL: 96, THROTTLE: 22, INTAKE: 31, MAP: 68, AMBIENT: 18};
/** Colore di allarme, con le soglie di ObdLimits.kt. */
function level(id, v, rpm) {
  if (v == null) return null;
  if (id === 'COOLANT') return v >= 110 ? Cluster.RED : v >= 105 ? Cluster.AMBER : null;
  if (id === 'FUEL') return v <= 10 ? Cluster.AMBER : null;
  if (id !== 'VOLTAGE') return null;
  const low = rpm >= 400 ? 12 : 11.8;
  return v <= low || v >= 15.2 ? Cluster.RED : v <= low + 0.3 ? Cluster.AMBER : null;
}
function picture(values, shown, has, mil, now) {
  const warn = id => level(id, values[id], values.RPM), lamps = [];
  if (mil) lamps.push(['obd', Cluster.AMBER]);
  if (warn('VOLTAGE') === Cluster.RED) lamps.push(['battery', Cluster.RED]);
  for (const [id, icon] of [['COOLANT', 'thermo'], ['FUEL', 'fuel']]) if (warn(id)) lamps.push([icon, warn(id)]);
  if (imperial()) shown = {...shown, SPEED: shown.SPEED / KM_MILE};  // la scala resta quella, coi numeri in miglia
  return {values, shown, has, warn, lamps, now, text: k => T(k === 'obd_unit_kmh' && imperial() ? 'val_unit_mph' : k), format: id => format(PID[id], values[id]), unit: id => unit(PID[id]), label: id => name(PID[id]),
    degrees: v => Math.round(degrees(v)), symbol: symbol(), clock: new Date().toLocaleTimeString(start.lang, {hour: '2-digit', minute: '2-digit'})};
}
function canvasOf(c) {
  const r = devicePixelRatio, w = c.clientWidth, h = c.clientHeight;
  if (c.width !== Math.round(w * r) || c.height !== Math.round(h * r)) { c.width = Math.round(w * r); c.height = Math.round(h * r); }
  const x = c.getContext('2d');
  x.setTransform(r, 0, 0, r, 0, 0);
  return [x, w, h];
}
const live = () => replay ? replayValues() : state?.status === 'CONNECTED' ? state.values : {};
const lively = {};  // stili con parti che si muovono da sole
let drawing = false, painted = 0, minute = '';
function draw(now) {
  drawing = false;
  const playing = replay && stepReplay(now);
  const skin = skins[state.style] || skins.classic, values = live(), before = {...needles.shown};
  needles.step(now, values);
  const [x, w, h] = canvasOf($('cluster'));
  if (w && h) Cluster.paint(x, w, h, skin, picture(values, needles.shown, needles.has(values), replay ? replayMil() : state.mil, now));
  painted = now;
  const moves = now - needles.test < 1600 || Object.keys(before).some(i => Math.abs(before[i] - needles.shown[i]) > (i === 'RPM' ? 2 : 0.05));
  if (moves || playing) wake();
  else if (lively[state.style] ??= /"t": ?"(scan|voice)"|"blink"/.test(JSON.stringify(skin))) setTimeout(wake, 40);
}
function wake() { if (!drawing && state) { drawing = true; requestAnimationFrame(draw); } }

// ---- stato ----

const PROTOCOL = {1: 'J1850 PWM', 2: 'J1850 VPW', 3: 'ISO 9141-2', 4: 'KWP2000', 5: 'KWP2000', 6: 'CAN 11 bit, 500 kbit/s', 7: 'CAN 29 bit, 500 kbit/s', 8: 'CAN 11 bit, 250 kbit/s', 9: 'CAN 29 bit, 250 kbit/s'};
const protocol = p => PROTOCOL[p.replace(/^A/, '')] || T('obd_protocol', p);
const deviceName = () => state.adapterKey === 'sim' ? T('obd_simulator') : state.adapterName || state.adapterKey.replace(/^\w+:/, '') || 'OBD';
function statusText() {
  const d = deviceName();
  return {
    NOT_SET: [T('obd_status_not_set'), 'off'], BT_OFF: [T('obd_status_bt_off'), 'wait'], WIFI_OFF: [T('obd_wifi_off'), 'wait'], CONNECTING: [T('obd_status_connecting', d), 'wait'],
    SEARCHING: [T('obd_status_searching'), 'wait'], CONNECTED: [T('obd_status_connected', d), 'ok'], NO_CAR: [T('obd_status_no_car'), 'wait'],
    BUSY: [T('obd_status_error_busy'), 'bad'], ERROR: [T('obd_status_error'), 'bad'],
  }[state.status];
}
const carTitle = c => c.name || [c.makeShown, c.model].filter(Boolean).join(' ') || T('car_unnamed');
const carText = () => state.car ? [state.car.makeShown, state.car.model, state.car.yearShown || ''].filter(Boolean).join(' ') : '';

let keys = {};
/** Rifa' un pezzo di pagina solo se e' cambiato quello che mostra. */
function redo(id, what, fill) {
  const k = JSON.stringify(what);
  if (keys[id] === k) return;
  keys[id] = k;
  const at = $(id).scrollTop;
  $(id).replaceChildren(...fill().filter(x => x));
  $(id).scrollTop = at;
}

let connected = false, asked = false, alerted = 0;
function show() {
  const [text, color] = statusText(), on = state.status === 'CONNECTED';
  $('status').textContent = text;
  $('status').className = color;
  $('detail').textContent = [state.adapter, state.protocol && protocol(state.protocol), state.volts != null && !(state.supported || []).includes('VOLTAGE') && T('win_adapter_volts', num(state.volts, 1)),
    carText() && T('obd_vehicle', carText())].filter(Boolean).join(' · ');
  $('style').textContent = T('obd_dash_style_row', T(common.styles.find(s => s.id === state.style).label));
  $('message').hidden = on || !!replay;
  $('message').textContent = state.status === 'NOT_SET' ? T('app_hint_choose') : text;
  if (on && !connected) needles.selfTest(performance.now());
  connected = on;
  remember();
  values();
  onState?.();
  $('tools').textContent = (state.recording.on ? '● ' : '') + T('tools_title');
  $('tools').className = state.recording.on ? 'recording' : '';
  if (state.alert && state.alert.at !== alerted && Date.now() / 1000 - state.alert.at < 10) { alerted = state.alert.at; alarm(state.alert.list.map(alertText).join('\n')); }
  redo('faults', [state.status, state.mil, state.dtcs, state.reading, state.failed, state.diag, state.diagReading, state.testsReading, state.scan, state.moving, state.clear, state.names, state.psa, state.style, allTests, symbol(), imperial()], faults);
  // La diagnosi si legge da sola una volta, ad auto ferma.
  const missing = on && !state.moving && state.diag?.stored && state.diag.pending == null;
  if (missing && !state.diagReading && !asked) api('ask', {what: ['diagnosis']});
  asked = missing;
  if ($('dialog').open && refreshSettings) refreshSettings();
  wake();
}

function values() {
  const sup = replay ? Object.keys(replay.r.series) : state.supported, now = live(), speed = now.SPEED;
  const burning = !replay && state.burning;
  const rows = sup ? common.pids.filter(p => sup.includes(p.id)) : [];
  redo('values', [sup, state.odometer, symbol(), imperial(), burning != null && burning !== false], () => sup ? [
    ...rows.map(p => el('button', {className: 'tile', onclick: () => replay || openChart(p.id)}, el('small', {textContent: name(p)}), el('b', {id: 'v_' + p.id}))),
    burning != null && burning !== false && el('div', {className: 'tile'}, el('small', {textContent: T('trip_now')}), el('b', {id: 'v_now'})),
    state.odometer != null && !sup.includes('PSA_ODOMETER') && el('div', {className: 'tile'}, el('small', {textContent: T(PID.PSA_ODOMETER.label)}), el('b', {textContent: written(PID.PSA_ODOMETER, state.odometer)})),
    rows.some(p => p.did > 0 && p.did < 0x10000) && el('p', {className: 'note', textContent: T('psa_note')}),
    rows.some(p => p.did === 0x10000) && el('p', {className: 'note', textContent: T('ev_note')}),
  ] : [el('p', {className: 'note', textContent: T('obd_values_wait')})]);
  if ($('v_now')) $('v_now').textContent = speed >= 5 && burning > 0 ? use(burning / speed * 100) : written(PID.FUEL_RATE, burning);
  const rpm = now.RPM;
  for (const p of rows) { const v = $('v_' + p.id); v.textContent = written(p, now[p.id]); v.style.color = level(p.id, now[p.id], rpm) || ''; }
}

// ---- anomalie: la stessa pagina di ObdDiagView.kt ----

let allTests = false;
const line = (text, cls = '') => el('p', {textContent: text, className: 'note ' + cls});
const plain = (text, cls = '') => el('div', {textContent: text, className: cls});
const row = (name, value, cls = '') => el('div', {className: 'row'}, el('span', {textContent: name}), el('span', {textContent: value, className: cls}));
const button = (text, onclick, className = '') => el('button', {textContent: text, onclick, className});
const PROBLEM = {unsupported: 'obd_diag_unsupported', no_answer: 'obd_diag_no_answer', failed: 'obd_diag_failed'};
const problem = o => PROBLEM[o] && plain(T(PROBLEM[o]), o === 'failed' ? 'bad' : 'off');
const hex = n => n.toString(16).toUpperCase().padStart(2, '0');

function faults() {
  const d = state.diag, on = state.status === 'CONNECTED', out = [el('h2', {textContent: T('obd_dash_faults')})];
  if (state.mil != null) out.push(row(T('obd_mil'), T(state.mil ? 'obd_mil_on' : 'obd_mil_off'), state.mil ? 'wait' : 'ok'));
  if (!d?.stored) {
    out.push(!on ? plain(T('obd_dtc_wait'), 'off') : state.failed ? plain(T('obd_dtc_failed'), 'bad') : plain(T('obd_dtc_reading'), 'off'));
    return [...out, ...functions(on)];
  }
  if (!state.moving) out.push(...quick(d, on));
  // Chi ha risposto si scrive solo se sono in piu' d'uno.
  const many = new Set([...[d.stored, d.pending, d.permanent].flatMap(l => l ? l.codes.map(c => c[1]) : []), ...(d.sinceClear?.ecus || []).map(e => e.ecu), ...(d.tests?.tests || []).map(t => t.ecu)]).size > 1;
  const by = ecu => many && ecu ? ' · ' + T('obd_diag_ecu', ecu) : '';
  const above = new Set(d.stored.codes.map(c => c[0]));
  const maker = d.maker && {...d.maker, codes: d.maker.codes.filter(c => !above.has(c[0]))};

  const codes = (title, hint, list, reading, failed) => {
    if (!list && !reading) return [];
    const head = el('h3', {textContent: T(title)});
    if (reading) return [head, plain(T('obd_dtc_reading'), 'off')];
    if (failed) return [head, plain(T('obd_dtc_failed'), 'bad')];
    if (PROBLEM[list.outcome]) return [head, problem(list.outcome)];
    if (!list.codes.length) return [head, plain(T(list.partial ? 'obd_diag_partial' : 'obd_diag_no_codes'), list.partial ? 'bad' : 'ok')];
    return [head, hint && line(T(hint)), ...list.codes.map(([c, ecu]) => el('button', {className: 'code', onclick: () => api('search', {code: c})},
      el('b', {textContent: c}), state.names[c] || '', state.past[c] && el('small', {textContent: faultBrief(state.past[c])}), many && ecu && el('small', {textContent: ' ' + T('obd_diag_ecu', ecu)}))),
      list.codes.some(c => state.psaCodes.includes(c[0])) && line(T('psa_dtc_note')), list.partial && line(T('obd_diag_partial'), 'bad')];
  };
  out.push(...codes('obd_diag_stored', '', d.stored, state.reading, state.failed));
  if (maker) out.push(...codes('obd_diag_maker', 'obd_diag_maker_hint', maker, state.reading));
  if (state.moving) return [...out, line(T('obd_diag_moving')), ...functions(on)];
  out.push(...codes('obd_diag_pending', 'obd_diag_pending_hint', d.pending, state.diagReading && !d.pending), ...codes('obd_diag_permanent', 'obd_diag_permanent_hint', d.permanent, state.diagReading && !d.permanent));
  if ([d.stored, maker, d.pending, d.permanent].some(l => l?.codes.length)) out.push(line(T('obd_dtc_tap')));

  const f = d.freeze, waiting = plain(T('obd_dtc_reading'), 'off');
  if (f || state.diagReading) out.push(el('h2', {textContent: T('obd_diag_freeze')}));
  if (!f) { if (state.diagReading) out.push(waiting.cloneNode(true)); }
  else if (f.outcome === 'no_answer') out.push(plain(T('obd_diag_freeze_no_answer'), 'off'));
  else if (PROBLEM[f.outcome]) out.push(problem(f.outcome));
  else {
    if (!f.frames.length) out.push(plain(T('obd_diag_freeze_none'), 'off'));
    for (const x of f.frames) out.push(el('h3', {textContent: T('obd_diag_freeze_code', x.code) + by(x.ecu)}),
      ...common.pids.filter(p => !p.did && x.values[p.pid] != null).map(p => row(name(p), written(p, x.values[p.pid]))));
    if (f.partial) out.push(line(T('obd_diag_partial'), 'bad'));
  }

  const clear = d.sinceClear, trip = d.thisTrip;
  if (clear || state.diagReading) out.push(el('h2', {textContent: T('obd_diag_readiness')}));
  if (!clear) { if (state.diagReading) out.push(waiting.cloneNode(true)); }
  else if (PROBLEM[clear.outcome]) out.push(problem(clear.outcome));
  else {
    const ecus = clear.ecus.filter(e => e.done.length), trips = (trip?.ecus || []).filter(e => e.done.length);
    if (!ecus.length) out.push(plain(T('obd_diag_readiness_none'), 'off'));
    ecus.forEach((e, i) => {
      if (ecus.length > 1) out.push(el('h3', {textContent: T('obd_diag_ecu', e.ecu || i + 1)}));
      const left = e.done.filter(m => !m[1]).length;
      // Senza sapere chi risponde, le due letture si abbinano solo con una centralina.
      const t = ecus.length === 1 || e.ecu ? trips.find(x => x.ecu === e.ecu) : null, now = Object.fromEntries(t?.done || []);
      const cell = v => el('td', {textContent: v == null ? '—' : T(v ? 'obd_diag_done' : 'obd_diag_not_done'), className: v == null ? 'off' : v ? 'ok' : 'wait'});
      out.push(plain(T(e.diesel ? 'obd_diag_diesel' : 'obd_diag_spark') + ' · ' + (left ? plural('obd_diag_left', left) : T('obd_diag_all_done')), left ? 'wait' : 'ok'),
        el('table', {}, el('tr', {}, ...['obd_diag_check', 'obd_diag_since_clear', t && 'obd_diag_this_trip'].filter(Boolean).map(k => el('th', {textContent: T(k)}))),
          ...e.done.map(([m, done]) => el('tr', {}, el('td', {textContent: T('obd_mon_' + m)}), cell(done), t && cell(now[m])))));
    });
    if (ecus.length) { if (clear.partial || trip?.outcome === 'failed') out.push(line(T('obd_diag_partial'), 'bad')); out.push(line(T('obd_diag_readiness_note'))); }
  }
  return [...out, ...tests(d.tests, on, by), ...cells(state.cells, on), ...units(state.scan, on), ...functions(on)];
}

/** Celle della batteria di trazione una per una: solo dove la tabella della marca le ha. */
function cells(s, on) {
  if (!state.supported?.some(i => i === 'EV_VOLTAGE' || i === 'EV_SOC') || !state.hasCells) return [];
  const out = [el('h2', {textContent: T('cells_title')})], ask = on && el('div', {className: 'buttons'}, button(T('cells_read'), () => api('ask', {what: ['cells']})));
  if (!s) return [...out, line(T('cells_hint')), ask];
  if (s.running) return [...out, plain(T('cells_reading'), 'off')];
  const all = Object.entries(s.volts).map(([n, v]) => [+n, v]).sort((a, b) => a[0] - b[0]);
  if (!all.length) return [...out, plain(T('cells_none'), 'off'), ask];
  const {mean, reach} = spread(all), low = lowest(all);
  return [...out, plain(cellsText(all)), el('div', {className: 'cells', role: 'img', ariaLabel: cellsText(all)}, ...all.map(([n, v]) => {
    const h = Math.max(1, Math.abs(v - mean) / reach * 50), bar = el('i', {title: `${n}: ${num(v, 3)} V`, className: n === low ? 'low' : ''}, el('s'));
    bar.firstChild.style.cssText = `height:${h}%;${v >= mean ? 'bottom' : 'top'}:50%`;
    return bar;
  })), line(T('cells_axis', num(mean, 3), Math.round(reach * 1000))), line(T('cells_note')), ask];
}
const lowest = all => all.reduce((a, b) => b[1] < a[1] ? b : a)[0];
/** Media, e quanti volt arriva a mostrare il disegno: almeno 20 mV, se no il rumore sembra un guasto. */
const spread = all => { const mean = all.reduce((n, x) => n + x[1], 0) / all.length; return {mean, reach: Math.max(0.02, ...all.map(x => Math.abs(x[1] - mean)))}; };
const cellsText = all => { const a = all.reduce((x, y) => y[1] < x[1] ? y : x), b = all.reduce((x, y) => y[1] > x[1] ? y : x); return T('cells_summary', all.length, num(a[1], 3), a[0], num(b[1], 3), b[0], Math.round((b[1] - a[1]) * 1000)); };

/** Il controllo rapido: si rilegge tutto, poi una riga per ogni cosa, le peggiori per prime. */
let checking = false, checked = null;
function quick(d, on) {
  const out = [el('h2', {textContent: T('qc_title')})];
  if (!on) checking = false;
  if (checking && !state.reading && !state.diagReading && d.pending) { checking = false; checked = quickCheck(state); }
  if (checking) return [...out, plain(T('qc_running'), 'off')];
  if (!checked) out.push(line(T('qc_hint')));
  else out.push(el('h3', {textContent: T(VERDICT[checked[0]?.level || 0]), className: LEVELS[checked[0]?.level || 0]}), ...checked.map(f => plain(quickText(f), f.level ? LEVELS[f.level] : '')), line(T('qc_note')));
  return [...out, on && el('div', {className: 'buttons'}, button(T(checked ? 'qc_again' : 'qc_start'), async () => { await api('ask', {what: ['codes', 'diagnosis']}); state.reading = state.diagReading = checking = true; show(); }))];
}

/** Tutte le centraline: quelle con guasti per prime. */
function units(s, on) {
  const out = [el('h2', {textContent: T('ecus_title')})], ask = (key, what) => el('div', {className: 'buttons'}, button(T(key), () => api('ask', {what: [what]})));
  if (!s) return [...out, line(T('ecus_hint')), on && ask('ecus_scan', 'scan')];
  if (s.running) out.push(plain(T('ecus_progress', s.done, s.total, s.found.length), 'off'));
  else if (!s.total) return [...out, plain(T('ecus_unsupported'), 'off')];
  else {
    const bad = s.found.filter(u => u.faults.length).length;
    out.push(s.found.length ? plain(T('ecus_summary', s.found.length, bad), bad ? 'wait' : 'ok') : plain(T('ecus_none'), 'off'));
    if (s.done < s.total) out.push(line(T('ecus_cut'), 'wait'));
  }
  for (const u of [...s.found].sort((a, b) => !a.faults.length - !b.faults.length)) {
    out.push(el('h3', {textContent: `${T('ecu_' + (u.kind || 'other'))} · ${u.address}`}));
    const part = u.info.F187 || u.info.F191, software = u.info.F189 || u.info.F195;
    if (part || software) out.push(line([part && T('ecus_part', part), software && T('ecus_software', software)].filter(Boolean).join(' · ')));
    if (u.outcome === 'unsupported') out.push(plain(T('ecus_refused'), 'off'));
    else if (u.outcome !== 'ok') out.push(plain(T('obd_dtc_failed'), 'bad'));
    else if (!u.faults.length) out.push(plain(T(u.partial ? 'obd_diag_partial' : 'obd_diag_no_codes'), u.partial ? 'bad' : 'ok'));
    for (const f of u.faults) {
      const now = f.status & 1, type = common.faultTypes[f.type];
      out.push(el('button', {className: 'code', onclick: () => api('search', {code: f.code})}, el('b', {textContent: `${f.code}-${hex(f.type)}`}), state.names[f.code] || '',
        el('small', {className: now ? 'bad' : 'off', textContent: ' · ' + [T(now ? 'ecu_state_present' : f.status & 8 ? 'ecu_state_stored' : 'ecu_state_pending'), type && T('fault_' + type)].filter(Boolean).join(' · ')})));
    }
    if (u.faults.length && u.partial) out.push(line(T('obd_diag_partial'), 'bad'));
  }
  if (s.running) out.push(ask('ecus_stop', 'stop')); else if (on) out.push(ask('ecus_again', 'scan'));
  return out;
}

const bank = (key, n) => T('obd_mid_bank', T(key), n + 1);
/** Cosa controlla un MID del mode 06; per quelli del costruttore solo il numero. */
function mid(m) {
  const pair = (key, k) => T(key, (k >> 2) + 1, k % 4 + 1);
  if (m >= 0x01 && m <= 0x10) return pair('obd_dtc_o2', m - 1);
  if (m >= 0x41 && m <= 0x50) return pair('obd_mid_o2_heater', m - 0x41);
  if (m >= 0x71 && m <= 0x74) return `${T('obd_mon_secondary_air')} ${m - 0x70}`;
  if (m >= 0xA2 && m <= 0xAD) return T('obd_dtc_misfire_cyl', m - 0xA1);
  for (const [a, b, key] of [[0x21, 0x24, 'obd_mon_catalyst'], [0x31, 0x34, 'obd_mid_egr'], [0x35, 0x38, 'obd_mid_vvt'], [0x61, 0x64, 'obd_mon_heated_catalyst'], [0x81, 0x84, 'obd_mon_fuel'],
    [0x85, 0x86, 'obd_mon_boost'], [0x90, 0x91, 'obd_mid_nox_adsorber'], [0x98, 0x99, 'obd_mid_nox_catalyst'], [0xB0, 0xB1, 'obd_mon_particulate']]) if (m >= a && m <= b) return bank(key, m - a);
  const mm = v => T('obd_mid_evap_leak', num(v, v % 1 ? 1 : 0) + ' mm');
  return {0x39: T('obd_mid_evap_cap'), 0x3A: mm(2.3), 0x3B: mm(1), 0x3C: mm(0.5), 0x3D: T('obd_mid_purge'), 0xA1: T('obd_mon_misfire')}[m] || T('obd_mid_unknown', hex(m));
}
function testValues(t) {
  if (!t.values) return T('obd_test_raw', ...t.raw);
  const d = t.scale >= 1 ? 0 : t.scale >= 0.1 ? 1 : t.scale >= 0.01 ? 2 : 3, temp = t.unit === '°C', n = v => num(temp ? degrees(v) : v, d), u = temp ? symbol() : t.unit;
  return T('obd_test_values', n(t.values[0]) + (u ? ' ' + u : ''), n(t.values[1]), n(t.values[2]));
}
function tests(t, on, by) {
  const out = [el('h2', {textContent: T('obd_diag_tests')})];
  if (state.testsReading) return [...out, plain(T('obd_diag_tests_reading'), 'off')];
  if (!t) return [...out, line(T('obd_diag_tests_hint')), on && el('div', {className: 'buttons'}, button(T('obd_diag_tests_read'), () => api('ask', {what: ['tests']})))];
  if (PROBLEM[t.outcome]) return [...out, problem(t.outcome)];
  if (!t.tests.length) return [...out, plain(T(t.partial ? 'obd_diag_partial' : 'obd_diag_tests_none'), 'off')];
  const of = r => t.tests.filter(x => x.result === r), bad = of('bad');
  out.push(plain(T('obd_diag_tests_summary', of('ok').length, bad.length, of('not_run').length), bad.length ? 'wait' : 'ok'));
  for (const x of allTests ? [...bad, ...t.tests.filter(x => x.result !== 'bad')] : bad) {
    const [text, color] = {ok: ['obd_test_ok', 'ok'], bad: ['obd_test_bad', 'bad'], not_run: ['obd_test_not_run', 'off']}[x.result];
    out.push(row(mid(x.mid) + by(x.ecu), T(text), color), line((x.tid >= 1 && x.tid <= 12 ? T('obd_tid_' + hex(x.tid).toLowerCase()) : T('obd_tid_unknown', hex(x.tid))) + (x.result === 'not_run' ? '' : ': ' + testValues(x))));
  }
  if (t.partial) out.push(line(T('obd_diag_partial'), 'bad'));
  if (allTests || bad.length) out.push(line(T('obd_diag_tests_note')));
  if (bad.length < t.tests.length) out.push(el('div', {className: 'buttons'}, button(T(allTests ? 'obd_diag_tests_less' : 'obd_diag_tests_all'), () => { allTests = !allTests; show(); })));
  return out;
}

function functions(on) {
  if (!on) return [];
  const can = !state.moving && (state.dtcs?.length || state.mil);
  const said = {RUNNING: ['obd_dtc_clearing', 'wait'], DONE: ['obd_dtc_cleared', 'ok'], REFUSED: ['obd_dtc_clear_refused', 'bad'], FAILED: ['obd_dtc_clear_failed', 'bad']}[state.clear];
  return [el('h2', {textContent: T('obd_dash_functions')}), el('div', {className: 'buttons'},
    button(T('obd_dtc_reread'), () => api('ask', {what: state.moving ? ['codes'] : ['codes', 'diagnosis', ...(state.diag?.tests ? ['tests'] : [])]})),
    state.diag?.stored && button(T('rp_title'), () => tools('sheet')), button(T('fh_title'), () => tools('faultlog')),
    can && button(T('obd_dtc_clear'), askClear, 'danger'), can && line(T('obd_dtc_clear_hint'))), said && plain(T(said[0]), said[1])];
}

/** Un testo da stampare o mandare: i valori di adesso e le anomalie come si leggono qui. Senza telaio. */
async function report() {
  const text = [`OpenCarScan ${common.version} · ${new Date().toLocaleString(start.lang)}`, carText() && T('obd_vehicle', carText()), $('detail').textContent, '', T('obd_details_values').toUpperCase(),
    ...common.pids.filter(p => (state.supported || []).includes(p.id)).map(p => `${name(p)}: ${written(p, state.values[p.id])}`), ''];
  for (const e of $('faults').children) {
    if (e.tagName === 'H2' && e.textContent === T('obd_dash_functions')) break;
    if (e.className === 'buttons') continue;
    const cells = x => [...x.children].map(c => c.textContent);
    if (e.tagName === 'TABLE') for (const r of e.rows) text.push('  ' + cells(r).join(' | '));
    else if (e.className === 'row') text.push(cells(e).join(': '));
    else if (e.className === 'code') text.push(`${e.firstChild.textContent}  ${[...e.childNodes].slice(1).map(n => n.textContent).join('')}`);
    else text.push((e.tagName === 'H2' ? '\n' + e.textContent.toUpperCase() : e.textContent));
  }
  const {file} = await api('report', {text: text.filter(x => x !== false).join('\r\n')});
  if (file) toast(T('win_saved', file));
}

// ---- finestre di dialogo ----

let hide;
function toast(text) { const t = $('toast'); t.textContent = text; t.hidePopover(); t.showPopover(); clearTimeout(hide); hide = setTimeout(() => t.hidePopover(), 4000); }
function alarm(text) { const a = $('alarm'); a.textContent = '⚠ ' + text; a.hidePopover(); a.showPopover(); clearTimeout(alarm.hide); alarm.hide = setTimeout(() => a.hidePopover(), 8000); }
/** Tocco su un valore: il suo grafico, davanti a quelli scelti. */
async function openChart(id) { await api('save', {chart: state.chart.includes(id) ? state.chart : [id, ...state.chart].slice(0, 6)}); state.chart.includes(id) || (state.chart = [id, ...state.chart].slice(0, 6)); tools('chart'); }
/** Apre [dialog] col contenuto e aspetta: vale quello passato a done(), undefined se si chiude. */
const modal = (id, build) => new Promise(ok => {
  const d = $(id);
  let value;
  d.onclose = () => ok(value);
  d.replaceChildren(...build(v => { value = v; d.close(); }).filter(Boolean));
  d.className = '';
  if (!d.open) d.showModal();
});
const confirm2 = (title, text, go, danger) => modal('picker', done => [el('h1', {textContent: title}), el('p', {textContent: text}),
  el('div', {className: 'end'}, button(T('obd_cancel'), () => done(false)), button(go, () => done(true), danger ? 'danger' : 'strong'))]);

/** Prima velocita' e giri, poi le conseguenze, poi la conferma coi codici. Il motore rifa' il controllo. */
async function askClear() {
  const {SPEED: speed, RPM: rpm} = state.values;
  if (speed == null || speed > 0 || rpm > 1100) return toast(T('obd_dtc_clear_need_stop'));
  if (!await confirm2(T('obd_dtc_clear_title'), T('obd_dtc_clear_msg'), T('obd_continue'))) return;
  if (await confirm2(T('obd_dtc_clear_confirm_title'), T('obd_dtc_clear_confirm_msg', state.dtcs?.join(', ') || '—'), T('obd_dtc_clear_go'), true)) api('ask', {what: ['clear']});
}

/** Scelta da un elenco con ricerca; [free] = si puo' scrivere una voce che non c'e'. [more]: altre voci che arrivano dopo. */
const pick = (title, items, {none, free, more} = {}) => modal('picker', done => {
  const list = el('div', {className: 'list'}), head = el('h1', {textContent: title}), input = el('input', {placeholder: T('obd_search_hint'), spellcheck: false});
  const fill = () => {
    const q = input.value.trim(), found = items.filter(i => i.toLowerCase().includes(q.toLowerCase()));
    list.replaceChildren(...[free && q && !items.some(i => i.toLowerCase() === q.toLowerCase()) && button(T('obd_use_typed', q), () => done(q)), !q && button(none, () => done('')), ...found.map(i => button(i, () => done(i)))].filter(Boolean));
  };
  input.oninput = fill;
  fill();
  if (more) { head.textContent = T('obd_models_loading'); more.then(m => { items = m; head.textContent = title; fill(); }); }
  return [head, input, list, el('div', {className: 'end'}, button(T('obd_cancel'), () => done()))];
});

async function chooseStyle() {
  const show = modal('dialog', done => {
    const grid = el('div', {className: 'styles'}, ...common.styles.map(s => el('button', {className: s.id === state.style ? 'on' : '', onclick: () => { api('save', {style: s.id}); done(); }},
      el('canvas'), el('b', {textContent: T(s.label)}), el('small', {textContent: T(s.hint)}))));
    return [el('h1', {textContent: T('obd_dash_style_title')}), grid, el('div', {className: 'end'}, button(T('win_close'), () => done()))];
  });
  refreshSettings = null;
  $('dialog').className = 'wide';
  await new Promise(requestAnimationFrame);
  const has = {SPEED: 1, RPM: 1, COOLANT: 1, FUEL: 1, LOAD: 1};
  $('dialog').querySelectorAll('canvas').forEach((c, i) => { const [x, w, h] = canvasOf(c); Cluster.paint(x, w, h, skins[common.styles[i].id], picture(SAMPLE, SAMPLE, has, false, 1000)); });
  $('dialog').querySelector('.on')?.scrollIntoView({block: 'center'});
  return show;
}

let refreshSettings = null;
function settings() {
  const adapter = el('div'), car = el('div'), look = el('div'), status = el('p');
  let ports = null, ble = null, scanning = false;
  const choose = (key, name) => api('adapter', {key, name});
  const item = (title, sub, onclick, on) => el('button', {onclick, className: on ? 'on' : ''}, title, sub && el('small', {textContent: sub}));
  const wifi = state.adapterKey.startsWith('wifi:') ? state.adapterKey.slice(5).split(':') : ['192.168.0.10', '35000'];
  const host = el('input', {value: wifi[0], ariaLabel: T('obd_wifi_host'), spellcheck: false}), port = el('input', {value: wifi[1], ariaLabel: T('obd_wifi_port'), inputMode: 'numeric'});
  const saveWifi = () => {
    if (!/^(\d{1,3}\.){3}\d{1,3}$/.test(host.value.trim())) return toast(T('obd_wifi_bad_host'));
    if (!(+port.value >= 1 && +port.value <= 65535)) return toast(T('obd_wifi_bad_port'));
    choose(`wifi:${host.value.trim()}:${+port.value}`, T('obd_wifi_name')).catch(() => toast(T('obd_wifi_bad_host')));
  };
  async function scan() {
    scanning = true; ble = []; fillAdapter();
    try { const r = await api('scan'); ble = r.found; if (r.off) toast(T('obd_status_bt_off')); else if (!ble.length) toast(T('obd_ble_none_hint')); } catch { ble = []; toast(T('obd_ble_none_found')); }
    scanning = false; fillAdapter();
  }
  const readPorts = async () => { ports = await api('ports').catch(() => []); fillAdapter(); };
  function fillAdapter() {
    const now = state.adapterKey, known = [...(ports || []), ...(ble || [])].some(d => d.key === now);
    adapter.replaceChildren(
      el('h2', {textContent: T('win_ports')}),
      el('div', {className: 'list'}, ...(ports || []).map(p => item(p.name || p.port, p.port, () => choose(p.key, p.name || p.port), p.key === now)), ports && !ports.length ? line(T('win_no_ports')) : '',
        !known && now.startsWith('ble:') ? item(deviceName(), 'BLE', () => {}, true) : ''),
      el('div', {className: 'pair', style: 'margin-top:6px'}, button(T('obd_ble_scan'), scan), button(T('obd_pair_title'), () => api('open', {what: 'bluetooth'}))),
      ble ? el('div', {className: 'list'}, scanning ? line(T('obd_ble_scanning')) : ble.length ? '' : line(T('obd_ble_none_found')), ...ble.map(d => item(d.name, d.key.slice(4), () => choose(d.key, d.name), d.key === now))) : '',
      line(T('obd_type_value')), line(T('obd_pair_sub')), line(T('obd_adapter_notes')),
      el('h2', {textContent: T('obd_wifi_name')}), line(T('obd_wifi_ask')),
      el('div', {className: 'two'}, host, port, button(T('obd_wifi_save'), saveWifi, now.startsWith('wifi:') ? 'on' : '')),
      line(T('obd_wifi_places')),
      el('div', {className: 'list pair'}, ...common.places.map(([address, who]) => item(address, who, () => { [host.value, port.value] = address.split(':'); }))),
      line(T('obd_wifi_limits')),
      el('h2', {textContent: T('win_other')}),
      el('div', {className: 'pair'}, button(T('obd_simulator_choice'), () => choose('sim', ''), now === 'sim' ? 'on' : ''), button(T('obd_device_none'), () => choose('', ''), now ? '' : 'on')));
  }
  function fillCar() {
    const c = state.car, vin = v => v ? T('obd_from_vin', v) : T('obd_not_chosen'), put = async (what, v) => { if (v !== undefined) await api('car', {[what]: v}); };
    const number = async (k, what, now, by) => { const title = T(k, T(imperial() ? 'unit_gallon' : 'unit_litre')), v = await form(title, [input(title, now ? String(+(now * by).toFixed(3)) : '', {inputMode: 'decimal'})], T('obd_save')); if (v) put(what, (typed(v[0]) || 0) / by); };
    car.replaceChildren(el('h2', {textContent: T('obd_section_car')}), el('div', {className: 'list'},
      ...(state.cars.length > 1 ? state.cars.map(x => item(carTitle(x), '', () => api('garage', {do: 'switch', id: x.id}), x.id === c.id)) : [])),
      el('div', {className: 'list pair'},
        item(T('obd_make_title'), c?.make || vin(c?.makeShown), async () => put('make', await pick(T('obd_make_title'), common.makes, {free: true, none: T('obd_make_none')}))),
        item(T('obd_model_title'), c?.model || T('obd_not_chosen'), async () => put('model', await pick(T('obd_model_title'), [], {free: true, none: T('obd_model_none'), more: api('models')}))),
        item(T('obd_year_title'), c?.year ? String(c.year) : vin(c?.yearShown), async () => put('year', await pick(T('obd_year_title'), start.years.map(String), {none: T('obd_year_unknown')}))),
        c ? item(T('car_name'), c.name || T('obd_not_chosen'), async () => put('name', await modal('picker', done => { const i = el('input', {value: c.name}); return [el('h1', {textContent: T('car_name')}), i, el('div', {className: 'end'}, button(T('obd_cancel'), () => done()), button(T('obd_save'), () => done(i.value), 'strong'))]; }))) : '',
        c ? item(T('car_fuel'), T(c.fuel ? fuelText(c.fuel) : 'car_fuel_auto'), async () => { const all = ['petrol', 'diesel', 'lpg', 'ethanol', 'electric', 'petrol+electric', 'diesel+electric', 'petrol+lpg'], v = await pick(T('car_fuel'), all.map(k => T(fuelText(k))), {none: T('car_fuel_auto')}); if (v !== undefined) put('fuel', all.find(k => T(fuelText(k)) === v) || ''); }) : '',
        c ? item(T('car_cc'), c.cc ? num(c.cc, 0) : T('obd_not_chosen'), () => number('car_cc', 'cc', c.cc, 1)) : '',
        c ? item(T('car_price', T(imperial() ? 'unit_gallon' : 'unit_litre')), c.price ? num(c.price * (imperial() ? LITRES_GALLON : 1), 3) : T('obd_not_chosen'), () => number('car_price', 'price', c.price, imperial() ? LITRES_GALLON : 1)) : '',
        c ? button(T('car_add'), () => api('garage', {do: 'add'})) : '',
        c ? button(T('car_remove'), async () => { if (await confirm2(T('car_remove'), T('car_remove_msg', carTitle(c)), T('car_remove_go'), true)) api('garage', {do: 'remove', id: c.id}); }) : ''),
      c?.vin ? line(`${T('obd_vin_title')}: ${c.vin}`) : '', line(T('obd_car_hint')));
  }
  function fillLook() {
    look.replaceChildren(el('h2', {textContent: T('app_section_look')}), el('small', {textContent: T('temp_unit_title')}), el('div', {className: 'pair', style: 'grid-template-columns:repeat(3,1fr)'},
      ...[['auto', T('temp_unit_auto', start.fahrenheit ? '°F' : '°C')], ['c', '°C'], ['f', '°F']].map(([k, t]) => button(t, () => api('save', {temp: k}), state.temp === k ? 'on' : ''))),
      el('small', {textContent: T('units_title')}), el('div', {className: 'pair', style: 'grid-template-columns:repeat(3,1fr)'},
        ...['auto', 'metric', 'imperial'].map(k => button(T('units_' + k), () => api('save', {units: k}), state.units === k ? 'on' : ''))),
      el('h2', {textContent: T('app_section_help')}), button(`${T('obd_log_title')}: ${T('obd_log_share')}`, () => api('open', {what: 'log'})), line(T('app_about', common.version)));
  }
  let seen = [];
  const closed = modal('dialog', done => [el('h1', {textContent: T('obd_settings_title')}), line(T('obd_settings_hint')), status, adapter, car, look, el('div', {className: 'end'}, button(T('win_close'), () => done(), 'strong'))]);
  refreshSettings = () => {
    const [text, color] = statusText(), next = [JSON.stringify([state.adapterKey, state.adapterName]), JSON.stringify([state.car, state.cars, state.units]), state.temp + state.units];
    status.textContent = '● ' + text; status.className = color;
    [fillAdapter, fillCar, fillLook].forEach((f, i) => { if (next[i] !== seen[i]) f(); });
    seen = next;
  };
  refreshSettings();
  readPorts();
  closed.then(() => { refreshSettings = null; });
}

// ---- avvio ----

async function follow() {
  let version = null;
  for (;;) {
    try {
      const s = await api('now', {version});
      version = s.version;
      state = s;
      show();
    } catch (e) { console.warn(e); await new Promise(r => setTimeout(r, 1000)); }
  }
}
const full = () => { if (!document.documentElement.classList.toggle('full')) document.documentElement.classList.remove('mirror'); api('full'); };

(async () => {
  [common, skins, start] = await Promise.all([fetch('comuni.json').then(r => r.json()), fetch('cruscotti.json').then(r => r.json()), api('start')]);
  texts = common.texts[start.lang];
  for (const p of common.pids) PID[p.id] = p;
  document.documentElement.lang = start.lang;
  $('settings').textContent = T('obd_settings_title');
  $('full').textContent = T('win_full');
  $('settings').onclick = settings;
  $('tools').onclick = () => tools();
  $('cluster').onclick = () => { if (document.documentElement.classList.contains('mirror')) full(); };
  $('style').onclick = chooseStyle;
  $('full').onclick = full;
  $('cluster').ondblclick = () => { if (!document.documentElement.classList.contains('mirror')) full(); };
  $('message').onclick = () => { if (state.status === 'NOT_SET') settings(); };
  addEventListener('keydown', e => { if (e.key === 'F11' || e.key === 'Escape' && document.documentElement.classList.contains('full')) { e.preventDefault(); full(); } });
  new ResizeObserver(wake).observe($('cluster'));
  setInterval(() => { const m = new Date().getMinutes(); if (m !== minute) { minute = m; wake(); } }, 2000);
  follow();
})();
