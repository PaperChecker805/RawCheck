"""Compare measured-looking numbers with seeded random streams.
find(series) -> hits. series: [(key, values)]. Two libraries: deep (about 140 habitual seeds, long stretches, also every 2nd..10th number)
and wide (seeds 0-10000 of ten generators, first 600 numbers; MATLAB randn first 2000).
A window that fits is only reported if the numbers next to it continue in the same stream."""
import os, sys                                                         # import this module before numpy: the two settings below only work then
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
if sys.platform == 'win32' and 'numpy' not in sys.modules:
    import ctypes
    if ctypes.windll.kernel32.IsProcessorFeaturePresent(40): os.environ.setdefault('OPENBLAS_CORETYPE', 'Haswell')   # AVX2; older NumPy does not recognise new CPUs and runs 2.5 times slower
import re, threading, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np, streams as S
from scipy import stats
from scipy.linalg import solve_toeplitz
from scipy.special import betainc, betaln, gammaln
try:                                                                   # one BLAS thread per worker, also when numpy was imported earlier
    from threadpoolctl import threadpool_limits; threadpool_limits(1, 'blas')
except ImportError: pass
W = 24; Q = np.linalg.qr(np.vander(np.arange(W) / W, 3))[0].astype(np.float32); NT = min(8, max(2, (os.cpu_count() or 4) - 2))
HABIT = re.compile(r'seed (0|1|42|123|1234|2023|2024|2025)$|default$')

def unit(a):
    a = a - a.mean(-1, keepdims=True); s = np.sqrt((a * a).sum(-1, keepdims=True)); s[s < 1e-12] = np.inf; return (a / s).astype(np.float32)
def norm(a):
    a = a - a.mean(-1, keepdims=True); a = a - (a @ Q) @ Q.T; s = np.sqrt((a * a).sum(-1, keepdims=True)); s[s < 1e-12] = np.inf; return (a / s).astype(np.float32)
ONE = {w: np.full((w, 1), w ** -.5, np.float32) for w in (6, 8)}         # what unit() takes out of a window; norm() takes out Q
def windows(x, st=1, w=W): return np.lib.stride_tricks.sliding_window_view(x, (w - 1) * st + 1, axis=-1)[..., ::st]

class Library:
    def __init__(self, wide=True, tick=lambda f: None, parts=None):
        self.parts = []; self.more = {}                                # (kind, label, step, array); more: the libraries of find_hidden, made when needed
        for n, x in S.deep() if parts is None else ():
            self.parts.append(('d', n, 1, np.asarray(x, np.float32)))
            self.parts += [('d', n, st, np.asarray(x[:1500], np.float32)) for st in ((2, 3, 4, 5, 6, 8, 10) if HABIT.search(n) else (2, 3, 4) if ' seed ' in n and len(x) >= 1500 else ())]
        if parts is None: self.parts += [('d', n, 1, np.asarray(x, np.float32)) for n, x in S.late()]
        else: self.parts = [('d', n, st, np.asarray(x, np.float32)) for n, st, x in parts]; wide = False
        self.jobs = []; L = 60000; buf = []; c = 0
        for i, p in enumerate(self.parts):                             # group short streams, cut long ones
            m = len(p[3]) - (W - 1) * p[2]
            for a in range(0, max(m, 0), L):
                k = min(L, m - a); buf.append((i, a, k)); c += k
                if c >= L: self.jobs.append(('d', buf)); buf = []; c = 0
        if buf: self.jobs.append(('d', buf))
        self.size = sum(k for _, b in self.jobs for *_, k in b)
        if wide:
            self.wide = S.wide(tick=tick)
            for fam, A in self.wide.items():
                m = A.shape[1] - W + 1; h = max(1, L // m); self.size += m * len(A); self.jobs += [('w', fam, i, min(i + h, len(A))) for i in range(0, len(A), h)]
    def block(self, j, w, B, loc):
        """All windows of w numbers of one job, in the order that where() expects.
        Each has the length 1 once the columns of B are taken out of it. They are not taken out here: multiplied with something that is already free of them,
        the result is the same, and that saves most of the time. The memory of a thread (loc) is used again for the next job."""
        c = W - w                                                        # w <= W: keep the same number of starts per stream
        if j[0] == 'w': A = np.asarray(self.wide[j[1]][j[2]:j[3]]); L = [windows(A[:, :A.shape[1] - c], 1, w)]
        else: L = [windows(self.parts[i][3][a:a + k + (w - 1) * self.parts[i][2]], self.parts[i][2], w)[None] for i, a, k in j[1]]
        n = sum(V.shape[0] * V.shape[1] for V in L)
        if getattr(loc, 'z', None) is None or loc.z.size < n * w: loc.z = np.empty(n * w, np.float32)
        z = loc.z[:n * w].reshape(n, w); i = 0
        for V in L: k = V.shape[0] * V.shape[1]; np.copyto(z[i:i + k].reshape(V.shape), V); i += k
        q = z @ B; s = np.einsum('ij,ij->i', z, z); d = s - np.einsum('ij,ij->i', q, q); u = d < 1e-4 * s                 # so little left that the digits would not do
        if u.any(): e = z[u].astype(float); e -= e.mean(1, keepdims=True); g = B.astype(float); e -= (e @ g) @ g.T; t = np.sqrt((e * e).sum(1)); z[u] = e; d[u] = np.where(t < 1e-12, np.inf, t * t)
        z *= (1 / np.sqrt(d))[:, None]; return z
    def where(self, j, r):
        if j[0] == 'w': m = self.wide[j[1]].shape[1] - W + 1; return f'{j[1]} seed {j[2] + r // m + j[1].startswith("SAS")}', 1, int(r % m)
        for i, a, k in j[1]:
            if r < k: return self.parts[i][1], self.parts[i][2], int(a + r)
            r -= k

    def near(self, j, r, back, n):
        """n numbers of the stream, from `back` steps before window r of job j on. None if the table does not reach that far."""
        if j[0] == 'w': A = self.wide[j[1]]; m = A.shape[1] - W + 1; x, a, st = A[j[2] + r // m], int(r % m), 1
        else:
            for i, a, k in j[1]:
                if r < k: x, a, st = self.parts[i][3], a + r, self.parts[i][2]; break
                r -= k
        a -= back * st; return np.asarray(x[a:a + (n - 1) * st + 1:st], float) if a >= 0 and a + (n - 1) * st < len(x) else None

def one(key): return 0                                                 # whose column it is, when all belong to one paper
def _tries(keys, of):
    """How many comparisons each paper has. Several papers are searched together to save time, but each is judged as if it had been alone: the more tries, the likelier a fit by luck."""
    n = {}
    for k in keys: n[of(k)] = n.get(of(k), 0) + 1
    return n
CARD = [None]                                                          # the module card, when there is a graphics card to use
def _card(name, *a):
    """The answer of the graphics card, or None: then the processor does it."""
    if CARD[0] is None: return None
    try: return getattr(CARD[0], name)(*a)
    except Exception as e: CARD[0].failed(e); CARD[0] = None; return None
def _best(lib, Y, floor=.90, tick=lambda f: None):
    """For every column of Y (W numbers, normalised) the place in the library that is most alike: (similarity, (job, row), sign)."""
    x = _card('best', lib, Y, floor, tick)
    if x is not None: return x
    N = Y.shape[1]; best = np.zeros(N, np.float32); who = np.full((N, 2), -1); sgn = np.ones(N); C = [(c, np.ascontiguousarray(Y[:, c:c + 500])) for c in range(0, N, 500)]; loc = threading.local()
    def job(j):
        if not hasattr(loc, 'g'): loc.g = np.empty(1000 * 500, np.float32)   # reused: allocating this for every block makes the threads wait for each other
        Z = lib.block(lib.jobs[j], W, Q, loc); b = np.zeros(N, np.float32); a = np.zeros(N, np.int64); e = np.ones(N)
        for q in range(0, len(Z), 1000):                               # small blocks stay in cache
            z = Z[q:q + 1000]
            for c, y in C:
                G = np.matmul(z, y, out=loc.g[:len(z) * y.shape[1]].reshape(len(z), y.shape[1])); m = np.maximum(G.max(0), -G.min(0)); u = np.nonzero(m > np.maximum(b[c:c + 500], floor))[0]
                if len(u): g = G[:, u]; p = np.abs(g).argmax(0); b[c + u] = m[u]; a[c + u] = p + q; e[c + u] = np.sign(g[p, np.arange(len(u))])
        return j, b, a, e
    with ThreadPoolExecutor(NT) as ex:
        for q, (j, b, a, e) in enumerate(ex.map(job, range(len(lib.jobs)))): q % 20 or tick(q / len(lib.jobs)); u = b > best; best[u] = b[u]; who[u, 0] = j; who[u, 1] = a[u]; sgn[u] = e[u]
    return best, who, sgn
def _over(lib, w, Y, cut):
    """Every place where a column of w numbers is more alike than its own limit: [(job, row, column)]."""
    x = _card('over', lib, w, Y, cut)
    if x is not None: return x
    C = [(c, np.ascontiguousarray(Y[:, c:c + 500])) for c in range(0, Y.shape[1], 500)]; loc = threading.local(); low = float(cut.min())
    def job(j):
        if not hasattr(loc, 'g'): loc.g = np.empty(1000 * 500, np.float32)
        Z = lib.block(lib.jobs[j], w, ONE[w], loc); o = []
        for q in range(0, len(Z), 1000):
            z = Z[q:q + 1000]
            for c, y in C:
                G = np.matmul(z, y, out=loc.g[:len(z) * y.shape[1]].reshape(len(z), y.shape[1]))
                if max(G.max(), -G.min()) > low: x, u = np.nonzero(np.abs(G) > cut[c:c + 500]); o += zip([j] * len(x), (x + q).tolist(), (u + c).tolist())
        return o
    with ThreadPoolExecutor(NT) as ex: return [t for o in ex.map(job, range(len(lib.jobs))) for t in o]
NEAR = 300
def _gaps(lib, w, Y, K1, K2):
    """The same for columns of which only some rows count: [(job, window, column)]."""
    x = _card('gaps', lib, w, Y, K1, K2)
    if x is not None: return x
    C = [slice(c, c + 1000) for c in range(0, Y.shape[1], 1000)]; big = max(500, 200000 // min(1000, Y.shape[1])); loc = threading.local()
    def job(j):
        if not hasattr(loc, 'g'): loc.g = [np.empty(big * 1000, np.float32) for _ in range(3)]
        J = lib.jobs[j]; o = []; base = 0
        for A, st in [(np.asarray(lib.wide[J[1]][J[2]:J[3]])[:, :NEAR + w - 1], 1)] if J[0] == 'w' else [(lib.parts[i][3][a:a + n + (w - 1) * lib.parts[i][2]][None], lib.parts[i][2]) for i, a, n in J[1]]:
            Z = windows(A, st, w).reshape(-1, w)
            for q in range(0, len(Z), big):
                z = np.ascontiguousarray(Z[q:q + big]); zz = z * z
                for c in C:
                    y = Y[:, c]; r, a, d = (np.matmul(x, m[:, c], out=g[:len(z) * y.shape[1]].reshape(len(z), y.shape[1])) for x, m, g in zip((z, z, zz), (Y, K1, K2), loc.g)); r *= r; a *= a; r += a; r -= d          # r > cut, without a root: r^2 > cut^2 (sum of squares - sum^2 / k)
                    if r.max() > 0: x, u = np.nonzero(r > 0); o += [(j, base + q + int(p), c.start + int(k)) for p, k in zip(x, u)]
            base += len(Z)
        return o
    with ThreadPoolExecutor(NT) as ex: return sorted(t for o in ex.map(job, range(len(lib.jobs))) for t in o)

def pick(v, k=4):
    """Window starts worth testing: the first row (and the second, in short columns) and a few spread over the column."""
    n = len(v); out = []
    for s in sorted({0, *([1] if n < 2 * W else []), *np.linspace(0, n - W, min(k, 1 + n // W)).astype(int)}) if n >= W else []:
        w = v[s:s + W]
        if len(w) == W and np.isfinite(w).all() and len(np.unique(w)) >= 12 and np.abs(w).max() < 1e100:
            d = norm(w[None].astype(float))[0]
            if np.diff(d, 2).std() > 1.4 / W ** .5: out.append(int(s))   # noise gives about 2.4, a smooth curve far below 1: it cannot reach r = 0.9 with random numbers
    return out

w = 12; _q = np.linalg.qr(np.vander(np.arange(w) / w, 3))[0]
def _res(a):
    a = np.lib.stride_tricks.sliding_window_view(np.asarray(a, float), w); a = a - a.mean(1, keepdims=True); return a - (a @ _q) @ _q.T
def confirm(v, name, st, off, s0, sign):
    """Follow the stream away from the window that matched. Returns the stretch that fits and log10 of the probability of such a fit by chance."""
    n = len(v); x = np.asarray(S.get(name, max(0, off + n * st) + 1), float); i = off + np.arange(n) * st; rows = np.nonzero((i >= 0) & (i < len(x)))[0]
    if len(rows) < W: return None
    y, z = np.asarray(v, float)[rows], x[i[rows]]; A, B = _res(y), _res(z); ab, aa, bb = (A * B).sum(1) * sign, (A * A).sum(1), (B * B).sum(1); r = ab / np.sqrt(np.maximum(aa * bb, 1e-300))
    a = int(np.clip(s0 - rows[0], 0, len(y) - W)); lo, hi = a, a + W                       # rows lo..hi-1 fit; grow in steps of w while the next stretch also fits
    while lo - w >= 0 and r[lo - w] > .6: lo -= w
    while hi + w <= len(y) and r[hi] > .6: hi += w
    k = np.arange(lo, hi - w + 1, w)
    c = float(np.mean(r[k])); df = (w - 3) * len(k) - 1; lp = float(stats.t.logsf(c * np.sqrt(df / max(1 - c * c, 1e-12)), df) / np.log(10))
    while lo > 0 and r[lo - 1] > .8: lo -= 1
    while hi < len(y) and r[hi - w + 1] > .8: hi += 1
    b = float(ab[k].sum() / bb[k].sum()) * sign; d = float(np.mean(y[lo:hi] - b * z[lo:hi]))                              # size of the noise, after removing the local trend
    return int(hi - lo), int(rows[lo]), int(rows[hi - 1]), c, float(b), float(d), lp

def find(series, lib=None, k=4, floor=.90, log=print, tick=lambda f: None, of=one):
    T = time.time(); lib = lib or Library(); X, M = [], []
    for i, (_, v) in enumerate(series):
        for s in pick(v, k): X.append(v[s:s + W].astype(float)); M.append((i, s))
    if not X: return []
    X, same = np.unique(np.array(X), axis=0, return_inverse=True); same = same.ravel(); tried = len(same)            # copied columns are searched once, but all count as tries
    Y = np.ascontiguousarray(norm(X).T); N = Y.shape[1]; best, who, sgn = _best(lib, Y, floor, tick); mine = _tries((series[i][0] for i, _ in M), of)
    for n in np.nonzero(best > floor)[0]: best[n] = abs(float(norm(lib.near(lib.jobs[who[n, 0]], int(who[n, 1]), 0, W)[None])[0] @ Y[:, n]))      # with all digits
    best, who, sgn, N = best[same], who[same], sgn[same], tried; log(f'windows {N}, positions {lib.size:,}, {time.time() - T:.0f} s'); H = {}
    for n in np.nonzero(best > floor)[0]:
        i, s = M[n]; j, q = who[n]; name, st, p = lib.where(lib.jobs[j], int(q)); v = series[i][1]; c = confirm(v, name, st, p - s * st, s, sgn[n])
        if c is None: continue
        L, a, b, r, sl, ic, lp = c; chance = lp + np.log10(float(lib.size) * mine[of(series[i][0])] * 30)               # expected number of such fits by luck in this whole paper, log10
        if chance < -4 and (i not in H or chance < H[i]['chance']): H[i] = dict(key=series[i][0], stream=name, step=st, offset=p - s * st, rows=L, first=a, last=b, r=round(r, 5), window_r=round(float(best[n]), 5), slope=sl, intercept=ic, n=len(v), chance=round(chance, 1))
    log(f'checked {int((best > floor).sum())} candidates, {time.time() - T:.0f} s'); return sorted(H.values(), key=lambda h: h['chance'])

def logp(res, df):
    """log10 of the chance that unrelated numbers leave this share of the variance unexplained."""
    a = df / 2; x = max(float(res), 1e-30); p = betainc(a, .5, x) if x > 1e-9 else 0
    return float(np.log10(p)) if p > 1e-290 else float((a * np.log(x) - np.log(a) - betaln(a, .5)) / np.log(10))
SURE = -4                                                              # log10 of the chance below which a fit is reported
def _share(z, v):
    z = z - z.mean(); v = v - v.mean(); q = float((z * z).sum() * (v * v).sum()); return 1 - min(1., float((z * v).sum()) ** 2 / q) if q > 0 else 1.
def _limit(n, tries):
    """The largest unexplained share with which n rows can still be reported. tries: log10 of the number of comparisons. A little generous, because the tables have fewer digits."""
    a, b = -30., 0.
    for _ in range(40): m = (a + b) / 2; a, b = (m, b) if logp(10 ** m, n - 2) + tries < SURE + .5 else (a, m)
    return 10 ** b
def _hit(key, name, st, off, a, L, v, z, chance, how):
    b, c = np.polyfit(z, v, 1); return dict(key=key, stream=name, step=st, offset=off, rows=L, first=a, last=a + L - 1, r=round(float(np.corrcoef(z, v)[0, 1]), 7), slope=float(b), intercept=float(c), n=len(v), chance=round(chance, 1), how=how)

def find_short(series, lib, log=print, of=one):
    """Columns of 6-23 rows. The whole column has to equal constant + factor x stream, because so few numbers leave no room for noise."""
    T = time.time(); H = {}; A = []
    for i, (_, v) in enumerate(series):
        v = np.asarray(v, float); n = len(v)
        if 6 <= n < W and np.isfinite(v).all() and len(np.unique(v)) >= max(5, .6 * n) and np.std(np.diff(v)) > 1e-4 * np.ptp(v): A += [(i, s, 8 if n >= 8 else 6) for s in ({0, n - 8} if n >= 12 else {0})]
    for w, lim in ((8, .998), (6, .9999)):
        M = [(i, s) for i, s, q in A if q == w]
        if not M: continue
        U, same = np.unique(np.array([series[i][1][s:s + w] for i, s in M], float), axis=0, return_inverse=True); who = [[] for _ in U]; [who[u].append(m) for m, u in enumerate(same.ravel())]      # equal stretches are compared once
        own = [of(k) for k, _ in series]; mine = _tries((series[i][0] for i, _ in M), of); tens = {o: np.log10(lib.size * c) for o, c in mine.items()}; may = {t: _limit(t[0], tens[t[1]]) for t in {(len(series[i][1]), own[i]) for i, _ in M}}
        cut = np.array([max(lim, (1 - may[w, own[i]]) ** .5 - 1e-5) if len(series[i][1]) == w else lim for i, _ in M]); cut = np.array([cut[m].min() for m in who], np.float32)      # a column no longer than the window is judged by the window itself
        C = [(j, x, m) for j, x, u in _over(lib, w, np.ascontiguousarray(unit(U).T), cut) for m in who[u]]
        for j, x, y in C:
            i, s = M[y]; v = np.asarray(series[i][1], float); n = len(v); ten = tens[own[i]]; z = lib.near(lib.jobs[j], x, s, n)
            if z is not None and _share(z, v) > may[n, own[i]]: continue                       # far cheaper than producing the stream again, and almost nothing gets past it
            name, st, p = lib.where(lib.jobs[j], x); off = p - s * st
            if off < 0: continue
            z = np.asarray(S.get(name, off + (n - 1) * st + 1), float)[off::st][:n]
            if len(z) < n: continue
            ch = logp(1 - min(1, np.corrcoef(z, v)[0, 1] ** 2), n - 2) + ten
            if ch < SURE and (i not in H or ch < H[i]['chance']): H[i] = _hit(series[i][0], name, st, off, 0, n, v, z, ch, 'short column')
    log(f'short columns {len({i for i, *_ in A})}, {time.time() - T:.0f} s'); return list(H.values())

def find_sorted(series, lib, log=print, of=one):
    """Order does not matter: compares the sorted column with every sorted block of the same length (first or second block of a seed).
    The number of possible orders, n!, is charged against the evidence."""
    T = time.time(); G = {}; H = {}
    for i, (_, v) in enumerate(series):
        v = np.asarray(v, float); d = np.diff(v); n = len(v)
        if not 12 <= n <= 300 or not np.isfinite(v).all() or len(np.unique(v)) < .6 * n: continue
        mono = (d >= 0).all() or (d <= 0).all()
        if mono and np.std(d) < .15 * abs(np.mean(d)) or not mono and n > 100: continue     # evenly spaced axis; long unsorted columns are the job of find()
        G.setdefault(n, []).append(i)
    ns = sum(len(A) for A in lib.wide.values()) * 2; own = [of(k) for k, _ in series]; mine = _tries((series[i][0] for I in G.values() for i in I), of); N = sum(mine.values()); may = {t: _limit(t[0], gammaln(t[0] + 1) / np.log(10) + np.log10(ns * mine[t[1]])) for t in {(n, own[i]) for n, I in G.items() for i in I}}
    def job(a):
        n, fam, o = a; A = np.asarray(lib.wide[fam][:, o:o + n]); I = G[n]
        if A.shape[1] < n: return []
        Y = np.array([np.sort(series[i][1]) for i in I], float); Z = unit(np.sort(A, 1)); r = Z @ np.concatenate([unit(Y), unit(-Y[:, ::-1])]).T; x, y = np.nonzero(r > np.array([max(.9985, (1 - may[n, own[i]]) ** .5 - 5e-5) for i in I] * 2)); return [(n, fam, o, int(k), I[q % len(I)], q >= len(I)) for k, q in zip(x, y.tolist())]
    with ThreadPoolExecutor(NT) as ex: C = [c for o in ex.map(job, [(n, f, o) for n in G for f in lib.wide for o in (0, n)]) for c in o]
    for n, fam, o, k, i, neg in C:
        v = np.sort(np.asarray(series[i][1], float))
        if _share(np.sort(np.asarray(lib.wide[fam][k, o:o + n], float))[::-1 if neg else 1], v) > may[n, own[i]]: continue
        name = f'{fam} seed {k + fam.startswith("SAS")}'; z = np.sort(np.asarray(S.get(name, o + n), float)[o:]); z = z[::-1] if neg else z
        ch = logp(1 - min(1, np.corrcoef(z, v)[0, 1] ** 2), n - 2) + gammaln(n + 1) / np.log(10) + np.log10(ns * mine[own[i]])
        if ch < SURE and (i not in H or ch < H[i]['chance']): H[i] = _hit(series[i][0], name, 1, o, 0, n, v, z, ch, 'sorted')
    log(f'order-free columns {N}, lengths {len(G)}, {time.time() - T:.0f} s'); return list(H.values())

# ---------------------------------------------------------------- random numbers that were worked on before they were plotted
BACK = (.4, .6, .8, .9, .96, 1.); MEAN = (3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 15, 20, 25); SAME = 2 / 3      # SAME: a moving average leaves fewer independent numbers, so its evidence counts less
def undone(h, get):
    """The numbers that were really compared in a hit. get(key) -> column."""
    v = np.asarray(get(h['key']), float); w = h.get('how')
    return v[1:] - h['c'] * v[:-1] if w == 'back' else np.diff(v) if w == 'mean' else v - np.asarray(get(h['other']), float) if w == 'pair' else v
def alike(y, z):
    """Similarity of two stretches, each 12 rows without their own trend, as in confirm()."""
    if len(y) < W: return float(np.corrcoef(y, z)[0, 1])
    A, B = _res(y)[::w], _res(z)[::w]; return float(np.mean((A * B).sum(1) / np.sqrt(np.maximum((A * A).sum(1) * (B * B).sum(1), 1e-300))))
def others(h, y, n=10):
    """The same comparison with the next n seeds: how alike are they? Returns [(seed, similarity, numbers)], or [] when there is no seed or the order was ignored."""
    b = S.base(h['stream']); fam, _, s = b.rpartition(' seed '); m = h.get('at', slice(None))
    if not fam or h.get('how') == 'sorted': return []
    if h.get('how') == 'filter': t, f, _, g = refit(h, y); d = np.asarray(y, float)[:len(t)] - t; return [(q, abs(float(np.corrcoef(d, w)[0, 1])), w) for q in range(int(s) + 1, int(s) + 1 + n) for w in [smooth(f'{fam} seed {q}{h["stream"][len(b):]}', h['offset'], len(t), g)]]
    a, st = h['offset'] + h['first'] * h['step'], h['step']; out = []
    for q in range(int(s) + 1, int(s) + 1 + n):
        z = np.asarray(S.get(f'{fam} seed {q}{h["stream"][len(b):]}', a + len(y) * st), float)[a::st][:len(y)]
        if len(z) == len(y) and z.std() > 0: out.append((q, abs(alike(y[m], z[m])), z))
    return out
def _own(h, v):
    """The exact share c of the number before, from the rows that fit."""
    a, n, st = h['first'], h['rows'], h['step']; i = h['offset'] + a * st; z = np.asarray(S.get(h['stream'], i + n * st), float)[i::st][:n]; x, y = v[a + 1:a + n + 1], v[a:a + n]; r = lambda c: abs(alike(x - c * y, z)); c, d = .5, .5
    for _ in range(8): C = np.clip(np.linspace(c - d, c + d, 41 if d == .5 else 13), 0, 1); c = float(C[np.argmax([r(q) for q in C])]); d /= 12 if d == .5 else 4
    c = 1. if c > .98 and r(1.) > r(c) - 1e-3 else next((q for q in (round(c, 2), round(c, 3)) if r(q) > r(c) - 1e-6), c); return c
def _pairs(D, of, most=60):
    """D: {(paper, rows, repeats): pairs}. At most 60 kinds per paper, the fullest first; the same kind of several papers is done together. Returns [((rows, repeats), pairs)] and the number of kinds of each paper."""
    P = {}; [P.setdefault(o, []).append(((n, m), L)) for (o, n, m), L in D.items()]; U = {}
    for T in P.values(): [U.setdefault(q, []).extend(L) for q, L in sorted(T, key=lambda t: -len(t[1]))[:most]]
    return sorted(U.items(), key=lambda t: -len(t[1])), {o: len(T) for o, T in P.items()}
def find_hidden(series, lib, groups=(), log=print, tick=lambda f: None, of=one):
    """For columns in which nothing was found. Three things people do to random numbers before they plot them:
    back: each number is c times the one before plus a random number (exponential smoothing, AR(1), and with c = 1 a running sum). Take that away again and plain random numbers are left.
    mean: a moving average of k numbers. The step from one row to the next is then (x[t] - x[t-k]) / k.
    pair: repeats around one mean line. The mean is not smooth, or the noise adds up to zero, but the difference of two repeats is the difference of two stretches of one stream.
    Only seeds people use by habit: every form costs another round."""
    T = time.time(); V = dict(series); H = []; more = lib.more; long = [(i, v) for i, v in series if len(v) > W + 6]; mine = _tries((i for i, _ in long), of); sub = lambda k: of(k[0])
    if long:
        if 'back' not in more: B = S.plain(2000); more['back'] = Library(parts=[(n, 1, x) for n, x in B]); more['mean'] = Library(parts=[(f'{n} [lag {k}]', 1, x[k:800 + k] - x[:800]) for k in MEAN for n, x in B])
        best = {}
        for h in find([((i, c), v[1:] - c * v[:-1]) for i, v in long for c in BACK], more['back'], 3, log=log, of=sub):
            i, c = h['key']
            if i not in best or h['chance'] < best[i]['chance']: best[i] = dict(h, key=i, c=c, how='back')
        tick(.5)
        for h in best.values():
            h['c'] = _own(h, V[h['key']]); y = undone(h, V.get); q = confirm(y, h['stream'], h['step'], h['offset'], h['first'], np.sign(h['slope']) or 1)
            if q: h.update(rows=q[0], first=q[1], last=q[2], r=round(q[3], 5), slope=q[4], intercept=q[5], chance=round(min(h['chance'], q[6] + np.log10(float(more['back'].size) * mine[of(h['key'])] * len(BACK) * 90)), 1))
        H += best.values(); log(f'smoothed or summed {len(best)}, {time.time() - T:.0f} s')
        for h in find([(i, np.diff(v)) for i, v in long if i not in best], more['mean'], 3, log=log, of=of):
            k = int(h['stream'].rsplit(' ', 1)[1][:-1]); e = np.log10(float(more['mean'].size) * mine[of(h['key'])] * 90); c = (h['chance'] - e) * SAME + e
            if c < SURE: H.append(dict(h, chance=round(c, 1), how='mean', k=k))
        log(f'moving averages, {time.time() - T:.0f} s')
    tick(.8); done = {h['key'] for h in H}; D = {}
    for g in groups:
        for a, b in zip(g, g[1:]):
            if a in V and b in V and a not in done and b not in done and len(V[a]) == len(V[b]) >= 8 and len(V[a]) <= 1000: D.setdefault((of(a), len(V[a]), len(g)), []).append((a, b))
    D, kinds = _pairs(D, of)
    for (n, m), L in D:
        B = S.plain(2000); own = Library(parts=[(f'{q} [lag {n}]', 1, x[n:] - x[:-n]) for q, x in B] + [(f'{q} [lag 1]', m, np.diff(x)) for q, x in B if m > 1]); X = [(p, V[p[0]] - V[p[1]]) for p in L]; X = [(p, d) for p, d in X if len(np.unique(d)) > max(5, .6 * n)]
        for h in (find(X, own, 2, log=log, of=sub) if n >= W else find_short(X, own, log, sub)) if X else ():
            a, b = h['key']; h = dict(h, key=a, other=b, how='pair'); h['chance'] = round(h['chance'] + np.log10(kinds[of(a)]), 1); h['chance'] < SURE and H.append(h)
    log(f'pairs of repeats, {len(D)} lengths, {time.time() - T:.0f} s'); return H

# ---------------------------------------------------------------- numbers that were cut off at a limit, such as 0 and 100
def free(v):
    """Which values are not at a limit: the lowest or the highest value, if it comes twice or is 0, 1 or 100."""
    v = np.asarray(v, float); m = np.ones(len(v), bool)
    for e in (v.min(), v.max()):
        if (v == e).sum() > 1 or e in (0, 1, 100): m &= v != e
    return m
def beyond(v, m, z, b, c):
    """Share of the values at a limit that would have been at or beyond it without the cut."""
    lo, hi = v == v.min(), v == v.max(); p = b * z + c; s = abs(b) * .02; bad = (~m & lo & (p > v.min() + s) & (v.min() < v.max())) & ~hi | ~m & hi & ~lo & (p < v.max() - s); return 1 - bad.sum() / max(1, (~m).sum())
def find_cut(series, lib, groups=(), log=print, of=one):
    """Columns of which some values stand at a limit. Only the others are compared: they have to equal constant + factor x stream, and the numbers at the limit have to lie beyond it.
    groups: as in find_hidden. For repeats around one curve the difference of two columns is compared, without the rows in which one of them stands at a limit."""
    T = time.time(); V = {k: np.asarray(v, float) for k, v in series}; G = []; D = {}; H = {}
    def wanted(y, m): k = int(m.sum()); d = np.diff(y[m]); return 5 <= k < len(y) and len(np.unique(y[m])) >= max(5, .8 * k) and np.std(d) > 1e-3 * np.ptp(y[m]) and not (d >= 0).all() and not (d <= 0).all()
    for i, v in V.items():
        if len(v) >= 8 and np.isfinite(v).all():
            for s in sorted({0, max(0, len(v) - W)}) if len(v) <= 5000 else (0,):
                y = v[s:s + W]; m = free(y)
                if wanted(y, m): G.append((i, None, s, np.pad(y, (0, W - len(y))), np.pad(m, (0, W - len(m)))))          # shorter columns: the rows that are missing do not count, so one round does for all
    for g in groups:
        for a, b in zip(g, g[1:]):
            if a in V and b in V and 8 <= len(V[a]) == len(V[b]) <= W and np.isfinite(V[a]).all() and np.isfinite(V[b]).all():
                m = free(V[a]) & free(V[b]); y = V[a] - V[b]
                if wanted(y, m): D.setdefault((of(a), len(y), len(g)), []).append((a, b, 0, y, m))
    def look(L, w, lib, kinds=None):
        mine = _tries((t[0] for t in L), of); tries = {o: np.log10(float(lib.size) * n) + (np.log10(kinds[o]) if kinds else 0.) for o, n in mine.items()}; k = np.array([int(t[4].sum()) for t in L], np.float32); kind = [(int(q), of(t[0])) for q, t in zip(k, L)]; may = {t: _limit(t[0], tries[t[1]]) for t in set(kind)}; cut = np.maximum(.99, np.sqrt(1 - np.array([may[t] for t in kind])) - 2e-5).astype(np.float32); Y = np.zeros((w, len(L)), np.float32); K = np.zeros((w, len(L)), np.float32)
        for c, (*_, y, m) in enumerate(L): q = y[m] - y[m].mean(); Y[m, c] = q / np.sqrt((q * q).sum()); K[m, c] = 1
        K1 = K / np.sqrt(k); K2 = K * cut ** 2; K1 *= cut
        C = _gaps(lib, w, Y, K1, K2)
        for j, x, c in C:
            i, two, s, y, m = L[c]; tried = tries[of(i)]; J = lib.jobs[j]; at = min(NEAR, lib.wide[J[1]].shape[1] - w + 1) if J[0] == 'w' else 0; name, st, p = lib.where(J, x) if not at else (f'{J[1]} seed {J[2] + x // at + J[1].startswith("SAS")}', 1, x % at); z = np.asarray(S.get(name, p + (w - 1) * st + 1), float)[p::st][:w]
            if len(z) < w or np.ptp(z[m]) == 0: continue
            n = min(w, len(V[i]) - s); y, m, z = y[:n], m[:n], z[:n]; r = float(np.corrcoef(z[m], y[m])[0, 1]); ch = logp(1 - min(1, r * r), int(m.sum()) - 2) + tried; b, a = np.polyfit(z[m], y[m], 1)
            if ch < SURE and (two is not None or beyond(y, m, z, b, a) >= .8) and (i not in H or ch < H[i]['chance']): H[i] = dict(key=i, stream=name, step=st, offset=p - s * st, rows=n, first=s, last=s + n - 1, r=round(r, 7), slope=float(b), intercept=float(a), n=len(V[i]), chance=round(ch, 1), how='cut' if two is None else 'pair', at=[int(q) for q in np.nonzero(m)[0]], **({} if two is None else dict(other=two)))
    if G: look(G, W, lib)
    seen = {q for q, _ in S.plain(2000)}; own = {}                                      # streams outside the usual ones that a paper turned out to use: its other columns are compared with them too
    for h in H.values():
        if h['stream'] not in seen: own.setdefault(of(h['key']), set()).add(h['stream'])
    own = {o: [(q, np.asarray(S.get(q, 6000), float)) for q in sorted(Q_)] for o, Q_ in own.items()}
    for o, more in own.items():
        if L := [t for t in G if t[0] not in H and of(t[0]) == o]: look(L, W, Library(parts=[(q, 1, x) for q, x in more]))
    def lags(L, B): 
        L, kinds = _pairs(L, of)
        for (n, m), P in L: look(P, n, Library(parts=[(f'{q} [lag {n}]', 1, x[n:] - x[:-n]) for q, x in B] + [(f'{q} [lag 1]', m, np.diff(x)) for q, x in B if m > 1]), kinds)
    if D:
        lags({k: L for k, L in D.items() if k[0] not in own}, S.plain(2000))
        for o, more in own.items(): lags({k: L for k, L in D.items() if k[0] == o}, S.plain(2000) + more)
    log(f'columns with a limit {len(G)}, pairs {sum(map(len, D.values()))}, {time.time() - T:.0f} s'); return list(H.values())

# ---------------------------------------------------------------- random numbers that went through any smoothing or filter
def _fit(x, a, b):
    """log10 of the chance that b x 2 useless columns leave no more than the share x unexplained, with a x 2 degrees of freedom left"""
    x = min(1., max(float(x), 1e-30)); p = betainc(a, b, x) if x > 1e-9 else 0; return float(np.log10(p)) if p > 1e-290 else float((a * np.log(x) - np.log(a) - betaln(a, b)) / np.log(10))
def _band(y, unit_):
    """What is new in each number of a smoothed column, for a filter without delay and for one that only looks back; and the frequencies that are left (0 to 1).
    From the second differences, so the slow curve is gone. unit_: the step to which the numbers were rounded."""
    d = y[:-2] - 2 * y[1:-1] + y[2:]; n = len(d); p = min(30, n // 8); N = 2 ** int(np.ceil(np.log2(2 * n))); s = d.std()
    if s < 1e-300: return None
    d = d / s; f = np.fft.rfft(d, N); r = np.fft.irfft(f * f.conj(), N)[:p + 1] / n; r[0] *= 1 + 1e-9
    try: a = solve_toeplitz(r[:p], r[1:p + 1])
    except np.linalg.LinAlgError: return None
    v = r[0] - a @ r[1:]
    if not v > 0: return None
    A = np.fft.rfft(np.r_[1, -a], N) / np.sqrt(v); w = np.linspace(0, np.pi, N // 2 + 1); floor = (unit_ / s) ** 2 / 12 * (2 - 2 * np.cos(w)) ** 2; g = np.clip(1 - 2 * floor * np.abs(A) ** 2, 0, 1); t = np.ones(n); e = max(2, n // 20); h = .5 - .5 * np.cos(np.pi * (np.arange(e) + .5) / e); t[:e] = h; t[-e:] = h[::-1]
    D = np.fft.rfft(d * t, N) * g; calm = lambda e: np.clip(e, -3.5 * (q := 1.4826 * np.median(np.abs(e)) + 1e-300), 3.5 * q); return calm(np.fft.irfft(D * np.abs(A), N)[:n]), calm(np.fft.irfft(D * A, N)[:n]), g, t, N          # calm: a few peaks must not decide
def find_filtered(series, lib=None, log=print, tick=lambda f: None, top=12, of=one):
    """Noise that was smoothed in whatever way: a Gaussian, Savitzky-Golay or low-pass filter, a spline. Such a filter only weakens some frequencies.
    What it left is brought back to equal strength and compared with the same frequencies of the random numbers: at every place of the streams people use by habit, and at the start of all seeds."""
    T = time.time(); X = []; H = []; same = {}; wide = {k: a for k, a in getattr(lib, 'wide', {}).items() if a.shape[1] >= 600}
    for i, (_, v) in enumerate(series):
        v = np.asarray(v, float)[:6000]; n = len(v)
        if n < 80 or not np.isfinite(v).all() or len(np.unique(v)) < .2 * n or np.ptp(v) == 0: continue
        d = np.diff(v)
        if (d >= 0).all() or (d <= 0).all(): continue
        h = (of(series[i][0]), v[:80].tobytes(), n % 251); same.setdefault(h, []).append(i)
        if len(same[h]) > 1: continue
        u = np.unique(v); q = np.diff(u); q = q[q > 1e-12 * np.abs(v).max()]; q = float(np.percentile(q, 1)) if len(q) > 20 else float(q.min()) if len(q) else 0.; b = _band(v, q)
        if b is not None and (b[2] ** 2).mean() > .02: X.append((i, v, b))
    G = {}
    for x in X: G.setdefault(2 ** int(np.ceil(np.log2(len(x[1]) + 3000))), []).append(x)
    mine = _tries((series[x[0]][0] for x in X), of); tries = {o: np.log10(c * 2. * (len(S.PLAIN) * len(S.HIDE) * 4000 + sum(len(a) for a in wide.values()))) for o, c in mine.items()}; done = 0
    for N, L in G.items():
        B = S.plain(N); Z = np.stack([np.fft.rfft((x - x.mean()) / x.std(), N).astype(np.complex64) for _, x in B])
        def job(t):
            i, v, (e0, e1, g, tp, M) = t; n = len(e0); best = None; tried = tries[of(series[i][0])]
            for way, e in (('zero', e0), ('back', e1)):
                E = np.fft.rfft(e / np.sqrt((e * e).sum()), N).conj().astype(np.complex64); P = []
                far = _card('far', Z, E, N, n)
                if far is not None: P = [(float(c), j, int(k)) for j, (c, k) in enumerate(zip(*far))]
                else:
                  for a in range(0, len(Z), 64): c = np.abs(np.fft.irfft(Z[a:a + 64] * E, N, axis=1)[:, :N - n]); k = c.argmax(1); P += [(float(c[j, k[j]]), a + j, int(k[j])) for j in range(len(c))]
                P = [(c, B[b][0], o, B[b][1]) for c, b, o in sorted(P, reverse=True)[:top] if c > 4]; m = min(n, 600); u = (e[:m] / np.sqrt((e[:m] ** 2).sum())).astype(np.float32); u -= u.mean()
                for fam, a in wide.items():
                    c = _card('start_of', a, m, u); c = c if c is not None else np.abs(np.asarray(a[:, 1:m + 1] if a.shape[1] > m else np.pad(a[:, 1:m], ((0, 0), (0, 1)))) @ u); c = c / (a[:50, :600].std() + 1e-9); P += [(float(c[k]), f'{fam} seed {k}', 1, None) for k in np.argpartition(-c, 4)[:4] if c[k] > 4.4]
                df = max(4., .8 * n * float((g ** 2).mean() ** 2 / (g ** 4).mean()) - 4)
                for _, name, o, x in P:
                    z = (np.asarray(S.get(name, o + n), float) if x is None else x)[o:o + n]
                    if len(z) < n: continue
                    z = np.fft.irfft(np.fft.rfft((z - z.mean()) * tp, M) * g, M)[:n]; r = float(np.corrcoef(z, e)[0, 1]); ch = logp(1 - min(1, r * r), df) + tried
                    if df > 40 and way == 'zero':                      # a filter that turns some frequencies round does not show in one place: each number and its neighbours together
                        F = np.stack([np.r_[np.zeros(max(0, q)), z[max(0, -q):n - max(0, q)], np.zeros(max(0, -q))] for q in range(-10, 11)], 1); y = e - e.mean(); b_ = np.linalg.solve(F.T @ F + 1e-6 * n * np.eye(21), F.T @ y); u2 = float(((y - F @ b_) ** 2).sum() / (y @ y)); c2 = _fit(u2, (df - 22) / 2, 10.5) + tried
                        if c2 < ch - 2: ch, r = c2, float(np.sign(r) or 1) * max(0., 1 - u2) ** .5
                    if best is None or ch < best[0]: best = (ch, name, o, r, way)
            return i, best
        with ThreadPoolExecutor(NT) as ex:
            for i, b in ex.map(job, L):
                done += 1; tick(done / max(1, len(X)))
                if b[0] < 2 * SURE and abs(b[3]) > .4 and alone(b[1], b[2] - 1, np.asarray(series[i][1], float)): H += [dict(key=series[k][0], stream=b[1], step=1, offset=b[2] - 1, rows=len(series[k][1]), first=0, last=len(series[k][1]) - 1, r=round(abs(b[3]), 5), slope=float(np.sign(b[3])), intercept=0., n=len(series[k][1]), chance=round(b[0], 1), how='filter', way=b[4]) for k in next(q for q in same.values() if q[0] == i)]
    log(f'smoothed in any way: {len(X)} columns, {time.time() - T:.0f} s'); return H
def alone(name, o, v):
    """Smoothed random numbers of this seed explain the jitter far better than those of five other seeds do."""
    fam, _, k = name.rpartition(' seed '); v = v[:3000]; q = [refit(dict(stream=f'{fam} seed {int(k) + j}', offset=o), v)[2] for j in range(6)]; return 1 - q[0] < (.5 if len(v) > 400 else .95) * (1 - max(q[1:]))
def smooth(name, o, n, g):
    """n smoothed random numbers: the filter g, centred on number o, o + 1, ... of the stream"""
    L = len(g) // 2; z = np.asarray(S.get(name, max(0, o) + n + L + 1), float); z = z - z.mean(); at = o + np.arange(n)[:, None] + np.arange(-L, L + 1); return np.where((at >= 0) & (at < len(z)), z[np.clip(at, 0, len(z) - 1)], 0.) @ g
def refit(h, v, width=40, slow=None):
    """The filter of a hit, worked out from the data: (trend, smoothed random numbers, share of the jitter they explain). The first is what is left without them."""
    v = np.asarray(v, float)[:6000]; n = len(v); L = min(width, n // 12); o = h['offset']; z = np.asarray(S.get(h['stream'], max(0, o) + n + L + 1), float); z = z - z.mean(); at = o + np.arange(n)[:, None] + np.arange(-L, L + 1); ok = (at >= 0) & (at < len(z)); Z = np.where(ok, z[np.clip(at, 0, len(z) - 1)], 0.)
    k = slow or max(4, n // 60); C = np.cos(np.outer(np.arange(n) + .5, np.arange(k)) * np.pi / n); M = np.column_stack([C, Z]); b = np.linalg.lstsq(M, v, rcond=None)[0]; f = Z @ b[k:]; t = C @ b[:k]; res = v - t - f; base = v - C @ np.linalg.lstsq(C, v, rcond=None)[0]; return t, f, 1 - float((res @ res) / max(base @ base, 1e-300)), b[k:]

def find_all(series, lib=None, log=print, tick=lambda f: None, groups=(), papers=None):
    """series: [(key, values)] with unique keys. Every search in turn; one hit per column, the most certain one. groups: lists of keys that may be repeats of each other.
    papers: whose column each one is, when several papers are searched together. The hits are the same as if each paper had been searched alone."""
    lib = lib or Library(); of = one if papers is None else lambda i: papers[i]; P = [(i, np.asarray(v, float)) for i, (_, v) in enumerate(series)]; R = [dict(h, how='in order') for h in find(P, lib, log=log, tick=lambda f: tick(f * .7), of=of)]; tick(.7); R += find_short(P, lib, log, of); tick(.72)
    done = {h['key'] for h in R}; R += find_sorted([p for p in P if p[0] not in done], lib, log, of); done = {h['key'] for h in R}; tick(.74); n = {k: i for i, (k, _) in enumerate(series)}
    loose = {h['key']: h for h in R if h['how'] == 'in order' and h['r'] < .98}                                       # half a match: perhaps the numbers were smoothed a little
    X = find_hidden([p for p in P if (p[0] not in done or p[0] in loose) and np.isfinite(p[1]).all()], lib, [[n[k] for k in g if k in n] for g in groups], log, lambda f: tick(.74 + .16 * f), of); done |= {h['key'] for h in X if h['key'] not in loose}; rest = [p for p in P if p[0] not in done and np.isfinite(p[1]).all()]; near = [[n[k] for k in g if k in n] for g in groups]
    X += find_cut([p for p in rest if p[0] not in loose], lib, near, log, of); tick(.93); got = {h['key'] for h in X}; X += find_filtered([p for p in rest if p[0] not in got], lib, log, lambda f: tick(.93 + .06 * f), of=of)
    R += [h for h in X if h['key'] not in loose or h['chance'] < loose[h['key']]['chance'] - 3]; better = {h['key'] for h in R if h['how'] in ('back', 'mean', 'pair', 'filter')}; R = [h for h in R if h['how'] != 'in order' or h['key'] not in better]
    return sorted([dict(h, key=series[h['key']][0], **({'other': series[h['other']][0]} if 'other' in h else {})) for h in R], key=lambda h: h['chance'])

_RU = {}
def find_sample(v, seeds=S.NSEED):
    """Is an integer column the output of R's sample()? Returns [(seed, N, how)]."""
    v = np.asarray(v, float)[:40]
    if len(v) < 10 or (v != np.round(v)).any() or v.min() < 1 or v.max() > 1e6 or len(np.unique(v)) < 6: return []
    v = v.astype(int); mx = int(v.max()); out = []
    if 'K' not in _RU: _RU['K'] = np.stack([S._unif(k, 64) for k in S.r_states(range(seeds))])
    U = _RU['K']; Ns = sorted({mx, *(int(m * 10**e) for e in range(1, 7) for m in (1, 2, 5) if m * 10**e >= mx), *(2**e for e in range(3, 20) if 2**e >= mx)})[:8]
    for N in Ns:
        b = int(np.ceil(np.log2(N))); V = _RU.get(b)
        if V is None: V = np.floor(U * 65536).astype(np.int64); V = V[:, :32] if b < 16 else V[:, ::2] * 65536 + V[:, 1::2]; V = _RU[b] = V & ((1 << b) - 1)
        f = np.where((V < N).any(1), V[np.arange(len(V)), (V < N).argmax(1)], -1) + 1
        for old, first in ((False, f), (True, np.floor(U[:, 0] * N).astype(int) + 1)):
            for s in np.nonzero(first == v[0])[0]:
                for rep in (True, False):
                    if (rep or len(v) <= N) and np.array_equal(S.sample_from(U[s].tolist(), N, 5, rep, old), v[:5]) and np.array_equal(S.r_sample(int(s), N, len(v), rep, old), v): out.append((int(s), N, ('sample with replacement' if rep else 'sample without replacement') + (' (R before 3.6)' if old else '')))
    return out
