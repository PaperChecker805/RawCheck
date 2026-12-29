"""All state in one SQLite file, so that closing the program loses nothing."""
import ctypes, json, os, sqlite3, sys, threading, time
import lang
_t = threading.local(); PATH = None; _lock = threading.RLock()
SCHEMA = '''
create table if not exists papers(id integer primary key, title text, doi text default '', link text default '', added real, status text, step text default '', progress real default 0, note text default '', summary text default '', verdict text default '', level text default '', engine text default '', session text default '', history text default '', auto text default '', tokens integer default 0, cost real default 0, seen integer default 1, sort real);
create table if not exists files(id integer primary key, paper integer, path text, name text, size integer);
create table if not exists events(id integer primary key, paper integer, at real, kind text, text text, data text default '{}');
create table if not exists evidence(paper integer, id text, kind text, title text, text text, data text, primary key(paper, id));
create table if not exists findings(id integer primary key, paper integer, title text, level text, body text, evidence text, mine text default '', note text default '', at real, withdrawn text default '');
create table if not exists settings(key text primary key, value text);
create index if not exists ev on events(paper, id);
create table if not exists batches(id integer primary key, name text, created real, mode text default 'sift', source text default '', done real default 0, report text default '');
create table if not exists reports(id integer primary key, paper integer, target text, name text, kind text, contact text default '{}', subject text default '', body text default '', status text default 'writing', at real, sent real default 0, receipt text default '', next real default 0, note text default '', findings text default '[]', problem text default '');
create table if not exists contacts(id text primary key, data text);
create table if not exists trans(k text primary key, v text);
'''
MORE = dict(papers=dict(batch='integer default 0', journal="text default ''", year="text default ''", meta="text default '{}'", got="text default '{}'", mode="text default 'all'", usage="text default '{}'", lack="text default '?'", used="text default ''", date="text default ''", did="text default ''"), files=dict(kind="text default ''"), findings=dict(fig="text default ''"), batches=dict(sift="text default ''"))      # columns added after the first version
def open_db(path):
    global PATH; PATH = path; c = db(); c.executescript(SCHEMA)
    for t, C in MORE.items():
        have = {r[1] for r in c.execute(f'pragma table_info({t})')}; [c.execute(f'alter table {t} add column {k} {v}') for k, v in C.items() if k not in have]
    c.execute('create index if not exists pb on papers(batch, status)')
    for i, e, t in c.execute("select paper, id, text from evidence where text like '%碰巧这样的%' or text like '%去掉平缓的走势后%'").fetchall(): c.execute('update evidence set text=? where paper=? and id=?', (lang.reword(t), i, e))
    for i, t in c.execute("select id, auto from papers where auto like '%碰巧这样的%' or auto like '%去掉平缓的走势后%'").fetchall(): c.execute('update papers set auto=? where id=?', (lang.reword(t), i))
    c.execute("update reports set problem='没写成：AI 没有按要求的格式回信' where status='fail' and problem like '没写成：Expecting%'")
    c.commit()
def db():
    if getattr(_t, 'c', None) is None: _t.c = sqlite3.connect(PATH, timeout=30); _t.c.row_factory = sqlite3.Row; _t.c.execute('pragma journal_mode=wal'); _t.c.execute('pragma synchronous=normal')
    return _t.c
REV = [int(time.time() * 1000)]
def run(q, *a):
    with _lock: c = db(); r = c.execute(q, a); c.commit(); REV[0] += 1; return r.lastrowid
def new_id(c=None):
    """A number that no paper has had before. SQLite would give the number of a deleted paper to the next one, and what still runs or lies around for the old paper would end up in the new one."""
    return (c or db()).execute("select 1 + max(0, coalesce((select max(id) from papers), 0), coalesce((select max(paper) from events), 0), coalesce((select max(paper) from evidence), 0), coalesce((select cast(value as integer) from settings where key='last_paper'), 0))").fetchone()[0]
def add_paper(**k):
    with _lock: k = dict(id=new_id(), **k); return run(f'insert into papers({", ".join(k)}) values({", ".join("?" * len(k))})', *k.values())
def remove(I):
    """Deletes papers with everything that belongs to them, and remembers the highest number that was in use."""
    if not I: return
    with _lock:
        n = new_id() - 1; J = [(i,) for i in I]
        with db() as c:                                                                 # all of it or nothing
            c.execute("insert or replace into settings values('last_paper', ?)", (str(n),))
            for t in ('files', 'events', 'evidence', 'findings', 'reports'): c.executemany(f'delete from {t} where paper=?', J)
            c.executemany('delete from papers where id=?', J)
        REV[0] += 1
def rows(q, *a): return [dict(r) for r in db().execute(q, a).fetchall()]
def one(q, *a): r = db().execute(q, a).fetchone(); return dict(r) if r else None
def paper(i): return one('select * from papers where id=?', i)
def put(i, **k): run(f'update papers set {", ".join(f"{x}=?" for x in k)} where id=?', *k.values(), i)
def codes(p, text, en=None):
    """What the short codes in a text stand for: P1 is a PDF, S28 a sheet."""
    import os, re; N = json.loads(p['meta'] or '{}').get('names') or {}; o = []
    for k in dict.fromkeys(re.findall(r'(?<![A-Za-z0-9.])([PS]\d{1,3})(?=\s*(?:!|第|[,，、;；.。)）]|$|\s))', text)):
        v = N.get(k)
        if not v: continue
        f, sh = (v, '') if isinstance(v, str) else v; f = lang.T('论文正文', en) if f in ('正文.pdf', 'Article.pdf') else os.path.basename(f); g = re.fullmatch(r'第(\d+)页', sh or '')          # curves read from a page of a PDF: that is no worksheet
        o.append((k, lang.T(f'{f} 第 {g[1]} 页图里的曲线', en) if g else lang.T(f'{f} 的工作表“{sh}”', en) if sh else f))
    return o
def spend(i, new=0, hit=0, make=0, out=0, cost=0, letter=False):
    """Tokens: read fresh, read from the AI's cache, written to the cache, produced. Letters are kept apart from the investigation."""
    with _lock:
        p = paper(i)
        if not p: return
        u = json.loads(p['usage'] or '{}'); k = 'letter' if letter else 'check'; v = u.get(k) or [0, 0, 0, 0, 0]; u[k] = [a + (b or 0) for a, b in zip(v, (new, hit, make, out, cost))]; n = sum(x or 0 for x in (new, hit, make, out)); put(i, usage=json.dumps(u), tokens=(p['tokens'] or 0) + n, cost=(p['cost'] or 0) + (cost or 0))
def event(i, kind, text='', **data): return run('insert into events(paper, at, kind, text, data) values(?,?,?,?,?)', i, time.time(), kind, text, json.dumps(data, ensure_ascii=False))
def get(k, d=None): r = one('select value from settings where key=?', k); return json.loads(r['value']) if r else d
def set_(k, v): run('insert or replace into settings values(?,?)', k, json.dumps(v, ensure_ascii=False))
# keys are encrypted for the Windows account that typed them: a copied data folder does not carry a usable key
class _B(ctypes.Structure): _fields_ = [('n', ctypes.c_ulong), ('p', ctypes.POINTER(ctypes.c_char))]
def _dp(b, f):
    i = _B(len(b), ctypes.create_string_buffer(b, len(b))); o = _B()
    if not f(ctypes.byref(i), None, None, None, None, 0, ctypes.byref(o)): raise OSError('Windows 加密失败')
    r = ctypes.string_at(o.p, o.n); ctypes.windll.kernel32.LocalFree(o.p); return r
def lock_key(s): return _dp(s.encode(), ctypes.windll.crypt32.CryptProtectData).hex()
def open_key(h):
    try: return _dp(bytes.fromhex(h), ctypes.windll.crypt32.CryptUnprotectData).decode()
    except Exception: return ''
