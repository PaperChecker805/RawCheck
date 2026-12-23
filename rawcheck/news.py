"""Is there a newer version? Asks the website once a day for a small file, sends nothing about the user, downloads nothing. The user decides."""
import json, os, re, threading, time, urllib.request
from rawcheck import store
from rawcheck.version import VERSION, HOME, key
PAGE = 'https://paperchecker805.github.io/RawCheck/version.json'; DAY = 86400; _lock = threading.Lock()
def look():
    """Asks now. Returns what is known, or raises if the website cannot be reached."""
    with _lock:
        old = store.get('news') or {}; store.set_('news', {**old, 'tried': time.time()})
        q = urllib.request.Request(os.environ.get('WB_NEWS') or PAGE, headers={'User-Agent': 'rawcheck/1.0', 'Cache-Control': 'no-cache'}); d = json.loads(urllib.request.urlopen(q, timeout=12).read(65536))
        v = str(d.get('version')); L = lambda k: [str(x)[:400] for x in d.get(k) or []][:20]
        if not re.fullmatch(r'\d{1,4}\.\d{1,4}\.\d{1,4}', v): raise ValueError('version.json')
        store.set_('news', dict(tried=time.time(), at=time.time(), version=v, date=str(d.get('date'))[:10], zh=L('zh'), en=L('en'))); return found(True)
def found(skipped=False):
    """The newer version, or None. Links are made here from the number, never taken from the file. skipped: also one the user does not want to hear about."""
    n = store.get('news') or {}; v = n.get('version')
    if not v or key(v) <= key(VERSION) or not skipped and (not store.get('news_on', True) or store.get('news_skip') == v): return None
    return dict(version=v, date=n.get('date', ''), zh=n.get('zh', []), en=n.get('en', []), page=f'{HOME}/releases/tag/v{v}', file=f'{HOME}/releases/download/v{v}/RawCheck-{v}.exe')
def watch():
    time.sleep(float(os.environ.get('WB_NEWS_WAIT') or 15))
    while True:
        n = store.get('news') or {}; t = time.time()
        if store.get('news_on', True) and t - n.get('at', 0) > DAY and t - n.get('tried', 0) > DAY / 6:            # no connection: again after four hours
            try: look()
            except Exception: pass
        time.sleep(1800)
