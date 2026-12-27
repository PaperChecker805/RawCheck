"""Pictures for a post about one paper: one for each confirmed finding, one that says how to check, and the text to go with them. web/post.html is the fixed frame.
Only findings that the user has confirmed get in. Nothing is posted: the files are left in a folder."""
import base64, io, json, os, re, time, uuid
from concurrent import futures
import lang
from rawcheck import ROOT, store
from rawcheck.ai import runner
from rawcheck.folders import D
from rawcheck.reports import report, summary, translate
MOST = 12; CN = '零一两三四五六七八九十'
ASKS = re.compile(r'(raw|original|all|other)?\s*data[^.]{0,160}(up)?on (reasonable )?request|(up)?on (reasonable )?request[^.]{0,80}data', re.I)
Z = lambda zh, en: en if lang.EN[0] else zh

def confirmed(i): return store.rows("select * from findings where paper=? and withdrawn='' and mine='yes' order by instr('一二三', substr(level, 1, 1)), id", i)
def clip(s, k):
    """Not longer than about k Chinese or 2k English characters, and never cut inside a word"""
    k = k * 2 if lang.EN[0] else k; return s if len(s) <= k else re.sub(r'[\s,，;；、]*[A-Za-z0-9.]*$', '', s[:k]) + '…'
def brief(s, k=64):
    """The first sentences, as many as fit"""
    s = re.sub(r'\s+', ' ', s or '').strip(); out = ''
    for x in re.findall(r'.+?(?:[。！？；]|[.!?;](?=\s)|$)', s):
        if out and len(out + x) > k * (2 if lang.EN[0] else 1): break
        out += x
    return out.strip().rstrip('；;')
def proof(i, e):
    r = store.one('select * from evidence where paper=? and id=?', i, e); return r and lang.evidence(dict(id=r['id'], kind=r['kind'], title=r['title'], text=r['text'], **json.loads(r['data'])))
def drawn(f): return lang.figure(json.loads(f.get('fig') or 'null'))
def best(i, f):
    """The comparison figure if there is one, else the evidence with the most telling chart: enough points, and not a mere calculation"""
    if drawn(f): return 'figure'
    E = [x for x in (proof(i, e) for e in json.loads(f['evidence'])) if x]; return next((x['id'] for x in E if x.get('plots') and x.get('mode') != 'none' and max(len(p['y']) for p in x['plots']) > 4), E[0]['id'] if E else '')
def draft(i):
    """What would be on the pictures, for the user or an AI to improve"""
    F = confirmed(i); n = store.one("select count(*) n from findings where paper=? and withdrawn='' and mine=''", i)['n']
    return dict(pages=[dict(finding=f['id'], level=f['level'], title=f['title'], say=brief(json.loads(f['body'])['what']), evidence=best(i, f), choices=(['figure'] if drawn(f) else []) + json.loads(f['evidence'])) for f in F], open=n)
def facts(i):
    p = store.paper(i); m = json.loads(p['meta'] or '{}'); g = json.loads(p['got'] or '{}'); P, O = report.people(m); nm = lambda o: o['zh'] if o['zh'] and not lang.EN[0] else o['en']; lead = [o for o in O if o['lead'] or o['first']] or O; data = store.one("select 1 from files where paper=? and kind='data'", i)
    A = [q['name'] + ('*' if q['lead'] else '') for q in P] or m.get('authors') or []
    if len(A) > 24: A = [A[0], '…', *[a for a in A[1:] if a.endswith('*')]] if any(a.endswith('*') for a in A) else [*A[:10], '…']
    return dict(p=p, title=p['title'], doi=p['doi'], journal=p['journal'] or m.get('journal') or '', year=str(p['year'] or m.get('year') or ''), date=m.get('date') or '', units=(lambda U: [u for u in U if re.search('[一-鿿]', u)] or U if not lang.EN[0] else U)(list(dict.fromkeys(nm(o) for o in lead)))[:3], authors=A, star=any(a.endswith('*') for a in A), data=bool(data), asks=bool(ASKS.search(g.get('avail') or '')), changed=bool(m.get('corrected')), gone=bool(m.get('retracted')))
def check(i, pages):
    """Pages as asked for, or the draft. Raises ValueError when something does not belong here."""
    F = {f['id']: f for f in confirmed(i)}
    if not F: raise ValueError('还没有你确认过的疑点。先在“结论”里核对原文件，点“确认有问题”，再来做图')
    out = []; D0 = {p['finding']: p for p in draft(i)['pages']}
    for q in pages or list(D0.values()):
        try: f = F[int(q.get('finding') or 0)]
        except (KeyError, ValueError, TypeError): raise ValueError('有一张图对不上已确认的结论')
        d = D0[f['id']]; e = str(q.get('evidence') or d['evidence']); w = lambda k, n: str(q.get(k) or d.get(k) or '').strip()[:n]
        if e == 'figure' and not drawn(f): raise ValueError('这条结论没有对照图，请写证据编号')
        if e and e != 'figure' and not proof(i, e): raise ValueError(f'没有证据 {e}')
        out.append(dict(finding=f['id'], level=f['level'], tag=str(q.get('tag') or '').strip()[:14], title=w('title', 90), say=w('say', 240), ev=proof(i, e) if e and e != 'figure' else None, fig=drawn(f) if e == 'figure' else None, panels=[int(x) for x in q.get('panels') or [] if str(x).isdigit()][:2], body=json.loads(f['body'])))
    return out[:MOST]
def frame(a):
    logo = 'data:image/png;base64,' + base64.b64encode(open(os.path.join(ROOT, 'web', 'icon.png'), 'rb').read()).decode(); return summary.read('post.html').replace('%LOGO%', logo).replace('/*FIGURE*/', summary.read('figure.js')).replace('"%DATA%"', json.dumps(a, ensure_ascii=False).replace('</', '<\\/'))
def words(x, L, n):
    """The text of the post, and the comment to pin"""
    q = lambda s: (s or '').strip().rstrip('。.'); dot = lambda s: q(s) + Z('。', '.'); num = lambda k: f'{k}️⃣' if k < 10 else f'{k}.'; U = Z('、', ', ').join(x['units']); seen = set(); F = [p for p in L if not (p['finding'] in seen or seen.add(p['finding']))]
    head = [q(F[0]['title']), Z(f'一篇{" " + x["journal"] if x["journal"] else "论文"}，{CN[n] if n < 11 else n}处数据异常', f'{n} data anomal{"y" if n == 1 else "ies"} in one paper')]
    mon = re.fullmatch(r'(\d{4})-(\d\d)-\d\d', x['date']); when = Z(f'{mon[1]} 年 {int(mon[2])} 月' if mon else f'{x["year"]} 年' if x['year'] else '', x['date'] or x['year'])
    B = [Z(f'{when + "的" if when else ""}一篇{" " + x["journal"] if x["journal"] else "论文"}' + (f'，{U}。' if U else '。'), f'A paper in {x["journal"] or "a journal"}' + (f' ({when})' if when else '') + (f', {U}.' if U else '.')), Z(f'我把论文{"公开的源数据" if x["data"] else "里的图和表"}重新算了一遍，{CN[n] if n < 11 else n}处不对劲。', f'I went through the {"published source data" if x["data"] else "figures and tables"} again. {n} thing{" does" if n == 1 else "s do"} not add up.'), '']
    if not (when or U or x['journal']): B = B[1:]
    for k, f in enumerate(F, 1): b = f['body']; B += [f'{num(k)} {q(f["title"])}', dot(b['what'])] + ([Z('论文的说法：', 'What the paper says: ') + dot(b['paper_says'])] if b.get('paper_says') else []) + ([Z('别的可能：', 'Another explanation: ') + dot(b['other_explanation'])] if b.get('other_explanation') else []) + [Z('位置：', 'Where: ') + dot(b['where']), '']
    B += [Z('我只说数据异常，不说是谁做的，也不猜为什么。', 'This is about the data. It does not say who did it or why.'), Z('论文写着，数据可以向通讯作者索取。请作者把仪器导出的原始文件放出来。' if x['asks'] else '请作者把仪器导出的原始文件放出来。', 'The paper says that data are available from the authors on request. Please publish the original instrument files.' if x['asks'] else 'Please publish the original instrument files.'), Z('论文谁都可以打开来算。我算错了，公开更正。', 'Anyone can check this. If I am wrong, I will correct it in public.'), '', Z('用的是免费工具 RawCheck，代码公开。', 'Checked with RawCheck, a free tool with open code.')] + ([f'DOI {x["doi"]}'] if x['doi'] else []) + ['', Z('#学术诚信 #科研 #论文 #实验数据', '#ResearchIntegrity #OpenData')]
    pin = Z('作者如果愿意公开原始记录，或者有别的解释，我来置顶。合作者可能完全不知情，请不要去打扰任何一位作者。', 'If the authors publish the original records or have another explanation, I will pin it here. Co-authors may know nothing about this. Please do not contact or bother any of them.')
    return head, '\n'.join(B), pin
def make(i, pages=None, authors=True):
    """Returns dict(path, files, text, note, views)"""
    L = check(i, pages); S = []; N = translate.own(store.paper(i), [p['ev']['text'] for p in L if p['ev']])
    go = lambda f: [dict(p, title=f(p['title'], 'said'), say=f(p['say'], 'said'), body={k: f(v, 'quote' if k == 'paper_says' else 'said') for k, v in p['body'].items()}, ev=p['ev'] and dict(p['ev'], text=f(p['ev'].get('text') or '', 'made'), plots=[dict(q, name=f(q.get('name') or '', 'made')) for q in p['ev'].get('plots') or []]), fig=lang.figure(p['fig'], t=lambda s: f(s, 'made'))) for p in L]
    go(lambda s, k: S.append((s, k)) or s); H = translate.into(S, lang.EN[0], i, N); L = go(lambda s, k: H.get(s, s))          # findings written while the window was in the other language
    x = facts(i); n = len({p['finding'] for p in L}); of = len(L) + 1; T = lambda v: lang.T(v); order = list(dict.fromkeys(p['finding'] for p in L)); M = dict(zip(summary.LV, summary.MEAN)); lv = lambda l: Z(l, 'Level ' + str(summary.LV.index(l) + 1)); J = []
    base = dict(en=bool(lang.EN[0]), of=of, journal=x['journal'], units=' · '.join(x['units'] if len(x['units']) < 3 else x['units'][:3]), year=Z(f'{x["year"]} 年' if x['year'] else '', x['year']), title=x['title']); doi = f'DOI {x["doi"]}' if x['doi'] else ''; just = Z('只说明数据异常，不认定原因，请作者公开原始记录。', 'Data anomalies only, no claim about the cause. Original records requested.')
    for k, p in enumerate(L, 1):
        tag = p['tag'] or (Z(f'一篇论文，{CN[n] if n < 11 else n}处异常', f'1 paper, {n} anomalies') if k == 1 and n > 1 else Z(f'第 {order.index(p["finding"]) + 1} 处，{p["level"]}', f'No. {order.index(p["finding"]) + 1}, level {summary.LV.index(p["level"]) + 1}') if n > 1 else Z('数据异常', 'Data anomaly'))
        J.append(dict(base, n=k, tag=tag, head=p['title'], say=p['say'], ev=p['ev'] and {a: b for a, b in p['ev'].items() if a != 'scripts'}, fig=p['fig'] and dict(p['fig'], panels=[p['fig']['panels'][x - 1] for x in p['panels'] if 0 < x <= len(p['fig']['panels'])] or p['fig']['panels'][:2]), foot=[t for t in (doi, Z('位置：', 'Where: ') + clip(p['body']['where'], 120), f'{lv(p["level"])}{Z("：", ": ")}{T(M[p["level"]])}', Z(f'根据论文{"公开的源数据" if x["data"] else "里的图和表"}重画。', 'Redrawn from the published data. ' if x['data'] else 'Redrawn from the figures and tables. ') + just) if t]))
    W = {f['finding']: f['body']['where'] for f in L}; S = [Z(f'打开论文网页（{doi}），下载{"源数据和补充材料" if x["data"] else "正文和补充材料"}', f'Open the page of the paper ({doi}) and download the {"source data and the supplement" if x["data"] else "article and the supplement"}') if doi else Z('打开论文和补充材料', 'Open the paper and its supplement')] + [Z(f'第 {k} 处：', f'No. {k}: ') + clip(W[f], 170) for k, f in enumerate(order, 1)] + [Z('算出来不一样，请告诉我，我公开更正', 'If you get something else, tell me and I will correct it in public')]
    who = (Z('作者（带 * 的是通讯作者）：' if x['star'] else '作者：', 'Authors (* corresponding): ' if x['star'] else 'Authors: ') + ', '.join(x['authors']) + Z('。列出作者是为了写清是哪篇论文，不代表数据是谁做的。', '. They are listed to identify the paper, not to say who made the data.')) if authors and x['authors'] else ''
    J.append(dict(base, n=of, tag=Z('怎么核对', 'How to check'), head=Z('谁都能算，\n请作者放原始数据', 'Anyone can check.\nPlease publish the raw data'), authors=who, quote=Z('论文写着，数据可以向通讯作者索取。\n那就请通讯作者，把仪器导出的原始文件放出来。', 'The paper says that data are available from the authors on request.\nPlease publish the original instrument files.') if x['asks'] else '', steps=S, foot=[t for t in (doi, just) if t]))
    d = os.path.join(runner.BASE['data'], D('输出'), D('发帖图') + f'_{i}' + time.strftime('_%Y-%m-%d_%H%M%S')); os.makedirs(d); tmp = os.path.join(runner.BASE['data'], D('临时')); os.makedirs(tmp, exist_ok=True); views = [None] * of
    def one(a):
        h = os.path.join(tmp, f'post_{uuid.uuid4().hex[:8]}.html'); f = os.path.join(d, f'{a["n"]}.png'); open(h, 'w', encoding='utf-8').write(frame(a)); ok = report.headless(h, f, b'IEND', '--hide-scrollbars', '--force-device-scale-factor=2', '--window-size=1080,1440', '--virtual-time-budget=5000', '--allow-file-access-from-files', f'--screenshot={f}'); os.remove(h)
        if ok: from PIL import Image; b = io.BytesIO(); Image.open(f).convert('RGB').resize((360, 480), Image.LANCZOS).save(b, 'JPEG', quality=84); views[a['n'] - 1] = 'data:image/jpeg;base64,' + base64.b64encode(b.getvalue()).decode()
        return ok
    with futures.ThreadPoolExecutor(3) as ex: R = list(ex.map(one, J))
    if not all(R): raise RuntimeError('图没有做成。要用这台电脑上的 Edge 或 Chrome 来画，请确认装了其中一个')
    head, text, pin = words(x, L, n); t = '\n'.join([Z('【标题，挑一个或自己改】', '[Title, pick one or change it]'), *head, '', Z('【正文】', '[Text]'), text, '', Z('【置顶评论】', '[Comment to pin]'), pin, '']); f = os.path.join(d, Z('文案.txt', 'Text.txt')); open(f, 'w', encoding='utf-8-sig', newline='\r\n').write(t)
    note = [t for t, c in (('这篇论文已经撤稿，发之前先看撤稿说明。', x['gone']), ('数据库显示这篇论文有过更正，发之前先看更正改了什么。', x['changed'] and not x['gone']), ('没有查到作者单位，图上就空着。填上 DOI 可以再查一次。', not x['units'])) if c]
    return dict(path=d, files=sorted(os.listdir(d)), text=t, note=note, views=views, pages=of)
