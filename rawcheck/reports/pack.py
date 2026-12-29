"""Checked papers in one file, to be brought into another RawCheck: a long list can be checked on a server and reviewed at home.

The file is a zip: manifest.json (where it comes from, with which program and settings), papers.db (the same tables as our own data base, only the papers that are done) and the files of the papers.
Bringing it in never overwrites what is known here. A copy of the data base is made first."""
import glob, hashlib, json, os, re, shutil, sqlite3, time, uuid, zipfile
from contextlib import closing
from rawcheck import ROOT, store
from rawcheck.ai import runner
from rawcheck.ai.runner import Q
from rawcheck.folders import D
from rawcheck.papers import refs
from rawcheck.reports import summary
from rawcheck.version import VERSION

FORMAT = 1
CHECKED = ('basic', 'clean', 'fine', 'yours', 'bad'); MISSED = ('nofile', 'fail', 'stop', 'empty')          # checked; settled without having been checked
TABLES = ('papers', 'files', 'events', 'evidence', 'findings', 'batches')
SQUEEZED = ('.zip', '.xlsx', '.xlsm', '.docx', '.pdf', '.gz', '.tgz', '.7z', '.rar', '.png', '.jpg', '.jpeg', '.npz')
marks = lambda L: ','.join('?' * len(L))


def rules():
    """The settings that decide which files are found and what is compared. Two computers with the same rules and the same program find the same."""
    return dict(checks=runner.checks(), limit=store.get('limit', 300), minutes=store.get('minutes', 30), repos=bool(store.get('repos', True)))


def program():
    """A short sign of the checks and the downloader. '' in the packaged program, which carries no sources."""
    L = [*sorted(glob.glob(os.path.join(ROOT, 'engine', '*.py'))), os.path.join(ROOT, 'papers', 'fetch.py')]; h = hashlib.sha256()
    if len(L) < 5 or not all(os.path.isfile(f) for f in L): return ''
    for f in L:
        with open(f, 'rb') as b: h.update(os.path.basename(f).encode() + b'\0' + b.read().replace(b'\r\n', b'\n'))
    return h.hexdigest()[:12]


def temp():
    t = os.path.join(runner.BASE['data'], D('临时'), 'pack' + uuid.uuid4().hex[:8]); os.makedirs(t, exist_ok=True); return t


def insert(c, table, row):
    return c.execute(f'insert into {table}({",".join(row)}) values({marks(row)})', list(row.values())).lastrowid


# ---------------------------------------------------------------- out
def write(path, batch=0, files='odd'):
    """files: 'odd' takes along the files of papers in which something was found or that an AI looked at, 'all' those of every paper, 'none' no files. What is left out can be downloaded again."""
    path = os.path.abspath(path); w = ' and batch=%d' % batch if batch else ''
    if os.path.isdir(path): raise ValueError('请给一个文件名，例如 result.zip')
    if files not in ('odd', 'all', 'none'): raise ValueError('files 只能是 odd、all 或 none')
    P = store.rows(f'select id, status, batch from papers where id>0 and status in ({marks(CHECKED + MISSED)}){w} order by id', *CHECKED, *MISSED); left = store.one(f'select count(*) n from papers where id>0 and status not in ({marks(CHECKED + MISSED)}){w}', *CHECKED, *MISSED)['n']
    if not P: raise ValueError('还没有查完的论文')
    if not store.get('library'): store.set_('library', uuid.uuid4().hex[:12])
    t = temp(); part = path + '.part'; os.makedirs(os.path.dirname(path), exist_ok=True); n = 0; pics = set()
    try:
        with zipfile.ZipFile(part, 'w', zipfile.ZIP_DEFLATED, strict_timestamps=False) as z, closing(sqlite3.connect(os.path.join(t, 'papers.db'))) as o:
            for k in TABLES: o.execute(store.one("select sql from sqlite_master where type='table' and name=?", k)['sql'])
            for b in sorted({p['batch'] for p in P} - {0}):
                for r in store.rows('select * from batches where id=?', b): insert(o, 'batches', dict(r, report=''))
            for q in P:
                i = q['id']; p = store.paper(i)
                if not p or p['status'] not in CHECKED + MISSED: continue                # started again in the meantime
                m = {k: v for k, v in json.loads(p['meta'] or '{}').items() if k != 'hold'}; insert(o, 'papers', dict(p, session='', history='', step='', progress=0, meta=json.dumps(m, ensure_ascii=False)))
                take = files == 'all' or files == 'odd' and p['status'] in CHECKED and p['status'] != 'clean'
                F = store.rows('select * from files where paper=? order by id', i); take = take and all(os.path.isfile(f['path']) for f in F)                # all files of a paper or none: with a part of them the tables would get other numbers
                for f in F:
                    a = ''
                    if take: e = os.path.splitext(f['path'])[1].lower(); a = f'files/{i}/{f["id"]}{e}'; z.write(f['path'], a, zipfile.ZIP_STORED if e in SQUEEZED else zipfile.ZIP_DEFLATED); n += 1
                    insert(o, 'files', dict(f, path=a))
                for k in ('events', 'evidence', 'findings'):
                    for r in store.rows(f'select * from {k} where paper=?', i): insert(o, k, r)
                for r in store.rows("select data from evidence where paper=? and data like '%\"pics\"%'", i):
                    for c in json.loads(r['data'] or '{}').get('pics') or []:
                        f = summary.pic_file([c]); a = str(c.get('file') or '').replace('\\', '/')
                        if f and a not in pics: pics.add(a); z.write(f, 'pictures/' + a, zipfile.ZIP_STORED)
                o.commit()
            o.close(); z.write(os.path.join(t, 'papers.db'), 'papers.db'); z.writestr('manifest.json', json.dumps(dict(format=FORMAT, library=store.get('library'), created=time.time(), version=VERSION, program=program(), rules=rules(), papers=len(P), left=left, files=files), ensure_ascii=False, indent=1))
        os.replace(part, path)
    finally:
        shutil.rmtree(t, ignore_errors=True)
        try: os.remove(part)
        except OSError: pass
    return dict(path=path, papers=len(P), checked=sum(p['status'] in CHECKED for p in P), files=n, size=os.path.getsize(path), left=left)


def free(batch=0, go=False):
    """Downloaded files of papers in which nothing odd was found. They fill the disk of a server; they can be fetched again. Files that the user added are not touched."""
    top = os.path.normpath(os.path.join(runner.BASE['data'], D('材料'))) + os.sep; n = size = 0
    for p in store.rows("select id, meta from papers where id>0 and batch>0 and status='clean' and doi<>'' and got<>'{}'" + (' and batch=%d' % batch if batch else '')):
        F = store.rows('select path, size from files where paper=?', p['id'])
        if not F or p['id'] in Q.run or not all(os.path.normpath(f['path']).startswith(top) for f in F): continue
        n += 1; size += sum(f['size'] or 0 for f in F)
        if not go: continue
        b = Q.idle.pop(p['id'], None); b and b.close(); store.put(p['id'], meta=json.dumps({**json.loads(p['meta'] or '{}'), 'packed': True}, ensure_ascii=False)); store.run('delete from files where paper=?', p['id'])
        for f in F:
            try: os.remove(f['path'])
            except OSError: pass
        for d in {os.path.dirname(f['path']) for f in F}:
            try: os.rmdir(d)
            except OSError: pass
    return dict(papers=n, size=size, done=go)


# ---------------------------------------------------------------- in
def name(p):
    """What makes two papers the same: the DOI, or without one the words of the title."""
    d = refs.doi(p['doi'] or '') or (p['doi'] or ''); return d.lower() or 'title ' + re.sub(r'\W+', ' ', p['title'] or '').strip().lower()


def known():
    """{name: paper} for what is here already. Of several entries for one paper, the one with the most in it."""
    H = {}; rank = lambda r: (r['findings'], bool(r['auto']), r['files'])
    for r in store.rows("select id, doi, title, status, auto<>'' as auto, (engine<>'' or session<>'' or history<>'') as ai, (select count(*) from files where paper=papers.id) as files, (select count(*) from findings where paper=papers.id) as findings from papers where id>0"):
        k = name(r)
        if k not in H or rank(r) > rank(H[k]): H[k] = r
    return H


WAITING = ('seek', 'nofile', 'empty'); PLAIN = ('basic', 'clean')
def decide(p, h, replace):
    """new: not here yet. fill: here, but nothing was found or compared so far. redo: only the basic checks were run here, and the user wants the others. here: stays as it is."""
    if not h: return 'new'
    if p['status'] in MISSED: return 'here'
    if h['status'] in WAITING and not (h['auto'] or h['files'] or h['findings']): return 'fill'
    return 'redo' if replace and h['status'] in PLAIN and not (h['findings'] or h['ai']) else 'here'


def differences(m):
    """Why the results may not be the same as if they had been made here."""
    mine = rules(); R = m.get('rules') or {}; o = [f'{k}: {json.dumps(R.get(k), ensure_ascii=False)} / {json.dumps(mine[k], ensure_ascii=False)}' for k in mine if (sorted(R[k]) != sorted(mine[k]) if k == 'checks' and isinstance(R.get(k), list) else R.get(k) != mine[k])]
    if m.get('version') != VERSION: o.append(f'version: {m.get("version")} / {VERSION}')
    elif m.get('program') and program() and m['program'] != program(): o.append(f'program: {m["program"]} / {program()}')
    return o


def backup():
    d = os.path.join(runner.BASE['data'], 'Backup'); os.makedirs(d, exist_ok=True); f = os.path.join(d, f'before_merge_{time.strftime("%Y%m%d_%H%M%S")}.db')
    with closing(sqlite3.connect(f)) as c: store.db().backup(c)
    return f


def unpack(z, a, d, n):
    """One file out of the zip into folder d, under a name of its own. Names inside the zip never decide where a file goes."""
    n = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', re.split(r'[\\/]', n)[-1])[-110:].strip(' .') or 'file'; b, e = os.path.splitext(n); k = 1; os.makedirs(d, exist_ok=True)
    while os.path.exists(os.path.join(d, n)): k += 1; n = f'{b}_{k}{e}'
    f = os.path.join(d, n)
    with z.open(a) as i, open(f, 'wb') as o: shutil.copyfileobj(i, o, 1 << 20)
    return f


def read(path, replace=False, dry=False):
    path = os.path.abspath(path); data = runner.BASE['data']; t = temp(); made = []; kept = False
    if not os.path.isfile(path): raise ValueError('找不到这个文件')
    try:
        try: z = zipfile.ZipFile(path); m = json.loads(z.read('manifest.json')); there = set(z.namelist())
        except (zipfile.BadZipFile, KeyError, ValueError): raise ValueError('这个文件不是 RawCheck 导出的论文包')
        with z:
            if m.get('format') != FORMAT: raise ValueError('这个论文包的格式和现在的版本不一样，请两边用同一版 RawCheck')
            with z.open('papers.db') as i, open(os.path.join(t, 'papers.db'), 'wb') as o: shutil.copyfileobj(i, o, 1 << 20)
            with closing(sqlite3.connect(os.path.join(t, 'papers.db'))) as S:
                S.row_factory = sqlite3.Row; get = lambda q, *a: [dict(r) for r in S.execute(q, a).fetchall()]
                H = known(); plan = []; n = dict(new=0, fill=0, redo=0, here=0, missed=0); seen = set()
                for p in get('select * from papers where id>0 order by id'):
                    k = name(p)
                    if p['status'] not in CHECKED + MISSED or k in seen: continue
                    seen.add(k); h = H.get(k); what = decide(p, h, replace); n[what] += 1; n['missed'] += p['status'] in MISSED; what != 'here' and plan.append((what, p, h and h['id']))
                out = dict(n, papers=len(seen), findings=0, files=0, away=0, differ=differences(m), left=m.get('left', 0), backup='', dry=dry)
                if dry or not plan: return out

                # 1. files first: this takes long, and until the data base is changed nobody sees them
                L = {}; size = 0
                for _, p, _ in plan:
                    F = get('select * from files where paper=? order by id', p['id']); L[p['id']] = F if F and all(f['path'] in there for f in F) else []
                    size += sum(z.getinfo(f['path']).file_size for f in L[p['id']]); out['away'] += bool(F and not L[p['id']])
                if shutil.disk_usage(data).free < size + 3e9: raise ValueError(f'磁盘空间不够，这些文件要 {size / 1e9:.1f} GB')
                for _, p, _ in plan:
                    d = os.path.join(data, D('材料'), 'Merged', re.sub(r'[^\w.-]', '_', p['doi'] or f'{m.get("library") or "paper"}_{p["id"]}'))
                    for f in L[p['id']]: f['path'] = unpack(z, f['path'], d, f['name']); made.append(f['path'])
                    out['files'] += len(L[p['id']])
                    for r in get("select data from evidence where paper=? and data like '%\"pics\"%'", p['id']):
                        for c in json.loads(r['data'] or '{}').get('pics') or []:
                            a = str(c.get('file') or '').replace('\\', '/'); f = os.path.normpath(os.path.join(data, a))
                            if 'pictures/' + a in there and f.startswith(os.path.normpath(os.path.join(data, 'Pictures')) + os.sep) and not os.path.exists(f):
                                os.makedirs(os.path.dirname(f), exist_ok=True); made.append(f)
                                with z.open('pictures/' + a) as i, open(f, 'wb') as o: shutil.copyfileobj(i, o, 1 << 20)

                # 2. then the data base, all of it or nothing
                out['backup'] = backup(); B = {b['id']: b for b in get('select * from batches')}; mine = {}
                with Q.lock, store._lock:                                                # nothing is taken from the queue meanwhile
                    c = store.db(); have = {k: {r[1] for r in c.execute(f'pragma table_info({k})')} for k in TABLES}; fit = lambda k, r: {a: b for a, b in r.items() if a in have[k]}
                    c.execute('begin immediate')
                    try:
                        for what, p, i in plan:
                            old = p['id']; F = L[old]; now = dict(c.execute('select * from papers where id=?', (i,)).fetchone() or {}) if i else {}
                            if what == 'fill' and now.get('status') not in WAITING or what == 'redo' and (now.get('status') not in PLAIN or i in Q.run): n[what] -= 1; out[what] -= 1; out['here'] += 1; continue          # it was started here in the meantime
                            G = get('select * from findings where paper=? order by id', old); open_ = [g for g in G if not g['withdrawn']]; lost = p['status'] in MISSED
                            status = 'nofile' if lost else 'yours' if open_ else p['status'] if p['status'] in ('fine', *PLAIN) else 'basic'
                            meta = {**json.loads(now.get('meta') or '{}'), **{k: v for k, v in json.loads(p['meta'] or '{}').items() if k not in ('hold', 'fresh', 'stuck')}, 'merged': m.get('library') or ''}; meta.pop('packed', None)
                            if not F and not lost: meta['packed'] = True                  # its files are fetched when somebody wants to look into it, and then everything is compared again
                            row = fit('papers', {k: v for k, v in p.items() if k not in ('id', 'batch', 'added', 'sort', 'mode')}); row.update(status=status, note='另一台机器上没查成' + (f'：{p["note"]}' if p['note'] else '') if lost else p['note'], session='', history='', step='', progress=0, seen=int(status not in ('yours', 'basic')), meta=json.dumps(meta, ensure_ascii=False))
                            if what == 'new':
                                b = B.get(p['batch']); k = 0
                                if b:
                                    k = mine.get(b['id'])
                                    if k is None:
                                        s = f'merged {m.get("library")} {b["id"]}'; x = c.execute('select id from batches where source=?', (s,)).fetchone()          # a later file from the same computer goes on with the same list
                                        k = mine[b['id']] = x[0] if x else insert(c, 'batches', fit('batches', {**{a: v for a, v in b.items() if a != 'id'}, 'created': time.time(), 'done': time.time(), 'source': s, 'report': ''}))
                                at = time.time(); i = insert(c, 'papers', dict(row, id=store.new_id(c), batch=k, added=at, sort=at, mode=p['mode']))
                            else:
                                for k in ('evidence', 'files'): c.execute(f'delete from {k} where paper=?', (i,))
                                c.execute(f'update papers set {", ".join(k + "=?" for k in row)} where id=?', [*row.values(), i])
                            for f in F: insert(c, 'files', fit('files', {**{k: v for k, v in f.items() if k != 'id'}, 'paper': i}))
                            for e in get('select * from evidence where paper=?', old): insert(c, 'evidence', fit('evidence', dict(e, paper=i)))
                            for e in get('select * from events where paper=? order by id', old): insert(c, 'events', fit('events', {**{k: v for k, v in e.items() if k != 'id'}, 'paper': i}))
                            for g in G: insert(c, 'findings', fit('findings', {**{k: v for k, v in g.items() if k != 'id'}, 'paper': i, 'mine': '', 'note': ''})); out['findings'] += not g['withdrawn']          # whether a finding is right is for the user of this window to say
                            insert(c, 'events', dict(paper=i, at=time.time(), kind='note', text='这篇是在另一台机器上查的，结果合并到了这里。' + ('' if F or lost else '原始文件没有带过来，要接着查时会重新下载、重新比对。'), data='{}'))
                        c.commit(); kept = True
                    except BaseException: c.rollback(); raise
                    store.REV[0] += 1
                Q.wake.set(); return out
    finally:
        if not kept:
            for f in made:
                try: os.remove(f)
                except OSError: pass
        shutil.rmtree(t, ignore_errors=True)
