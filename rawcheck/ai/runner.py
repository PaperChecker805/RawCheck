"""Queue, investigators and tool calls. One paper at a time; everything is written to the store as it happens."""
import contextlib, base64, json, multiprocessing as mp, os, re, shutil, subprocess, sys, threading, time, traceback, urllib.error, urllib.request, uuid
import lang
from rawcheck import ROOT, store
from rawcheck.ai import gpu, match, prompts
from rawcheck.papers import refs, fetch, kinds, journals
from rawcheck.reports import book
from rawcheck.papers import edge
from rawcheck.folders import D
NOWIN = 0x08000000 if sys.platform == 'win32' else 0; BASE = {'url': '', 'data': ''}; MCP = {}                      # MCP: secret -> paper
WITHDRAW = dict(name='withdraw_finding', description='撤回一条已经记下的结论，并说明原因。', input_schema=dict(type='object', properties=dict(id=dict(type='integer', description='结论编号，如 3'), reason=dict(type='string', description='为什么撤回')), required=['id', 'reason'], additionalProperties=False))
def tools(pid):
    """Paper 0 is the directory helper. It never sees a paper, and an investigator never touches the directory."""
    if pid == 0: return book.TOOLS
    from rawcheck.ai import bench_tools; return bench_tools.TOOLS + [WITHDRAW]
def system(pid):
    s = prompts.SYSTEM if pid else prompts.BOOK
    if lang.EN[0]: s = s.replace('用中文工作和回答。', '用英文工作和回答。').replace('用中文，说人话，简短。', '用英文，说人话，简短。') + prompts.EN          # one language, not two orders that contradict each other
    return s
class Stopped(Exception): pass

# ---------------------------------------------------------------- the paper's data lives in a child process, so that heavy work never freezes the page
def child(pipe, paths, start, auto, env):
    os.environ.update(env); sys.path.insert(0, env['WB_ENGINE'])
    try:
        import scan, bench                                                              # scan first: it sets two switches that numpy reads on import
        last = [0.]
        def tick(f, s):
            if time.time() - last[0] > .4: last[0] = time.time(); pipe.send(('tick', float(f), s))
        b = bench.Bench(paths, tick, start, dict(auto=auto, late=json.loads(env.get('WB_LATE') or '[]'))); pipe.send(('ok', dict(cols=len(b.cols), sheets=len(b.sheets), pdf=len(b.pdf), bad=b.bad, title=guess(b), fronts={n: [x[:6000] for x in t[:2]] for n, t in [*list(b.text.items())[:60], *list(b.words.items())[:20]] if not kinds.SI.search(n)}, names={**b.P, **b.W, **b.K, **{s: list(g) for s, g in b.sheets.items()}})))
        while True:
            q = pipe.recv()
            if q is None: break
            try: pipe.send(('ok', getattr(b, q[0])(*q[1:]) if q[0] in ('base', 'need') else b.call(*q)))
            except Exception: pipe.send(('error', traceback.format_exc()[-900:]))
    except (EOFError, BrokenPipeError): return
    except Exception:
        try: pipe.send(('error', traceback.format_exc()[-900:]))
        except Exception: pass
    finally:
        try: b.close()
        except Exception: pass
def guess(b):
    """title and DOI from the main PDF"""
    best = ('', ''); main = [n for n in b.text if not kinds.SI.search(n)] or list(b.text)
    for n in main:
        t = b.text[n]
        if not t: continue
        h = t[0] + (t[1] if len(t) > 1 else ''); C = {}; [C.__setitem__(x, C.get(x, 0) + 1) for q in t for x in {refs.doi(y) for y in refs.DOI.findall(q)} if x]; D = [x for x in dict.fromkeys(refs.doi(y) for y in refs.DOI.findall(h)) if x]; d = max(D, key=lambda x: (C.get(x, 0), -D.index(x)), default='') or next((x for x in reversed([refs.doi(y) for y in refs.DOI.findall(t[-1])]) if x), ''); T = ''      # Science prints it only at the very end; a paper prints its own DOI on many pages, a cited one only once
        try:
            import pypdfium2 as P, pypdfium2.raw as R; q = P.PdfDocument(b.pdf[n]); t1 = q[0].get_textpage(); m = min(t1.count_chars(), 6000); Z = [round(R.FPDFText_GetFontSize(t1.raw, i), 1) for i in range(m)]; X = t1.get_text_range(0, m) if m else ''
            if len(X) == m:                                                             # the title is the largest print on the first page
                for z in sorted(set(Z), reverse=True):
                    s = re.sub(r'\s+', ' ', ''.join(c for c, y in zip(X, Z) if abs(y - z) < .11 or c in '\r\n')).strip()
                    if 18 <= len(s) <= 260 and len(re.findall(r'[A-Za-z]{3,}|[一-鿿]', s)) >= 3: T = s; break
            q.close()
        except Exception: pass
        if re.search(r'supplementary|supporting information|reporting summary|peer review|补充材料', T, re.I): T = ''
        if (bool(T), bool(d)) > (bool(best[0]), bool(best[1])): best = (T, d)
    return best
CHECKS = ['rng', 'extra', 'copy', 'scale', 'rep', 'typed', 'curve', 'table']
def checks():
    """The checks that are switched on. One that came with a later version is on until the settings are saved again."""
    L = store.get('checks', CHECKS); new = [c for c in CHECKS if c not in store.get('checks_known', CHECKS[:7])] if L else []; return [c for c in CHECKS if c in L or c in new] or ['none']
class Late(Exception): pass
CARDS = 'Graphics card'                                                 # the folder in the data folder for the library of the graphics card
def limit(pid): return int(json.loads(store.paper(pid)['meta'] or '{}').get('minutes', store.get('minutes', 30)) or 0)          # minutes one paper may take, 0: as long as it needs
def late(pid, n, why, i=None):
    """Too much for the time or the memory that one paper may have. The user can allow it more."""
    p = store.paper(pid); m = json.loads(p['meta'] or '{}'); i = i or {}; F = store.one('select count(*) n, sum(size) s from files where paper=?', pid); m['stuck'] = dict(minutes=n, step=p['step'], at=round(p['progress'] or 0, 2), cols=i.get('cols', 0), sheets=i.get('sheets', 0), files=F['n'], size=F['s'] or 0)
    with Q.lock: r = Q.run.get(pid); r and setattr(r, 'bench', None)
    store.put(pid, meta=json.dumps(m, ensure_ascii=False)); raise Late(why)
def env_(): e = dict(WB_ENGINE=os.path.join(ROOT, 'engine'), WB_TABLES=os.path.join(BASE['data'], D('随机数表')), WB_TMP=os.path.join(BASE['data'], D('临时')), WB_EXTRA='1' if 'extra' in checks() else '0', WB_CHECKS=','.join(checks())); [os.makedirs(e[k], exist_ok=True) for k in ('WB_TABLES', 'WB_TMP')]; return e
def base(pid, b, only=None, fresh=False):
    """The basic checks, within the time that is allowed for one paper. The random numbers are searched for in several papers at once (match.py); a paper with a mountain of numbers must not hold up the others."""
    n = limit(pid); S, G = b.ask('need', only, fresh); t = MATCH.seconds(len(S)) / 60
    if n and t > n: b.close(); late(pid, n, f'数据太多，超时了：光比对随机数估计就要 {round(t)} 分钟，上限是 {n} 分钟，所以没有开始比', b.info)
    r = Q.run.get(pid); r and setattr(r, 'match', True); Q.wake.set()                    # waiting for the search does not keep the next paper from being read
    try: H = MATCH.find(pid, S, G, lambda: pid in Q.stop or Q.bye)
    finally: r and setattr(r, 'match', False)
    if H is None: raise Stopped()
    store.put(pid, step='查复制、倍数和手打痕迹', progress=.9); over = []; t = threading.Timer(n * 60, lambda: (over.append(1), b.close())); t.daemon = True; n and t.start()
    try: return b.ask('base', only, fresh, H)
    except Exception:
        if not over or pid in Q.stop: raise
        late(pid, n, f'数据太多，超时了：{n} 分钟没有查完', b.info)
    finally: t.cancel()
def card_state():
    """For the settings and the command line. name: the card if it is in use, why: what went wrong. here, cannot: the card of this computer, and why it cannot be used (see gpu.probe). job: the download."""
    if CARD[0] is None: CARD[0] = gpu.probe()
    d = os.path.join(BASE['data'], CARDS); return dict(there=os.path.isdir(d), part=os.path.isdir(d + '.part'), on=store.get('gpu', True), name=MATCH.name, why=MATCH.why if MATCH.why not in ('', 'none') else '', running=bool(MATCH.proc and MATCH.proc.is_alive()), here=CARD[0][0], cannot=CARD[0][1], size=gpu.SIZE, job=dict(gpu.S))
CARD = [None]                                                           # what gpu.probe said
def card_install():
    d = os.path.join(BASE['data'], CARDS)
    def ready():
        while not MATCH.renew() and os.path.isdir(d): time.sleep(2)                          # an old library is in use until the batch is done
    gpu.install(d, os.path.join(ROOT, 'engine'), ready)
def card_remove():
    """False: it is in use right now"""
    d = os.path.join(BASE['data'], CARDS)
    if os.path.isdir(d) and not MATCH.renew(): return False
    gpu.remove(d); gpu.remove(d + '.part'); return True
def reading(pid): return any(p != pid and not (r.ai or r.hold or r.match) for p, r in list(Q.run.items())) or not store.get('paused', False) and len(Q.run) < 40 and bool(store.one("select 1 from papers where status='wait'"))
MATCH = match.Match(env_, lambda: os.path.join(BASE['data'], CARDS) if store.get('gpu', True) else '', lambda pid, t, f: store.put(pid, step=t, progress=f), lambda: reading(0), lambda: store.get('match_rate', .03), lambda x: store.set_('match_rate', round(.5 * x + .5 * store.get('match_rate', x), 5)))
def big(pid, urls, was):
    """Files that were left out because of their size, and that the user wants all the same."""
    p = store.paper(pid); g = json.loads(p['got'] or '{}'); L = [x for x in g.get('notes') or [] if x[1] in urls]; last = [0.]; got = 0
    d = os.path.join(BASE['data'], D('材料'), D(f'批次{p["batch"]}' if p['batch'] else '单篇'), re.sub(r'[^\w.-]', '_', p['doi'] or f'paper{pid}')); os.makedirs(d, exist_ok=True)
    try:
        for k, (n, u, w) in enumerate(L):
            f = os.path.join(d, re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', n)[-110:])
            def tick(a, t):
                if pid in Q.stop: raise Stopped()
                if time.time() - last[0] > .5: last[0] = time.time(); store.put(pid, step=f'下载 {k + 1}/{len(L)}：{n}，{a / 1e6:.0f}' + (f' / {t / 1e6:.0f}' if t else '') + ' MB', progress=a / t if t else 0)
            try: z = fetch.save(u, f, 1e13, tick)
            except Stopped: raise
            except Exception as e: g['notes'] = [[n, u, w.split('。')[0] + f'。下载失败：{str(e)[:80]}'] if x[1] == u else x for x in g['notes']]; store.put(pid, got=json.dumps(g, ensure_ascii=False)); store.event(pid, 'note', f'{n} 没有下载成：{str(e)[:120]}'); continue
            store.run('insert into files(paper, path, name, size, kind) values(?,?,?,?,?)', pid, f, os.path.basename(f), z, 'si' if n.lower().endswith(('.pdf', '.docx')) else kinds.by_name(n)); g['notes'] = [x for x in g['notes'] if x[1] != u]; store.put(pid, got=json.dumps(g, ensure_ascii=False)); store.event(pid, 'note', f'下载了 {n}（{z / 1e6:.0f} MB）。'); got += 1
    except Stopped: store.event(pid, 'note', '下载停下了。')
    finally:
        with Q.lock: Q.seek.discard(pid); Q.stop.discard(pid)
        store.put(pid, step='', progress=0, **was)
        if got: kinds.update(pid); renew(pid); store.put(pid, status='wait', note='', sort=time.time())
        Q.wake.set()
class Bench:
    def __init__(self, pid):
        self.pid = pid; self.lock = threading.Lock(); a, b = mp.get_context('spawn').Pipe(); p = store.paper(pid); F = [(f['path'], f['name']) for f in store.rows('select * from files where paper=? order by name', pid)]; miss = [n for q, n in F if not os.path.exists(q)]
        if miss: raise RuntimeError(f'文件不见了：{miss[0]}' + (f' 等 {len(miss)} 个' if len(miss) > 1 else ''))
        late = json.loads(p['meta'] or '{}').get('late') or []; F.sort(key=lambda f: late.index(f[1]) if f[1] in late else -1)          # files that came later stay last, so that S3 is the same table as before
        n = max([int(r['id'][1:]) for r in store.rows('select id from evidence where paper=?', pid)] or [0]); auto = json.loads(p['auto']) if p['auto'] else None
        env = env_(); self.tmp = os.path.join(env['WB_TMP'], f'wb_p{pid}_{uuid.uuid4().hex[:6]}'); os.makedirs(self.tmp); env.update(WB_LATE=json.dumps(late), WB_TMP=self.tmp); self.info = None; self.born = time.time()
        self.pipe = a; self.proc = mp.get_context('spawn').Process(target=child, args=(b, F, n, auto, env), daemon=True); self.proc.start(); b.close(); q = Q.run.get(pid); q and setattr(q, 'bench', self)          # known from the start, so that it can be stopped while it reads
        try: self.info = self.wait()
        except BaseException: self.close(); raise
    def wait(self):
        while True:
            try:
                while not self.pipe.poll(3): self.watch()
                r = self.pipe.recv()
                if self.info is None and r[0] == 'tick': self.watch()
            except (EOFError, OSError): raise Stopped() if self.pid in Q.stop else RuntimeError('读数据的进程意外退出，可能是内存不够')
            if r[0] == 'tick': store.put(self.pid, step=r[2], progress=r[1])
            elif r[0] == 'ok': return r[1]
            else: raise RuntimeError(r[1].strip().splitlines()[-1][:300])
    def watch(self):
        """While it reads: a paper that comes with a whole data set can take all the memory there is."""
        if self.info is not None or self.pid not in Q.run or time.time() - getattr(self, 'seen', 0) < 2: return
        self.seen = time.time(); n = limit(self.pid); g = memory(self.proc.pid) / 1e9
        if n and (g > 5 or g > 1.5 and not spare(1.5)): self.close(); late(self.pid, n, f'数据太多，超时了：文件还没读完就占了 {g:.0f} GB 内存，先停下了')
        if n and self.seen - self.born > n * 60: self.close(); late(self.pid, n, f'数据太多，超时了：{n} 分钟还没有读完文件')
    def ask(self, *q):
        with self.lock: self.pipe.send(q); return self.wait()
    def close(self):
        try: self.proc.terminate()
        except Exception: pass
        def tidy(d=self.tmp, p=self.proc): p.join(5); shutil.rmtree(d, ignore_errors=True)
        threading.Thread(target=tidy, daemon=True).start()

def slim(E): return [{k: v for k, v in e.items() if k not in ('plots', 'scripts', 'marks')} for e in E]
def keep(pid, E):
    for e in E: store.run('insert or replace into evidence values(?,?,?,?,?,?)', pid, e['id'], e['kind'], e['title'], e['text'], json.dumps({k: v for k, v in e.items() if k not in ('id', 'kind', 'title', 'text')}, ensure_ascii=False, default=float))
def figure(pid, f, ids, ask=None, b=None):
    """Draws the comparison figure of a finding and keeps it. Returns what to tell the AI. A finding without one is shown with the charts of its evidence."""
    try:
        E = [dict(json.loads(r['data']), id=r['id'], kind=r['kind'], title=r['title']) for i in ids[:20] if (r := store.one('select * from evidence where paper=? and id=?', pid, i))]
        r = (b or Q.bench(pid)).ask('figure', dict(evidence=[{k: v for k, v in e.items() if k != 'scripts'} for e in E], ask=ask or None)); store.run('update findings set fig=? where id=?', json.dumps(r['figure'], ensure_ascii=False), f)
        return r['text'] + ('想换画法，用同样的标题再记一次，写上 figure。' if r['figure'] and not ask else '')
    except Stopped: raise
    except Exception: return ''
FIGS = threading.Lock()
def figures(pid):
    """Figures for findings from before there were any. In a data process of its own, one paper at a time."""
    with FIGS:
        L = store.rows("select id, evidence from findings where paper=? and withdrawn='' and fig=''", pid)
        if not L or pid in Q.run: return
        b = None
        try:
            b = Bench(pid)
            for f in L: figure(pid, f['id'], json.loads(f['evidence'] or '[]'), b=b)
        except Exception: pass                                                          # the files may be gone
        finally: b and b.close(); store.put(pid, step='', progress=0)
NAMES = dict(overview='看材料清单', auto_check='看基础检查结果', search_paper='在论文里找', read_page='读正文', look_at_page='看原图', read_table='看数据表', describe_columns='统计', compare='比较两列', find_random='比对随机数', calculate='计算', record_finding='记下结论', finish='写总结', withdraw_finding='撤回结论')
def use(pid, name, a):
    """Run one tool for the investigator. Returns (text, image bytes or None)."""
    if pid in Q.stop: raise Stopped()
    a = a if isinstance(a, dict) else {}; img = None; ids = []
    if pid == 0:
        i = store.event(0, 'tool', book.NAMES.get(name, str(name)), name=name, args=a, state='run')
        try: t = book.use(name, a)
        except Exception as e: t = f'出错：{str(e)[:200]}'
        store.run('update events set data=? where id=?', json.dumps(dict(name=name, args=a, state='done', out=t[:1500], evidence=[]), ensure_ascii=False), i); return t, None
    if name == 'record_finding':
        ids = [str(x).upper().strip() for x in (a.get('evidence') or [])]; have = {r['id'] for r in store.rows('select id from evidence where paper=?', pid)}; miss = [x for x in ids if x not in have]
        if not ids or miss: t = f'没有记下。{"没有附证据编号" if not ids else "这些证据编号不存在：" + "、".join(miss)}。请先用工具拿到证据，再记结论。'
        elif not a.get('title') or a.get('level') not in ('一级', '二级', '三级'): t = '没有记下：缺标题，或级别不是一级、二级、三级。'
        else:
            old = store.one('select id from findings where paper=? and title=? and withdrawn=?', pid, a['title'], ''); body = json.dumps({k: str(a.get(k) or '') for k in ('what', 'where', 'paper_says', 'other_explanation', 'affects', 'ask_author')}, ensure_ascii=False)
            if old: store.run('update findings set level=?, body=?, evidence=? where id=?', a['level'], body, json.dumps(ids), old['id']); f = old['id']
            else: f = store.run('insert into findings(paper, title, level, body, evidence, at) values(?,?,?,?,?,?)', pid, a['title'], a['level'], body, json.dumps(ids), time.time())
            store.event(pid, 'finding', a['title'], id=f, level=a['level']); return f'已记下，编号 {f}。' + figure(pid, f, ids, a.get('figure')), None
    elif name == 'withdraw_finding':
        f = store.one('select * from findings where id=? and paper=?', a.get('id'), pid)
        if f: store.run('update findings set withdrawn=? where id=?', str(a.get('reason') or '已撤回'), f['id']); t = '已撤回。'
        else: t = '没有这个编号的结论。'
    elif name == 'finish': store.put(pid, summary=str(a.get('summary') or ''), verdict=str(a.get('verdict') or '')); store.event(pid, 'summary', str(a.get('summary') or ''), verdict=a.get('verdict')); return '总结已保存。', None
    else:
        i = store.event(pid, 'tool', NAMES.get(name, name), name=name, args=a, state='run'); t0 = time.time(); r = Q.bench(pid).ask(name, a); keep(pid, r['evidence']); t, img, ids = r['text'], r['image'], [e['id'] for e in r['evidence']]
        store.run('update events set data=? where id=?', json.dumps(dict(name=name, args=a, state='done', out=t[:1500], evidence=ids, secs=round(time.time() - t0, 1)), ensure_ascii=False), i); store.put(pid, step=''); return t, img
    store.event(pid, 'tool', NAMES.get(name, name), name=name, args=a, state='done', out=t[:1500], evidence=ids); return t, img

# ---------------------------------------------------------------- investigator 1: any API with tool use
def post(url, head, body, timeout=900):
    b = json.dumps(body, ensure_ascii=False).encode()
    for i in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, b, {'content-type': 'application/json', 'user-agent': 'rawcheck/1.0', **head}), timeout=timeout) as r: return json.loads(r.read())
        except urllib.error.HTTPError as e:
            m = e.read().decode('utf-8', 'replace')[:600]
            if e.code in (429, 500, 502, 503, 504, 529) and i < 4: time.sleep(min(60, float(e.headers.get('retry-after') or 0) or 4 * 2 ** i)); continue
            try: j = json.loads(m); m = (j.get('error') or {}).get('message') if isinstance(j.get('error'), dict) else j.get('error') or j.get('message') or m
            except Exception: pass
            raise RuntimeError({401: 'API key 不对或已失效', 402: '账户余额不足', 403: '这个 key 没有权限', 404: '地址或模型名不对'}.get(e.code, f'服务返回错误 {e.code}') + f'（{m}）')
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if i < 3: time.sleep(3 * 2 ** i); continue
            raise RuntimeError(f'连不上 AI 服务：{getattr(e, "reason", e)}')
def count(u):
    """[fresh, from cache, written to cache, output] from the usage report of any of the services"""
    d = u.get('prompt_tokens_details') or {}
    if 'prompt_tokens' in u: h = d.get('cached_tokens') or u.get('prompt_cache_hit_tokens') or 0; return [max(0, u['prompt_tokens'] - h), h, 0, u.get('completion_tokens') or 0]
    if 'cached_input_tokens' in u: h = u.get('cached_input_tokens') or 0; w = u.get('cache_write_input_tokens') or 0; return [max(0, (u.get('input_tokens') or 0) - h - w), h, w, u.get('output_tokens') or 0]
    return [u.get('input_tokens') or 0, u.get('cache_read_input_tokens') or 0, u.get('cache_creation_input_tokens') or 0, u.get('output_tokens') or 0]
def headers(s): k = store.open_key(s.get('key', '')) or 'none'; return {'x-api-key': k, 'anthropic-version': '2023-06-01'} if s['protocol'] == 'anthropic' else {'authorization': f'Bearer {k}'}
def url(s, path): b = s['base'].rstrip('/'); return (b if re.search(r'/v\d\w*$', b) or s['protocol'] == 'openai' else b + '/v1') + path
def models(s):
    with urllib.request.urlopen(urllib.request.Request(url(s, '/models'), headers=headers(s)), timeout=30) as r: d = json.loads(r.read())
    return sorted(m['id'] for m in (d.get('data') or d.get('models') or []) if 'id' in m)
def api(pid, text, s):
    H = json.loads(store.paper(pid)['history'] or '[]'); claude = s['protocol'] == 'anthropic'; T = tools(pid); nudged = False; record(pid, 'api', s.get('model') or '')
    if H and H[-1]['role'] == 'user' and isinstance(H[-1]['content'], list) and claude: H[-1]['content'].append(dict(type='text', text=text))
    else: H.append(dict(role='user', content=text))
    for turn in range(int(store.get('turns', 90))):
        if pid in Q.stop: raise Stopped()
        store.put(pid, step='AI 在想', progress=0)
        if claude:
            b = dict(model=s['model'], max_tokens=16000, system=[dict(type='text', text=system(pid), cache_control=dict(type='ephemeral'))], tools=T, messages=H, cache_control=dict(type='ephemeral')); h = headers(s)
            if re.match(r'claude-(opus-5(-5|-6)?|sonnet-5-[56]|fable-5-[12])$', s['model']) and 'api.anthropic.com' in s['base']: b['fallbacks'] = 'default'; h['anthropic-beta'] = 'server-side-fallback-2026-07-01'      # if a safety filter misfires, another Claude model answers
            r = post(url(s, '/messages'), h, b); u = r.get('usage') or {}; H.append(dict(role='assistant', content=r['content'])); say = '\n'.join(c['text'] for c in r['content'] if c['type'] == 'text'); C = [(c['id'], c['name'], c['input']) for c in r['content'] if c['type'] == 'tool_use'] if r.get('stop_reason') == 'tool_use' else []
            if r.get('stop_reason') == 'refusal': raise RuntimeError('这个模型拒绝继续，换一个模型再试')
        else:
            r = post(url(s, '/chat/completions'), headers(s), dict(model=s['model'], messages=[dict(role='system', content=system(pid)), *H], tools=[dict(type='function', function=dict(name=t['name'], description=t['description'], parameters=t['input_schema'])) for t in T])); u = r.get('usage') or {}
            if not r.get('choices'): raise RuntimeError('AI 服务没有返回内容：' + json.dumps(r, ensure_ascii=False)[:200])
            m = r['choices'][0]['message']; H.append({k: v for k, v in m.items() if v is not None and k in ('role', 'content', 'tool_calls', 'reasoning_content')}); H[-1].setdefault('content', ''); say = m.get('content') or ''; C = []
            for c in m.get('tool_calls') or []:
                try: a = json.loads(c['function']['arguments'] or '{}')
                except json.JSONDecodeError: a = None
                C.append((c['id'], c['function']['name'], a))
        store.spend(pid, *count(u))
        if say.strip(): store.event(pid, 'say', say.strip())
        if not C:
            store.put(pid, history=json.dumps(H, ensure_ascii=False))
            if store.paper(pid)['status'] == 'work' and not store.paper(pid)['summary'] and not nudged: nudged = True; H.append(dict(role='user', content='如果查完了，请用 finish 写总结；没查完就继续。')); continue
            return
        R, imgs = [], []
        for i, name, a in C:
            t, im = ('参数不是合法的 JSON，请重新调用。', None) if a is None else use(pid, name, a); t = t[:14000]
            if im and not s.get('vision', True): im = None; t += '（当前模型设置为不能看图，图片没有发送。）'
            if claude: R.append(dict(type='tool_result', tool_use_id=i, content=[dict(type='text', text=t)] + ([dict(type='image', source=dict(type='base64', media_type='image/jpeg', data=base64.b64encode(im).decode()))] if im else [])))
            else:
                H.append(dict(role='tool', tool_call_id=i, content=t))
                if im: imgs.append(im)
        if claude: H.append(dict(role='user', content=R))
        elif imgs: H.append(dict(role='user', content=[dict(type='text', text='上面要看的页面图片：')] + [dict(type='image_url', image_url=dict(url='data:image/jpeg;base64,' + base64.b64encode(x).decode())) for x in imgs]))
        store.put(pid, history=json.dumps(H, ensure_ascii=False))
        if any(c[1] == 'finish' for c in C) and store.paper(pid)['status'] == 'work': return
    store.event(pid, 'note', '查的步数到了上限，先停在这里。可以在下面的输入框里让它继续。')

# ---------------------------------------------------------------- investigator 2: the user's own Claude Code or Codex, signed in by the user
def find(name):
    p = shutil.which(name)
    if not p:
        for q in (os.path.expanduser(f'~/.local/bin/{name}.exe'), os.path.expandvars(rf'%APPDATA%\npm\{name}.cmd'), os.path.expandvars(rf'%LOCALAPPDATA%\Programs\{name}\{name}.exe')):
            if os.path.exists(q): return q
    return p
def clean_env(**k): return {**{a: b for a, b in os.environ.items() if not re.match(r'CLAUDE|MCP_|_PYI_|_MEIPASS', a) or a in ('CLAUDE_CONFIG_DIR', 'CLAUDE_CODE_GIT_BASH_PATH')}, **k}
EFFORT = ('minimal', 'low', 'medium', 'high', 'xhigh', 'max', 'ultra')
def offered(name):
    """What the user can pick from: [{id, name, efforts}]. Claude Code cannot list its models, so they are written here. Its short names mean what that version of Claude Code takes for the newest, which can be an older model. Codex keeps a list of what the account may use."""
    if name == 'claude': return [dict(id=i, name=n, efforts=list(EFFORT[1:6])) for i, n in (('claude-sonnet-5-6', 'Sonnet 5.6'), ('claude-opus-5-6', 'Opus 5.6'), ('claude-haiku-5-5', 'Haiku 5.5'), *((x, f'{x.capitalize()}（版本由 Claude Code 定）') for x in ('sonnet', 'opus', 'haiku', 'fable')))]
    try: L = json.load(open(os.path.join(os.environ.get('CODEX_HOME') or os.path.expanduser('~/.codex'), 'models_cache.json'), encoding='utf-8'))['models']; return [dict(id=m['slug'], name=m.get('display_name') or m['slug'], efforts=[e for e in EFFORT if e in [x.get('effort') for x in m.get('supported_reasoning_levels') or []]]) for m in L if m.get('visibility') == 'list']
    except Exception: return []
def by(pid):
    """(AI, model, effort) that the user picked for this one paper, or nothing: then the settings count."""
    b = json.loads((store.paper(pid) or {}).get('meta') or '{}').get('by') or {} if pid else {}; return b if b.get('engine') in ('api', 'claude', 'codex') else {}
def chosen(name, pid=0):
    """(model, effort) from the settings, as options of the program. The user's own configuration of Claude Code or Codex is not read."""
    b = by(pid); m, e = (b.get('model') or '', b.get('effort') or '') if b.get('engine') == name else (store.get(name + '_model') or '', store.get(name + '_effort') or ''); return m, e, [*(['--model' if name == 'claude' else '-m', m] if m else []), *((['--effort', e] if name == 'claude' else ['-c', f'model_reasoning_effort={e}']) if e else [])]
def record(pid, eng, model, effort=''):
    """Which model a paper was checked with. A later question about it does not count."""
    if store.paper(pid)['status'] == 'work': store.put(pid, used=json.dumps(dict(engine=eng, model=model, effort=effort), ensure_ascii=False))
def local_state(name):
    p = find(name)
    if not p: return dict(found=False)
    r = lambda *a: subprocess.run([p, *a], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=40, creationflags=NOWIN, env=clean_env(), stdin=subprocess.DEVNULL)
    try: v = r('--version').stdout.strip().splitlines()[0]; q = r(*(('auth', 'status') if name == 'claude' else ('login', 'status'))); return dict(found=True, path=p, version=v, login=q.returncode == 0)
    except Exception as e: return dict(found=True, path=p, version='', login=False, error=str(e)[:120])
CODEX = [x for c in ('web_search=disabled', *(f'features.{x}=false' for x in ('shell_tool', 'unified_exec', 'apps', 'plugins', 'hooks', 'browser_use', 'browser_use_external', 'computer_use', 'image_generation', 'multi_agent'))) for x in ('-c', c)]      # our tools only: text hidden in a paper must not be able to run anything. code_mode_host stays on: newer versions call every tool through it
def local(pid, text, name):
    exe = find(name); p = store.paper(pid); w = os.path.join(BASE['data'], D('临时'), f'p{pid}'); os.makedirs(w, exist_ok=True); model, effort, pick = chosen(name, pid)
    if not exe: raise RuntimeError(f'这台电脑上没有找到 {"Claude Code" if name == "claude" else "Codex"}')
    key = next((k for k, v in MCP.items() if v == pid), None) or uuid.uuid4().hex; MCP[key] = pid; link = f'{BASE["url"]}/mcp/{key}'; sid = p['session'] if p['engine'] == name else ''
    if name == 'claude':
        open(os.path.join(w, 'system.txt'), 'w', encoding='utf-8').write(system(pid)); json.dump(dict(mcpServers=dict(bench=dict(type='http', url=link))), open(os.path.join(w, 'mcp.json'), 'w')); new = str(uuid.uuid4())
        cmd = [exe, '-p', '--output-format', 'stream-json', '--verbose', '--mcp-config', os.path.join(w, 'mcp.json'), '--strict-mcp-config', '--tools', '' if pid else 'WebSearch,WebFetch', '--allowedTools', 'mcp__bench' if pid else 'mcp__bench,WebSearch,WebFetch', '--permission-mode', 'dontAsk', '--setting-sources', '', '--system-prompt-file', os.path.join(w, 'system.txt'), *(['--resume', sid] if sid else ['--session-id', new]), *pick]; env = clean_env(MCP_TOOL_TIMEOUT='1800000', MCP_TIMEOUT='60000', MAX_MCP_OUTPUT_TOKENS='60000')
    else:
        opt = ['--json', '--skip-git-repo-check', '-s', 'read-only', '--ignore-user-config', '-C', w, *pick]
        for c in (f'mcp_servers.bench.url={link}', 'mcp_servers.bench.default_tools_approval_mode=approve', 'mcp_servers.bench.tool_timeout_sec=1800', 'mcp_servers.bench.startup_timeout_sec=60', 'mcp_servers.bench.required=true'): opt += ['-c', c]
        opt += CODEX if pid else ['web_search=live' if x == 'web_search=disabled' else x for x in CODEX]                    # only the directory helper may search the web
        cmd = [exe, 'exec', *opt, *(['resume', sid] if sid else []), '-']; env = clean_env(); text = text if sid else system(pid) + '\n\n---\n\n' + text
    store.put(pid, engine=name, step='AI 在想'); record(pid, name, model, effort); log = open(os.path.join(w, name + '.log'), 'a', encoding='utf-8'); P = subprocess.Popen(cmd, cwd=w, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, encoding='utf-8', errors='replace', creationflags=NOWIN, env=env); Q.run[pid].proc = P; bad = ''
    try:
        P.stdin.write(text); P.stdin.close()
        for line in P.stdout:
            log.write(line); log.flush()
            try: m = json.loads(line)
            except ValueError: continue
            t = m.get('type')
            if name == 'claude':
                if m.get('session_id'): store.paper(pid)['session'] == m['session_id'] or store.put(pid, session=m['session_id'])
                if t == 'system' and m.get('subtype') == 'init' and m.get('model'): record(pid, name, m['model'], effort)                  # the full name of the model that really answers
                if t == 'system' and m.get('subtype') == 'init' and any(s.get('status') not in ('connected', 'pending') for s in m.get('mcp_servers') or []): bad = '工具没有接上'
                elif t == 'assistant' and not m.get('parent_tool_use_id'):
                    for c in m['message']['content']: c.get('type') == 'text' and c['text'].strip() and not m.get('error') and store.event(pid, 'say', c['text'].strip())
                elif t == 'result':
                    u = m.get('usage') or {}; store.spend(pid, *count(u), cost=m.get('total_cost_usd') or 0)
                    if m.get('is_error') or m.get('subtype') != 'success': bad = str(m.get('result') or '；'.join(m.get('errors') or []) or m.get('subtype'))[:300]
            else:
                i = m.get('item') or {}
                if t == 'thread.started': store.put(pid, session=m['thread_id'])
                elif t == 'item.completed' and i.get('type') == 'agent_message' and (i.get('text') or '').strip(): store.event(pid, 'say', i['text'].strip())
                elif t == 'turn.completed': bad = ''; u = m.get('usage') or {}; q = store.paper(pid); x = json.loads(q['usage'] or '{}'); now = count(u); was = x.get('codex') or [0] * 4; was = was if x.get('codex_id') == q['session'] and now[1] >= was[1] else [0] * 4; store.spend(pid, *[max(0, a - b) for a, b in zip(now, was)]); store.put(pid, usage=json.dumps({**json.loads(store.paper(pid)['usage']), 'codex': now, 'codex_id': q['session']}))      # Codex reports the total of the whole session, not of this turn. It also reports every lost connection as an error, even when it got through afterwards: a completed turn takes that back
                elif t in ('turn.failed', 'error'): e = m.get('error') or m; bad = str(e.get('message') if isinstance(e, dict) else e)[:300]
        P.wait()
    finally:
        if pid in Q.run: Q.run[pid].proc = None
        log.close()
    if pid in Q.stop: raise Stopped()
    if P.returncode and not bad: bad = f'退出代码 {P.returncode}，记录在 {os.path.join(w, name + ".log")}'
    if bad: raise RuntimeError(f'{"Claude Code" if name == "claude" else "Codex"} 没有跑完：{bad}')

# ---------------------------------------------------------------- one question, one answer, no tools: used for writing letters
class Unread(RuntimeError):
    """The AI answered, but not in the form that was asked for. said: its own words."""
    def __init__(self, said): super().__init__('AI 回了话，但没有按要求的格式写，试了两次都不行'); self.said = said
def answer(system, text, pid, fields):
    """An answer that the program has to read: a dict with these fields, all of them text. Asked a second time when the first answer cannot be read."""
    schema = dict(type='object', properties={k: dict(type='string') for k in fields}, required=list(fields), additionalProperties=False); said = ''
    for again in (False, True):
        x = complete(system + ('\n\n上一次的回答读不出来。这一次只输出那个 JSON 对象，前后不要写别的话。' if again else ''), text, pid, None if again else schema); said = x if x.strip() else said
        try: j = json.loads(x[x.index('{'):x.rindex('}') + 1], strict=False)
        except ValueError: continue
        if isinstance(j, dict) and all(isinstance(j.get(k), str) and j[k].strip() for k in fields): return j
    raise Unread(said)
def complete(system, text, pid=0, schema=None):
    """schema: the form of the answer, for the programs that can be held to one."""
    eng = store.get('engine', '')
    if eng == 'api':
        s = store.get('api') or {}
        if s['protocol'] == 'anthropic': r = post(url(s, '/messages'), headers(s), dict(model=s['model'], max_tokens=16000, system=system, messages=[dict(role='user', content=text)])); store.spend(pid, *count(r.get('usage') or {}), letter=True); return '\n'.join(c['text'] for c in r['content'] if c['type'] == 'text')
        r = post(url(s, '/chat/completions'), headers(s), dict(model=s['model'], messages=[dict(role='system', content=system), dict(role='user', content=text)])); store.spend(pid, *count(r.get('usage') or {}), letter=True); return r['choices'][0]['message'].get('content') or ''
    if eng not in ('claude', 'codex'): raise RuntimeError('还没有选 AI，请先到设置里选')
    exe = find(eng) or ''; w = os.path.join(BASE['data'], D('临时'), 'letter' + uuid.uuid4().hex[:8]); os.makedirs(w); *_, pick = chosen(eng)
    try:
        if eng == 'claude': open(os.path.join(w, 's.txt'), 'w', encoding='utf-8').write(system); cmd = [exe, '-p', '--output-format', 'json', '--strict-mcp-config', '--tools', '', '--permission-mode', 'dontAsk', '--setting-sources', '', '--no-session-persistence', '--system-prompt-file', os.path.join(w, 's.txt'), *pick, *(['--json-schema', json.dumps(schema)] if schema and exe.lower().endswith('.exe') else [])]      # (a .cmd file would spoil the quotation marks)
        else:
            if schema: json.dump(schema, open(os.path.join(w, 'form.json'), 'w'))
            cmd = [exe, 'exec', '--json', '--skip-git-repo-check', '-s', 'read-only', '--ignore-user-config', '--ephemeral', '-C', w, *pick, *(['--output-schema', os.path.join(w, 'form.json')] if schema else []), *CODEX, '-']; text = system + '\n\n---\n\n' + text
        p = subprocess.run(cmd, input=text, capture_output=True, text=True, encoding='utf-8', errors='replace', cwd=w, env=clean_env(), creationflags=NOWIN, timeout=900); out = bad = ''
        if eng == 'claude':
            try: m = json.loads(p.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError):
                if schema and 'json-schema' in p.stderr: return complete(system, text, pid)                          # an older Claude Code does not know the option
                raise RuntimeError('Claude Code 没有正常回应' + (f'：{(p.stderr or p.stdout).strip()[:200]}' if (p.stderr or p.stdout).strip() else ''))
            store.spend(pid, *count(m.get('usage') or {}), cost=m.get('total_cost_usd') or 0, letter=True); out, bad = ('', str(m.get('result'))) if m.get('is_error') else (json.dumps(m['structured_output'], ensure_ascii=False) if m.get('structured_output') else m.get('result') or '', '')
        else:
            for l in p.stdout.splitlines():
                try: m = json.loads(l)
                except ValueError: continue
                m.get('type') == 'turn.completed' and store.spend(pid, *count(m.get('usage') or {}), letter=True); i = m.get('item') or {}; out = i['text'] if m.get('type') == 'item.completed' and i.get('type') == 'agent_message' else out; bad = str((m.get('error') or m).get('message')) if m.get('type') in ('turn.failed', 'error') else bad
        if not out.strip(): raise RuntimeError(bad[:300] or 'AI 没有返回内容')
        return out
    except subprocess.TimeoutExpired: raise RuntimeError('等了 15 分钟，AI 没有回应')
    finally: shutil.rmtree(w, ignore_errors=True)

# ---------------------------------------------------------------- the queue
def memory(pid):
    """Bytes that a process has taken."""
    if sys.platform != 'win32': return 0
    import ctypes; k = ctypes.windll.kernel32; k.OpenProcess.restype = ctypes.c_void_p; h = k.OpenProcess(0x1000 | 0x10, False, pid); b = (ctypes.c_size_t * 10)(); ctypes.cast(b, ctypes.POINTER(ctypes.c_uint32))[0] = ctypes.sizeof(b)
    if not h: return 0
    ok = k.K32GetProcessMemoryInfo(ctypes.c_void_p(h), b, ctypes.sizeof(b)); k.CloseHandle(ctypes.c_void_p(h)); return b[9] if ok else 0
def spare(gb=4):
    """Is there memory for one more paper?"""
    if sys.platform != 'win32': return False
    import ctypes; b = (ctypes.c_ulonglong * 8)(); b[0] = 64; return bool(ctypes.windll.kernel32.GlobalMemoryStatusEx(b)) and b[2] > gb * 1e9
BUSY = ('read', 'check', 'work', 'ask'); DONE = ('yours', 'bad', 'fine', 'clean', 'basic', 'nofile', 'fail', 'stop', 'empty')
class Run: proc = None; bench = None; ai = False; hold = False; match = False; outside = False                                          # ai: the paper is with the AI, not on the processor
AHEAD = 60
def ahead():
    """Downloads of a long list wait when many papers are already waiting to be compared: they would only fill the disk."""
    return store.one("select count(*) n from papers where status='wait' and batch>0")['n'] >= AHEAD
class Queue:
    bye = False
    def __init__(self): self.stop = set(); self.run = {}; self.asks = []; self.wake = threading.Event(); self.idle = {}; self.lock = threading.RLock(); self.seek = set(); self.told = 0; self.rest = 0.; self.sick = 0          # rest: no downloads before this time, a publisher's site is out of order
    def bench(self, pid):
        """The paper's data process: the one already open, or a new one. At most one idle process is kept for follow-up questions."""
        r = self.run.setdefault(pid, Run())
        if r.bench and r.bench.proc.is_alive(): return r.bench
        b = self.idle.pop(pid, None)
        if not (b and b.proc.is_alive()): b = Bench(pid)
        r.bench = b; return b
    @contextlib.contextmanager
    def lend(self, pid):
        """The paper for one command from the command line. Commands for the same paper wait for each other; the last few papers stay in memory."""
        while True:
            with self.lock:
                r = self.run.get(pid)
                if not r: r = self.run[pid] = Run(); r.ai = r.outside = True; break
                if not r.outside: raise RuntimeError('这篇正在查，等它查完再用')
            time.sleep(.1)
        try: yield
        finally:
            with self.lock:
                r = self.run.pop(pid, None); self.stop.discard(pid)
                if r and r.bench: self.idle.pop(pid, None); self.idle[pid] = r.bench; [self.idle.pop(k).close() for k in list(self.idle)[:-3]]
            self.wake.set()
    def start(self):
        for p in store.rows(f"select id, status from papers where status in ({','.join('?' * len(BUSY))})", *BUSY): store.put(p['id'], status='wait', step='上次没查完，会接着查')
        store.run("update papers set status='seek', step='' where status='find'"); store.run("update reports set status='fail', problem='写到一半时程序关掉了，请重写' where status='writing'")
        for e in store.rows("select id, data from events where kind='tool' and data like '%\"state\": \"run\"%'"): store.run('update events set data=? where id=?', json.dumps({**json.loads(e['data']), 'state': 'done', 'out': '这一步被中断了，没有结果。'}, ensure_ascii=False), e['id'])
        t = os.path.join(BASE['data'], D('临时')); [shutil.rmtree(os.path.join(t, n), ignore_errors=True) for n in (os.listdir(t) if os.path.isdir(t) else ()) if re.match(r'wb_|letter|web|pdf$', n)]       # left behind when the program was closed half way
        threading.Thread(target=self.loop, daemon=True).start(); [threading.Thread(target=self.hunt, daemon=True).start() for _ in range(3)]
    def busy(self): return bool(self.run or self.asks or self.seek) or not store.get('paused', False) and bool(store.one("select 1 from papers where status in ('wait','seek')")) or bool(store.one("select 1 from reports where status='writing'"))
    def halt(self, pid):
        self.asks = [a for a in self.asks if a[0] != pid]
        if pid in self.run:
            self.stop.add(pid); r = self.run[pid]
            if r.proc:
                try: subprocess.run(['taskkill', '/T', '/F', '/PID', str(r.proc.pid)], capture_output=True, creationflags=NOWIN) if sys.platform == 'win32' else r.proc.kill()
                except Exception: pass
            if r.bench: r.bench.close()
        elif pid in self.seek: self.stop.add(pid)
        else: store.put(pid, status='stop', step='')
    def drop(self, I):
        """Papers are deleted: nothing that was opened for them may stay in memory."""
        for pid in I:
            self.halt(pid)
            with self.lock: b = self.idle.pop(pid, None); [MCP.pop(k) for k, v in list(MCP.items()) if v == pid]
            b and b.close()
        store.remove(I)
    def close(self):
        """The program ends: nothing it started may go on. What was being checked starts again next time."""
        MATCH.end(); self.bye = True                                                                # so that the papers are not marked as stopped or failed
        for pid, r in list(self.run.items()):
            if r.proc and r.proc.poll() is None: subprocess.run(['taskkill', '/T', '/F', '/PID', str(r.proc.pid)], capture_output=True, creationflags=NOWIN)
            if r.bench: r.bench.close()
    # ---- finding and downloading
    def hunt(self):
        while True:
            with self.lock:
                p = None if store.get('paused', False) or time.time() < self.rest else store.one("select * from papers where status='seek'" + (" and batch=0" if ahead() else '') + ' order by sort, id limit 1')
                if p: self.seek.add(p['id']); store.put(p['id'], status='find', step='找这篇论文', progress=0)
            if not p: time.sleep(1.2); continue
            i = p['id']
            try: self.get(p)
            except InterruptedError: store.put(i, status='stop', step=''); store.event(i, 'note', '已停下。')
            except fetch.Down:
                m = json.loads((store.paper(i) or {}).get('meta') or '{}'); m['down'] = m.get('down', 0) + 1; self.sick += 1; n = min(30, 2 * 2 ** min(self.sick // 3, 4)); self.rest = time.time() + n * 60; store.put(i, status='seek', step=f'出版社的网站暂时打不开，{n} 分钟后再试', meta=json.dumps(m, ensure_ascii=False))
            except Exception as e: store.put(i, status='nofile', step='', note='网站太忙，没查成。过一会儿点“再找一次”' if getattr(e, 'code', 0) in (429, 503) else f'没下载成：{str(e)[:200]}'); store.event(i, 'error', f'没下载成：{str(e)[:300]}')
            finally: self.seek.discard(i); self.stop.discard(i); self.wake.set()
    def get(self, p):
        i = p['id']; m = json.loads(p['meta'] or '{}')
        if not p['doi']:
            x = refs.resolve(dict(title=p['title'], doi='', authors=m.get('authors') or [], year=p['year'], journal=p['journal'], raw=m.get('raw') or ''))
            if not x['doi']: store.put(i, status='nofile', step='', note='没认出是哪篇，请补上 DOI 或直接加文件'); store.event(i, 'note', '按标题没有找到这篇论文。'); return
            store.put(i, doi=x['doi'], title=x['title'] or p['title'], meta=json.dumps({**m, 'guess': not x['sure']}, ensure_ascii=False)); m['guess'] = not x['sure']
            same = store.one('select id from papers where doi=? and id<>? limit 1', x['doi'], i)
            if same: store.put(i, status='nofile', step='', note=f'和第 {same["id"]} 号是同一篇'); return
            if m['guess'] and not m.get('sure'): store.put(i, status='nofile', step='', note=f'按标题猜是 {x["doi"]}，拿不准，请你确认'); store.event(i, 'note', f'清单里没有 DOI。按标题找到最像的是：{x["title"]}（{x["doi"]}），但不够确定。'); return
            p = store.paper(i)
        last = [0.]
        def tick(s, f=0):
            if time.time() - last[0] > .5: last[0] = time.time(); store.put(i, step=s, progress=f)
        cap = store.get('limit', 300); r = fetch.fetch(p['doi'], os.path.join(BASE['data'], D('材料'), D(f'批次{p["batch"]}' if p['batch'] else '单篇'), re.sub(r'[^\w.-]', '_', p['doi'])), tick, cap * 1e6, max(cap * 3, 1000) * 1e6, lambda: i in self.stop, store.get('repos', True), [f['name'] for f in store.rows('select name from files where paper=?', i)], data_words(i), edge.E if store.get('browser', False) and m.get('web') else None, m.get('down', 0) < 4)
        if m.get('down', 0) < 4 and any(re.search(r'（50[0234]）', x[2]) for x in r['notes']): raise fetch.Down('files')
        self.sick = 0; M = {**r['meta'], 'down': 0}; old = store.rows('select name, path from files where paper=?', i); new = 0; came = []; seen = bool(p['auto'])
        for f in r['files']:
            if any(f['name'] == o['name'] or os.path.exists(o['path']) and same_file(o['path'], f['path']) for o in old): continue
            store.run('insert into files(paper, path, name, size, kind) values(?,?,?,?,?)', i, f['path'], f['name'], f['size'], f['kind']); new += 1; came.append(f['name'])
        kinds.update(i); away = m.get('packed'); new and (old or away) and renew(i, () if away else came); q = json.loads(store.paper(i)['meta'] or '{}'); new and q.pop('packed', None)          # packed: checked on another computer and brought in without its files. renew() writes to meta, so it is read again
        store.put(i, title=M.get('title') or p['title'], journal=journals.full(p['journal'] or M.get('journal')), date=p['date'] or M.get('date') or '', year=p['year'] or M.get('year') or '', meta=json.dumps({**q, **M}, ensure_ascii=False), got=json.dumps({k: r[k] for k in ('have', 'notes', 'pay', 'land', 'avail', 'ask')}, ensure_ascii=False), step='', progress=0)
        h = r['have']; T = [*([] if old else [f'正文 {h["pdf"]} 个' if h['pdf'] else '没拿到正文']), f'补充材料 {h["si"]} 个', f'数据文件 {h["data"]} 个']; store.event(i, 'note', '自动下载：' + '，'.join(T) + '。' + ('作者写的是“数据可向作者索取”。' if r['ask'] else '') + (f'有 {len(r["notes"])} 项没拿到。' if r['notes'] else ''), notes=r['notes'][:40])
        if M.get('retracted'): store.event(i, 'note', '注意：数据库显示这篇论文已经撤稿。')
        if old and not new:
            store.event(i, 'note', '没有找到新的文件。')
            if seen: store.put(i, step=''); settle(i); return                                       # it was checked before and nothing has changed
        if r['sign']: from rawcheck.papers import intake; intake.DESK.follow(i)
        n = store.one('select count(*) n from files where paper=?', i)['n']; store.put(i, status='wait' if n else 'nofile', note='' if n else '已经用 Edge 打开了这篇的网页。请在那个窗口里登录学校，点 PDF 下载，文件会自动放进来' if r['sign'] else '要订阅才能下载' if r['pay'] else next((x[2] for x in r['notes']), '没有找到公开的文件'))
    # ---- checking
    def loop(self):
        while True:
            job = None
            with self.lock:
                n = max(1, int(store.get('parallel', 4))); m = max(1, int(store.get('parallel_ai', 6))); V = list(self.run.values()); busy = sum(not r.ai and not r.hold and not r.match for r in V); room = busy < n and sum(r.hold for r in V) < max(2, m) and sum(r.match for r in V) < match.MANY + 4 and (len(V) < n or spare())      # comparing numbers keeps the processor busy, waiting for the AI does not; every paper in work takes memory
                for k, (pid, q) in enumerate(self.asks):
                    if pid not in self.run: job = self.asks.pop(k); break
                if not job and room and not store.get('paused', False): p = store.one("select id from papers where status='wait' order by sort, id limit 1"); job = (p['id'], None) if p and p['id'] not in self.run else None
                if job: self.run[job[0]] = Run(); self.run[job[0]].ai = bool(job[1]); self.stop.discard(job[0]); store.put(job[0], status='ask' if job[1] else 'read', step='准备')
            if job: threading.Thread(target=self.one, args=job, daemon=True).start(); continue
            self.batches(); self.wake.wait(1.2); self.wake.clear()
    def one(self, pid, q):
        try: self.work(pid, q)
        except Stopped: self.bye or self.end(pid, q)
        except Exception as e:
            if self.bye: pass
            elif pid in self.stop: self.end(pid, q)
            else: m = str(e) or type(e).__name__; store.put(pid, status='fail', step='', note=m[:400]); store.event(pid, 'error', m[:600]); open(os.path.join(BASE['data'], lang.T('错误记录.txt')), 'a', encoding='utf-8').write(time.strftime('%F %T ') + traceback.format_exc() + '\n')
        finally:
            with self.lock:
                r = self.run.pop(pid, None); self.stop.discard(pid)
                if r and r.bench:
                    for k in list(self.idle): self.idle.pop(k).close()
                    self.idle[pid] = r.bench
            self.wake.set()
    def batches(self):
        """When the last paper of a batch is settled, write its report."""
        for b in store.rows('select * from batches where done=0'):
            c = store.one(f"select count(*) n, sum(status in ({','.join('?' * len(DONE))})) d from papers where batch=?", *DONE, b['id'])
            if c['n'] and c['n'] == c['d']:
                store.run('update batches set done=? where id=?', time.time(), b['id'])
                if not store.get('autoreport', True): continue
                try: from rawcheck.reports import summary; f = summary.write(b['id']); store.run('update batches set report=? where id=?', f, b['id'])
                except Exception: open(os.path.join(BASE['data'], lang.T('错误记录.txt')), 'a', encoding='utf-8').write(time.strftime('%F %T ') + traceback.format_exc() + '\n')
    def turn(self, pid):
        """Wait until fewer papers than allowed are with the AI."""
        said = False
        while True:
            if pid in self.stop: raise Stopped
            with self.lock:
                if sum(r.ai for r in self.run.values()) < max(1, int(store.get('parallel_ai', 6))): self.run.setdefault(pid, Run()).ai = True; self.run[pid].hold = False; self.wake.set(); return
            if not said:
                said = True; store.put(pid, step='等着让 AI 查', progress=0)
                with self.lock: self.run.setdefault(pid, Run()).hold = True
                self.wake.set()
            time.sleep(.5)
    def end(self, pid, q):
        store.event(pid, 'note', '已停下。'); store.put(pid, status='stop', step='')
        if q is not None: settle(pid)                                                   # stopping an answer does not undo the investigation
    def work(self, pid, q):
        p = store.paper(pid)
        if q is None:
            store.put(pid, status='read', step='读文件', progress=0, note='', seen=1); b = self.bench(pid); i = b.info
            if i['title'][0] and not p['doi'] and not p['batch'] and (p['title'].lower().endswith('.pdf') or p['title'].startswith('未命名')): store.put(pid, title=i['title'][0])
            if i['title'][1] and not p['doi']: store.put(pid, doi=i['title'][1])
            m = json.loads(p['meta'] or '{}'); was, now = m.get('names') or {}, json.loads(json.dumps(i['names'])); fresh = m.get('fresh') or []; same = bool(p['auto'] and fresh) and all(now.get(k) == v for k, v in was.items() if not (v if isinstance(v, str) else v[0]) in fresh)          # same: every table has the name that the earlier results call it by
            store.put(pid, meta=json.dumps({**m, 'names': i['names']}, ensure_ascii=False))
            p = store.paper(pid)
            if p['doi'] and not json.loads(p['meta'] or '{}').get('people'): threading.Thread(target=who, args=(pid, p['doi']), daemon=True).start()
            elif p['doi']: corr(pid)
            m = json.loads(p['meta'] or '{}')
            if m.get('fill') and p['doi'] and not any(not f['name'].lower().endswith('.pdf') for f in store.rows('select name from files where paper=?', pid)):       # only PDFs: look for the source data first
                store.put(pid, meta=json.dumps({**m, 'fill': False}, ensure_ascii=False)); who(pid, p['doi']); p = store.paper(pid)          # who() makes sure that the DOI is this paper's
                if p['doi']: store.event(pid, 'note', '只有 PDF，先去网上找补充材料和源数据。'); store.put(pid, status='seek', step='', sort=time.time()); return
            m = json.loads(store.paper(pid)['meta'] or '{}'); t = store.paper(pid); inside = not kinds.count(pid)['pdf'] and any(kinds.by_text(x) == 'pdf' and kinds.belongs(x, t['doi'], t['title']) for x in i.get('fronts', {}).values())      # the article may be in an archive
            if inside != bool(m.get('inside')): store.put(pid, meta=json.dumps({**m, 'inside': inside}, ensure_ascii=False))
            kinds.update(pid); p = store.paper(pid)
            if not i['cols'] and not i['pdf']: raise RuntimeError('没有读到数据表，也没有读到 PDF')
            if p['auto'] and fresh and same:
                store.put(pid, status='check', step='只比对新加的文件', progress=0); A = base(pid, b, fresh); keep(pid, A); store.put(pid, did=kinds.did(pid), auto=json.dumps([*json.loads(p['auto']), *slim(A)], ensure_ascii=False, default=float), meta=json.dumps({k: v for k, v in json.loads(store.paper(pid)['meta'] or '{}').items() if k != 'fresh'}, ensure_ascii=False)); store.event(pid, 'note', f'以前比对过的数据没有再比，只比对了新加的 {"、".join(fresh)}，多了 {len(A)} 条结果。', auto=[e['id'] for e in A]); p = store.paper(pid)
            elif not p['auto'] or fresh: store.event(pid, 'note', f'读到 {i["sheets"]} 张表、{i["cols"]} 列数字、{i["pdf"]} 个 PDF。' + (f'有 {len(i["bad"])} 个文件没读成。' if i['bad'] else ''), bad=i['bad'][:40]); store.put(pid, status='check', step='基础检查', progress=0); A = base(pid, b, None, True); keep(pid, A); store.put(pid, did=kinds.did(pid)); store.put(pid, auto=json.dumps(slim(A), ensure_ascii=False, default=float), meta=json.dumps({k: v for k, v in json.loads(store.paper(pid)['meta'] or '{}').items() if k != 'fresh'}, ensure_ascii=False)); store.event(pid, 'note', f'基础检查跑完，有 {len(A)} 条结果，其中 {sum(e.get("strength") == "强" for e in A)} 条数字上很不寻常。', auto=[e['id'] for e in A])
            p = store.paper(pid); n = len(json.loads(p['auto'])); eng = by(pid).get('engine') or store.get('engine', '')
            if p['mode'] == 'base' and not p['batch'] and not (p['session'] or p['history']): store.put(pid, status='basic', step='', progress=0, seen=0); store.event(pid, 'note', '这篇是从命令行加的，程序自己没有让 AI 查。'); return
            if not eng and not (p['mode'] == 'base' and p['batch']): store.put(pid, status='basic', step='', progress=0, seen=0); store.event(pid, 'note', '还没有选 AI，只做了基础检查。到“设置”里选一个，再点“让 AI 查”。'); return
            again = p['engine'] == eng and (p['session'] or p['history']); have = store.one("select count(*) n from findings where paper=? and withdrawn=''", pid)['n']; text = prompts.RESUME.format(n=have) if again else prompts.START.format(title=p['title'], doi=f'（{p["doi"]}）' if p['doi'] else '', n=n, extra=('\n用户的补充要求：' + p['link']) if p['link'] else ''); again or store.put(pid, session='', history=''); text += '' if again else (prompts.LOOK if json.loads(p['meta'] or '{}').get('look') else '') + ''.join(prompts.LACK[k] for k in (p['lack'] or '').split() if k in prompts.LACK); text += '' if again or not have else '\n这篇以前查过，后来又加了文件。已经记下的结论有：' + '；'.join(f['title'] for f in store.rows("select title from findings where paper=? and withdrawn=''", pid)) + '。不要重复记；新材料能改变这些结论的话，用 withdraw_finding 撤回，再重新记。'; text += '' if again or not (fresh and same) else prompts.FRESH.format(files='、'.join(f'{k}（{v}）' for k, v in now.items() if v in fresh) or '、'.join(fresh))
            if p['mode'] == 'base' and not again and not have and not any(e.get('strength') in ('强', '中') for e in json.loads(p['auto'])): store.put(pid, status='clean', step='', progress=0, seen=1); store.event(pid, 'note', '初筛没有发现明显的数字异常。按这一批的设置，没有让 AI 查。'); return
            if p['mode'] == 'base' and not again: store.put(pid, status='basic', step='', progress=0, seen=0); store.event(pid, 'note', '按这一批的设置，只做基础检查，没有让 AI 查。'); return
            if p['mode'] == 'sift' and not again and not have and not any((e.get('strength') or ' ') in ((store.one('select sift from batches where id=?', p['batch']) or {}).get('sift') or store.get('sift', '强')) for e in json.loads(p['auto'])): store.put(pid, status='clean', step='', progress=0, seen=1); store.event(pid, 'note', '初筛没有发现明显的数字异常，按这一批的设置，没有让 AI 细查。需要的话点“让 AI 查”。'); return
            self.turn(pid); store.put(pid, status='work', step='AI 开始查', progress=0, summary='', engine=eng)
        else: store.put(pid, status='ask', step='AI 在想', progress=0); eng = by(pid).get('engine') or store.get('engine', ''); text = prompts.ASK.format(q=q); (p['engine'] != eng) and store.put(pid, session='', history='', engine=eng); (p['session'] or p['history']) and p['engine'] == eng or (text := f'你之前查过这篇论文：{p["title"]}。总结：{p["summary"] or "无"}。用 overview 和 auto_check 可以重新看材料。\n\n' + text)
        def talk(text):
            if eng == 'api':
                s = store.get('api') or {}
                if not s.get('model') or not s.get('base'): raise RuntimeError('还没有填 AI 的地址和模型，请到“设置”里填')
                api(pid, text, s)
            elif eng in ('claude', 'codex'): local(pid, text, eng)
            else: raise RuntimeError('还没有选 AI，请到“设置”里选')
        talk(text)
        if q is None and not store.paper(pid)['summary']: talk(prompts.NUDGE)              # it stopped without its summary: ask once more, in the same conversation
        if q is None and not store.paper(pid)['summary'] and not store.one("select 1 from findings where paper=? and withdrawn=''", pid): e = store.one("select text from events where paper=? and kind='say' order by id desc limit 1", pid); raise RuntimeError('AI 没有查完就停了' + (f'，它说：{e["text"][:240]}' if e else ''))
        settle(pid); store.put(pid, step='', progress=0, seen=0)
def front(pid):
    """Text of the first two pages of every PDF of a paper."""
    import pypdfium2 as P; o = ''
    for f in store.rows("select path from files where paper=? and lower(name) like '%.pdf'", pid)[:12]:
        try:
            with refs.PDF: d = P.PdfDocument(f['path']); o += ' '.join(d[i].get_textpage().get_text_range() for i in range(min(2, len(d)))).replace('\ufffe', '') + ' '; d.close()
        except Exception: pass
    return o
def corr(pid):
    """Read from the paper itself who the corresponding authors are, and where it says so."""
    import pypdfium2 as P
    from rawcheck.papers import authors
    p = store.paper(pid); m = json.loads(p['meta'] or '{}'); A = m.get('people') or []; best = None
    if not A: return
    F = store.rows("select name, path from files where paper=? and lower(name) like '%.pdf' order by size", pid); F = [f for f in F if not kinds.SI.search(f['name'])] or F
    for f in F[:6]:
        try:
            with refs.PDF:
                d = P.PdfDocument(f['path']); n = len(d); T = [d[i].get_textpage().get_text_range() if i < 40 or i > n - 6 else '' for i in range(min(n, 80))]; d.close()
            r = authors.find(T, [x['name'] for x in A])
        except Exception: continue
        if r and r['names'] and (best is None or r['firm'] > best['firm']): best = dict(r, file=f['name'])
        if best and best['firm']: break
    p = store.paper(pid); m = json.loads(p['meta'] or '{}'); A = m.get('people') or []; old = {x['name'] for x in A if x.get('lead') and not x.get('pdf')}           # the DOI look-up may have finished meanwhile
    m['corr'] = {**best, 'db': sorted(old)} if best else dict(names=[], none=bool(F))
    if best and best['firm'] and not m.get('checked'):                                  # checked: the marks were already compared with the article
        now = set(best['names']) | (old if best['left'] else set())
        for x in A: x['pdf'] = x['name'] in now and x['name'] not in old; x['lead'] = x['name'] in now
        for o in m.get('orgs') or []: o['lead'] = any(x['lead'] and o['name'] in x['orgs'] for x in A)
        m['orgs'] = sorted(m.get('orgs') or [], key=lambda q: (not q['lead'], not q.get('first'))); m['lead'] = [x['name'] for x in A if x['lead']]
    store.put(pid, meta=json.dumps(m, ensure_ascii=False))
def who(pid, doi):
    """Authors, institutions and funding of a paper that was added as files. Only the DOI is sent."""
    try:
        M = fetch.meta(doi); p = store.paper(pid)
        if not p['batch'] and M.get('title'):                                           # the DOI was read from a PDF: make sure it is this paper's and not one that it cites
            W = refs.words(M['title']); F = front(pid)
            if F and len(W & refs.words(F)) < .8 * len(W): store.put(pid, doi='', meta=json.dumps({**json.loads(p['meta'] or '{}'), 'people': []}, ensure_ascii=False)); store.event(pid, 'note', f'从 PDF 里读到的 DOI（{doi}）是另一篇论文的，没有采用。作者和单位请看论文首页。'); return
            if re.search(r'\.[A-Za-z]\w{1,4}$', p['title']) or p['title'].startswith('未命名'): store.put(pid, title=M['title'])
        store.put(pid, meta=json.dumps({**json.loads(p['meta'] or '{}'), **M}, ensure_ascii=False), journal=journals.full(p['journal'] or M.get('journal')), date=p['date'] or M.get('date') or '', year=p['year'] or M.get('year') or ''); corr(pid)
    except Exception: pass
def helper(q):
    """The directory helper answers one request. Its conversation is kept as paper 0."""
    if 0 in Q.run: raise RuntimeError('助手还在忙，等它做完')
    eng = store.get('engine', '')
    if eng not in ('api', 'claude', 'codex'): raise RuntimeError('还没有选 AI，请先到设置里选')
    Q.run[0] = Run(); Q.stop.discard(0); store.event(0, 'user', q); p = store.paper(0)
    if p['engine'] != eng: store.put(0, session='', history='', engine=eng)
    def go():
        try:
            s = store.get('api') or {}
            if eng == 'api' and not (s.get('model') and s.get('base')): raise RuntimeError('还没有填 AI 的地址和模型，请到“设置”里填')
            api(0, q, s) if eng == 'api' else local(0, q, eng)
        except Stopped: store.event(0, 'note', '已停下。')
        except Exception as e: store.event(0, 'error', str(e)[:600])
        finally: Q.run.pop(0, None); Q.stop.discard(0); store.put(0, step='')
    threading.Thread(target=go, daemon=True).start()
def keys():
    """Hand the keys from the settings to the part that asks OpenAlex and Crossref."""
    refs.KEYS.clear(); refs.KEYS.update(oa=store.open_key(store.get('oa_key', '')) if store.get('oa_key', '') else '', cr=store.open_key(store.get('cr_key', '')) if store.get('cr_key', '') else '', mail=store.get('cr_mail', ''))
def try_key(which, v):
    """Is this key or address accepted? (yes or no, sentence). Nothing is saved."""
    import urllib.error
    v = (v or '').strip() or refs.KEYS.get('mail' if which == 'mail' else which) or ''
    if not v: return False, '还没有填'
    if which == 'mail' and not re.fullmatch(r'[\w.+-]+@[\w-]+(\.[\w-]+)+', v): return False, '这不像一个邮箱'
    if re.search(r'[^\x21-\x7e]', v): return False, '里面有空格或中文，请重新复制'
    u, h = ('https://api.openalex.org/rate-limit', {'Authorization': 'Bearer ' + v}) if which == 'oa' else ('https://api.crossref.org/works?rows=0', {'crossref-api-key': 'Bearer ' + v} if which == 'cr' else {'User-Agent': f'rawcheck/1.0 (mailto:{v})'})
    q = urllib.request.Request(u, headers={'User-Agent': 'rawcheck/1.0', 'Accept': 'application/json'}); [q.add_unredirected_header(a, b) for a, b in h.items()]
    for i in range(3):
        try:
            with urllib.request.urlopen(q, timeout=20) as r: b = json.loads(r.read()); pool = r.headers.get('x-api-pool') or ''; break
        except urllib.error.HTTPError as e:
            if e.code in (401, 403): return False, '没有通过，请检查有没有复制全'
            if e.code == 429 and i < 2: time.sleep(2 + 3 * i); continue
            return False, f'对方暂时没有回应（{e.code}），过一会儿再试'
        except Exception as e: return False, f'连不上：{type(e).__name__}'
    if which == 'oa':
        b = b.get('rate_limit') or b; a, z = b.get('daily_budget_usd'), b.get('daily_remaining_usd'); return True, '可以用。' + (f'今天的免费额度 {a:g} 美元，还剩 {z:g} 美元。' if isinstance(a, (int, float)) and isinstance(z, (int, float)) else '')
    return True, '可以用，已经走付费通道。' if 'plus' in pool else '可以用，已经走较快的通道。' if 'polite' in pool else '对方收到了，但没有说明走的是哪个通道。'
def renew(pid, came=()):
    """New files came in: everything is read and checked again. Findings that were made keep their evidence, and new evidence gets new numbers. When only the article came and the numbers were compared before, those results stay and only the article is compared."""
    p = store.paper(pid); m = json.loads(p['meta'] or '{}'); K = {f['name']: f['kind'] for f in store.rows('select name, kind from files where paper=?', pid)}
    if p['auto'] and came and all(K.get(n) == 'pdf' for n in came):
        add = lambda L: [*(L or []), *(n for n in dict.fromkeys(came) if n not in (L or []))]; b = Q.idle.pop(pid, None); b and b.close(); store.put(pid, session='', history='', meta=json.dumps({**m, 'late': add(m.get('late')), 'fresh': add(m.get('fresh'))}, ensure_ascii=False)); return
    if 'late' in m or 'fresh' in m: store.put(pid, meta=json.dumps({k: v for k, v in m.items() if k not in ('late', 'fresh')}, ensure_ascii=False))
    used = {e for f in store.rows('select evidence from findings where paper=?', pid) for e in json.loads(f['evidence'] or '[]')}
    for e in store.rows('select id from evidence where paper=?', pid): e['id'] in used or store.run('delete from evidence where paper=? and id=?', pid, e['id'])
    b = Q.idle.pop(pid, None); b and b.close(); store.put(pid, auto='', session='', history='')
def data_words(pid):
    """What the paper's own PDF says about where its data is."""
    import pypdfium2 as P; o = ''
    for f in store.rows("select path from files where paper=? and lower(name) like '%.pdf' order by size", pid)[:6]:
        try:
            with refs.PDF: d = P.PdfDocument(f['path']); T = '\n'.join(d[i].get_textpage().get_text_range() for i in range(min(len(d), 60))); d.close()
        except Exception: continue
        for m in re.finditer(r'data\s+(?:and\s+(?:code|materials)\s+)?availability|availability\s+of\s+data|数据可用性', T, re.I): o += re.sub(r'(?<=[/.\-])\s*\r?\n\s*', '', T[m.start():m.start() + 1800]) + ' '
    return o[:12000]
def same_file(a, b):
    import hashlib; h = lambda p: hashlib.md5(open(p, 'rb').read()).digest(); return os.path.getsize(a) == os.path.getsize(b) and h(a) == h(b)
def settle(pid):
    """Status that follows from the findings and from what the user decided about them."""
    F = store.rows("select level, mine from findings where paper=? and withdrawn=''", pid); yes = [f for f in F if f['mine'] == 'yes']; open_ = [f for f in F if not f['mine']]; lv = min([f['level'] for f in yes + open_] or [''], key=lambda x: '一二三'.find(x[:1])); p = store.paper(pid)
    store.put(pid, status='yours' if open_ else 'bad' if yes else 'fine' if F or p['summary'] else 'basic', level=lv)
Q = Queue()
