"""English for everything the program itself says. The page and the program share one table, web/en.txt: one line per sentence, "Chinese => English", with {} for the parts that change."""
import os, re, threading
_lock = threading.RLock()                                                              # _tr marks a sentence while it works on it: another thread must not see that mark
Z = re.compile('[一-鿿]'); EN = [False]; _E = {}; _P = []; _C = {}
def load(path):
    _E.clear(); _P.clear(); _C.clear()
    for l in open(path, encoding='utf-8') if os.path.exists(path) else ():
        l = l.rstrip('\r\n')
        if ' => ' not in l or l.startswith('#'): continue
        for x, y in forms(*(q.replace('\\n', '\n') for q in l.split(' => ', 1))):
            if '{}' not in x: _E.setdefault(x, y); continue
            L = x.split('{}'); _P.append((max(L, key=len), re.compile(''.join(re.escape(q) + ('' if n == len(L) - 1 else r'(.*)' if n == len(L) - 2 and not L[-1] else r'([^”]*)' if q[-1:] == '“' and L[n + 1][:1] == '”' else r'([^。；：\n]*?[。：]?)') for n, q in enumerate(L)) + r'\Z', re.S), y, sum(map(len, L))))          # a column name in quotation marks may hold anything
    _P.sort(key=lambda p: -p[3])
def forms(a, b):
    """The sentence as given, and without a comma in front or a stop behind: sentences are taken apart at those."""
    a, b = a.strip(' \n'), b.strip('\n'); yield a, b
    c, d = a, b
    if c[:1] in '，；：' and d.lstrip()[:1] in ',;:': c, d = c[1:], d.lstrip()[1:].lstrip(); yield c, d
    if len(c) > 1 and c[-1] in '。；：，' and d.rstrip()[-1:] in '.;:,': yield c[:-1], d.rstrip()[:-1]
def put(b, G):
    G = [(_tr(g) or g) if g else '' for g in G]; n = [-1]
    def f(m):
        if m[1]: return G[int(m[1]) - 1]
        n[0] += 1; return G[n[0]]
    return re.sub(r'\{(\d*)\}', f, b)
STOPS = (('\n', '\n'), ('。', '. '), ('；', '; '), ('：', ': '), ('，', ', '), ('、', ', '), ('  ', '  '))
def _tr(s, deep=0):
    """English, or None if some part of it is not in the table."""
    if not Z.search(s): return s
    k = s.strip()
    if k in _C: return _C[k]
    r = _E.get(k)
    if r is None:
        part = None; _C[k] = None                                                       # (a sentence inside itself is not tried again)
        for lit, p, b, _ in _P:
            if lit in k and (m := p.match(k)):
                x = put(b, m.groups()); full = not Z.search(x); part = x if part is None or full and Z.search(part) else part
                if full and not any(g and re.search('[，；。]', g) for g in m.groups()): r = x; break          # otherwise taking it apart may read better
        if r is None and deep < 40: x = _parts(k, deep); r = x if x and not Z.search(x) else part or x
    if len(_C) > 20000: _C.clear()
    _C[k] = r; return r
def _parts(k, deep):
    dirty = None
    for d, e in STOPS:
        i = k.find(d)
        while 0 <= i < len(k) - len(d):
            a = _tr(k[:i], deep + 1) if k[:i].strip() else ''; b = None if a is None else _tr(k[i + len(d):], deep + 1)
            if b is not None:
                a = a.rstrip(); x = (a.rstrip('.') if d == '。' else a) + (e if a or d == '\n' else '') + b.lstrip(' ')
                if not Z.search(x): return x
                dirty = dirty or x
            i = k.find(d, i + 1)
    m = re.fullmatch(r'(.+)（([^（）]+)）(.*)', k, re.S); a = m and [_tr(x, deep + 1) if x else '' for x in m.groups()]
    if a and None not in a: return f'{a[0]} ({a[1]}){a[2]}'
    z = {'。': '.', '；': ';', '：': ':', '，': ','}.get(k[-1]); q = _tr(k[:-1], deep + 1) if z and len(k) > 1 else None
    return q.rstrip('.') + z if q else dirty
# names that the program itself gives to what it reads from a PDF. They can turn up inside any sentence
NAMES = ((re.compile(r'散点(\d+) ([横纵])坐标'), lambda m: f'scatter {m[1]} {"x" if m[2] == "横" else "y"} values'), (re.compile(r'曲线(\d+)(?: 第(\d+)段（往([左右])）)?'), lambda m: f'curve {m[1]}' + (f' part {m[2]} (going {"right" if m[3] == "右" else "left"})' if m[2] else '')), (re.compile(r'第(\d+)页(?: 表(\d+))?'), lambda m: f'page {m[1]}' + (f' table {m[2]}' if m[2] else '')), (re.compile(r'(?<![\w一-鿿])正文\.pdf'), lambda m: 'Article.pdf'))
def names(s):
    for p, f in NAMES: s = p.sub(f, s)
    return s
MARKS = ((re.compile(r' *（'), ' ('), (re.compile(r'）(?=\w)'), ') '), (re.compile('）'), ')'), (re.compile(r'[，、](?=\S)'), ', '), (re.compile('[，、]'), ','), (re.compile(r'；(?=\S)'), '; '), (re.compile('；'), ';'), (re.compile(r'：(?=\S)'), ': '), (re.compile('：'), ':'), (re.compile(r'。(?=[^\s”")])'), '. '), (re.compile('。'), '.'), (re.compile(r'(^|\n) \('), r'\1('))
def marks(s):
    """English punctuation in an English text"""
    for p, r in MARKS: s = p.sub(r, s)
    return s
LINES = re.compile(r'“[^”]*”|（[^（）]*）')                                             # a column name can run over two lines
def to_en(s):
    if not isinstance(s, str): return s
    if not Z.search(s): return s if not re.search('[（），；：。、]', s) else marks(s)
    k = LINES.sub(lambda m: m[0].replace('\n', ' '), names(s)); m = re.match(r'[ST]\d+ (?=.*[一-鿿])', k, re.S); a = m[0] if m else ''; k = k[len(a):]          # the number of the table stands in front of the sentence
    if not Z.search(k): return marks(a + k)
    with _lock: r = _tr(k)
    r = a + (k if r is None else r); return r if Z.search(r) else marks(r)
def whole(s):
    """English, or None when any Chinese would be left in it"""
    r = to_en(s); return None if Z.search(r or '') else r
def T(s, en=None): return to_en(s) if (EN[0] if en is None else en) else s                # en: the language of the document if it is not that of the window
FIT = lambda s: re.sub('减掉曲线，', '减掉拟合曲线，', re.sub('平滑的曲线|平缓走势', '拟合曲线', s or ''))                      # what earlier versions called it
def evidence(e, en=None):
    """One piece of evidence for display, in English if that is the language."""
    if e.get('kind') == '随机数': e = dict(e, text=FIT(e.get('text')), **({'plots': [dict(p, name=FIT(p.get('name'))) for p in e['plots']]} if e.get('plots') else {}))
    if EN[0] if en is None else en: e = dict(e, loc=to_en(e.get('loc') or ''), title=to_en(e.get('title') or ''), text=to_en(e.get('text') or ''), **({'plots': [dict(p, name=to_en(p.get('name') or '')) for p in e['plots']]} if e.get('plots') else {}), **({'pics': [dict(p, name=to_en(p.get('name') or '')) for p in e['pics']]} if e.get('pics') else {}), **({'sheet': to_en(e['sheet'])} if e.get('sheet') else {}), **({'scripts': {k: script(v) for k, v in e['scripts'].items()}} if e.get('scripts') else {}))
    return e
def script(t):
    """The scripts are in English in any case; only their first line names the file and the page."""
    a, b, c = (t or '').partition('\n'); return names(a) + b + c
def figure(f, en=None, t=None):
    """A comparison figure in English. t: what turns one text into English; every text of the figure goes through it."""
    if not f or not (t or (EN[0] if en is None else en)): return f
    t = t or to_en; return dict(f, src=t(f.get('src') or ''), panels=[dict(p, t=t(p['t']), **({k: t(p[k]) for k in ('x', 'y', 'note') if p.get(k)}), **({'s': [dict(q, name=t(q.get('name') or '')) for q in p['s']]} if p.get('s') else {}), **({'bands': [[a, b, t(n)] for a, b, n in p['bands']]} if p.get('bands') else {}), **({'table': [[t(c) if isinstance(c, str) else c for c in r] for r in p['table']]} if p.get('table') else {})) for p in f['panels']])
def page(h, en=None): return re.sub(r'>([^<>]*[一-鿿][^<>]*)<', lambda m: '>' + to_en(m[1]) + '<', h) if (EN[0] if en is None else en) else h      # the text of a report page
SUP = str.maketrans('-0123456789', '⁻⁰¹²³⁴⁵⁶⁷⁸⁹')
def luck(p, sure=-3):
    """p: log10 of the probability that a match is chance. In words, with the lottery (1 in 17,721,088) for scale. Above `sure` it may be a coincidence."""
    p = float(p); p = 0 if p != p else round(max(p, -300)); k = int(-p / 7.2485); x = f'碰巧对上的概率约 10{str(p).translate(SUP)}'
    if p > sure: return f'有可能是巧合（{x}）'
    return f'几乎不可能是巧合（{x}，比连中 {k} 次双色球一等奖还难）' if k > 1 else f'几乎不可能是巧合（{x}）' if p <= -7 else f'不像是巧合（{x}）' if p <= -3 else f'有可能是巧合（{x}）'
def match(where, stream, first, step, ordered, n, r, slope):
    """What it means that a column follows a stream of random numbers, for readers who do not know statistics."""
    return f'{where}：这些数可以看成“一条拟合曲线，加上上下的小抖动”。减掉拟合曲线，剩下的抖动和 {stream} 的随机数{"一模一样" if float(r) >= .99995 else "几乎一样"}：从第 {first} 个数开始，{n} 个都对得上，每个数都乘了 {float(slope):.4g}（相似度 {float(r):.5f}，1 就是完全一样{f"，每 {step} 个取 1 个" if int(step) > 1 else ""}{"，两边都先从小到大排好再比" if ordered else ""}）。'
def worked(how, where, stream, first, n, r, c=0, k=0):
    """The same for random numbers that were worked on before they were plotted."""
    a = '一模一样' if abs(float(r)) >= .99995 else '几乎一样'; t = f'从第 {first} 个数开始，{n} 个都对得上（相似度 {abs(float(r)):.5f}，1 就是完全一样）。'
    if how == 'pair': return f'{where}：把这两列相减，得到的数和 {stream} 里两段随机数的差{a}：{t}也就是说，这几次重复之间的差别是用随机数加出来的。'
    if how == 'mean': return f'{where}：这条曲线的抖动，是把随机数每 {k} 个取一次平均得到的。照样平均以后，和 {stream} 的随机数{a}：{t}'
    if float(c) == 1: return f'{where}：除了拟合曲线，上下的抖动是一步步累加出来的，每一步加一个随机数。把相邻两个数相减，得到的数和 {stream} 的随机数{a}：{t}'
    return f'{where}：除了拟合曲线，每一处抖动都等于上一处的 {float(c):.4g} 倍，再加一个随机数。把上一处的影响减掉，剩下的和 {stream} 的随机数{a}：{t}'
def filtered(where, stream, first, n, share): return f'{where}：这条曲线等于一条拟合曲线，加上平滑过的随机数。把 {stream} 的随机数从第 {first} 个起照样平滑，和论文里的抖动{"一模一样" if share > .9999 else "几乎一样"}：{n} 个点的上下抖动，有 {int(share * 10000) / 100:g}% 都能用它解释。'
def cut(where, stream, first, n, stuck, r, ends): return f'{where}：这些数等于 {stream} 的随机数乘一个系数、再加一个数，超出上下限的，都写成了 {" 或 ".join(f"{e:g}" for e in ends)}。没碰到上下限的 {n} 个数，从第 {first} 个随机数开始都对得上（相似度 {abs(float(r)):.5f}，1 就是完全一样）；停在上下限的 {stuck} 个，按随机数算本来就该超出去。'
def left_out(k): return f'有 {k} 行停在上限或下限，没有拿来比。'
def swap(s, r, n): return f'换成后面 {n} 个种子再比，都对不上：种子 {s} 的相似度只有 {r[0]:.2f}，最像的一个也只有 {max(r):.2f}。'
OLD = re.compile(r'(\S+（.*?）第 \d+–\d+ 行.*?)，去掉平缓的走势后，等于 (.+?) 的第 (\d+) 个数起(?:、每 (\d+) 个取 1 个)?(（两边都排序后比较）)?，共 (\d+) 个数，相关系数 ([\d.]+)，系数 (-?[\d.e+-]+?)。')
def reword(s): return OLD.sub(lambda m: match(m[1], m[2], m[3], m[4] or 1, m[5], m[6], m[7], m[8]), re.sub(r'碰巧这样的(?:次数|概率)约 10 的 (-?\d+) 次方', lambda m: luck(int(m[1])), s))      # results saved by earlier versions
