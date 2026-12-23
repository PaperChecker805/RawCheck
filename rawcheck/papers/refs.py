"""Recognise lists of papers: RIS, BibTeX, PubMed, EndNote, Web of Science, CNKI, CSL-JSON, tables, and plain reference lists in text, Word or PDF."""
import csv, io, json, os, re, sys, threading, time, unicodedata, urllib.error, urllib.parse, urllib.request, zipfile
from html import unescape
DOI = re.compile(r'10\.\d{4,9}/[^\s"<>{}|\\^`\[\]，。；、（）]+', re.I)
def doi(s):
    m = DOI.search(urllib.parse.unquote(unescape(str(s or ''))))
    if not m:                                                                             # addresses that name the paper without its DOI
        n = re.search(r'nature\.com/articles/([a-z]+\d[\w-]*)', str(s or ''), re.I); a = re.search(r'arxiv\.org/(?:abs|pdf|html)/(\d{4}\.\d{4,5})', str(s or ''), re.I)
        return f'10.1038/{n[1].lower()}' if n else f'10.48550/arxiv.{a[1]}' if a else ''
    d = re.sub(r'(/full|/pdf|/abstract|/html|\.pdf)$', '', m[0].rstrip('.,;:'))
    while d.endswith(')') and d.count('(') < d.count(')'): d = d[:-1]
    return d.rstrip('.,;:').lower()
def clean(s): return re.sub(r'\s+', ' ', unescape(re.sub(r'<[^>]+>', '', str(s or '')))).strip(' {}')
def item(title='', d='', authors=(), year='', journal='', raw=''): y = re.search(r'(19|20)\d\d', str(year or '')); return dict(title=clean(title).rstrip('.'), doi=doi(d), authors=[clean(a) for a in authors if clean(a)][:60], year=y[0] if y else '', journal=clean(journal), raw=clean(raw)[:900])
def decode(b):
    for e in (('utf-16',) if b[:2] in (b'\xff\xfe', b'\xfe\xff') else ('utf-8-sig', 'gb18030')):
        try: return b.decode(e)
        except UnicodeDecodeError: pass
    return b.decode('utf-8', 'replace')
def tagged(text, tag, end, maps):
    """Formats that are lines of TAG value, with continuation lines."""
    out, cur, last = [], {}, None
    for l in text.splitlines():
        if re.match(end, l): cur and out.append(cur); cur, last = {}, None; continue
        m = re.match(tag, l)
        if m: last = m[1].strip(); cur.setdefault(last, []).append(m[2].strip())
        elif last and l.strip() and l[:1] in ' \t': (cur[last].append(l.strip()) if last in maps.get('multi', ()) else cur[last].__setitem__(-1, cur[last][-1] + ' ' + l.strip()))
    cur and out.append(cur); g = lambda r, k: next((r[t][0] for t in maps[k] if r.get(t)), ''); return [item(g(r, 'title'), next((v for t in maps['doi'] for v in r.get(t, []) if doi(v)), ''), [a for t in maps['authors'] for a in r.get(t, [])], g(r, 'year'), g(r, 'journal')) for r in out if g(r, 'title') or any(doi(v) for t in maps['doi'] for v in r.get(t, []))]
def ris(t): return tagged(t, r'^([A-Z][A-Z0-9])  ?- ?(.*)$', r'^ER\s*-', dict(title=('TI', 'T1', 'CT'), doi=('DO', 'UR', 'L3', 'M3', 'N1'), authors=('AU', 'A1'), year=('PY', 'Y1', 'DA'), journal=('T2', 'JO', 'JF', 'JA')))
def nbib(t): return tagged(t, r'^([A-Z]{2,4}) *- ?(.*)$', r'^\s*$', dict(title=('TI',), doi=('LID', 'AID', 'SO'), authors=('FAU', 'AU'), year=('DP',), journal=('JT', 'TA')))
def wos(t): return tagged(t, r'^([A-Z][A-Z0-9]) (.*)$', r'^ER\b', dict(title=('TI', 'T1'), doi=('DI', 'DO'), authors=('AF', 'AU', 'A1'), year=('PY', 'YR'), journal=('SO', 'JF'), multi=('AF', 'AU')))
def enw(t): return tagged(t, r'^(%[0-9A-Z@!+]) (.*)$', r'^\s*$', dict(title=('%T',), doi=('%R', '%U'), authors=('%A',), year=('%D',), journal=('%J', '%B')))
def refworks(t): return tagged(t, r'^([A-Z][A-Z0-9]) (.*)$', r'^\s*$', dict(title=('T1',), doi=('DO', 'LK', 'UL'), authors=('A1',), year=('YR',), journal=('JF', 'JO')))
def noteexpress(t): return [item(g('Title'), g('DOI') or g('URL'), re.split('[;；]', g('Author')), g('Year'), g('Journal')) for r in re.split(r'(?=\{Reference Type\})', t) if r.strip() for g in [lambda k, r=r: (re.search(r'\{' + k + r'\}:\s*(.*)', r) or [0, ''])[1]] if g('Title')]
def bibtex(t):
    out = []; i = 0
    while (m := re.compile(r'@(\w+)\s*[{(]').search(t, i)):
        j = m.end(); d = 1
        while j < len(t) and d: d += {'{': 1, '}': -1}.get(t[j], 0); j += 1
        body, i = t[m.end():j - 1], j
        if m[1].lower() in ('comment', 'string', 'preamble'): continue
        f = {}; k = body.find(',') + 1
        while (q := re.compile(r'\s*([\w-]+)\s*=\s*').match(body, k)):
            p = q.end()
            if body[p:p + 1] == '{':
                e, d = p + 1, 1
                while e < len(body) and d: d += {'{': 1, '}': -1}.get(body[e], 0); e += 1
                v = body[p + 1:e - 1]
            elif body[p:p + 1] == '"': e = body.find('"', p + 1) + 1 or len(body); v = body[p + 1:e - 1]
            else: e = body.find(',', p); e = len(body) if e < 0 else e; v = body[p:e]
            f[q[1].lower()] = tex(v); k = body.find(',', e) + 1
            if not k: break
        if f.get('title'): out.append(item(f['title'], f.get('doi') or f.get('url') or f.get('note'), f.get('author', '').split(' and '), f.get('year') or f.get('date'), f.get('journal') or f.get('journaltitle') or f.get('booktitle')))
    return out
def tex(s):
    A = {'"': '\u0308', "'": '\u0301', '`': '\u0300', '^': '\u0302', '~': '\u0303', 'c': '\u0327', 'v': '\u030c', '=': '\u0304', '.': '\u0307'}; s = re.sub(r'''\\(["'`^~=.]|[cv](?=[\s{]))\s*\{?\\?([A-Za-z])\}?''', lambda m: unicodedata.normalize('NFC', m[2] + A[m[1]]), s); return re.sub(r'\\(textit|textbf|emph|mathrm|text|ce|textsubscript|textsuperscript)\b', '', s).replace('\\&', '&').replace('\\%', '%').replace('$', '').replace('{', '').replace('}', '').replace('\\', '')
def endnote_xml(t):
    from lxml import etree
    r = etree.fromstring(t.encode(), etree.XMLParser(resolve_entities=False, no_network=True, recover=True)); x = lambda e, p: ' '.join(''.join(q.itertext()) for q in e.findall(p)[:1]); return [item(x(e, './/titles/title'), x(e, './/electronic-resource-num') or x(e, './/urls//url'), [''.join(a.itertext()) for a in e.findall('.//contributors/authors/author')], x(e, './/dates/year'), x(e, './/titles/secondary-title') or x(e, './/periodical/full-title')) for e in r.iter('record')]
def csl(t):
    d = json.loads(t); d = d.get('items', d) if isinstance(d, dict) else d; o = []
    for r in d:
        if not isinstance(r, dict): o.append(item(d=r)); continue
        A = r.get('author') or r.get('authors') or r.get('creators') or []; y = r.get('issued'); y = (y.get('date-parts') or [['']])[0][0] if isinstance(y, dict) else r.get('year') or r.get('date'); T = r.get('title') or ''; J = r.get('container-title') or r.get('publicationTitle') or r.get('journal') or ''; o.append(item(T[0] if isinstance(T, list) and T else T, r.get('DOI') or r.get('doi') or r.get('URL') or r.get('url'), [a if isinstance(a, str) else a.get('literal') or a.get('name') or f"{a.get('given') or a.get('firstName') or ''} {a.get('family') or a.get('lastName') or ''}" for a in A], y, J[0] if isinstance(J, list) and J else J))
    return [x for x in o if x['title'] or x['doi']]
def table(rows):
    """Spreadsheet or CSV: find the DOI and title columns from the header, or from the contents."""
    rows = [[str(c or '').strip() for c in r] for r in rows if any(str(c or '').strip() for c in r)]
    if not rows: return []
    H = {'doi': r'^doi\b|文章?doi|数字对象', 'title': r'^(article |paper |document )?title$|^标题$|^题名|^篇名|论文(题目|标题|名称)|^文题|^论文$', 'authors': r'^authors?( full names)?$|^作者', 'year': r'year|^年份?$|出版年|发表年', 'journal': r'journal|source title|publication title|^期刊|刊名|^来源|^文献来源'}; best = (0, {}, 0)
    for i, r in enumerate(rows[:15]):
        c = {k: j for k, p in H.items() for j in [next((j for j, x in enumerate(r) if re.search(p, x, re.I)), None)] if j is not None}
        if ('doi' in c or 'title' in c) and len(c) > best[0]: best = (len(c), c, i + 1)
    n, c, s = best
    if not n:
        w = max(map(len, rows)); k = [sum(bool(doi(r[j])) for r in rows if j < len(r)) for j in range(w)]
        if max(k) >= .4 * len(rows): j = k.index(max(k)); return [item(d=r[j]) for r in rows if j < len(r) and doi(r[j])]
        return []
    g = lambda r, k: r[c[k]] if k in c and c[k] < len(r) else ''; return [x for x in (item(g(r, 'title'), g(r, 'doi'), re.split('[;；]', g(r, 'authors')), g(r, 'year'), g(r, 'journal')) for r in rows[s:]) if x['title'] or x['doi']]
def plain(t):
    """Numbered or line-by-line references in any style."""
    t = re.sub(r'Authorized licensed use limited to.*?Restrictions apply\.', ' ', t.replace('\r', ''), flags=re.S); m = [x for x in re.finditer(r'(?im)^\s*(references?( and notes)?|bibliography|literature cited|参考文献|引用文献)\s*[:：]?\s*$', t)]; body = t[m[-1].end():] if m and len(t) - m[-1].end() > 200 else t
    num = re.compile(r'(?m)^[ \t]*(?:\[(\d{1,3})\]|［(\d{1,3})］|(\d{1,3})[.、)](?=\s*\D)|(\d{1,3})(?=\s+[A-Z][\w’\'-]+,))[ \t]*'); N = [x for x in num.finditer(body)]; K = []; want = None
    for x in N:                                                                        # keep only numbers that run on: a year or page at a line start is not a new entry
        v = int(next(g for g in x.groups() if g))
        if want is None or v == want or want < v <= want + 2: K.append(x); want = v + 1
    if len(K) >= 3 or len(K) >= 1 and len(K) == len([p for p in re.split(r'\n\s*\n', body) if p.strip()]): P = [body[a.end():b] for a, b in zip(K, [x.start() for x in K[1:]] + [len(body)])]
    else:
        B = [p for p in re.split(r'\n\s*\n', body) if p.strip()]; L = [l for l in body.split('\n') if l.strip()]; P = B if len(B) > 2 and sum('\n' in b.strip() for b in B) > .3 * len(B) and all(len(DOI.findall(b)) < 2 for b in B) else L
    o = []
    for p in P:
        p = re.sub(r'-\n\s*(?=[a-z])', '', p); p = re.sub(r'\s+', ' ', p).strip()[:1200]; D = [doi(x) for x in DOI.findall(re.sub(r'(?<=/)\s+(?=\S)|(?<=doi:)\s+', '', p))]
        if not D and (len(p) < 25 or not re.search(r'[A-Za-z一-鿿]{3}', p)): continue
        if len(D) > 1 and len(p) < 60 * len(D): o += [item(d=d) for d in D]; continue
        x = item(guess(p), D[0] if D else '', (), (re.findall(r'(?<!\d)((?:19|20)\d\d)(?!\d)', p) or [''])[-1], '', p)
        if D or x['year'] or re.search(r'\[[JCMDPN]\b|arxiv|vol\.|pp\.', p, re.I): o.append(x)
    return o
def guess(p):
    """title out of one formatted reference"""
    p = re.sub(r'https?://\S+|doi:?\s*\S+', '', p, flags=re.I)
    for r in (r'[“"]([^”"]{12,300})[,.]?[”"]', r'(?:^|[.．。]\s*)([^.．。]{6,300}?)\s*\[[JCMDPNRSEBOL/]{1,6}\]', r'\((?:19|20)\d\d[a-z]?(?:,[^)]*)?\)\.?\s*([^.]{12,300}?[.?!])', r'(?:19|20)\d\d[;.]\s*([^.]{12,300}?)\.'):
        m = re.search(r, p)
        if m: return m[1].strip(' .,')
    S = [s.strip() for s in re.split(r'(?<=[a-z\)\]\d]{2})\.\s+(?=[A-Z一-鿿])', p)]; S = [s for s in S if len(s.split()) >= 5 and not re.search(r'\bet al\b|, [A-Z]\.|& [A-Z]', s)]; return S[0].strip(' .') if S else ''
def docx(b):
    x = zipfile.ZipFile(io.BytesIO(b)); t = x.read('word/document.xml').decode('utf-8', 'replace'); return '\n'.join(unescape(''.join(re.findall(r'<w:t(?: [^>]*)?>([^<]*)|(?:<w:tab/>)', p))) for p in re.findall(r'<w:p[ >].*?</w:p>', t, re.S))
PDF = threading.RLock()                                                                 # the PDF library is not safe to use from two threads
def pdf(b):
    with PDF: return _pdf(b)
def _pdf(b):
    import pypdfium2 as P; d = P.PdfDocument(b); o = []
    for i in range(len(d)): t = d[i].get_textpage(); o.append(t.get_text_range()); t.close()
    d.close(); return '\n'.join(o).replace('\ufffe', '-\n').replace('\r', '')
def parse(b, name=''):
    """Returns (format name, [items])."""
    e = os.path.splitext(name.lower())[1]
    if e in ('.xlsx', '.xlsm', '.xls') or b[:4] == b'PK\3\4' and e != '.docx':
        import tempfile, tabread; f = tempfile.NamedTemporaryFile(delete=False, suffix=e or '.xlsx'); f.write(b); f.close()
        try:
            best = []
            for S in (tabread.xlsx(f.name) if e != '.xls' else tabread.other(f.name, 'xls')).values():
                G = {}; [G.setdefault(r, {}).__setitem__(c, t) for r, c, t in S['txt']]; [G.setdefault(int(r), {}).__setitem__(c, f'{x:g}') for c, (R, V) in S['num'].items() for r, x in zip(R, V)]; w = max((max(r) for r in G.values()), default=0); T = table([[G[r].get(c, '') for c in range(1, w + 1)] for r in sorted(G)]); best = max(best, T, key=len)
            return 'Excel 表格', best
        finally: os.unlink(f.name)
    if e == '.docx': return 'Word 里的参考文献', plain(docx(b))
    if e == '.pdf' or b[:5] == b'%PDF-': return 'PDF 里的参考文献', plain(pdf(b))
    t = decode(b); s = t.lstrip('\ufeff \r\n\t'); T = [('RIS', ris, r'(?m)^TY  ?- '), ('PubMed', nbib, r'(?m)^PMID ?- ?\d'), ('Web of Science', wos, r'(?m)^(FN |PT [JCBS]\b)'), ('知网 NoteExpress', noteexpress, r'\{Reference Type\}'), ('EndNote', enw, r'(?m)^%[0T] '), ('RefWorks', refworks, r'(?m)^RT '), ('BibTeX', bibtex, r'(?m)^\s*@\w+\s*[{(]')]
    for n, f, p in T:
        if re.search(p, s): r = f(s); return n, r
    if s[:1] in '[{':
        try: return 'JSON', csl(s)
        except ValueError: pass
    if s[:1] == '<' and '<record' in s: return 'EndNote XML', endnote_xml(s)
    L = s.splitlines()[:30]
    for d in ('\t', ',', ';'):
        if L and any(re.fullmatch(r'\W*(doi|title|article title|标题|题名|篇名|论文标题|论文题目|文献标题)\W*', c.strip(), re.I) for c in L[0].split(d)):
            r = table(csv.reader(io.StringIO(s), delimiter=d))
            if r: return '表格', r
    return '参考文献列表', plain(s)

# ---------------------------------------------------------------- filling in what the list lacks
UA = {'User-Agent': 'rawcheck/1.0', 'Accept': 'application/json'}
_one = threading.Lock(); _last = [0.]
KEYS = {}                                                                                 # what the user typed in the settings: oa (OpenAlex key), mail and cr (address and Plus key for Crossref); bad: keys that were refused
def sign(u):
    """Extra headers for OpenAlex and Crossref; nothing for any other site."""
    h = urllib.parse.urlsplit(u); bad = KEYS.get('bad') or (); o = {}
    if h.scheme == 'https' and h.hostname == 'api.openalex.org' and KEYS.get('oa') and 'oa' not in bad: o['Authorization'] = 'Bearer ' + KEYS['oa']
    if h.scheme == 'https' and h.hostname == 'api.crossref.org':
        if KEYS.get('mail'): o['User-Agent'] = f'rawcheck/1.0 (mailto:{KEYS["mail"]})'
        if KEYS.get('cr') and 'cr' not in bad: o['crossref-api-key'] = 'Bearer ' + KEYS['cr']
    return o
def request(u, headers):
    """A request with those headers. They are not passed on when the site sends us to another address."""
    r = urllib.request.Request(u, headers=headers); [r.add_unredirected_header(k, v) for k, v in sign(u).items()]; return r
def refused(u, code):
    """A wrong key must not stop the work: remember it, go on without."""
    s = sign(u); k = 'oa' if 'Authorization' in s else 'cr' if 'crossref-api-key' in s else ''
    if code not in (401, 403) or not k: return False
    KEYS['bad'] = {*(KEYS.get('bad') or ()), k}; return True
def get(u, t=25, tries=5):
    """One question at a time, and wait when the site says it is too busy."""
    for i in range(tries):
        try:
            with _one: time.sleep(max(0, _last[0] + (.02 if 'crossref-api-key' in sign(u) else .35 if KEYS.get('mail') else 1.) - time.time())); _last[0] = time.time(); return json.loads(urllib.request.urlopen(request(u, UA), timeout=t).read())          # Crossref allows 1 search a second, 3 with an address
        except urllib.error.HTTPError as e:
            if refused(u, e.code): continue
            if e.code not in (429, 500, 502, 503, 504) or i == tries - 1: raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if i == tries - 1: raise
        time.sleep(2 * 2 ** i)
words = lambda s: set(re.findall(r'[a-z0-9]{2,}|[一-鿿]', unicodedata.normalize('NFKD', s.lower())))
def resolve(x):
    """Find the DOI of an entry without one. Sets sure=False when the best match is doubtful."""
    if x['doi']: return dict(x, sure=True)
    q = x['raw'] or f"{x['title']} {' '.join(x['authors'][:2])} {x['journal']} {x['year']}"; R = get('https://api.crossref.org/works?rows=6&select=DOI,title,issued,container-title,author,type&query.bibliographic=' + urllib.parse.quote(q[:500]))['message']['items']; best = (0, None)
    for r in R:
        t = (r.get('title') or [''])[0]; w = words(t)
        if len(w) < 3: continue
        s = len(w & words(x['title'] + ' ' + x['raw'])) / len(w); y = str(((r.get('issued') or {}).get('date-parts') or [['']])[0][0] or ''); s -= .15 * bool(x['year'] and y and abs(int(x['year']) - int(y)) > 1); w2 = words(x['title']); s = min(s, len(w & w2) / len(w2) + .15) if len(w2) > 3 else s
        if r.get('type') == 'posted-content' and not re.search(r'arxiv|preprint|research square|ssrn', x['raw'] + x['journal'], re.I): s -= .05          # the published version before its preprint
        if s > best[0]: best = (s, dict(x, doi=r['DOI'].lower(), title=clean(t), year=x['year'] or y, journal=x['journal'] or (r.get('container-title') or [''])[0]))
    return dict(best[1], sure=best[0] >= .88) if best[0] >= .6 else dict(x, sure=False)
def merge(L):
    seen, out = set(), []
    for x in L:
        k = x['doi'] or ' '.join(sorted(words(x['title'] or x['raw'])))
        if k and k not in seen: seen.add(k); out.append(x)
    return out
