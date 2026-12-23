"""Where everything is kept. Folder names are English in both languages; folders made by earlier versions are taken over."""
import json, os, re, sys, time

ROOT = 'RawCheckData'
OLD = ['PaperDeskData', '工作台数据', '论文核查工作台数据', 'Paper Desk data']
NAMES = {'材料': 'Files', '单篇': 'Single papers', '临时': 'Temp', '输出': 'Output', '举报材料': 'Letters', '附件': 'Attachments', '配图': 'Figures', '复现脚本': 'Scripts to reproduce', '随机数表': 'Random number tables', '疑点清单': 'Problem list', '发帖图': 'Post pictures'}


def D(s):
    """English name of one of our folders: 材料 -> Files, 批次3 -> List 3."""
    m = re.fullmatch(r'批次(\d+)', s); return f'List {m[1]}' if m else NAMES.get(s, s)


def plain(s, k=40):
    """A folder name made from a title or a recipient: letters and digits only."""
    return re.sub(r'[^A-Za-z0-9.-]+', '_', s or '')[:k].strip('_.-')


def places(home):
    """(folders to use, folders of earlier versions), best first"""
    e = os.environ.get('WB_DATA'); docs = os.path.join(os.path.expanduser('~'), 'Documents')
    return ([e] if e else []) + [os.path.join(home, ROOT), os.path.join(docs, ROOT)], [os.path.join(b, n) for b in (home, docs) for n in OLD] if not e else []


def used(d): return os.path.isfile(os.path.join(d, '工作台.db'))


def choose(home):
    """The data folder. One made by an earlier version is renamed; if Windows does not allow that right now, it is used as it is and renamed next time."""
    new, old = places(home)
    if not any(used(d) for d in new):
        for o in sorted((o for o in old if used(o)), key=lambda o: -os.path.getmtime(os.path.join(o, '工作台.db'))):
            n = os.path.join(os.path.dirname(o), ROOT)
            for _ in range(8):                                                          # an older copy that was just closed may still hold its files for a moment
                try:
                    if os.path.isdir(n) and not os.listdir(n): os.rmdir(n)
                    if os.path.exists(n): break
                    os.rename(o, n); return n
                except OSError: time.sleep(.5)
            return o
        if not os.environ.get('WB_DATA') and (d := shared()): return d                    # a new version opened from another folder, such as Downloads, goes on with the same papers
    for d in sorted(new, key=lambda d: not used(d)):
        try: os.makedirs(d, exist_ok=True); p = os.path.join(d, '.w'); open(p, 'w').close(); os.remove(p); return d
        except OSError: pass
    sys.exit('没有可以写数据的位置')


def merge(a, b):
    """Move a to b. What is already in b stays; only what is missing there is moved."""
    if not os.path.exists(b): os.makedirs(os.path.dirname(b), exist_ok=True); os.rename(a, b); return
    if not (os.path.isdir(a) and os.path.isdir(b)): return
    for f in os.listdir(a): merge(os.path.join(a, f), os.path.join(b, f))
    if not os.listdir(a): os.rmdir(a)


def tidy(d, store, letter):
    """After the data base is open: give old folders their English names and correct the places written down in the data base. Safe to run every time."""
    def step(a, b):
        try: os.path.isdir(a) and a != b and merge(a, b)
        except OSError: pass
    for z in ('材料', '临时', '输出', '举报材料', '随机数表'): step(os.path.join(d, z), os.path.join(d, D(z)))
    f = os.path.join(d, 'Files')
    for z in os.listdir(f) if os.path.isdir(f) else (): step(os.path.join(f, z), os.path.join(f, D(z)))
    f = os.path.join(d, 'Output')
    for z in os.listdir(f) if os.path.isdir(f) else ():
        if z.startswith('疑点清单_') and os.path.isdir(os.path.join(f, z)): step(os.path.join(f, z, '复现脚本'), os.path.join(f, z, D('复现脚本'))); step(os.path.join(f, z), os.path.join(f, z.replace('疑点清单', D('疑点清单'), 1)))
    f = os.path.join(d, 'Letters')
    if os.path.isdir(f):
        n = lambda s, k=40: re.sub(r'[<>:"/\\|?*\x00-\x1f\s]+', '_', s)[:k].strip('_.')                 # how earlier versions named them
        for r in store.rows('select r.*, p.title from reports r join papers p on p.id=r.paper'):
            a = os.path.join(f, f'{r["paper"]:03d}_{n(r["title"])}'); step(os.path.join(a, n(r['name'], 30)), letter(r)); os.path.isdir(a) and not os.listdir(a) and os.rmdir(a)
            for z in ('附件', '配图'): step(os.path.join(letter(r), z), os.path.join(letter(r), D(z)))

    def found(p):
        """The same file under the present data folder, or None."""
        c = re.split(r'[\\/]+', p)
        for i in range(len(c) - 1, 0, -1):
            if D(c[i]) in ('Files', 'Output'):
                for t in (c[i + 1:], [D(x) for x in c[i + 1:i + 2]] + c[i + 2:]):
                    q = os.path.join(d, D(c[i]), *t)
                    if os.path.exists(q): return q
    for r in store.rows('select rowid as k, path from files'):
        if not os.path.exists(r['path']) and (q := found(r['path'])): store.run('update files set path=? where rowid=?', q, r['k'])
    for r in store.rows("select id, report from batches where report<>''"):
        if not os.path.exists(r['report']) and (q := found(r['report'])): store.run('update batches set report=? where id=?', q, r['id'])


def pointer(): return os.path.join(os.path.expanduser('~'), '.rawcheck', 'data.txt')


def remember(d):
    """Lets the command line find the data folder of the window. Not for a folder that was only set for a test."""
    if os.environ.get('WB_DATA'): return
    try: os.makedirs(os.path.dirname(pointer()), exist_ok=True); open(pointer(), 'w', encoding='utf-8').write(d)
    except OSError: pass


def shared():
    try: d = open(pointer(), encoding='utf-8').read().strip()
    except (OSError, ValueError): return ''
    return d if used(d) else ''


def running(home):
    """What the running copies wrote down about themselves, wherever their data folder is."""
    e = os.environ.get('WB_DATA')
    for d in [e] if e else dict.fromkeys(sum(places(home), []) + [x for x in [shared()] if x]):
        try: yield json.load(open(os.path.join(d, '正在运行.json'), encoding='utf-8'))
        except (OSError, ValueError): pass
