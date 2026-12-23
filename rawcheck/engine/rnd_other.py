"""MATLAB randn, Stata, SAS/SPSS and Excel-VBA random numbers, written from the published algorithms.
The way MATLAB splits its random words, and the idea of covering Stata, SPSS and VBA, were learned from seedtrace
(github.com/YottaLee/seedtrace, PolyForm Noncommercial); no code was copied. Results were checked against real output."""
import functools, math, struct
import numpy as np
from scipy.special import ndtri

# ------------------------------------------------ MATLAB randn: ziggurat with 256 layers (Marsaglia & Tsang 2000)
@functools.lru_cache(None)
def _zig():
    R = 3.6541528853610088; g = lambda x: math.exp(-x * x / 2); A = R * g(R) + math.sqrt(math.pi / 2) * math.erfc(R / math.sqrt(2)); e = [A / g(R), R]
    while len(e) < 256: e.append(math.sqrt(-2 * math.log(g(e[-1]) + A / e[-1])))
    e = np.array(e + [0.]); return R, e[::-1].copy()                  # layer edges from 0 outwards; the last one is the base strip
def ml_randn(seed, n):
    R, E = _zig(); m = int(n * 1.05) + 200; w = np.random.RandomState(5489 if seed == 0 else seed).randint(0, 2**32, 2 * m, dtype=np.uint32).astype(np.int64); a, b = w[::2], w[1::2]
    k = b >> 24; x = (((a >> 3) * 2**24 + (b & 0xffffff) + .5) / 2**52 - 1) * E[k + 1]; hard = np.nonzero(np.abs(x) >= E[k])[0]
    U = lambda i: ((a[i] >> 5) * 67108864. + (b[i] >> 6)) / 2**53; g = lambda v: math.exp(-v * v / 2); parts = []; i = got = 0
    for h in hard:                                                     # about 1 number in 80 falls outside the easy part of its layer
        if h < i: continue                                             # already used up as a helper number
        if got + h - i >= n: break
        parts.append(x[i:h]); got += h - i; i = h + 1; q = int(k[h])
        if q == 255:
            while True:
                t = -math.log(U(i)) / R; s = -math.log(U(i + 1)); i += 2
                if 2 * s > t * t: parts.append([math.copysign(R + t, x[h])]); got += 1; break
        else:
            hi, lo = g(E[q]), g(E[q + 1]); u = U(i); i += 1
            if lo + u * (hi - lo) < g(x[h]): parts.append(x[h:h + 1]); got += 1
    parts.append(x[i:]); return np.concatenate(parts)[:n]

# ------------------------------------------------ Stata
def stata14(seeds, n):
    """runiform() after set seed (Stata 14 and later): 64-bit Mersenne Twister. One row per seed."""
    u = np.uint64; s = np.asarray(seeds, u); K = np.empty((312, len(s)), u); K[0] = s; out = []
    with np.errstate(over='ignore'):
        for i in range(1, 312): K[i] = u(6364136223846793005) * (K[i - 1] ^ (K[i - 1] >> u(62))) + u(i)
        for _ in range(-(-n // 312)):
            for i in range(312):
                y = (K[i] & u(0xFFFFFFFF80000000)) | (K[(i + 1) % 312] & u(0x7FFFFFFF)); K[i] = K[(i + 156) % 312] ^ (y >> u(1)) ^ ((y & u(1)) * u(0xB5026F5AA96619E9))
            y = K.copy(); y ^= (y >> u(29)) & u(0x5555555555555555); y ^= (y << u(17)) & u(0x71D67FFFEDA60000); y ^= (y << u(37)) & u(0xFFF7EEE000000000); y ^= y >> u(43); out.append(y)
    return ((np.concatenate(out)[:n] >> u(12)).astype(float) + .5).T / 2**52
def stata13(seeds, n):
    """uniform() after set seed (Stata 13 and earlier): 32-bit KISS. The start-up state (123456789) has no warm-up."""
    M = 0xffffffff; sd = np.asarray(seeds, np.int64) & M; m = n + 100; x = sd.astype(np.uint64); y, z, w = 521288629, 362436069, 2262615; V = np.empty((len(sd), m))
    for i in range(m):
        x = (x * np.uint64(69069) + np.uint64(1234567)) & np.uint64(M); y ^= y << 13 & M; y ^= y >> 17; y ^= y << 5 & M; z = 65184 * (z & 65535) + (z >> 16); w = 63663 * (w & 65535) + (w >> 16)
        V[:, i] = ((x + np.uint64((y + z + (w << 16 & M)) & M)) & np.uint64(M)).astype(float) * 2.3283064365386963e-10
    return np.where((sd == 123456789)[:, None], V[:, :n], V[:, 100:])

# ------------------------------------------------ SAS RANUNI, SPSS (SET RNG=MC)
def sas(seeds, n):
    P = 2**31 - 1; x = np.asarray(seeds, np.int64) % P; V = np.empty((len(x), n))
    for i in range(n): x = x * 397204094 % P; V[:, i] = x / P           # the product stays below 2^60
    return V

# ------------------------------------------------ Excel VBA / VBScript Rnd
def vba_state(seed=None):
    """seed None: a fresh session. Otherwise the state after  Rnd -1 : Randomize seed."""
    if seed is None: return 0x50000
    f = struct.unpack('<I', struct.pack('<f', -1.))[0]; s = (f & 0xffffff) + (f >> 24) & 0xffffff; s = (s * 0xFD43FD + 0xC39EC3) & 0xffffff    # what Rnd(-1) leaves behind
    h = struct.unpack('<I', struct.pack('<d', float(seed))[4:])[0]; return s & 0xff | ((h & 0xffff) ^ (h >> 16)) << 8
def vba(states, n):
    x = np.asarray(states, np.int64); V = np.empty((len(x), n))
    for i in range(n): x = (x * 0xFD43FD + 0xC39EC3) & 0xffffff; V[:, i] = x / 2**24
    return V
normal = lambda u: ndtri(np.clip(u, 1e-12, 1 - 1e-12))
