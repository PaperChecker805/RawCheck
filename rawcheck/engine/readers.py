"""Readers for MATLAB .fig and R .rds / .RData, without MATLAB or R.
Each returns the same shape as ingest2.py: {sheet: {'num': {col: (rows, values)}, 'txt': [(row, col, text)], 'formulas', 'hidden'}}
Names sit in row 1 and data start in row 2, as in a spreadsheet export."""
import bz2, gzip, lzma, re, struct, sys, zlib
import numpy as np

NA_INT = -2147483648

# ---------------------------------------------------------------- table helpers
def sheet(cols):
    """cols: [(name, values)], numbers become numeric cells, strings become text cells."""
    num, txt = {}, []
    for j, (name, v) in enumerate(cols, 1):
        if name: txt.append((1, j, str(name)))
        v = np.asarray(v)
        if v.dtype.kind in 'fiu':
            v = v.astype(float).ravel(); k = np.isfinite(v)
            if k.any(): num[j] = ((np.nonzero(k)[0] + 2).astype(np.int32), v[k])
        elif v.dtype.kind in 'OUS' and len(txt) < 20000: txt += [(i, j, str(x)) for i, x in enumerate(v.ravel()[:20000], 2) if x is not None]
    txt.sort(key=lambda t: t[:2]); return dict(num=num, txt=txt[:20000], formulas=0, hidden=None)

def put(out, name, sh):
    if not sh['num']: return
    k = name[:80] or 'data'; i = 2
    while k in out: k = f'{name[:74]}~{i}'; i += 1
    out[k] = sh

def matrix(out, name, A, rows=None, cols=None):
    A = np.asarray(A)
    if A.ndim > 2:
        for i in range(min(A.shape[2], 60)): matrix(out, f'{name}[,,{i + 1}]', A[:, :, i] if A.ndim == 3 else A[:, :, i].reshape(A.shape[0], -1), rows, cols)
        return
    if A.ndim == 2: C = [((cols[j] if cols is not None and len(cols) == A.shape[1] else ''), A[:, j]) for j in range(min(A.shape[1], 2000))]
    else: C = [(name, A)]
    if rows is not None and len(rows) == A.shape[0]: C = [('', np.array(rows, object))] + C
    put(out, name, sheet(C))

# ---------------------------------------------------------------- R
class RObj:
    __slots__ = ('kind', 'val', 'attr')
    def __init__(self, kind, val=None, attr=None): self.kind, self.val, self.attr = kind, val, attr or {}
    def __repr__(self): return f'<R {self.kind} {self.val!r}>'[:200]
NULL = RObj('null')

class _R:
    def __init__(self, b, p):
        f = b[p:p + 2]; self.b, self.p, self.refs, self.reps = b, p + 2, [], []
        if f == b'A\n': self.ascii = True; self.tok = iter(b[p + 2:].split())
        elif f in (b'X\n', b'B\n'): self.ascii = False; self.e = '>' if f == b'X\n' else '<'
        else: raise ValueError('not an R data stream')
        v = self.int(); self.int(); self.int()
        if v == 3: self.raw(self.int())
        elif v != 2: raise ValueError(f'R serialization version {v}')
    def int(self):
        if self.ascii: t = next(self.tok); return NA_INT if t == b'NA' else int(t)
        v = struct.unpack_from(self.e + 'i', self.b, self.p)[0]; self.p += 4; return v
    def raw(self, n):
        if self.ascii: return next(self.tok) if n else b''
        v = self.b[self.p:self.p + n]; self.p += n; return v
    def vec(self, n, t):
        if self.ascii:
            if t == 'i4': return np.array([self.int() for _ in range(n)], np.int32)
            m = {b'NA': np.nan, b'NaN': np.nan, b'Inf': np.inf, b'-Inf': -np.inf}; return np.array([m[x] if x in m else float(x) for x in (next(self.tok) for _ in range(n))])
        k = int(t[1]) * n
        if self.p + k > len(self.b): raise ValueError('truncated R file')
        v = np.frombuffer(self.b, self.e + t, n, self.p); self.p += k; return v.astype(t)
    def length(self):
        n = self.int(); return n if n != -1 else (self.int() << 32) + self.int()
    def strs(self): self.int(); return [self.item().val for _ in range(self.int())]
    def ref(self, o): self.refs.append(o); return o
    @staticmethod
    def attrs(o): return {k: v for k, v in o.val if k} if o.kind == 'pairlist' else {}
    def item(self):
        fl = self.int(); t = fl & 255; at, tg = fl & 512, fl & 1024
        if t in (2, 3, 5, 6, 17):                                    # pairlists, closures, promises, calls
            L = []; A = {}; first = True
            while True:
                a = self.attrs(self.item()) if at else {}
                if first: A = a; kind = {2: 'pairlist', 3: 'function', 5: 'promise', 6: 'call', 17: 'pairlist'}[t]; t0 = t; first = False
                k = self.item() if tg else None; L.append((k.val if k is not None and k.kind == 'symbol' else None, self.item()))
                if t0 in (3, 5): self.item(); break
                fl = self.int(); t = fl & 255; at, tg = fl & 512, fl & 1024
                if t == 254: break
                if t not in (2, 6): L.append((None, self.body(fl))); break
            return RObj(kind, L, A)
        return self.body(fl)
    def body(self, fl):
        t = fl & 255; at = fl & 512
        if t in (254, 253, 252, 251, 250, 242, 241): return NULL if t == 254 else RObj('env', [])
        if t == 255: return self.refs[(fl >> 8 or self.int()) - 1]
        if t == 1: return self.ref(RObj('symbol', self.item().val))
        if t in (247, 248, 249): return self.ref(RObj('env', self.strs() and []))
        if t == 4:
            self.int(); o = self.ref(RObj('env', [])); self.item(); fr, h, a = self.item(), self.item(), self.item()
            for q in [fr] + (h.val if h.kind == 'list' else []):
                if q.kind == 'pairlist': o.val += q.val
            o.attr = self.attrs(a); return o
        if t == 9:
            n = self.int(); s = None if n == -1 else self.raw(n)
            if s is not None and self.ascii: s = re.sub(rb'\\([0-7]{1,3}|.)', lambda m: bytes([int(m[1], 8)]) if m[1][:1].isdigit() else {b'n': b'\n', b't': b'\t', b'r': b'\r', b'v': b'\v', b'b': b'\b', b'f': b'\f', b'a': b'\a'}.get(m[1], m[1]), s)
            if at: self.item()
            return RObj('char', None if s is None else s.decode('utf-8' if not fl >> 12 & 4 else 'latin-1', 'replace'))
        if t == 238:
            info, st, a = self.item(), self.item(), self.attrs(self.item()); c = info.val[0][1].val
            if c in ('compact_intseq', 'compact_realseq'): n, s, d = st.val[:3]; return RObj('num', s + d * np.arange(int(n)), a)
            if c == 'deferred_string': x = st.val[0][1]; return RObj('str', np.array(['%.15g' % v for v in x.val], object), a)
            if c.startswith('wrap_'): x = st.val[0] if st.kind == 'list' else st.val[0][1]; return RObj(x.kind, x.val, a or x.attr)
            raise ValueError(f'R ALTREP class {c}')
        if t in (10, 13):
            v = self.vec(self.length(), 'i4'); o = RObj('lgl' if t == 10 else 'num', np.where(v == NA_INT, np.nan, v.astype(float)))
        elif t == 14: o = RObj('num', self.vec(self.length(), 'f8'))
        elif t == 15: v = self.vec(2 * self.length(), 'f8'); o = RObj('cplx', v[::2] + 1j * v[1::2])
        elif t == 16: o = RObj('str', np.array([self.item().val for _ in range(self.length())] + [None], object)[:-1])
        elif t in (19, 20): o = RObj('list', [self.item() for _ in range(self.length())])
        elif t == 24:
            n = self.length(); o = RObj('raw', [self.raw(1) for _ in range(n)] if self.ascii else self.raw(n))
        elif t == 25: o = RObj('s4')
        elif t in (22, 23):
            o = self.ref(RObj('ptr'));
            if t == 22: self.item(); self.item()
        elif t in (7, 8): self.raw(self.int()); o = RObj('builtin')
        elif t == 21: n = self.int(); self.reps = [None] * n; o = self.bc()
        else: raise ValueError(f'R object type {t}')
        if at: o.attr = self.attrs(self.item())
        return o
    def bc(self):                                                     # compiled functions: parsed only to get past them
        self.item()
        for _ in range(self.int()):
            t = self.int()
            if t == 21: self.bc()
            elif t in (6, 2, 244, 243, 240, 239): self.lang(t)
            else: self.item()
        return RObj('function')
    def lang(self, t):
        while True:
            if t == 243: self.int(); return
            if t not in (244, 6, 2, 240, 239): self.item(); return
            if t == 244: self.int(); t = self.int()
            if t in (240, 239): self.item()
            self.item(); self.lang(self.int()); t = self.int()

def _open(path):
    b = open(path, 'rb').read()
    for _ in range(2):
        if b[:2] == b'\x1f\x8b': b = gzip.decompress(b)
        elif b[:6] == b'\xfd7zXZ\0' or b[:3] == b'\x5d\0\0': b = lzma.decompress(b)
        elif b[:3] == b'BZh': b = bz2.decompress(b)
    return b

def r_load(path):
    """{object name: RObj}. A single saveRDS object is named 'data'."""
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000)); b = _open(path)
    if re.match(rb'RD[XAB][23]\n', b): o = _R(b, 5).item(); return {k: v for k, v in o.val if k} if o.kind == 'pairlist' else {}
    return {'data': _R(b, 0).item()}

def r_tables(path, limit=400):
    out = {}; seen = set()
    def names(o): n = o.attr.get('names'); return list(n.val) if n is not None and n.kind == 'str' else []
    def colval(o):
        lv = o.attr.get('levels')
        if lv is not None and lv.kind == 'str' and o.kind == 'num': return np.array([None if not np.isfinite(i) else lv.val[int(i) - 1] for i in o.val] + [None], object)[:-1]
        return o.val if o.kind in ('num', 'lgl', 'str') else np.array([])
    def walk(name, o, d):
        if len(out) >= limit or d > 7 or id(o) in seen: return
        seen.add(id(o)); c = o.attr.get('class'); cl = set(c.val) if c is not None and c.kind == 'str' else set(); nm = names(o)
        if o.kind == 'list' and 'data.frame' in cl:
            rn = o.attr.get('row.names'); C = []
            if rn is not None and rn.kind == 'str': C.append(('', rn.val))
            for k, v in zip(nm, o.val):
                dm = v.attr.get('dim')
                if v.kind == 'list' or dm is not None: walk(f'{name}${k}', v, d + 1)
                else: C.append((k, colval(v)))
            put(out, name, sheet(C)); return
        if o.kind in ('num', 'lgl') and not {'factor'} & cl:
            dm = o.attr.get('dim'); dn = o.attr.get('dimnames')
            if dm is not None and len(dm.val) > 1 and np.prod(dm.val) == len(o.val):
                q = [list(x.val) if x.kind == 'str' else None for x in dn.val] if dn is not None and dn.kind == 'list' else [None, None]
                matrix(out, name, o.val.reshape([int(x) for x in dm.val], order='F'), q[0], q[1])
            elif len(o.val) >= 3: matrix(out, name, o.val, nm or None)
            return
        if o.kind == 'cplx' and len(o.val) >= 3: put(out, name, sheet([(name + ' (real)', o.val.real), (name + ' (imag)', o.val.imag)])); return
        if o.kind == 'list':
            for i, v in enumerate(o.val): walk(f'{name}${nm[i]}' if i < len(nm) and nm[i] else f'{name}[[{i + 1}]]', v, d + 1)
        elif o.kind in ('env', 'pairlist'):
            for k, v in o.val:
                if k: walk(f'{name}${k}', v, d + 1)
        if o.kind in ('s4', 'env'):
            for k, v in o.attr.items():
                if k != 'class': walk(f'{name}@{k}', v, d + 1)
    for k, v in r_load(path).items(): walk(k, v, 0)
    return out

# ---------------------------------------------------------------- MATLAB .fig
class _NS: pass
def _h5(path):
    """MATLAB v7.3 file -> nested objects like scipy's struct_as_record=False."""
    import h5py
    with h5py.File(path, 'r') as f:
        def conv(d, depth=0):
            if depth > 40: return None
            if isinstance(d, h5py.Group):
                ks = list(d.keys()); n = max((d[k].size for k in ks if isinstance(d[k], h5py.Dataset) and d[k].dtype == h5py.ref_dtype and 'MATLAB_class' not in d[k].attrs), default=0)
                if n:                                                  # struct array: one reference per element
                    L = []
                    for i in range(n): o = _NS(); [setattr(o, k, conv(f[d[k][()].ravel()[i]], depth + 1)) for k in ks]; L.append(o)
                    return np.array(L + [None], object)[:-1]
                o = _NS(); [setattr(o, k, conv(d[k], depth + 1)) for k in ks]; return o
            c = d.attrs.get('MATLAB_class', b'').decode()
            if 'MATLAB_empty' in d.attrs: return '' if c == 'char' else np.array([])
            v = d[()]
            if d.dtype == h5py.ref_dtype: return np.array([conv(f[r], depth + 1) for r in np.ravel(v)] + [None], object)[:-1]
            if c == 'char': return ''.join(map(chr, np.ravel(v.T, order='F')))
            v = np.squeeze(np.asarray(v).T); return v.item() if v.ndim == 0 else v
        return {k: conv(f[k]) for k in f.keys() if k.startswith('hgS')}

def _items(x): return [] if x is None else [q for q in np.atleast_1d(x).ravel() if hasattr(q, 'properties')] if not hasattr(x, 'properties') else [x]
def _str(x): return re.sub(r'\s+', ' ', ' '.join(_str(q) for q in x) if isinstance(x, (np.ndarray, list, tuple)) else x if isinstance(x, str) else '').strip()

def _objects(path):
    """[(class, {property: value})] from the object section of a .fig (newer chart types are only stored there)."""
    import io; from scipy.io import loadmat
    w = loadmat(path).get('__function_workspace__')
    if w is None or w.size < 200: return []
    w = w.tobytes(); b = bytearray(b'MATLAB 5.0 MAT-file'.ljust(124) + w[:4] + w[8:])
    if b[168:176] != b'\x01' + bytes(7): return []
    b[168:176] = b'\x01\0\x01\0A\0\0\0'                             # the variable has an empty name, which scipy will not parse
    v = loadmat(io.BytesIO(bytes(b)))['A']; C = v['MCOS'][0, 0][0]['arr'].ravel(); B = C[0].tobytes(); h = struct.unpack('<8I', B[:32]); U = lambda i, j: np.frombuffer(B[i:j], np.uint32)
    if not 2 <= h[0] <= 4: return []
    names = [x.decode('utf-8', 'replace') for x in B[40:h[2]].split(b'\0')[:h[1]]]; nm = lambda i: names[i - 1] if i else ''
    cls = U(h[2], h[3])[:(h[3] - h[2]) // 16 * 4].reshape(-1, 4); obj = U(h[4], h[5])[:(h[5] - h[4]) // 24 * 6].reshape(-1, 6)
    def blocks(i, j):
        q = U(i, j); k = 0; L = []
        while k < len(q): n = int(q[k]); L.append(q[k + 1:k + 1 + 3 * n].reshape(-1, 3)); k += 1 + 3 * n; k += k % 2
        return L
    P = {4: blocks(h[5], h[6]), 3: blocks(h[3], h[4])}; out = []
    for o in obj[1:]:
        t = P[4][o[4]] if o[4] and o[4] < len(P[4]) else P[3][o[3]] if o[3] and o[3] < len(P[3]) else []; d = {}
        for n, f, i in t: d[nm(n)] = C[i + 2] if f == 1 and i + 2 < len(C) else nm(i) if f == 0 else bool(i)
        out.append((nm(cls[o[0]][1]), d))
    return out
_DATA = {'XData': 'x', 'YData': 'y', 'ZData': 'z', 'CData': 'c', 'Data': 'data', 'BinEdges': 'edges', 'BinCounts': 'counts', 'YNegativeDelta': 'err-', 'YPositiveDelta': 'err+', 'ColorData': 'c', 'SizeData': 'size'}
def _new_charts(path, out):
    have = {v[1].tobytes() for s in out.values() for v in s['num'].values()}; k = 0
    for c, d in _objects(path):
        if c in ('Quadrilateral', 'LineStrip', 'TriangleStrip', 'Marker', 'Text'): continue    # drawing primitives, rounded copies of the data
        L = []
        for n, v in d.items():
            q = re.sub(r'(Cache|_I|_IS|_)$', '', n); v = np.asarray(v)
            if q not in _DATA or v.dtype.kind not in 'fiu' or v.size < 3 or v.ndim > 2 or v.dtype == np.uint32: continue   # uint32 = pointer to another object
            if min(v.shape) > 1:
                F = [x[np.isfinite(x)].tobytes() for x in v.T.astype(float)]
                if v.size >= 12 and 3 not in v.shape and not have.issuperset(F): matrix(out, f'object {k + 1} {c} {q}', v); k += 1; have.update(F)
            else: L.append((f'{c} [{_DATA[q]}]', v.ravel().astype(float)))
        L = [x for x in {n: (n, v) for n, v in L}.values()]; main = [v for n, v in L if not n.endswith(('[x]', '[size]', '[c]'))]
        if main and not all(v[np.isfinite(v)].tobytes() in have for v in main): k += 1; put(out, f'object {k} {c}', sheet(L)); have.update(v[np.isfinite(v)].tobytes() for v in main)

def fig_tables(path):
    """One sheet per axes (columns: x, y, ... of every curve); images and surfaces get their own sheet."""
    from scipy.io import loadmat
    with open(path, 'rb') as f: v5 = f.read(128)[124:126] != b'\x00\x02'
    if not v5: M = _h5(path)
    else: M = {k: v for k, v in loadmat(path, squeeze_me=True, struct_as_record=False).items() if k.startswith('hgS')}
    out = {}; count = [0]
    def series(o, C, name):
        p = o.properties; lab = _str(getattr(p, 'DisplayName', '')) or _str(getattr(p, 'Tag', '')) or o.type.split('.')[-1]; got = False
        for q, s in (('ZData', 'z'), ('CData', 'c')):
            A = np.asarray(getattr(p, q, np.array([])))
            if A.ndim >= 2 and A.dtype.kind in 'fiu' and A.size >= 12 and not (q == 'CData' and (A.ndim == 3 or got or A.shape[1] == 3)): matrix(out, f'{name} {lab} {q}', A); got = True
        L = []
        for q, s in (('XData', 'x'), ('YData', 'y'), ('ZData', 'z'), ('Data', 'data'), ('LData', 'err-'), ('UData', 'err+'), ('YNegativeDelta', 'err-'), ('YPositiveDelta', 'err+'), ('SizeData', 'size'), ('BinCounts', 'counts'), ('BinEdges', 'edges'), ('Values', 'values')):
            v = np.asarray(getattr(p, q, np.array([])))
            if v.ndim == 1 and v.size >= 3 and v.dtype.kind in 'fiu': L.append((f'{lab} [{s}]', v))
        if any(not n.endswith(('[x]', '[size]')) for n, _ in L): C += L
    def walk(o, ax, C):
        t = str(getattr(o, 'type', '')); p = o.properties
        if t.endswith('axes') and 'legend' not in t and 'colorbar' not in t:
            count[0] += 1; T = [_str(getattr(k.properties, 'String', '')) for k in _items(getattr(o, 'children', None)) if k.type == 'text']; T += [_str(getattr(getattr(p, q, None), 'String', '')) for q in ('Title', 'XLabel', 'YLabel')]
            ax = f'axes {count[0]}'; D = []; [walk(k, ax, D) for k in _items(getattr(o, 'children', None))]
            if D: s = sheet(D); s['txt'] = [(0, j, x) for j, x in enumerate([x for x in dict.fromkeys(T) if x], 1)] + s['txt']; put(out, ax, s)
            return
        if ax and t != 'text':
            n = len(C); series(o, C, ax)
            if len(C) > n: return                                     # parts of a chart (caps, markers) repeat its own data
        for k in _items(getattr(o, 'children', None)): walk(k, ax, C)
    for v in M.values():
        for o in _items(v): walk(o, None, [])
    if v5:
        try: _new_charts(path, out)
        except Exception as ex:
            if not out: raise ValueError(f'object section not readable: {ex}')
    if not out and not M: raise ValueError('no figure structure inside')
    return out

def read(path):
    e = path.lower().rsplit('.', 1)[-1]
    return fig_tables(path) if e == 'fig' else r_tables(path)
EXT = ('fig', 'rds', 'rda', 'rdata')
