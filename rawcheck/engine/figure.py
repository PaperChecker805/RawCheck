"""The comparison figure of a finding, as data: up to four small charts that show at a glance what does not add up. web/figure.js draws them, always in the same style.
draw() picks the charts from the evidence; asked() takes them from the AI, which may choose what to show and what to write above it. All values are read again from the paper's own files."""
import json, re
from collections import Counter
import numpy as np
import checks

MOST = 4; SUP = str.maketrans('-0123456789', '⁻⁰¹²³⁴⁵⁶⁷⁸⁹'); PRE = {-15: 'f', -12: 'p', -9: 'n', -6: 'μ', -3: 'm', 0: '', 3: 'k', 6: 'M', 9: 'G'}
KINDS = ('位置', '重叠', '比值', '差值', '排序', '对照表', '随机数', '抖动', '曲线', '散点')
N = lambda n: f'{int(n):,}'
tidy = lambda s: re.sub(r'\s+', ' ', s or '').strip()
def nice(v, name):
    """The numbers in a readable size and the label of the axis: 7.5e-9 of "Current (A)" becomes 7.5 of "Current (nA)" """
    v = np.asarray(v, float); name = tidy(name); w = np.abs(v[np.isfinite(v)]); m = float(w.max()) if len(w) else 0
    if m == 0 or .01 <= m < 1e5: return v, name[:46]
    e = int(np.floor(np.log10(m) / 3)) * 3; u = re.search(r'[(\[]\s*(A|V|W|S|F|s|Hz|Ω|[Oo]hm|m|J|C)\s*[)\]]\s*$', name)
    if u and e in PRE: return v / 10.**e, name[:u.start()].strip()[:36] + f' ({PRE[e]}{"Ω" if u[1].lower() == "ohm" else u[1]})'
    e = int(np.floor(np.log10(m))); return v / 10.**e, f'{name[:36]} ×10{str(e).translate(SUP)}'.strip()
def thin(x, y, m=1400):
    """Fewer points with the same look: the lowest and the highest of every stretch stay"""
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(y) <= m: return x, y
    i = np.unique([k for q in np.array_split(np.arange(len(y)), m // 2) for k in (q[np.argmin(y[q])], q[np.argmax(y[q])])]); return x[i], y[i]
short = lambda a: [None if not np.isfinite(t) else float('%.6g' % t) for t in np.asarray(a, float)]
def line(name, x, y, c): return dict(name=name, x=short(x), y=short(y), c=c)          # c: under (wide, pale), over (thin, orange), base (one curve), dot, gray
def wiggle(v, w): return v - np.convolve(np.pad(v, w // 2, 'edge'), np.ones(w) / w, 'valid')      # what is left without the slow trend
def runs(a, b, far=400):
    """The longest stretch that a and b have in common: (length, start in a, start in b)"""
    best = (0, 0, 0)
    for s in [0] if len(a) == len(b) else range(-min(far, len(b)), min(far, len(a))):
        p, q = max(0, s), max(0, -s); m = min(len(a) - p, len(b) - q)
        if m <= best[0]: continue
        d = np.flatnonzero(np.diff(np.r_[0, (a[p:p + m] == b[q:q + m]).astype(np.int8), 0]))
        for u, v in zip(d[::2], d[1::2]): best = max(best, (int(v - u), p + int(u), q + int(u)))
    return best
class Fig:
    """Small charts from the columns of one paper. b: the Bench"""
    def __init__(s, b): s.b = b
    # ------------------------------------------------ columns, and what to call them
    def axis(s, k):
        """The column next to this one that says when or where each value was taken"""
        if k.kind == 'curve': return
        for o in sorted((o for o in s.b.by[k.u[0]].values() if o.kind != 'curve' and o.c < k.c and len(o.v) >= .98 * len(k.v)), key=lambda o: k.c - o.c)[:40]:
            if (checks.axis_name(o.name) or not o.name and np.all(np.diff(o.v[:400]) > 0)) and np.ptp(o.v) > 0: return o
    def x(s, k, rows):
        """Where the values belong on the x axis, and its label"""
        a = s.axis(k); rows = np.asarray(rows); plain = rows.astype(float), '第几个点' if k.kind == 'curve' else '行号'
        if a is None: return plain
        D = dict(zip(a.rows.tolist(), a.v.tolist())); x = np.array([D.get(int(r), np.nan) for r in rows]); f = np.isfinite(x); d = np.sign(np.diff(x[f])); d = d[d != 0]; turns = int((np.diff(d) != 0).sum())      # an axis runs one way, or back and forth a few times, as a voltage sweep does
        return (x, tidy(a.name)[:40] or '横轴') if f.mean() > .98 and turns <= max(8, .01 * len(x)) else plain
    def sample(s, k): return tidy((k.top + ' ' if k.top and k.top != k.name else '') + (k.name or ''))[:34]
    def names(s, a, b):
        if a.kind == 'curve': return tidy(a.name) or '曲线 1', tidy(b.name) or '曲线 2'
        t, u = s.sample(a), s.sample(b); w = a.u[0] != b.u[0] and t == u; return [(q + '，' if q and t != u else '') + (f'{s.b.sheets[k.u[0]][1][:24]} ' if w else '') + f'{k.u[1]} 列' for q, k in ((t, a), (u, b))]
    def cell(s, k, r): return f'{k.u[1]}{int(r)}' if k.kind != 'curve' else f'第 {int(r)} 点'
    def span(s, k, p, n): return f'第 {N(k.rows[p])}–{N(k.rows[min(p + n, len(k.rows)) - 1])} {"点" if k.kind == "curve" else "行"}'
    # ------------------------------------------------ the small charts
    def place(s, k, B, title):
        """The whole curve with coloured bands. B: [first, last, name] as positions in the column"""
        x, xl = s.x(k, k.rows); g = np.isfinite(x)
        if not np.all(np.diff(x[g]) >= 0): x, xl = k.rows.astype(float), '行号'
        y, yl = nice(k.v, k.name); return dict(t=title, x=xl, y=yl, s=[line('', *thin(x, y), 'base')], bands=[[float(x[p]), float(x[min(q, len(x) - 1)]), t] for p, q, t in B])
    def over(s, A, B, va, vb, yl, title, xl='段内第几个点'):
        """Two short series of the same length on top of each other"""
        n = len(va); z, yl = nice(np.r_[va, vb], yl); i = np.arange(1, n + 1); return dict(t=title, x=xl, y=yl, dots=int(n <= 40), s=[line(A, i, z[:n], 'under'), line(B, i, z[n:], 'over')])
    def same_column(s, k, p, q, n):
        """One column, two stretches of n values, from p and from q"""
        lag = q - p
        if lag < n:                                                             # they overlap: one short piece over and over
            t = (n + lag) // lag; m = min(lag, 200); v = k.v[p:p + n + lag]; last = (t - 1) * lag; u = max(range(0, max(1, lag - m + 1), max(1, m // 2)), key=lambda i: np.ptp(v[i:i + m]))
            return [s.place(k, [[p + i * lag, p + (i + 1) * lag, f'第 {i + 1} 遍' if i < 2 else ''] for i in range(min(t, 40))], f'同一段 {N(lag)} 个数，连着出现约 {t} 遍'),
                    s.over(s.span(k, p, lag), s.span(k, p + last, lag), v[u:u + m], v[last + u:last + u + m], k.name, '把第 1 遍和最后一遍叠在一起' + (f'（{m} 个点）' if lag > m else ''))]
        m = min(n, 200); return [s.place(k, [[p, p + n - 1, s.span(k, p, n)], [q, q + n - 1, s.span(k, q, n)]], f'两段各 {N(n)} 个数，逐个相同'), s.over(s.span(k, p, n), s.span(k, q, n), k.v[p:p + m], k.v[q:q + m], k.name, '把两段叠在一起' + (f'（前 {m} 个点）' if n > m else ''))]
    def two_columns(s, a, b, i, j, n):
        """Two columns that share n values, from i in a and from j in b"""
        A, B = s.names(a, b); x, xl = s.x(a, a.rows); xb, xm = s.x(b, b.rows); z, yl = nice(np.r_[a.v, b.v], a.name); ya, yb = z[:len(a.v)], z[len(a.v):]; same = a.u[0] == b.u[0] and i == j; whole = n >= .97 * min(len(a.v), len(b.v)); P = []; w = max(1, min(n, 160))
        if xl != xm: x, xb, xl = a.rows.astype(float), b.rows.astype(float), '行号'
        k = max(range(0, max(1, n - w + 1), max(1, w // 2)), key=lambda q: len(set(a.v[i + q:i + q + w].tolist())))                  # the part with the most going on
        c0, c1 = (max(0, i - n), i + 2 * n) if same and n < .12 * len(a.v) else (0, None)      # a short stretch in a long column: show what is around it
        if n > 60 or not whole: P.append(dict(t=f'{N(n)} 个数逐个相同' + ('，整条都是' if whole else ''), x=xl, y=yl, s=[line(A, *thin(x[c0:c1], ya[c0:c1]), 'under'), line(B, *thin(xb[c0:c1], yb[c0:c1]), 'over')], bands=[] if whole or not same else [sorted((float(x[i]), float(x[i + n - 1]))) + ['相同的一段']]))
        return P + [s.over(f'{A}，{s.cell(a, a.rows[i + k])} 起', f'{B}，{s.cell(b, b.rows[j + k])} 起', a.v[i + k:i + k + w], b.v[j + k:j + k + w], a.name, ('放大一小段，' if n > w else '') + '每个点都重合', '第几个点')]
    def scaled(s, a, b, va, vb, ra, rb, f, c):
        """b = f a + c"""
        A, B = s.names(a, b) if a is not b else (f'第 {N(ra[0])}–{N(ra[-1])} 行', f'第 {N(rb[0])}–{N(rb[-1])} 行'); add = abs(f - 1) < 1e-9; both = not add and abs(c) > 1e-3 * np.nanmax(np.abs(vb)); F, C = f'{f:.6g}', f'{abs(c):.6g}'; plus = '减去' if c > 0 else '加上'; pos = va[va > 0]; log = bool(len(pos) > .9 * len(va) and pos.max() / np.percentile(pos, 5) > 300)
        z = (vb - c) / f; x, xl = s.x(a, ra); y, yl = nice(va, a.name); u = 1. if log else np.nanmax(np.abs(va)) / max(np.nanmax(np.abs(y)), 1e-300); y, yl = (va, tidy(a.name)[:46]) if log else (y, yl); sign = '−' if c > 0 else '+'
        P = [] if a is not b else [s.place(a, [[int(np.searchsorted(a.rows, r[0])), int(np.searchsorted(a.rows, r[-1])), t] for r, t in ((ra, A), (rb, B))], f'同一条曲线里的两段，各 {N(len(va))} 个数')]
        P.append(dict(t=f'{plus} {C}、再除以 {F}，两条重合' if both else f'{plus} {C} 以后，两条重合' if add else f'除以 {F} 以后，两条重合', x=xl, y=yl, log=log, s=[line(A, *thin(x, y), 'under'), line(f'{B} ' + (f'（{sign} {C}）÷ {F}' if both else f'{sign} {C}' if add else f'÷ {F}'), *thin(x, z / u), 'over')]))
        return P if both else P + [s.ratio(va, vb, c if add else f, add)]
    def ratio(s, va, vb, T=None, minus=False, title=''):
        """Point by point: one divided by the other, or one minus the other"""
        with np.errstate(all='ignore'): q = vb - va if minus else vb / np.where(va == 0, np.nan, va)
        g = np.isfinite(q); T = float(np.median(q[g])) if T is None else T; ok = int((g & (np.abs(q - T) <= abs(T) * 2e-4 + 1e-15)).sum()); d = abs(T) * .02 or 1e-12; i = np.arange(1, len(q) + 1)
        if ok < .97 * g.sum(): lo, hi = np.percentile(q[g], [1, 99]); lim = [float(lo - .1 * (hi - lo)), float(hi + .1 * (hi - lo))] if hi > lo else [T - d, T + d]; # not the same everywhere: show where it departs
        else: lim = [T - d, T + d]
        t = f'{N(g.sum())} 个点里，{N(ok)} 个的{"差" if minus else "比值"}都是 {T:.6g}' if ok >= .5 * g.sum() else '逐点相减' if minus else '逐点相除'
        w = g & (q >= lim[0]) & (q <= lim[1]); return dict(t=title or t, x='第几个点', y='两条之差' if minus else '两条之比', dots=1, lim=lim, s=[line('', *thin(i[w], q[w]), 'dot')], note='' if w.sum() == g.sum() else f'另有 {N(g.sum() - w.sum())} 个点在图外')
    def digits(s, a, b, ra, rb, va, vb, ask=False):
        """A table of values that differ in front and agree behind"""
        R = []
        for r, t, x, y in zip(ra, rb, va, vb):
            (mx, *ex), (my, *ey) = ('%.6g' % x).split('e'), ('%.6g' % y).split('e'); n = 0
            while n < min(len(mx), len(my)) and mx[-1 - n] == my[-1 - n]: n += 1
            R.append((len(mx[len(mx) - n:].replace('.', '')) >= 3 and mx != my, r, t, mx, 'e' + ex[0] if ex else '', my, 'e' + ey[0] if ey else '', n))
        hit = [q for q in R if q[0]]
        if (len(hit) < 4 or len(hit) < .5 * len(R)) and not ask: return []
        few = len(hit) < 4; L = R[:7] if few else hit[:7]; return [dict(t='逐个对比' if few else f'{len(R)} 对数里，{len(hit)} 对只改了前几位', table=[['位置', '前一组', '后一组']] + [[f'{s.cell(a, r)} / {s.cell(b, t)}', *([[mx[:-n], mx[-n:], ex], [my[:-n], my[-n:], ey]] if h else [mx + ex, my + ey])] for h, r, t, mx, ex, my, ey, n in L])]
    def shuffled(s, a, b, va, vb, ask=False):
        """The same numbers in another order"""
        w = list((Counter(va.tolist()) & Counter(vb.tolist())).elements()); n = len(w); m = min(len(va), len(vb))
        if n < 8 or n < .8 * m or len(set(w)) < .5 * n:
            if not ask: return []
            p, q = np.sort(va)[:m], np.sort(vb)[:m]
        else: p = q = np.sort(w)
        A, B = s.names(a, b); lg = int(p[0] > 0 and p[-1] / p[0] > 300); one = s.over(A, B, p, q, a.name, f'从小到大排好：{N(n)} 个数{"一个不差" if p is q else "相同"}', '排好以后第几个'); z, yl = nice(np.r_[va, vb], a.name)
        if lg: one.update(s=[line(A, np.arange(1, len(p) + 1), p, 'under'), line(B, np.arange(1, len(q) + 1), q, 'over')], y=tidy(a.name)[:46]); z, yl = np.r_[va, vb], tidy(a.name)[:46]
        return [dict(t='照原来的顺序看，两组不一样', x='第几个数', y=yl, log=lg, dots=int(len(va) <= 60), s=[line(A, np.arange(1, len(va) + 1), z[:len(va)], 'under'), line(B, np.arange(1, len(vb) + 1), z[len(va):], 'over')]), dict(one, log=lg)]
    def jitter(s, a, b, va, vb, ask=False):
        """Two curves of different height with the same small wiggles"""
        n = len(va)
        if n < 24 or not (np.isfinite(va).all() and np.isfinite(vb).all()): return []
        p, q = wiggle(va, 9), wiggle(vb, 9); r = float(np.corrcoef(p, q)[0, 1]) if p.std() and q.std() else 0
        if r < .9 and not ask: return []
        A, B = s.names(a, b); m = max(range(0, max(1, n - 199), 50), key=lambda i: p[i:i + 200].std()); z = slice(m, m + 200); i = np.arange(1, n + 1); v, yl = nice(np.r_[va, vb], a.name)
        return [dict(t='两条曲线', x='第几个点', y=yl, s=[line(A, *thin(i, v[:n]), 'under'), line(B, *thin(i, v[n:]), 'over')]), dict(t='只看细小的抖动：几乎一样' if r >= .9 else '只看细小的抖动', x='第几个点', y='减去拟合曲线', note=f'相似度 {r:.3f}，1 就是完全一样', s=[line(A, i[z], p[z], 'under'), line(B, i[z], q[z] * (p.std() / q.std() if q.std() else 1), 'over')])]
    def random(s, e):
        """The published numbers against random ones. What was compared is not always the published numbers themselves: the name of the first plot says so, and `how` says what was done to the random ones."""
        P = [q for q in e.get('plots') or [] if not q.get('control')]
        if len(P) < 2: return []
        x, y, z = (np.array(v, float) for v in (P[0]['x'], P[0]['y'], P[1]['y'])); m = re.search(r'和 (.+?) 的随机数', e['title']); src = m[1].strip() if m else '软件'; m = re.match(r'(S\d+)!([A-Z]+|#\d+)', e.get('loc') or ''); k = s.b.by.get(m[1], {}).get(m[2]) if m else None; n = len(y); w = 5 if n < 60 else 9
        a, b = wiggle(y, w), wiggle(z, w); cut = w // 2 if n >= 24 else 0; g = slice(cut, n - cut); xg, a, b = x[g], a[g], b[g]; r = float(np.corrcoef(a, b)[0, 1]) if n > 8 and a.std() and b.std() else 0; Y, l = nice(np.r_[y, z], k.name if k is not None else ''); u = np.nanmax(np.abs(y)) / max(np.nanmax(np.abs(Y[:n])), 1e-300); who = f'{s.sample(k)}，{k.u[1]} 列'.strip('，') if k is not None and k.kind != 'curve' else ''; xl = '第几个点' if k is not None and k.kind == 'curve' else '行号'; how = e.get('how'); d = P[0].get('name') or '论文里的数'; own = d == '论文里的数'; m = d.endswith('两列的差') and re.match(r'S\d+!\S+?（.*?）和 S\d+!(\S+?)（', e.get('text') or ''); who = who.replace(' 列', f' 列和 {m[1]} 列') if m else who; T = max(n, e.get('n') or 0); some = f'图里是前 {N(n)} 个' if T > n else ''
        if how == 'sorted' or '两边都先从小到大排好' in (e.get('text') or ''): return [dict(t=f'从小到大排好：{N(T)} 个数和 {src} 的随机数一样', x='排好以后第几个', y=l or '数值', note='，'.join(filter(None, (who, some))), s=[line('论文里的数', x, Y[:n], 'under'), line(f'{src} 的随机数，放大或缩小后', x, Y[n:], 'over')], rnd=1)]
        z = f'平滑过的 {src} 随机数' if how == 'filter' else f'{src} 随机数的差' if d.endswith('的差') else f'{src} 的随机数'; sp = '' if how == 'filter' else ' '
        if how == 'cut' or n < 24 and how != 'filter':          # no curve was taken away here, see random_ev in bench.py
            q = float(np.corrcoef(y, P[1]['y'])[0, 1]) if np.std(y) and np.std(P[1]['y']) else 0
            return [dict(t=(f'发表的 {N(T)} 个数' if own else d) + f'，和{sp}{z}一样', x=xl, y=l or '数值', dots=1, note='，'.join(filter(None, (who, some, '超出上下限的数，都写成了上下限' if how == 'cut' else '', f'相似度 {q:.3f}，1 就是完全一样'))), s=[line(d, x, Y[:n], 'under'), line(f'{z}，放大或缩小后', x, Y[n:], 'over')], rnd=1)]
        o = [dict(t=f'发表的 {N(T)} 个数，就是拟合曲线加随机数' if own else f'{d}，就是拟合曲线加随机数', x=xl, y=l or '数值', note=some, s=[line(d, x, Y[:n], 'under'), line(f'拟合曲线 + {z}', x, Y[n:], 'over')])]
        if r > .8: o.append(dict(t=f'只看细小的抖动：和{sp}{z}一样', x=xl, y='减去拟合曲线', note='，'.join(filter(None, (who, f'相似度 {r:.3f}，1 就是完全一样'))), s=[line(f'{d}，减去拟合曲线', xg, a / u, 'under'), line(f'{z}，放大或缩小后', xg, b / u, 'over')], rnd=1))
        return o
    # ------------------------------------------------ from an evidence to its charts
    def parse(s, t, sheet):
        """The columns and stretches named in a text: [(column, first row, last row)]"""
        o = []
        for m in re.finditer(r'(?:(?<![A-Za-z0-9.])(S\d+)\s*!\s*)?(?<![A-Za-z0-9#.])([A-Z]{1,3}|#\d+)(?:列|(\d+)\s*:\s*[A-Z]{1,3}(\d+)|(\d+)\s*:\s*(\d+)|:(\d+):(\d+)|(?=\s*(?:$|=|→|对|，|；|和)))', t):
            near = [(len(g[1]), q) for q, g in s.b.sheets.items() if g[1] and t[:m.start()].rstrip().endswith(g[1]) and (sheet is None or g[0] == s.b.sheets.get(sheet, g)[0])]; S = m[1] or (max(near)[1] if near else sheet); k = s.b.by.get(S, {}).get(m[2]); g = [int(x) for x in m.groups()[2:] if x]
            if k is not None and len(k.v): o.append((k, *(g if len(g) == 2 else (int(k.rows[0]), int(k.rows[-1])))))
        return o
    def cut(s, k, r0, r1): w = (k.rows >= r0) & (k.rows <= r1); return k.v[w], k.rows[w], int(np.argmax(w))
    def pair(s, A, B, sure=False):
        """Whatever ties two stretches together. sure: they are known to be one times the other"""
        (a, a0, a1), (b, b0, b1) = A, B; va, ra, i0 = s.cut(a, a0, a1); vb, rb, j0 = s.cut(b, b0, b1); n = min(len(va), len(vb))
        if n < 5: return []
        if sure or len(va) == len(vb):
            p, q = va[:n], vb[:n]; g = np.isfinite(p) & np.isfinite(q); D = lambda f, c: s.scaled(a, b, p, q, ra[:n], rb[:n], f, c)
            if g.sum() >= 5 and (p == q)[g].mean() < .5 and np.ptp(p[g]) > 0:
                nz = g & (p != 0); d = q[g] - p[g]; c = float(np.median(d)); f = float(np.median(q[nz] / p[nz])) if nz.any() else 0
                if abs(f - 1) > 1e-4 and f and (np.abs(q[nz] / p[nz] - f) <= abs(f) * 2e-4).mean() > .6: return D(f, 0.)
                if c and (np.abs(d - c) <= abs(c) * 1e-4 + 1e-12).mean() > .55: return D(1., c)
                if abs(f - 1) > 1e-4 or c: f, c = (float(t) for t in np.polyfit(p[g], q[g], 1)); 
                if abs(f - 1) > 1e-4 and (np.abs(q[g] - f * p[g] - c) <= 2e-4 * np.ptp(q[g])).mean() > .97: return D(f, c)
                m = runs(p, q)
                if m[0] < 8: return s.digits(a, b, ra[:n], rb[:n], p, q) or s.shuffled(a, b, p, q) or s.jitter(a, b, p, q)
        n, p, q = runs(va, vb)
        if n < 8 and sure and len(va) == len(vb): return s.both(a, b, va, vb, ra)
        if n < 8: return s.shuffled(a, b, va, vb)
        if len(np.unique(va[p:p + n])) < 5: return []                                # counts and grades: that they agree cannot be seen in a curve
        p, q = i0 + p, j0 + q; return ([] if p == q else s.same_column(a, min(p, q), max(p, q), n)) if a is b else s.two_columns(a, b, p, q, n)
    def both(s, a, b, va, vb, ra):
        """Tied together piece by piece, each piece with its own factor"""
        A, B = s.names(a, b); x, xl = s.x(a, ra); z, yl = nice(np.r_[va, vb], a.name); n = len(va); return [dict(t='两条曲线', x=xl, y=yl, s=[line(A, *thin(x, z[:n]), 'under'), line(B, *thin(x, z[n:]), 'over')]), s.ratio(va, vb)]
    def rows(s, e):
        """Two rows or columns of a small table, as the evidence itself gives them"""
        P = [p for p in e.get('plots') or [] if len(p.get('y') or []) > 2 and None not in p['y']][:2]
        if len(P) < 2 or len(P[0]['y']) != len(P[1]['y']): return []
        u, v = (np.array(p['y'], float) for p in P); return [s.over(P[0].get('name') or '第一组', P[1].get('name') or '第二组', u, v, '', '两组数', '第几个数'), s.ratio(u, v)]
    def of(s, e):
        """The charts of one evidence, and what they compare"""
        if e['kind'] == '随机数': return s.random(e), None
        if e['kind'] not in ('复制', '比较', '乘系数'): return [], None
        sh = {tuple(v): k for k, v in s.b.sheets.items()}.get((e.get('file'), e.get('sheet'))); L = s.parse(e.get('loc') or '', sh)
        if len(L) < 2 or e['kind'] == '乘系数' and re.search(r'第 \d+ 行 =|= .*第 \d+ 行', e['loc']): return (s.rows(e) if e['kind'] == '乘系数' else []), None
        A, B = L[1::-1] if e['kind'] == '乘系数' and '=' in e['loc'] and '→' not in e['loc'] else L[:2]; return s.pair(A, B, e['kind'] == '乘系数'), frozenset((k.u, *r) if A[0] is B[0] else k.u for k, *r in (A, B))
ORDER = {k: i for i, k in enumerate(('乘系数', '随机数', '复制', '比较'))}
def draw(b, E):
    """The figure for a list of evidence, or None: dict(panels, src)"""
    f = Fig(b); P = []; seen = set(); src = []; shape = lambda p: p['s'][-1]['y'] if p.get('s') else None
    def twin(p, q): return p is not None and q is not None and len(p) == len(q) > 9 and None not in p + q and np.std(p) > 0 and np.std(q) > 0 and np.corrcoef(p, q)[0, 1] > .99999
    for e in sorted(E, key=lambda e: ORDER.get(e['kind'], 9)):
        if len(P) >= MOST: break
        try: q, key = f.of(e)
        except Exception: continue                                                  # an evidence that cannot be drawn is still listed with its own chart
        if not q or key and key in seen: continue
        seen.add(key)
        if any(p.get('rnd') for p in P) and any(p.get('rnd') for p in q): q = [p for p in q if p.get('rnd')]      # further columns of random numbers: only the part that tells
        q = [p for p in q if not any(twin(shape(p), shape(o)) for o in P)][:MOST - len(P)]
        if q: P += [dict(p, ev=e['id']) for p in q]; src.append(source(e))
    return dict(panels=P, src='；'.join(dict.fromkeys(src))[:300]) if P else None
def source(e): return '，'.join(x for x in (e.get('file'), e.get('sheet'), e.get('loc')) if x)
def asked(b, E, ask):
    """The charts that the AI asks for. Returns (figure or None, [what went wrong])"""
    f = Fig(b); by = {e['id']: e for e in E}; P = []; bad = []; src = []
    for i, a in enumerate(ask[:MOST] if isinstance(ask, list) else [], 1):
        try:
            if not isinstance(a, dict) or a.get('draw') not in KINDS: raise ValueError(f'draw 要写成 {"、".join(KINDS)} 里的一个')
            k = a['draw']; t = tidy(str(a.get('title') or ''))[:60]; need = lambda x: _two(b, a, x)
            if k in ('随机数', '散点'):
                e = by.get(str(a.get('evidence') or '').upper())
                if not e: raise ValueError(f'“{k}”要写 evidence，而且是这条结论附的证据编号')
                if k == '随机数': q = f.random(e); q = [p for p in q if p.get('rnd')][:1] or q[:1]
                else: q = [dict(t='算出来的几个数', x='第几个', y='数值', dots=1, s=[line('', s['x'], s['y'], 'dot')]) for s in (e.get('plots') or [])[:1] if len(s['y']) > 2]
                if not q: raise ValueError(f'{e["id"]} 里没有能画的一串数，至少要 5 个')
                src.append(source(e))
            elif k == '位置':
                (c, r, v), (c2, r2, _) = need(3); 
                if c is not c2: raise ValueError('“位置”的两段要在同一列')
                g = lambda r: (int(np.searchsorted(c.rows, r[0])), int(np.searchsorted(c.rows, r[-1]))); q = [f.place(c, [[*g(x), f'第 {N(x[0])}–{N(x[-1])} 行'] for x in (r, r2)], '两段在曲线上的位置')]
            elif k == '曲线':
                L = [b.col(str(x)) for x in (a.get('columns') or [a.get('a'), a.get('b')]) if x][:4]
                if not L: raise ValueError('“曲线”要写 columns，最多 4 列')
                z = nice(np.concatenate([v for *_, v in L]), L[0][0].name); at = np.cumsum([0] + [len(v) for *_, v in L]); c = ('under', 'over') if len(L) == 2 else ('base', 'over', 'gray', 'under'); X = [f.x(c_, r) for c_, r, _ in L]; one = len({x[1] for x in X}) == 1
                q = [dict(t='对照：正常的样子', x=X[0][1] if one else '行号', y=z[1], s=[line(f'{f.sample(c_)} {c_.u[1]}'.strip(), *thin(X[j][0] if one else r, z[0][at[j]:at[j + 1]]), c[j]) for j, (c_, r, _) in enumerate(L)])]
            else:
                (c, r, v), (c2, r2, v2) = need(3); n = min(len(v), len(v2)); v, v2, r, r2 = v[:n], v2[:n], r[:n], r2[:n]
                if k == '重叠': m = min(n, 200); A, B = f.names(c, c2) if c is not c2 else (f'第 {N(r[0])}–{N(r[-1])} 行', f'第 {N(r2[0])}–{N(r2[-1])} 行'); q = [f.over(A, B, v[:m], v2[:m], c.name, '叠在一起' + (f'（前 {m} 个点）' if n > m else ''), '第几个点')]
                elif k in ('比值', '差值'): q = [f.ratio(v, v2, None, k == '差值')]
                elif k == '排序': q = f.shuffled(c, c2, v, v2, True)[-1:]
                elif k == '抖动': q = f.jitter(c, c2, v, v2, True)[-1:]
                else: q = f.digits(c, c2, r, r2, v, v2, True)
                if not q: raise ValueError('数太少，画不出来')
            if k not in ('随机数', '散点'): src.append('，'.join(dict.fromkeys(x for y in ([a.get('a'), a.get('b')] if k != '曲线' else a.get('columns') or [a.get('a')]) if y for x in (*b.sheets.get(str(y).split('!')[0].strip().upper(), ()), str(y)) if x)))
            for p in q[:1]: P.append(dict(p, t=t or p['t'], **{z: tidy(str(a[w]))[:46] for w, z in (('x', 'x'), ('y', 'y')) if a.get(w) and not p.get('table')}))
        except Exception as x: bad.append(f'第 {i} 张没画成：{x if isinstance(x, ValueError) else type(x).__name__}')
    return (dict(panels=P, src='；'.join(dict.fromkeys(src))[:300], by='ai') if P else None), bad
def _two(b, a, n):
    if not a.get('a') or not a.get('b'): raise ValueError(f'“{a["draw"]}”要写 a 和 b 两个地址，如 S3!B10:B90')
    L = [b.col(str(a[k])) for k in 'ab']
    if min(len(v) for *_, v in L) < n: raise ValueError('这两段的数太少')
    return L
