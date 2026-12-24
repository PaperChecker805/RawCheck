"""Write a small stand-alone script that lets anyone confirm a hit without our program."""
import ast, json, math, os, re
import numpy as np, rnd_other as O
_FN = {'NumPy/MATLAB rand': 'np.random.RandomState({s}).random_sample({n})', 'NumPy randn': 'np.random.RandomState({s}).standard_normal({n})', 'NumPy default_rng normal': 'np.random.default_rng({s}).standard_normal({n})',
       'NumPy default_rng uniform': 'np.random.default_rng({s}).random({n})', 'Python random': '(lambda p: np.array([p.random() for _ in range({n})]))(random.Random({s}))', 'Python gauss': '(lambda p: np.array([p.gauss(0, 1) for _ in range({n})]))(random.Random({s}))',
       'MATLAB rand': 'np.random.RandomState({m}).random_sample({n})', 'MATLAB exprnd': '-np.log(np.random.RandomState({m}).random_sample({n}))', 'MATLAB randn': 'ml_randn({m}, {n})'}
_R = {'R runif': 'runif({n})', 'R rnorm': 'rnorm({n})', 'R rexp': 'rexp({n})'}
_M = {'MATLAB rand': 'rand({n},1)', 'MATLAB randn': 'randn({n},1)', 'MATLAB exprnd': '-log(rand({n},1))', 'NumPy/MATLAB rand': 'rand({n},1)'}
_S = {'Stata 14 runiform': 'runiform()', 'Stata 13 uniform': 'uniform()', 'Stata 14 runiform (as normal)': 'invnormal(runiform())', 'Stata 13 uniform (as normal)': 'invnormal(uniform())'}
def source(*names):
    """the text of functions in rnd_other.py; that file also travels inside the exe"""
    t = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rnd_other.py'), encoding='utf-8').read(); return '\n'.join(ast.get_source_segment(t, n) for n in ast.parse(t).body if isinstance(n, ast.FunctionDef) and n.name in names) + '\n'
def split(name):
    if name.endswith(' default'): return name[:-8], 5489
    if ' seed ' in name: a, s = name.rsplit(' seed ', 1); return a, int(s)
    return name, None
def scripts(h, v, where, other=None):
    """h: a hit from scan.find_all, v: the whole column, other: the second column when the difference of two was compared. Returns {file extension: script}."""
    name = re.sub(r' \[.*', '', h['stream']); form = re.search(r'\[(skip|lag) (\d+)\]', h['stream']); fam, s = split(name); a, L, st, off = h['first'], h['rows'], h['step'], h['offset']; how = h.get('how'); step = how in ('back', 'mean'); sel = h.get('at'); L = min(L, 1200) if how == 'filter' else L; y = [float(x) for x in np.asarray(v, float)[a:a + L + step]]; srt = how == 'sorted'; i0 = off if srt else off + a * st; n = i0 + (L - 1) * st + 1; num = '[' + ', '.join(repr(x) for x in y) + ']'; out = {}; f = dict(s=s, n=n, m=5489 if s == 0 else s)
    head = f'{where}, rows {a + 1}-{a + L + step} of the column, against {name}, number {i0 + 1} onward' + (f', every {st}th' if st > 1 else '') + (', both sorted' if srt else '')
    if fam in _FN:
        need = 'import math\n' + source('_zig', 'ml_randn') if fam == 'MATLAB randn' else ''; k = int(form[2]) if form else 0; e = _FN[fam].format(s='s', n='n', m='(5489 if s == 0 else s)')
        if form and form[1] == 'lag': body = f'n += {k}; x = {e}; return x[{k}:] - x[:-{k}]          # each number minus the one {k} places earlier'
        elif form and fam.startswith('NumPy'): body = f"r = np.random.RandomState(s); r.randint(0, 2**32, {k}, dtype=np.uint32); return r.{'standard_normal' if fam == 'NumPy randn' else 'random_sample'}(n)          # {k} draws were used for something else before"
        elif form: body = f"p = random.Random(s); [p.getrandbits(32) for _ in range({k})]; return np.array([p.{'random()' if fam == 'Python random' else 'gauss(0, 1)'} for _ in range(n)])          # {k} draws were used for something else before"
        else: body = f'return {e}'
        work = f'y = y[1:] - {h["c"]!r} * y[:-1]          # take away the share of the number before' if how == 'back' else f'y = np.diff(y)          # a moving average of {h["k"]} random numbers changes by (x[t] - x[t - {h["k"]}]) / {h["k"]} in each step' if how == 'mean' else f'y = y - np.array({[float(x) for x in np.asarray(other, float)[a:a + L]]!r})          # minus the other column' if how == 'pair' else ''
        if how == 'filter':
            out['py'] = f'''# {head}
# needs only numpy. The numbers are a slow curve plus random numbers that went through a smoothing filter; the filter is worked out from the data
import random
import numpy as np
{need}
def stream(s, n):
    {body}

y = np.array({num}); n = len(y); first, L = {off}, {min(40, L // 12)}
slow = np.cos(np.outer(np.arange(n) + .5, np.arange({max(4, L // 60)})) * np.pi / n)          # the slow curve
def compare(s):
    z = stream(s, first + n + L + 1); z = z - z.mean(); at = first + np.arange(n)[:, None] + np.arange(-L, L + 1); Z = np.where(at >= 0, z[np.maximum(at, 0)], 0)          # every point with its {2 * min(40, L // 12) + 1} random numbers around it
    left = lambda M: ((y - M @ np.linalg.lstsq(M, y, rcond=None)[0]) ** 2).sum(); return 1 - left(np.column_stack([slow, Z])) / left(slow)

print('share of the jitter explained by seed {s}:', round(compare({s}), 5)); print('any numbers would explain about', round((2 * L + 1) / n, 3))
for s in range({s} + 1, {s} + 11): print('seed', s, 'for comparison:', round(compare(s), 3))
'''
            return out
        out['py'] = f'''# {head}
# needs only numpy
import random
import numpy as np
{need}
def stream(s, n):
    {body}

y = np.array({num})
{work}
{f'keep = {sel}; y = y[keep]          # the other rows stand at a limit and say nothing' if sel else ''}
w = 12; D = np.linalg.qr(np.vander(np.arange(w) / w, 3))[0]     # compare in stretches of 12 rows, each without its own trend
def res(x): return x - D @ (D.T @ x)
def compare(s, show=False):
    z = stream(s, {n})[{i0}::{st}][{'keep' if sel else ':len(y)'}]
    if len(y) >= 24 and not {srt}:
        P = [(res(y[i:i + w]), res(z[i:i + w])) for i in range(0, len(y) - w + 1, w)]; r = [a @ b / np.sqrt((a @ a) * (b @ b)) for a, b in P]; k = sum(a @ b for a, b in P) / sum(b @ b for a, b in P)
        if show: print('correlation in each stretch of 12 rows:', np.round(r, 4)); print('size of the random part:', round(k, 6))
        return np.mean(r)
    q = np.sort(y) if {srt} else y; z = np.sort(z){"[::-1]" if srt and h["slope"] < 0 else ""} if {srt} else z; k, c = np.polyfit(z, q, 1)
    if show: print('value =', c, '+', k, '* random number'); print('largest difference', np.abs(q - c - k * z).max())
    return np.corrcoef(q, z)[0, 1]

print('seed {s}: correlation', compare({s}, True))
{'' if srt else f"for s in range({s} + 1, {s} + 11): print('seed', s, 'for comparison:', round(compare(s), 3))"}
'''
    if form or how in ('back', 'mean', 'pair', 'filter', 'cut'): return out
    tail = 'r <- cor(y, z); print(r); print(coef(lm(y ~ z)))' if L < 24 or srt else 'k <- (seq_along(y) - 1) %/% 12\nprint(sapply(split(seq_along(y), k), function(i) if (length(i) > 4) cor(resid(lm(y[i] ~ poly(i, 2))), resid(lm(z[i] ~ poly(i, 2)))) else NA))'
    if fam in _R: out['R'] = f'# {head}\ny <- c({num[1:-1]})\nset.seed({s}); z <- {_R[fam].format(n=n)}[seq({i0 + 1}, by = {st}, length.out = length(y))]\n' + ('y <- sort(y); z <- sort(z)\n' if srt else '') + tail + '\n'
    if fam in _M: out['m'] = f"% {head}\ny = {num}';\nrng({s if s != 5489 else 0}, 'twister'); z = {_M[fam].format(n=n)}; z = z({i0 + 1}:{st}:end); z = z(1:numel(y));\n" + ('y = sort(y); z = sort(z);\n' if srt else '') + ("disp(corrcoef(y, z)); disp(polyfit(z, y, 1))\n" if L < 24 or srt else "for i = 1:12:numel(y)-11, k = i:i+11; t = (1:12)'; a = y(k) - polyval(polyfit(t, y(k), 2), t); b = z(k) - polyval(polyfit(t, z(k), 2), t); c = corrcoef(a, b); fprintf('rows %d-%d  r = %.4f\\n', k(1), k(end), c(1,2)); end\n")
    if fam in _S: out['do'] = f'* {head}\nclear\nset obs {n}\nset seed {s}\ngenerate double z = {_S[fam]}\nkeep if _n >= {i0 + 1}\ngenerate double y = .\n' + '\n'.join(f'replace y = {x!r} in {i + 1}' for i, x in enumerate(y)) + '\ncorrelate y z\nregress y z\n'
    if fam.startswith('SAS'): e = f'ranuni({s})'; out['sas'] = f"/* {head} */\ndata z; do i = 1 to {n}; z = {'probit(' + e + ')' if 'normal' in fam else e}; if i >= {i0 + 1} then output; end; run;\ndata y; input y @@; datalines;\n{' '.join(repr(x) for x in y)}\n;\ndata a; merge y z; run;\nproc corr data=a; var y z; run;\n"
    if fam == 'Excel VBA Rnd': out['vbs'] = f"' {head}\n' run with: cscript this_file.vbs\ny = Array({', '.join(repr(x) for x in y)})\n" + (f'Rnd -1 : Randomize {s}\n' if s is not None else '') + f"For i = 1 To {i0} : t = Rnd : Next\nFor i = 0 To UBound(y) : r = Rnd : WScript.Echo y(i) & vbTab & r & vbTab & ({h['intercept']!r} + ({h['slope']!r}) * r) : Next\n"
    return out
