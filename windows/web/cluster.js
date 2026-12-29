// Disegna i cruscotti descritti in cruscotti.json (tools/stili.py). Lo stesso disegno, riga per riga, sta in DashSkins.kt per Android.
'use strict';

const Cluster = (() => {
  const MIN = {SPEED: 0, RPM: 0, COOLANT: 40, FUEL: 0, LOAD: 0, VOLTAGE: 10, OIL: 30};
  const MAX = {SPEED: 240, RPM: 8000, COOLANT: 130, FUEL: 100, LOAD: 100, VOLTAGE: 16, OIL: 150};
  const NEEDLES = ['SPEED', 'RPM', 'COOLANT', 'FUEL', 'LOAD'];
  const EXTRAS = ['LOAD', 'THROTTLE', 'OIL', 'INTAKE', 'VOLTAGE', 'MAP', 'AMBIENT'];
  const RED = '#FF4D4D', AMBER = '#FFB547';
  const FONT = {
    cond: ['400', '"Bahnschrift Condensed","Bahnschrift SemiCondensed","Arial Narrow",sans-serif'], condb: ['700', '"Bahnschrift Condensed","Bahnschrift SemiCondensed","Arial Narrow",sans-serif'],
    condi: ['italic 700', '"Bahnschrift Condensed","Bahnschrift SemiCondensed","Arial Narrow",sans-serif'], sans: ['400', '"Segoe UI",sans-serif'], sansb: ['600', '"Segoe UI",sans-serif'],
    light: ['300', '"Segoe UI Light","Segoe UI",sans-serif'], thin: ['200', '"Segoe UI Light","Segoe UI",sans-serif'], wide: ['600', 'Bahnschrift,"Segoe UI",sans-serif'],
    round: ['400', '"Segoe UI Variable Display","Trebuchet MS",sans-serif'], serif: ['400', 'Georgia,serif'], mono: ['400', 'Consolas,monospace'], monob: ['700', 'Consolas,monospace'],
  };
  const ICON = {
    obd: 'M7,4V6H10V8H7L5,10V13H3V10H1V18H3V15H5V18H8L10,20H18V16H20V19H23V9H20V12H18V8H12V6H15V4H7Z',
    thermo: 'M15,13V5A3,3 0 0,0 9,5V13A5,5 0 1,0 15,13M12,4A1,1 0 0,1 13,5V8H11V5A1,1 0 0,1 12,4Z',
    fuel: 'M18,10A1,1 0 0,1 17,9A1,1 0 0,1 18,8A1,1 0 0,1 19,9A1,1 0 0,1 18,10M12,10H6V5H12M19.77,7.23L19.78,7.22L16.06,3.5L15,4.56L17.11,6.67C16.17,7 15.5,7.93 15.5,9A2.5,2.5 0 0,0 18,11.5C18.36,11.5 18.69,11.42 19,11.29V18.5A1,1 0 0,1 18,19.5A1,1 0 0,1 17,18.5V14A2,2 0 0,0 15,12H14V5A2,2 0 0,0 12,3H6A2,2 0 0,0 4,5V21H14V13.5H15.5V18.5A2.5,2.5 0 0,0 18,21A2.5,2.5 0 0,0 20.5,18.5V9C20.5,8.31 20.22,7.68 19.77,7.23Z',
    battery: 'M15.67,4H14V2h-4v2H8.33C7.6,4 7,4.6 7,5.33v15.33C7,21.4 7.6,22 8.33,22h7.33c0.74,0 1.34,-0.6 1.34,-1.33V5.33C17,4.6 16.4,4 15.67,4z',
  };
  const SEGMENTS = {0: 'abcdef', 1: 'bc', 2: 'abdeg', 3: 'abcdg', 4: 'bcfg', 5: 'acdfg', 6: 'acdefg', 7: 'abc', 8: 'abcdefg', 9: 'abcdfg', '-': 'g'};
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const rad = d => d * Math.PI / 180;
  const rgba = c => [1, 3, 5, 7].map(i => i === 7 ? (c.length > 7 ? parseInt(c.slice(7, 9), 16) / 255 : 1) : parseInt(c.slice(i, i + 2), 16));
  const css = ([r, g, b, a]) => `rgba(${Math.round(r)},${Math.round(g)},${Math.round(b)},${a})`;
  const fade = (c, k) => { const p = rgba(c); p[3] *= k; return css(p); };
  const blend = (a, b, t) => { const p = rgba(a), q = rgba(b); return css(p.map((v, i) => v + (q[i] - v) * t)); };
  // Il colore di una scala a gradini o sfumata nel punto at (0-1).
  const at = (cols, x, mix) => {
    let i = 0;
    while (i < cols.length - 1 && x >= cols[i + 1][0]) i++;
    if (!mix || i === cols.length - 1) return css(rgba(cols[i][1]));
    return blend(cols[i][1], cols[i + 1][1], (x - cols[i][0]) / (cols[i + 1][0] - cols[i][0]));
  };
  const icons = {};

  class Drawing {
    // s: {shown, has, values, text(chiave), format(id) -> testo, unit(id), label(id), degrees(Celsius), symbol, clock, lamps: [[icona, colore]], warn(id) -> colore o null, now}
    constructor(c, s) { this.c = c; this.s = s; }

    has(g) { return NEEDLES.includes(g) ? this.s.has[g] : this.s.values[g] != null; }
    val(g) { return NEEDLES.includes(g) ? this.s.shown[g] : this.s.values[g]; }
    frac(g, lo = MIN[g], hi = MAX[g]) { return this.val(g) == null ? 0 : clamp((this.val(g) - lo) / (hi - lo), 0, 1); }
    number(g) {
      if (!this.has(g)) return '--';
      return g === 'RPM' ? String(Math.round(this.val(g) / 10) * 10) : g === 'SPEED' ? String(Math.round(this.val(g))) : this.s.format(g);
    }

    font(name, h) { const f = FONT[name] || FONT.sans; this.c.font = `${f[0]} ${h}px ${f[1]}`; }
    // Il testo col centro delle maiuscole in y; [max] lo rimpicciolisce per farcelo stare.
    write(t, x, y, h, color, font, al, max, glow) {
      const c = this.c;
      this.font(font, h);
      if (max) { const w = c.measureText(t).width; if (w > max) { h *= max / w; this.font(font, h); } }
      c.textAlign = al === 'l' ? 'left' : al === 'r' ? 'right' : 'center';
      if (glow) { c.strokeStyle = fade(glow, 0.22); c.lineJoin = 'round'; for (const k of [0.16, 0.08]) { c.lineWidth = h * k; c.strokeText(t, x, y + h * 0.36); } }
      c.fillStyle = color;
      c.fillText(t, x, y + h * 0.36);
    }

    circle(x, y, r, fill, stroke, lw) {
      const c = this.c;
      c.beginPath(); c.arc(x, y, Math.max(0, r), 0, 2 * Math.PI);
      if (fill) { c.fillStyle = fill; c.fill(); }
      if (stroke) { c.strokeStyle = stroke; c.lineWidth = lw; c.stroke(); }
    }
    // Arco da a gradi per s gradi (negativi = al contrario), senza punte tonde.
    sweep(x, y, r, a, s, lw, color) {
      const c = this.c;
      c.beginPath(); c.arc(x, y, r, rad(a), rad(a + s), s < 0);
      c.lineCap = 'butt'; c.lineWidth = lw; c.strokeStyle = color; c.stroke();
    }
    seg(x, y, x2, y2, lw, color, round) {
      const c = this.c;
      c.beginPath(); c.moveTo(x, y); c.lineTo(x2, y2);
      c.lineCap = round ? 'round' : 'butt'; c.lineWidth = lw; c.strokeStyle = color; c.stroke();
    }
    poly(p, color) {
      const c = this.c;
      c.beginPath(); c.moveTo(p[0], p[1]);
      for (let i = 2; i < p.length; i += 2) c.lineTo(p[i], p[i + 1]);
      c.closePath(); c.fillStyle = color; c.fill();
    }
    box(x, y, w, h, r, fill, stroke, lw) {
      const c = this.c;
      c.beginPath(); c.roundRect(x, y, Math.max(0, w), Math.max(0, h), Math.min(r || 0, w / 2, h / 2));
      if (fill) { c.fillStyle = fill; c.fill(); }
      if (stroke) { c.strokeStyle = stroke; c.lineWidth = lw; c.stroke(); }
    }
    vertical(y, h, a, b) { const g = this.c.createLinearGradient(0, y, 0, y + h); g.addColorStop(0, css(rgba(a))); g.addColorStop(1, css(rgba(b))); return g; }

    draw(list) {
      const used = new Set(list.flatMap(e => [e.g, e.rg]));
      this.free = EXTRAS.filter(i => !used.has(i) && this.s.values[i] != null);
      for (const e of list) this['el_' + e.t](e);
    }

    // Un testo: chiave dell'app con la @, se no com'e'; i gradi nell'unita' scelta.
    named(t) { return t[0] === '@' ? this.s.text(t.slice(1)) : t.replace('°C', this.s.symbol); }

    el_rect(e) { this.box(e.x, e.y, e.w, e.h, e.rr, Array.isArray(e.c) ? this.vertical(e.y, e.h, ...e.c) : e.c, e.line, e.lw); }
    el_line(e) { this.seg(e.x, e.y, e.x2, e.y2, e.lw, e.c); }
    el_circle(e) { this.circle(e.x, e.y, e.r, e.c && this.vertical(e.y - e.r, 2 * e.r, ...e.c), e.line, e.lw); }
    el_text(e) {
      if (e.blink && Math.floor(this.s.now / 600) % 2) return;
      let t = this.named(e.s);
      if (e.up) t = t.toUpperCase();
      this.write(t, e.x, e.y, e.h, e.c, e.font, e.al, e.mx);
    }
    el_clock(e) { this.write(this.s.clock, e.x, e.y, e.h, e.c, e.font, e.al); }
    icon(i, x, y, h, color) {
      const c = this.c;
      c.save(); c.translate(x - h / 2, y - h / 2); c.scale(h / 24, h / 24);
      c.fillStyle = color; c.fill(icons[i] ||= new Path2D(ICON[i])); c.restore();
    }
    el_icon(e) { this.icon(e.i, e.x, e.y, e.h, this.s.warn(e.g) || e.c); }
    el_lamps(e) {
      const l = this.s.lamps, gap = e.h * 1.35;
      l.forEach(([i, color], k) => this.icon(i, e.x + (k - (l.length - 1) / 2) * gap, e.y, e.h, color));
    }
    el_extras(e) {
      const ids = this.free.slice(e.skip || 0, (e.skip || 0) + e.cols * e.rows), cw = e.w / e.cols, ch = e.h / e.rows;
      ids.forEach((id, k) => {
        const x = e.x + cw * (k % e.cols + 0.5), y = e.y + ch * Math.floor(k / e.cols), h = Math.min(ch, 16);
        this.write(this.s.label(id), x, y + h * 0.24, h * 0.27, e.muted, e.font, 'c', cw * 0.92);
        this.write(`${this.s.format(id)} ${this.s.unit(id)}`, x, y + h * 0.66, h * 0.44, e.c, e.font, 'c', cw * 0.92);
      });
    }

    el_num(e) {
      const t = this.number(e.g), c = this.s.warn(e.g) || e.c;
      if (e.font === 'seg' || e.font === 'nixie') return this.digits(this.has(e.g) ? t.slice(-e.d).padStart(e.d) : '-'.repeat(e.d), e, c);
      this.write(t + (e.u && t !== '--' ? this.named(e.u) : ''), e.x, e.y, e.h, c, e.font, e.al, e.mx, e.glow);
    }
    digits(t, e, color) {
      const h = e.h, dw = h * 0.56, step = e.font === 'seg' ? dw * 1.3 : h * 0.72;
      let x = e.x - (step * e.d) / 2;
      for (const ch of t) {
        if (e.font === 'seg') this.segment(ch, x + (step - dw) / 2, e.y - h / 2, h, color);
        else this.tube(ch, x + step / 2, e.y, h, color);
        x += step;
      }
    }
    segment(ch, x, y, h, color) {
      const w = h * 0.56, t = h * 0.11, half = h / 2, g = t * 0.25, on = SEGMENTS[ch] || '';
      const s = (id, x0, y0, x1, y1) => this.box(x + x0, y + y0, x1 - x0, y1 - y0, t / 2, on.includes(id) ? color : fade('#FFFFFF', 0.05));
      s('a', t, 0, w - t, t); s('b', w - t, t + g, w, half - g); s('c', w - t, half + g, w, h - t - g); s('d', t, h - t, w - t, h);
      s('e', 0, half + g, t, h - t - g); s('f', 0, t + g, t, half - g); s('g', t, half - t / 2, w - t, half + t / 2);
    }
    tube(ch, x, y, h, color) {
      const w = h * 0.64;
      this.box(x - w / 2, y - h / 2, w, h, w * 0.45, '#120A05', '#FFFFFF2E', h * 0.012);
      this.write('8', x, y, h * 0.66, '#FFFFFF0C', 'light');
      if (ch !== ' ') this.write(ch, x, y, h * 0.66, '#FFD9A8', 'light', 'c', 0, color);
      this.seg(x - w * 0.3, y - h * 0.3, x - w * 0.3, y + h * 0.18, h * 0.02, '#FFFFFF26', 1);
    }

    el_bar(e) {
      const lo = e.lo ?? MIN[e.g], hi = e.hi ?? MAX[e.g], f = this.has(e.g) ? this.frac(e.g, lo, hi) : 0, warn = this.s.warn(e.g);
      const col = k => e.cols.length === 1 && warn ? warn : at(e.cols, k, e.mix);
      if (!e.n) {
        const thick = e.v ? e.w : e.h, r = e.round ? thick / 2 : 0;
        this.box(e.x, e.y, e.w, e.h, r, e.off || fade(e.cols[0][1], 0.16));
        if (f <= 0) return;
        const c = col(f);
        if (e.glow) { const g = thick; this.box(e.x - g / 2, e.v ? e.y + e.h * (1 - f) - g / 2 : e.y - g / 2, (e.v ? e.w : e.w * f) + g, (e.v ? e.h * f : e.h) + g, r + g / 2, fade(e.cols[0][1], 0.3)); }
        this.box(e.x, e.v ? e.y + e.h * (1 - f) : e.y, e.v ? e.w : e.w * f, e.v ? e.h * f : e.h, r, c);
        return;
      }
      const lit = Math.round(f * e.n), cw = e.w / e.n;
      for (let k = 0; k < e.n; k++) {
        const c = col(k / e.n), h = e.h0 ? e.h * (e.h0 + (1 - e.h0) * (k / (e.n - 1)) ** 1.4) : e.h;
        this.c.globalAlpha = k < lit ? 1 : 0.14;
        if (e.dot) this.circle(e.x + cw * (k + 0.5), e.y + e.h / 2, Math.min(cw * 0.4, e.h / 2), c);
        else this.box(e.x + cw * (k + 0.12), e.y + e.h - h, cw * 0.76, h, 0, c);
      }
      this.c.globalAlpha = 1;
    }
    el_arc(e) {
      const f = this.has(e.g) ? this.frac(e.g) : 0;
      if (!e.n) {
        this.sweep(e.x, e.y, e.r, e.a, e.s, e.w, e.off || fade(e.cols[0][1], 0.16));
        if (f <= 0 || e.only) return;
        if (e.glow) for (const k of [4, 2.4]) this.sweep(e.x, e.y, e.r, e.a, e.s * f, e.w * k, fade(e.cols[0][1], 0.16));
        this.sweep(e.x, e.y, e.r, e.a, e.s * f, e.w, at(e.cols, f, e.mix));
        return;
      }
      const lit = Math.round(f * e.n), step = e.s / e.n, gap = e.mix ? 0 : 0.14;
      for (let k = 0; k < e.n; k++) {
        if (e.mix && k >= lit) break;  // lo sfumato ha gia' il suo fondo
        const c = at(e.cols, k / e.n, e.mix);
        this.c.globalAlpha = k < lit ? 1 : 0.14;
        this.sweep(e.x, e.y, e.r, e.a + step * (k + gap), step * (1 - 2 * gap) + (e.mix ? 0.3 : 0), e.w, c);
      }
      this.c.globalAlpha = 1;
    }

    el_scale(e) {
      const lo = MIN[e.g], hi = MAX[e.g], X = v => e.x + e.w * (v - lo) / (hi - lo), minor = e.minor || 2, n = Math.round((hi - lo) / e.step * minor);
      for (let k = 0; k <= n; k++) {
        const v = lo + k * e.step / minor, major = k % minor === 0, red = e.red && v >= e.red;
        this.seg(X(v), e.y, X(v), e.y + e.h * (major ? 1 : 0.55), major ? 0.6 : 0.35, red ? e.redc : e.tick);
        if (major && e.ns) this.write(String(v / (e.div || 1)), X(v), e.y + e.h + e.ns * 0.75, e.ns, red ? e.redc : e.num, e.font);
      }
      if (this.has(e.g)) this.box(X(lo) + e.w * this.frac(e.g) - 0.6, e.y - e.h * 0.35, 1.2, e.h * 1.6, 0.4, this.s.warn(e.g) || e.nc);
    }
    el_tape(e) {
      const c = this.c, v = this.has(e.g) ? this.val(e.g) : 0, px = e.w / e.span, mid = e.x + e.w / 2;
      c.save(); c.beginPath(); c.roundRect(e.x, e.y, e.w, e.h, e.rr); c.clip();
      this.box(e.x, e.y, e.w, e.h, 0, e.c);
      for (let k = Math.ceil((v - e.span / 2) / 5) - 2; k * 5 <= v + e.span / 2 + 10; k++) {
        const m = k * 5, x = mid + (m - v) * px;
        if (m < 0 || m > 300) continue;
        const ten = m % 10 === 0;
        this.seg(x, e.y + e.h, x, e.y + e.h * (ten ? 0.7 : 0.84), ten ? 0.8 : 0.4, e.tick);
        if (m % 20 === 0) this.write(String(m), x, e.y + e.h * 0.37, e.h * e.ns, e.num, e.font);
      }
      // Il nastro gira su un rullo: ai lati va in ombra.
      const g = c.createLinearGradient(e.x, 0, e.x + e.w, 0);
      for (const [p, a] of [[0, 0.75], [0.3, 0], [0.7, 0], [1, 0.75]]) g.addColorStop(p, `rgba(0,0,0,${a})`);
      c.fillStyle = g; c.fillRect(e.x, e.y, e.w, e.h);
      this.seg(mid, e.y, mid, e.y + e.h, 1.1, e.nc);
      c.restore();
    }

    el_dial(e) {
      const c = this.c, {x, y, r} = e, a = e.a ?? 135, s = e.s ?? 270, lo = e.min || 0, hi = e.max;
      const pos = (v, k) => { const t = rad(a + s * (v - lo) / (hi - lo)); return [x + Math.cos(t) * r * k, y + Math.sin(t) * r * k]; };
      if (e.face) {
        const g = c.createRadialGradient(x, y - r * 0.2, 0, x, y - r * 0.2, r * 1.2);
        g.addColorStop(0, e.face[0]); g.addColorStop(1, e.face[1]);
        this.circle(x, y, r, g);
      }
      if (e.rim !== 'none') {
        const metal = {chrome: ['#F8F9FA', '#83898E', '#E2E5E7', '#5F6569', '#F8F9FA'], gold: ['#F6E3A8', '#9C7430', '#EBCB7E', '#7C5A22', '#F6E3A8']}[e.rim];
        const w = r * (e.rimw || 0.05);
        let p = e.rimc;
        if (metal) { p = c.createConicGradient(0, x, y); metal.forEach((m, i) => p.addColorStop(i / 4, m)); }
        this.circle(x, y, r - w / 2, null, p, w);
        if (metal) { this.circle(x, y, r - w, null, '#00000080', r * 0.012); this.circle(x, y, r, null, '#00000080', r * 0.012); }
      }
      const tr = (e.tr || 0.92) - (e.rim !== 'none' && e.rimw > 0.05 ? e.rimw - 0.04 : 0), tl = e.tl || 0.12, tw = e.tw || 0.022;
      for (const [from, to, color] of e.bands || []) this.sweep(x, y, r * (tr - tl * 0.25), a + s * (from - lo) / (hi - lo), s * (to - from) / (hi - lo), r * tl * 0.5, color);
      if (e.red && !e.bands && e.redc && e.face) this.sweep(x, y, r * (tr - 0.02), a + s * (e.red - lo) / (hi - lo), s * (hi - e.red) / (hi - lo), r * 0.04, e.redc);
      const minor = e.minor || 1, n = Math.round((hi - lo) / e.step * minor);
      for (let k = 0; k <= n; k++) {
        const v = lo + k * e.step / minor, major = k % minor === 0, red = e.red && v >= e.red, color = red ? e.redc : e.tick;
        this.seg(...pos(v, tr), ...pos(v, tr - (major ? tl : tl * 0.55)), r * (major ? tw : tw * 0.5), color);
        const i = k / minor;
        if (!major || i % (e.every || 1)) continue;
        const mark = e.marks ? e.marks[i] : e.g === 'COOLANT' || e.g === 'OIL' ? String(this.s.degrees(v)) : String(Math.round(v / (e.div || 1)));
        if (mark) this.write(mark, ...pos(v, e.nr || 0.64), r * (e.ns || 0.15), red ? e.redc : e.num, e.font, 'c', 0, e.glow && e.num);
      }
      if (e.unit) this.write(this.named(e.unit), x, y + r * (e.uy ?? -0.28), r * (e.us || (e.ns > 0.2 ? 0.15 : 0.09)), e.unitc, e.font);
      if (e.ry) {
        this.write(this.number(e.rg || e.g), x, y + r * e.ry, r * e.rs, e.rc, e.rf);
        if (e.ru) this.write(this.s.text(e.ru.slice(1)), x, y + r * (e.ry + e.rs * 0.72), r * 0.075, e.unitc, e.rf);
      }
      if (e.nk === 'none') return;
      const color = e.g === 'RPM' || e.g === 'SPEED' ? e.nc : this.s.warn(e.g) || e.nc, L = r * (e.nl || 0.85), T = r * (e.nt ?? 0.16), W = r * (e.nw || 0.035);
      c.save(); c.translate(x, y); c.rotate(rad(a + s * (this.val(e.g) == null ? 0 : this.frac(e.g, lo, hi))));
      const shape = (dx, dy, p) => {
        c.translate(dx, dy);
        if (e.nk === 'taper') this.poly([L, 0, -T, -W, -T, W], p);
        else if (e.nk === 'sword') this.poly([L, 0, L * 0.62, -W, 0, -W * 0.45, -T, -W * 0.6, -T, W * 0.6, 0, W * 0.45, L * 0.62, W], p);
        else if (e.nk === 'dart') this.poly([L, 0, -T, -W, -T, W], p);
        else this.seg(-T, 0, L, 0, W * 2, p, 1);
        c.translate(-dx, -dy);
      };
      shape(r * 0.015, r * 0.02, '#00000045');
      shape(0, 0, color);
      c.restore();
      if (e.hub !== 0) { this.circle(x, y, r * (e.hub || 0.09), e.hubc || '#222222'); this.circle(x, y, r * (e.hub || 0.09) * 0.45, '#00000040'); }
    }

    el_screw(e) {
      this.circle(e.x, e.y, e.r, '#8C9188', '#00000099', e.r * 0.25);
      this.seg(e.x - e.r * 0.6, e.y - e.r * 0.35, e.x + e.r * 0.6, e.y + e.r * 0.35, e.r * 0.3, '#2A2D28');
    }
    el_weave(e) {  // fibra di carbonio
      for (let k = -260; k < 260; k += e.step) { this.seg(k, -50, k + 200, 150, e.step * 0.4, e.c); this.seg(k + 200, -50, k, 150, e.step * 0.4, e.c); }
    }
    el_wood(e) {  // le vene della radica: onde vicine, mai parallele
      const c = this.c;
      c.lineCap = 'butt';
      for (let k = -24; k < 64; k++) {
        c.beginPath();
        for (let x = -60; x <= 260; x += 5) {
          const y = k * 2.6 + 5 * Math.sin(x / 31 + k * 0.21) + 2.4 * Math.sin(x / 11 + k * 0.6) + 1.2 * Math.sin(x / 5.3 - k);
          x === -60 ? c.moveTo(x, y) : c.lineTo(x, y);
        }
        c.lineWidth = 0.35 + 0.55 * Math.abs(Math.sin(k * 1.7)); c.strokeStyle = fade(e.c, 0.25 + 0.35 * Math.abs(Math.sin(k * 2.3))); c.stroke();
      }
    }
    el_scan(e) {  // luce rossa che corre avanti e indietro
      const n = 8, p = this.s.now / 1100 % 2, dir = p < 1 ? 1 : -1, head = (p < 1 ? p : 2 - p) * (n - 1), cw = e.w / n;
      this.box(e.x, e.y, e.w, e.h, 0, '#0E1013', '#34393F', 0.4);
      for (let k = 0; k < n; k++) {
        const b = (head - k) * dir, g = b >= -0.5 ? Math.exp(-Math.max(0, b) * 0.9) * (b < 0 ? 1 + b * 2 : 1) : 0;
        this.box(e.x + cw * (k + 0.08), e.y + e.h * 0.18, cw * 0.84, e.h * 0.64, 0, blend('#200402', e.c, clamp(g, 0, 1)));
      }
    }
    el_voice(e) {  // tre colonne di barre che seguono il carico del motore
      const rows = 21, mid = 10, rh = e.h / rows, cw = e.w / 3, now = this.s.now;
      const level = this.has('LOAD') ? this.frac('LOAD') * (0.75 + 0.25 * Math.sin(now / 220)) : 0;
      this.box(e.x, e.y, e.w, e.h, 0, '#060303');
      for (let k = 0; k < 3; k++) {
        const side = k !== 1, reach = level * (0.82 + 0.18 * Math.sin(now / 37 + k * 2.1)) * (side ? 0.75 : 1) * (mid + 0.5);
        for (let i = 0; i < rows; i++) {
          const d = Math.abs(i - mid);
          if (d <= (side ? mid * 0.7 : mid + 0.5)) this.box(e.x + cw * (k + 0.2), e.y + rh * (i + 0.22), cw * 0.6, rh * 0.56, 0, d < reach ? e.c : '#2A0604');
        }
      }
    }
  }

  // Il cruscotto [skin] nel rettangolo w x h: il fondo riempie tutto, il disegno sta al centro.
  function paint(c, w, h, skin, s) {
    const wide = w / h > 1.42, dw = wide ? 200 : 100, k = Math.min(w / dw, h / 100);
    c.save();
    c.fillStyle = (g => (skin.bg.forEach((b, i) => g.addColorStop(i, b)), g))(c.createLinearGradient(0, 0, 0, h));
    c.fillRect(0, 0, w, h);
    c.translate((w - dw * k) / 2, (h - 100 * k) / 2);
    c.scale(k, k);
    new Drawing(c, s).draw(wide ? skin.wide : skin.square);
    c.restore();
  }

  // Le lancette: inseguono morbide il valore letto; all'inizio fanno il giro di prova.
  class Needles {
    constructor() { this.shown = Object.fromEntries(NEEDLES.map(i => [i, MIN[i]])); this.last = this.test = -1e6; }
    selfTest(now) { this.test = this.last = now; }
    step(now, values) {
      const k = 1 - Math.exp(-clamp(now - this.last, 0, 80) / 140);
      this.last = now;
      for (const i of NEEDLES) {
        const goal = now - this.test < 650 ? MAX[i] : values[i] == null ? MIN[i] : clamp(values[i], MIN[i], MAX[i]);
        this.shown[i] += (goal - this.shown[i]) * k;
      }
      return this.shown;
    }
    has(values) { return Object.fromEntries(NEEDLES.map(i => [i, values[i] != null])); }
  }
  return {paint, Needles, RED, AMBER};
})();
