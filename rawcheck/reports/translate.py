"""The language of what leaves the program. A letter and everything attached to it are in one language, that of its reader, whatever language the window and the findings are in.

walk() visits every text that a reader will see: it is used once to collect and once to replace, so no field can be forgotten. stray() finds Chinese that has no place in an English text."""
import json, os, re
import lang
from rawcheck import store
from rawcheck.ai import runner

class Untranslated(RuntimeError): pass
RUN = re.compile(r'[一-鿿]+(?:[\s\d]*[一-鿿]+)*')
def in_english(text): return len(lang.Z.findall(text or '')) < .08 * len(text or '')
def own(p, texts=()):
    """Chinese names that belong to the paper itself: (files and sheets, column names). They stay as they are, because the reader has to find them in the files."""
    N = [x for v in (json.loads(p['meta'] or '{}').get('names') or {}).values() for x in ([v] if isinstance(v, str) else v)] + [r['name'] for r in store.rows('select name from files where paper=?', p['id'])]
    A = {q for x in N for y in re.split(r'[\\/]| / ', x or '') for q in (y, os.path.splitext(y)[0]) if lang.Z.search(lang.names(q)) and q != '正文'}
    B = {x.strip() for t in texts for x in re.findall(r'列名(?:分别)?是“([^”]*)”', t) + re.findall(r'”和“([^”]*)”', t) + re.findall(r'[ST]\d+!(?:[A-Z]{1,3}|#\d+)（([^（）]*)）', t) if lang.Z.search(lang.names(x)) and x != '无列名'}
    return sorted(A, key=len, reverse=True), sorted(B, key=len, reverse=True)
def stray(text, names=((), ())):
    """Chinese in an English text, except names of the paper and blanks 【…】 that the user has to fill in"""
    t = re.sub(r'【[^】]*】', '', text or '')
    for n in names[0]: t = t.replace(n, '')
    for n in names[1]: t = re.sub(r'(["“\'‘(（])\s*' + re.escape(n) + r'\s*(?=["”\'’)）])', r'\1', t)              # a column name, in quotation marks or brackets
    return list(dict.fromkeys(m[0] for m in RUN.finditer(t)))
def walk(P, f):
    """f(text, kind) for every text of an attachment. kind: said (by the AI or the user), quote (what the paper says), made (by the program)"""
    for p in P:
        p['codes'] = [(a, f(b, 'made')) for a, b in p.get('codes') or []]
        for g in p['findings']:
            g['title'] = f(g['title'], 'said'); g['body'] = {k: f(v, 'quote' if k == 'paper_says' else 'said') for k, v in g['body'].items()}; g['fig'] = lang.figure(g.get('fig'), t=lambda s: f(s, 'made'))
            for e in g['evidence']:
                for k in ('text', 'title', 'sheet', 'loc'): e[k] = f(e.get(k) or '', 'made')
                for k in ('plots', 'pics'): e[k] = [dict(q, name=f(q.get('name') or '', 'made')) for q in e.get(k) or []]
                if e.get('scripts'): e['scripts'] = {k: lang.script(v) for k, v in e['scripts'].items()}
    return P

TELL = '''Translate each string into {to} for a letter about the data of a research paper. Plain, neutral, short sentences.
- Keep every number, cell address, file name, sheet name, evidence id (E1), code (S3, P1), formula and unit exactly as it is, with the same digits. Do not turn a number into a word.
- Text that is already in {to} stays word for word. A passage in quotation marks that is in the language of the paper is a quotation: copy it exactly.
- Do not add, soften or strengthen anything.
{more}Output only a JSON array of strings, same length and order as the input.'''
MORE = {True: '''- No Chinese characters and no Chinese punctuation may be left, except in file names, sheet names and column names of the paper. If a column name is Chinese, keep it in quotation marks and add its meaning in brackets.
- A quotation that is given in Chinese is somebody's rendering of the paper, not its wording: translate it without quotation marks.
- 图注 = caption, 补图 = Supplementary Fig., 扩展图 = Extended Data Fig., 第60页 = page 60, 曲线60 = curve 60 (curves read from a PDF, counted by us), 拟合曲线 = fitted curve, 抖动 = jitter.
- S3 表 is our code for a set of data: write "data set S3", never "table S3", which would be a table of the paper.
- 一级, 二级, 三级 are our own grades and mean nothing to the reader: leave out the words that only say which grade was given.
''', False: ''}
NUM = lambda s: re.findall(r'\d+(?:\.\d+)?', re.sub(r'(?<=\d)[,，](?=\d{3}(?!\d))', '', s))
def numbers(s):
    s = re.sub(r'(\d+(?:\.\d+)?)\s*([万亿])', lambda m: '%.12g' % (float(m[1]) * (1e4 if m[2] == '万' else 1e8)), re.sub(r'(?<=\d)[,，](?=\d{3}(?!\d))', '', s)); return NUM(s)
flat = lambda s: re.sub(r'\s+', ' ', re.sub('[“”„]', '"', re.sub('[‘’]', "'", s)))
def wrong(a, b, en, names=((), ())):
    """What is not right with b as a translation of a; '' if nothing"""
    if not isinstance(b, str) or not b.strip(): return 'it is empty'
    x, y = numbers(a), numbers(b); lost = [n for n in dict.fromkeys(x) if y.count(n) < x.count(n)]; new = [n for n in dict.fromkeys(y) if y.count(n) > x.count(n)]
    if lost: return f'these numbers are missing or changed: {", ".join(lost[:6])}'
    if [n for n in new if not (re.search('[一二两三四五六七八九十百半]', a) and '.' not in n and int(n) <= 100)]: return f'these numbers are not in the original: {", ".join(new[:6])}'
    for q in re.findall(r'"([^"]*)"', flat(a)):
        if len(q) > 12 and not lang.Z.search(q) and len(q.split()) > 3 and q.strip(' .,;') not in flat(b): return f'this quotation was changed: {q[:80]}'
    if en and re.search('[一二三]级', a) and re.search(r'\b(level|grade)[ -]*([123]\b|one|two|three)', b, re.I): return 'our own grade (level 1, 2, 3) must be left out'
    if en and re.search(r'S\d+ ?表', a) and re.search(r'\btable S\d', b, re.I): return 'S3 is our code for a set of data: write "data set S3", not "table S3"'
    if en and (s := stray(b, names)): return f'Chinese is left in it: {", ".join(s[:4])}'
    return ''
def into(S, en, pid=0, names=((), ())):
    """{text: the same in English, or in Chinese}. S: [(text, kind)]. Sentences of the program have a fixed translation; the AI does the others, and what it gets wrong it is asked for again. Raises Untranslated if something is left over: a half translated attachment is worse than none."""
    out = {}; todo = []; key = (lambda s: s) if en else (lambda s: 'zh:' + s)
    for s, kind in dict.fromkeys(S):
        if not s or s in out or s in todo: continue
        if en:
            if not re.search('[一-鿿，。；：、（）]', s): continue
            t = lang.to_en(s)
            if not stray(t, names): out[s] = t; continue
        elif kind != 'said' or lang.Z.search(s) or len(re.findall('[A-Za-z]{2,}', s)) < 4: continue
        r = store.one('select v from trans where k=?', key(s))
        if r and not wrong(s, r['v'], en, names): out[s] = tidy(r['v'], en); continue
        todo.append(s)
    why = {}; cause = ''
    for turn in range(4):
        if not todo: break
        for i in range(0, len(todo), n := (30, 8, 3, 1)[turn]):
            q = todo[i:i + n]; bad = [f'{j + 1}: {why[s]}' for j, s in enumerate(q) if why.get(s)]
            try: x = runner.complete(TELL.format(to='English' if en else 'Chinese', more=MORE[en]) + ('\n\nAn earlier translation was not accepted. String ' + '; '.join(bad) if bad else ''), json.dumps(q, ensure_ascii=False), pid)
            except Exception as e: cause = str(e)[:160]; break                                # no AI: asking again at once does not help
            try: A = json.loads(x[x.index('['):x.rindex(']') + 1], strict=False)
            except ValueError: continue
            if len(A) != len(q): continue
            for a, b in zip(q, A):
                b = tidy(b, en) if isinstance(b, str) else b; why[a] = wrong(a, b, en, names)
                if not why[a]: store.run('insert or replace into trans values(?,?)', key(a), b); out[a] = b
        todo = [s for s in todo if s not in out]
        if cause: break
    if todo: raise Untranslated(f'有 {len(todo)} 处还没有翻译成{"英文" if en else "中文"}，所以这次没有生成。再点一次会接着翻，翻好的不会重来' + (f'。AI 那边说：{cause}' if cause else f'。例如：{todo[0][:60]}'))
    return out
def other(s, en): return bool(s) and (bool(lang.Z.search(s)) if en else not lang.Z.search(s) and len(re.findall('[A-Za-z]{2,}', s)) > 3)
def texts(p, F):
    """What the AI wrote about a paper: [(text, kind)]. F: findings with their body read"""
    return [(p['summary'] or '', 'said')] + [(t, k) for f in F for t, k in ((f['title'], 'said'), *((v, 'quote' if n == 'paper_says' else 'said') for n, v in f['body'].items()))]
def known(S):
    """For the window: ({text: the same in its language, if that was translated before}, how many texts are still in the other one)"""
    en = lang.EN[0]; H = {}; left = 0
    for s, kind in dict.fromkeys(S):
        if not other(s, en) or kind == 'quote' and not en: continue
        t = lang.whole(s) if en else None; r = None if t else store.one('select v from trans where k=?', s if en else 'zh:' + s)
        if t or r: H[s] = t or r['v']
        else: left += 1
    return H, left
def tidy(b, en): return lang.marks(b) if en and not lang.Z.search(b) else b
def turn(P, en, pid=0, names=((), ())):
    """The attachment P (from summary.full with en=False, that is as it is stored) in the language of the letter"""
    S = []; walk(P, lambda s, k: S.append((s, k)) or s); H = into(S, en, pid, names); return walk(P, lambda s, k: H.get(s, s))
