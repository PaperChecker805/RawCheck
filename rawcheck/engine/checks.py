"""Checks other than random numbers: copied blocks, scaled copies, reordered values, back-calculated replicates, hand-typed digits.
Input: list of Col. Output: list of findings (plain dicts, ready for JSON)."""
import lang
import re
from collections import defaultdict
import numpy as np
from scipy.stats import binom, chi2

AXIS = re.compile(r'^\s*(time|t)\b|\btime\b|时间|freq|频率|wave ?len|wavenum|波长|波数|raman shift|binding energ|2 ?.?theta|2θ|\bangle|角度|epoch|轮次|iteration|\bstep\b|index|序号|\bno\.?$|number of|\bcycles?\b ?(n|#|$)|distance|position|位置|\bx\b|x-axis|label|temperature|温度|\bV_?(G|D|DS|GS|g|d|ds|gs)\b|gate vol|drain vol|voltage|电压|\bbias|energy ?\(|photon energy|electric field|displacement|\bq ?\(|strain|frame', re.I)
INPUT = re.compile(r'\bv_?in\d*\b|\binputs?\b|\bstim|\bclo?c?k\b|\bpulses?\b|trigger|\bgate\b|laser power|\bcommand|set ?point|\bmask\b|输入|激励|触发', re.I)
VOLT = re.compile(r'^\s*V(?!_?(out|oc|m\b|mem))[\w,. ]*(\(|\[|/|$)|\((m|k)?V\)\s*$')                 # a voltage is usually what was applied; V_out and membrane voltages are data
MODEL = re.compile(r'\bfit|fitting|拟合|simul|仿真|模拟|theor|理论|model|target|ideal|baseline fit|guide', re.I)
PEAKS = re.compile(r'\bpeaks?\b|\bsum\b|envelope|backgr|bkg|component|deconv|\b[1-5][spdf]\b|[1-5][spdf](1/2|3/2|5/2|7/2)|(?-i:\b[A-Z][a-z]?[-=–≡][A-Z][a-z]?\b)|COOH|分峰|本底|背景|residual', re.I)      # parts of a fitted spectrum share stretches by construction
SPREAD = re.compile(r'error|\bs\.? ?d\.?\b|\bstd|sem\b|误差|标准差|deviation', re.I)
class Col:
    __slots__ = ('file', 'sheet', 'c', 'rows', 'v', 'name', 'kind', 'u')
    def __init__(s, file, sheet, c, rows, v, name='', kind='table'): s.file, s.sheet, s.c, s.rows, s.v, s.name, s.kind, s.u = file, sheet, c, np.asarray(rows), np.asarray(v, float), name, kind, None
def letter(c):
    s = ''
    while c: c, r = divmod(c - 1, 26); s = chr(65 + r) + s
    return s
def where(k, a=None, b=None):
    if k.kind == 'curve': return f'{k.sheet} {k.name}'.strip() + (f' 第{a + 1}–{b}点' if a is not None else '')
    a, b = (0, len(k.v)) if a is None else (a, b); return f'{letter(k.c)}{int(k.rows[a])}:{letter(k.c)}{int(k.rows[b - 1])}'
def short(x): return float('%.10g' % x)
def digits(v):
    """significant digits needed to write each number"""
    return np.array([len(('%.15g' % abs(x)).split('e')[0].replace('.', '').strip('0')) for x in v])
def decimals(v):
    o = []
    for x in v:
        m, _, e = repr(float(x)).partition('e'); f = m.partition('.')[2]; o.append(max(0, (0 if f == '0' else len(f)) - int(e or 0)))
    return np.array(o)
def axis_name(n): return bool(AXIS.search(n) or INPUT.search(n) or VOLT.search(n) and not re.search('out|membrane|open', n, re.I))
def unit(n):
    m = [x for x in re.findall(r'[(\[/]\s*([A-Za-zµμΩ°%][^()\[\]]{0,14})[)\]]?', n) if '=' not in x]; return re.sub(r'\W', '', m[0].lower()) if m else ''
def other_quantity(a, b):
    """Current against voltage, responsivity against detectivity: tied together by definition."""
    if not a or not b: return False
    u, v = unit(a), unit(b); q = lambda n: (re.match(r'\s*([VIRPQGCEF])(?=[_\d ,(]|in|out|ds|gs|$)', n) or [0, ''])[1]; return bool(u != v and (u and v or re.search(r'force|stimul|temperature|power', a + b, re.I))) or bool(q(a) and q(b) and q(a) != q(b))
def fraction(x, q=np.arange(1, 2001)):
    """an average of whole numbers, such as 167/70"""
    y = abs(x) * 100 * q[:400]; z = abs(x) * q; return bool((np.abs(y - np.round(y)) < 1e-6).any() or (np.abs(z - np.round(z)) < 1e-7 * q).any() or min(abs(x % 1 - k % 1) for k in (2**.5, 3**.5, 5**.5, np.pi, np.e)) < 1e-6)
def both(a, b): return f'列名是“{a.name or "空"}”和“{b.name or "空"}”。' if a.name or b.name else '两列都没有列名。'
def is_axis(v):
    if len(v) < 4: return True
    d = np.diff(v); m = np.abs(d).max()
    if m == 0 or np.ptp(d) <= 2e-3 * m: return True
    if (v > 0).all() and np.ptp(g := np.diff(np.log(v))) <= .02 * np.abs(g).max(): return True
    return bool((d >= 0).all() or (d <= 0).all())
def info(v):
    """log10 evidence per matching number: how rarely two steps of this column agree. Near 0 for axes and coarse readings."""
    d = np.diff(v[:20000]); s = np.abs(d).max()
    if s == 0: return 0
    _, n = np.unique(np.round(d / s, 7), return_counts=True); q = float(((n / len(d)) ** 2).sum()); e = -np.log10(q)
    if q <= 1.6 / len(d): e = max(e, min(5, np.median(digits(v[::max(1, len(v) // 60)])) - 1.5))
    return float(e)
def sample(v, a, b, m=700):
    i = np.unique(np.linspace(a, b - 1, min(m, b - a)).astype(int)); return i, [None if not np.isfinite(x) else short(x) for x in np.asarray(v)[i]]
def series(k, a, b, name=None): i, y = sample(k.v, a, b); return dict(name=name or f'{letter(k.c) + "列 " if k.kind != "curve" else ""}{k.name}'.strip() or '数据', x=[int(k.rows[j]) for j in i], y=y)
def finding(kind, level, title, k, loc, detail, plots=(), n=0, mode='overlay', **extra): return dict(kind=kind, level=level, title=title, file=k.file, sheet=k.sheet, loc=loc, detail=detail, plots=list(plots), n=int(n), mode=mode, **extra)

# ---------------------------------------------------------------- copied blocks
def copies(cols, K=8):
    out = []; use = []; G = defaultdict(list); first = {}
    for k in cols: first[(k.file, k.sheet)] = min(k.c, first.get((k.file, k.sheet), 10**9))
    for k in cols:
        if len(k.v) < 10 or axis_name(k.name) or SPREAD.search(k.name) or is_axis(k.v[len(k.v) // 50:]) or len(np.unique(k.v[:5000])) < 6: continue
        k.u = info(k.v)
        if k.u < .25: continue
        G[k.v[max(0, len(k.v) // 50):].tobytes()].append(k)                       # a header number in the first row must not hide a copy
    S = defaultdict(list)
    for g in G.values():
        use.append(g[0]); same = defaultdict(list); [same[(k.file, k.sheet)].append(k) for k in g]
        for q in same.values():
            q = [k for k in q if not MODEL.search(k.name)]
            z = np.diff(sorted(k.c for k in q)); comb = len(q) > 2 and z.min() == z.max() > 1     # every second column the same: the x values of x-y pairs
            if len(q) > 1 and not comb and min(k.c for k in q) > first[(q[0].file, q[0].sheet)] and len(np.unique(q[0].v)) >= 10 and q[0].u * len(q[0].v) > 15: S[(q[0].file, q[0].sheet)].append(q)
        other = [q[0] for q in same.values()]; names = {re.sub(r'\W+', '', k.name.lower()) for k in other}
        if len(other) > 1 and len(names) > 1 and len(np.unique(g[0].v)) >= 12 and all(k.name for k in other) and not any(MODEL.search(k.name) for k in other):
            a, b = other[:2]; out.append(finding('复制', '弱', '两张表里有相同的一列，列名不同', a, f'{a.sheet} {where(a)} = {b.sheet} {where(b)}', f'{len(a.v)} 个数完全相同，列名分别是“{a.name}”和“{b.name}”。可能是同一组数用在两张图里，要看图注是不是同一样品。', [series(a, 0, len(a.v), f'{a.sheet} {a.name}'), series(b, 0, len(b.v), f'{b.sheet} {b.name}')], len(a.v)))
    for (f, s), L in S.items():
        tot = sum(1 for k in use if (k.file, k.sheet) == (f, s)) + sum(len(q) - 1 for q in L); m = max(L, key=len); dup = sum(len(q) - 1 for q in L); mirror = len(L) > 3 and len({q[0].c + q[-1].c for q in L}) == 1
        out.append(finding('复制', '中' if mirror or dup < 3 and len({k.name for k in m}) == 1 or not m[0].name else '强', '同一张表里有完全相同的列', m[0], '；'.join(' = '.join(letter(k.c) for k in q[:8]) + ('…' if len(q) > 8 else '') for q in L[:6]) + (' 等' if len(L) > 6 else ''), f'这张表 {tot} 列数据里，有 {dup} 列是重复的。最多的一组有 {len(m)} 列相同，每列 {len(m[0].v)} 个数。', [series(k, 0, len(k.v)) for k in m[:3]], dup))
    # runs of identical numbers between columns, or inside one column
    H, I, J = [], [], []
    for i, k in enumerate(use):
        v = k.v[:600000]
        if len(v) < K + 2: continue
        x = (v + 0.).view(np.uint64); x = (x ^ (x >> np.uint64(29))) * np.uint64(0x9E3779B97F4A7C15); x ^= x >> np.uint64(31); h = np.zeros(len(v) - K + 1, np.uint64)
        for j in range(K): h = h * np.uint64(1099511628211) + x[j:len(v) - K + 1 + j]
        w = np.sort(np.lib.stride_tricks.sliding_window_view(v, K), 1); ok = np.nonzero((np.diff(w, axis=1) != 0).sum(1) >= K // 2)[0]; H.append(h[ok]); I.append(np.full(len(ok), i)); J.append(ok)
    if not H: return out
    H, I, J = map(np.concatenate, (H, I, J)); o = np.argsort(H, kind='stable'); H, I, J = H[o], I[o], J[o]; st = np.nonzero(np.r_[True, H[1:] != H[:-1]])[0]; ln = np.diff(np.r_[st, len(H)]); R = defaultdict(int)
    for s, n in zip(st[ln > 1].tolist(), ln[ln > 1].tolist()):
        for a in range(min(n, 5)):
            for b in range(a + 1, min(n, 5)): R[(int(I[s + a]), int(I[s + b]), int(J[s + b] - J[s + a]))] += 1
    tests = np.log10(max(10., float(len(H)))) * 2 - .3; best = {}
    for (a, b, lag), c in sorted(R.items(), key=lambda t: -t[1])[:20000]:
        A, B = use[a], use[b]; x, y = A.v, B.v; i0 = max(0, -lag); n = min(len(x) - i0, len(y) - i0 - lag); e = np.r_[0, (x[i0:i0 + n] == y[i0 + lag:i0 + lag + n]).astype(int), 0]; d = np.diff(e); s, t = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]; j = int((t - s).argmax()); m = int(t[j] - s[j]); p = i0 + int(s[j]); seg = x[p:p + m]; tot = int((t - s)[t - s >= K].sum())
        u = len(np.unique(seg)); ev = min(A.u, B.u) * min(m, 2 * u) - tests
        if m < 10 or u < 6 or ev < 5: continue
        mono = (np.diff(seg) >= 0).all() or (np.diff(seg) <= 0).all()
        if mono and ev < 20: continue
        key = (a, b); r = (ev, m, p, p + lag, tot, lag)
        if key not in best or r > best[key]: best[key] = r
    grp = defaultdict(list)
    for (a, b), r in best.items(): A, B = use[a], use[b]; grp[(A.file, A.sheet, B.file, B.sheet, a == b)].append((r, A, B))
    for (f1, s1, f2, s2, own), L in grp.items():
        L.sort(key=lambda t: -t[0][0]); (ev, m, p, q, tot, lag), A, B = L[0]; cover = m / min(len(A.v), len(B.v)); more = f'这张表里这样的还有 {len(L) - 1} 处。' if len(L) > 1 else ''
        if own:
            lag = abs(lag); times = m // lag + 1; whole = times > 2 and m + lag > .97 * len(A.v); lev = '中' if whole else '强' if m >= 30 and ev > 25 else '中'
            out.append(finding('复制', lev, '同一条曲线里，一段数据被反复使用' if times > 2 else '同一条曲线里，有两段完全相同', A, f'{where(A, p, p + m)} = {where(A, q, q + m)}', f'连续 {m} 个数逐个相同，间隔 {lag} 行' + (f'，相当于同一段 {lag} 个数重复了约 {times} 遍' if times > 2 else '') + f'。{"整列都是这样，也可能是仿真或理想的周期信号。" if whole else "真实测量里的噪声不会这样重复。"}{more}', [series(A, max(0, min(p, q) - 30), min(len(A.v), max(p, q) + m + 30))], m, 'marks', marks=[[int(A.rows[p]), int(A.rows[p + min(m, lag) - 1])], [int(A.rows[q]), int(A.rows[min(len(A.rows), q + min(m, lag)) - 1])]]))
        elif (f1, s1) == (f2, s2):
            if MODEL.search(A.name) and MODEL.search(B.name): continue
            fit = any(PEAKS.search(k.name) or MODEL.search(k.name) for k in (A, B)); out.append(finding('复制', '弱' if fit else '强' if m >= 15 and ev > 12 and (A.name or B.name) else '中', '两列里有一整段完全相同', A, f'{where(A, p, p + m)} = {where(B, q, q + m)}', f'连续 {m} 个数逐个相同' + (f'，但错开了 {abs(p - q)} 行' if p != q else '') + (f'；两列合计有 {tot} 个数相同' if tot > m else '') + f'。{both(A, B)}{"像是谱峰拟合的分量，没有峰的地方本来就相等。" if fit else ""}{more}', [series(A, max(0, p - 30), min(len(A.v), p + m + 30)), series(B, max(0, q - 30), min(len(B.v), q + m + 30))], m, 'align' if p != q else 'overlay', shift=int(B.rows[q]) - int(A.rows[p])))
        elif cover < .9 and len({re.sub(r'\W+', '', k.name.lower()) for k in (A, B)}) > 1 and A.name and B.name: out.append(finding('复制', '弱', '两张表里有一段相同', A, f'{s1} {where(A, p, p + m)} = {s2} {where(B, q, q + m)}', f'连续 {m} 个数相同，{both(A, B)}如果一张是另一张的局部放大，就是正常的。{more}', [series(A, p, p + m, f'{s1} {A.name}'), series(B, q, q + m, f'{s2} {B.name}')], m))
    return out

# ---------------------------------------------------------------- y = factor * x + constant
def neat(x): return bool(x != 0 and abs(x) < 1e6 and len(('%.12g' % abs(float('%.7g' % x))).split('e')[0].replace('.', '').strip('0')) <= 4)
def scaled(cols):
    G = defaultdict(list); out = []; H = defaultdict(list)
    for k in cols:
        v = k.v
        if not 12 <= len(v) <= 60000 or not np.isfinite(v).all() or np.abs(v).max() > 1e30 or axis_name(k.name) or SPREAD.search(k.name) or MODEL.search(k.name) or is_axis(v[1:]) or len(np.unique(v)) < 10 or np.median(digits(v[::max(1, len(v) // 40)])) < 3: continue
        G[len(v)].append(k)
    for n, q in G.items():
        q = q[:1500]
        if len(q) < 2: continue
        ix = np.unique(np.linspace(1, n - 1, min(n, 1500)).astype(int)); A = np.array([k.v[ix] for k in q]); m = np.median(A, 1, keepdims=True); s = np.percentile(np.abs(A - m), 90, axis=1, keepdims=True) + 1e-300; Z = np.clip((A - m) / s, -3, 3); Z -= Z.mean(1, keepdims=True); Z /= np.sqrt((Z * Z).sum(1, keepdims=True)) + 1e-300
        for i, j in zip(*np.nonzero(np.triu(np.abs(Z @ Z.T) > 1 - 3e-5, 1))):
            a, b = q[i], q[j]; x, y = a.v, b.v
            if np.array_equal(x[1:], y[1:]): continue
            u = np.sort(x); w = (x >= u[max(1, int(.05 * n))]) & (x <= u[min(n - 2, int(.95 * n))])
            if w.sum() < 10 or len(np.unique(x[w])) < 8: continue
            f, c = np.polyfit(x[w], y[w], 1); r = np.median(y[w][x[w] != 0] / x[w][x[w] != 0]); d = np.median(y[w] - x[w]); sp = np.ptp(y[w]); prec = 10. ** -np.percentile(decimals(y[:200]), 90)
            for F, C, how in ((r, 0., 'x'), (1., d, '+'), (f, c, 'x+')):
                e = np.abs(y - F * x - C)
                if np.percentile(e[w], 98) <= max(3e-5 * sp, .51 * prec + 1e-12 * np.abs(y).max()) and np.percentile(e[w], 98) < 3e-3 * sp: break
            else: continue
            if how != '+' and (abs(F - 1) < 1e-6 or F == 0): continue
            if how == 'x' and min(abs(abs(F) * np.sqrt(k) - 1) for k in range(2, 61)) < 2e-5 or how == 'x' and min(abs(abs(F) / np.sqrt(k) - 1) for k in range(2, 61)) < 2e-5 or how == 'x+' and abs(abs(C) - abs(F)) < 1e-5 * abs(F): continue      # standard error from standard deviation; percent change from ratio
            ten = how == 'x' and abs(np.log10(abs(F)) - round(np.log10(abs(F)))) < 1e-5; top = lambda v: min(abs(np.abs(v).max() - 1), abs(np.abs(v).max() - 100) / 100, abs(v[0] - 1), abs(v[1] - 1)) < 1e-6; made = lambda k: re.search(r'norm|归一|%|density|/cm|/mm|per |ratio|relative|Δ|delta|log', k.name, re.I)
            if ten or how != '+' and (top(x) or top(y)) or bool(made(a)) != bool(made(b)): continue
            rough = np.std(np.diff(x, 2)) / (np.std(np.diff(x)) + 1e-300) if n > 3 else 0; H[(a.file, a.sheet) if (a.file, a.sheet) == (b.file, b.sheet) else (a.file, a.sheet, b.file, b.sheet)].append((bool(rough > .35), n, a, b, float(F), float(C), how, float(rough)))
    for g, L in H.items():
        L.sort(key=lambda t: (not t[0], not neat(t[5] if t[6] == '+' else t[4]), -t[1])); noisy, n, a, b, F, C, how, rough = L[0]; same = len(g) == 2; cls = {t[2].c for t in L} | {t[3].c for t in L}
        f = f'{short(float("%.6g" % F)):g}'; c = f'{short(float("%.6g" % C)):g}'; sg = f' {"+" if C >= 0 else "−"} {c.lstrip("-")}'; eq = '= ' if how == '+' else f'= {f} × '; tail = '' if how == 'x' else sg; la, lb = (letter(a.c) + '列', letter(b.c) + '列') if a.kind != 'curve' else (a.name, b.name); la, lb = (la, lb) if same else (f'{a.sheet} {la}', f'{b.sheet} {lb}')
        tied = len(L) > 3 * len(cls) and len(cls) > .75 * sum((k.file, k.sheet) == (a.file, a.sheet) for k in cols); diff = other_quantity(a.name, b.name); many = f'这张表里这样成对的还有 {len(L) - 1} 组，涉及 {len(cls)} 列。' if len(L) > 1 else ''; lev = '弱' if diff or not noisy else '中' if tied or not same or n < 20 else '强'
        out.append(finding('乘系数', lev, '一列等于另一列乘系数' if how == 'x' else '一列等于另一列加常数' if how == '+' else '一列等于另一列乘系数再加常数', a, f'{lb} {eq}{la}{tail}', f'{n} 个数全部符合，误差只剩四舍五入。{both(a, b)}' + ('连噪声也一样。' if noisy else '这两条曲线本身很光滑，可能是用公式算的。') + ('两列是不同的物理量，可能一列本来就是由另一列算出来的。' if diff else '如果是换算单位、归一化或除以面积，就是正常的。') + ('几乎所有列都互相成比例，更像是仿真或算出来的数据。' if tied else '') + many, [series(a, 0, n), series(b, 0, n)], n, 'twin', factor=short(F), constant=short(C)))
    # part of a column rescaled or shifted
    P = defaultdict(list); by = defaultdict(list)
    for k in cols:
        if len(k.v) >= 40 and k.kind == 'table' and np.isfinite(k.v).all() and not axis_name(k.name) and not is_axis(k.v): by[(k.file, k.sheet, len(k.v))].append(k)
    for q in by.values():
        q = q[:250]
        for i, a in enumerate(q):
            for b in q[i + 1:]:
                e = a.v == b.v; m = int(e.sum()); n = len(e)
                if not max(12, .15 * n) <= m <= n - 12: continue
                x, y = a.v[~e], b.v[~e]; g = x != 0
                if g.sum() < 12 or len(np.unique(x[g])) < 8: continue
                r = y[g] / x[g]; f = np.median(r); t = int((np.abs(r / f - 1) < 1e-5).sum()) if f else 0
                if t >= .8 * g.sum() and abs(f - 1) > .004 and 1e-4 < abs(f) < 1e4: P[(a.file, a.sheet)].append((t, a, b, f, m, np.nonzero(~e)[0]))
    for L in P.values():
        t, a, b, f, m, w = max(L, key=lambda z: z[0]); out.append(finding('乘系数', '强' if neat(f) and a.name and unit(a.name) == unit(b.name) else '中', '一列只有一部分被乘了系数', a, f'{letter(b.c)}列对{letter(a.c)}列，从第 {int(a.rows[w[0]])} 行起', f'两列有 {m} 行完全相同，其余 {t} 行正好差 {short(float("%.6g" % f)):g} 倍。', [series(a, 0, len(a.v)), series(b, 0, len(b.v))], t))
    return out

# ---------------------------------------------------------------- same numbers, other order
def reordered(cols):
    by = defaultdict(list); out = []
    for k in cols:
        if 25 <= len(k.v) <= 20000 and k.kind == 'table' and not axis_name(k.name) and not is_axis(k.v) and np.median(digits(k.v[::max(1, len(k.v) // 60)])) >= 4: by[(k.file, k.sheet)].append((k, set(k.v.tolist())))
    for g in by.values():
        best = None; g = g[:300]
        for i, (a, x) in enumerate(g):
            for b, y in g[i + 1:]:
                if min(len(x), len(y)) < 20 or not .5 < len(a.v) / len(b.v) < 2: continue
                m = len(x & y)
                if m >= .95 * min(len(x), len(y)) and min(len(x), len(y)) >= .8 * min(len(a.v), len(b.v)) and not (len(a.v) == len(b.v) and (a.v == b.v).mean() > .5):
                    n = min(len(a.v), len(b.v)); run = max(((a.v[:n - l] == b.v[l:n]).mean() if l >= 0 else (a.v[-l:n] == b.v[:n + l]).mean()) for l in range(-3, 4))
                    if run < .5 and (best is None or m > best[0]): best = (m, a, b)
        if best: m, a, b = best; out.append(finding('复制', '强', '两列的数相同，只是顺序不同', a, f'{letter(a.c)}列和{letter(b.c)}列', f'两列有 {m} 个不同的数是一样的，只是换了顺序。{both(a, b)}', [series(a, 0, len(a.v)), series(b, 0, len(b.v))], m))
    return out

# ---------------------------------------------------------------- replicates worked out backwards
def replicates(cols):
    by = defaultdict(dict); out = []
    for k in cols:
        if k.kind == 'table' and 5 <= len(k.v) <= 3000: by[(k.file, k.sheet)][k.c] = k
    for g in by.values():
        cs = sorted(g); blocks = []; s = 0
        for i in range(1, len(cs) + 1):
            if i == len(cs) or cs[i] != cs[i - 1] + 1: blocks.append(cs[s:i]); s = i
        best = None
        for B in blocks[:40]:
            for w in range(3, 9):
                for i in range(0, min(len(B) - w + 1, 40)):
                    C = B[i:i + w]
                    if any(axis_name(g[c].name) or SPREAD.search(g[c].name) or PEAKS.search(g[c].name) for c in C): continue
                    R = sorted(set.intersection(*(set(g[c].rows.tolist()) for c in C)))
                    if len(R) < 8: continue
                    M = np.array([[dict(zip(g[c].rows.tolist(), g[c].v.tolist()))[r] for c in C] for r in R]) if len(R) < 400 else None
                    if M is None: continue
                    lo, sp = M.min(1, keepdims=True), np.ptp(M, 1)[:, None]; ok = sp[:, 0] > 0; prec = 10. ** -np.percentile(decimals(M.ravel()[:300]), 80); z = np.diff(np.unique(np.round(M.ravel(), 12))); z = z[z > 1e-9 * (np.abs(M).max() + 1e-300)]; prec = max(prec, float(np.percentile(z, 5))) if len(z) > 20 and np.unique(np.round(z / z.min(), 3)).size < .3 * len(z) else prec
                    ok &= (sp[:, 0] > 60 * prec) & np.array([len(set(q)) == w for q in M.tolist()])
                    mv = M[:, 0]; wave = len(R) >= 25 and np.abs(np.diff(mv, 2)).mean() < .12 * np.ptp(mv) / 4 and np.abs(np.diff(mv, 2)).mean() < .5 * np.abs(np.diff(mv)).mean() and (np.diff(R) == 1).mean() > .95     # rows of a smooth sweep: a family of curves, not replicates
                    if wave or ok.sum() < 8 or np.median(sp[ok, 0] / (np.abs(M[ok]).mean(1) + 1e-300)) > 1.2: continue
                    N = ((M - lo) / np.where(sp == 0, 1, sp))[ok]; tol = np.maximum(.004, 1.2 * prec / sp[ok])
                    if w >= 4:
                        md = np.median(N, 0); same = (np.abs(N - md) <= tol).all(1).mean(); T = np.sort(N, 1); sym = (np.abs(T + T[:, ::-1] - 1) <= tol).all(1).mean()
                        inner = ((md > .02) & (md < .98)).sum()
                        for f, what in ((same if inner >= 2 else 0, 'same'), (sym, 'sym')):
                            if f > .6 and (best is None or f * ok.sum() * w > best[0]): best = (f * ok.sum() * w, what, C, int(round(f * ok.sum())), int(ok.sum()), np.array(R)[ok], M[ok])
        if best:
            _, what, C, m, n, R, M = best; k = g[C[0]]; ex = '、'.join(f'{short(x):g}' for x in M[0]); t = '每组重复测量的相对位置都一样' if what == 'same' else '每组重复测量都以平均值为中心对称'
            out.append(finding('倒推数据', '强', t, k, f'{letter(C[0])}–{letter(C[-1])}列，第 {int(R[0])}–{int(R[-1])} 行', f'{n} 组里有 {m} 组是这样。例如第 {int(R[0])} 行：{ex}。独立重复的测量不会有固定的排列，像是先定好平均值和误差，再反推出每个数。', [dict(name=letter(c), x=R[:200].tolist(), y=[short(x) for x in ((M[:200, i] - M[:200].min(1)) / np.ptp(M[:200], 1))]) for i, c in enumerate(C)], m * len(C), 'dots'))
    # replicates that share all decimals
    for g in by.values():
        hit = []; rows = defaultdict(list)
        for k in list(g.values())[:60]:
            if axis_name(k.name): continue
            for r, x in zip(k.rows.tolist(), k.v.tolist()):
                if x != int(x) if abs(x) < 1e15 else False: rows[r].append((k, x))
        for r, L in rows.items():
            L = [(k, x, round(x - np.floor(x), 9)) for k, x in L if abs(x) > 1 and len(repr(x).partition('.')[2]) >= 6 and not fraction(x)]
            seen = {}
            for k, x, fr in L:
                y = seen.get(round(fr, 7))
                if y and .5 < abs(x - y[1]) < 1000: hit.append((r, y[0], y[1], k, x))
                seen[round(fr, 7)] = (k, x)
        if 1 <= len(hit) <= 200: r, a, x, b, y = hit[0]; out.append(finding('手打痕迹', '强' if len(hit) > 2 else '中', '重复测量的小数完全相同，只差一个整数', a, '；'.join(f'{letter(p.c)}{h} 和 {letter(q.c)}{h}' for h, p, _, q, _ in hit[:6]), f'共 {len(hit)} 对。例如第 {r} 行：{x!r} 和 {y!r}，正好差 {round(y - x)}。像是复制以后改了整数部分。', [], len(hit), 'none'))
    return out

# ---------------------------------------------------------------- numbers typed by hand
LG = np.log(10)
def last_digits(u):
    """u: whole numbers (all printed digits). Returns (log10 of the chance, sentence)."""
    n = len(u); d = u % 10; c = np.bincount(d, minlength=10); k3, a = max((int(c[[(a + i) % 10 for i in range(3)]].sum()), a) for a in range(10)); p = [(LG + binom.logsf(k3 - 1, n, .3), f'{n} 个数里有 {k3} 个的末位是 {a}、{(a + 1) % 10}、{(a + 2) % 10}，正常大约 {n * .3:.0f} 个')]
    z = int(c[0]); p5 = np.log(4) + binom.logsf(int(c[0] + c[5]) - 1, n, .2)
    if p5 < p[0][0] + 7: return 0., ''                                          # endings 0 and 5: rounding by eye or a coarse instrument, not typing
    k5, b = max((int(c[[(a + i) % 10 for i in range(5)]].sum()), a) for a in range(10)); p.append((LG + binom.logsf(k5 - 1, n, .5), f'{n} 个数里有 {k5} 个的末位落在 {b}–{(b + 4) % 10}，正常大约一半')); q, t = min(p); return q / LG, t
def typed_one(v, dec):
    out = []; v = np.asarray(v, float); w = v[~np.isin(v, (0, 1, 100))]; n = len(w)
    if n < 8 or dec < 1 or dec > 6: return out
    u = np.round(np.abs(w) * 10. ** dec)
    if np.abs(u - np.abs(w) * 10. ** dec).max() > 1e-3 or u.max() > 1e12 or len(np.unique(u)) < .6 * n: return out
    u = u.astype(np.int64)
    if (u >= 100).mean() > .95 and n >= 20:
        g = np.gcd.reduce(np.diff(np.unique(u))) if len(np.unique(u)) > 1 else 1; p, t = last_digits(u)
        if g == 1 and p < -9: out.append((p, '末位数字扎堆', t))
    d, x = (dec - 2, w * 100) if dec >= 4 and np.abs(w).max() <= 1 else (dec, w)
    if d >= 2:
        f = np.abs(x) % 1; ip = np.floor(np.abs(x))
        if len(np.unique(ip)) >= 3 and x.std() > .6: R = abs(np.exp(2j * np.pi * f).mean()); p = float(-n * R * R / LG); a, b = np.sort(f)[[int(np.ceil(.05 * (n - 1))), int(.95 * (n - 1))]]; p < -7 and b - a < .4 and out.append((p, '小数部分挤在一起', f'{n} 个数的整数部分在变，小数部分九成落在 .{int(a * 100):02d} 到 .{int(b * 100):02d} 之间'))
    return out
def typed(cols, tables=()):
    out = []; by = defaultdict(list)
    for k in cols:
        if k.kind != 'table' or not 8 <= len(k.v) <= 5000 or axis_name(k.name) or is_axis(k.v): continue
        D = decimals(k.v); d = int(np.percentile(D, 95))
        if (D <= d).all() and d <= 6 and (D == d).mean() > .75: [by[(k.file, k.sheet)].append((p, w, t, k)) for p, w, t in typed_one(k.v, d)]
    for L in by.values(): p, w, t, k = min(L, key=lambda z: z[0]); u = np.round(np.abs(k.v) * 10. ** int(np.percentile(decimals(k.v), 95))).astype(np.int64) % 10; out.append(finding('手打痕迹', '中', w, k, where(k), f'{t}，{lang.luck(p)}。列名是“{k.name}”。如果数据是用计数、分档或固定步长算出来的，就是正常的。' + (f'这张表里还有 {len(L) - 1} 列也这样。' if len(L) > 1 else ''), [dict(name='末位数字出现次数', x=list(range(10)), y=np.bincount(u, minlength=10).tolist())] if '末位' in w else [series(k, 0, len(k.v))], len(k.v), 'bars' if '末位' in w else 'dots'))
    for T in [t for t in tables if len(t[2]) >= 6]:                                # smaller ones say too little about chance; the AI can still read them. Tables printed in the PDF: [(file, place, [[text]])]
        f, place, G = T; k = Col(f, place, 1, [1], [0.], '', 'curve'); W = max(map(len, G), default=0); every = []
        for ori, A in (('列', [[r[j] if j < len(r) else '' for r in G] for j in range(W)]), ('行', G)):
            for r in A:
                q = [m for m in (re.fullmatch(r'[<>~≈]?\s*[-−]?(\d+)\.(\d+)\s*%?\s*(±.*)?', (c or '').strip()) for c in r) if m]
                if len(q) < 8: continue
                d = max(len(m[2]) for m in q); v = np.array([float(m[1] + '.' + m[2]) for m in q if len(m[2]) == d]); name = next((c.strip().replace('\n', ' ') for c in r if c and re.search(r'[A-Za-z一-鿿]', c)), '')
                if ori == '列' and len(v) >= 8: every += [int(m[2][-1]) + 100 for m in q if len(m[2]) == d and float(m[1] + '.' + m[2]) not in (0, 1, 100)]
                for p, w, t in typed_one(v, d): out.append(finding('手打痕迹', '强' if p < -10 else '中', w, k, f'{ori}“{name[:30]}”', f'{t}，{lang.luck(p)}。', [dict(name=name[:30] or '数值', x=list(range(1, len(v) + 1)), y=v.tolist())], len(v), 'dots'))
        if len(every) >= 24:
            p, t = last_digits(np.array(every))
            if p < -9: out.append(finding('手打痕迹', '强', '整张表的末位数字扎堆', k, '整张表', f'{t}，{lang.luck(p)}。', [dict(name='末位数字出现次数', x=list(range(10)), y=np.bincount(np.array(every) % 10, minlength=10).tolist())], len(every), 'bars'))
    return out

# ---------------------------------------------------------------- arithmetic in the tables printed in the PDF or in Word
CELL = re.compile(r'[<>~≈]?\s*([-−–+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?|[-−–+]?\d*\.?\d+)\s*%?\s*(?:(?:±|\+/[-−]|\+[-−])\s*(\d*\.?\d+)\s*%?)?\s*[*†‡§¶a-d]{0,3}')
AVG = re.compile(r'(?:the )?(?:avg|average|mean|overall average|macro avg|平均|平均值|均值)\.?(?:\s*[(（\[].{0,12})?|average (?:acc|score|accuracy)\w*\.?', re.I); SUM = re.compile(r'(?:total|sum|合计|总计|总和|小计)\.?(?:\s*[(（\[].{0,12})?', re.I)
def cell(t):
    """(value, decimals, spread as printed) of a cell that holds one number, else None"""
    m = CELL.fullmatch(re.sub(r'\s+', ' ', t or '').strip())
    if not m: return None
    s = m[1].replace(',', '').replace('−', '-').replace('–', '-'); return float(s), len(s.partition('.')[2]), m[2]
def unfold(G):
    """Rows that ended up in one row of cells with several lines each are taken apart again."""
    out = []
    for r in G:
        q = [(c or '').strip().split('\n') for c in r]; n = max((len(x) for x in q), default=1); k = sum(len(x) == n and any(cell(y) for y in x) for x in q)
        out += [[x[i] if len(x) == n else x[0] if len(x) == 1 and i == 0 else '' for x in q] for i in range(n)] if n > 1 and k >= 2 and all(len(x) in (1, n) for x in q) else [[' '.join(x) for x in q]]
    return out
def table_math(tables):
    out = []
    for f, place, G in tables:
        G = unfold(G); W = max(map(len, G), default=0)
        if len(G) < 3 or W < 3 or len(G) > 300 or W > 60: continue
        G = [r + [''] * (W - len(r)) for r in G]; k = Col(f, place, 1, [1], [0.], '', 'curve')
        for ori, A in (('行', G), ('列', [list(c) for c in zip(*G)])):
            C = [[cell(t) for t in r] for r in A]; name = [next((re.sub(r'\s+', ' ', t).strip()[:40] for t in r[:3] if re.search(r'[A-Za-z一-鿿]', t or '')), f'第 {i + 1} {ori}') for i, r in enumerate(A)]
            # ---- an average or a total that does not follow from its own row, while the other rows do
            head = [[A[i][j] for i in range(min(3, len(A)))] for j in range(len(A[0]))]
            for word, want, add in (('平均值', AVG, False), ('合计', SUM, True)):
                for j in [j for j, h in enumerate(head) if any(want.fullmatch(re.sub(r'\s+', ' ', t or '').strip(' ↑↓*')) for t in h)]:
                    stop = max([i for i in range(j) if any(AVG.fullmatch((t or '').strip(' ↑↓*')) or SUM.fullmatch((t or '').strip(' ↑↓*')) for t in head[i])], default=0); R = []
                    for i, r in enumerate(C):
                        q = [x for x in r[stop + 1 if stop else 0:j] if x]
                        if r[j] and len(q) >= 3: v = [x[0] for x in q]; e = [.5 * 10. ** -x[1] for x in q]; t = sum(v) if add else sum(v) / len(v); R.append((i, r[j][0], t, len(q), .5 * 10. ** -r[j][1] + (sum(e) if add else sum(e) / len(e))))
                    bad = [x for x in R if abs(x[1] - x[2]) > x[4] * 1.01 + 1e-9]; good = len(R) - len(bad); far = [x for x in bad if abs(x[1] - x[2]) > 3 * x[4]]
                    if far and good >= 3 and good >= 1.5 * len(bad): i, p, t, m, _ = max(far, key=lambda x: abs(x[1] - x[2])); out.append(finding('表格算术', '强' if good >= 5 and len(bad) <= 2 else '中', f'{word}和各项对不上', k, f'{ori}“{name[i]}”', f'表里写的{word}是 {short(p):g}，按这一{ori}的 {m} 个数算是 {float("%.6g" % t):g}，差 {float("%.3g" % abs(p - t)):g}。同一张表里另外 {good} {ori}都能算对' + (f'，还有 {len(bad) - 1} {ori}也对不上' if len(bad) > 1 else '') + '。如果用了加权，或者有几项没有列出来，就是正常的。', [], m, 'none'))
            # ---- pairs of rows
            use = [i for i, r in enumerate(C) if sum(x is not None for x in r) >= 5]; P = []
            if len(use) > 120: continue
            for x, i in enumerate(use):
                for j in use[x + 1:]:
                    q = [(a, b) for a, b in zip(C[i], C[j]) if a and b and a[1] == b[1]]
                    if len(q) >= 5 and len({a[0] for a, _ in q}) >= 4: d = max(a[1] for a, _ in q); P.append((i, j, q, d, np.array([round((b[0] - a[0]) * 10 ** d) for a, b in q])))
            if not P: continue
            wide = float(np.median([np.subtract(*np.percentile(D, (75, 25))) for *_, D in P])); best = {}; pairs = np.log10(len(P)); luck = {}
            for d in {p[3] for p in P if p[3]}: z = np.array([round(abs(x[0]) * 10 ** d) % 10 ** d for r in C for x in r if x and x[1] == d]); luck[d] = float(((np.unique(z, return_counts=True)[1] / len(z)) ** 2).sum())          # how often two numbers of this table share their decimals
            for i, j, q, d, D in P:
                a = np.array([x[0] for x, _ in q]); b = np.array([y[0] for _, y in q]); m = len(q); same = [(x, y) for x, y in q if x[2] and x[2] == y[2]]
                if is_axis(a) or is_axis(b): continue
                both_sd = sum(bool(x[2] and y[2]) for x, y in q)
                if len(same) >= 6 and len(same) >= .8 * both_sd and len({x[2] for x, _ in same}) >= 4 and (D != 0).sum() >= 2: best.setdefault('sd', []).append((len(same), i, j, q, d, D, 0)); continue
                if not D.any() or m < 5: continue
                u, n = np.unique(D[D != 0], return_counts=True); t = int(n.max()); c = int(u[n.argmax()]); w = max(wide, 4.); s = (t - 1) * np.log10(w) + (binom.logpmf(t, m, .5) + m * np.log(2)) / -np.log(10) - pairs
                if t >= 5 and t >= .75 * m and s >= 5 and abs(abs(c / 10 ** d) - 273) > .5: best.setdefault('add', []).append((s, i, j, q, d, D, c)); continue
                g = 10 ** d; fine = np.array([x[1] == d for x, _ in q]); m, t = int(fine.sum()), int((D[fine] % g == 0).sum()); s = float(binom.logsf(t - 1, m, luck[d])) / -np.log(10) - pairs if d else 0
                if t >= 5 and t >= .75 * m and s >= 4 and len({round(x * g) % g for x in a[fine].tolist()}) >= 3 and (D[fine] != 0).sum() >= .6 * m: best.setdefault('whole', []).append((s, i, j, q, d, D, t))
            for how, L in best.items():
                L.sort(key=lambda z: -z[0]); s, i, j, q, d, D, c = L[0]; m = len(q); two = f'{ori}“{name[i]}”和“{name[j]}”'; more = f'这张表里这样的还有 {len(L) - 1} 对。' if len(L) > 1 else ''; eg = '，'.join(f'{x[0]:g} 对 {y[0]:g}' for x, y in q[:4]); plots = [dict(name=name[i], x=list(range(1, m + 1)), y=[x[0] for x, _ in q]), dict(name=name[j], x=list(range(1, m + 1)), y=[y[0] for _, y in q])]
                if how == 'add': t = int((D == c).sum()); out.append(finding('表格算术', '强' if s >= 8 else '中', f'一{ori}等于另一{ori}加减同一个数', k, two, f'{m} 个数里有 {t} 个正好差 {abs(c) / 10 ** d:g}（{eg}…）。分开测的两组结果不会这么整齐。如果只是换了零点或参考值，就是正常的。{more}', plots, t, 'twin'))
                elif how == 'whole': out.append(finding('表格算术', '强' if s >= 8 else '中', f'两{ori}的小数部分一样，只差整数', k, two, f'{m} 个数里有 {c} 个的小数部分相同，差的都是整数（{eg}…），{lang.luck(-s)}。像是在另一{ori}的数上加减出来的。{more}', plots, c, 'twin'))
                else: out.append(finding('表格算术', '强' if s >= 8 else '中', f'两{ori}的误差完全相同，平均值却不同', k, two, f'± 后面的数有 {s} 个完全一样，± 前面的数却有 {int((D != 0).sum())} 个不同（{"，".join(f"{x[0]:g}±{x[2]} 对 {y[0]:g}±{y[2]}" for x, y in [z for z in q if z[0][2] and z[0][0] != z[1][0]][:3])}…）。重新测一遍，误差不会一个不变。{more}', plots, s, 'twin'))
    return out

# ---------------------------------------------------------------- curves read from a PDF
def curve_noise(curves):
    """The same noise drawn twice: inside one curve, or in two curves of one page. curves: Col with kind 'curve' and extra x in rows."""
    out = []; by = defaultdict(list)
    for k in curves:
        if len(k.v) >= 60: by[(k.file, k.sheet)].append(k)
    for g in by.values():
        N = 240; Y = []; Q = []
        for k in g[:3000]:
            y = np.interp(np.linspace(0, 1, N), np.linspace(0, 1, len(k.v)), k.v); d = np.diff(y, 2); s = np.sqrt((d * d).sum()); turn = (np.sign(d[1:]) * np.sign(d[:-1]) < 0).mean()
            if s > .25 and turn > .25 and np.median(np.abs(d)) > .004: Y.append(d / s); Q.append(k)
        if len(Y) > 1:
            G = np.abs(np.array(Y) @ np.array(Y).T); I, J = np.nonzero(np.triu(G > .998, 1)); L = [(i, j) for i, j in zip(I, J) if not ('段（' in Q[i].name and Q[i].name.split()[0] == Q[j].name.split()[0])and (abs(Q[i].v.mean() - Q[j].v.mean()) > .3 or Q[i].name.split()[0] != Q[j].name.split()[0])]            # the way there and back of one loop may be drawn over each other
            if L: i, j = L[0]; a, b = Q[i], Q[j]; out.append(finding('复制', '弱', '同一页两条曲线的噪声一样', a, f'{a.name} 和 {b.name}', f'两条曲线的抖动几乎完全相同（相关系数 {G[i, j]:.4f}），只差位置或高度。同一条曲线画在两个小图里、作参考波形，都是正常的，要看原图。' + (f'这一页还有 {len(L) - 1} 对。' if len(L) > 1 else ''), [series(a, 0, len(a.v)), series(b, 0, len(b.v))], len(a.v), 'twin'))
        for k in g[:400]:
            v = k.v; n = len(v)
            if n < 200 or n > 20000: continue
            d = np.diff(v, 2); s = d.std()
            if s < .01 or (np.sign(d[1:]) * np.sign(d[:-1]) < 0).mean() < .3: continue
            w = 80; seg = [(p, d[p:p + w]) for p in range(0, len(d) - w, w)]; M = np.lib.stride_tricks.sliding_window_view(d, w); S = np.sqrt((M * M).sum(1)) + 1e-12; hits = defaultdict(list)
            for p, z in seg[:120]:
                r = (M @ z) / S / (np.sqrt((z * z).sum()) + 1e-12); r[max(0, p - w):p + w] = 0; q = int(r.argmax())
                if r[q] > .9995 and len(np.unique(np.round(z, 3))) > 25: hits[q - p].append(p)
            if hits and max(map(len, hits.values())) >= 2:
                lag, at = max(hits.items(), key=lambda t: len(t[1])); c = len(at); a, b = min(at), max(at) + w; near = lambda i: 0 <= i < len(d) and 0 <= i + lag < len(d) and abs(d[i] - d[i + lag]) < .05 * s       # from the windows to the exact ends
                while near(a - 1): a -= 1
                while near(b): b += 1
                b += 2; two = sorted((a, a + lag)); out.append(finding('复制', '强', '同一条曲线里，一段被平移后又用了一次', k, k.name, f'约 {b - a} 个点的抖动和另一段完全相同，相隔 {abs(lag)} 个点：大约是第 {two[0] + 1}–{two[0] + b - a} 点和第 {two[1] + 1}–{two[1] + b - a} 点。', [series(k, 0, n)], c * w, 'marks', marks=[[int(k.rows[t]), int(k.rows[min(n, t + b - a) - 1])] for t in two]))
    return out

def drop_repeats(cols):
    """The same workbook often comes twice (alone and inside a zip)."""
    S = defaultdict(list); seen = {}; out = []
    for k in cols: S[(k.file, k.sheet)].append(k)
    for (f, s), q in S.items():
        h = (s, tuple((k.c, len(k.v), hash(k.v.tobytes())) for k in q))
        if q[0].kind == 'curve' or h not in seen: seen[h] = 1; out += q
    return out
def run(cols, tables=(), step=lambda *a: None, on=frozenset(('copy', 'scale', 'rep', 'typed', 'curve', 'table'))):
    cols = drop_repeats(cols)
    out = []; T = [k for k in cols if k.kind != 'curve']; C = [k for k in cols if k.kind == 'curve']
    for name, f in (('复制', lambda: (copies(T) + reordered(T) if 'copy' in on else []) + (curve_noise(C) if 'curve' in on else [])), ('乘系数', lambda: scaled(T) if 'scale' in on else []), ('手打痕迹', lambda: (replicates(T) if 'rep' in on else []) + (typed(T, tables) if 'typed' in on else [])), ('表格算术', lambda: table_math(tables) if 'table' in on else [])): step(name); out += f()
    out.sort(key=lambda h: ('强中弱'.index(h['level']), -h['n'])); C = defaultdict(list); R = []
    for h in out:
        C[(h['title'], h['level'])].append(h)
        if len(C[(h['title'], h['level'])]) <= 6: R.append(h)
    for L in C.values():
        if len(L) > 6: L[0]['detail'] += f'其他表格里同类的还有 {len(L) - 6} 处没有列出。'
    return R
