"""Find and download what is openly available for one DOI: article PDF, supplementary files, source data, linked data repositories.
Only open copies are used. Pages behind a paywall, a login or a robot check are left to the user, with the link."""
import html, json, os, re, shutil, threading, time, unicodedata, urllib.error, urllib.parse, urllib.request
import lang
from words import WORD, CODE
from rawcheck.papers import refs, kinds
DATA = {'xlsx', 'xls', 'xlsm', 'csv', 'txt', 'dat', 'tsv', 'xy', 'mat', 'fig', 'npy', 'npz', 'h5', 'hdf5', 'rds', 'rda', 'rdata', 'zip', 'rar', '7z', 'gz', 'tar', 'tgz', *WORD, *CODE}
JUNK = re.compile(r'movie|video|audio|animation|mnist|cifar|imagenet|checkpoint|weights|\.pt\b|\.pth|\.ckpt|\bgds\b|\.gds|\.stl|firmware|environment\.ya?ml|requirements\.txt|licen[cs]e', re.I)
UA = 'Mozilla/5.0 (compatible; rawcheck/1.0)'; _host = {}; _lock = threading.Lock()
class Need(Exception): pass
class Down(Exception):
    """The publisher's site itself is out of order: nothing is wrong with the paper, it has to be tried again later."""
def wait(u, gap=.8):
    """One request at a time per site, with a pause between."""
    h = urllib.parse.urlsplit(u).netloc
    with _lock: L = _host.setdefault(h, [threading.Lock(), 0.])
    L[0].acquire(); time.sleep(max(0, L[1] + (.21 if h == 'api.crossref.org' and not (refs.KEYS.get('mail') or refs.KEYS.get('cr')) else .15 if re.search(r'amazonaws|static-content|zenodo|figshare|ndownloader|openalex|crossref|ebi\.ac', h) else gap) - time.time())); L[1] = time.time(); L[0].release()
h_openalex = lambda u: urllib.parse.urlsplit(u).hostname == 'api.openalex.org'
def ask(u, accept='*/*', t=40, tries=3):
    for i in range(tries):
        wait(u)
        try: return urllib.request.urlopen(refs.request(urllib.parse.quote(u, safe="%/:=&?~#+!$,;'@()*[]"), {'User-Agent': UA, 'Accept': accept, 'Accept-Language': 'en'}), timeout=t)
        except urllib.error.HTTPError as e:
            if refs.refused(u, e.code) and i < tries - 1: continue
            if e.code == 429 and h_openalex(u) and int(e.headers.get('retry-after') or 0 if (e.headers.get('retry-after') or '0').isdigit() else 0) > 90: raise                # today's free amount is used up; waiting does not help
            if e.code in (429, 500, 502, 503, 504) and i < tries - 1: time.sleep(min(30, float(e.headers.get('retry-after') or 0) if (e.headers.get('retry-after') or '').isdigit() else 3 * 2 ** i)); continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if i == tries - 1: raise
            time.sleep(2 * 2 ** i)
def js(u, t=30): return json.loads(ask(u, 'application/json', t).read())
def page(u):
    with ask(u, 'text/html') as r: return r.geturl(), r.read(8_000_000).decode('utf-8', 'replace')
strip = lambda s: re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s or ''))).strip()
def save(u, path, limit, tick):
    with ask(u, t=90) as r:
        n = int(r.headers.get('Content-Length') or 0)
        if n > limit: raise Need(f'太大（{n / 1e6:.0f} MB）')
        os.makedirs(os.path.dirname(path), exist_ok=True); got = 0
        if shutil.disk_usage(os.path.dirname(path)).free < n + 3e9: raise RuntimeError('磁盘空间不够，剩下不到 3 GB')
        with open(path + '.part', 'wb') as f:
            while (b := r.read(1 << 18)):
                f.write(b); got += len(b); tick(got, n)
                if got > limit: f.close(); os.remove(path + '.part'); raise Need(f'太大（超过 {limit / 1e6:.0f} MB）')
        if n and got != n: os.remove(path + '.part'); raise RuntimeError('下载中断')
        with open(path + '.part', 'rb') as f: head = f.read(600)
        if path.lower().endswith('.pdf') and not head.lstrip().startswith(b'%PDF') or not path.lower().endswith(('.pdf', '.txt', '.csv')) and head.lstrip()[:15].lower().startswith((b'<!doctype html', b'<html')): os.remove(path + '.part'); raise Need('网站要求登录或人工验证')
        os.replace(path + '.part', path); return got

def names(m, C):
    """OpenAlex sometimes gives an author the name of somebody else. The names and their order are taken from what the publisher registered at Crossref; institutions and marks stay with the place in the list."""
    A = [dict(name=strip(f"{x.get('given') or ''} {x.get('family') or x.get('name') or ''}"), orgs=[strip(q.get('name')) for q in x.get('affiliation') or [] if q.get('name')][:4], first=x.get('sequence') == 'first') for x in C or []][:120]; A = [a for a in A if a['name']]; P = m.get('people') or []
    if not A: return m
    k = lambda n: re.sub(r'[\W_]+', '', unicodedata.normalize('NFKD', n).encode('ascii', 'ignore').decode().lower()) or n; same = {}
    def best(a, b):                                                                    # b is the registered name; when it only has initials, the full name of the same person is kept
        x, y = a.replace('.', ' ').split(), b.replace('.', ' ').split(); return a if x and y and k(x[-1]) == k(y[-1]) and k(x[0])[:1] == k(y[0])[:1] and len(y[0]) == 1 < len(x[0]) else b
    for p in P: same.setdefault(k(p['name']), p)
    if len(A) == len(P): N = [dict(p, name=best(p['name'], a['name']), first=i == 0 or a['first']) for i, (p, a) in enumerate(zip(P, A))]
    else: N = [dict(same.get(k(a['name'])) or dict(orgs=a['orgs'], lead=False), name=a['name'], first=i == 0 or a['first']) for i, a in enumerate(A)]
    m['people'] = N; m['authors'] = [p['name'] for p in N][:80]; return marks(m)
def marks(m):
    """Which institutions belong to first and corresponding authors, worked out again from the authors."""
    P = m.get('people') or []; m['lead'] = [p['name'] for p in P if p.get('lead')]; O = m.get('orgs') or []
    for o in O: o['first'] = any(p.get('first') and o['name'] in p['orgs'] for p in P); o['lead'] = any(p.get('lead') and o['name'] in p['orgs'] for p in P)
    m['orgs'] = sorted(O, key=lambda q: (not q['lead'], not q['first'])); return m
def from_oa(a):
    L = a.get('primary_location') or {}; I = {}
    for s in a.get('authorships') or []:
        for q in s.get('institutions') or []: r = I.setdefault(q['display_name'], dict(name=q['display_name'], country=q.get('country_code') or '', type=q.get('type') or '', first=False, lead=False)); r['first'] |= s.get('author_position') == 'first'; r['lead'] |= bool(s.get('is_corresponding'))
    m = dict(title=strip(a.get('title')), year=str(a.get('publication_year') or ''), date=a.get('publication_date') or '', journal=((L.get('source') or {}).get('display_name')) or '', type=a.get('type') or '', retracted=bool(a.get('is_retracted')), oa=bool((a.get('open_access') or {}).get('is_oa')), orgs=sorted(I.values(), key=lambda q: (not q['lead'], not q['first']))[:20], authors=[s['author']['display_name'] for s in a.get('authorships') or []][:80], lead=[s['author']['display_name'] for s in a.get('authorships') or [] if s.get('is_corresponding')], people=[dict(name=s['author'].get('display_name') or s.get('raw_author_name') or '', orgs=[q['display_name'] for q in s.get('institutions') or []][:6] or [strip(t)[:160] for t in s.get('raw_affiliation_strings') or []][:3], lead=bool(s.get('is_corresponding')), first=s.get('author_position') == 'first') for s in a.get('authorships') or []][:120], funds=[dict(name=g.get('funder_display_name') or '', no=g.get('funder_award_id') or '') for g in a.get('awards') or a.get('grants') or []][:40], pdfs=list(dict.fromkeys(x.get('pdf_url') for x in [a.get('best_oa_location') or {}, *(a.get('locations') or [])] if x.get('pdf_url') and x.get('is_oa')))[:6]); have = {f['name'] for f in m['funds']}; m['funds'] += [dict(name=f['display_name'], no='') for f in a.get('funders') or [] if f['display_name'] not in have]
    return m
def from_cr(m, c):
    m['title'] = m.get('title') or strip((c.get('title') or [''])[0]); m['journal'] = m.get('journal') or (c.get('container-title') or [''])[0]; m['publisher'] = c.get('publisher') or ''; U = [(u.get('type') or '', u.get('DOI') or '') for u in c.get('updated-by') or []]; m['updates'] = U; m['retracted'] = m.get('retracted', False) or any('retract' in t for t, _ in U); m['corrected'] = any('correct' in t or 'erratum' in t for t, _ in U)
    if not m.get('funds'): m['funds'] = [dict(name=f.get('name') or '', no=', '.join(f.get('award') or [])) for f in c.get('funder') or []]
    names(m, c.get('author'))
    if not m.get('year'): m['year'] = str((((c.get('issued') or {}).get('date-parts')) or [['']])[0][0] or '')
    return m
def meta(d):
    """Title, journal, institutions, funders, and whether the paper is already retracted or corrected."""
    m = {}
    try:
        m = from_oa(js('https://api.openalex.org/works/doi:' + urllib.parse.quote(d)))
    except Exception as e: m['problem'] = f'OpenAlex：{e}'
    try:
        from_cr(m, js('https://api.crossref.org/works/' + urllib.parse.quote(d))['message'])
    except Exception as e: m.setdefault('problem', f'Crossref：{e}')
    return m

def repos(t, out, note):
    """Files in the data repositories that a text mentions: [(name, size, url, where)]"""
    t = urllib.parse.unquote(html.unescape(t)); one = lambda r: list(dict.fromkeys(re.findall(r, t, re.I)))[:5]
    for i in one(r'zenodo(?:\.org/(?:records?|deposit)/|\.)(\d{4,9})'):
        try: out += [(f['key'], f['size'], f['links']['self'], f'Zenodo {i}') for f in js(f'https://zenodo.org/api/records/{i}').get('files') or []]
        except urllib.error.HTTPError as e: note.append((f'Zenodo {i}', f'https://zenodo.org/records/{i}', '没有公开' if e.code in (401, 403, 410) else '打不开'))
    if 'figshare' in t.lower():
        for i in one(r'figshare\.(?:c\.)?(\d{6,9})|figshare\.com/\S*?/(\d{6,9})'):
            i = next((x for x in i if x), '') if isinstance(i, tuple) else i
            try:
                L = [js(f'https://api.figshare.com/v2/articles/{i}')] if f'c.{i}' not in t and '/collections/' not in t else [js(a['url_public_api']) for a in js(f'https://api.figshare.com/v2/collections/{i}/articles?page_size=30')]
                out += [(f['name'], f['size'], f['download_url'], f'figshare {i}') for a in L for f in a.get('files') or []]
            except urllib.error.HTTPError: note.append((f'figshare {i}', f'https://figshare.com/articles/dataset/_/{i}', '打不开'))
        for u in one(r'https?://figshare\.com/s/\w+'): note.append(('figshare 私密链接', u, '要用浏览器打开'))
    for i in one(r'DVN/(\w+)'):
        try: out += [(f['dataFile']['filename'], f['dataFile']['filesize'], f"https://dataverse.harvard.edu/api/access/datafile/{f['dataFile']['id']}?format=original", f'Dataverse {i}') for f in js(f'https://dataverse.harvard.edu/api/datasets/:persistentId/?persistentId=doi:10.7910/DVN/{i}')['data']['latestVersion']['files']]
        except Exception: note.append((f'Dataverse {i}', f'https://doi.org/10.7910/DVN/{i}', '打不开'))
    for i in one(r'osf\.io/(?:download/)?(\w{5})\b'):
        try:
            def walk(u, d=0):
                for f in js(u)['data']:
                    a = f['attributes']
                    if a['kind'] == 'file': out.append((a['name'], a.get('size') or 0, f['links']['download'], f'OSF {i}'))
                    elif d < 3: walk(f['relationships']['files']['links']['related']['href'], d + 1)
            walk(f'https://api.osf.io/v2/nodes/{i}/files/osfstorage/')
        except Exception: note.append((f'OSF {i}', f'https://osf.io/{i}', '打不开'))
    for i in one(r'github\.com/([\w.-]+/[\w.-]+)'):
        i = re.sub(r'\.git$|[.,;)]+$', '', i)
        try:
            k = js(f'https://api.github.com/repos/{i}')['size'] * 1024
            out.append((i.replace('/', '_') + '.zip', k, f'https://codeload.github.com/{i}/zip/HEAD', f'GitHub {i}'))
        except Exception: note.append((f'GitHub {i}', f'https://github.com/{i}', '打不开'))
    for n, r in (('Dryad', r'(?:datadryad\.org/\S+|10\.5061/dryad\.\w+)'), ('Mendeley Data', r'data\.mendeley\.com/datasets/\w+|10\.17632/\w+'), ('ScienceDB', r'scidb\.cn/\S+|10\.57760/sciencedb\.\w+'), ('Code Ocean', r'codeocean\.com/capsule/\d+'), ('百度网盘', r'pan\.baidu\.com/s/[\w-]+'), ('Hugging Face', r'huggingface\.co/\S+')):
        for u in one(r): note.append((n, 'https://doi.org/' + u if u.startswith('10.') else 'https://' + re.sub(r'^https?://', '', u).rstrip('.,);'), '要登录或人工下载'))

def fetch(d, out, tick=lambda s, f=0: None, file_max=300e6, paper_max=1e9, stop=lambda: False, data_sites=True, own=(), text='', web=None, patient=True):
    """Returns dict(meta, files=[{path, name, size, kind}], notes=[(what, url, why)], pay=bool). own: names of files the user already has; text: what the paper itself says about its data; web: the separate browser window, or None; patient: raise Down when the publisher's site is out of order, so that the paper can wait"""
    d = refs.doi(d) or d; tick('查论文信息'); m = meta(d); files, note, J, seen = [], [], [], set(); pay = False; avail = text; mine = {n.replace('\\', '/').split('/')[-1].lower() for n in own}; got_pdf = any(n.endswith('.pdf') for n in mine); land = f'https://doi.org/{d}'
    def want(name, size, url, kind): url not in seen and (seen.add(url), J.append((name, size or 0, url, kind)))
    # 1. PubMed Central keeps open articles with their supplements
    tick('找开放版本')
    try:
        r = next(iter(js('https://www.ebi.ac.uk/europepmc/webservices/rest/search?format=json&resultType=core&query=' + urllib.parse.quote(f'DOI:"{d}"'))['resultList']['result']), {}); pmc = r.get('pmcid') or ''
        if pmc:
            K = [(k, int(s)) for k, s in re.findall(r'<Key>([^<]+)</Key>.*?<Size>(\d+)</Size>', ask(f'https://pmc-oa-opendata.s3.amazonaws.com/?list-type=2&prefix={pmc}.').read().decode(), re.S)]
            v = lambda k: int((re.search(r'PMC\d+\.(\d+)/', k) or [0, 0])[1]); K = [x for x in K if v(x[0]) == max(v(k) for k, _ in K)]             # a corrected article is there in every version; only the last one is wanted
            for k, s in K:
                b = html.unescape(k).split('/')[-1]; e = b.rsplit('.', 1)[-1].lower(); u = 'https://pmc-oa-opendata.s3.amazonaws.com/' + urllib.parse.quote(html.unescape(k))
                if e == 'pdf': want(lang.T('正文.pdf') if b.startswith('PMC') else b, s, u, 'pdf' if b.startswith('PMC') else 'si')
                elif e in DATA and not (e == 'txt' and b.startswith('PMC')): want(b, s, u, 'data')
                elif e == 'xml' and b.startswith('PMC') and s < 2e7: x = ask(u).read().decode('utf-8', 'replace'); i = max((x.lower().rfind(w) for w in ('data availability', 'materials availability', 'data and code avail')), default=-1); avail += x[i:i + 4000] if i > 0 else ''; avail += ' '.join(re.findall(r'xlink:href="([^"]+)"', x)) if i > 0 else ''
    except Exception as e: note.append(('PubMed Central', '', f'没查成：{e}'))
    # 2. the publisher's own page, as any visitor sees it
    def look(land, p):
        nonlocal pay, avail
        st = {html.unescape(u): strip(l) for u, l in re.findall(r'<a[^>]+href="(https://static-content\.springer\.com/esm/[^"]+)"[^>]*>(.*?)</a>', p, re.S)}
        for u, l in st.items():
            b = urllib.parse.unquote(u.split('/')[-1]); e = b.rsplit('.', 1)[-1].lower()
            if re.search(r'reporting summary|movie|video|audio', l, re.I) or any(b == x[0] for x in J): continue
            if e == 'pdf': want(b, 0, u, 'si')
            elif e in DATA: want(b, 0, u, 'data')
        pay = bool(re.search(r'Buy (this )?article|Access options|Get access|Purchase (PDF|access)|Subscribe to journal|Rent or buy', p)); s = re.search(r'id="data-availability"[^>]*>.*?</h2>(.*?)</section>', p, re.S | re.I); s2 = re.search(r'id="code-availability"[^>]*>.*?</h2>(.*?)</section>', p, re.S | re.I)
        for q in (s, s2): avail += strip(q[1]) + ' ' + ' '.join(re.findall(r'href="([^"]+)"', q[1])) + ' ' if q else ''
        for n in re.findall(r'ref-CR(\d+)', s[1] if s else ''): q = re.search(rf'id="ref-CR{n}"[^>]*>(.*?)</p>', p, re.S); avail += ' ' + html.unescape(q[0]) if q else ''
        if not s: i = max((p.lower().rfind(w) for w in ('data availability', 'availability of data')), default=-1); avail += ' ' + p[i:i + 3000] if i > 0 else ''
        q = re.search(r'<meta[^>]+citation_pdf_url[^>]+content="([^"]+)"|<meta[^>]+content="([^"]+)"[^>]+citation_pdf_url', p)
        if q and not any(x[3] == 'pdf' for x in J): want(lang.T('正文.pdf'), 0, urllib.parse.urljoin(land, html.unescape(q[1] or q[2])), 'pdf')
        for u in re.findall(r'href="([^"]+)"', p):
            v = urllib.parse.urljoin(land, html.unescape(u)); e = urllib.parse.urlsplit(v).path.rsplit('.', 1)[-1].lower()
            if re.search(r'suppl|/s1\b|mmc\d|_si_|supp_?info', v, re.I) and (e in DATA or e == 'pdf' or v.endswith('/s1')) and 'springer' not in v: want(urllib.parse.unquote(v.rstrip('/').split('/')[-1]) if '.' in v.split('/')[-1] else '补充材料.zip', 0, v, 'si' if e == 'pdf' else 'data')
    try:
        land, p = page(f'https://www.nature.com/articles/{d[8:]}' if re.match(r'10\.1038/[sn]', d) else f'https://doi.org/{d}'); look(land, p)
    except urllib.error.HTTPError as e:
        if e.code in (500, 502, 503, 504) and patient: raise Down(f'{e.code}')
        note.append(('出版社页面', land, '网站不让程序打开，要用浏览器' if e.code in (401, 403, 418, 429) else f'打不开（{e.code}）'))
    except Exception as e: note.append(('出版社页面', land, f'打不开：{str(e)[:80]}'))
    # 2b. the user's own subscription, in the separate Edge window
    via = set(); asked = False
    if web and not got_pdf and (pay or not any(x[3] == 'pdf' for x in J)) or web and not J:
        if stop(): raise InterruptedError
        tick('用 Edge 打开论文网页')
        try:
            old = {x[2] for x in J}; land, p = web.page(f'https://doi.org/{d}', stop); note[:] = [x for x in note if x[0] != '出版社页面']; look(land, p)
            for u in __import__('edge').pdf_links(land, p): want(lang.T('正文.pdf'), 0, u, 'pdf')
            via = {x[2] for x in J} - old; via |= {x[2] for x in J if x[3] == 'pdf'}; asked = True
        except InterruptedError: raise
        except Exception as e: note.append(('用 Edge 打开', land, str(e)[:120]))
    # 3. other open copies, then data repositories
    if not any(x[3] == 'pdf' for x in J): [want(lang.T('正文.pdf'), 0, u, 'pdf') for u in m.get('pdfs') or []]
    a = re.match(r'10\.48550/arxiv\.(.+)', d)
    if a: want(lang.T('正文.pdf'), 0, f'https://arxiv.org/pdf/{a[1]}', 'pdf')
    R = []; tick('看数据仓库'); avail and data_sites and repos(avail, R, note); main = any(x[3] == 'data' for x in J)
    for n, s, u, w in sorted(R, key=lambda z: z[1]):
        if n.rsplit('.', 1)[-1].lower() not in DATA | {'pdf'} or JUNK.search(n): continue
        if w.startswith('GitHub') and (main or len(R) > 1 or s > 150e6): note.append((w, 'https://github.com/' + w[7:], '是代码仓库，没有下载')); continue
        want(n, s, u, w)
    # 4. download, small first; the article itself before everything
    J.sort(key=lambda z: ({'pdf': 0, 'si': 1}.get(z[3], 2), z[1])); total = 0; names = set()
    for i, (n, s, u, k) in enumerate(J):
        if stop(): raise InterruptedError
        if k == 'pdf' and (got_pdf or any(f['kind'] == 'pdf' for f in files)) or n.lower() in mine or JUNK.search(n) and k != 'pdf': continue
        n = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', n)[-110:].strip(' .') or f'文件{i}'; b, e = os.path.splitext(n); c = 1
        while n.lower() in names: c += 1; n = f'{b}_{c}{e}'
        names.add(n.lower())
        if s > file_max or total + s > paper_max: note.append((n, u, f'太大（{s / 1e6:.0f} MB），没有自动下载')); continue
        go = lambda f: f(u, os.path.join(out, n), min(file_max, paper_max - total), lambda g, t: tick(f'下载 {i + 1}/{len(J)}：{n}', (i + (g / t if t else 0)) / len(J)))
        try: z = go(web.save if u in via else save); total += z; files.append(dict(path=os.path.join(out, n), name=n, size=z, kind='pdf' if k == 'pdf' else 'si' if k == 'si' or e.lower() in ('.pdf', '.docx', '.docm') else kinds.by_name(n), url=u))
        except Need as x: note.append((n, u, str(x)))
        except (PermissionError, ValueError, RuntimeError) as x: names.discard(n.lower()); note.append((n, land if k == 'pdf' else u, str(x)[:120]))
        except urllib.error.HTTPError as x: note.append((n, land if k == 'pdf' else u, '要登录或订阅' if x.code in (401, 402, 403) else f'下载失败（{x.code}）'))
        except (urllib.error.URLError, TimeoutError, ConnectionError) as x: note.append((n, u, f'下载失败：{getattr(x, "reason", x)}'))
    have = {k: sum(f['kind'] == k for f in files) for k in ('pdf', 'si', 'data')}; ask_ = re.search(r'(up)?on (reasonable )?request', avail, re.I)
    sign = asked and not have['pdf'] and not got_pdf
    if sign:
        try: web.show()                                                                  # left open at the paper's page, for the user to sign in
        except Exception: sign = False
    return dict(sign=sign, meta=m, files=files, notes=[list(x) for x in note if x[2]], have=have, pay=pay and not have['pdf'] and not got_pdf, land=land, avail=strip(avail)[:1500], ask=bool(ask_) and not have['data'])
