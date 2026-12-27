/* English for the page. The table is en.txt; the program uses the same one (engine/lang.py works the same way). */
'use strict';
const EN = window.LANG === 'en', ZH = /[\u4e00-\u9fff]/, enE = new Map(), enP = [], enC = new Map(); window.EN = EN;
const STOPS = [['\n', '\n'], ['。', '. '], ['；', '; '], ['：', ': '], ['，', ', '], ['、', ', '], ['  ', '  ']], TAIL = { '。': '.', '；': ';', '：': ':', '，': ',' };
/* the sentence as given, and without a comma in front or a stop behind: sentences are taken apart at those */
function enForms(a, b) {
  a = a.replace(/^[ \n]+|[ \n]+$/g, ''); b = b.replace(/^\n+|\n+$/g, ''); const o = [[a, b]]; let c = a, d = b;
  if ('，；：'.includes(c[0]) && ',;:'.includes(d.trimStart()[0])) { c = c.slice(1); d = d.trimStart().slice(1).trimStart(); o.push([c, d]); }
  const e = d.trimEnd(); if (c.length > 1 && '。；：，'.includes(c[c.length - 1]) && '.;:,'.includes(e[e.length - 1])) o.push([c.slice(0, -1), e.slice(0, -1)]);
  return o;
}
function enLoad(t) {
  const esc = x => x.replace(/[.*+?^${}()|[\]\\\/]/g, '\\$&');
  for (const l of t.split(/\r?\n/)) {
    const i = l.indexOf(' => '); if (i < 0 || l[0] === '#') continue;
    for (const [a, b] of enForms(l.slice(0, i).replaceAll('\\n', '\n'), l.slice(i + 4).replaceAll('\\n', '\n'))) {
      if (!a.includes('{}')) { if (!enE.has(a)) enE.set(a, b); continue; }
      const L = a.split('{}'), z = L.length - 1;
      enP.push([L.reduce((x, y) => y.length > x.length ? y : x), new RegExp('^' + L.map((q, n) => esc(q) + (n === z ? '' : n === z - 1 && !L[z] ? '([\\s\\S]*)' : q.endsWith('“') && L[n + 1][0] === '”' ? '([^”]*)' : '([^。；：\\n]*?[。：]?)')).join('') + '$'), b, L.join('').length]);
    }
  }
  enP.sort((x, y) => y[3] - x[3]);
}
function enPut(b, G) { let n = 0; return b.replace(/\{(\d*)\}/g, (_, d) => d ? G[d - 1] : G[n++]); }
function enTr(s, deep = 0) {
  if (!ZH.test(s)) return s;
  const k = s.trim(); if (enC.has(k)) return enC.get(k);
  let r = enE.get(k) ?? null, part = null;
  if (r == null) {
    enC.set(k, null);                                                                 // a sentence inside itself is not tried again
    for (const [lit, p, b] of enP) { if (!k.includes(lit)) continue; const m = k.match(p); if (!m) continue; const x = enPut(b, m.slice(1).map(g => g ? enTr(g) ?? g : '')); const full = !ZH.test(x); if (part == null || full && ZH.test(part)) part = x; if (full && !m.slice(1).some(g => g && /[，；。]/.test(g))) { r = x; break; } }
    if (r == null && deep < 40) { const x = enParts(k, deep); r = x != null && !ZH.test(x) ? x : part ?? x; }
  }
  if (enC.size > 20000) enC.clear();
  enC.set(k, r); return r;
}
function enParts(k, deep) {
  let dirty = null;
  for (const [d, e] of STOPS) {
    for (let i = k.indexOf(d); i >= 0 && i < k.length - d.length; i = k.indexOf(d, i + 1)) {
      let a = k.slice(0, i).trim() ? enTr(k.slice(0, i), deep + 1) : ''; if (a == null) continue;
      const b = enTr(k.slice(i + d.length), deep + 1); if (b == null) continue;
      a = a.trimEnd(); const x = (d === '。' ? a.replace(/\.+$/, '') : a) + (a || d === '\n' ? e : '') + b.replace(/^ +/, ''); if (!ZH.test(x)) return x; dirty ??= x;
    }
  }
  const m = k.match(/^([\s\S]+)（([^（）]+)）([\s\S]*)$/), a = m && m.slice(1).map(x => x ? enTr(x, deep + 1) : '');
  if (a && !a.includes(null)) return `${a[0]} (${a[1]})${a[2]}`;
  const z = TAIL[k[k.length - 1]]; if (z && k.length > 1) { const q = enTr(k.slice(0, -1), deep + 1); if (q) return q.replace(/\.+$/, '') + z; }
  return dirty;
}
/* the same as names() and marks() in engine/lang.py */
const NAMED = [[/散点(\d+) ([横纵])坐标/g, (_, n, a) => `scatter ${n} ${a === '横' ? 'x' : 'y'} values`], [/曲线(\d+)(?: 第(\d+)段（往([左右])）)?/g, (_, n, k, d) => `curve ${n}` + (k ? ` part ${k} (going ${d === '右' ? 'right' : 'left'})` : '')], [/第(\d+)页(?: 表(\d+))?/g, (_, n, t) => `page ${n}` + (t ? ` table ${t}` : '')], [/(^|[^\w\u4e00-\u9fff])正文\.pdf/g, '$1Article.pdf']];
const MARKS = [[/ *（/g, ' ('], [/）(?=\w)/g, ') '], [/）/g, ')'], [/[，、](?=\S)/g, ', '], [/[，、]/g, ','], [/；(?=\S)/g, '; '], [/；/g, ';'], [/：(?=\S)/g, ': '], [/：/g, ':'], [/。(?=[^\s”")])/g, '. '], [/。/g, '.'], [/(^|\n) \(/g, '$1(']];
const swap = (s, L) => L.reduce((t, [a, b]) => t.replace(a, b), s);
/* text in English if the page is in English and the table has it; spaces around it are kept */
function TR(s) {
  if (!EN || typeof s !== 'string' || !ZH.test(s)) return s;
  const w = swap(s, NAMED).replace(/“[^”]*”|（[^（）]*）/g, m => m.replaceAll('\n', ' ')), a = (w.match(/^[ST]\d+ (?=[\s\S]*[\u4e00-\u9fff])/) || [''])[0], k = w.slice(a.length); let r = ZH.test(k) ? enTr(k) : k.trim(); if (r == null) { (window.MISS ||= new Set()).add(s); return w; } r = a + r;
  if (ZH.test(r)) (window.MISS ||= new Set()).add(s);
  return s.match(/^\s*/)[0] + (ZH.test(r) ? r : swap(r, MARKS).trim()) + s.match(/\s*$/)[0];
}
if (EN) {
  const x = new XMLHttpRequest(); x.open('GET', '/web/en.txt', false); x.send(); enLoad(x.responseText);
  document.documentElement.lang = 'en'; document.title = TR(document.title);
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), N = []; while (w.nextNode()) N.push(w.currentNode);
  N.forEach(n => { if (n.parentNode.nodeName !== 'SCRIPT') n.data = TR(n.data); });
  document.querySelectorAll('[placeholder],[aria-label],[title]').forEach(e => ['placeholder', 'aria-label', 'title'].forEach(a => { if (e.hasAttribute(a)) e.setAttribute(a, TR(e.getAttribute(a))); }));
}
