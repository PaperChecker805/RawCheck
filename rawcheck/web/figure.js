/* The comparison figure: figure(f) draws the small charts that engine/figure.py put together, in one fixed style. Used by the program, by exported pages and by the web site. Wide pale line below, thin orange line on top; a sentence over every chart; numbers with their units on the axes. */
(function () {
  const TR = t => window.TR ? window.TR(t) : t;                                          // exported pages come translated
  const NS = 'http://www.w3.org/2000/svg', el = (n, a, t) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); if (t != null) e.textContent = t; return e; }, div = (c, t) => { const e = document.createElement('div'); e.className = c; if (t != null) e.textContent = t; return e; };
  const W = 470, H = 262, L = 58, R = 12, T = 10, B = 44, w = W - L - R, h = H - T - B;
  const step = (a, b, n) => { const s = (b - a) / n || 1, p = 10 ** Math.floor(Math.log10(s)); return [1, 2, 2.5, 5, 10].find(k => k * p >= s * .999) * p; };
  const ticks = (a, b, n) => { const q = step(a, b, n), o = []; for (let v = Math.ceil(a / q - 1e-9) * q; v <= b + q * 1e-6; v += q) o.push(Math.abs(v) < q * 1e-9 ? 0 : v); return [o, q]; };
  const lab = (v, q) => { const d = Math.max(0, -Math.floor(Math.log10(q) + 1e-9) + (/^2.5/.test((q / 10 ** Math.floor(Math.log10(q) + 1e-9)).toFixed(1)) ? 1 : 0)); return Math.abs(v) >= 1e6 ? v.toExponential(0) : v.toLocaleString('en-US', { minimumFractionDigits: Math.min(d, 6), maximumFractionDigits: Math.min(d, 6) }); };
  function plot(p) {
    const s = el('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': p.t }), X = p.s.flatMap(q => q.x).filter(v => v != null), Y = p.s.flatMap(q => q.y).filter(v => v != null && (!p.log || v > 0)); let [a, b] = [Math.min(...X), Math.max(...X)], [c, d] = p.lim || [Math.min(...Y), Math.max(...Y)];
    if (p.log) { c = Math.log10(c); d = Math.log10(d); } if (a === b) b = a + 1; if (c === d) { c -= Math.abs(c) * .1 || 1; d += Math.abs(d) * .1 || 1; } if (!p.lim) { const m = (d - c) * .07; c -= m; d += m; } const pad = (b - a) * .02; a -= pad; b += pad;
    const x = v => L + (v - a) / (b - a) * w, y = v => T + h - ((p.log ? Math.log10(v) : v) - c) / (d - c) * h;
    if (p.log) { const q = Math.max(1, Math.ceil((d - c) / 6)); for (let k = Math.ceil(c); k <= d; k += q) { const Y0 = T + h - (k - c) / (d - c) * h; s.append(el('line', { x1: L, x2: W - R, y1: Y0, y2: Y0, class: 'g' })); const t = el('text', { x: L - 6, y: Y0 + 4, class: 'k', 'text-anchor': 'end' }, '10'); t.append(el('tspan', { dy: -4, 'font-size': 8.5 }, String(k).replace('-', '−'))); s.append(t); } }
    else { const [K, q] = ticks(c, d, 5); for (const v of K) s.append(el('line', { x1: L, x2: W - R, y1: y(v), y2: y(v), class: 'g' }), el('text', { x: L - 6, y: y(v) + 4, class: 'k', 'text-anchor': 'end' }, lab(v, q).replace('-', '−'))); }
    { const [K, q] = ticks(a, b, 6); for (const v of K) s.append(el('line', { x1: x(v), x2: x(v), y1: T, y2: T + h, class: 'g' }), el('text', { x: x(v), y: T + h + 16, class: 'k', 'text-anchor': 'middle' }, lab(v, q).replace('-', '−'))); }
    (p.bands || []).forEach(([u, v], i) => s.append(el('rect', { x: Math.min(x(u), x(v)), y: T, width: Math.max(2.5, Math.abs(x(v) - x(u))), height: h, class: 'b' + i % 2 })));
    s.append(el('path', { d: `M${L} ${T}V${T + h}H${W - R}`, class: 'ax' }), el('text', { x: L + w / 2, y: H - 7, class: 'l', 'text-anchor': 'middle' }, p.x), el('text', { transform: `translate(12 ${T + h / 2}) rotate(-90)`, class: 'l', 'text-anchor': 'middle' }, p.y));
    const id = 'c' + Math.random().toString(36).slice(2), cp = el('clipPath', { id }); cp.append(el('rect', { x: L, y: T - 3, width: w, height: h + 6 })); const G = el('g', { 'clip-path': `url(#${id})` }); s.append(cp, G);
    for (const q of p.s) {
      if (q.c === 'dot') { q.x.forEach((v, i) => v != null && q.y[i] != null && G.append(el('circle', { cx: x(v).toFixed(1), cy: y(q.y[i]).toFixed(1), r: q.x.length > 400 ? 1.6 : 2.3, class: 'over' }))); continue; }
      let D = '', pen = 0; q.x.forEach((v, i) => { const u = q.y[i]; if (v == null || u == null || p.log && u <= 0) { pen = 0; return; } D += (pen ? 'L' : 'M') + x(v).toFixed(1) + ' ' + y(u).toFixed(1); pen = 1; }); G.append(el('path', { d: D, class: q.c })); if (p.dots && q.c === 'over') q.x.forEach((v, i) => v != null && q.y[i] != null && G.append(el('circle', { cx: x(v), cy: y(q.y[i]), r: 2.4, class: 'over' })));
    }
    return s;
  }
  /* the names that turn up on most axes, in Chinese; units stay */
  const ZHN = { time: '时间', current: '电流', voltage: '电压', 'gate voltage': '栅压', 'current density': '电流密度', resistance: '电阻', conductance: '电导', cycle: '循环次数', cycles: '循环次数', 'cycle number': '循环次数', wavelength: '波长', intensity: '强度', frequency: '频率', temperature: '温度', epoch: '训练轮次', epochs: '训练轮次', accuracy: '准确率', potential: '电位', capacitance: '电容', strain: '应变', stress: '应力', pressure: '压力', 'raman shift': '拉曼位移', absorbance: '吸光度', voltages: '电压', currents: '电流' };
  const axn = t => { if (window.EN || !t) return TR(t || ''); const m = t.match(/^\s*([A-Za-z ]+?)\s*((?:[(\[/×].*)?)$/), z = m && ZHN[m[1].toLowerCase()]; return z ? (z + ' ' + m[2]).trim() : TR(t); };
  const join = t => t.replace(/([\u4e00-\u9fff]) (?=[\u4e00-\u9fff])/g, '$1');           // no gap between Chinese words
  window.axisName = axn;
  function table(p) { const t = document.createElement('table'); p.table.forEach((r, i) => { const tr = document.createElement('tr'); r.forEach(c => { const d = document.createElement(i ? 'td' : 'th'); if (Array.isArray(c)) { const m = document.createElement('mark'); m.textContent = c[1]; d.append(c[0], m, c[2]); } else d.textContent = TR(c); tr.append(d); }); t.append(tr); }); return t; }
  window.figure = f => {
    const root = div('cmpfig'), g = div('fps' + (f.panels.length === 1 ? ' single' : '')); f.panels.forEach((p, i) => {
      const b = div('fp'), t = div('ft'); if (f.panels.length > 1) { const k = document.createElement('b'); k.textContent = 'ABCD'[i]; t.append(k); } t.append(join(TR(p.t))); b.append(t);
      const N = p.table ? [] : [...p.s.filter(q => q.name).map(q => [q.c, q.name]), ...(p.bands || []).map((q, i) => ['b' + i % 2, q[2]]).filter(q => q[1])]; if (N.length) { const l = div('fl'); N.forEach(([c, n]) => { const s = document.createElement('span'), i = document.createElement('i'); i.className = c; s.append(i, join(TR(n))); l.append(s); }); b.append(l); }
      b.append(p.table ? table(p) : plot({ ...p, x: axn(p.x), y: axn(p.y) })); if (p.note) b.append(div('fn', TR(p.note))); g.append(b);
    }); root.append(g); if (f.src) root.append(div('fn fs', (window.EN ? 'Data: ' : '数据：') + TR(f.src))); return root;
  };
})();
