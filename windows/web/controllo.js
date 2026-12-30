// Controllo rapido: quello che l'auto dice, in parole semplici. Gemello di QuickCheck.kt: stessi limiti, stesso ordine.
'use strict';

const LEVELS = ['ok', 'wait', 'bad'], VERDICT = ['qc_ok', 'qc_warn', 'qc_bad'];
/** Dallo stato alle cose trovate: {level: 0 bene, 1 da guardare, 2 male; text; args: testo, numero, {name: valore} o {id, v}}. */
function quickCheck({values, volts, mil, diag: d}) {
  const out = [], add = (level, text, ...args) => out.push({level, text, args});
  const grade = (x, warn, bad) => x > bad ? 2 : x > warn ? 1 : 0, v = i => values[i] ?? null, shown = (id, x) => ({id, v: x});
  const codes = (...lists) => [...new Set(lists.flatMap(l => l ? l.codes.map(c => c[0]) : []))];

  const stored = codes(d?.stored, d?.maker), pending = codes(d?.pending).filter(c => !stored.includes(c));
  if (mil === true) add(2, 'qc_codes_mil', stored.join(', ') || '—');
  else if (stored.length) add(1, 'qc_codes', stored.join(', '));
  else if (d?.stored?.outcome === 'ok') add(0, 'qc_codes_none');
  else add(1, 'qc_codes_unread');
  if (pending.length) add(1, 'qc_pending', pending.join(', '));

  const rpm = v('RPM'), running = rpm > 400, coolant = v('COOLANT');
  if (coolant != null && rpm != null) {
    if (coolant > 106) add(grade(coolant, 106, 112), 'qc_hot', {name: 'COOLANT'}, shown('COOLANT', coolant));
    else if (coolant < 70) add(0, 'qc_cold', shown('COOLANT', coolant));
    else add(0, 'qc_normal', {name: 'COOLANT'}, shown('COOLANT', coolant));
  }
  for (const [id, warn, bad] of [['OIL', 130, 145], ['GEAR_OIL', 120, 135]]) if (v(id) != null) {
    const l = grade(v(id), warn, bad);
    add(l, l ? 'qc_hot' : 'qc_normal', {name: id}, shown(id, v(id)));
  }

  // La correzione piu' lontana da zero fra le bancate, a motore caldo: a freddo la miscela e' ricca apposta.
  if (running && coolant >= 70) {
    const trims = [1, 2].filter(n => v('TRIM_LONG_' + n) != null).map(n => v('TRIM_LONG_' + n) + (v('TRIM_SHORT_' + n) ?? 0));
    if (trims.length) {
      const x = trims.reduce((a, b) => Math.abs(b) > Math.abs(a) ? b : a);
      add(grade(Math.abs(x), 12, 25), Math.abs(x) <= 12 ? 'qc_mix_ok' : x > 0 ? 'qc_mix_lean' : 'qc_mix_rich', shown('TRIM_LONG_1', x));
    }
  }

  // Sotto gli 8 V o sopra i 18 non e' la batteria di un'auto.
  const u = v('VOLTAGE') ?? volts;
  if (u >= 8 && u <= 18) {
    if (u > 15.2) add(2, 'qc_12v_high', shown('VOLTAGE', u));
    else if (running && u < 12.8) add(u < 12.2 ? 2 : 1, 'qc_12v_weak', shown('VOLTAGE', u));
    else if (!running && u < 12.3) add(u < 11.8 ? 2 : 1, 'qc_12v_low', shown('VOLTAGE', u));
    else add(0, 'qc_12v_ok', shown('VOLTAGE', u));
  }

  const checks = (d?.sinceClear?.ecus || []).flatMap(e => e.done), left = checks.filter(m => !m[1]).length;
  if (checks.length) left ? add(1, 'qc_not_ready', left) : add(0, 'qc_ready');
  if (v('KM_CLEAR') != null && v('KM_CLEAR') < 100) add(1, 'qc_cleared', shown('KM_CLEAR', v('KM_CLEAR')));

  const soh = v('EV_SOH'), delta = v('EV_CELL_DELTA');
  if (soh >= 80) add(0, 'qc_normal', {name: 'EV_SOH'}, shown('EV_SOH', soh)); else if (soh != null) add(soh < 70 ? 2 : 1, 'qc_soh_low', shown('EV_SOH', soh));
  // Sotto sforzo o in carica le celle si allontanano da sole.
  if (delta != null && Math.abs(v('EV_POWER') ?? 0) < 5) {
    const l = grade(delta, 60, 150);
    l ? add(l, 'qc_cells', shown('EV_CELL_DELTA', delta)) : add(0, 'qc_normal', {name: 'EV_CELL_DELTA'}, shown('EV_CELL_DELTA', delta));
  }

  const pairs = [['TYRE_FL', 'TYRE_FR'], ['TYRE_RL', 'TYRE_RR']], tyres = pairs.flat().filter(i => v(i) != null), low = tyres.filter(i => v(i) < 1.8);
  for (const i of low) add(v(i) < 1.5 ? 2 : 1, 'qc_tyre_low', {name: i}, shown(i, v(i)));
  let far = false;
  for (const [a, b] of pairs) if (v(a) != null && v(b) != null) {
    const i = v(a) < v(b) ? a : b;
    if (Math.abs(v(a) - v(b)) > 0.3 && !low.includes(i)) { far = true; add(1, 'qc_tyre_diff', {name: i}, shown(i, v(i))); }
  }
  if (tyres.length === 4 && !low.length && !far) add(0, 'qc_tyres_ok', shown('TYRE_FL', Math.min(...tyres.map(v))), shown('TYRE_FL', Math.max(...tyres.map(v))));
  return out.sort((a, b) => b.level - a.level);
}
const quickText = f => (f.level ? '⚠  ' : '✓  ') + T(f.text, ...f.args.map(a => a.name ? name(PID[a.name]) : a.id ? written(PID[a.id], a.v) : a));
