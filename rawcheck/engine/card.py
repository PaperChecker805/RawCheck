"""The heavy part of scan.py on an NVIDIA graphics card, with CuPy. Optional: without a card or without CuPy the processor does the same work and finds the same.

The card only looks for candidates. Every candidate is worked out again on the processor with all digits, so a rounding difference cannot make or lose a finding."""
import ctypes, glob, os, sys, threading
import numpy as np
cp = None; WHY = ['']; ROWS = 60000; COLS = 2048; LOCK = threading.RLock()
class _Set: wide = None; streams = None


def plain_path(d):
    """CuPy compiles its programs when they are first used, and that compiler cannot open files below a folder with letters outside ASCII. A second name for the folder helps; it takes no space."""
    if d.isascii() or sys.platform != 'win32': return d
    import _winapi, hashlib
    for b in (os.environ.get('ProgramData', ''), os.environ.get('PUBLIC', ''), os.path.splitdrive(d)[0] + os.sep):
        if not b or not b.isascii(): continue
        p = os.path.join(b, 'RawCheck', 'gpu-' + hashlib.md5(os.path.normcase(d).encode()).hexdigest()[:8])
        try:
            if os.path.isdir(p) and os.path.samefile(p, d): return p
            os.makedirs(os.path.dirname(p), exist_ok=True); os.path.lexists(p) and os.rmdir(p); _winapi.CreateJunction(d, p); return p
        except OSError: continue
    return d
def start(folder):
    """Take the card into use. folder: where CuPy was put. Returns the name of the card, or '' and the reason in WHY."""
    global cp
    try:
        if not os.path.isdir(folder): WHY[0] = 'none'; return ''
        p = plain_path(os.path.abspath(folder)); t = os.path.join(p, 'cache'); os.makedirs(t, exist_ok=True); sys.path.append(p); os.environ['CUPY_CACHE_DIR'] = t
        import tempfile
        if not tempfile.gettempdir().isascii(): tempfile.tempdir = t
        for q in glob.glob(os.path.join(p, 'nvidia', 'cu*', 'bin', 'x86_64')) if sys.platform == 'win32' else ():      # the folder is not a site-packages, so CuPy would not find NVIDIA's files by itself; what is loaded already it does find
            os.environ['CUDA_PATH'] = os.path.dirname(os.path.dirname(q)); os.add_dll_directory(q); os.environ['PATH'] = q + os.pathsep + os.environ.get('PATH', ''); [ctypes.WinDLL(x) for k in ('nvJitLink_*', 'nvrtc64_*', 'cublasLt64_*', 'cublas64_*', 'cufft64_*') for x in glob.glob(os.path.join(q, k + '.dll'))]
        import cupy
        d = cupy.cuda.runtime.getDeviceProperties(0); free, total = cupy.cuda.runtime.memGetInfo(); size = min(free * .8, total * .7)
        if size < 2.5e9: WHY[0] = 'memory'; return ''
        cupy.get_default_memory_pool().set_limit(size=int(size)); x = cupy.arange(6, dtype=cupy.float32).reshape(2, 3)
        if float((x @ x.T)[1, 1]) != 50: WHY[0] = 'wrong'; return ''
        cp = cupy; return d['name'].decode() if isinstance(d['name'], bytes) else str(d['name'])
    except Exception as e: WHY[0] = f'{type(e).__name__}: {str(e)[:200]}'; return ''
def failed(e): WHY[0] = f'{type(e).__name__}: {str(e)[:200]}'
def tidy():
    """Give back what the last papers needed."""
    if cp is not None: _Set.streams = None; cp.get_default_memory_pool().free_all_blocks()


def _view(a, shape, strides): return cp.lib.stride_tricks.as_strided(a, shape, strides)
class _Lib:
    """A library on the card: its streams, and the windows of one job at a time."""
    def __init__(self, lib):
        at = np.cumsum([0] + [len(p[3]) for p in lib.parts]); g = cp.asarray(np.concatenate([np.asarray(p[3], np.float32) for p in lib.parts])) if lib.parts else None; self.parts = [g[a:b] for a, b in zip(at, at[1:])]; self.steps = [p[2] for p in lib.parts]; self.src = getattr(lib, 'wide', {}); self.fam = {}          # not the library itself: the card's memory is free as soon as the library is gone. One upload for all streams: there can be a thousand short ones
    def wide(self, f):
        if f not in self.fam: self.fam[f] = cp.asarray(np.ascontiguousarray(self.src[f], np.float32))
        return self.fam[f]
    def raw(self, j, w, most):
        """most: the number of windows of one seed"""
        if j[0] == 'w': A = self.wide(j[1])[j[2]:j[3]]; return _view(A, (A.shape[0], most or A.shape[1] - 23, w), (A.strides[0], 4, 4)).reshape(-1, w).copy()
        Z = [_view(self.parts[i][a:], (k, w), (4, 4 * self.steps[i])) for i, a, k in j[1]]; return Z[0].copy() if len(Z) == 1 else cp.concatenate(Z)
    def block(self, j, w, B):
        z = self.raw(j, w, 0); q = z @ B; s = (z * z).sum(1); d = s - (q * q).sum(1); u = cp.nonzero(d < 1e-4 * s)[0]
        if len(u): e = z[u].astype(cp.float64); e -= e.mean(1, keepdims=True); g = B.astype(cp.float64); e -= (e @ g) @ g.T; t = cp.sqrt((e * e).sum(1)); z[u] = e.astype(cp.float32); d[u] = cp.where(t < 1e-12, cp.inf, t * t).astype(cp.float32)
        z *= (1 / cp.sqrt(d))[:, None]; return z
def _of(lib):
    if getattr(lib, 'card', None) is None: lib.card = _Lib(lib)
    return lib.card


def best(lib, Y, floor, tick):
    import scan
    with LOCK:
        c = _of(lib); N = Y.shape[1]; y = cp.asarray(np.ascontiguousarray(Y, np.float32)); B = cp.asarray(scan.Q); top = cp.zeros(N, cp.float32); job = cp.full(N, -1, cp.int32); at = cp.full(N, -1, cp.int32); sg = cp.ones(N, cp.int8)
        for n, j in enumerate(lib.jobs):
            z = c.block(j, scan.W, B)
            for a in range(0, N, COLS):
                G = z @ y[:, a:a + COLS]; m = cp.maximum(G.max(0), -G.min(0)); u = cp.nonzero(m > cp.maximum(top[a:a + COLS], floor))[0]
                if len(u): g = G[:, u]; p = cp.abs(g).argmax(0); v = a + u; top[v] = m[u]; job[v] = n; at[v] = p; sg[v] = cp.sign(g[p, cp.arange(len(u))]).astype(cp.int8)
            n % 20 or tick(n / len(lib.jobs))
        return top.get(), np.stack([job.get(), at.get()], 1).astype(int), sg.get().astype(float)
def over(lib, w, Y, cut):
    import scan
    with LOCK:
        c = _of(lib); y = cp.asarray(np.ascontiguousarray(Y, np.float32)); k = cp.asarray(cut); B = cp.asarray(scan.ONE[w]); o = []
        for n, j in enumerate(lib.jobs):
            z = c.block(j, w, B)
            for a in range(0, Y.shape[1], COLS):
                G = z @ y[:, a:a + COLS]; cp.abs(G, out=G); u = cp.nonzero(G.max(0) > k[a:a + COLS])[0]
                if len(u): p, q = cp.nonzero(G[:, u] > k[a + u]); o += zip([n] * len(p), p.get().tolist(), (a + u[q]).get().tolist())
        return o
def gaps(lib, w, Y, K1, K2):
    import scan
    with LOCK:
        c = _of(lib); y, a1, a2 = (cp.asarray(np.ascontiguousarray(x, np.float32)) for x in (Y, K1, K2)); o = []
        for n, j in enumerate(lib.jobs):
            Z = c.raw(j, w, min(scan.NEAR, lib.wide[j[1]].shape[1] - w + 1) if j[0] == 'w' else 0)
            for q in range(0, len(Z), ROWS):
                z = Z[q:q + ROWS]; zz = z * z
                for a in range(0, Y.shape[1], COLS):
                    r = z @ y[:, a:a + COLS]; r *= r; t = z @ a1[:, a:a + COLS]; t *= t; r += t; r -= zz @ a2[:, a:a + COLS]; u = cp.nonzero(r.max(0) > 0)[0]
                    if len(u): p, x = cp.nonzero(r[:, u] > 0); o += zip([n] * len(p), (q + p).get().tolist(), (a + u[x]).get().tolist())
        return sorted(o)
def far(Z, E, N, n):
    """Where in each stream (their Fourier transforms are Z) one column fits best."""
    with LOCK:
        if _Set.streams is None or _Set.streams[0] is not Z: _Set.streams = None; _Set.streams = (Z, cp.asarray(Z))
        g = _Set.streams[1]; e = cp.asarray(E); C = []; K = []
        for a in range(0, len(g), 256): c = cp.abs(cp.fft.irfft(g[a:a + 256] * e, N, axis=1)[:, :N - n]); k = c.argmax(1); C.append(c[cp.arange(len(c)), k]); K.append(k)
        return cp.concatenate(C).get(), cp.concatenate(K).get()
def start_of(a, m, u):
    """How alike the start of every seed is to one column."""
    with LOCK:
        if _Set.wide is None: _Set.wide = {}
        k = id(a)
        if k not in _Set.wide: _Set.wide[k] = (a, cp.asarray(np.ascontiguousarray(a, np.float32)))
        g = _Set.wide[k][1][:, 1:m + 1]; return cp.abs(g @ cp.asarray(u[:g.shape[1]].astype(np.float32))).get()
