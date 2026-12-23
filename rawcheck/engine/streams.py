"""Seeded random-number streams of the programs people use, reproduced without MATLAB or R.

MATLAB rand      = NumPy RandomState (same numbers; seed 0 and 'default' are 5489)
MATLAB randn     = computed in rnd_other.py; equal to a table exported from real MATLAB for all 10001 seeds
R                = runif, rnorm, rexp, sample, written here from R's algorithm
NumPy / Python   = generated directly
Stata, SAS/SPSS, Excel VBA = rnd_other.py
"""
import functools, os, random, re
import numpy as np
from scipy.special import ndtri
import rnd_other as O

HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.join(HERE, 'tables'); TAB = os.environ.get('WB_TABLES') or SRC     # SRC: shipped with the program; TAB: computed on first use
EXTRA = os.environ.get('WB_EXTRA') == '1'                                   # also Stata, SAS and Excel VBA
COMMON = sorted({*range(0, 101), 111, 123, 200, 256, 314, 512, 666, 777, 888, 999, 1000, 1024, 1111, 1234, 1337, 2000,
                 *range(2015, 2028), 3407, 4242, 5489, 12345, 31415, 123456, 1234567, 20240101})
BIG = [12345, 54321, 98765, 31415, 123456, 654321, 1234567, 12345678, 987654321, 339487731, 20200101, 20210101, 20220101, 20230101, 20240101, 20250101]
NSEED, NMAT = 10001, 2000
I32 = 2.3283064365386963e-10

# ---------------------------------------------------------------- R
def r_states(seeds):
    """Mersenne-Twister states after set.seed(seed), one row per seed."""
    s = np.asarray(seeds, np.int64).astype(np.uint64) & np.uint64(0xffffffff); a, c, m = np.uint64(69069), np.uint64(1), np.uint64(0xffffffff)
    for _ in range(51): s = (a * s + c) & m                    # 50 warm-up steps, then the slot R overwrites with the position
    K = np.empty((len(s), 624), np.uint32)
    for i in range(624): s = (a * s + c) & m; K[:, i] = s
    return K

def _unif(state, n):
    r = np.random.RandomState(); r.set_state(('MT19937', state, 624))
    return r.randint(0, 2**32, n, dtype=np.uint32) * I32

def r_unif(seed, n): return _unif(r_states([seed])[0], n)
def _norm(u): return ndtri((np.floor(134217728 * u[..., ::2]) + u[..., 1::2]) / 134217728)
def r_norm(seed, n): return _norm(r_unif(seed, 2 * n))

_Q = np.cumsum(np.cumprod(np.log(2) / np.arange(1, 17))).tolist()
def _exp(u, n):
    out = []; k = 0; q0 = _Q[0]
    while len(out) < n:
        a = 0.; x = u[k]; k += 1
        while True:
            x += x
            if x > 1: break
            a += q0
        x -= 1
        if x <= q0: out.append(a + x); continue
        i = 0; mn = u[k]; k += 1
        while True:
            v = u[k]; k += 1
            if v < mn: mn = v
            i += 1
            if x <= _Q[i]: break
        out.append(a + mn * q0)
    return np.array(out)
def r_exp(seed, n): return _exp(r_unif(seed, 8 * n + 64).tolist(), n)

def r_sample(seed, N, size=None, replace=False, old=False):
    """sample(1:N, size, replace) after set.seed(seed); old=True is R before 3.6."""
    size = N if size is None else size; return sample_from(r_unif(seed, 8 * size + 200).tolist(), N, size, replace, old)
def sample_from(u, N, size, replace, old):
    u = iter(u)
    def idx(n):
        if old: return int(n * next(u))
        if n <= 1: return 0
        b = int(np.ceil(np.log2(n)))
        while True:
            v = 0
            for _ in range(0, b + 1, 16): v = 65536 * v + int(next(u) * 65536)
            v &= (1 << b) - 1
            if v < n: return v
    if replace: return np.array([idx(N) + 1 for _ in range(size)])
    x = list(range(1, N + 1)); n = N; y = []
    for _ in range(size):
        j = idx(n); y.append(x[j]); n -= 1; x[j] = x[n]
    return np.array(y)

# ---------------------------------------------------------------- MATLAB
def _place(q, p):
    """Puts a finished table where all processes look for it. Two papers checked at once make the same table: the first one stays, and Windows refuses to replace a file that is open."""
    try: os.path.exists(p) or os.replace(q, p)
    except OSError:
        if not os.path.exists(p): raise
    if os.path.exists(q): os.remove(q)
def ml_seed(s): return 5489 if s == 0 else s
def ml_rand(seed, n): return np.random.RandomState(ml_seed(seed)).random_sample(n)
@functools.lru_cache(None)
def ml_randn_table():
    p = os.path.join(TAB, 'randn_seeds_0_10000_x2000.f32')             # exported from MATLAB; computed here if the file is missing
    if not os.path.exists(p): os.makedirs(TAB, exist_ok=True); np.stack([O.ml_randn(i, NMAT) for i in range(NSEED)]).astype(np.float32).tofile(f'{p}.{os.getpid()}'); _place(f'{p}.{os.getpid()}', p)
    return np.memmap(p, np.float32, 'r').reshape(NSEED, NMAT)
@functools.lru_cache(None)
def ml_randn_default(): return O.ml_randn(0, 300000)
@functools.lru_cache(None)
def ml_extra(): return [(f'MATLAB randn seed {k}', O.ml_randn(k, NMAT)) for k in (12345, 20200101, 20210101, 20220101, 20230101, 20240101, 20250101, 20260101, 31415, 65536, 99999, 100000, 123456, 1234567, 12345678, 123456789, 2147483647)]
@functools.lru_cache(None)
def ml_other():
    s = open(os.path.join(SRC, 'other_names.txt')).read().splitlines(); A = np.fromfile(os.path.join(SRC, 'other_x2000.f32'), np.float32).reshape(len(s), -1)
    return [('MATLAB ' + k, a) for k, a in zip(s, A)]
def ml_randi(seed, N, n): return np.floor(N * ml_rand(seed, n)).astype(int) + 1
def ml_randperm(seed, N): return np.argsort(ml_rand(seed, N), kind='stable') + 1

# ---------------------------------------------------------------- libraries for the scanner
def _py(seed, n, g):
    p = random.Random(seed); f = p.random if g == 'u' else (lambda: p.gauss(0, 1)); return [f() for _ in range(n)]
FAMILIES = {
    'MATLAB randn': None,
    'NumPy/MATLAB rand': lambda s, n: np.random.RandomState(s).random_sample(n),
    'NumPy randn': lambda s, n: np.random.RandomState(s).standard_normal(n),
    'NumPy default_rng normal': lambda s, n: np.random.default_rng(s).standard_normal(n),
    'NumPy default_rng uniform': lambda s, n: np.random.default_rng(s).random(n),
    'Python random': lambda s, n: _py(s, n, 'u'),
    'Python gauss': lambda s, n: _py(s, n, 'g'),
    'R runif': None, 'R rnorm': None, 'R rexp': lambda s, n: r_exp(s, n)}
MANY = {                                                               # generators that make all seeds at once; their first 300 numbers are searched
    'Stata 14 runiform': O.stata14, 'Stata 13 uniform': O.stata13, 'SAS ranuni': O.sas, 'Excel VBA Rnd': lambda s, n: O.vba([O.vba_state(float(k)) for k in s], n)}
START = {'Stata 14 runiform': 123456789, 'Stata 13 uniform': 123456789, 'SAS ranuni': 2000000}   # state of a fresh session (SAS entry: SPSS default)
def many(fam, seeds, n):
    base = fam.replace(' (as normal)', ''); u = MANY[base](list(seeds), n); return O.normal(u) if base != fam else u

def wide(n=600, seeds=NSEED, cache=True, tick=lambda f: None):
    """{family: float32 array [seed, position]} for seeds 0..10000. Built once (about a minute), then read from disk."""
    out = {}
    os.makedirs(TAB, exist_ok=True)
    for i, (fam, f) in enumerate(FAMILIES.items()):
        tick(i / len(FAMILIES))
        if fam == 'MATLAB randn': out[fam] = ml_randn_table()[:seeds]; continue
        p = os.path.join(TAB, 'cache_%s_%d_%d.npy' % (fam.replace('/', '-').replace(' ', '_'), seeds, n))
        if cache and os.path.exists(p): out[fam] = np.load(p, mmap_mode='r'); continue
        if fam in ('R runif', 'R rnorm'):
            K = r_states(range(seeds)); m = n if fam == 'R runif' else 2 * n; A = np.stack([_unif(k, m) for k in K]); A = A if fam == 'R runif' else _norm(A)
        else: A = np.stack([np.asarray(f(s, n)) for s in range(seeds)])
        A = A.astype(np.float32)
        if cache: q = f'{p}.{os.getpid()}.npy'; np.save(q, A); _place(q, p); A = np.load(p, mmap_mode='r')      # half-written tables must never be read later
        out[fam] = A
    for fam in [f + k for f in MANY for k in ('', ' (as normal)')] if EXTRA else []:
        p = os.path.join(TAB, 'cache_%s_%d.npy' % (re.sub(r'\W+', '_', fam), seeds))
        if cache and os.path.exists(p): out[fam] = np.load(p, mmap_mode='r'); continue
        out[fam] = many(fam, range(1 if fam.startswith('SAS') else 0, seeds + (1 if fam.startswith('SAS') else 0)), 300).astype(np.float32)
        if cache: q = f'{p}.{os.getpid()}.npy'; np.save(q, out[fam]); _place(q, p)
    return out

def deep():
    """[(name, numbers)]: long stretches for the default state and the seeds people pick by habit."""
    S = [('MATLAB rand default', np.random.RandomState(5489).random_sample(150000)), ('MATLAB randn default', ml_randn_default()[:150000])]
    T = ml_randn_table()
    for s in COMMON:
        n = 5000 if s in (0, 1, 2, 3, 10, 42, 100, 123, 1234, *range(2020, 2027)) else 2000
        if s < NSEED: S.append((f'MATLAB randn seed {s}', np.asarray(T[s])))
        for fam in ('NumPy/MATLAB rand', 'NumPy randn', 'NumPy default_rng normal', 'NumPy default_rng uniform', 'Python random', 'Python gauss', 'R rexp'): S.append((f'{fam} seed {s}', np.asarray(FAMILIES[fam](s, n))))
        S.append((f'MATLAB exprnd seed {s}', -np.log(ml_rand(s, n)))); S.append((f'R runif seed {s}', r_unif(s, n))); S.append((f'R rnorm seed {s}', r_norm(s, n)))
    for b in MANY if EXTRA else []:                                                     # large seeds people type by habit; 339487731 is the one used throughout Stata's manual
        for fam in (b, b + ' (as normal)'): S += [(f'{fam} seed {k}', a) for k, a in zip(BIG, many(fam, BIG, 1500))]
    for b, k in START.items() if EXTRA else []:
        for fam in (b, b + ' (as normal)'): S.append((f'{fam} seed {k}', many(fam, [k], 20000)[0]))
    for fam in ('Excel VBA Rnd', 'Excel VBA Rnd (as normal)') if EXTRA else (): S.append((f'{fam} fresh session', (lambda u: O.normal(u) if 'normal' in fam else u)(O.vba([O.vba_state()], 20000)[0])))
    return S + ml_extra() + ml_other()

# ---------------------------------------------------------------- the same streams, begun later or worked on. Names: "NumPy randn seed 42 [skip 2]"
SKIP = {'NumPy randn': (1, 2, 3), 'NumPy/MATLAB rand': (1,), 'Python gauss': (1, 2, 3), 'Python random': (1,), 'R rnorm': (1,)}      # how many 32-bit draws later the numbers come out differently, instead of only moving along
FORM = re.compile(r'(.+) \[(skip|lag) (\d+)\]')
def base(name): m = FORM.fullmatch(name); return m[1] if m else name
def skipped(fam, s, k, n):
    """The numbers when the program has drawn something else before, such as rand(41), randint or a permutation."""
    if fam.startswith('NumPy'): r = np.random.RandomState(s); r.randint(0, 2**32, k, dtype=np.uint32); return r.standard_normal(n) if fam == 'NumPy randn' else r.random_sample(n)
    if fam == 'R rnorm': return _norm(r_unif(s, 2 * n + k)[k:])
    p = random.Random(s); [p.getrandbits(32) for _ in range(k)]; return np.array([p.random() if fam == 'Python random' else p.gauss(0, 1) for _ in range(n)])
def late(n=1500): return [(f'{fam} seed {s} [skip {k}]', skipped(fam, s, k, n)) for fam, K in SKIP.items() for k in K for s in COMMON]
HIDE = sorted({*COMMON, 908, 2028, 2029, 2030}); PLAIN = ('NumPy randn', 'NumPy default_rng normal', 'MATLAB randn', 'R rnorm', 'Python gauss', 'NumPy/MATLAB rand', 'NumPy default_rng uniform')
@functools.lru_cache(2)
def plain(n): return [(f'{fam} seed {s}', np.asarray(get(f'{fam} seed {s}', n), float)) for fam in PLAIN for s in HIDE]

def get(name, n):
    """First n numbers of a named stream (as far as they are available)."""
    m = FORM.fullmatch(name)
    if m and m[2] == 'lag': k = int(m[3]); x = np.asarray(get(m[1], n + k), float); return x[k:] - x[:-k]                # each number minus the one k places earlier
    if m: fam, _, s = m[1].rpartition(' seed '); return skipped(fam, int(s), int(m[3]), n)
    if name.startswith('MATLAB rand default'): return np.random.RandomState(5489).random_sample(n)
    if name.startswith('MATLAB randn default'): return O.ml_randn(0, n)
    fam, _, s = name.rpartition(' seed ')
    if fam == 'MATLAB exprnd': return -np.log(ml_rand(int(s), n))
    if fam.replace(' (as normal)', '') in MANY: return many(fam, [int(s)], n)[0]
    if name.endswith('fresh session'): u = O.vba([O.vba_state()], n)[0]; return O.normal(u) if 'normal' in name else u
    if fam == 'MATLAB randn': return O.ml_randn(int(s), n)
    if fam in FAMILIES and fam != 'MATLAB randn': return r_unif(int(s), n) if fam == 'R runif' else r_norm(int(s), n) if fam == 'R rnorm' else np.asarray(FAMILIES[fam](int(s), n))
    return next(np.asarray(a, float) for k, a in ml_extra() + ml_other() if k == name)[:n]
