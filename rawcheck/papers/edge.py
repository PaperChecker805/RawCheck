"""A separate Edge (or Chrome) window for papers that need the user's own subscription.

It has its own profile in the data folder, so it does not see the accounts of the everyday browser. The user signs in to the library in it once.
Nothing is filled in, clicked or solved for the user: when a page asks for a sign-in or a check that a person is there, the window comes to the front and waits."""
import base64, json, os, queue, subprocess, threading, time, urllib.parse

BASE = {}                                                                                # dir: where the profile is kept
CHECK = ('just a moment', '请稍候', 'attention required', 'verify you are human', 'are you a robot', 'security verification', 'checking your browser')
PAY = r'Buy (this )?article|Access options|Get access|Purchase (PDF|access)|Subscribe to journal|Rent or buy|Log in via an institution|Access through your (institution|organi[sz]ation)|Check access|Institutional (sign|log) ?in'


VIEWER = 'chrome-extension://mhjfbmdgcfjbbpaeojofohoefgiehjai'                            # the PDF viewer built into Edge and Chrome
class Gone(Exception): pass


class Edge:
    def __init__(self): self.lock = threading.RLock(); self.pen = threading.Lock(); self.ws = None; self.proc = None; self.n = 0; self.used = 0.; self.shown = False; self.wait = {}; self.news = queue.Queue(); self.live = set()
    # -------------------------------------------------- starting and talking
    def start(self):
        if self.ws:
            try: self.cmd('Browser.getVersion'); return
            except Exception: self.drop()
        import websocket
        from rawcheck.reports import report
        exe = report.browser()
        if not exe: raise RuntimeError('没有找到 Edge 或 Chrome')
        d = BASE['dir']; os.makedirs(d, exist_ok=True); f = os.path.join(d, 'DevToolsActivePort'); link = lambda port, path, t: websocket.create_connection(f'ws://127.0.0.1:{port}{path}', origin='http://127.0.0.1', timeout=t)
        try: self.ws = link(*open(f).read().split('\n')[:2], 3)                            # the window is still open from before: go on with it
        except Exception: self.ws = None
        old = bool(self.ws)
        if not old: self.launch(exe, d, f, link)
        self.join(old)
    def launch(self, exe, d, f, link):
        try: os.remove(f)
        except OSError: pass
        self.wish(d); self.proc = subprocess.Popen([exe, f'--user-data-dir={d}', '--remote-debugging-port=0', '--remote-allow-origins=http://127.0.0.1', '--no-first-run', '--no-default-browser-check', '--disable-sync', '--restore-last-session', '--hide-crash-restore-bubble', '--start-minimized', '--window-size=1180,860', 'about:blank']); t = time.time()
        while time.time() - t < 20:
            try: port, path = open(f).read().split('\n')[:2]; break
            except (OSError, ValueError): time.sleep(.2)
        else: raise RuntimeError('Edge 没有打开。如果下载用的 Edge 窗口还开着，请先关掉')
        self.ws = link(port, path, 60)
    def join(self, old):
        """Sign-ins that a site only keeps for one session are kept as well: the browser is told to go on where it stopped. The pages of the last time are closed."""
        self.ws.settimeout(None); self.sid = None; self.live = set(); threading.Thread(target=self.listen, args=(self.ws,), daemon=True).start()
        T = [t for t in self.cmd('Target.getTargets')['targetInfos'] if t['type'] == 'page']; self.target = T[0]['targetId'] if T and old else self.cmd('Target.createTarget', url='about:blank')['targetId']
        if not old: [self.shut(t['targetId']) for t in T]
        self.sid = self.cmd('Target.attachToTarget', targetId=self.target, flatten=True)['sessionId']; self.cmd('Page.enable'); self.cmd('Network.enable'); self.shown = False
        old or self.sweep(); self.cmd('Browser.setDownloadBehavior', behavior='allow', downloadPath=self.box(), eventsEnabled=True)
    def box(self): return os.path.abspath(os.path.join(BASE['dir'], 'Incoming'))             # what the user downloads in the window lands here first; the browser drops the file when the path has a forward slash
    def sweep(self):
        """Files keep their names in the window's own list of downloads, so they stay here until the window is opened the next time."""
        os.makedirs(self.box(), exist_ok=True)
        for f in os.listdir(self.box()):
            try: os.remove(os.path.join(self.box(), f))
            except OSError: pass
    def wish(self, d):
        """PDFs are to be downloaded, not shown in the window, and the window must not sign itself in with the Windows account and start to synchronise. These settings are those of the separate profile only."""
        f = os.path.join(d, 'Default', 'Preferences')
        try: q = json.load(open(f, encoding='utf-8')) if os.path.exists(f) else {}
        except (OSError, ValueError): return
        if (q.get('plugins') or {}).get('always_open_pdf_externally') is True and (q.get('signin') or {}).get('allowed') is False: return
        q.setdefault('plugins', {})['always_open_pdf_externally'] = True; q.setdefault('signin', {}).update(allowed=False, allowed_on_next_startup=False); os.makedirs(os.path.dirname(f), exist_ok=True); json.dump(q, open(f, 'w', encoding='utf-8'))
    def listen(self, ws):
        """Hands answers to whoever is waiting for them, and news about downloads to the queue."""
        try:
            while True:
                r = json.loads(ws.recv())
                if 'id' in r: b = self.wait.pop(r['id'], None); b and b.put(r)
                elif r.get('method') == 'Browser.downloadWillBegin': self.live.add(r['params']['guid']); self.news.put(('begin', r['params']))
                elif r.get('method') == 'Browser.downloadProgress':
                    if r['params']['state'] != 'inProgress': self.live.discard(r['params']['guid'])
                    self.news.put((r['params']['state'], r['params']))
        except Exception: pass
        if self.ws is ws: self.ws = None; self.sid = None; self.news.put(('gone', {}))
        for k in list(self.wait): b = self.wait.pop(k, None); b and b.put(None)
    def drop(self):
        try: self.ws and self.ws.close()
        except Exception: pass
        self.ws = None; self.sid = None
    def cmd(self, method, **p):
        with self.pen: self.n += 1; k = self.n
        q = dict(id=k, method=method, params=p)
        if self.sid and not method.startswith(('Browser.', 'Target.')): q['sessionId'] = self.sid
        b = self.wait[k] = queue.Queue(1)
        try:
            with self.pen: self.ws.send(json.dumps(q))
            r = b.get(timeout=60)
        except Exception: r = None
        if r is None: self.wait.pop(k, None); self.drop(); raise Gone('下载用的 Edge 窗口关掉了')
        if 'error' in r: raise RuntimeError(str(r['error'].get('message'))[:200])
        return r['result']
    def js(self, e): return self.cmd('Runtime.evaluate', expression=e, returnByValue=True, awaitPromise=True)['result'].get('value')
    def window(self, state):
        w = self.cmd('Browser.getWindowForTarget', targetId=self.target)['windowId']; self.cmd('Browser.setWindowBounds', windowId=w, bounds=dict(windowState='normal')); state == 'minimized' and self.cmd('Browser.setWindowBounds', windowId=w, bounds=dict(windowState=state))
    def show(self):
        """Bring the window to the front: the user has something to do in it."""
        with self.lock: self.start(); self.window('normal'); self.cmd('Page.bringToFront'); self.shown = True; self.used = time.time()
    def tab(self):
        """The page that is steered. A new one when the user has closed it."""
        self.start()
        if any(t['targetId'] == self.target for t in self.cmd('Target.getTargets')['targetInfos']): return
        self.sid = None; self.target = self.cmd('Target.createTarget', url='about:blank')['targetId']; self.sid = self.cmd('Target.attachToTarget', targetId=self.target, flatten=True)['sessionId']; self.cmd('Page.enable'); self.cmd('Network.enable')
    def visit(self, url):
        """Show a page to the user and leave the rest to them."""
        with self.lock: self.tab(); self.cmd('Page.navigate', url=url); self.show()
    def look(self):
        """(address, HTML) of the page in front of the user, or None while it is loading or the site is checking the visitor."""
        with self.lock:
            if not self.ws or self.js('document.readyState') != 'complete' or any(c in (self.js('document.title') or '').lower() for c in CHECK): return None
            return self.js('location.href'), self.js('document.documentElement.outerHTML')
    def opened(self):
        """Addresses of the PDFs that the window is showing: Edge opens them itself, whatever the setting says. [(address, tab)]"""
        with self.lock:
            if not self.ws: return []
            T = self.cmd('Target.getTargets')['targetInfos']; o = []
            if not any(VIEWER in t['url'] for t in T): return []
            for t in T:
                if t['type'] != 'page' or not t['url'].startswith('http'): continue
                was = self.sid
                try: self.sid = self.cmd('Target.attachToTarget', targetId=t['targetId'], flatten=True)['sessionId']; k = self.js('document.contentType'); self.cmd('Target.detachFromTarget', sessionId=self.sid)
                except RuntimeError: k = ''
                finally: self.sid = was if self.ws else None
                if k == 'application/pdf': o.append((t['url'], t['targetId']))
            return o
    def shut(self, tab):
        with self.lock: tab == self.target or self.ws and self.cmd('Target.closeTarget', targetId=tab)
    # -------------------------------------------------- pages and files
    def page(self, url, stop=lambda: False):
        """(address, HTML) of a page as this browser shows it. Waits while the site checks the visitor; that check is the user's to pass."""
        with self.lock:
            self.tab(); self.used = time.time(); self.cmd('Page.navigate', url=url); t = time.time(); asked = False; same = 0; last = -1
            while time.time() - t < (90 if asked else 30):
                if stop(): raise InterruptedError
                time.sleep(.5); title = (self.js('document.title') or '').lower(); n = self.js('document.readyState=="complete"?document.documentElement.outerHTML.length:-1')
                if any(c in title for c in CHECK):
                    if time.time() - t > 9 and not asked: asked = True; self.show()
                    continue
                same = same + 1 if n == last and n > 3000 else 0; last = n
                if same >= 2: break
            if any(c in (self.js('document.title') or '').lower() for c in CHECK): raise RuntimeError('网站要确认是不是真人，请在 Edge 窗口里点一下，再点“再找一次”')
            return self.js('location.href'), self.js('document.documentElement.outerHTML')
    def paywall(self): return bool(self.js(f'/{PAY}/i.test(document.body.innerText)'))
    def save(self, url, path, limit, tick=lambda g, t: None):
        """Download with the sign-in of this browser. Raises PermissionError when a page comes back instead of a file."""
        with self.lock:
            self.start(); self.used = time.time(); f = self.cmd('Page.getFrameTree')['frameTree']['frame']['id']; r = self.cmd('Network.loadNetworkResource', frameId=f, url=url, options=dict(disableCache=False, includeCredentials=True))['resource']; h = {k.lower(): v for k, v in (r.get('headers') or {}).items()}; s = r.get('stream')
            try:
                if not r.get('success') or r.get('httpStatusCode', 200) >= 400: raise PermissionError(f'网站没有给（{int(r.get("httpStatusCode") or 0) or r.get("netErrorName")}）')
                n = int(h.get('content-length') or 0) if (h.get('content-length') or '').isdigit() else 0; got = 0
                if n > limit: raise ValueError(f'太大（{n / 1e6:.0f} MB）')
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path + '.part', 'wb') as o:
                    while True:
                        q = self.cmd('IO.read', handle=s, size=1 << 20); b = base64.b64decode(q['data']) if q.get('base64Encoded') else q['data'].encode('utf-8')
                        if not got and (path.lower().endswith('.pdf') and not b.lstrip().startswith(b'%PDF') or not path.lower().endswith(('.pdf', '.txt', '.csv')) and b.lstrip()[:15].lower().startswith((b'<!doctype html', b'<html'))): raise PermissionError('要登录或订阅')
                        o.write(b); got += len(b); tick(got, n)
                        if got > limit: raise ValueError(f'太大（超过 {limit / 1e6:.0f} MB）')
                        if q.get('eof'): break
                os.replace(path + '.part', path); return got
            finally:
                if s:
                    try: self.cmd('IO.close', handle=s)
                    except Exception: pass
                if os.path.exists(path + '.part'): os.remove(path + '.part')
    def close(self):
        if not self.ws: return
        with self.lock:
            try: self.cmd('Browser.close')
            except Exception: pass
            self.drop()
    def rest(self):
        """Close the window when it has not been used for three minutes and the user is not signing in with it."""
        if self.ws and not self.shown and not self.live and time.time() - self.used > 180: self.close()


E = Edge()


def pdf_links(land, html_text):
    """Where a publisher keeps the PDF when the page has no citation_pdf_url."""
    import re
    u = urllib.parse.urlsplit(land); o = []; m = re.search(r'ieeexplore\.ieee\.org/(?:abstract/)?document/(\d+)', land)
    if m: o.append(f'https://ieeexplore.ieee.org/stampPDF/getPDF.jsp?tp=&arnumber={m[1]}')
    m = re.search(r'/doi/(?:abs/|full/|epdf/|10\.)?(10\.\d{4,9}/[^?#]+|\d{4,9}/[^?#]+)', u.path)
    if m and 'ieee' not in land:
        d = m[1] if m[1].startswith('10.') else '10.' + m[1]; h = f'{u.scheme}://{u.netloc}'
        o += [f'{h}/doi/pdfdirect/{d}?download=true'] if 'wiley' in u.netloc else [f'{h}/doi/pdf/{d}?download=true', f'{h}/doi/pdf/{d}']
    m = re.search(r'sciencedirect\.com/science/article/(?:abs/)?pii/(\w+)', land)
    if m: o += [urllib.parse.urljoin(land, x.replace('&amp;', '&')) for x in re.findall(rf'href="([^"]*{m[1]}/pdfft[^"]*)"', html_text)[:1]]
    return o
