"""RawCheck: local web page, investigators and state in one program."""
import base64, json, multiprocessing, os, re, secrets, shutil, socket, subprocess, sys, threading, time, traceback, urllib.parse, urllib.request, webbrowser
from flask import Flask, Response, abort, jsonify, request, send_file
import lang
from rawcheck import ROOT, store, folders, news
if sys.platform == 'win32': from rawcheck import tray
else: tray = None                                                                        # no icon next to the clock elsewhere: there RawCheck runs from the command line
from rawcheck.ai import runner, prompts
from rawcheck.papers import refs, edge, kinds, intake
from rawcheck.reports import report, summary, stats, book, translate, post as posts
from rawcheck.version import VERSION, HOME as SITE, key as order
from rawcheck.folders import D
from rawcheck.ai.runner import Q
HOME = os.path.dirname(sys.executable if getattr(sys, 'frozen', False) else ROOT)
def system():
    """zh when Windows shows its own menus in Chinese, otherwise en."""
    import ctypes
    try: return 'zh' if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3ff == 4 else 'en'
    except Exception: return 'en'
def wanted(): v = store.get('lang', 'auto'); return v if v in ('zh', 'en') else system()
if sys.stdout is None: sys.stdout = sys.stderr = open(os.devnull, 'w')                     # a windowed exe has no console
app = Flask(__name__, static_folder=None); TOKEN = os.environ.get('WB_TOKEN') or secrets.token_urlsafe(24); PORT = 0; BEAT = [time.time() + 60]; SEEN = [0]; GOTO = [0, 0]; OUTSIDE = set()      # last request; last sign of a window; papers used from the command line

@app.before_request
def guard():                                                                          # other web pages must not be able to talk to this server
    if request.host not in (f'127.0.0.1:{PORT}', f'localhost:{PORT}'): abort(403)
    if request.path.startswith('/api/') and not secrets.compare_digest(request.headers.get('X-Desk') or request.args.get('t') or '', TOKEN): abort(403)
    BEAT[0] = max(BEAT[0], time.time())
@app.errorhandler(Exception)
def oops(e):
    c = getattr(e, 'code', 500)
    if not hasattr(e, 'code'): open(os.path.join(runner.BASE['data'], lang.T('错误记录.txt')), 'a', encoding='utf-8').write(time.strftime('%F %T ') + request.path + '\n' + traceback.format_exc() + '\n')
    return jsonify(error=str(getattr(e, 'description', '') or e)[:300]), c if isinstance(c, int) else 500
@app.get('/')
def index(): return Response(open(os.path.join(ROOT, 'web', 'index.html'), encoding='utf-8').read().replace('%LANG%', 'en' if lang.EN[0] else 'zh').replace('%TOKEN%', TOKEN if request.args.get('k') == TOKEN or request.cookies.get('k') == TOKEN else ''), mimetype='text/html', headers={'Set-Cookie': f'k={TOKEN}; HttpOnly; SameSite=Strict; Path=/', 'Cache-Control': 'no-store'} if request.args.get('k') == TOKEN else {'Cache-Control': 'no-store'})
@app.get('/web/<path:p>')
def web(p): f = os.path.normpath(os.path.join(ROOT, 'web', p)); return send_file(f) if f.startswith(os.path.join(ROOT, 'web')) and os.path.isfile(f) else abort(404)

# ---------------------------------------------------------------- state
LIGHT = 'id, title, doi, added, status, step, progress, note, verdict, level, engine, tokens, cost, seen, sort, batch, journal, year, date, mode, lack, did'
@app.get('/api/state')
def state():
    if 'rev' in request.args: SEEN[0] = time.time()                                    # only the page asks like this
    if request.args.get('rev') == str(store.REV[0]): return jsonify(rev=store.REV[0])
    book.changed() and book.load(); P = store.rows(f"select {LIGHT}, (select max(at) from events where paper=papers.id and kind='summary') done, (select max(at) from events where paper=papers.id) last, case when status='basic' then (length(auto)-length(replace(auto,'\"strength\": \"强\"','')))/15 else 0 end hot, case when status='basic' then (length(auto)-length(replace(auto,'\"strength\": \"中\"','')))/15 else 0 end warm from papers where id>0 order by id desc"); n = {r['paper']: r for r in store.rows("select paper, count(*) n, sum(mine='') open from findings where withdrawn='' group by paper")}; f = {r['paper']: r['n'] for r in store.rows('select paper, count(*) n from files group by paper')}
    for p in P: p['findings'] = n.get(p['id'], {}).get('n', 0); p['open'] = n.get(p['id'], {}).get('open', 0) or 0; p['files'] = f.get(p['id'], 0)
    W = {r['paper']: r for r in store.rows("select paper, count(*) n, sum(status in ('sent','answered','closed')) sent, sum(status='draft') draft from reports group by paper")}
    for p in P: w = W.get(p['id'], {}); p['sent'] = w.get('sent', 0) or 0; p['draft'] = w.get('draft', 0) or 0
    return jsonify(rev=store.REV[0], papers=P, batches=store.rows('select id, name, created, mode, done, report from batches order by id desc'), due=store.one("select count(*) n from reports where status='sent' and next>0 and next<?", time.time())['n'], now=list(Q.run), paused=bool(store.get('paused', False)), engine=store.get('engine', ''), version=VERSION, desk=intake.DESK.state(), goto=GOTO, news=news.found())
ASKED = set(); LOOKED = set(); DRAWN = set()
@app.get('/api/corr/<int:i>')
def corr(i):
    from rawcheck.papers import authors, refs; c = json.loads((store.paper(i) or abort(404))['meta'] or '{}').get('corr') or {}; f = store.one('select path from files where paper=? and name=?', i, c.get('file') or '') or abort(404)
    with refs.PDF: return Response(authors.picture(f['path'], c['page'], c['quote']), mimetype='image/png')
@app.get('/api/paper/<int:i>')
def paper(i):
    p = store.paper(i) or abort(404); a = int(request.args.get('after', 0)); E = store.rows('select * from events where paper=? and id>=? order by id', i, a); [e.update(data=json.loads(e['data'])) for e in E]; F = store.rows('select * from findings where paper=? order by instr(\'一二三\', substr(level, 1, 1)), id', i); [f.update(body=json.loads(f['body']), evidence=json.loads(f['evidence']), fig=lang.figure(json.loads(f['fig'] or 'null')), nofig=not f['fig']) for f in F]
    if i not in DRAWN and p['status'] in ('yours', 'bad', 'fine') and any(f['nofig'] and not f['withdrawn'] for f in F): DRAWN.add(i); threading.Thread(target=runner.figures, args=(i,), daemon=True).start()          # findings from before there were figures
    for k in ('history', 'session', 'auto'): p.pop(k)
    H, p['other'] = translate.known(translate.texts(p, [f for f in F if not f['withdrawn']])); t = lambda s: H.get(s, s)      # written while the window was in the other language
    codes = store.codes(p, ' '.join([p['summary'] or '', *(f['title'] + ' ' + ' '.join(map(str, f['body'].values())) for f in F)]))
    for k in ('meta', 'got', 'usage', 'used'): p[k] = json.loads(p[k] or '{}')
    if p['doi'] and 'people' not in p['meta'] and i not in ASKED and p['status'] not in ('seek', 'find'): ASKED.add(i); threading.Thread(target=runner.who, args=(i, p['doi']), daemon=True).start()      # papers from before authors were kept
    if p['meta'].get('people') and 'corr' not in p['meta'] and i not in LOOKED and p['status'] not in ('seek', 'find', 'nofile', 'read'): LOOKED.add(i); threading.Thread(target=runner.corr, args=(i,), daemon=True).start()
    if H:
        p['summary'] = t(p['summary']); [f.update(title=t(f['title']), body={k: t(v) for k, v in f['body'].items()}) for f in F]; [e.update(text=t(e['text'])) for e in E if e['kind'] in ('finding', 'summary')]
    p['meta'].pop('names', None); p['codes'] = codes; p['have'] = kinds.count(i); p['people'], p['orgs'] = report.people(p['meta']); p['meta'].pop('people', None)
    return jsonify(paper=p, events=E, findings=F, files=store.rows('select name, path, size from files where paper=? order by name', i), auto=[lang.evidence(e) for e in store.rows('select id, kind, title, text, data from evidence where paper=? order by cast(substr(id,2) as integer)', i)] if request.args.get('auto') else None, asks=[q for x, q in Q.asks if x == i])
@app.post('/api/paper/<int:i>/translate')
def paper_translate(i):
    p = store.paper(i) or abort(404); store.get('engine', '') or abort(400, '还没有选 AI，请先到设置里选'); F = [dict(f, body=json.loads(f['body'])) for f in store.rows("select title, body from findings where paper=? and withdrawn=''", i)]; N = translate.own(p, [e['text'] for e in store.rows('select text from evidence where paper=?', i)])
    try: translate.into(translate.texts(p, F), lang.EN[0], i, N)
    except translate.Untranslated as e: abort(400, str(e))
    return jsonify(ok=1)
@app.get('/api/evidence/<int:i>/<e>')
def evidence(i, e): r = store.one('select * from evidence where paper=? and id=?', i, e) or abort(404); d = json.loads(r.pop('data')); return jsonify(lang.evidence({**r, **{k: v for k, v in d.items() if k not in r}}))
@app.get('/api/pic/<int:i>/<e>/<int:n>')
def pic(i, e, n):                                                                    # a picture kept as evidence: a figure of the paper, or one drawn by hand
    r = store.one('select data from evidence where paper=? and id=?', i, e) or abort(404); f = summary.pic_file((json.loads(r['data']).get('pics') or [])[n:n + 1]); return send_file(f, max_age=3600) if f else abort(404)
@app.post('/api/paper/<int:i>/<act>')
def act(i, act):
    p = store.paper(i) or abort(404); b = request.get_json(silent=True) or {}
    if act == 'start':
        if i in Q.run or i in Q.seek: abort(409, '正在查')
        if b.get('again'): store.run('delete from findings where paper=?', i); store.run('delete from events where paper=?', i); store.put(i, session='', history='', summary='', verdict='', level='', tokens=0, cost=0, usage='{}'); b.get('all') and (store.put(i, auto=''), store.run('delete from evidence where paper=?', i))
        store.put(i, status='wait' if store.one('select 1 from files where paper=?', i) else 'seek', step='', note='', **({'meta': json.dumps({**json.loads(p['meta'] or '{}'), **({'by': {k: str(b.get(k) or '')[:80] for k in ('engine', 'model', 'effort')}} if b.get('engine') in ('api', 'claude', 'codex') else {}), **({'look': True} if b.get('look') else {})}, ensure_ascii=False)} if b.get('engine') or b.get('look') else {}), sort=time.time() if not b.get('first') else 0, **({'mode': 'all'} if b.get('ai') or b.get('again') else {}), **({'link': str(b['extra'])[:2000]} if 'extra' in b else {})); Q.wake.set()
    elif act == 'more':                                                                # more time for the basic checks; the AI only when the user wants it
        i in Q.run and abort(409, '正在查'); store.one('select 1 from files where paper=?', i) or abort(400, '这篇还没有文件'); m = json.loads(p['meta'] or '{}'); m.pop('stuck', None); m['minutes'] = max(0, min(6000, int(b.get('minutes') or 0)))
        store.put(i, meta=json.dumps(m, ensure_ascii=False), mode='all' if b.get('ai') else 'base', status='wait', step='', note='', sort=time.time()); Q.wake.set()
    elif act == 'big':
        i in Q.run and abort(409, '正在查'); U = set(b.get('urls') or []); L = [x for x in json.loads(p['got'] or '{}').get('notes') or [] if x[1] in U]; L or abort(400, '没有选文件'); need = sum(float(x[1]) for x in (re.search(r'(\d+) MB', y[2]) and (0, re.search(r'(\d+) MB', y[2])[1]) or (0, 0) for y in L)) * 1e6; free = shutil.disk_usage(runner.BASE['data']).free
        free < need * 1.5 + 2e9 and abort(400, f'硬盘不够：要下载 {need / 1e9:.1f} GB，只剩 {free / 1e9:.1f} GB')
        with Q.lock: i in Q.seek and abort(409, '正在下载'); Q.seek.add(i)
        store.put(i, status='find', step='准备下载', progress=0); threading.Thread(target=runner.big, args=(i, U, dict(status=p['status'], note=p['note'])), daemon=True).start()
    elif act == 'stop': Q.halt(i)
    elif act == 'find':                                                                # confirm a guessed DOI, type another one, or look again
        i in Q.run and abort(409, '正在查'); m = json.loads(p['meta'] or '{}'); d = refs.doi(b.get('doi', '')) if b.get('doi') else p['doi']
        if b.get('doi') and not d: abort(400, '这不像一个 DOI，应该以 10. 开头')
        if b.get('no'): store.put(i, doi='', meta=json.dumps({**m, 'guess': False, 'no': True}, ensure_ascii=False), note='请补上 DOI，或直接加文件')
        else: store.put(i, doi=d, meta=json.dumps({**m, 'guess': False, 'sure': True, 'web': True}, ensure_ascii=False), status='seek', note='', step='', sort=time.time())
    elif act == 'ask':
        q = str(b.get('q', '')).strip() or abort(400, '没有内容'); store.get('engine', '') or abort(400, '还没有选 AI，请先到设置里选')
        store.event(i, 'user', q); Q.asks.append((i, q)); Q.wake.set()
    elif act == 'seen': store.put(i, seen=1)
    elif act == 'doi':
        d = refs.doi(b.get('doi', '')) or abort(400, '这不像一个 DOI，应该以 10. 开头'); m = json.loads(p['meta'] or '{}'); m.pop('people', None); m.pop('funds', None); store.put(i, doi=d, meta=json.dumps(m, ensure_ascii=False)); ASKED.add(i); threading.Thread(target=runner.who, args=(i, d), daemon=True).start()
    elif act == 'read': m = json.loads(p['meta'] or '{}'); m['read'] = bool(b.get('yes')); store.put(i, meta=json.dumps(m, ensure_ascii=False)); report.auto(i)      # the user has read the article somewhere else
    elif act == 'hold': intake.DESK.decide(i, int(b.get('at', -1)), bool(b.get('yes')), str(b.get('kind', '')))
    elif act == 'rename': store.put(i, title=str(b.get('title', '')).strip()[:300] or p['title'])
    elif act == 'delete': Q.halt(i); [store.run(f'delete from {t} where paper=?', i) for t in ('files', 'events', 'evidence', 'findings', 'reports')]; store.run('delete from papers where id=?', i)
    elif act == 'files': [store.run('insert into files(paper, path, name, size) values(?,?,?,?)', i, f['path'], f['name'], f.get('size', 0)) for f in b.get('files', []) if os.path.isfile(f['path'])]; kinds.update(i); runner.renew(i, [f['name'] for f in b.get('files', [])]); store.put(i, status='wait' if b.get('go', True) else 'stop', sort=time.time()); Q.wake.set()
    else: abort(404)
    return jsonify(ok=1)
@app.post('/api/finding/<int:f>')
def finding(f):
    r = store.one('select * from findings where id=?', f) or abort(404); b = request.get_json(); store.run('update findings set mine=?, note=?, level=? where id=?', b.get('mine', r['mine']), b.get('note', r['note']), b.get('level', r['level']), f)
    if r['paper'] not in Q.run: runner.settle(r['paper'])
    report.auto(r['paper'])
    return jsonify(ok=1)

# ---------------------------------------------------------------- adding papers
DATA_EXT = None
def useful(n): e = n.lower().rsplit('.', 1)[-1]; return e in kinds.USE and not os.path.basename(n).startswith(('~$', '._'))
@app.post('/api/upload')
def upload():
    n = re.sub(r'[<>:"|?*\x00-\x1f]', '_', urllib.parse.unquote(request.args['name'])).replace('\\', '/').strip('/'); n = '/'.join(s for s in n.split('/') if s not in ('', '.', '..')); d = os.path.join(runner.BASE['data'], D('材料'), re.sub(r'\W', '', request.args['batch'])[:40], *n.split('/')); os.makedirs(os.path.dirname(d), exist_ok=True)
    with open(d, 'wb') as f:
        while (c := request.stream.read(1 << 20)): f.write(c)
    return jsonify(path=d, name=n, size=os.path.getsize(d))
@app.post('/api/folder')
def folder():
    d = str(request.get_json()['path']).strip().strip('"'); os.path.exists(d) or abort(400, '找不到这个位置')
    if os.path.isfile(d): return jsonify(files=[dict(path=d, name=os.path.basename(d), size=os.path.getsize(d))])
    L = []
    for a, _, fs in os.walk(d):
        for f in fs:
            p = os.path.join(a, f)
            if useful(f): L.append(dict(path=p, name=os.path.relpath(p, os.path.dirname(d.rstrip('\\/'))).replace(os.sep, '/'), size=os.path.getsize(p)))
            len(L) > 20000 and abort(400, '文件太多，请选更小的文件夹')
    return jsonify(files=L)
@app.post('/api/add')
def add():
    b = request.get_json(); out = []; mode = 'base' if b.get('mode') == 'base' else 'all'
    for g in b['papers']:
        F = [f for f in g.get('files', []) if os.path.isfile(f['path'])]; q = str(g.get('find') or '').strip()[:600]; d = refs.doi(q); q and g.update(doi=d or g.get('doi', '')); q and not F and g.update(title='' if d else q)
        i = store.run('insert into papers(title, doi, link, added, status, sort, mode) values(?,?,?,?,?,?,?)', g.get('title') or d or (F and F[0]['name'].split('/')[-1]) or '未命名', g.get('doi', ''), g.get('extra', ''), time.time(), 'wait' if F and b.get('go', True) else 'stop' if F else 'seek' if q else 'empty', 0 if b.get('first') else time.time(), mode); store.put(i, meta=json.dumps(dict(fill=bool(g.get('fill')), web=True, **({'raw': q} if q and not d else {})), ensure_ascii=False)); [store.run('insert into files(paper, path, name, size) values(?,?,?,?)', i, f['path'], f['name'], f.get('size', 0)) for f in F]; F and kinds.update(i); out.append(i)
    Q.wake.set(); return jsonify(ids=out)
@app.post('/api/desk')
def desk():
    """The browser window in which the user downloads articles."""
    b = request.get_json(silent=True) or {}
    try:
        if b.get('row'): R = [int(x) for x in b['row']][:2000]; intake.DESK.open(R[0], R)
        elif b.get('open'): intake.DESK.open(int(b['open']))
        elif b.get('next'): intake.DESK.next()
        elif b.get('front'): intake.DESK.front()
        elif b.get('stop'): intake.DESK.stop()
    except RuntimeError as e: abort(400, str(e))
    return jsonify(intake.DESK.state())
@app.post('/api/queue')
def queue():
    b = request.get_json()
    if 'paused' in b: store.set_('paused', bool(b['paused']))
    if b.get('all'): [store.put(p['id'], status='wait', sort=time.time()) for p in store.rows("select id from papers where status in ('stop','fail','basic')" + (' and batch=%d' % int(b['batch']) if b.get('batch') else '')) if store.one('select 1 from files where paper=?', p['id'])]
    Q.wake.set(); return jsonify(ok=1)

# ---------------------------------------------------------------- a whole list of papers
@app.post('/api/parse')
def parse():
    n = urllib.parse.unquote(request.args.get('name', '')); b = request.stream.read(200_000_000)
    try: f, L = refs.parse(b, n)
    except Exception as e: abort(400, f'这个文件没读成：{str(e)[:160]}')
    a = len(L); L = refs.merge(L); have = {p['doi'] for p in store.rows("select doi from papers where doi<>''")}; [x.update(known=bool(x['doi'] and x['doi'] in have)) for x in L]; return jsonify(format=f, items=L, twice=a - len(L))
@app.post('/api/batch')
def batch():
    b = request.get_json(); L = refs.merge([dict(refs.item(), **x) for x in b['items']]); L or abort(400, '清单是空的'); mode = b.get('mode') if b.get('mode') in ('sift', 'all', 'base') else 'all'; k = store.run('insert into batches(name, created, mode, source, sift) values(?,?,?,?,?)', str(b.get('name') or time.strftime('%m-%d 的清单'))[:120], time.time(), mode, str(b.get('source', ''))[:200], b['sift'] if b.get('sift') in ('强', '强中') else '强中'); t = time.time()
    for n, x in enumerate(L): store.run('insert into papers(title, doi, added, status, sort, batch, journal, year, mode, meta) values(?,?,?,?,?,?,?,?,?,?)', x['title'] or x['raw'][:200] or x['doi'], x['doi'], t, 'seek', t + n * 1e-4, k, x['journal'], x['year'], mode, json.dumps(dict(raw=x['raw'], authors=x['authors'][:8]), ensure_ascii=False))
    Q.wake.set(); return jsonify(id=k, papers=len(L))
@app.get('/api/over/<int:k>')
def over(k):
    b = store.one('select * from batches where id=?', k) if k else dict(id=0, name='全部论文', mode='', done=0, report=''); b or abort(404); P = store.rows('select * from papers where id>0' + (' and batch=?' if k else '') + ' order by id', *([k] if k else [])); q = ','.join(str(p['id']) for p in P) or '0'; F = store.rows(f"select id, paper, level, title, mine from findings where paper in ({q}) and withdrawn='' and mine<>'no' order by instr('一二三', substr(level, 1, 1)), id"); L = {}; [L.setdefault(f['paper'], f) for f in F]; T = {p['id']: p for p in P}
    hits = lambda p: [sum(e.get('strength') == s for e in json.loads(p['auto'] or '[]')) for s in '强中弱'] if p['status'] == 'fail' and p['auto'] else None
    need = [dict(id=p['id'], title=p['title'], doi=p['doi'], journal=p['journal'], year=p['year'], note=p['note'], status=p['status'], used=json.loads(p['used'] or '{}'), hits=hits(p), stuck=json.loads(p['meta'] or '{}').get('stuck'), guess=bool(json.loads(p['meta'] or '{}').get('guess')), land=json.loads(p['got'] or '{}').get('land') or (p['doi'] and 'https://doi.org/' + p['doi'])) for p in P if p['status'] in ('nofile', 'empty', 'fail')]
    done = ('yours', 'bad', 'fine', 'clean', 'basic'); rank = lambda p: (p['id'] not in L, {'一': 0, '二': 1, '三': 2}.get(L[p['id']]['level'][:1], 3) if p['id'] in L else 0, p['status'] not in done, p['id'])
    short = [dict(id=p['id'], title=p['title'], status=p['status'], level=L[p['id']]['level'] if p['id'] in L else '', what=L[p['id']]['title'] if p['id'] in L else '', read=bool(json.loads(p['meta'] or '{}').get('read'))) for p in sorted((p for p in P if 'text' in p['lack']), key=rank)]
    top = [dict(id=i, title=T[i]['title'], journal=T[i]['journal'], year=T[i]['year'], level=f['level'], what=f['title'], status=T[i]['status'], lack=T[i]['lack'], blocked=kinds.blocked(T[i]), open=sum(not x['mine'] for x in F if x['paper'] == i), n=sum(x['paper'] == i for x in F)) for i, f in sorted(L.items(), key=lambda t: (t[1]['level'][:1] != '一', t[1]['level'][:1] != '二', t[0]))]
    H = translate.known([(x['what'], 'said') for x in top])[0]; [x.update(what=H.get(x['what'], x['what'])) for x in top]
    return jsonify(batch=b, n=summary.numbers(P), levels={l: sum(f['level'] == l for f in L.values()) for l in summary.LV}, status={s: sum(p['status'] == s for p in P) for s in {p['status'] for p in P}}, need=need, short=short, top=top, ledger=report.ledger(k), tokens=sum(p['tokens'] or 0 for p in P), cost=sum(p['cost'] or 0 for p in P))
@app.get('/api/stats/<int:k>')
def stat(k): return jsonify(stats.table(store.rows('select * from papers where id>0' + (' and batch=?' if k else '') + ' order by id', *([k] if k else []))))
@app.get('/api/gain/<int:k>')
def gain(k): return jsonify(stats.gain(k))
@app.get('/api/light/<int:k>')
def light(k):
    """Papers that only had their numbers compared, the ones with the most to read first, and what a paper has cost so far."""
    P = store.rows("select id, title, lack, journal, year from papers where id>0 and status in ('clean','basic')" + (' and batch=?' if k else '') + ' order by id', *([k] if k else [])); g = lambda p: 'text' in p['lack'].split() and 2 + ('data' in p['lack'].split()) or int('data' in p['lack'].split()); u = [r['tokens'] for r in store.rows('select tokens from papers where tokens>0 and id>0')]
    return jsonify(papers=sorted((dict(p, group=g(p)) for p in P), key=lambda p: (p['group'], p['id'])), each=round(sum(u) / len(u)) if len(u) > 2 else 0, seen=len(u))
@app.post('/api/over/<int:k>/<act>')
def over_act(k, act):
    w = ' and batch=%d' % k if k else ''; b = request.get_json(silent=True) or {}
    if act == 'report': f = summary.write(k); k and store.run('update batches set report=? where id=?', f, k); return jsonify(path=f)
    if act == 'retry': [store.put(p['id'], status='seek', note='') for p in store.rows(f"select id, meta from papers where status='nofile'{w}") if not json.loads(p['meta'] or '{}').get('guess')]
    elif act == 'letters': return jsonify(n=sum(report.auto(p['id'], True) for p in store.rows(f"select id from papers where status='bad'{w}")))
    elif act == 'ai':                                                                     # only the papers that were ticked, in the order of the list
        ok = {p['id'] for p in store.rows(f"select id from papers where status in ('clean','basic'){w}")}; I = [i for i in dict.fromkeys(b.get('ids') or []) if i in ok]; I or abort(400, '没有选中论文'); store.get('engine') or abort(400, '还没有选 AI，请到“设置”里选'); t = time.time()
        for n, i in enumerate(I): store.put(i, status='wait' if store.one('select 1 from files where paper=?', i) else 'seek', mode='all', note='', sort=t + n * 1e-4)          # brought in from elsewhere: the files have to be found first
        store.run(f"update batches set done=0 where id in (select batch from papers where id in ({','.join(map(str, I))}))"); Q.wake.set(); return jsonify(n=len(I))
    elif act == 'rename' and k: store.run('update batches set name=? where id=?', str(b.get('name', '')).strip()[:120] or '清单', k)
    elif act == 'delete' and k:
        for p in store.rows('select id from papers where batch=?', k): Q.halt(p['id']); [store.run(f'delete from {t} where paper=?', p['id']) for t in ('files', 'events', 'evidence', 'findings', 'reports')]
        store.run('delete from papers where batch=?', k); store.run('delete from batches where id=?', k)
    else: abort(404)
    k and store.run('update batches set done=0 where id=?', k) if act == 'retry' else None; Q.wake.set(); return jsonify(ok=1)

# ---------------------------------------------------------------- raising a concern
@app.get('/api/paper/<int:i>/report')
def paper_report(i):
    p = store.paper(i) or abort(404); now = {f['id'] for f in store.rows("select id from findings where paper=? and withdrawn='' and mine='yes'", i)}; R = [r for r in store.rows('select * from reports where paper=? order by id', i)]
    T = report.targets(i); money, thanks = report.money(i)
    for r in R:
        r['contact'] = json.loads(r['contact'] or '{}'); t = next((t for t in T if t['id'] == r['target'] or t['kind'] == r['kind'] == 'journal'), None)
        if t and r['status'] in ('draft', 'fail', 'writing') and t['contact'] and t['contact'] != r['contact']: r['contact'] = t['contact']; r['target'] = t['id']; store.run('update reports set contact=?, target=? where id=?', json.dumps(t['contact'], ensure_ascii=False), t['id'], r['id'])      # the directory may have been corrected since
        r['stale'] = r['status'] == 'draft' and set(json.loads(r['findings'] or '[]')) != set(report.chosen(i)); d = report.folder(dict(r, paper=i)); r['folder'] = d if os.path.isdir(d) else ''; report.named(r)
    m = json.loads(p['meta'] or '{}'); return jsonify(targets=T, funds=money, thanks=thanks, reports=R, confirmed=len(now), blocked=kinds.blocked(p), read=bool(m.get('read')), lack=p['lack'], retracted=bool(m.get('retracted')), corrected=bool(m.get('corrected')))
@app.post('/api/paper/<int:i>/report')
def paper_write(i):
    store.one("select 1 from findings where paper=? and withdrawn='' and mine='yes'", i) or abort(400, '先在“结论”里核对，点“确认有问题”，才能写举报信'); kinds.blocked(store.paper(i)) and abort(400, '这篇还没有正文，先补上正文，或者勾上“我看过正文了”'); store.get('engine', '') or abort(400, '还没有选 AI，请先到设置里选'); return jsonify(ids=report.write(i, request.get_json()['targets']))
@app.post('/api/report/<int:k>')
def report_edit(k): store.one('select 1 from reports where id=?', k) or abort(404); report.move(k, request.get_json()); return jsonify(ok=1)
@app.post('/api/report/<int:k>/<act>')
def report_act(k, act):
    r = store.one('select * from reports where id=?', k) or abort(404); b = request.get_json(silent=True) or {}
    if act == 'delete': store.run('delete from reports where id=?', k); return jsonify(ok=1)
    if act == 'pack':
        b.get('checked') or abort(400, '先勾选“我已经打开原文件核对过”'); m = re.search(r'【[^】]*】', r['subject'] + r['body']); m and r['kind'] != 'pubpeer' and abort(400, f'信里还有没填的地方：{m[0]}'); set(json.loads(r['findings'])) == set(report.chosen(r['paper'])) or abort(400, '写完信以后结论又改过，请重写这封'); 
        try: return jsonify(**report.pack(k))
        except translate.Untranslated as e: abort(400, str(e))
    if act == 'mail': f = os.path.join(report.folder(r), lang.T('邮件草稿.eml')); os.path.exists(f) or abort(400, '先准备附件'); os.startfile(f); return jsonify(ok=1)
    abort(404)
@app.get('/api/contacts')
def contacts(): L, bad = book.load(); return jsonify(contacts=L, path=book.path(), bad=[dict(line=n, text=t[:120]) for n, t in bad[:20]], busy=0 in Q.run)
@app.post('/api/contacts')
def contact():
    b = request.get_json()
    if b.get('gone'): book.remove(str(b.get('id'))); return jsonify(ok=1)
    if b.get('checked_by_me'):                                                             # the user has looked at an entry that the AI wrote
        c = next((c for c in book.load()[0] if c['id'] == b.get('id')), None) or abort(404); c.pop('by', None); return jsonify(id=book.save({**c, 'checked': time.strftime('%Y-%m-%d')}))
    b.pop('by', None); str(b.get('name') or '').strip() or abort(400, '要写名称'); return jsonify(id=book.save(b))
@app.get('/api/helper')
def helper_log(): E = store.rows('select * from events where paper=0 and id>? order by id', int(request.args.get('after', 0))); [e.update(data=json.loads(e['data'])) for e in E]; return jsonify(events=E[-80:], busy=0 in Q.run, web=store.get('engine', '') in ('claude', 'codex'))
@app.post('/api/helper')
def helper():
    b = request.get_json()
    if b.get('stop'): Q.halt(0)
    elif b.get('clear'): 0 in Q.run and abort(409, '助手还在忙，等它做完'); store.run('delete from events where paper=0'); store.put(0, session='', history='')
    else: q = str(b.get('q', '')).strip() or abort(400, '没有内容'); runner.helper(q[:4000])
    return jsonify(ok=1)

# ---------------------------------------------------------------- settings
tail = lambda k: '…' + k[-4:] if k else ''
@app.get('/api/settings')
def settings():
    s = store.get('api') or {}; k = store.open_key(s.pop('key', '')) if s.get('key') else ''; return jsonify(lang='en' if lang.EN[0] else 'zh', version=VERSION, site=SITE, lang_set=store.get('lang', 'auto'), lang_sys=system(), helper=store.paper(0)['usage'], engine=store.get('engine', ''), api=s, key=('…' + k[-4:]) if k else '', claude_model=store.get('claude_model', ''), codex_model=store.get('codex_model', ''), claude_effort=store.get('claude_effort', ''), codex_effort=store.get('codex_effort', ''), offered={n: runner.offered(n) for n in ('claude', 'codex')}, checks=runner.checks(), parallel=store.get('parallel', 4), parallel_ai=store.get('parallel_ai', 6), limit=store.get('limit', 300), minutes=store.get('minutes', 30), gpu=store.get('gpu', True), card=runner.card_state(), auto_letters=store.get('auto_letters', False), repos=store.get('repos', True), browser=store.get('browser', False), autoreport=store.get('autoreport', True), sign=store.get('sign', ''), oa_key=tail(refs.KEYS.get('oa')), cr_key=tail(refs.KEYS.get('cr')), cr_mail=store.get('cr_mail', ''), news_on=store.get('news_on', True), bad_keys=sorted(refs.KEYS.get('bad') or ()), data=runner.BASE['data'], mcp=runner.BASE['url'])
@app.post('/api/news')
def ask_news():
    try: n = news.look()
    except Exception: abort(502, '连不上官网，过一会儿再试')
    n and store.get('news_skip') == n['version'] and store.set_('news_skip', ''); return jsonify(news=n, version=VERSION)
@app.get('/api/local/<n>')
def local(n): return jsonify(runner.local_state(n)) if n in ('claude', 'codex') else abort(404)
@app.post('/api/settings')
def save():
    b = request.get_json(); b.get('engine', '') in ('', 'claude', 'codex', 'api') or abort(400, '没有这个 AI')
    for n in ('claude', 'codex'):                                                    # these become options of a program: nothing else may get in
        m = b.get(n + '_model') or ''; e = b.get(n + '_effort') or ''; isinstance(m, str) and re.fullmatch(r'([A-Za-z0-9][\w.:/\[\]-]{0,120})?', m) or abort(400, '模型名写法不对'); e in ('', *runner.EFFORT) or abort(400, '没有这一档推理强度')
    'gpu' in b and bool(b['gpu']) != store.get('gpu', True) and (store.set_('gpu', bool(b['gpu'])), runner.MATCH.renew())
    [store.set_(k, b[k]) for k in ('engine', 'claude_model', 'codex_model', 'claude_effort', 'codex_effort', 'auto_letters', 'repos', 'autoreport', 'browser', 'news_on', 'news_skip') if k in b]; 'checks' in b and (store.set_('checks', [c for c in runner.CHECKS if c in b['checks']]), store.set_('checks_known', runner.CHECKS)); 'sign' in b and store.set_('sign', str(b['sign'])[:200]); b.get('lang') in ('auto', 'zh', 'en') and (store.set_('lang', b['lang']), book.relang(wanted() == 'en')); [store.set_(k, max(lo, min(hi, int(b[k])))) for k, lo, hi in (('parallel', 1, 8), ('parallel_ai', 1, 12), ('limit', 10, 5000), ('minutes', 0, 6000)) if str(b.get(k, '')).isdigit()]; Q.wake.set()
    for k in ('oa_key', 'cr_key'):
        if k in b: v = str(b[k]).strip(); store.set_(k, store.lock_key(v) if v else '')
    if 'cr_mail' in b:
        v = str(b['cr_mail']).strip(); not v or re.fullmatch(r'[\w.+-]+@[\w-]+(\.[\w-]+)+', v) or abort(400, '给 Crossref 的联系邮箱写法不对'); store.set_('cr_mail', v)
    {'oa_key', 'cr_key', 'cr_mail'} & set(b) and runner.keys()
    if 'api' in b: s = {**(store.get('api') or {}), **{k: b['api'][k] for k in ('protocol', 'base', 'model', 'vision', 'name') if k in b['api']}}; b['api'].get('key') and s.update(key=store.lock_key(b['api']['key'].strip())); store.set_('api', s)
    return jsonify(ok=1)
@app.get('/api/card')
def card(): return jsonify(runner.card_state())
@app.post('/api/card')
def card_do():
    """The library for the graphics card: do = install, stop or remove."""
    d = request.get_json().get('do'); c = runner.card_state()
    if d == 'stop': runner.gpu.S['stop'] = True
    elif c['job']['busy']: abort(409, '正在装显卡组件，等它装完')
    elif d == 'install': c['cannot'] and abort(400, '这台电脑用不了显卡组件'); runner.card_install()
    elif d == 'remove': runner.card_remove() or abort(409, '正在用显卡比对，等这一批比完再删')
    else: abort(400)
    return jsonify(runner.card_state())
@app.post('/api/edge')
def edge_open():
    """Open the separate browser window, so that the user can sign in to the library in it."""
    from rawcheck.papers import edge; edge.E.show(); return jsonify(ok=1)
@app.post('/api/trykey')
def trykey(): b = request.get_json(); ok, t = runner.try_key(b['which'] if b.get('which') in ('oa', 'cr', 'mail') else abort(400), str(b.get('value') or '')); return jsonify(ok=ok, text=t)
@app.post('/api/test')
def test():
    """List the models, then one tiny request that needs a tool: an investigator that cannot call tools is no use."""
    b = request.get_json(); s = {**(store.get('api') or {}), **{k: v for k, v in b.items() if k != 'key'}}; b.get('key') and s.update(key=store.lock_key(b['key'].strip())); L = []; e = ''
    try: L = runner.models(s)
    except Exception as x: e = f'{getattr(x, "code", "") or getattr(x, "reason", x)}'
    if b.get('only_models') or not s.get('model'): return jsonify(models=L, error='' if L else f'没有读到模型列表（{e}），可以手动填模型名')
    t = dict(name='ping', description='测试用。收到要求时调用它。', input_schema=dict(type='object', properties=dict(word=dict(type='string')), required=['word'])); m = [dict(role='user', content='请调用 ping 工具，word 填 ok。')]
    try:
        if s['protocol'] == 'anthropic': r = runner.post(runner.url(s, '/messages'), runner.headers(s), dict(model=s['model'], max_tokens=2000, tools=[t], messages=m), 90); ok = any(c['type'] == 'tool_use' for c in r['content'])
        else: r = runner.post(runner.url(s, '/chat/completions'), runner.headers(s), dict(model=s['model'], messages=m, tools=[dict(type='function', function=dict(name='ping', description=t['description'], parameters=t['input_schema']))]), 90); ok = bool(r['choices'][0]['message'].get('tool_calls'))
        return jsonify(models=L, ok=ok, error='' if ok else '连上了，但这个模型没有调用工具，查不了论文，请换一个')
    except Exception as x: return jsonify(models=L, ok=False, error=str(x)[:300])

# ---------------------------------------------------------------- MCP: the same tools for Claude Code, Codex and any other program that speaks it
@app.route('/mcp/<key>', methods=['POST', 'GET', 'DELETE'])
def mcp(key):
    pid = runner.MCP[key] if key in runner.MCP else abort(404)
    if request.method != 'POST': return Response(status=405)
    m = request.get_json(); many = isinstance(m, list); R = [r for r in map(lambda q: rpc(pid, q), m if many else [m]) if r]; return jsonify(R if many else R[0]) if R else Response(status=202)
def rpc(pid, q):
    if 'id' not in q: return None
    n, a = q.get('method'), q.get('params') or {}; ok = lambda r: dict(jsonrpc='2.0', id=q['id'], result=r)
    if n == 'initialize': return ok(dict(protocolVersion=a.get('protocolVersion', '2025-06-18'), capabilities=dict(tools={}), serverInfo=dict(name='bench', version=VERSION)))
    if n == 'ping': return ok({})
    if n == 'tools/list': return ok(dict(tools=[dict(name=t['name'], description=t['description'], inputSchema=t['input_schema'], annotations=dict(readOnlyHint=True)) for t in runner.tools(pid)]))
    if n == 'tools/call':
        try: t, im = runner.use(pid, a.get('name'), a.get('arguments')); return ok(dict(content=[dict(type='text', text=t[:30000])] + ([dict(type='image', data=base64.b64encode(im).decode(), mimeType='image/jpeg')] if im else [])))
        except runner.Stopped: return ok(dict(content=[dict(type='text', text='用户已经让调查停下。')], isError=True))
        except Exception as e: return ok(dict(content=[dict(type='text', text=f'出错：{e}')], isError=True))
    return dict(jsonrpc='2.0', id=q['id'], error=dict(code=-32601, message='no such method'))

# ---------------------------------------------------------------- the command line (cli.py): the investigator is whoever types
@app.get('/api/cli/tools')
def cli_tools(): return jsonify(tools=runner.tools(1))
@app.get('/api/cli/guide')
def cli_guide(): return jsonify(text=runner.system(1) + prompts.CLI)
@app.post('/api/cli/open')
def cli_open():
    """One window is enough, however often an AI asks: if one is open it goes to the paper, and it follows what is done by itself."""
    i = int(request.get_json().get('paper') or 0); i and (store.paper(i) or abort(404, '没有这个编号的论文')); there = time.time() - SEEN[0] < 75
    if there: GOTO[:] = [GOTO[0] + 1, i]; store.REV[0] += 1
    else: SEEN[0] = time.time(); os.environ.get('WB_NOSHOW') or show(f'{runner.BASE["url"]}/?k={TOKEN}' + (f'#p{i}' if i else ''))
    return jsonify(ok=1, there=there)
@app.post('/api/cli/stop')
def cli_stop():
    if not os.environ.get('WB_CLI') or SEEN[0] > time.time() - 75: return jsonify(ok=0)       # a window is looking at it
    threading.Timer(.4, leave).start(); return jsonify(ok=1)
@app.post('/api/cli/<int:i>/<name>')
def cli_use(i, name):
    p = store.paper(i) if i else None; p or abort(404, f'没有编号是 {i} 的论文'); any(t['name'] == name for t in runner.tools(i)) or abort(404, '没有这个工具'); store.one('select 1 from files where paper=?', i) or abort(400, '这篇还没有文件')
    if i not in OUTSIDE: OUTSIDE.add(i); store.event(i, 'note', '下面是命令行里的 AI 或人查的。')
    try:
        with Q.lend(i): t, im = runner.use(i, name, request.get_json(silent=True) or {}); f = ''; name in ('record_finding', 'withdraw_finding', 'finish') and (runner.settle(i), store.put(i, seen=0))
    except runner.Stopped: abort(409, '已在窗口里停下')
    except RuntimeError as e: abort(409, str(e))
    if im: d = os.path.join(runner.BASE['data'], D('临时')); os.makedirs(d, exist_ok=True); f = os.path.join(d, f'page_{i}_{time.strftime("%H%M%S")}_{secrets.token_hex(2)}.jpg'); open(f, 'wb').write(im)
    return jsonify(text=t, image=f)

# ---------------------------------------------------------------- output
@app.post('/api/export')
def export():
    """The list of problems. With dry=1 only the numbers, so that the dialog can say what will come out."""
    b = request.get_json(); k = int(b.get('batch') or 0); ids = [int(x) for x in b.get('ids') or []] or [p['id'] for p in store.rows('select id from papers where id>0' + (' and batch=?' if k > 0 else ' and batch=0' if k < 0 else '') + ' order by id', *([k] if k > 0 else []))]; P = summary.choose(ids, b.get('only'), [l for l in b.get('levels') or summary.LV if l in summary.LV])
    if b.get('dry'): return jsonify(papers=len(P), findings=sum(len(p['findings']) for p in P), open=sum(not f['mine'] for p in P for f in p['findings']))
    P or abort(400, '没有符合条件的结论'); return jsonify(**summary.export(P, b.get('parts') or ['html', 'xlsx']))
@app.post('/api/pack')
def pack_write():
    """Checked papers into one file, for another RawCheck."""
    from rawcheck.reports import pack; b = request.get_json()
    try: return jsonify(**pack.write(str(b['path']), int(b.get('batch') or 0), b.get('files') or 'odd'))
    except (ValueError, OSError) as e: abort(400, str(e))
@app.post('/api/free')
def free_files():
    from rawcheck.reports import pack; b = request.get_json(); return jsonify(**pack.free(int(b.get('batch') or 0), bool(b.get('go'))))
@app.post('/api/merge')
def pack_read():
    """Papers that another RawCheck has checked. What is known here is never overwritten, unless the user asks for it."""
    from rawcheck.reports import pack; b = request.get_json()
    try: return jsonify(**pack.read(str(b['path']), bool(b.get('replace')), bool(b.get('dry'))))
    except (ValueError, OSError) as e: abort(400, str(e))
@app.get('/api/post/<int:i>')
def post_draft(i): store.paper(i) or abort(404); return jsonify(**posts.draft(i))
@app.post('/api/post/<int:i>')
def post_make(i):
    """Pictures and text for a post, from the findings the user has confirmed. They are only written to a folder."""
    b = request.get_json(silent=True) or {}; store.paper(i) or abort(404)
    try: return jsonify(**posts.make(i, b.get('pages'), b.get('authors', True)))
    except (ValueError, RuntimeError) as e: abort(400, str(e))
SHOW = dict(pdf='application/pdf', png='image/png', jpg='image/jpeg', jpeg='image/jpeg', gif='image/gif', txt='text/plain', csv='text/plain', tsv='text/plain', dat='text/plain', md='text/plain', py='text/plain', m='text/plain', r='text/plain')      # what a browser can show; never as a web page, the file comes from outside
OFFICE = ('.xlsx', '.xls', '.docx', '.doc')
def owned(i, path):
    """Only files of this paper, those that wait for the user's word included."""
    p = os.path.normpath(path or ''); H = [x['path'] for x in json.loads((store.paper(i) or abort(404))['meta'] or '{}').get('hold') or []]; return p if any(os.path.normpath(q) == p for q in H + [f['path'] for f in store.rows('select path from files where paper=?', i)]) and os.path.isfile(p) else abort(404, '这个文件不在了')
@app.get('/api/look/<int:i>')
def look(i):
    p = owned(i, request.args.get('path')); t = SHOW.get(p.lower().rsplit('.', 1)[-1]) or abort(400, '浏览器显示不了这种文件'); r = send_file(p, mimetype=t, download_name=os.path.basename(p)); r.headers['X-Content-Type-Options'] = 'nosniff'; return r
@app.post('/api/look/<int:i>')
def look_office(i):
    p = owned(i, request.get_json().get('path')); p.lower().endswith(OFFICE) or abort(400, '这种文件不能直接打开'); os.startfile(p); return jsonify(ok=1)
@app.post('/api/open')
def open_():
    b = request.get_json(); p = os.path.normpath(b['path']); ok = p.startswith(os.path.normpath(runner.BASE['data'])) or store.one('select 1 from files where path=?', p); ok and os.path.exists(p) or abort(404)
    if b.get('run') and p.startswith(os.path.normpath(runner.BASE['data'])) and p.lower().endswith(('.html', '.pdf', '.xlsx', '.png')): os.startfile(p); return jsonify(ok=1)
    subprocess.Popen(['explorer', '/select,', p] if os.path.isfile(p) else ['explorer', p]); return jsonify(ok=1)
@app.post('/api/beat')
def beat(): BEAT[0] = SEEN[0] = time.time(); return jsonify(ok=1)
@app.post('/api/bye')
def bye():
    SEEN[0] = 0
    def gone(): SEEN[0] or TRAY and TRAY[0].closed()                                       # a page that is only loaded again is back by then
    threading.Timer(4, gone).start(); return jsonify(ok=1)

# ---------------------------------------------------------------- start
def show(u):
    e = report.browser()
    if e: subprocess.Popen([e, f'--app={u}', '--window-size=1440,920']); return
    webbrowser.open(u)
def switch(v, n):
    """An older version is busy. Without a question the old window would open and nobody would know why."""
    if os.environ.get('WB_CLI'): return False
    if os.environ.get('WB_SWITCH'): return os.environ['WB_SWITCH'] == 'yes'
    import ctypes
    t = (f'旧版 {v} 还开着，正在查 {n} 篇论文。\n\n现在换成新版 {VERSION} 吗？\n\n选“是”：关掉旧版，打开新版。论文和结论都在，正在查的会重新查。\n选“否”：先用旧版，等它查完再换。' if system() == 'zh' else f'RawCheck {v} is still open and checking {n} paper{"s" if n > 1 else ""}.\n\nSwitch to version {VERSION} now?\n\nYes: close the old version and open the new one. All papers and findings are kept; what is being checked starts again.\nNo: stay with the old version until it is done.')
    return ctypes.windll.user32.MessageBoxW(None, t, f'RawCheck {VERSION}', 0x4 | 0x20 | 0x10000 | 0x40000) == 6           # yes or no, in front of other windows
TRAY = []
def count(): n = {r['status']: r['n'] for r in store.rows('select status, count(*) n from papers where id>0 group by status')}; return sum(n.get(k, 0) for k in ('find', 'read', 'check', 'work', 'ask')), n.get('wait', 0) + n.get('seek', 0), bool(store.get('paused', False))
def window():
    """What a click on the icon does: the window that is open, or a new one"""
    if os.environ.get('WB_NOSHOW'): SHOWN.append(time.time()); return
    tray and tray.front() or show(f'{runner.BASE["url"]}/?k={TOKEN}')
SHOWN = []
def leave():
    TRAY and TRAY[0].remove(); store.PATH and Q.close()
    [b.close() for b in Q.idle.values()]; edge.E.close()
    try: os.remove(os.path.join(runner.BASE['data'], '正在运行.json'))
    except OSError: pass
    os._exit(0)
def main():
    global PORT
    call = lambda r, p, b=None: json.loads(urllib.request.urlopen(urllib.request.Request(r['url'] + p, json.dumps(b).encode() if b is not None else None, {'X-Desk': r['token'], 'content-type': 'application/json'}), timeout=12).read())
    for r in folders.running(HOME):
        try:
            old = call(r, '/api/state'); n = sum(p['status'] in ('find', 'read', 'check', 'work', 'ask') for p in old['papers']) or len(old.get('now') or [])
            if order(old.get('version')) >= order(VERSION) or n and not switch(old.get('version'), n):                     # already open: show that window
                os.environ.get('WB_NOSHOW') or os.environ.get('WB_CLI') or show(f"{r['url']}/?k={r['token']}"); return
            port = r['url'].rsplit(':', 1)[1]; o = subprocess.run(['netstat', '-ano', '-p', 'TCP'], capture_output=True, text=True, creationflags=runner.NOWIN).stdout      # an older version is still in the background: this one takes over
            for l in o.splitlines():
                if f'127.0.0.1:{port} ' in l and 'LISTENING' in l: subprocess.run(['taskkill', '/T', '/F', '/PID', l.split()[-1]], capture_output=True, creationflags=runner.NOWIN); time.sleep(1); break
        except Exception: pass
    d = folders.choose(HOME); L = os.path.join(d, '正在运行.json'); folders.remember(d)
    s = socket.socket(); s.bind(('127.0.0.1', int(os.environ.get('WB_PORT', 0)))); PORT = s.getsockname()[1]; s.close(); runner.BASE.update(url=f'http://127.0.0.1:{PORT}', data=d); lang.load(os.path.join(ROOT, 'web', 'en.txt')); store.open_db(os.path.join(d, '工作台.db')); lang.EN[0] = wanted() == 'en'; book.BASE['dir'] = d; runner.keys(); edge.BASE['dir'] = os.path.join(d, 'Browser'); folders.tidy(d, store, lambda r: report.folder(r, new=True)); store.run("insert or ignore into papers(id, title, added, status) values(0, '', 0, 'helper')"); book.sync(); json.dump(dict(url=runner.BASE['url'], token=TOKEN), open(L, 'w', encoding='utf-8')); Q.start(); intake.DESK.run(); threading.Thread(target=kinds.catch_up, daemon=True).start(); threading.Thread(target=news.watch, daemon=True).start()
    def watch():
        while True:
            time.sleep(5); edge.E.rest()
            if time.time() - BEAT[0] > (900 if os.environ.get('WB_CLI') else 180) and not Q.busy() and not intake.DESK.due and not os.environ.get('WB_NOSHOW'): leave()          # window closed and nothing left to do
    threading.Thread(target=watch, daemon=True).start()
    if tray and (not os.environ.get('WB_NOSHOW') or os.environ.get('WB_TRAY')): TRAY.append(tray.Tray(count, window, lambda p: (store.set_('paused', p), Q.wake.set()), leave)); TRAY[0].start()
    u = f'{runner.BASE["url"]}/?k={TOKEN}'
    if os.environ.get('WB_NOSHOW'): print(u, flush=True)
    elif not os.environ.get('WB_CLI'): threading.Timer(.8, show, (u,)).start()
    import logging; logging.getLogger('werkzeug').setLevel(logging.ERROR); app.run('127.0.0.1', PORT, threaded=True, use_reloader=False)
if __name__ == '__main__': multiprocessing.freeze_support(); main()
