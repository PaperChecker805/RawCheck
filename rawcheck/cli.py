"""rawcheck: RawCheck from the command line, for people and for any AI that can run commands.

Every command goes to a RawCheck that is already open, or to one without a window that is started for it and ends by itself. So papers, evidence and findings are the same ones that the window shows. Only light modules are loaded here: a command has to answer at once."""
import json, multiprocessing, os, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
from rawcheck import ROOT, folders
from rawcheck.version import VERSION, key as order
HOME = os.path.dirname(sys.executable if getattr(sys, 'frozen', False) else ROOT); OVER = ('basic', 'clean', 'fine', 'yours', 'bad', 'nofile', 'empty', 'fail', 'stop'); LEVEL = {'1': '一级', '2': '二级', '3': '三级', 'level 1': '一级', 'level 2': '二级', 'level 3': '三级'}
VERDICT = {'findings': '有疑点', 'nothing found': '没有发现问题', 'not enough data': '数据不够，查不了'}
HELP = f'''RawCheck {VERSION}: check whether the data in a paper adds up.

  rawcheck check <files or folder>    add a paper, run the basic checks, print what they found
      --title "..."   --doi 10....   --no-wait   --json
  rawcheck batch <list file or DOIs>  check a whole list: finds the files and compares the numbers, in the same queue as the window
      --name "..."   --mode base|sift|all   --sift strong|medium   --again   --wait
      base: numbers only (default). sift: papers with something unusual go to the AI as well. all: every paper does
  rawcheck wait [batch] [--minutes N] wait until a list is done and say how far it is. Ends with code 2 when the time is up first
  rawcheck batches [--json]           the lists and how far they are
  rawcheck pack <file.zip> [--batch N] [--files odd|all|none]    checked papers in one file, for a RawCheck on another computer
  rawcheck free [batch] [--yes]       delete the downloaded files of papers with nothing odd, results stay. Without --yes it only says how much
  rawcheck merge <file.zip> [--dry] [--replace]                  bring such a file in. Nothing that is known here is overwritten
  rawcheck list [--json]              papers and where they stand
  rawcheck show <paper> [--json]      findings and summary of one paper
  rawcheck open [paper]               look at it in the RawCheck window: findings, charts, pages. Once is enough, it updates itself
  rawcheck export <paper ...> [--pdf] [--xlsx] [--open]   a web page with findings and charts, to keep or pass on
  rawcheck post <paper> [--from pages.json] [--no-authors]   pictures and text for a post, only from findings the user has confirmed. --draft shows what goes in
  rawcheck config [name] [value]      settings, shared with the window: list them, or change one. "default" resets a model or an effort
  rawcheck gpu [install|remove]       use an NVIDIA card for the random numbers: how it stands, fetch the component (713 MB), delete it
  rawcheck config --save <file> | --from <file>    write down, or take over, the settings that decide what is found
  rawcheck guide                      how to investigate a paper: read this first if you are an AI
  rawcheck tools [name]               the investigator's tools and their options
  rawcheck <tool> <paper> ...         use one, for example:
      rawcheck overview 3
      rawcheck read_table 3 S2 --rows 1:40 --columns A:F
      rawcheck compare 3 "S2!B" "S5!C"
      rawcheck record_finding 3 --from finding.json
  rawcheck stop                       end the RawCheck that runs without a window
  rawcheck version

Options of a tool can also come from a JSON file (--from file.json) or from standard input (--from -).
The basic checks only compare numbers. Read the paper before you conclude anything.'''
STATUS = dict(yours='findings wait for your review', bad='confirmed by the user', fine='investigated, nothing left', basic='basic checks only', clean='basic checks only, nothing odd', nofile='no files found', empty='no files', fail='failed', stop='stopped', wait='in the queue', seek='looking for files', find='downloading', read='being checked', check='being checked', work='with the AI', ask='with the AI')
class Bad(Exception): pass
def say(*a): print(*a, file=sys.stderr, flush=True)

# ---------------------------------------------------------------- the RawCheck behind it
def data():
    """The data folder of the window if there is one, so that both show the same papers."""
    return os.path.normpath(os.environ.get('WB_DATA') or folders.shared() or os.path.join(os.path.expanduser('~'), 'Documents', folders.ROOT))
def ask(r, path, body=None, wait=3600):
    q = urllib.request.Request(r['url'] + path, body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else None, {'X-Desk': r['token'], 'content-type': 'application/json'})
    try: return json.loads(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(q, timeout=wait).read())
    except urllib.error.HTTPError as e:
        try: t = json.loads(e.read()).get('error')
        except ValueError: t = ''
        raise Bad(t or f'RawCheck answered with error {e.code}')
def alive():
    try: r = json.load(open(os.path.join(data(), '正在运行.json'), encoding='utf-8')); return r, ask(r, '/api/state', wait=60)          # one that has ended refuses at once; one that is busy with thousands of papers needs a while
    except (OSError, ValueError, Bad): return None, None
def engine(start=True):
    r, s = alive()
    if r and order(s.get('version')) < (0, 8, 0): raise Bad(f'RawCheck {s.get("version")} is open and too old for the command line. Close it, or update it: https://github.com/PaperChecker805/RawCheck/releases')
    if r or not start: return r
    d = data(); os.makedirs(d, exist_ok=True); say('Starting RawCheck ...'); me = [sys.executable] if getattr(sys, 'frozen', False) else [sys.executable, '-m', 'rawcheck']; env = {k: v for k, v in os.environ.items() if not re.match('_PYI_|_MEIPASS', k)}; env.update(WB_DATA=d, WB_CLI='1', PYTHONUTF8='1')
    if sys.platform != 'win32':
        with open(os.path.join(d, 'serve.log'), 'ab') as log: p = subprocess.Popen(me + ['serve'], env=env, cwd=HOME, stdin=subprocess.DEVNULL, stdout=log, stderr=log, close_fds=True, start_new_session=True)
    for f in (0x01000000, 0) if sys.platform == 'win32' else ():                                                           # out of the caller's job if Windows allows it: an AI's shell ends everything it started
        try: p = subprocess.Popen(me + ['serve'], env=env, cwd=HOME, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, creationflags=0x08000000 | 0x00000200 | f); break
        except OSError:
            if not f: raise
    for _ in range(240):
        time.sleep(.5); r, s = alive()
        if r: return r
        if p.poll() is not None: break
    raise Bad(f'RawCheck did not start. Its data folder is {d}' + ('' if sys.platform == 'win32' else '. See serve.log in there'))

# ---------------------------------------------------------------- arguments
def options(A, known):
    """(positional, {name: value}); known: names that take no value"""
    P, O = [], {}; i = 0
    while i < len(A):
        a = A[i]; i += 1
        if a.startswith('--') and len(a) > 2:
            k, e, v = a[2:].partition('='); k = k.replace('-', '_')
            if e: O[k] = v
            elif k in known: O[k] = True
            elif i < len(A): O[k] = A[i]; i += 1
            else: raise Bad(f'--{k} needs a value')
        else: P.append(a)
    return P, O
def number(x):
    if not re.fullmatch(r'\d+', str(x)): raise Bad(f'"{x}" is not a paper number. See: rawcheck list')
    return int(x)
def arguments(t, P, O):
    """The tool's own parameters, from what was typed"""
    a = {}
    if 'from' in O:
        f = O.pop('from'); b = sys.stdin.buffer.read() if f == '-' else open(f, 'rb').read()
        try: a = json.loads(b.decode('utf-8-sig'))
        except ValueError as e: raise Bad(f'{f} is not valid JSON in UTF-8: {e}')
        if not isinstance(a, dict): raise Bad(f'{f} has to hold one JSON object')
    props = t['input_schema']['properties']; need = [k for k in t['input_schema']['required'] if k not in a and k not in O]
    if len(need) == 1 and props[need[0]]['type'] == 'array' and P: O[need[0]] = P; P = []                       # rawcheck describe_columns 3 "S1!B" "S1!C"
    for k, v in zip(need, P): O[k] = v
    if len(P) > len(need): raise Bad(f'Too many values. See: rawcheck tools {t["name"]}')
    for k, v in O.items():
        if k not in props: raise Bad(f'{t["name"]} has no option --{k}. See: rawcheck tools {t["name"]}')
        y = props[k]['type']
        try: a[k] = int(v) if y == 'integer' else json.loads(v) if y == 'object' else v if y != 'array' or isinstance(v, list) else json.loads(v) if v.lstrip().startswith('[') else [x.strip() for x in v.split(',')]
        except ValueError: raise Bad(f'--{k} has to be {"a whole number" if y == "integer" else "JSON"}, not {v!r}')
    if 'level' in a: a['level'] = LEVEL.get(str(a['level']).lower(), a['level'])
    if 'verdict' in a: a['verdict'] = VERDICT.get(str(a['verdict']).lower(), a['verdict'])
    miss = [k for k in t['input_schema']['required'] if k not in a]
    if miss: raise Bad(f'{t["name"]} also needs {", ".join(miss)}. See: rawcheck tools {t["name"]}')
    return a

# ---------------------------------------------------------------- commands
def check(A):
    P, O = options(A, ('no_wait', 'json')); files = [x for x in P if os.path.exists(x)]; rest = [x for x in P if x not in files]; web = [x for x in rest if re.search(r'10\.\d{4,9}/|^https?://', x)]
    if set(O) - {'no_wait', 'json', 'title', 'doi'}: raise Bad(f'check has no option --{(set(O) - {"no_wait", "json", "title", "doi"}).pop()}')
    if len(rest) > len(web): raise Bad(f'Not found: {[x for x in rest if x not in web][0]}')
    if not files and not web and not O.get('doi'): raise Bad('Which paper? Give its files or its folder')
    if files and web or len(web) > 1: raise Bad('One paper at a time: its files, or its DOI. Use --doi to name the DOI of the files')
    r = engine()
    if ask(r, '/api/state').get('paused'): raise Bad('The queue is paused in the RawCheck window. Click "Resume queue" there first')
    F = [f for x in files for f in ask(r, '/api/folder', dict(path=os.path.abspath(x)))['files']]
    if files and not F: raise Bad('No PDF, table or archive in there')
    if files: say(f'{len(F)} files: ' + ', '.join(f['name'].split('/')[-1] for f in F[:12]) + (' ...' if len(F) > 12 else ''))
    g = dict(files=F, title=O.get('title') or '', doi=O.get('doi') or ''); (web or not F) and g.update(find=web[0] if web else O['doi']); i = ask(r, '/api/add', dict(papers=[g], mode='base', first=True))['ids'][0]
    if O.get('no_wait'): print(json.dumps(dict(paper=i)) if O.get('json') else f'Paper {i}. See: rawcheck show {i}'); return 0
    last = ''
    while True:
        p = next((p for p in ask(r, '/api/state')['papers'] if p['id'] == i), None)
        if not p: raise Bad('The paper was removed')
        if p['status'] in OVER: break
        n = f'{p["step"] or {"seek": "looking for the files", "find": "downloading", "wait": "in the queue"}.get(p["status"], "checking")}' + (f' {p["progress"] * 100:.0f}%' if p['progress'] else '')
        if n != last: last = n; say(f'  {n}')
        time.sleep(1)
    if p['status'] in ('nofile', 'empty', 'fail', 'stop'): raise Bad(f'Paper {i} was not checked: {p["note"] or p["status"]}')
    if O.get('json'): print(json.dumps(dict(paper=i, title=p['title'], doi=p['doi'], missing=p['lack'].split(), auto=ask(r, f'/api/paper/{i}?auto=1')['auto']), ensure_ascii=False, indent=1)); return 0
    lack = [dict(text='the article itself', data='data tables').get(x) for x in p['lack'].split()]; print(f'Paper {i}: {p["title"]}' + (f'\nMissing: {" and ".join(x for x in lack if x)}' if any(lack) else '') + '\n\n' + tool(r, i, 'auto_check', {}) + f'\n\nThese are numbers only. Next: rawcheck guide, then rawcheck overview {i}'); return 0
DOI = re.compile(r'10\.\d{4,9}/[^\s"<>]+'); SIFT = dict(strong='强', medium='强中'); MODE = dict(base='numbers only', sift='unusual ones go to the AI', all='every paper goes to the AI')
def only_dois(s):
    """A list with nothing but one DOI or address per line, or None. Lines that begin with # are remarks."""
    L = [l.strip() for l in s.splitlines() if l.strip() and not l.lstrip().startswith('#')]; M = [re.fullmatch(r'(?:doi:\s*|https?://\S*?)?(10\.\d{4,9}/[^\s"<>]+)', l, re.I) for l in L]
    return [m[1].rstrip('.,;') for m in M] if L and all(M) else None
def batch(A):
    P, O = options(A, ('wait', 'json', 'again')); bad = set(O) - {'wait', 'json', 'again', 'name', 'mode', 'sift', 'minutes'}
    if bad: raise Bad(f'batch has no option --{bad.pop()}')
    if not P: raise Bad('Which papers? Give a file with one DOI per line, an exported reference list, or DOIs')
    mode = O.get('mode', 'base'); sift = O.get('sift', 'medium')
    if mode not in MODE: raise Bad('--mode is base, sift or all')
    if sift not in SIFT: raise Bad('--sift is strong or medium')
    r = engine(); s = ask(r, '/api/state')
    if s.get('paused'): raise Bad('The queue is paused in the RawCheck window. Click "Resume queue" there first')
    if mode != 'base' and not s.get('engine'): raise Bad('No AI is chosen yet, so only --mode base is possible. See: rawcheck config engine')
    if len(P) == 1 and (P[0] == '-' or os.path.isfile(P[0])):
        b = sys.stdin.buffer.read() if P[0] == '-' else open(P[0], 'rb').read(); n = '' if P[0] == '-' else os.path.basename(P[0])
        try: L = only_dois(b.decode('utf-8-sig'))
        except UnicodeDecodeError: L = None
        items = [dict(doi=d) for d in L] if L else ask(r, '/api/parse?name=' + urllib.parse.quote(n), b)['items']
    else:
        n = ''; L = only_dois('\n'.join(P))
        if not L: raise Bad(f'Not a file and not a DOI: {next((x for x in P if not DOI.search(x)), P[0])}')
        items = [dict(doi=d) for d in L]
    have = {p['doi'].lower() for p in s['papers'] if p['doi']}; new = items if O.get('again') else [x for x in items if not x.get('doi') or x['doi'].lower() not in have]; old = len(items) - len(new)
    if not items: raise Bad('No papers in this list')
    if not new: print(json.dumps(dict(batch=0, papers=0, known=old)) if O.get('json') else f'All {old} papers are here already. --again checks them once more'); return 0
    x = ask(r, '/api/batch', dict(items=new, name=O.get('name') or os.path.splitext(n)[0] or time.strftime('%Y-%m-%d'), mode=mode, sift=SIFT[sift], source=n))
    print(json.dumps(dict(batch=x['id'], papers=x['papers'], known=old)) if O.get('json') else f'Batch {x["id"]}: {x["papers"]} papers, {MODE[mode]}.' + (f' {old} more are here already and were left out.' if old else '') + ('' if O.get('wait') else f' Next: rawcheck wait {x["id"]}'), flush=True)
    return wait([str(x['id']), *(['--minutes', O['minutes']] if O.get('minutes') else [])]) if O.get('wait') else 0
def far(P):
    """How far a list of papers is, in words"""
    n = {}; [n.__setitem__(p['status'], n.get(p['status'], 0) + 1) for p in P]; done = sum(n.get(k, 0) for k in OVER); g = lambda *K: sum(n.get(k, 0) for k in K)
    parts = [(g('yours', 'bad'), 'with findings'), (g('fine'), 'cleared by the AI'), (g('basic'), 'with unusual numbers, not looked at yet'), (g('clean'), 'nothing odd'), (g('nofile', 'empty'), 'no files found'), (g('fail', 'stop'), 'failed or stopped'), (g('seek', 'find'), 'looking for files'), (g('wait', 'read', 'check'), 'waiting or being compared'), (g('work', 'ask'), 'with the AI')]
    return done, f'{done}/{len(P)} done: ' + ', '.join(f'{k} {t}' for k, t in parts if k)
def wait(A):
    P, O = options(A, ()); k = number(P[0]) if P else 0; end = 0
    if set(O) - {'minutes'}: raise Bad('wait only has the option --minutes')
    if O.get('minutes'):
        try: end = time.time() + float(O['minutes']) * 60
        except ValueError: raise Bad('--minutes has to be a number')
    r = engine(); last = ''; lost = 0
    while True:
        try: s = ask(r, '/api/state', wait=120); lost = 0
        except OSError:                                                                 # it was ended from outside; the queue goes on where it stopped
            lost += 1
            if lost > 5: raise Bad('RawCheck ends again and again. Its data folder is ' + data())
            time.sleep(3); r = engine(); continue
        L = [p for p in s['papers'] if not k or p['batch'] == k]
        if not L: raise Bad(f'There is no batch {k}' if k else 'No papers yet')
        done, t = far(L)
        if done == len(L): print(t); return 0
        if s.get('paused'): raise Bad('The queue is paused in the RawCheck window. ' + t)
        if end and time.time() > end: print('Not done yet. ' + t); return 2
        if t != last: last = t; say('  ' + t)
        time.sleep(5)
def batches(A):
    _, O = options(A, ('json',)); s = ask(engine(), '/api/state'); o = []
    for b in s['batches']: L = [p for p in s['papers'] if p['batch'] == b['id']]; d, t = far(L); o.append(dict(id=b['id'], name=b['name'], mode=b['mode'], papers=len(L), done=d, state=t))
    print(json.dumps(o, ensure_ascii=False, indent=1) if O.get('json') else '\n'.join(f'{b["id"]:>4}  {b["name"][:60]}\n      {b["state"]}' for b in o) or 'No lists yet. Start with: rawcheck batch <list file>'); return 0
def pack(A):
    P, O = options(A, ('json',))
    if set(O) - {'json', 'batch', 'files'}: raise Bad('pack has the options --batch and --files')
    if len(P) != 1: raise Bad('Where to? For example: rawcheck pack result.zip')
    x = ask(engine(), '/api/pack', dict(path=os.path.abspath(P[0]), batch=number(O.get('batch', 0)), files=O.get('files', 'odd')), wait=None)
    print(json.dumps(x, ensure_ascii=False) if O.get('json') else f'{x["path"]}\n{x["papers"]} papers, {x["checked"]} of them checked, with {x["files"]} files, {x["size"] / 1e6:.0f} MB.' + (f' {x["left"]} papers are not done and not in it.' if x['left'] else '')); return 0
def free(A):
    P, O = options(A, ('yes',))
    if set(O) - {'yes'}: raise Bad('free only has the option --yes')
    x = ask(engine(), '/api/free', dict(batch=number(P[0]) if P else 0, go='yes' in O)); t = f'{x["papers"]} papers with nothing odd, {x["size"] / 1e6:.0f} MB of downloaded files'; print(f'Deleted: {t}.' if x['done'] else f'{t}. To delete them: rawcheck free {P[0] + " " if P else ""}--yes'); return 0
def merge(A):
    P, O = options(A, ('json', 'dry', 'replace'))
    if set(O) - {'json', 'dry', 'replace'}: raise Bad('merge has the options --dry and --replace')
    if len(P) != 1 or not os.path.isfile(P[0]): raise Bad('Which file? For example: rawcheck merge result.zip --dry')
    x = ask(engine(), '/api/merge', dict(path=os.path.abspath(P[0]), dry='dry' in O, replace='replace' in O), wait=None)
    if O.get('json'): print(json.dumps(x, ensure_ascii=False)); return 0
    print(f'{x["papers"]} papers in the file: {x["new"]} new, {x["fill"]} that were waiting here, {x["redo"]} that replace basic checks, {x["here"]} known here and left as they are.' + ('\nNothing was written (--dry).' if x['dry'] else f'\n{x["findings"]} findings and {x["files"]} files were brought in.' + (f' {x["away"]} papers came without their files; these are fetched when you look into them.' if x['away'] else '') + (f'\nThe data base as it was before: {x["backup"]}' if x['backup'] else '')))
    if x['differ']: print('The other computer worked differently (there / here), so results may differ:\n  ' + '\n  '.join(x['differ']))
    return 0
def news(s):
    n = s.get('news')
    if n: say(f'\nRawCheck {n["version"]} is out, this is {VERSION}. Tell the user. To update, with their agreement: https://paperchecker805.github.io/RawCheck/install.txt')
def tool(r, i, n, a):
    x = ask(r, f'/api/cli/{i}/{n}', a); return x['text'] + (f'\nPicture: {x["image"]}' if x.get('image') else '')
def listing(A):
    _, O = options(A, ('json',)); s = ask(engine(), '/api/state'); P = [{k: p[k] for k in ('id', 'title', 'doi', 'status', 'level', 'findings', 'open')} for p in s['papers']]
    if O.get('json'): print(json.dumps(P, ensure_ascii=False, indent=1))
    else: print('\n'.join(f'{p["id"]:>4}  {p["status"]:<7} {p["level"] or "-":<3} {p["findings"]:>2} findings  {p["title"][:90]}' for p in P) or 'No papers yet. Start with: rawcheck check <files or folder>')
    news(s); return 0
def show(A):
    P, O = options(A, ('json',)); i = number((P or [''])[0]); d = ask(engine(), f'/api/paper/{i}'); p = d['paper']; F = [{k: f[k] for k in ('id', 'title', 'level', 'evidence', 'mine', 'note')} | f['body'] for f in d['findings'] if not f['withdrawn']]
    if O.get('json'): print(json.dumps(dict(paper=i, title=p['title'], doi=p['doi'], status=p['status'], summary=p['summary'], verdict=p['verdict'], findings=F), ensure_ascii=False, indent=1)); return 0
    print(f'Paper {i}: {p["title"]}\n' + (f'{p["doi"]}\n' if p['doi'] else '') + f'Status: {STATUS.get(p["status"], p["status"])}{". " + p["note"] if p["note"] else ""}\n' + ''.join(f'\n[{f["level"]}] {f["title"]}  (finding {f["id"]}, {dict(yes="confirmed by the user", no="ruled out by the user").get(f["mine"], "not reviewed yet")})\n  {f["what"]}\n  {f["where"]}\n  {", ".join(f["evidence"])}\n' for f in F) + (f'\n{p["summary"]}' if p['summary'] else '')); return 0
def export(A):
    P, O = options(A, ('pdf', 'xlsx', 'open')); r = engine(); x = ask(r, '/api/export', dict(ids=[number(p) for p in P or ['']], parts=['html', *(k for k in ('pdf', 'xlsx') if k in O)]))
    print('\n'.join([*(os.path.join(x['path'], f) for f in x['files']), *x['note']])); 'open' in O and ask(r, '/api/open', dict(path=os.path.join(x['path'], next(f for f in x['files'] if f.endswith('.html'))), run=1)); return 0
def post(A):
    P, O = options(A, ('draft', 'no_authors')); i = number((P or [''])[0]); r = engine()
    if O.get('draft'): print(json.dumps(ask(r, f'/api/post/{i}'), ensure_ascii=False, indent=1)); return 0
    L = None
    if O.get('from'): s = sys.stdin.read() if O['from'] == '-' else open(O['from'], encoding='utf-8-sig').read(); L = json.loads(s); L = L.get('pages') if isinstance(L, dict) else L
    x = ask(r, f'/api/post/{i}', dict(pages=L, authors='no_authors' not in O)); print('\n'.join([*(os.path.join(x['path'], f) for f in x['files']), *x['note']])); return 0
SETTINGS = dict(engine='who checks: claude, codex or api', claude_model='a full name, or sonnet, opus, haiku, fable', claude_effort='low, medium, high, xhigh or max', codex_model='', codex_effort='', checks='basic checks that are on, separated by commas', parallel='papers whose numbers are compared at the same time, 1 to 8', parallel_ai='papers that the AI checks at the same time, 1 to 12', limit='largest file to download, in MB, 10 to 5000', minutes='longest time for the basic checks of one paper, 0 for no limit', repos='also look in data repositories: on or off', browser='use Edge for papers behind a subscription: on or off', autoreport='report when a list is done: on or off', auto_letters='draft letters by itself: on or off', gpu='compare on the graphics card when its component is installed: on or off', news_on='tell about new versions: on or off', lang='auto, zh or en')
SAME = ('checks', 'limit', 'minutes', 'repos', 'lang')                                      # what decides which files are found, what is compared and what the files are called
CARDWHY = dict(system='The component is only made for 64-bit Windows', python='The component needs Python 3.12', none='No NVIDIA card was found, or its driver is not installed', old='{} is too old. It takes a GTX 16, an RTX 20 or something newer', memory='{} has less than 4 GB of memory', driver='The driver of {} is too old. Get 580 or later from NVIDIA')
def gpu(A):
    """The component for the graphics card"""
    P, O = options(A, ('json',)); do = P[0].lower() if P else ''
    if do not in ('', 'install', 'remove') or P[1:]: raise Bad('rawcheck gpu, rawcheck gpu install or rawcheck gpu remove')
    r = engine(); c = ask(r, '/api/card')
    if do == 'remove': ask(r, '/api/card', dict(do='remove')); print('Deleted. The processor does the work now, with the same results.'); return 0
    if do == 'install' and not c['job']['busy']:
        if c['cannot']: raise Bad(CARDWHY[c['cannot']].format(c['here']) + '. The processor does the work, with the same results')
        if c['there'] and not c['why']: print('It is installed already.'); return 0
        c = ask(r, '/api/card', dict(do='install'))
    last = -1
    while do and c['job']['busy']:
        n = 'try' if c['job']['step'] == 'try' else c['job']['got'] * 20 // c['size']
        if n != last: last = n; say('  trying the card' if n == 'try' else f'  {c["job"]["got"] / 1e6:.0f} of {c["size"] / 1e6:.0f} MB')
        time.sleep(1); c = ask(r, '/api/card')
    if do and c['job']['error']: raise Bad({'disk': 'Not enough room on the disk, it needs 2 GB', 'stopped': 'Stopped'}.get(c['job']['error']) or f'It could not be installed ({c["job"]["error"]}). The same command goes on where it stopped')
    if O.get('json'): print(json.dumps(c, ensure_ascii=False, indent=1)); return 0
    print((f'{c["here"]}: ' if c['here'] else '') + ('being installed.' if c['job']['busy'] else f'could not be used, so the processor is: {c["why"]}' if c['there'] and c['why'] else ('installed and used for comparing.' if c['on'] else 'installed, but switched off (rawcheck config gpu on).') if c['there'] else CARDWHY[c['cannot']].format(c['here']) + '. The processor does the work, with the same results.' if c['cannot'] else 'can be used. rawcheck gpu install fetches the component from PyPI (713 MB, 1.1 GB once installed).')); return 0
def config(A):
    P, O = options(A, ('json',)); r = engine(); s = ask(r, '/api/settings')
    if O.get('save'): open(O['save'], 'w', encoding='utf-8').write(json.dumps({k: s[k] for k in SAME}, ensure_ascii=False, indent=1)); print(os.path.abspath(O['save'])); return 0
    if O.get('from'):
        try: b = json.loads(open(O['from'], encoding='utf-8-sig').read()); b = {k: b[k] for k in SAME if k in b}
        except (ValueError, TypeError) as e: raise Bad(f'{O["from"]} is not a settings file: {e}')
        if not b: raise Bad(f'{O["from"]} has no settings in it')
        ask(r, '/api/settings', b); s = ask(r, '/api/settings'); print('\n'.join(f'{k} = {json.dumps(s[k], ensure_ascii=False)}' for k in SAME)); return 0
    s['lang'] = s['lang_set']; C = s['offered']['codex']
    show = lambda k: 'on' if s[k] is True else 'off' if s[k] is False else ','.join(s[k]) if isinstance(s[k], list) else str(s[k]) or 'default'
    if O.get('json') and not P[1:]: print(json.dumps({k: s[k] for k in SETTINGS}, ensure_ascii=False, indent=1)); return 0
    if not P:
        about = dict(SETTINGS, claude_model=', '.join(m['id'] for m in s['offered']['claude']), codex_model=', '.join(m['id'] for m in C) or 'a full model name', codex_effort=', '.join(dict.fromkeys(e for m in C for e in m['efforts'])) or 'low, medium or high'); print('\n'.join(f'{k:<14}{show(k):<44}  {about[k]}' for k in SETTINGS) + f'\n\nData folder: {s["data"]}\nAPI keys can only be typed in the window, under Settings.'); return 0
    k = P[0].lower().replace('-', '_')
    if k not in SETTINGS: raise Bad(f'There is no setting "{P[0]}"' + ('. Keys can only be typed in the window' if 'key' in k or k == 'api' else '. See: rawcheck config'))
    if not P[1:]: print(show(k)); return 0
    v = P[1].strip(); low = v.lower()
    if len(P) > 2: raise Bad('One value at a time')
    if isinstance(s[k], bool):
        if low not in ('on', 'off', 'true', 'false', 'yes', 'no'): raise Bad(f'{k} is on or off')
        v = low in ('on', 'true', 'yes')
    elif k.endswith(('_model', '_effort')): v = '' if low == 'default' else v if k.endswith('_model') else low
    elif k == 'engine':
        v = low
        if v not in ('claude', 'codex', 'api'): raise Bad('engine is claude, codex or api')
    elif k == 'lang':
        v = low
        if v not in ('auto', 'zh', 'en'): raise Bad('lang is auto, zh or en')
    elif k in ('parallel', 'parallel_ai', 'limit', 'minutes'):
        a, b = dict(parallel=(1, 8), parallel_ai=(1, 12), limit=(10, 5000), minutes=(0, 6000))[k]
        if not v.isdigit() or not a <= int(v) <= b: raise Bad(f'{k} is a number from {a} to {b}')
    elif k == 'checks':
        v = [x.strip() for x in low.split(',') if x.strip()]; bad = [x for x in v if x not in ('rng', 'extra', 'copy', 'scale', 'rep', 'typed', 'curve', 'table')]
        if bad: raise Bad(f'There is no check "{bad[0]}"')
    ask(r, '/api/settings', {k: v}); s = ask(r, '/api/settings'); s['lang'] = s['lang_set']; print(f'{k} = {show(k)}'); return 0
def tools(A):
    T = ask(engine(), '/api/cli/tools')['tools']
    for t in T:
        if A and t['name'] != A[0].replace('-', '_'): continue
        s = t['input_schema']; print(f'{t["name"]} <paper> ' + ' '.join(f'<{k}>' for k in s['required']) + f'\n  {t["description"]}'); A and print('\n'.join(f'  --{k} ({v["type"]}{"" if k in s["required"] else ", optional"}): {v["description"]}' + (f' [{" | ".join(v["enum"])}]' if v.get('enum') else '') for k, v in s['properties'].items()))
    return 0
def main():
    A = sys.argv[1:]; [s.reconfigure(encoding='utf-8', errors='replace') for s in (sys.stdout, sys.stderr) if s and not s.isatty()]                 # programs that read this expect UTF-8
    c = (A or ['help'])[0].lower().replace('-', '_')
    if c == 'serve': from rawcheck import app; return app.main()
    if c in ('help', '__help', '_h', '/?'): print(HELP); return 0
    if c in ('version', '__version'): print(VERSION); return 0
    if c == 'stop':
        r = engine(False); print('RawCheck is not running.' if not r else 'Stopped.' if ask(r, '/api/cli/stop', {})['ok'] else 'The RawCheck window is open. Close it there.'); return 0
    if c == 'guide': r = engine(); print(ask(r, '/api/cli/guide')['text']); news(ask(r, '/api/state')); return 0
    if c == 'open': r = engine(); print('The window was open already and shows it now.' if ask(r, '/api/cli/open', dict(paper=number(A[1]) if A[1:] else 0))['there'] else 'Opened. The window follows by itself what is done from here.'); return 0
    if c in ('check', 'list', 'show', 'tools', 'export', 'post', 'config', 'batch', 'wait', 'batches', 'pack', 'free', 'merge', 'gpu'): return dict(gpu=gpu, free=free, batch=batch, wait=wait, batches=batches, pack=pack, merge=merge, config=config, check=check, list=listing, show=show, tools=tools, export=export, post=post)[c](A[1:])
    r = engine(); t = next((t for t in ask(r, '/api/cli/tools')['tools'] if t['name'] == c), None)
    if not t: raise Bad(f'There is no command "{A[0]}". See: rawcheck help')
    if A[1:2] in (['--help'], ['-h']) or not A[1:]: return tools([c])
    P, O = options(A[1:], ()); i = number(P[0] if P else O.pop('paper', '')); print(tool(r, i, c, arguments(t, P[1:], O))); return 0
def run():
    try: sys.exit(main())
    except Bad as e: say(f'rawcheck: {e}'); sys.exit(1)
    except KeyboardInterrupt: sys.exit(130)
    except (OSError, ValueError) as e: say(f'rawcheck: {type(e).__name__}: {e}'); sys.exit(1)
if __name__ == '__main__': multiprocessing.freeze_support(); run()
