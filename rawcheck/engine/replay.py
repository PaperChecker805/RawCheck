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
def scripts(h, v, where):
    """h: a hit from scan.find_all, v: the whole column. Returns {file extension: script}."""
    fam, s = split(h['stream']); a, L, st, off = h['first'], h['rows'], h['step'], h['offset']; y = [float(x) for x in np.asarray(v, float)[a:a + L]]; srt = h.get('how') == 'sorted'; i0 = off if srt else off + a * st; n = i0 + (L - 1) * st + 1; num = '[' + ', '.join(repr(x) for x in y) + ']'; out = {}; f = dict(s=s, n=n, m=5489 if s == 0 else s)
    head = f'{where}, rows {a + 1}-{a + L} of the column, against {h["stream"]}, number {i0 + 1} onward' + (f', every {st}th' if st > 1 else '') + (', both sorted' if srt else '')
    if fam in _FN:
        need = 'import math\n' + source('_zig', 'ml_randn') if fam == 'MATLAB randn' else ''
        out['py'] = f'''# {head}
# needs only numpy
import random
import numpy as np
{need}
y = np.array({num})
z = {_FN[fam].format(**f)}[{i0}::{st}][:len(y)]
{"y, z = np.sort(y), np.sort(z)" + ("[::-1]" if h["slope"] < 0 else "") if srt else ""}
w = 12; t = np.arange(w); D = np.linalg.qr(np.vander(t / w, 3))[0]     # compare in stretches of 12 rows, each without its own trend
def res(x): x = x - D @ (D.T @ x); return x
if len(y) >= 24 and not {srt}:
    P = [(res(y[i:i + w]), res(z[i:i + w])) for i in range(0, len(y) - w + 1, w)]; r = [a @ b / np.sqrt((a @ a) * (b @ b)) for a, b in P]; k = sum(a @ b for a, b in P) / sum(b @ b for a, b in P)
    print('correlation in each stretch of 12 rows:', np.round(r, 4)); print('size of the random part:', round(k, 6))
else:
    k, c = np.polyfit(z, y, 1); print('correlation', np.corrcoef(y, z)[0, 1]); print('value =', c, '+', k, '* random number'); print('largest difference', np.abs(y - c - k * z).max())
'''
    tail = 'r <- cor(y, z); print(r); print(coef(lm(y ~ z)))' if L < 24 or srt else 'k <- (seq_along(y) - 1) %/% 12\nprint(sapply(split(seq_along(y), k), function(i) if (length(i) > 4) cor(resid(lm(y[i] ~ poly(i, 2))), resid(lm(z[i] ~ poly(i, 2)))) else NA))'
    if fam in _R: out['R'] = f'# {head}\ny <- c({num[1:-1]})\nset.seed({s}); z <- {_R[fam].format(n=n)}[seq({i0 + 1}, by = {st}, length.out = length(y))]\n' + ('y <- sort(y); z <- sort(z)\n' if srt else '') + tail + '\n'
    if fam in _M: out['m'] = f"% {head}\ny = {num}';\nrng({s if s != 5489 else 0}, 'twister'); z = {_M[fam].format(n=n)}; z = z({i0 + 1}:{st}:end); z = z(1:numel(y));\n" + ('y = sort(y); z = sort(z);\n' if srt else '') + ("disp(corrcoef(y, z)); disp(polyfit(z, y, 1))\n" if L < 24 or srt else "for i = 1:12:numel(y)-11, k = i:i+11; t = (1:12)'; a = y(k) - polyval(polyfit(t, y(k), 2), t); b = z(k) - polyval(polyfit(t, z(k), 2), t); c = corrcoef(a, b); fprintf('rows %d-%d  r = %.4f\\n', k(1), k(end), c(1,2)); end\n")
    if fam in _S: out['do'] = f'* {head}\nclear\nset obs {n}\nset seed {s}\ngenerate double z = {_S[fam]}\nkeep if _n >= {i0 + 1}\ngenerate double y = .\n' + '\n'.join(f'replace y = {x!r} in {i + 1}' for i, x in enumerate(y)) + '\ncorrelate y z\nregress y z\n'
    if fam.startswith('SAS'): e = f'ranuni({s})'; out['sas'] = f"/* {head} */\ndata z; do i = 1 to {n}; z = {'probit(' + e + ')' if 'normal' in fam else e}; if i >= {i0 + 1} then output; end; run;\ndata y; input y @@; datalines;\n{' '.join(repr(x) for x in y)}\n;\ndata a; merge y z; run;\nproc corr data=a; var y z; run;\n"
    if fam == 'Excel VBA Rnd': out['vbs'] = f"' {head}\n' run with: cscript this_file.vbs\ny = Array({', '.join(repr(x) for x in y)})\n" + (f'Rnd -1 : Randomize {s}\n' if s is not None else '') + f"For i = 1 To {i0} : t = Rnd : Next\nFor i = 0 To UBound(y) : r = Rnd : WScript.Echo y(i) & vbTab & r & vbTab & ({h['intercept']!r} + ({h['slope']!r}) * r) : Next\n"
    return out
