"""Papers whose article the user downloads in the separate browser window. Whatever arrives there is sorted into the paper that was opened.

The user opens every paper and starts every download. In a row of papers nothing is fetched on its own: publishers lock out a whole university when papers are pulled one after another."""
import html, json, os, re, shutil, threading, time, urllib.parse
import lang
from rawcheck import store
from rawcheck.ai import runner
from rawcheck.papers import refs, kinds, edge, fetch
from rawcheck.folders import D

QUIET = 8                                                                                # seconds without a further download before the paper is checked
E = edge.E


def name(n):
    n = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', os.path.basename((n or '').replace('\\', '/')))[-110:].strip(' .'); return n or 'file'


def folder(p):
    """Where the files of this paper are kept; the same place that the automatic download uses."""
    d = os.path.join(runner.BASE['data'], D('材料'), D(f'批次{p["batch"]}' if p['batch'] else '单篇'), re.sub(r'[^\w.-]', '_', p['doi'] or f'paper{p["id"]}')); os.makedirs(d, exist_ok=True); return d


def lacks(p): return 'text' in p['lack'] or p['status'] == 'nofile'


def free(d, n):
    b, e = os.path.splitext(n); c = 1; f = os.path.join(d, n)
    while os.path.exists(f): c += 1; f = os.path.join(d, f'{b}_{c}{e}')
    return f


class Desk:
    def __init__(self): self.pid = 0; self.row = []; self.at = 0; self.auto = self.goal = False; self.tried = set(); self.saves = 0; self.live = {}; self.got = []; self.said = ''; self.due = {}; self.came = {}; self.last = 0.; self.looked = self.peeked = 0.; self.seen = None; self.shown = set(); self.lock = threading.RLock()
    # ---------------------------------------------------------------- what the page asks for
    def open(self, pid, row=None):
        """Show this paper in the window. row: go on with the next one of these when its article has arrived."""
        p = store.paper(pid)
        if not p or not p['doi']: raise RuntimeError('这篇没有 DOI，打不开它的网页')
        with self.lock: self.pid = pid; self.row = row or []; self.at = self.row.index(pid) if row else 0; self.auto = not row; self.goal = lacks(p); self.tried = set(); self.saves = 0; self.got = []; self.said = '正在打开浏览器窗口'; self.last = time.time(); self.seen = None
        store.REV[0] += 1; threading.Thread(target=self.go, args=(pid, p['doi']), daemon=True).start()
    def follow(self, pid):
        """The automatic search has left the window open at this paper, for the user to sign in."""
        with self.lock: self.pid = pid; self.row = []; self.at = 0; self.auto = self.goal = True; self.tried = set(); self.saves = 0; self.got = []; self.said = ''; self.last = time.time(); self.seen = None
        store.REV[0] += 1
    def go(self, pid, doi):
        try: E.visit('https://doi.org/' + doi); self.tell('', pid)
        except Exception as e: self.tell(f'没打开：{str(e)[:160]}', pid)
    def tell(self, t, pid=None):
        if pid in (None, self.pid): self.said = t; store.REV[0] += 1
    def next(self):
        """The next paper of the row that still lacks its article."""
        with self.lock:
            for k in range(self.at + 1, len(self.row)):
                p = store.paper(self.row[k])
                if p and p['doi'] and lacks(p): self.open(p['id'], self.row); return
        self.stop('都看过一遍了')
    def stop(self, why=''):
        with self.lock: self.pid = 0; self.row = []; self.said = why
        store.REV[0] += 1
        try:
            if E.ws: E.window('minimized'); E.shown = False
        except Exception: pass
    def front(self): E.show()
    def state(self): return dict(pid=self.pid, title=(store.paper(self.pid) or {}).get('title', '') if self.pid else '', at=self.at + 1, of=len(self.row), said=self.said, got=self.got[-6:], live=[dict(name=n, part=q) for n, q in self.live.values()])
    # ---------------------------------------------------------------- what arrives
    def run(self):
        threading.Thread(target=self.loop, daemon=True).start()
    def loop(self):
        import queue
        while True:
            try: k, x = E.news.get(timeout=1)
            except queue.Empty: k = ''
            try: self.news(k, x) if k else self.idle()
            except Exception as e: self.tell(f'出错了：{str(e)[:200]}')
    def news(self, k, x):
        g = x.get('guid')
        if k == 'begin': self.live[g] = [name(x.get('suggestedFilename')), 0]; self.last = time.time(); E.used = time.time()
        elif k == 'inProgress' and g in self.live: t = x.get('totalBytes') or 0; self.live[g][1] = min(1, (x.get('receivedBytes') or 0) / t) if t else 0
        elif k == 'canceled': self.live.pop(g, None)
        elif k == 'completed':
            n = (self.live.pop(g, None) or ['file'])[0]; f = self.landed(x, n); self.last = time.time()
            if f:                                                                        # a second name for the same file: the one in the list of downloads stays where it is
                q = free(E.box(), 'in_' + re.sub(r'\W', '', str(g))[:12] + os.path.splitext(n)[1])
                try: os.link(f, q)
                except OSError: shutil.copy2(f, q)
                self.take(self.pid, q, n)
            else: self.tell(f'{n} 下载完了，但没有找到这个文件。请再点一次下载')
        elif k == 'gone': self.live.clear(); self.pid and self.stop('浏览器窗口关掉了')
        store.REV[0] += 1
    def landed(self, x, n):
        """Where the browser put a finished download. Newer versions say so; otherwise it is the latest file of that name."""
        f = x.get('filePath') or ''
        if f and os.path.isfile(f): return f
        b, e = os.path.splitext(n); L = [os.path.join(E.box(), q) for q in os.listdir(E.box()) if q.lower().endswith(e.lower()) and q.startswith(b[:60]) and not q.endswith('.crdownload')]; return max(L, key=os.path.getmtime, default='')
    def take(self, pid, f, n, by=''):
        """One file from the window. It is moved to the paper, or kept aside when it looks like another paper's."""
        p = store.paper(pid) if pid else None; ext = n.lower().rsplit('.', 1)[-1]
        with open(f, 'rb') as h: head = h.read(1024)
        if b'%PDF' in head and ext != 'pdf': n += '.pdf'; ext = 'pdf'                        # some sites give the file no proper name
        if not f.lower().endswith('.' + ext): q = free(os.path.dirname(f), os.path.basename(f) + '.' + ext); os.replace(f, q); f = q         # what is inside is read according to the ending of the name
        if not p: os.remove(f); self.tell(f'收到 {n}，但不知道是哪一篇的，没有放进来。请先在工作台里打开那一篇'); return
        d = folder(p)
        if ext not in kinds.USE: q = free(d, n); shutil.move(f, q); store.event(pid, 'note', f'从浏览器窗口收到 {n}。这种文件程序读不了，放在论文的文件夹里，没有拿来查。'); self.got.append(n); return
        if ext == 'pdf' and b'%PDF' not in head: os.remove(f); self.tell(f'{n} 不是 PDF，多半是登录网页，没有放进来'); return
        if any(os.path.exists(o['path']) and runner.same_file(o['path'], f) for o in store.rows('select path from files where paper=?', pid) + (json.loads(p['meta'] or '{}').get('hold') or [])): os.remove(f); self.tell(f'{n} 已经有了'); self.got.append(n); return
        k = kinds.by_name(n) or 'si'; ok = True
        if ext == 'pdf':
            try: T = kinds.front(f); k = 'si' if kinds.by_name(n) == 'si' else kinds.by_text(T); ok = kinds.belongs(T, p['doi'], p['title']) or not ' '.join(T).strip()
            except Exception: T = []; k = kinds.by_name(n) or 'si'; ok = False
        n = lang.T('正文.pdf') if k == 'pdf' and ok else n; q = free(d, n); shutil.move(f, q); n = os.path.basename(q)
        if not ok:
            m = json.loads(p['meta'] or '{}'); m.setdefault('hold', []).append(dict(path=q, name=n, kind=k, top=re.sub(r'\s+', ' ', ' '.join(T))[:160])); store.put(pid, meta=json.dumps(m, ensure_ascii=False)); self.tell(f'{n} 里没有找到这篇的 DOI 和标题，先放在一边，请你确认'); return
        self.keep(pid, q, n, k, by)
    def keep(self, pid, q, n, k, by=''):
        store.run('insert into files(paper, path, name, size, kind) values(?,?,?,?,?)', pid, q, n, os.path.getsize(q), k); kinds.update(pid); self.got.append(n); self.due[pid] = time.time(); self.came.setdefault(pid, []).append(n); self.last = time.time(); self.tell('')
        store.event(pid, 'note', f'{"用你登录过的窗口自动拿到" if by else "从浏览器窗口收到"}：{n}（{dict(pdf="论文正文", si="补充材料", data="数据", code="脚本或说明")[k]}）。')
    def decide(self, pid, at, yes, kind=''):
        """The user says whether a file that was put aside belongs to the paper."""
        m = json.loads(store.paper(pid)['meta'] or '{}'); H = m.get('hold') or []
        if not 0 <= at < len(H): return
        x = H.pop(at); m['hold'] = H; store.put(pid, meta=json.dumps(m, ensure_ascii=False))
        if yes and os.path.exists(x['path']): self.keep(pid, x['path'], x['name'], kind if kind in ('pdf', 'si') else x['kind'])
        elif os.path.exists(x['path']): os.remove(x['path'])
    # ---------------------------------------------------------------- in between
    def idle(self):
        now = time.time()
        for i, t in list(self.due.items()):                                               # check again once nothing more is coming
            if now - t < QUIET or i == self.pid and (self.live or now - self.last < QUIET): continue
            p = store.paper(i)
            if not p: self.due.pop(i); self.came.pop(i, None); continue
            if i in runner.Q.run or i in runner.Q.seek: continue                          # wait for the check that is running
            self.due.pop(i); came = self.came.pop(i, [])
            if p['status'] not in ('wait', 'seek', 'find') or p['auto']: runner.renew(i, came); store.put(i, status='wait', note='', step='', sort=now); runner.Q.wake.set()
        if not self.pid: return
        p = store.paper(self.pid)
        if not p: self.stop(); return
        if E.ws and not self.live and now - self.peeked > 1.5: self.peeked = now; self.peek(); now = time.time(); p = store.paper(self.pid) or p
        if not self.goal: return
        if not lacks(p) and not self.live and now - self.last > 4:
            if self.row: self.next()
            elif self.got: self.stop('正文拿到了')
            return
        if self.auto and self.saves < 4 and now - self.looked > 2.5 and E.ws and not self.live: self.looked = now; self.alone(p)
    def peek(self):
        """A PDF that the user opened is shown in the window instead of being downloaded: take it from there."""
        if not E.lock.acquire(timeout=.2): return
        try:
            for u, tab in E.opened():
                if (self.pid, u) in self.shown: continue
                self.shown.add((self.pid, u)); f = os.path.join(E.box(), 'shown.pdf'); n = urllib.parse.unquote(urllib.parse.urlsplit(u).path.rsplit('/', 1)[-1]); self.tell('正在收下窗口里打开的 PDF')
                try: E.save(u, f, 3e8)
                except edge.Gone: return
                except Exception: self.tell('窗口里打开了一个 PDF，但没能自动收下。请点它右上角的保存按钮'); continue
                self.tell(''); self.take(self.pid, f, n if n.lower().endswith('.pdf') else 'article.pdf'); E.shut(tab)
        finally: E.lock.release()
    def alone(self, p):
        """One paper that the user opened: if the window is already signed in, the PDF can be had without a further click."""
        if not E.lock.acquire(timeout=.2): return
        try:
            x = E.look()
            if not x: return
            u, n = x[0].split('#')[0], len(x[1]); was = self.seen; self.seen = (u, n)
            if not was or was[0] != u or abs(was[1] - n) > 500: return                      # still changing
            if u in self.tried or p['doi'].lower() not in x[1].lower() or E.paywall(): return
            self.tried.add(u)
            m = re.search(r'<meta[^>]+citation_pdf_url[^>]+content="([^"]+)"|<meta[^>]+content="([^"]+)"[^>]+citation_pdf_url', x[1])
            for u in ([urllib.parse.urljoin(x[0], html.unescape(m[1] or m[2]))] if m else []) + edge.pdf_links(*x)[:2]:
                f = os.path.join(E.box(), 'auto.pdf'); self.saves += 1
                try: E.save(u, f, 3e8)
                except edge.Gone: return
                except Exception: continue
                self.take(p['id'], f, 'article.pdf', 'auto'); return
        finally: E.lock.release()


DESK = Desk()
