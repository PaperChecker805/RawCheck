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

def find(series, lib=None, k=4, floor=.90, log=print, tick=lambda f: None):
    T = time.time(); lib = lib or Library(); X, M = [], []
    for i, (_, v) in enumerate(series):
        for s in pick(v, k): X.append(v[s:s + W].astype(float)); M.append((i, s))
    if not X: return []
    X, same = np.unique(np.array(X), axis=0, return_inverse=True); same = same.ravel(); tried = len(same)            # copied columns are searched once, but all count as tries
    Y = norm(X).T; N = Y.shape[1]; best = np.zeros(N, np.float32); who = np.full((N, 2), -1); sgn = np.ones(N)
    Y = np.ascontiguousarray(Y); C = [(c, np.ascontiguousarray(Y[:, c:c + 500])) for c in range(0, N, 500)]; loc = threading.local()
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
        for q, (j, b, a, e) in enumerate(ex.map(job, range(len(lib.jobs)))):
            if N > 3000 and q in (len(lib.jobs) // 10, len(lib.jobs) // 2): t = time.time() - T; log(f'  已比对 {100 * q // len(lib.jobs)}%，大约还要 {t / q * (len(lib.jobs) - q):.0f} 秒')
            q % 20 or tick(q / len(lib.jobs)); u = b > best; best[u] = b[u]; who[u, 0] = j; who[u, 1] = a[u]; sgn[u] = e[u]
    for n in np.nonzero(best > floor)[0]: best[n] = abs(float(norm(lib.near(lib.jobs[who[n, 0]], int(who[n, 1]), 0, W)[None])[0] @ Y[:, n]))      # with all digits
    best, who, sgn, N = best[same], who[same], sgn[same], tried; log(f'windows {N}, positions {lib.size:,}, {time.time() - T:.0f} s'); H = {}
    for n in np.nonzero(best > floor)[0]:
        i, s = M[n]; j, q = who[n]; name, st, p = lib.where(lib.jobs[j], int(q)); v = series[i][1]; c = confirm(v, name, st, p - s * st, s, sgn[n])
        if c is None: continue
        L, a, b, r, sl, ic, lp = c; chance = lp + np.log10(float(lib.size) * N * 30)               # expected number of such fits by luck in this whole run, log10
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

def find_short(series, lib, log=print):
    """Columns of 6-23 rows. The whole column has to equal constant + factor x stream, because so few numbers leave no room for noise."""
    T = time.time(); H = {}; A = []
    for i, (_, v) in enumerate(series):
        v = np.asarray(v, float); n = len(v)
        if 6 <= n < W and np.isfinite(v).all() and len(np.unique(v)) >= max(5, .6 * n) and np.std(np.diff(v)) > 1e-4 * np.ptp(v): A += [(i, s, 8 if n >= 8 else 6) for s in ({0, n - 8} if n >= 12 else {0})]
    for w, lim in ((8, .998), (6, .9999)):
        M = [(i, s) for i, s, q in A if q == w]
        if not M: continue
        U, same = np.unique(np.array([series[i][1][s:s + w] for i, s in M], float), axis=0, return_inverse=True); who = [[] for _ in U]; [who[u].append(m) for m, u in enumerate(same.ravel())]      # equal stretches are compared once
        Y = np.ascontiguousarray(unit(U).T); Y = [(c, np.ascontiguousarray(Y[:, c:c + 500])) for c in range(0, len(U), 500)]; size = lib.size * len(M); ten = np.log10(size); may = {n: _limit(n, ten) for n in {len(series[i][1]) for i, _ in M}}
        cut = np.array([max(lim, (1 - may[w]) ** .5 - 1e-5) if len(series[i][1]) == w else lim for i, _ in M]); cut = np.array([cut[m].min() for m in who], np.float32); loc = threading.local()      # a column no longer than the window is judged by the window itself
        def job(j):
            if not hasattr(loc, 'g'): loc.g = np.empty(1000 * 500, np.float32)
            Z = lib.block(lib.jobs[j], w, ONE[w], loc); o = []
            for q in range(0, len(Z), 1000):
                z = Z[q:q + 1000]
                for c, y in Y:
                    G = np.matmul(z, y, out=loc.g[:len(z) * y.shape[1]].reshape(len(z), y.shape[1]))
                    if max(G.max(), -G.min()) > lim: x, u = np.nonzero(np.abs(G) > cut[c:c + 500]); o += [(a, m) for a, b in zip((x + q).tolist(), (u + c).tolist()) for m in who[b]]
            return j, o
        with ThreadPoolExecutor(NT) as ex: C = [(j, x, y) for j, o in ex.map(job, range(len(lib.jobs))) for x, y in o]
        for j, x, y in C:
            i, s = M[y]; v = np.asarray(series[i][1], float); n = len(v); z = lib.near(lib.jobs[j], x, s, n)
            if z is not None and _share(z, v) > may[n]: continue                       # far cheaper than producing the stream again, and almost nothing gets past it
            name, st, p = lib.where(lib.jobs[j], x); off = p - s * st
            if off < 0: continue
            z = np.asarray(S.get(name, off + (n - 1) * st + 1), float)[off::st][:n]
            if len(z) < n: continue
            ch = logp(1 - min(1, np.corrcoef(z, v)[0, 1] ** 2), n - 2) + ten
            if ch < SURE and (i not in H or ch < H[i]['chance']): H[i] = _hit(series[i][0], name, st, off, 0, n, v, z, ch, 'short column')
    log(f'short columns {len({i for i, *_ in A})}, {time.time() - T:.0f} s'); return list(H.values())

def find_sorted(series, lib, log=print):
    """Order does not matter: compares the sorted column with every sorted block of the same length (first or second block of a seed).
    The number of possible orders, n!, is charged against the evidence."""
    T = time.time(); G = {}; H = {}
    for i, (_, v) in enumerate(series):
        v = np.asarray(v, float); d = np.diff(v); n = len(v)
        if not 12 <= n <= 300 or not np.isfinite(v).all() or len(np.unique(v)) < .6 * n: continue
        mono = (d >= 0).all() or (d <= 0).all()
        if mono and np.std(d) < .15 * abs(np.mean(d)) or not mono and n > 100: continue     # evenly spaced axis; long unsorted columns are the job of find()
        G.setdefault(n, []).append(i)
    ns = sum(len(A) for A in lib.wide.values()) * 2; N = sum(map(len, G.values())); may = {n: _limit(n, gammaln(n + 1) / np.log(10) + np.log10(ns * N)) for n in G}
    def job(a):
        n, fam, o = a; A = np.asarray(lib.wide[fam][:, o:o + n]); I = G[n]
        if A.shape[1] < n: return []
        Y = np.array([np.sort(series[i][1]) for i in I], float); Z = unit(np.sort(A, 1)); r = Z @ np.concatenate([unit(Y), unit(-Y[:, ::-1])]).T; x, y = np.nonzero(r > max(.9985, (1 - may[n]) ** .5 - 5e-5)); return [(n, fam, o, int(k), I[q % len(I)], q >= len(I)) for k, q in zip(x, y.tolist())]
    with ThreadPoolExecutor(NT) as ex: C = [c for o in ex.map(job, [(n, f, o) for n in G for f in lib.wide for o in (0, n)]) for c in o]
    for n, fam, o, k, i, neg in C:
        v = np.sort(np.asarray(series[i][1], float))
        if _share(np.sort(np.asarray(lib.wide[fam][k, o:o + n], float))[::-1 if neg else 1], v) > may[n]: continue
        name = f'{fam} seed {k + fam.startswith("SAS")}'; z = np.sort(np.asarray(S.get(name, o + n), float)[o:]); z = z[::-1] if neg else z
        ch = logp(1 - min(1, np.corrcoef(z, v)[0, 1] ** 2), n - 2) + gammaln(n + 1) / np.log(10) + np.log10(ns * N)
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
    b = S.base(h['stream']); fam, _, s = b.rpartition(' seed ')
    if not fam or h.get('how') == 'sorted': return []
    a, st = h['offset'] + h['first'] * h['step'], h['step']; out = []
    for q in range(int(s) + 1, int(s) + 1 + n):
        z = np.asarray(S.get(f'{fam} seed {q}{h["stream"][len(b):]}', a + len(y) * st), float)[a::st][:len(y)]
        if len(z) == len(y) and z.std() > 0: out.append((q, abs(alike(y, z)), z))
    return out
def _own(h, v):
    """The exact share c of the number before, from the rows that fit."""
    a, n, st = h['first'], h['rows'], h['step']; i = h['offset'] + a * st; z = np.asarray(S.get(h['stream'], i + n * st), float)[i::st][:n]; x, y = v[a + 1:a + n + 1], v[a:a + n]; r = lambda c: abs(alike(x - c * y, z)); c, d = .5, .5
    for _ in range(8): C = np.clip(np.linspace(c - d, c + d, 41 if d == .5 else 13), 0, 1); c = float(C[np.argmax([r(q) for q in C])]); d /= 12 if d == .5 else 4
    c = 1. if c > .98 and r(1.) > r(c) - 1e-3 else next((q for q in (round(c, 2), round(c, 3)) if r(q) > r(c) - 1e-6), c); return c
def find_hidden(series, lib, groups=(), log=print, tick=lambda f: None):
    """For columns in which nothing was found. Three things people do to random numbers before they plot them:
    back: each number is c times the one before plus a random number (exponential smoothing, AR(1), and with c = 1 a running sum). Take that away again and plain random numbers are left.
    mean: a moving average of k numbers. The step from one row to the next is then (x[t] - x[t-k]) / k.
    pair: repeats around one mean line. The mean is not smooth, or the noise adds up to zero, but the difference of two repeats is the difference of two stretches of one stream.
    Only seeds people use by habit: every form costs another round."""
    T = time.time(); V = dict(series); H = []; more = lib.more; long = [(i, v) for i, v in series if len(v) > W + 6]
    if long:
        if 'back' not in more: B = S.plain(2000); more['back'] = Library(parts=[(n, 1, x) for n, x in B]); more['mean'] = Library(parts=[(f'{n} [lag {k}]', 1, x[k:800 + k] - x[:800]) for k in MEAN for n, x in B])
        best = {}
        for h in find([((i, c), v[1:] - c * v[:-1]) for i, v in long for c in BACK], more['back'], 3, log=log):
            i, c = h['key']
            if i not in best or h['chance'] < best[i]['chance']: best[i] = dict(h, key=i, c=c, how='back')
        tick(.5)
        for h in best.values():
            h['c'] = _own(h, V[h['key']]); y = undone(h, V.get); q = confirm(y, h['stream'], h['step'], h['offset'], h['first'], np.sign(h['slope']) or 1)
            if q: h.update(rows=q[0], first=q[1], last=q[2], r=round(q[3], 5), slope=q[4], intercept=q[5], chance=round(min(h['chance'], q[6] + np.log10(float(more['back'].size) * len(long) * len(BACK) * 90)), 1))
        H += best.values(); log(f'smoothed or summed {len(best)}, {time.time() - T:.0f} s')
        for h in find([(i, np.diff(v)) for i, v in long if i not in best], more['mean'], 3, log=log):
            k = int(h['stream'].rsplit(' ', 1)[1][:-1]); e = np.log10(float(more['mean'].size) * len(long) * 90); c = (h['chance'] - e) * SAME + e
            if c < SURE: H.append(dict(h, chance=round(c, 1), how='mean', k=k))
        log(f'moving averages, {time.time() - T:.0f} s')
    tick(.8); done = {h['key'] for h in H}; D = {}
    for g in groups:
        for a, b in zip(g, g[1:]):
            if a in V and b in V and a not in done and b not in done and len(V[a]) == len(V[b]) >= 8 and len(V[a]) <= 1000: D.setdefault((len(V[a]), len(g)), []).append((a, b))
    for (n, m), L in sorted(D.items(), key=lambda t: -len(t[1]))[:60]:
        B = S.plain(2000); own = Library(parts=[(f'{q} [lag {n}]', 1, x[n:] - x[:-n]) for q, x in B] + [(f'{q} [lag 1]', m, np.diff(x)) for q, x in B if m > 1]); X = [(p, V[p[0]] - V[p[1]]) for p in L]; X = [(p, d) for p, d in X if len(np.unique(d)) > max(5, .6 * n)]
        for h in (find(X, own, 2, log=log) if n >= W else find_short(X, own, log)) if X else ():
            a, b = h['key']; h = dict(h, key=a, other=b, how='pair'); h['chance'] = round(h['chance'] + np.log10(len(D)), 1); h['chance'] < SURE and H.append(h)
    log(f'pairs of repeats, {len(D)} lengths, {time.time() - T:.0f} s'); return H

def find_all(series, lib=None, log=print, tick=lambda f: None, groups=()):
    """series: [(key, values)] with unique keys. Every search in turn; one hit per column, the most certain one. groups: lists of keys that may be repeats of each other."""
    lib = lib or Library(); P = [(i, np.asarray(v, float)) for i, (_, v) in enumerate(series)]; R = [dict(h, how='in order') for h in find(P, lib, log=log, tick=lambda f: tick(f * .7))]; tick(.7); R += find_short(P, lib, log); tick(.72)
    done = {h['key'] for h in R}; R += find_sorted([p for p in P if p[0] not in done], lib, log); done = {h['key'] for h in R}; tick(.74); n = {k: i for i, (k, _) in enumerate(series)}
    loose = {h['key']: h for h in R if h['how'] == 'in order' and h['r'] < .98}                                       # half a match: perhaps the numbers were smoothed a little
    X = find_hidden([p for p in P if (p[0] not in done or p[0] in loose) and np.isfinite(p[1]).all()], lib, [[n[k] for k in g if k in n] for g in groups], log, lambda f: tick(.74 + .24 * f))
    R += [h for h in X if h['key'] not in loose or h['chance'] < loose[h['key']]['chance'] - 3]; better = {h['key'] for h in R if h['how'] in ('back', 'mean', 'pair')}; R = [h for h in R if h['how'] != 'in order' or h['key'] not in better]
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
