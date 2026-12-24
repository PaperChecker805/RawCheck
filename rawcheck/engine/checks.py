"""Checks other than random numbers: copied blocks, scaled copies, reordered values, back-calculated replicates, hand-typed digits.
Input: list of Col. Output: list of findings (plain dicts, ready for JSON)."""
import lang
import re
from collections import defaultdict
import numpy as np
from scipy.stats import binom, chi2
LG = np.log(10)

AXIS = re.compile(r'^\s*(time|t)\b|\btime\b|时间|freq|频率|wave ?len|wavenum|波长|波数|raman shift|binding energ|2 ?.?theta|2θ|\bangle|角度|epoch|轮次|iteration|\bstep\b|index|序号|\bno\.?$|number of|\bcycles?\b ?(n|#|$)|distance|position|位置|\bx\b|x-axis|label|temperature|温度|\bV_?(G|D|DS|GS|g|d|ds|gs)\b|gate vol|drain vol|voltage|电压|\bbias|energy ?\(|photon energy|electric field|displacement|\bq ?\(|strain|frame', re.I)
INPUT = re.compile(r'\bv_?in\d*\b|\binputs?\b|\bstim|\bclo?c?k\b|\bpulses?\b|trigger|\bgate\b|laser power|\bcommand|set ?point|\bmask\b|输入|激励|触发', re.I)
VOLT = re.compile(r'^\s*V(?!_?(out|oc|m\b|mem))[\w,. ]*(\(|\[|/|$)|\((m|k)?V\)\s*$')                 # a voltage is usually what was applied; V_out and membrane voltages are data
MODEL = re.compile(r'\bfit|fitting|拟合|simul|仿真|模拟|theor|理论|model|target|ideal|baseline fit|guide', re.I)
PEAKS = re.compile(r'\bpeaks?\b|\bsum\b|envelope|backgr|bkg|component|deconv|\b[1-5][spdf]\b|[1-5][spdf](1/2|3/2|5/2|7/2)|(?-i:\b[A-Z][a-z]?[-=–≡][A-Z][a-z]?\b)|COOH|分峰|本底|背景|residual', re.I)      # parts of a fitted spectrum share stretches by construction
SPREAD = re.compile(r'error|\bs\.? ?d\.?\b|\bstd|sem\b|误差|标准差|deviation', re.I)
class Col:
    __slots__ = ('file', 'sheet', 'c', 'rows', 'v', 'name', 'kind', 'u', 'top', 'fine', 'data')          # top: the label above the name, such as the sample; fine: see units()
    def __init__(s, file, sheet, c, rows, v, name='', kind='table', top=''): s.file, s.sheet, s.c, s.rows, s.v, s.name, s.kind, s.u, s.top, s.fine, s.data = file, sheet, c, np.asarray(rows), np.asarray(v, float), name, kind, None, top, None, False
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
def axis_name(n): return bool(AXIS.search(n) or INPUT.search(n) or VOLT.search(n) and not re.search('out|membrane|open', n, re.I)) and not re.match(r'\s*T\s*[(\[/]\s*%', n)          # T (%) is transmission
TIME = re.compile(r'^\s*t\s*([(\[/]\s*(s|ms|min|h|hr|d)\b|$)|\btime\b|时间|\bhours?\b|\bdays?\b|capacity|容量|\bcycles?\b', re.I); READING = re.compile(r'voltage|电压|potential|temperature|温度|strain|displacement|\bangle|distance|position|位置', re.I)
def axis_col(k): return axis_name(k.name) and not k.data
def mark_data(cols):
    """Voltage, temperature or strain next to a column of times is what was measured, not what was set."""
    G = defaultdict(list); [G[(k.file, k.sheet)].append(k) for k in cols]
    for g in G.values():
        clock = any(TIME.search(k.name) and is_axis(k.v[:5000]) for k in g)
        for k in g: k.data = bool(clock and not TIME.search(k.name) and (READING.search(k.name) or VOLT.search(k.name)) and not INPUT.search(k.name))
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
def told_apart(q, use):
    """The columns q carry the same name, but it is the name of a quantity that most columns of the sheet have (Jsc, Intensity), and the labels above it are different samples."""
    L = [k.name for k in use if (k.file, k.sheet) == (q[0].file, q[0].sheet)]; t = {k.top for k in q}; words = {frozenset(re.findall(r'[^\W_]+', x.lower())) for x in t}; return bool(q[0].name) and len({k.name for k in q}) == 1 and len(words) == len(q) and '' not in t and L.count(q[0].name) >= max(3, .6 * len(L)) and not any(re.match(r'\s*(fig|panel|extended|supp|图|[a-z]\W?(\s|$))', x, re.I) for x in t)
def copies(cols, K=8):
    out = []; use = []; G = defaultdict(list); first = {}
    for k in cols: first[(k.file, k.sheet)] = min(k.c, first.get((k.file, k.sheet), 10**9))
    for k in cols:
        if len(k.v) < 10 or axis_col(k) or SPREAD.search(k.name) or is_axis(k.v[len(k.v) // 50:]) or len(np.unique(k.v[:5000])) < 6: continue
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
        out.append(finding('复制', '中' if mirror or dup < 3 and len({k.name for k in m}) == 1 and not told_apart(m, use) or not m[0].name else '强', '同一张表里有完全相同的列', m[0], '；'.join(' = '.join(letter(k.c) for k in q[:8]) + ('…' if len(q) > 8 else '') for q in L[:6]) + (' 等' if len(L) > 6 else ''), f'这张表 {tot} 列数据里，有 {dup} 列是重复的。最多的一组有 {len(m)} 列相同，每列 {len(m[0].v)} 个数。', [series(k, 0, len(k.v)) for k in m[:3]], dup))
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
            moved = abs(int(B.rows[q]) - int(A.rows[p]))                                     # rows, not positions: an empty cell further up moves nothing
            fit = any(PEAKS.search(k.name) or MODEL.search(k.name) for k in (A, B)); out.append(finding('复制', '弱' if fit else '强' if m >= 15 and ev > 12 and (A.name or B.name) else '中', '两列里有一整段完全相同', A, f'{where(A, p, p + m)} = {where(B, q, q + m)}', f'连续 {m} 个数逐个相同' + (f'，但错开了 {moved} 行' if moved else '') + (f'；两列合计有 {tot} 个数相同' if tot > m else '') + f'。{both(A, B)}{"像是谱峰拟合的分量，没有峰的地方本来就相等。" if fit else ""}{more}', [series(A, max(0, p - 30), min(len(A.v), p + m + 30)), series(B, max(0, q - 30), min(len(B.v), q + m + 30))], m, 'align' if moved else 'overlay', shift=int(B.rows[q]) - int(A.rows[p])))
        elif cover < .9 and len({re.sub(r'\W+', '', k.name.lower()) for k in (A, B)}) > 1 and A.name and B.name: out.append(finding('复制', '弱', '两张表里有一段相同', A, f'{s1} {where(A, p, p + m)} = {s2} {where(B, q, q + m)}', f'连续 {m} 个数相同，{both(A, B)}如果一张是另一张的局部放大，就是正常的。{more}', [series(A, p, p + m, f'{s1} {A.name}'), series(B, q, q + m, f'{s2} {B.name}')], m))
    return out

# ---------------------------------------------------------------- y = factor * x + constant
def neat(x): return bool(x != 0 and abs(x) < 1e6 and len(('%.12g' % abs(float('%.7g' % x))).split('e')[0].replace('.', '').strip('0')) <= 4)
def trembles(k):
    """Noise far above the rounding, in most places. A steep part elsewhere in the curve does not matter."""
    v = k.v[:6000]; return len(v) > 8 and turns(v) > .45 and bool((1.12 * half(k, v) < .1 * jitter(v)).mean() > .6)
def scaled(cols, seen=None):
    G = defaultdict(list); out = []; H = defaultdict(list); lone = defaultdict(list); soft = defaultdict(list)
    for k in cols:
        v = k.v
        if not 12 <= len(v) <= 60000 or not np.isfinite(v).all() or np.abs(v).max() > 1e30 or is_axis(v[1:]) or len(np.unique(v)) < 10 or np.median(digits(v[::max(1, len(v) // 40)])) < 3: continue
        G[len(v)].append(k)
    for n, q in G.items():
        q = q[:1500]
        if len(q) < 2: continue
        ix = np.unique(np.linspace(1, n - 1, min(n, 1500)).astype(int)); A = np.array([k.v[ix] for k in q]); m = np.median(A, 1, keepdims=True); s = np.percentile(np.abs(A - m), 90, axis=1, keepdims=True) + 1e-300; Z = np.clip((A - m) / s, -3, 3); Z -= Z.mean(1, keepdims=True); Z /= np.sqrt((Z * Z).sum(1, keepdims=True)) + 1e-300
        mid, fine = {}, {}
        for i, j in zip(*np.nonzero(np.triu(np.abs(Z @ Z.T) > 1 - 3e-5, 1))):
            a, b = q[i], q[j]; x, y = a.v, b.v
            if np.array_equal(x[1:], y[1:]): continue
            if i not in mid: u = np.sort(x); w = (x >= u[max(1, int(.05 * n))]) & (x <= u[min(n - 2, int(.95 * n))]); mid[i] = w if w.sum() >= 10 and len(np.unique(x[w])) >= 8 else None
            if (w := mid[i]) is None: continue
            if j not in fine: fine[j] = 10. ** -np.percentile(decimals(y[:200]), 90)
            f, c = np.polyfit(x[w], y[w], 1); r = np.median(y[w][x[w] != 0] / x[w][x[w] != 0]); d = np.median(y[w] - x[w]); sp = np.ptp(y[w]); prec = fine[j]
            for F, C, how in ((r, 0., 'x'), (1., d, '+'), (f, c, 'x+')):
                e = np.percentile(np.abs(y - F * x - C)[w], 98)
                if e <= max(3e-5 * sp, .51 * prec + 1e-12 * np.abs(y).max()) and e < 3e-3 * sp: break
            else: continue
            if seen is not None: seen.add(frozenset((id(a), id(b))))
            if how != '+' and (abs(F - 1) < 1e-6 or F == 0): continue
            root = how == 'x' and min(min(abs(abs(F) * np.sqrt(k) - 1), abs(abs(F) / np.sqrt(k) - 1)) for k in range(2, 61)) < 2e-5 or how == 'x+' and abs(abs(C) - abs(F)) < 1e-5 * abs(F)      # standard error from standard deviation; percent change from ratio
            ten = how == 'x' and abs(np.log10(abs(F)) - round(np.log10(abs(F)))) < 1e-5; top = lambda v: min(abs(np.abs(v).max() - 1), abs(np.abs(v).max() - 100) / 100, abs(v[0] - 1), abs(v[1] - 1)) < 1e-6; made = lambda k: re.search(r'norm|归一|%|density|/cm|/mm|per |ratio|relative|Δ|delta|log', k.name, re.I)
            sure = any(axis_col(k) or SPREAD.search(k.name) or MODEL.search(k.name) for k in (a, b)); key = (a.file, a.sheet) if (a.file, a.sheet) == (b.file, b.sheet) else (a.file, a.sheet, b.file, b.sheet)
            if root or ten or sure or bool(made(a)) != bool(made(b)):
                if len(key) == 2 and not (ten and unit(a.name) != unit(b.name)): soft[key].append((n, a, b, float(F), float(C), how, doubt(a, b)[1] or ('这个系数常见于换算单位，或者由标准差算标准误。' if root or ten else '可能是归一化，或者换了单位。')))
                continue
            rough = np.std(np.diff(x, 2)) / (np.std(np.diff(x)) + 1e-300) if n > 3 else 0; t = (bool(rough > .35) or how == 'x' and len(key) == 2 and .2 < abs(F) < 5 and not any(abs(abs(F) / q - 1) < 1e-5 or abs(abs(F) * q - 1) < 1e-5 for q in EASY) and trembles(a), n, a, b, float(F), float(C), how, float(rough)); (lone if how != '+' and (top(x) or top(y)) else H)[key].append(t)
    for g, L in lone.items():                                                          # a curve and its normalised version come in pairs, for every sample. One such pair among several curves with the same name is a copy
        _, n, a, b, F, _, how, _ = L[0]; q = [k for k in cols if (k.file, k.sheet, k.name) == (a.file, a.sheet, a.name) and len(k.v) == n]
        if len(g) == 2 and len(L) == 1 and L[0][0] and how == 'x' and .2 < abs(F) < 5 and a.name and a.name == b.name and (a.top != b.top or not a.top) and len(q) > 3 and not (top(a.v) and top(b.v)): H[g] += L
        elif len(g) == 2: soft[g] += [(t[1], *t[2:7], '可能是归一化，或者换了单位。') for t in L]
    for g, L in H.items():
        L.sort(key=lambda t: (not t[0], not neat(t[5] if t[6] == '+' else t[4]), -t[1])); noisy, n, a, b, F, C, how, rough = L[0]; same = len(g) == 2; cls = {t[2].c for t in L} | {t[3].c for t in L}
        f = f'{short(float("%.6g" % F)):g}'; c = f'{short(float("%.6g" % C)):g}'; sg = f' {"+" if C >= 0 else "−"} {c.lstrip("-")}'; eq = '= ' if how == '+' else f'= {f} × '; tail = '' if how == 'x' else sg; la, lb = (letter(a.c) + '列', letter(b.c) + '列') if a.kind != 'curve' else (a.name, b.name); la, lb = (la, lb) if same else (f'{a.sheet} {la}', f'{b.sheet} {lb}')
        tied = len(L) > 3 * len(cls) and len(cls) > .75 * sum((k.file, k.sheet) == (a.file, a.sheet) for k in cols); diff = other_quantity(a.name, b.name); many = f'这张表里这样成对的还有 {len(L) - 1} 组，涉及 {len(cls)} 列。' if len(L) > 1 else ''; lev = '弱' if diff or not noisy else '中' if tied or not same or n < 20 else '强'
        out.append(finding('乘系数', lev, '一列等于另一列乘系数' if how == 'x' else '一列等于另一列加常数' if how == '+' else '一列等于另一列乘系数再加常数', a, f'{lb} {eq}{la}{tail}', f'{n} 个数全部符合，误差只剩四舍五入。{both(a, b)}' + ('连噪声也一样。' if noisy else '这两条曲线本身很光滑，可能是用公式算的。') + ('两列是不同的物理量，可能一列本来就是由另一列算出来的。' if diff else '如果是换算单位、归一化或除以面积，就是正常的。') + ('几乎所有列都互相成比例，更像是仿真或算出来的数据。' if tied else '') + many, [series(a, 0, n), series(b, 0, n)], n, 'twin', factor=short(F), constant=short(C)))
    for g, L in soft.items():
        L.sort(key=lambda t: (bool(axis_col(t[1]) or axis_col(t[2])), t[1].name != t[2].name, -t[0])); n, a, b, F, C, how, why = L[0]; cls = {k.c for t in L for k in t[1:3]}; f, c = f'{short(float("%.6g" % F)):g}', f'{short(float("%.6g" % abs(C))):g}'; tail = '' if how == 'x' else f' {"+" if C >= 0 else "−"} {c}'
        out.append(finding('乘系数', '弱', '一列等于另一列乘系数' if how == 'x' else '一列等于另一列加常数' if how == '+' else '一列等于另一列乘系数再加常数', a, f'{letter(b.c)}列 = ' + ('' if how == '+' else f'{f} × ') + f'{letter(a.c)}列{tail}', f'{n} 个数全部符合，误差只剩四舍五入。{pair(a, b)}{why}' + (f'这张表里这样成对的还有 {len(L) - 1} 组，涉及 {len(cls)} 列。' if len(L) > 1 else ''), [series(a, 0, n), series(b, 0, n)], n, 'twin', factor=short(F), constant=short(C)))
    # part of a column rescaled or shifted
    P = defaultdict(list); by = defaultdict(list)
    for k in cols:
        if len(k.v) >= 40 and k.kind == 'table' and np.isfinite(k.v).all() and not axis_col(k) and not is_axis(k.v): by[(k.file, k.sheet, len(k.v))].append(k)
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

# ---------------------------------------------------------------- most of a curve, or a piece of it, is another one times a factor or plus a constant
WORKED = re.compile(r'correct|subtract|(?<![a-z])raw(?![a-z])|smooth|filter|baseline|offset|shift|calibrat|扣除|校正|原始|平滑|滤波|偏移', re.I)          # the same measurement before and after one step of processing
def units(v):
    """What the numbers of a column can resolve: {size: half a unit of the last digit written}, the half step of the instrument, how often two steps are the same. Small numbers may carry more decimals than large ones."""
    w = v[::max(1, len(v) // 1500)]; a = np.abs(w); g = a > 0; e = np.floor(np.log10(np.where(g, a, 1))).astype(int); D = {}
    for q in np.unique(e[g])[::-1][:12]: x = w[g & (e == q)]; x = np.sort(decimals(x[::max(1, len(x) // 20)])); D[int(q)] = .5 * 10. ** -float(x[int(.9 * (len(x) - 1))])
    u = np.unique(v[:6000]); d = np.diff(u); d = d[d > 1e-9 * np.abs(v).max()] if len(u) > 5 else d[:0]; grid = .5 * float(d.min()) if len(d) > 4 and (np.abs(d / d.min() - np.round(d / d.min())) < .02).mean() > .95 else 0.          # an instrument that only knows certain steps
    z = np.diff(v[:6000]); h = max(grid, max(D.values(), default=0.), 1e-12 * np.abs(v).max()); n = np.unique(np.round(z / (4 * h)), return_counts=True)[1] if h > 0 and len(z) else np.array([1]); return D, grid, float(((n / n.sum()) ** 2).sum())
def half(k, v=None):
    if k.fine is None: k.fine = units(k.v)
    v = k.v if v is None else v; D, grid, _ = k.fine; a = np.abs(v); e = np.floor(np.log10(np.where(a > 0, a, 1))).astype(int); lo = min(D, default=0); T = np.array([D.get(q, np.nan) for q in range(lo, max(D, default=0) + 1)] or [0.]); T = np.where(np.isfinite(T), T, np.nanmin(T)); o = T[np.clip(e - lo, 0, len(T) - 1)]; o[a == 0] = T[0]; return np.maximum(np.maximum(o, grid), 1e-14 * a)
def jitter(v, at=None):
    """How much the numbers tremble around each row. From fourth differences, so a smooth curve has next to none."""
    d = np.abs(np.convolve(v, (1, -4, 6, -4, 1), 'valid')) / 5.64; d = np.pad(d, 6, 'reflect' if len(d) > 6 else 'edge'); return np.median(np.lib.stride_tricks.sliding_window_view(d, 9)[slice(None) if at is None else at], 1)
def turns(v):
    """Share of places where a curve changes its bend: about .7 for noise, near 0 for a smooth curve."""
    d = np.diff(v, 2); d = d[d != 0]; return float((d[1:] * d[:-1] < 0).mean()) if len(d) > 4 else 0.
def chance(tol, j): return np.minimum(1, .56 * tol / np.maximum(j, 1e-300))          # that a number with this jitter falls within the tolerance by luck
def follow(x, y, hx, hy, jx, how, at, slacks=(1e-7, 5e-5), least=0.):
    """Which numbers follow y = f x, y = x + c or y = f x + c, fitted at the rows `at`. ev: -log10 of the chance; only rows that tremble more than the rounding count. least: how often two steps of the column are the same anyway. jx None: a smooth curve, judged only by the rows that do not follow."""
    best = None
    with np.errstate(all='ignore'):
        if how == 'x+': f, c = map(float, np.polyfit(x[at], y[at], 1))
        else:
            q = (y / x if how == 'x' else y - x)[at]; q = np.sort(q[np.isfinite(q)])
            if not len(q): return None
            near = lambda v: (np.abs(q - v) <= 5e-5 * abs(v)).sum() if how == 'x' else (np.abs(q - v) <= 2 * float(np.median(hx + hy))).sum(); q = float(max((np.median(q), q[int(.3 * len(q))], q[int(.7 * len(q))]), key=near)); f, c = (q, 0.) if how == 'x' else (1., q)
        if not np.isfinite(f + c) or f == 0: return None
        for slack in slacks if how == 'x' else (1e-9,):                         # 5e-5: rounded once more on the way
            fit = lambda f: np.abs(y - f * x - c) <= hy + abs(f) * hx + slack * np.maximum(np.abs(y), abs(f) * np.abs(x)); m = fit(f); tol = hx + slack * np.abs(x) + hy / abs(f); p = np.maximum(chance(tol, jx), least) if jx is not None else np.full(len(x), .01); real = (x != 0) & (y != 0) | (how != 'x'); q = np.abs(y - f * x - c)[real & ~m] / abs(f); r = np.abs(x)[real & ~m] if how == 'x' else 1.
            if len(q) > 4: p = np.maximum(p, chance(tol / (np.abs(x) + 1e-300) if how == 'x' else tol, 1.25 * float(np.median(q / r))))          # rows that do not follow show how far apart two unrelated rows are
            use = (p < .3) & real & ((p > .003) | (slack < 1e-6))
            if how == 'x' and (m & use).sum() > 5: g = float(np.median(y[m & use] / x[m & use])); m2 = fit(g); (f, m) = (g, m2) if m2.sum() >= m.sum() else (f, m)
            n, k = int(use.sum()), int((m & use).sum())
            if k < 8: continue
            ev = min(999., -float(binom.logsf(k - 1, n, float(np.clip(p[use].mean(), 1e-12, 1)))) / LG)
            if best is None or ev > best['ev'] + 3: best = dict(f=f, c=c, m=m, use=use, p=p, ev=ev, k=k, n=n, how=how, near=slack > 1e-6)
    return best
def converted(a, b, f, c, how):
    """A whole column that is another one times f: only written in another unit, normalised, or worked out from it?"""
    x, y = a.v, b.v; top = lambda v: min(abs(q / z - 1) for q in (np.abs(v).max(), v[0], v[1]) for z in (1, 100)) < 1e-6; g = abs(f)
    return bool(how == 'x' and (abs(np.log10(g) - round(np.log10(g))) < 1e-5 or min(min(abs(g * np.sqrt(k) - 1), abs(g / np.sqrt(k) - 1)) for k in range(2, 61)) < 2e-5) or how != '+' and (top(x) or top(y)) or how == 'x+' and abs(abs(c) - g) < 1e-5 * g)
STAT = re.compile(r'(?<![a-z])(q[1-4]|median|mean|avg|average|upper|lower|lwr|upr|lcl|ucl|lb|ub|ci\d*|percentile|quartile|min|max|minimum|maximum|sum|total|中位数|平均|最大|最小|上限|下限)(?![a-z])', re.I); SIDE = re.compile(r'(?<![a-z])(low|high|lo|hi|mu)(?![a-z])', re.I)
ID = re.compile(r'\bids?\b|^\s*(start|end)\s*$|neighbou?rhood|\bpeptide|\bpsms?\b|\bscore\b|isotopic peak|\bdepths?\b|\bscan\b|\brank|\baccession|^\s*(days?|hours?|hrs?|weeks?|months?|years?|age|dates?|minutes?|seconds?)\W*(\(.*\)?)?\s*$|#\s+[a-z]{3}|编号|排名|日期|天数', re.I)
THEORY = re.compile(r'\bDFT\b|def2|b3lyp|hartree|ωb97|\bcalc|comput|predict|optimal|optimi[sz]|\bp?dos\b|计算|预测|最优', re.I); PART = re.compile(r'\bsum\b|envelope|backgr|bkg|component|deconv|residual|分峰|本底|背景', re.I); PLACE = re.compile(r'\bposition|\bdistance|coordinate|坐标|^\s*time\b', re.I)
MADE = re.compile(r'norm|归一|%|density|/cm|/mm|per |ratio|relative|Δ|delta|log', re.I)
def doubt(a, b, memo={}):
    """What the names say against two columns: 0 nothing, 1 or 2 how far the level goes down, and why. Nothing is left out for its name: a name can mislead."""
    def tag(k):
        w = who(k); q = (k.name, k.top, k.sheet)
        if q not in memo:
            if len(memo) > 20000: memo.clear()
            low = lambda r: frozenset(x.lower() for x in r.findall(w)); n = k.name.replace('_', ' '); memo[q] = (bool(MODEL.search(f'{w} {k.sheet}') or THEORY.search(w)), bool(SPREAD.search(n) or re.search(r'(?<![a-z])[xy]?err(?![a-z])', n, re.I)), axis_name(k.name) or bool(PLACE.search(w)), bool(ID.search(k.name)), bool(PART.search(k.name)), bool(PEAKS.search(k.name)), low(STAT), low(WORKED), low(SIDE), bool(MADE.search(w)))
        return memo[q]
    x, y = tag(a), tag(b)
    for i, t in ((0, '从列名看，可能是拟合、仿真或计算的结果。'), (1, '从列名看，可能是误差。'), (2, '从列名看，可能是坐标，或者是人为设定的条件。'), (3, '从列名看，可能是编号、得分或位置。'), (4, '从列名看，可能是谱峰拟合的分量。')):
        if x[i] or y[i]: return 2, t
    if other_quantity(a.name, b.name): return 2, '从列名看，是两个不同的物理量，一列可能是由另一列算出来的。'
    if x[6] != y[6]: return 2, '从列名看，可能是同一组数的不同统计量。'
    if x[7] != y[7]: return 2, '从列名看，可能是同一组数处理前后的两份。'
    if x[9] != y[9] or x[8] != y[8]: return 1, '从列名看，一列可能是由另一列换算来的。'
    return (1, '从列名看，可能是谱峰拟合的分量。') if x[5] or y[5] else (0, '')
def alike(a, b): f = lambda k: re.sub(r'[\d\W_]+|s\b', '', who(k).lower()); return f(a) == f(b)          # Curve 1 and Curve 2, but not ring current and turnover
LV = '强中弱'
def who(k): return re.sub(r'\s+', ' ', f'{k.top} {k.name}').strip()[:70]
def pair(a, b): return f'列名是“{who(a) or "空"}”和“{who(b) or "空"}”。' if who(a) or who(b) else '两列都没有列名。'
def spans(rows, bad, most=4):
    """The rows where bad is true, in words."""
    i = np.nonzero(bad)[0]; L = [q for q in np.split(i, np.nonzero(np.diff(i) > 3)[0] + 1) if len(q)]; L.sort(key=len, reverse=True); s = sorted(L[:most], key=lambda q: q[0]); return '第 ' + '、'.join(f'{int(rows[q[0]])}–{int(rows[q[-1]])}' if len(q) > 1 else str(int(rows[q[0]])) for q in s) + (' 行等处' if len(L) > most else ' 行')
def by_sheet(cols, lo, hi):
    G = defaultdict(list)
    for k in cols:
        if not (lo <= len(k.v) <= hi and np.isfinite(k.v).all() and np.abs(k.v).max() < 1e30): continue
        w = k.v[:4000]; u = np.unique(w); count = len(u) > .95 * len(w) and np.ptp(w) < 1.5 * len(w) and (w == np.round(w)).all()                    # numbers of samples, in any order
        if len(u) >= 12 and not count and not is_axis(k.v[min(10, len(k.v) // 8):]): G[(k.file, k.sheet)].append(k)
    return G
def number(x): return f'{short(float("%.6g" % x)):g}'
def votes(x, Y, hx, H):
    """How many numbers of each row of Y are x times one factor, x plus one constant, x plus a whole number; and how many there are."""
    N = np.isfinite(Y).sum(1); out = []; m = len(x)
    with np.errstate(all='ignore'):
        for R, T in ((Y / x, H / np.abs(x)), (Y - x, H + hx + 1e-9 * np.abs(x))):
            f = np.sort(R, 1)[:, [int(.3 * m), m // 2, int(.7 * m)]]; best = 0                        # the numbers that agree lie side by side once sorted, so one of these three is among them
            for c in f.T: c = c[:, None]; best = np.maximum(best, (np.abs(R - c) <= (T + np.abs(c) * (hx / np.abs(x) + 5e-5) if not out else T)).sum(1))
            out.append((best, N))
        out.append(((np.abs(R - np.round(R)) <= np.minimum(T, .01)).sum(1), N))
    return out
def lined(cols, seen):
    """Two columns of one sheet, row by row: most rows follow one factor or one constant, or the differences are whole numbers though the numbers are not."""
    out = []
    for g in by_sheet(cols, 20, 60000).values():
        g = sorted(g[:1500], key=lambda k: (len(k.v), k.c)); Q = []; L = []
        for k in g:
            if Q and len(k.v) <= 1.15 * len(Q[-1][0].v) + 3: Q[-1].append(k)
            else: Q.append([k])
        for q in Q:
            if len(q) < 2: continue
            ref = q[len(q) // 2].rows; S = ref[np.unique(np.linspace(0, len(ref) - 1, min(len(ref), 240)).astype(int))]; n, m = len(q), len(S); M, D, J = np.full((3, n, m), np.nan)
            for i, k in enumerate(q): p = np.minimum(np.searchsorted(k.rows, S), len(k.rows) - 1); w = np.nonzero(k.rows[p] == S)[0]; p = p[w]; M[i, w], D[i, w], J[i, w] = k.v[p], half(k, k.v[p]), jitter(k.v, p)
            ok = np.isfinite(M); tell = ok & (chance(2 * D + 1e-8 * np.abs(M), J) < .3)
            for i in range(n - 1):
                I = np.nonzero(tell[i])[0]; smooth = len(I) < 12
                if smooth: I = np.nonzero(ok[i] & (M[i] != 0))[0]
                if len(I) < 12: continue
                w = np.arange(i + 1, n)
                if len(I) > 72 and len(w) > 8: few = I[np.linspace(0, len(I) - 1, 48).astype(int)]; w = w[np.max([k / np.maximum(N, 1) for k, N in votes(M[i, few], M[w][:, few], D[i, few], D[w][:, few])], 0) > .25]          # a quick look first
                if not len(w): continue
                for how, (k, N) in zip('x+1', votes(M[i, I], M[w][:, I], D[i, I], D[w][:, I])): L += [(k[j] / N[j], how + '~' * smooth, q[i], q[w[j]]) for j in np.nonzero((k >= 10) & (k >= (.6 if smooth else .3) * N) & (N >= .7 * len(I)))[0]]
        P = {}; tests = np.log10(max(10., len(g) ** 2.))
        for down, share, how, a, b in sorted(((doubt(a, b)[0] + 2 * how.endswith('~'), -share, how, a, b) for share, how, a, b in L if frozenset((id(a), id(b))) not in seen), key=lambda t: t[:2])[:800]: P.setdefault((id(a), id(b)), (a, b, []))[2].append(how)
        H = [h for a, b, hows in P.values() for h in [match(a, b, hows, tests)] if h]
        for h in H: seen.add(frozenset((id(h['a']), id(h['b']))))
        if H: out += tell_pairs(H, g)
    return out
def match(a, b, hows, tests):
    """The best relation of two columns that votes() found worth a look, or None. hows: 'x' one factor, '+' one constant, '1' whole numbers."""
    r = a.rows if np.array_equal(a.rows, b.rows) else np.intersect1d(a.rows, b.rows); i, j = np.searchsorted(a.rows, r), np.searchsorted(b.rows, r); x, y = a.v[i], b.v[j]; hx, hy = half(a, x), half(b, y); every = np.arange(len(r)); best = None
    if '1' in hows:                                                                    # whole steps between numbers that are not whole. Counts plus one smooth background would also do that
        d = y - x; ok = hx + hy < .01; w = ok & (np.abs(d - np.round(d)) <= hx + hy + 1e-9 * np.abs(x)); s = np.round(d[w]).astype(np.int64); u, n = np.unique(s, return_counts=True); same = lambda v: float(((np.unique(np.round(v[ok] % 1, 5), return_counts=True)[1] / max(ok.sum(), 1)) ** 2).sum())
        if len(s) >= 12 and w.sum() >= .7 * len(r) and len(u) > 1 and n.max() < .97 * len(s) and len(s) - n.max() >= 5 and n.max() >= .15 * len(s) and (np.abs((z := np.diff(x, 4)) - np.round(z)) < .05).mean() < .5 and np.gcd.reduce(u - u[n.argmax()]) == 1 and np.ptp(u) < 1000: p = max(1e-6, same(x), same(y)); ev = -float(binom.logsf(w.sum() - 1, ok.sum(), p)) / LG - tests if p < .3 else 0; best = dict(how='1', m=w, ev=ev, f=1., c=float(u[n.argmax()]), most=int(n.max()), k=int(w.sum()), n=int(ok.sum()), steps=u, use=ok) if ev > 12 else None
    down, why = doubt(a, b)
    if best is None:
        smooth = all(q.endswith('~') for q in hows); jx = None if smooth else jitter(a.v)[i]; best = max((h for h in (follow(x, y, hx, hy, jx, w, every, least=max(a.fine[2], b.fine[2]) if not smooth else 0.) for w in ('+', 'x') if any(w == q[0] for q in hows)) if h), key=lambda h: h['ev'], default=None)
        if best is None: return None
        best['ev'] -= tests; m = best['m']; f = best['f']
        if best['ev'] < 6 or (abs(f - 1) < 1.5e-4 if best['how'] == 'x' else abs(best['c']) <= 3 * np.median(hx + hy)) or len(np.unique(x[m])) < 10 or m.sum() < (.6 if smooth else .3) * len(m): return None
        if best['ev'] < 12 or best['k'] < .55 * best['n'] and best['ev'] < 40 or m.sum() < .45 * len(m): down = max(down, 1)
        if smooth or turns(x[m & best['use']]) <= .35: down, why = 2, why or '这一段很光滑，可能是用公式算的。'
        if best['how'] == 'x' and (not .2 < f < 5 or min(min(abs(abs(f) * np.sqrt(k) - 1), abs(abs(f) / np.sqrt(k) - 1)) for k in range(2, 61)) < 2e-5): down, why = 2, why or '这个系数常见于换算单位，或者由标准差算标准误。'
    m = best['m']; bad = np.nonzero(~m)[0]; whole = len(bad) <= .02 * len(m) or bad.max() < min(10, .15 * len(m)); second = None
    if whole and best['how'] != '1' and (converted(a, b, best['f'], best['c'], best['how']) or best['how'] == 'x' and a.name != b.name and not alike(a, b)): down, why = 2, why or '可能是归一化，或者换了单位。'
    if best['how'] != '1' and len(bad) > 7:                                            # the other rows follow another factor or constant: every peak its own factor, or every group of rows compared with its own control
        with np.errstate(all='ignore'): q = (y / x if best['how'] == 'x' else y - x)[bad]; q = np.sort(q[np.isfinite(q)])
        if len(q) > 7: loose = float(np.median(((hy + abs(best['f']) * hx) / np.maximum(np.abs(x), 1e-300))[bad])) if best['how'] == 'x' else 0.; near = lambda v: np.abs(q - v) <= (2e-5 * abs(v) + 2 * loose if best['how'] == 'x' else 4 * np.median(hx + hy)); v = max((q[int(t * (len(q) - 1))] for t in (.3, .5, .7)), key=lambda v: near(v).sum()); second = (float(v), int(near(v).sum())) if near(v).sum() > max(7, .4 * len(q), .1 * len(m)) else None
        if second: down, why = max(down, best['how'] == '+'), why or '也可能是每组数各自减了、或除以了自己的对照。'
    return dict(best, a=a, b=b, rows=r, whole=whole, head=int(bad.max()) + 1 if whole and len(bad) else 0, down=down, why=why, second=second)
def tell_pairs(H, g):
    out = []; T = defaultdict(list)
    for h in H: T[(h['how'], h['whole'])].append(h)
    tied = len(H) >= len({id(k) for h in H for k in (h['a'], h['b'])}) > .75 * len(g)           # nearly every column follows from every other one: a model, or a table of results
    for (how, whole), L in T.items():
        L.sort(key=lambda h: (h['down'], -h['k'], -h['ev'])); h = L[0]; n = defaultdict(int); down, why = h['down'], h['why']
        for q in L: n[id(q['a'])] += 1; n[id(q['b'])] += 1
        if (how == 'x' or whole) and len(L) > 2 and max(n.values()) == 1 and (len(n) > .6 * len(g) or how == 'x' and np.ptp([q['f'] for q in L]) < 1e-4 * abs(L[0]['f'])): down, why = 2, '每一列都刚好和另一列配成一对，可能是同一组数用两种单位各写了一遍。'
        if tied: down, why = max(down, 1), why or '几乎所有列都互相成比例，更像是仿真或算出来的数据。'
        if how == 'x' and any(abs(h['f'] / e - 1) < 1e-5 for e in EASY): down, why = max(down, 1), why or '这个系数常见于换算单位，或者由标准差算标准误。'
        a, b, m, f, c = h['a'], h['b'], h['m'], number(h['f']), number(abs(h['c'])); cls = sorted({k.c for q in L for k in (q['a'], q['b'])}); la, lb = letter(a.c) + '列', letter(b.c) + '列'; sg = '−' if h['c'] < 0 else '+'; k = int(m.sum())
        left = '误差都在十万分之五以内' if h.get('near') else '误差只剩四舍五入'
        many = f'这张表里这样的一共 {len(L)} 对，涉及 {"、".join(map(letter, cls[:30]))}{" 等" if len(cls) > 30 else ""} 这 {len(cls)} 列。' if len(L) > 1 else ''; bad = f'不符的在{spans(h["rows"], ~m)}。'
        if how == '1': title = '两列的小数部分一样，只差整数'; eq = f'{lb}和{la}'; u = [int(q) for q in h['steps'] if q != h['c']]; text = f'{len(m)} 行里有 {k} 行，两列相减正好是整数：{h["most"]} 行{"相等" if h["c"] == 0 else f"都差 {c}"}，其余差 {"、".join(str(abs(q)) for q in u[:8])}{" 等" if len(u) > 8 else ""}。{pair(a, b)}数本身带小数，分开测的两组不会这样，像是整体加减以后，又把个别点改了整数。'
        elif whole: title = '一列等于另一列乘系数' if how == 'x' else '一列等于另一列加常数'; eq = f'{lb} = {f} × {la}' if how == 'x' else f'{lb} = {la} {sg} {c}'; text = (f'除了开头几行（多半是列头的参数），{k} 个数全部符合' if h['head'] else f'{len(m)} 个数里有 {k} 个符合') + f'，{left}。{pair(a, b)}如果是换算单位、归一化或除以面积，就是正常的。'
        elif h['second']: v, t = h['second']; v = number(v if how == 'x' else abs(v)); title = f'两条曲线一段一段各差一个{"系数" if how == "x" else "常数"}'; eq = f'{lb} = {f} × {la}（大部分行）' if how == 'x' else f'{lb} = {la} {sg} {c}（大部分行）'; text = f'{len(m)} 行里有 {k} 行正好{f"是 {f} 倍" if how == "x" else f"差 {c}"}，另外 {t} 行正好{f"是 {v} 倍" if how == "x" else f"差 {v}"}，{left}。{bad}{pair(a, b)}像是把同一条曲线切成几段，每段各{"乘了一个系数" if how == "x" else "加减了一个数"}。'
        else: title = f'两条曲线大部分只差一个{"系数" if how == "x" else "常数"}，只有几处不同'; eq = f'{lb} = {f} × {la}（大部分行）' if how == 'x' else f'{lb} = {la} {sg} {c}（大部分行）'; text = f'{len(m)} 行里有 {k} 行正好{f"是 {f} 倍" if how == "x" else f"差 {c}"}，{left}。{bad}{pair(a, b)}分开测的两条曲线不会这样，像是拿同一条曲线{"乘了系数" if how == "x" else "加减了一个数"}，再改了几处。'
        out.append(finding('乘系数', LV[min(down, 2)], title, a, eq, text + why + many, [series(a, 0, len(a.v)), series(b, 0, len(b.v))], k, 'twin', factor=short(h['f']), constant=short(h['c'])))
    return out
def stacked(all_, k, p, z, m):
    """Another column repeats itself over the same two stretches: several groups written under each other, and one of them may be worked out from the other."""
    for q in all_:
        if q is not k and len(q.v) >= max(p, z) + m and len(q.v) == len(k.v) and np.array_equal(q.v[p:p + m], q.v[z:z + m]) and len(np.unique(q.v[p:p + m])) > 5: return True
    return False
def pasted(cols, seen, K=12, most=20_000_000):
    """A stretch used again somewhere else in the sheet, multiplied or shifted. The order of size of K neighbours stays the same then, whatever the factor (> 0) and the constant."""
    out = []; W = np.random.default_rng(7).integers(1, 2**63, K, dtype=np.uint64) | np.uint64(1)
    for g in sorted(by_sheet(cols, 24, 600000).values(), key=lambda g: sum(len(k.v) for k in g)):
        most -= sum(len(k.v) for k in g)
        if most < 0: g = [k for k in g if len(k.v) <= 20000][:200]
        H, I, A = [], [], []
        for i, k in enumerate(g):
            v = k.v; s = np.sign(np.diff(v)); t = np.r_[0, np.cumsum(s[1:] * s[:-1] < 0)]; p = np.nonzero(t[K - 2:] - t[:len(t) - K + 2] >= 5)[0]                    # five turns or more: noise, not a slope
            if not len(p): continue
            w = np.lib.stride_tricks.sliding_window_view(v, K)[p]; o = np.argsort(w, 1); c = (np.diff(np.take_along_axis(w, o, 1), axis=1) > 0).all(1); H.append(((o[c].astype(np.uint64) + np.uint64(1)) * W).sum(1, dtype=np.uint64)); I.append(np.full(c.sum(), i)); A.append(p[c])
        if not H: continue
        H, I, A = map(np.concatenate, (H, I, A)); o = np.argsort(H, kind='stable'); H, I, A = H[o], I[o], A[o]; st = np.nonzero(np.r_[True, H[1:] != H[:-1]])[0]; ln = np.diff(np.r_[st, len(H)]); R = defaultdict(list); tests = 2 * np.log10(max(10., float(len(H))))
        for s, n in zip(st[(ln > 1) & (ln < 400)].tolist(), ln[(ln > 1) & (ln < 400)].tolist()):
            for x in range(s, s + n):
                for y in range(x + 1, s + n if n < 6 else min(x + 2, s + n)):          # used many times over: each with the next one
                    if I[x] != I[y] or abs(A[y] - A[x]) >= K: R[(int(I[x]), int(I[y]), int(A[y] - A[x]))].append(int(A[x]))
        L = []
        for (i, j, lag), at in sorted(((q, r) for q, r in R.items() if len(r) > 3), key=lambda t: -len(t[1]))[:200]:
            a, b = g[i], g[j]
            if i != j and lag == 0 and frozenset((id(a), id(b))) in seen: continue          # said row by row already
            i0 = max(0, -lag); n = min(len(a.v) - i0, len(b.v) - i0 - lag); x, y = a.v[i0:i0 + n], b.v[i0 + lag:i0 + lag + n]; at = np.unique(np.concatenate([np.arange(p, p + K) for p in at])) - i0; at = at[(at >= 0) & (at < n)]
            if len(at) < K or np.array_equal(x[at], y[at]): continue
            t = at[:400]; X, Y, hX, hY = x[t], y[t], half(a, x[t]), half(b, y[t]); F, C = np.polyfit(X, Y, 1)
            with np.errstate(all='ignore'): ways = [how for how, f, c in (('+', 1., np.median(Y - X)), ('x', np.nanmedian(Y / X), 0.), ('x+', F, C)) if (np.abs(Y - f * X - c) <= 1.5 * (hY + abs(f) * hX) + 2e-7 * np.abs(Y)).mean() > .6]
            if not ways: continue
            lo, hi = max(0, at[0] - 3000), at[-1] + 3000; x, y = x[lo:hi], y[lo:hi]; at = at - lo; hx, hy, jx = half(a, x), half(b, y), jitter(x); best = None
            for how in ways:
                h = follow(x, y, hx, hy, jx, how, at, (1e-7,), max(a.fine[2], b.fine[2]))
                if h is None or h['m'][at].mean() < .8: continue
                e = np.r_[0, h['m'].astype(int), 0]; d = np.diff(e); s, t = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]; z = int((t - s).argmax()); s, t = int(s[z]), int(t[z]); u = h['use'][s:t]; ev = float(-np.log10(np.maximum(h['p'][s:t][u], 1e-4)).sum()) - tests - 2 * (how == 'x+')
                best = dict(h, ev=ev, s=s, t=t, run=t - s, tot=int((np.nonzero(d == -1)[0] - np.nonzero(d == 1)[0])[np.nonzero(d == -1)[0] - np.nonzero(d == 1)[0] >= 8].sum())); break
            if best is None or best['run'] < 15 or best['ev'] < 15 or abs(best['f'] - 1) < 1.5e-4 and abs(best['c']) <= 3 * np.median(hx + hy): continue
            s, t = best['s'], best['t']; cover = best['run'] / min(len(a.v), len(b.v))
            edge = lambda k, p: p <= 0 or p >= len(k.v) or k.rows[p] - k.rows[p - 1] > 1; p = i0 + lo + s; r = best['run']; block = edge(a, p) and edge(a, p + r) and edge(b, p + lag) and edge(b, p + lag + r)          # a whole table under another one: often the same numbers worked on
            down, why = doubt(a, b); f = best['f']
            if best['run'] < 20 or best['ev'] < 40 or cover >= .97 and best['how'] == '+': down = max(down, 1)
            if best['how'] == 'x+': down = max(down, 1 if alike(a, b) else 2)
            if best['how'] != '+' and not .2 < f < 5: down, why = 2, why or '这个系数常见于换算单位，或者由标准差算标准误。'
            if cover > .9 and converted(a, b, f, best['c'], best['how']): down, why = 2, why or '可能是归一化，或者换了单位。'
            if block: down, why = max(down, 1 if best['how'] == '+' else 2), why or '两块数据上下接在一起，可能一块是由另一块算出来的。'
            if turns(x[s:t]) <= .35: down, why = 2, why or '这一段很光滑，可能是用公式算的。'
            L.append(dict(best, a=a, b=b, p=i0 + lo + s, q=i0 + lo + s + lag, lag=lag, down=down, why=why))
        lags = [abs(h['lag']) for h in L if h['a'] is not h['b'] and h['how'] == '+' and h['lag']]; many = {x for x in set(lags) if sum(abs(x - y) < 9 for y in lags) > 3}
        for h in L:
            if h['a'] is not h['b'] and abs(h['lag']) in many: h['down'], h['why'] = 2, h['why'] or '错开的行数都一样，可能是把一条长记录切成了前后有重叠的几段。'
        if L: out += tell_pasted(L, [k for k in cols if (k.file, k.sheet) == (g[0].file, g[0].sheet)])
    return out
def tell_pasted(L, all_):
    out = []
    for own in (True, False):
        q = sorted((h for h in L if (h['a'] is h['b']) == own), key=lambda h: (h['down'], h['how'] == 'x+', -h['run']))
        if not q: continue
        h = next((h for h in q[:20] if not own or not stacked(all_, h['a'], h['p'], h['q'], h['run'])), None) or dict(q[0], down=max(q[0]['down'], 1), why=q[0]['why'] or '两块数据上下接在一起，可能一块是由另一块算出来的。'); a, b, m, p, z = h['a'], h['b'], h['run'], h['p'], h['q']; f, c = number(h['f']), number(abs(h['c'])); sg = '减' if h['c'] < 0 else '加'; what = dict(zip(('+', 'x', 'x+'), (f'{sg}了 {c}', f'乘了 {f}', f'乘了 {f} 再{sg} {c}')))[h['how']]; kind = {'+': '加减了一个数', 'x': '乘了系数', 'x+': '乘了系数再加减'}[h['how']]
        title = f'同一条曲线里，一段{kind}又用了一次' if own else f'两列里有一段相同，只是{kind}'; more = f'这张表里这样的还有 {len(q) - 1} 处。' if len(q) > 1 else ''; around = lambda k, p: series(k, max(0, p - 30), min(len(k.v), p + m + 30)); lo, hi = min(p, z), max(p, z) + m
        out.append(finding('乘系数', LV[min(h['down'], 2)], title, a, f'{where(a, p, p + m)} → {where(b, z, z + m)}', f'连续 {m} 个数整体{what}，就是另一段，误差只剩四舍五入' + (f'；两列合计有 {h["tot"]} 个数是这样' if not own and h['tot'] > m else '') + f'。{"" if own else pair(a, b)}真实测量里的抖动不会这样重复。{h["why"]}{more}', [series(a, max(0, lo - 30), min(len(a.v), hi + 30))] if own else [around(a, p), around(b, z)], m, 'marks' if own else 'twin', factor=short(h['f']), constant=short(h['c']), **(dict(marks=[[int(a.rows[t]), int(a.rows[t + m - 1])] for t in (p, z)]) if own else {})))
    return out

# ---------------------------------------------------------------- small tables: a row or a column that is another one times a round factor
def multiples(cols, W=4):
    out = []; G = defaultdict(list)
    for k in cols:
        if k.kind == 'table' and len(k.v) <= 400: G[(k.file, k.sheet)].append(k)
    for g in G.values():
        g = g[:200]
        if len(g) < 2: continue
        rows = np.unique(np.concatenate([k.rows for k in g]))
        if len(rows) > 400: continue
        c = np.array([k.c for k in g]); M = np.full((len(rows), c.max() - c.min() + 1), np.nan)
        if M.shape[1] > 400: continue
        for k in g: M[np.searchsorted(rows, k.rows), k.c - c.min()] = k.v
        for ori, A in (('行', M), ('列', M.T)):
            if A.shape[1] < W: continue
            w = np.lib.stride_tricks.sliding_window_view(A, W, 1); r, s = np.nonzero(np.isfinite(w).all(2) & (w != 0).all(2)); w = w[r, s]
            if len(w) < 2: continue
            z = np.round(w[:, 1:] / w[:, :1], 6); q = np.sort(np.c_[np.ones(len(z)), z], 1); step = np.diff(w, axis=1); ok = (np.diff(q, axis=1) > 0).all(1) & ~((step > 0).all(1) | (step < 0).all(1)); r, s, w, z = r[ok], s[ok], w[ok], z[ok]
            if len(w) < 2: continue
            _, inv, n = np.unique(np.c_[s, z], axis=0, return_inverse=True, return_counts=True); inv = inv.ravel(); P = defaultdict(set)
            for v in np.nonzero((n > 1) & (n <= 40))[0]:
                e = np.nonzero(inv == v)[0]
                for x in range(len(e)):
                    for y in range(x + 1, len(e)):
                        f = w[e[y]] / w[e[x]]; k = float(f.mean())
                        if np.ptp(f) <= 1e-5 * abs(k): P[(int(r[e[x]]), int(r[e[y]]), float('%.6g' % k))].update(range(s[e[x]], s[e[x]] + W))
            F = []
            for i, j, f in P:
                if not neat(f) or not .05 < abs(f) < 20 or abs(abs(f) - 1) < 1e-6 or abs(f) != round(abs(f), 3): continue
                with np.errstate(all='ignore'): t = np.nonzero(np.abs(A[j] / A[i] / f - 1) < 1e-5)[0]
                if len(t) >= .5 * (np.isfinite(A[i]) & np.isfinite(A[j])).sum() and len(np.unique(A[i, t])) > .5 * len(t): F.append((len(t), i, j, f, t))
            odd = [q for q in F if round_factor(q[3])]; kinds = {q[3] for q in odd if abs(q[3] - round(q[3], 2)) < 1e-6}
            if len(odd) > 2 and len(kinds) > 1: F = odd; lev, why = '强', ''
            elif not F or max(q[0] for q in F) < 6 and len(F) < 2: continue
            else: F = odd or F; lev = '中' if len({q[3] for q in F}) > 1 and odd else '弱'; why = '只有一种系数，可能是稀释倍数或换算单位。' if len({q[3] for q in F}) == 1 else '这些系数常见于换算单位或稀释。' if not odd else ''
            head = [k for k in g if k.c - c.min() in F[0][4]] if ori == '行' else [k for k in g if k.c - c.min() in F[0][1:3]]
            if any(doubt(k, k)[0] > 1 for k in head): lev, why = '弱', doubt(next(k for k in head if doubt(k, k)[0] > 1), next(k for k in head if doubt(k, k)[0] > 1))[1]
            F.sort(key=lambda t: (-t[0], t[1], t[2])); n, i, j, f, t = F[0]; fs = sorted({q[3] for q in F}); name = (lambda i: f'第 {int(rows[i])} 行') if ori == '行' else lambda i: f'{letter(i + c.min())}列'; k = g[0]; x, y = A[i, t], A[j, t]
            more = f'这张表里这样的还有 {len(F) - 1} 对，系数有 {"、".join(f"{q:g}" for q in fs[:8])}{" 等" if len(fs) > 8 else ""}。' if len(F) > 1 else ''
            out.append(finding('乘系数', lev, f'小表里一{ori}正好是另一{ori}乘一个整齐的系数', k, f'{name(j)} = {f:g} × {name(i)}', f'{n} 个数全部符合，一位不差（{"，".join(f"{p:.6g} 对 {q:.6g}" for p, q in zip(x[:4], y[:4]))}…）。{more}分开测的几个样品不会按同一个系数变化。如果本来就是按公式换算的，就是正常的。{why}', [dict(name=name(i), x=list(range(1, n + 1)), y=[short(q) for q in x]), dict(name=name(j), x=list(range(1, n + 1)), y=[short(q) for q in y])], n * len(F), 'twin', factor=f))
    return out
EASY = {.05, .1, .15, .2, .25, .3, .4, .5, .6, .75, .8, 1., 1.2, 1.25, 1.5, 1.6, 2., 2.4, 2.5, 3., 4., 5., 6., 7., 8., 9., 10., 12., 15., 20., 24., 25., 30., 50., 60.}
def round_factor(f):
    """0.95, 1.08, 1.005: a factor somebody typed; not a half, a double or a change of unit"""
    m = f / 10. ** np.floor(np.log10(abs(f))); return bool(f > 0 and neat(f) and abs(f - round(f, 3)) < 1e-6 and .2 < f < 5 and not any(abs(f / e - 1) < 1e-6 or abs(m / e - 1) < 1e-6 for e in EASY))

# ---------------------------------------------------------------- same numbers, other order
def reordered(cols):
    by = defaultdict(list); out = []
    for k in cols:
        if 25 <= len(k.v) <= 20000 and k.kind == 'table' and not axis_col(k) and not is_axis(k.v) and np.median(digits(k.v[::max(1, len(k.v) // 60)])) >= 4: by[(k.file, k.sheet)].append((k, set(k.v.tolist())))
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
                    if any(axis_col(g[c]) or SPREAD.search(g[c].name) or PEAKS.search(g[c].name) for c in C): continue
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
            if axis_col(k): continue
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
        if k.kind != 'table' or not 8 <= len(k.v) <= 5000 or axis_col(k) or is_axis(k.v): continue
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
    cols = drop_repeats(cols); mark_data(cols)
    out = []; T = [k for k in cols if k.kind != 'curve']; C = [k for k in cols if k.kind == 'curve']
    for name, f in (('复制', lambda: (copies(T) + reordered(T) if 'copy' in on else []) + (curve_noise(C) if 'curve' in on else [])), ('乘系数', lambda: scaled(T, seen := set()) + lined(T, seen) + pasted(T, seen) + multiples(T) if 'scale' in on else []), ('手打痕迹', lambda: (replicates(T) if 'rep' in on else []) + (typed(T, tables) if 'typed' in on else [])), ('表格算术', lambda: table_math(tables) if 'table' in on else [])): step(name); out += f()
    out.sort(key=lambda h: ('强中弱'.index(h['level']), -h['n'])); C = defaultdict(list); R = []; most = dict(强=20, 中=10, 弱=6)
    for h in out:
        C[(h['title'], h['level'])].append(h)
        if len(C[(h['title'], h['level'])]) <= most[h['level']]: R.append(h)
    for (_, v), L in C.items():
        if len(L) > most[v]: q = L[most[v]:]; L[0]['detail'] += f'其他表格里同类的还有 {len(q)} 处，在：' + '；'.join(f'{h["sheet"] or h["file"][-40:]} {h["loc"][:60]}' for h in q[:40]) + ('；等' if len(q) > 40 else '')
    return R
