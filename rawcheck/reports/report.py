"""Raising a concern: who should get it, a draft for each of them, the attachments, and a ledger. Nothing is sent from here: the user sends."""
import email.message, email.policy, hashlib, html, json, mimetypes, os, re, shutil, subprocess, sys, threading, time, urllib.parse, uuid
from concurrent import futures
import lang
from rawcheck import store
from rawcheck.ai import runner
from rawcheck.papers import refs, kinds
from rawcheck.reports import book, translate
from rawcheck import folders
from rawcheck.folders import D
DAY = 86400; WAIT = dict(fund=30, journal=30, pubpeer=14, org=21, nsfc=21, most=21, other=30)      # days; Chinese rules give 15 working days to decide on acceptance
def contacts(): return book.load()[0]
norm = lambda s: re.sub(r'[^a-z0-9一-鿿]+', ' ', (s or '').lower().replace('&', ' and ')).strip()
STOP = re.compile(r'(author contributions?|competing (financial )?interests?|conflicts? of interests?|data (and \w+ )?availability)\s*:|\n\s*(\d{1,4}\s+)?(author contributions?|competing (financial )?interests?|conflicts? of interests?|additional information|(data|code)( and \w+)* availability|references|ethics|作者贡献|参考文献|利益冲突|doi\b)', re.I)
def thanks(t):
    """The part of a paper that says who paid for it."""
    t = t.replace('\ufffe', '').replace('\r', ''); H = [m for m in re.finditer(r'(?im)^[ \t]*(?:\d{1,4}[ \t]+)?(?:(?:acknowledge?ments?|funding(?: sources?| statement| information)?|financial support)\b|致\s*谢|基金项目|资助信息)[ \t]*[:.：]?|\bfunding\s*:', t)]
    for m in reversed(H):
        x = t[m.start():m.start() + 3500]; e = STOP.search(x, 12); x = x[:e.start()] if e else x[:1600]
        if re.search(r'support|fund|grant|资助|基金|项目', x[12:], re.I) and len(x) > 60: return re.sub(r'\s+', ' ', re.sub(r'-\n', '', x)).strip()[:1800]
    m = re.search(r'(?:this (?:work|research|study|project|paper)|the authors?|we) (?:\w+ ){0,3}(?:supported|funded|acknowledge)[\s\S]{30,900}', t, re.I); return re.sub(r'\s+', ' ', re.sub(r'-\n', '', m[0])).strip()[:800] if m else ''
def paid(pid):
    """Text of the acknowledgements, read once from the article PDF."""
    p = store.paper(pid); m = json.loads(p['meta'] or '{}')
    if 'thanks' in m: return m['thanks']
    x = ''; F = [f for f in store.rows("select path, name from files where paper=? and lower(name) like '%.pdf' order by name not like '%正文%' and name<>'Article.pdf', size desc", pid) if not kinds.SI.search(f['name'])]
    for f in F[:3]:
        try: x = thanks(refs.pdf(open(f['path'], 'rb').read()))
        except Exception: continue
        if x: break
    if F: m = json.loads(store.paper(pid)['meta'] or '{}'); m['thanks'] = x; store.put(pid, meta=json.dumps(m, ensure_ascii=False))
    return x
NSFC = r'(?<![A-Z\d])(?:[A-Z]\d{7}|[A-Z]\d{2}[A-Z]\d{4}|\d{8})(?!\d)'; MOST = r'(?<!\d)20\d\d(?:YF|ZD|AAA)[A-Z]?\d{4,9}'
def funds_of(p, m):
    """Funding agencies, from the databases and from the paper's own acknowledgements"""
    F = [(f['name'], n) for f in m.get('funds') or [] for n in re.split(r'[,;，；\s]+', f['no'] or '')]; x = m.get('thanks') or ''; a = re.search(r'natural science foundation of china|\bNSFC\b|国家自然科学基金', x, re.I); b = re.search(r'national key (?:r\s*&|research)|国家重点研发', x, re.I)
    nsfc = {n.upper() for g, n in F if re.fullmatch(NSFC, n, re.I) and 'natural science foundation of china' in g.lower()} | (set(re.findall(NSFC, x)) if a else set()); most = {n.upper() for _, n in F if re.fullmatch(MOST, n, re.I)} | set(re.findall(MOST, x))      # databases sometimes file one agency's number under another
    return sorted(nsfc), sorted(most), bool(nsfc or a) or any('national natural science foundation of china' in g.lower() for g, _ in F), bool(most or b) or any(re.search(r'national key (r|research)|ministry of science and technology of (the )?(people|china)', g, re.I) for g, _ in F)
SAME = re.compile('national natural science foundation of china|national key (r|research)|laborator')         # the first two are handled by funds_of
def backer(name, C):
    """Directory entry of a funding agency: the exact name first, then the longest one it contains. "Swiss National Science Foundation" also contains the American name."""
    n = norm(name); L = [(norm(e), c) for c in C if c.get('kind') == '基金' or c['id'] in ('moe', 'cas') for e in [*c.get('english', []), c['name']]]
    return next((c for e, c in L if e == n), None) or max(((len(e), -i, c) for i, (e, c) in enumerate(L) if len(e) > 16 and e in n), default=(0, 0, None), key=lambda t: t[:2])[2]
def money(pid):
    """Everyone who funded the paper, with the channel to use if one is known."""
    x = paid(pid); p = store.paper(pid); m = json.loads(p['meta'] or '{}'); C = [c for c in contacts() if c.get('kind') == '基金' or c['id'] in ('moe', 'cas')]; n1, n2, f1, f2 = funds_of(p, m); R = []; seen = set()
    def add(c, name, nos): k = c['id'] if c else norm(name); k in seen or (seen.add(k), R.append(dict(name=c['name'] if c else name, paper=name, nos=nos[:8], contact=c, kind=c['id'] if c and c['id'] in ('nsfc', 'most') else 'fund')))
    g = lambda i: next((c for c in C if c['id'] == i), None)
    if f1: add(g('nsfc'), 'National Natural Science Foundation of China', n1)
    if f2: add(g('most'), 'National Key R&D Program of China', n2)
    G = {}; [G.setdefault(f['name'], []).extend(n for n in re.split(r'[,;，；]\s*', f['no'] or '') if n) for f in m.get('funds') or []]
    for name, nos in G.items():
        n = norm(name)
        if SAME.search(n): continue
        add(backer(name, C), name, nos)
    for c in [c for c in C if c.get('kind') == '基金']:                                   # named in the paper but missing from the databases
        if c['id'] not in seen and any(len(e) > 14 and f' {norm(e)} ' in f' {norm(x)} ' for e in c.get('english', [])): add(c, next(e for e in c['english'] if len(e) > 14 and f' {norm(e)} ' in f' {norm(x)} '), [])
    own = {norm(o['name']) for o in m.get('orgs') or []}; R = [q for q in R if q['contact'] or norm(q['name']) not in own]; return sorted(R, key=lambda q: (q['kind'] == 'fund', not q['contact'])), x
def fit(c, d, J):
    """How well a directory entry matches a journal: exact name, then DOI prefix, then the publisher's family of names."""
    s = 0; wide = c.get('kind') == '出版社' or '系列' in c['name'] or 'series' in c['name']
    for x in c.get('match', []):
        n = norm(x); fam = x.endswith('*')                                               # "Nature *": every journal whose name starts like this
        if x.startswith('10.'): s = max(s, 50 + len(x) if d.startswith(x.lower()) else 0)
        elif n and J: s = max(s, 200 if J == n and not fam else 150 if len(n) > 12 and J.endswith(' ' + n) or x[-1] in ':-' and f' {n} ' in f' {J} ' else 60 + len(n) if (wide or fam) and J.startswith(n + ' ') else 0)
    return s
CAS = ' chinese academy of sciences'
def school(name, C, land=''):
    """Directory entry of a university or institute, from its English name. A letter to the wrong university is worse than none, so a longer name that merely contains a known one ("Chinese University of Hong Kong", "Nanjing University of Science and Technology") is not a match."""
    the = lambda x: re.sub('^the ', '', norm(x)); L = [(the(e), c, the(e.split(',')[0])) for c in C if c.get('kind') == '学校' and (not land or land == 'SG' if '新加坡' in c['name'] else land in ('', 'CN', 'HK', 'MO')) for e in [*c.get('english', []), c['name']]]; n = the(name)
    for x in dict.fromkeys([n, *map(the, re.split(r'[,;，；()（）]', name))]):                # "Peking University, Shenzhen Graduate School"
        c = next((c for e, c, _ in L if e == x), None)
        if c and x: return c
    I = {c['id']: c for e, c, a in L if land == 'CN' and n in (a, re.sub(' (of the|of)$', '', e.removesuffix(CAS)))}      # "Institute of Automation", "Northeastern University": the databases leave out the academy or the city
    if len(I) == 1: return next(iter(I.values()))
    return max(((len(e), -k, c) for k, (e, c, _) in enumerate(L) if len(e) > 14 and n.startswith(e + ' ') and n[len(e) + 1:].split()[0] not in ('of', 'and', 'at', 'for', 'in')), default=(0, 0, None), key=lambda t: t[:2])[2]      # "Peking University First Hospital"
def people(m):
    """Authors with their institutions; Chinese names where the directory knows them."""
    C = contacts(); K = {}; G = {o['name']: o.get('country') or '' for o in m.get('orgs') or []}; zh = lambda o: K.setdefault(o, (school(o, C, G.get(o, '')) or {}).get('name') or ('中国科学院' if o == 'Chinese Academy of Sciences' else '')); P = [dict(p, orgs=[dict(en=o, zh=zh(o)) for o in p['orgs']]) for p in m.get('people') or []]; O = {}
    for p in P:
        for o in p['orgs']: q = O.setdefault(o['en'], dict(o, first=False, lead=False, n=0)); q['first'] |= p['first']; q['lead'] |= p['lead']; q['n'] += 1
    return P, sorted(O.values(), key=lambda q: (not q['lead'], not q['first'], -q['n']))
def targets(pid):
    """Suggested recipients in the order they are usually approached."""
    p = store.paper(pid); m = json.loads(p['meta'] or '{}'); C = contacts(); d = p['doi'].lower(); J = norm(p['journal'] or m.get('journal')); out = []
    def add(kind, c, why, name=''): out.append(dict(id=f"{kind}:{c['id'] if c else norm(name)[:60]}", kind=kind, name=c['name'] if c else name, contact=c or {}, why=why))
    best = []
    for c in C:
        if c.get('kind') in ('期刊', '出版社'): k = fit(c, d, J); k and best.append((k, bool(c.get('email')), c))
    for q in money(pid)[0]:                                                               # whoever paid comes first
        if q['contact'] or q['kind'] != 'fund': add(q['kind'], q['contact'], '论文标注了它的资助' + (f'：{"、".join(q["nos"][:5])}' if q['nos'] else ''), q['name'])
    O = [o for o in m.get('orgs') or [] if o.get('type') in ('education', 'facility', 'government', 'healthcare', 'nonprofit', '')]; lead = [o for o in O if o['lead']] or O[:1]
    for o in (lead + [o for o in O if o not in lead])[:4]:
        c = school(o['name'], C, o.get('country') or '')
        if o['name'] == 'Chinese Academy of Sciences' and len(O) > 1: c = next((c for c in C if c['id'] in ('cas', 'CAS')), None)
        add('org', c, ('通讯单位' if o['lead'] else '第一作者单位' if o['first'] else '合作单位') + ('' if c else '，没有内置联系方式，要到学校官网找“学术不端 举报”'), o['name'])
    if best:
        c = max(best, key=lambda t: t[:2])[2]; add('journal', c, f'论文发在 {p["journal"] or m.get("journal") or "这家期刊"}')
        g = None if c.get('email') else max((t for t in best if t[1]), key=lambda t: t[0], default=None)
        if g: add('other', g[2], '这家期刊没有公开的编辑部邮箱，可以发给出版社')
    else: add('journal', None, '没有内置这家期刊的联系方式，要到期刊官网找', p['journal'] or m.get('journal') or '期刊编辑部')
    pp = next((c for c in C if c['id'] == 'pubpeer'), dict(id='pubpeer', name='PubPeer', url='https://pubpeer.com/')); pp = dict(pp, url='https://pubpeer.com/search?q=' + urllib.parse.quote(p['doi'])) if p['doi'] else pp; add('pubpeer', pp, '公开评论，作者和读者都能看到')
    return out

RULES = '''你替一位读者起草一封反映论文数据问题的信。只能使用下面“材料”里给出的事实，不能补充、推测或夸大。
共同要求：
- 对事不对人：写“这组数据……”，不写某位作者做了什么，不猜动机，不评价作者人品。
- 每个事实写清文件、工作表、单元格或页码，让对方打开就能核对。
- 引用论文原文要照抄材料里的引文，不要自己编。材料里写“没找到”的，就说没有找到。
- 材料里的“其他解释”要如实提一句，说明为什么认为站不住，或者还有什么不能确定。
- “代号”表里的 P1、S28 是工作台内部用的，信里不能出现，要换成文件名和工作表名（正文写成“论文正文”或 the main article，补充材料写成文件名）。证据编号 E1 可以写，附件里有同样的编号。
- 不写读者是谁、怎么发现的，不留姓名，落款见各自要求。
- 不用“造假、舞弊、学术不端、fraud、fabricated、misconduct”这类定性的词。可以写“这组数据与随机数序列逐点吻合，不可能来自真实测量”这样的事实判断，但只有一级、并且证据是随机数或整段复制时才能这样写。
- 整封信只用一种语言。用英文写时，除了论文自己的文件名、工作表名和列名，不能出现任何中文字和中文标点：材料是中文的，就译成英文；图注写成 caption，“第 60 页”写成 page 60。英文信里如果要引中文列名，加引号，后面用括号写英文意思。
- 从 PDF 的图里读出的曲线没有工作表，不要写成 worksheet 或“工作表”，写成“哪个文件、第几页、哪张图、第几条曲线”；曲线编号是我们从图里数出来的，第一次提到时说明一句。
- 引文只能是论文的原话，用论文原来的语言。材料里用中文转述的，不要译成英文再加引号。
- 材料里的“一级、二级、三级”是工作台内部的分级，信里不写。
- 语言直接、简短，不客套。用普通文本，不要 Markdown 标题和表格，条目用数字编号。
只输出一个 JSON 对象：{"subject": "标题", "body": "正文"}，不要输出别的。'''
FORM = dict(
 journal='收件人：期刊编辑部。用英文写。标题以 “Data integrity concern” 开头，带上论文标题或 DOI。结构：一句话说明自己是读者、哪篇论文、希望编辑部调查；Findings（逐条，含位置和可复现的公式或数字）；What the paper states（引文）；Effect on the conclusions（只写材料里写到的影响）；Request（请作者提供哪些原始记录并解释数据如何产生）。只有存在一级问题时，才可以在 Request 里加一句：如果作者不能用原始记录给出合理解释，请编辑部考虑更正或撤稿。最后列出附件，落款 “A reader”。',
 pubpeer='发在 PubPeer 的公开评论。用英文写。语气中性，只写事实和问题，不要形容词，不要提诚信、动机，也不要要求撤稿。先写哪张图、图注原文，再写观察到的事实和怎么复现（有公式就给几行代码），再写没有找到的说明，最后用问句请作者解释并公开原始记录。需要插图的地方单独一行写 [[insert the original figure here]] 和 [[insert the comparison figure here]]。标题写成一句中性的概括。',
 org='收件人：论文作者单位受理科研诚信问题的部门。单位在中国大陆、港澳台就用中文写，其他用英文。结构：论文信息（标题、DOI、期刊、单位）；反映的问题（逐条，含位置和核对方法）；论文的说法（引文）；对论文结论的影响；请求（核查原始记录、说明数据来源、依规处理）；附件。落款“一位读者”。',
 nsfc='收件人：国家自然科学基金委员会科研诚信部门。用中文写。写明论文标注的项目批准号；只说“论文标注受该项目资助”，不要推断谁是项目负责人。结构：论文信息和标注的资助；反映的问题（逐条）；论文的说法；影响；请求（核查该项目是否将此论文列为成果，调取原始记录，依规处理）；附件。落款“一位读者”。',
 most='收件人：科学技术部科研诚信部门。用中文写。写明论文标注的项目编号；只说“论文标注受该项目资助”，不要推断谁是负责人。结构同上：论文信息和标注的资助；反映的问题；论文的说法；影响；请求；附件。落款“一位读者”。',
 fund='收件人：资助这项研究的基金机构，受理科研诚信问题的部门。机构在中国大陆就用中文写，其他用英文。写明论文标注的项目编号；只说“论文标注受该项目资助”，不要推断谁是负责人。结构：论文信息和标注的资助；反映的问题（逐条，含位置和核对方法）；论文的说法；影响；请求（核查该项目是否把此论文列为成果，调取原始记录，依规处理）；附件。中文落款“一位读者”，英文落款 “A reader”。',
 other='用中文写，结构：论文信息；反映的问题（逐条，含位置和核对方法）；论文的说法；影响；请求；附件。落款“一位读者”。')
def chosen(pid):
    """Confirmed findings that go into a letter. Slips of the pen are left out when there is something serious."""
    F = store.rows("select id, level from findings where paper=? and withdrawn='' and mine='yes' order by instr('一二三', substr(level, 1, 1)), id", pid); return [f['id'] for f in F if f['level'] != '三级'] or [f['id'] for f in F]
def auto(pid, force=False):
    """Once everything about a paper has been checked by the user, have the letters drafted."""
    p = store.paper(pid)
    if p['status'] != 'bad' or kinds.blocked(p) or not store.get('engine', '') or not force and (not store.get('auto_letters', False) or p['level'] != '一级') or store.one('select 1 from reports where paper=?', pid): return 0
    m = json.loads(p['meta'] or '{}'); T = [t for t in targets(pid) if not (m.get('retracted') and t['kind'] in ('journal', 'pubpeer'))]; o = [t for t in T if t['kind'] == 'org'][:1]; write(pid, [t['id'] for t in T if t['kind'] not in ('org', 'fund', 'other') or t in o]); return 1
def material(pid, t, en=False):
    """en: the letter will be in English, so the program's own sentences are given in English."""
    p = store.paper(pid); m = json.loads(p['meta'] or '{}'); F = [store.one('select * from findings where id=?', i) for i in chosen(pid)]; n1, n2, *_ = funds_of(p, m); L = [f'论文：{p["title"]}', f'DOI：{p["doi"] or "没有"}', f'期刊：{p["journal"] or m.get("journal") or "未知"}（{p["year"] or m.get("year") or ""}）', f'作者单位：{"；".join(o["name"] for o in (m.get("orgs") or [])[:6]) or "未知"}', f'收件人：{t["name"]}（{t["why"]}）']
    if t['kind'] == 'fund': q = next((q for q in money(pid)[0] if q['contact'] and q['contact']['id'] == t['id'].split(':', 1)[-1]), None); L.append(f'论文标注的资助：{q["paper"]} {"、".join(q["nos"]) or "（没有找到编号，请写成【请从致谢里补上编号】）"}' if q else '')
    if t['kind'] == 'nsfc': L.append(f'论文标注的国家自然科学基金项目：{"、".join(n1) or "数据库里没有编号，请写成【请从致谢里补上批准号】"}')
    if t['kind'] == 'most': L.append(f'论文标注的国家重点研发计划项目：{"、".join(n2) or "数据库里没有编号，请写成【请从致谢里补上项目编号】"}')
    if m.get('corrected'): L.append('数据库显示这篇论文已有更正，更正内容没有核对，请在信里写成【请先核对更正内容】。')
    for i, f in enumerate(F, 1):
        b = json.loads(f['body']); L.append(f'\n问题 {i}（{f["level"]}）：{f["title"]}\n异常：{b["what"]}\n位置：{b["where"]}\n论文怎么说：{b["paper_says"] or "没找到"}\n其他解释：{b["other_explanation"]}\n影响：{b["affects"] or "没有写"}\n要作者提供：{b["ask_author"] or "原始记录"}' + (f'\n读者备注：{f["note"]}' if f['note'] else ''))
        for e in json.loads(f['evidence'])[:6]: r = store.one('select kind, text, data from evidence where paper=? and id=?', pid, e); r and not json.loads(r['data']).get('origin') and L.append(f'证据 {e}：{((lang.whole(lang.evidence(r, False)["text"]) if en else None) or r["text"])[:700]}')          # notes of our own list stay here
    K = store.codes(p, '\n'.join(L), en); K and L.append('\n代号：' + '；'.join(f'{a} = {b}' for a, b in K))
    L.append('\n附件：证据说明（PDF，含对照图）、复现脚本（文本文件）、相关的原始数据文件。'); return '\n'.join(L), [f['id'] for f in F]
MARK = {'[[插入原图]]': '[[insert the original figure here]]', '[[插入对照图]]': '[[insert the comparison figure here]]'}
def tidied(pid, subject, body, ids):
    """An English letter without Chinese in it. Returns (subject, body, how many lines were put into English)"""
    for a, b in MARK.items(): body = body.replace(a, b)
    p = store.paper(pid); N = translate.own(p, [r['text'] for r in store.rows('select text from evidence where paper=?', pid)]); L = [subject, *body.split('\n')]; bad = [l for l in L if translate.stray(l, N)]
    if bad: H = translate.into([(l, 'said') for l in bad], True, pid, N); L = [H.get(l, l) for l in L]
    return L[0], '\n'.join(L[1:]), len(bad)
def signed(body, kind):
    """The user's own signature is put in here, on this computer; it is never sent to the AI."""
    n = (store.get('sign', '') or '').strip(); return body if not n or kind == 'pubpeer' else re.sub(r'(一位读者|A reader)\W*$', lambda m: n, body)
def foreign(kind): return kind in ('journal', 'pubpeer') or lang.EN[0]
def outside(p, F, en):
    """The findings as they go to other people: without notes of our own list, and without our hand-made drawings, whose words are Chinese, in an English attachment. Returns (papers, how many drawings were left out)"""
    from rawcheck.reports import summary; P = [summary.full(p, F, False)]; n = 0
    for f in P[0]['findings']:
        f['note'] = ''; alone = not f['fig'] and not any(e.get('plots') for e in f['evidence']); L = []
        for e in f['evidence']:
            if e.get('origin'):
                was = e.get('pics') or []; e.update(text='', title='', pics=[c for c in was if summary.pic_file([c]) and (c['name'].startswith('论文里的图') or alone and not en)]); n += en and alone and sum(not c['name'].startswith('论文里的图') for c in was)
                if not e['pics']: continue
            L.append(e)
        f['evidence'] = L
    P[0]['summary'] = ''; return P, n
def ahead(pid, F):
    """Translate what the attachment needs while the letter is being written"""
    p = store.paper(pid); P, _ = outside(p, F, True)
    try: translate.turn(P, True, pid, translate.own(p, [e['text'] for f in P[0]['findings'] for e in f['evidence']]))
    except Exception: pass                                                               # said when the attachments are made
def write(pid, ids):
    T = {t['id']: t for t in targets(pid)}; out = []
    for i in ids:
        t = T.get(i)
        if not t: c = next((c for c in contacts() if c['id'] == i.split(':', 1)[-1]), None); t = dict(id=i, kind='other', name=c['name'], contact=c, why='你选的') if c else None
        if not t: continue
        old = store.one("select id, status from reports where paper=? and target=?", pid, i)
        if old and old['status'] in ('sent', 'answered', 'closed', 'writing'): continue
        r = old['id'] if old else store.run('insert into reports(paper, target, name, kind, contact, at) values(?,?,?,?,?,?)', pid, i, t['name'], t['kind'], json.dumps(t['contact'], ensure_ascii=False), time.time()); store.run("update reports set status='writing', problem='', contact=? where id=?", json.dumps(t['contact'], ensure_ascii=False), r); out.append((r, t))
    def go():
        from rawcheck.reports import summary; F = [store.one('select * from findings where id=?', i) for i in chosen(pid)]
        if any(foreign(t['kind']) for _, t in out): threading.Thread(target=ahead, args=(pid, F), daemon=True).start()
        def one(a):
            r, t = a
            try:
                en = foreign(t['kind']); M, F = material(pid, t, en); j = runner.answer(RULES + '\n\n这一封的要求：' + FORM[t['kind']] + ('\n\n【语言】这封信用英文写，落款 “A reader”，不管上面怎么说。' if lang.EN[0] else ''), M, pid, ('subject', 'body'))
                if translate.in_english(j['body']):
                    try: j['subject'], j['body'], _ = tidied(pid, j['subject'], j['body'], F)
                    except translate.Untranslated: pass                                   # asked for again when the attachments are made
                store.run("update reports set subject=?, body=?, findings=?, status='draft', at=? where id=?", j['subject'].strip(), signed(j['body'].strip(), t['kind']), json.dumps(F), time.time(), r)
            except Exception as e: store.run("update reports set status='fail', problem=?, body=? where id=?", f'没写成：{str(e)[:240]}', getattr(e, 'said', '')[:6000], r)                # what the AI said instead is kept for the user to see
        with futures.ThreadPoolExecutor(3) as ex: list(ex.map(one, out))
    threading.Thread(target=go, daemon=True).start(); return [r for r, _ in out]

def browser():
    """Edge or Chrome, wherever it is installed."""
    L = [os.path.expandvars(e) for e in (r'%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe', r'%ProgramFiles%\Microsoft\Edge\Application\msedge.exe', r'%ProgramFiles%\Google\Chrome\Application\chrome.exe', r'%LocalAppData%\Google\Chrome\Application\chrome.exe')]
    if sys.platform == 'win32':
        import winreg
        for n in ('msedge.exe', 'chrome.exe'):
            for k in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try: L.append(winreg.QueryValue(k, rf'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{n}').strip('"'))
                except OSError: pass
    return next((e for e in L if os.path.isfile(e)), None)
def headless(src, dst, end, *what):
    """Run the installed Edge or Chrome once, unseen. It can stay alive for half a minute after the file is finished, so watch the file instead."""
    b = browser()
    if not b: return False
    u = os.path.join(runner.BASE['data'], D('临时'), 'web' + uuid.uuid4().hex[:8]); os.makedirs(u, exist_ok=True); os.path.exists(dst) and os.remove(dst)
    p = subprocess.Popen([b, '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--disable-background-networking', '--disable-component-update', '--disable-sync', '--disable-features=msEdgeSidebar,Translate', f'--user-data-dir={u}', *what, 'file:///' + urllib.parse.quote(src.replace('\\', '/'), safe='/:')], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=runner.NOWIN); t = time.time(); ok = False
    while time.time() - t < 45 and not ok:
        time.sleep(.15); gone = p.poll() is not None
        try:
            with open(dst, 'rb') as f: f.seek(max(0, os.path.getsize(dst) - 64)); ok = end in f.read()
        except OSError: pass
        if gone and not ok and time.time() - t > 8: break
    if p.poll() is None: subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], capture_output=True, creationflags=runner.NOWIN) if sys.platform == 'win32' else p.kill()
    threading.Timer(4, shutil.rmtree, (u, True)).start(); return ok
def to_pdf(src, dst): return headless(src, dst, b'%%EOF', '--no-pdf-header-footer', f'--print-to-pdf={dst}')
def shot(page, dst):
    """A picture of a page, as high as the page is: taken on a sheet that is certainly high enough, then cut where the page ends."""
    from PIL import Image, ImageChops; h = os.path.join(runner.BASE['data'], D('临时'), f'shot_{uuid.uuid4().hex[:8]}.html'); os.makedirs(os.path.dirname(h), exist_ok=True); open(h, 'w', encoding='utf-8').write(page)
    try:
        for high in (2400, 7000):
            if not headless(h, dst, b'IEND', '--hide-scrollbars', '--force-device-scale-factor=2', f'--window-size=900,{high}', f'--screenshot={dst}'): return False
            with Image.open(dst) as im: im = im.convert('RGB')
            b = ImageChops.difference(im, Image.new('RGB', im.size, im.getpixel((0, 0)))).getbbox()
            if not b: return False
            if b[3] < im.height - 8: break
        m = 32; im.crop((max(0, b[0] - m), max(0, b[1] - m), min(im.width, b[2] + m), min(im.height, b[3] + m))).save(dst); return True
    finally: os.remove(h)
def folder(r, new=False):
    """Letters/001_title/02_recipient. A folder that is already there keeps its name when the title or the recipient's entry changes later."""
    b = os.path.join(runner.BASE['data'], D('举报材料'))
    for k, n in ((f'{r["paper"]:03d}', store.paper(r['paper'])['title']), (f'{r["id"]:02d}', recipient(r))):
        have = [] if new or not os.path.isdir(b) else sorted(f for f in os.listdir(b) if re.fullmatch(k + r'(_.*)?', f)); b = os.path.join(b, have[0] if have else '_'.join(filter(None, [k, folders.plain(n)])))
    return b
def named(r):
    """A report with the name of its recipient in the language of the window"""
    if lang.EN[0] and lang.Z.search(r['name']): r['name'] = recipient(r) or r['name']
    return r
def recipient(r):
    """An English name for the folder of a letter."""
    c = r.get('contact') or '{}'; c = json.loads(c) if isinstance(c, str) else c; return next((x for x in [r['name'], *(c.get('english') or []), *(c.get('match') or []), c.get('id') or ''] if x and not lang.Z.search(x)), '')
def docx(path, title, body):
    """A plain Word letter. It has no author, company or edit history because none is written."""
    en = translate.in_english(body); e = lambda t: html.escape(t, quote=False); f = f'<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="{"Times New Roman" if en else "宋体"}" w:cs="Times New Roman"/>'; tongue = '<w:lang w:val="en-US" w:eastAsia="en-US"/>' if en else ''; P = lambda t, b=0, c=0: f'<w:p><w:pPr>{"<w:jc w:val=%scenter%s/>" % (chr(34), chr(34)) if c else ""}<w:spacing w:after="120" w:line="320" w:lineRule="auto"/></w:pPr><w:r><w:rPr>{f}{"<w:b/>" if b else ""}<w:sz w:val="{30 if c else 22}"/>{tongue}</w:rPr><w:t xml:space="preserve">{e(t)}</w:t></w:r></w:p>'; import zipfile
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'); z.writestr('_rels/.rels', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr('word/document.xml', f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{P(title, 1, 1)}{"".join(P(l) for l in body.split(chr(10)))}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1300" w:right="1300" w:bottom="1300" w:left="1300" w:header="700" w:footer="700" w:gutter="0"/></w:sectPr></w:body></w:document>')
def figure_pages(p, text, out, most=8, en=False):
    """Pages of the paper that carry the captions of the figures a finding talks about, as pictures to crop from."""
    import pypdfium2 as X; want = []
    for a, s, n in re.findall(r'(补充?图|补图|Supplementa\w+ Fig(?:ure|\.)?|Extended Data Fig(?:ure|\.)?|图|Fig(?:ure|\.)?)[\s-]*(S?)(\d{1,2})', text, re.I): k = (bool(s or re.match('补|Supp', a, re.I)), n); k in want or want.append(k)
    got = []
    for f in sorted(store.rows("select path, name from files where paper=? and lower(name) like '%.pdf' order by name not like '%正文%' and name<>'Article.pdf', size", p['id']), key=lambda f: os.path.basename(f['name']) not in text):          # a file that the finding names comes first
        try: d = X.PdfDocument(f['path'])
        except Exception: continue
        for i in range(min(len(d), 120)):
            t = d[i].get_textpage(); s = t.get_text_range().replace('\r', ''); t.close()
            for k in [k for k in want if k not in [g[0] for g in got]]:
                if len(got) < most and re.search((r'(?im)^\s*(?:\d{1,4}\s+)?(?:(?:supplementary|supporting|extended data)\s+fig(?:ure|\.)?\s*S?|fig(?:ure|\.)?\s*S)' if k[0] else r'(?im)^\s*(?:\d{1,4}\s+)?fig(?:ure|\.)?\s*') + k[1] + r'\s*[|.:：–—-]', s):
                    q = os.path.join(out, f'original_{"supp_fig" if k[0] else "fig"}{k[1]}_page{i + 1}.png' if en else f'原文_{"补图" if k[0] else "图"}{k[1]}_第{i + 1}页.png'); d[i].render(scale=2.2).to_pil().convert('RGB').save(q); got.append((k, q))
        d.close()
    return [q for _, q in got]
_pack = threading.Lock()
def pack(rid):
    with _pack: return make(rid)
def make(rid):
    """Folder with the letter, the evidence as PDF, scripts, the data files that are cited, and a mail draft."""
    from rawcheck.reports import summary; r = store.one('select * from reports where id=?', rid); p = store.paper(r['paper']); F = [store.one('select * from findings where id=?', i) for i in json.loads(r['findings'])]; en = translate.in_english(r['body']); note = []
    # everything is put into the language of the letter first: if that fails, the attachments of last time stay as they are
    if en:
        s, b, n = tidied(r['paper'], r['subject'], r['body'], [])
        if (s, b) != (r['subject'], r['body']): r.update(subject=s, body=b); store.run('update reports set subject=?, body=? where id=?', s, b, rid); n and note.append(f'信里有 {n} 行带中文，已经改成英文，发之前请看一眼')
    P, left = outside(p, F, en); P = translate.turn(P, en, p['id'], translate.own(p, [e['text'] for f in P[0]['findings'] for e in f['evidence']])); left and note.append(f'有 {left} 张手工画的对照图是中文的，没有放进英文附件')
    d = folder(r); A = os.path.join(d, D('附件')); shutil.rmtree(A, ignore_errors=True); os.makedirs(A)
    h = os.path.join(d, '证据.html'); open(h, 'w', encoding='utf-8').write(summary.page(P, 'Evidence' if en else '证据说明', cover=False, en=en)); q = os.path.join(A, 'Evidence.pdf' if en else '证据说明.pdf')
    try: ok = to_pdf(h, q)
    except Exception: ok = False
    if not ok: shutil.copy(h, q[:-4] + '.html'); note.append('没有生成 PDF，附件里放的是网页文件')
    os.remove(h); S = {}
    X = [[(e['id'], e['scripts']['py']) for e in f['evidence'] if (e.get('scripts') or {}).get('py')] for f in P[0]['findings']]
    for k in range(3): [S.setdefault(*x[k]) for x in X if len(x) > k and len(S) < 8]                                 # a few from every finding, not all from the first
    for i, t in S.items(): open(os.path.join(A, f'recompute_{i}_py.txt'), 'w', encoding='utf-8').write(t)                      # mail systems drop .py files
    W = ' '.join(json.loads(f['body'])['where'] for f in F) + ' '.join(os.path.basename(e.get('file') or '') for g in P[0]['findings'] for e in g['evidence']); tot = 0; src = []
    for f in sorted(store.rows('select path, name, size from files where paper=?', p['id']), key=lambda f: f['size']):
        b = os.path.basename(f['name'])
        if b not in W or b.lower().endswith('.pdf') or not os.path.exists(f['path']): continue
        src.append(f'{b}  SHA-256 {hashlib.sha256(open(f["path"], "rb").read()).hexdigest()}')
        if tot + f['size'] < 12e6: shutil.copy(f['path'], os.path.join(A, b)); tot += f['size']
        else: note.append(f'{b} 太大，没有放进附件')
    G = os.path.join(d, D('配图')); shutil.rmtree(G, ignore_errors=True)
    if r['kind'] == 'pubpeer':
        os.makedirs(G)
        try:
            with refs.PDF: got = figure_pages(p, ' '.join(f['title'] + json.loads(f['body'])['where'] for f in F), G, en=en)
            got or note.append('没找到原图所在的页，要自己截图')
        except Exception as x: note.append(f'原图没截成：{x}')
        one = lambda f, E: summary.page([dict(P[0], title='', doi='', codes=[], findings=[dict(f, title='', bare=True, body={}, fig=None if E else f['fig'], evidence=E)])], '', cover=False, en=en); K = []
        for i, f in enumerate(P[0]['findings'], 1):                                       # the comparison figure of a finding holds all its charts; without one, the charts of its evidence
            if f['fig']: K.append((one(f, []), f'comparison_finding{i}.png' if en else f'对照图_第{i}条.png'))
            else: K += [(one(f, [dict(e, text='，'.join(x for x in (e.get('sheet'), e.get('loc')) if x) if not en else ', '.join(x for x in (e.get('sheet'), e.get('loc')) if x), pics=[])]), f'comparison_{e["id"]}.png' if en else f'对照图_{e["id"]}.png') for e in [e for e in f['evidence'] if e.get('plots')][:2]]
        for h, n in K[:6]: shot(h, os.path.join(G, n)) or note.append(f'{n} 没画成')
    open(os.path.join(d, lang.T('正文.txt')), 'w', encoding='utf-8').write(r['subject'] + '\n\n' + r['body']); open(os.path.join(d, lang.T('来源与校验值.txt')), 'w', encoding='utf-8').write(lang.T(f'论文：{p["title"]}\nDOI：{p["doi"]}\n核对日期：{time.strftime("%Y-%m-%d")}\n\n') + '\n'.join(src))
    c = json.loads(r['contact'] or '{}'); r['kind'] == 'pubpeer' or docx(os.path.join(A, 'Letter.docx' if en else '举报信.docx'), r['subject'], r['body']); L = sorted(os.listdir(A)); e = ''
    if r['kind'] != 'pubpeer':
        m = email.message.EmailMessage(policy=email.policy.SMTP); m['Subject'] = ' '.join(r['subject'].split()); m['X-Unsent'] = '1'; to = re.findall(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+', c.get('email') or '')
        if to: m['To'] = ', '.join(to[:3])
        m.set_content(r['body'])
        for f in L: t = (mimetypes.guess_type(f)[0] or 'application/octet-stream').split('/'); m.add_attachment(open(os.path.join(A, f), 'rb').read(), maintype=t[0], subtype=t[1], filename=f)
        e = os.path.join(d, lang.T('邮件草稿.eml')); open(e, 'wb').write(m.as_bytes())
    return dict(folder=d, eml=e, subject=r['subject'], body=r['body'], files=L + (sorted(os.listdir(G)) if os.path.isdir(G) else []), note=note)
def move(rid, b):
    """Ledger entries. 'sent' is only ever set by the user."""
    r = store.one('select * from reports where id=?', rid); K = {k: b[k] for k in ('subject', 'body', 'receipt', 'note', 'next', 'status') if k in b}
    if K.get('status') == 'sent' and r['status'] not in ('sent', 'answered'): K['sent'] = time.time(); K.setdefault('next', time.time() + WAIT.get(r['kind'], 30) * DAY)
    if 'contact' in b: K['contact'] = json.dumps({**json.loads(r['contact'] or '{}'), **b['contact']}, ensure_ascii=False)
    if K: store.run(f"update reports set {', '.join(f'{k}=?' for k in K)} where id=?", *K.values(), rid)
def ledger(batch=None):
    L = store.rows('select r.*, p.title, p.doi, p.batch, p.journal from reports r join papers p on p.id=r.paper' + (' where p.batch=?' if batch else '') + ' order by r.paper, r.id', *([batch] if batch else [])); [r.update(contact=json.loads(r['contact'] or '{}'), due=bool(r['next'] and r['next'] < time.time() and r['status'] == 'sent')) for r in L]; return [named(r) for r in L]
