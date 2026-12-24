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
  rawcheck list [--json]              papers and where they stand
  rawcheck show <paper> [--json]      findings and summary of one paper
  rawcheck open [paper]               look at it in the RawCheck window: findings, charts, pages. Once is enough, it updates itself
  rawcheck export <paper ...> [--pdf] [--xlsx] [--open]   a web page with findings and charts, to keep or pass on
  rawcheck post <paper> [--from pages.json] [--no-authors]   pictures and text for a post, only from findings the user has confirmed. --draft shows what goes in
  rawcheck config [name] [value]      settings, shared with the window: list them, or change one. "default" resets a model or an effort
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
    q = urllib.request.Request(r['url'] + path, json.dumps(body).encode() if body is not None else None, {'X-Desk': r['token'], 'content-type': 'application/json'})
    try: return json.loads(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(q, timeout=wait).read())
    except urllib.error.HTTPError as e:
        try: t = json.loads(e.read()).get('error')
        except ValueError: t = ''
        raise Bad(t or f'RawCheck answered with error {e.code}')
def alive():
    try: r = json.load(open(os.path.join(data(), '正在运行.json'), encoding='utf-8')); return r, ask(r, '/api/state', wait=5)
    except (OSError, ValueError, Bad): return None, None
def engine(start=True):
    r, s = alive()
    if r and order(s.get('version')) < (0, 8, 0): raise Bad(f'RawCheck {s.get("version")} is open and too old for the command line. Close it, or update it: https://github.com/PaperChecker805/RawCheck/releases')
    if r or not start: return r
    d = data(); os.makedirs(d, exist_ok=True); say('Starting RawCheck ...'); me = [sys.executable] if getattr(sys, 'frozen', False) else [sys.executable, '-m', 'rawcheck']; env = {k: v for k, v in os.environ.items() if not re.match('_PYI_|_MEIPASS', k)}; env.update(WB_DATA=d, WB_CLI='1', PYTHONUTF8='1')
    for f in (0x01000000, 0):                                                           # out of the caller's job if Windows allows it: an AI's shell ends everything it started
        try: p = subprocess.Popen(me + ['serve'], env=env, cwd=HOME, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, creationflags=0x08000000 | 0x00000200 | f); break
        except OSError:
            if not f: raise
    for _ in range(240):
        time.sleep(.5); r, s = alive()
        if r: return r
        if p.poll() is not None: break
    raise Bad(f'RawCheck did not start. Its data folder is {d}')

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
SETTINGS = dict(engine='who checks: claude, codex or api', claude_model='a full name, or sonnet, opus, haiku, fable', claude_effort='low, medium, high, xhigh or max', codex_model='', codex_effort='', checks='basic checks that are on, separated by commas', parallel='papers whose numbers are compared at the same time, 1 to 8', parallel_ai='papers that the AI checks at the same time, 1 to 12', limit='largest file to download, in MB, 10 to 5000', minutes='longest time for the basic checks of one paper, 0 for no limit', repos='also look in data repositories: on or off', browser='use Edge for papers behind a subscription: on or off', autoreport='report when a list is done: on or off', auto_letters='draft letters by itself: on or off', news_on='tell about new versions: on or off', lang='auto, zh or en')
def config(A):
    P, O = options(A, ('json',)); r = engine(); s = ask(r, '/api/settings'); s['lang'] = s['lang_set']; C = s['offered']['codex']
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
    if c in ('check', 'list', 'show', 'tools', 'export', 'post', 'config'): return dict(config=config, check=check, list=listing, show=show, tools=tools, export=export, post=post)[c](A[1:])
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
