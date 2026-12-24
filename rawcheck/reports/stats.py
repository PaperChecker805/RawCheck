"""Counts over a list: by corresponding institution, funding agency, journal, year, country and kind of problem. Only papers that were checked are counted; nothing is downloaded or read for this."""
import json, re
from rawcheck import store
from rawcheck.papers import journals
from rawcheck.reports import report
LV = ('一级', '二级', '三级'); OVER = ('yours', 'bad', 'fine', 'clean', 'basic')
KIND = {'随机数': ('和软件的随机数对得上', 'Matches software random numbers'), '复制': ('同一份数据重复使用', 'The same data used again'), '乘系数': ('乘个系数变成另一组', 'One set is another times a factor'), '倒推数据': ('重复测量像是倒推的', 'Repeats that look worked out backwards'), '手打痕迹': ('数字像是手打的', 'Numbers that look typed'), '表格算术': ('论文表格里的数算不对', 'Numbers in a printed table that do not add up')}; ELSE = ('文字、图和数据对不上，或其他', 'Text, figures and data disagree, or other')
LAND = {k: (z, e) for k, z, e in (x.split('|') for x in '''CN|中国大陆|Mainland China
HK|中国香港|Hong Kong, China
MO|中国澳门|Macao, China
TW|中国台湾|Taiwan, China
US|美国|United States
KR|韩国|South Korea
JP|日本|Japan
SG|新加坡|Singapore
DE|德国|Germany
GB|英国|United Kingdom
FR|法国|France
CH|瑞士|Switzerland
IT|意大利|Italy
ES|西班牙|Spain
PT|葡萄牙|Portugal
NL|荷兰|Netherlands
BE|比利时|Belgium
LU|卢森堡|Luxembourg
AT|奥地利|Austria
SE|瑞典|Sweden
NO|挪威|Norway
DK|丹麦|Denmark
FI|芬兰|Finland
IS|冰岛|Iceland
IE|爱尔兰|Ireland
PL|波兰|Poland
CZ|捷克|Czechia
SK|斯洛伐克|Slovakia
HU|匈牙利|Hungary
RO|罗马尼亚|Romania
BG|保加利亚|Bulgaria
GR|希腊|Greece
HR|克罗地亚|Croatia
SI|斯洛文尼亚|Slovenia
RS|塞尔维亚|Serbia
UA|乌克兰|Ukraine
RU|俄罗斯|Russia
EE|爱沙尼亚|Estonia
LV|拉脱维亚|Latvia
LT|立陶宛|Lithuania
TR|土耳其|Türkiye
IL|以色列|Israel
SA|沙特阿拉伯|Saudi Arabia
AE|阿联酋|United Arab Emirates
QA|卡塔尔|Qatar
IR|伊朗|Iran
IQ|伊拉克|Iraq
JO|约旦|Jordan
LB|黎巴嫩|Lebanon
EG|埃及|Egypt
TN|突尼斯|Tunisia
MA|摩洛哥|Morocco
DZ|阿尔及利亚|Algeria
NG|尼日利亚|Nigeria
KE|肯尼亚|Kenya
ET|埃塞俄比亚|Ethiopia
GH|加纳|Ghana
ZA|南非|South Africa
IN|印度|India
PK|巴基斯坦|Pakistan
BD|孟加拉国|Bangladesh
LK|斯里兰卡|Sri Lanka
NP|尼泊尔|Nepal
VN|越南|Vietnam
TH|泰国|Thailand
MY|马来西亚|Malaysia
ID|印度尼西亚|Indonesia
PH|菲律宾|Philippines
KZ|哈萨克斯坦|Kazakhstan
CA|加拿大|Canada
MX|墨西哥|Mexico
BR|巴西|Brazil
AR|阿根廷|Argentina
CL|智利|Chile
CO|哥伦比亚|Colombia
PE|秘鲁|Peru
AU|澳大利亚|Australia
NZ|新西兰|New Zealand'''.split('\n'))}
DIM = (('unit', '通讯单位'), ('fund', '基金'), ('journal', '期刊'), ('year', '年份'), ('land', '国家和地区'), ('kind', '问题类型')); _seen = {}
brief = lambda s: re.sub(r'（[^）]*）', '', s.split(' / ')[0]).strip()
def once(f, C, *k):
    """The directory look-ups are slow, so each name is looked up once until the directory changes."""
    if _seen.get('C') is not C: _seen.clear(); _seen['C'] = C
    if (f, k) not in _seen: _seen[f, k] = f(k[0], C, *k[1:])
    return _seen[f, k]
def unit(o, C):
    """(key, Chinese name, English name)"""
    c = once(report.school, C, o['name'], o.get('country') or ''); return c['id'] if c else report.norm(o['name']), c['name'] if c else '中国科学院' if o['name'] == 'Chinese Academy of Sciences' else '', o['name']
def funds(p, m, C):
    """Everyone the databases or the acknowledgements name, one entry per agency"""
    *_, a, b = report.funds_of(p, m); o = {}; own = {report.norm(x['name']) for x in m.get('orgs') or []}
    if a: o['nsfc'] = ('国家自然科学基金委', 'National Natural Science Foundation of China')
    if b: o['most'] = ('国家重点研发计划（科技部）', 'National Key R&D Program of China')
    for f in m.get('funds') or []:
        n = report.norm(f['name'])
        if not n or report.SAME.search(n): continue
        c = once(report.backer, C, f['name'])
        if c: o.setdefault(c['id'], (brief(c['name']), (c.get('english') or [f['name']])[0]))
        elif n not in own: o.setdefault(n, ('', f['name']))
    return o
def table(P):
    """P: rows of papers. The page counts from this, so that switching and sorting need no second request."""
    C = report.contacts(); q = ','.join(str(p['id']) for p in P) or '0'; F = store.rows(f"select paper, level, evidence from findings where paper in ({q}) and withdrawn='' and mine<>'no'"); top = {}; sort = {}; E = {(e['paper'], e['id']): e['kind'] for e in store.rows(f'select paper, id, kind from evidence where paper in ({q})')} if F else {}
    for f in F: top[f['paper']] = min(top.get(f['paper'], 9), LV.index(f['level']) + 1 if f['level'] in LV else 3); sort.setdefault(f['paper'], set()).update({k for k in (E.get((f['paper'], x)) for x in json.loads(f['evidence'])) if k in KIND} or {''})
    P = [p for p in P if p['status'] in OVER or p['id'] in top]; G = {k: {} for k, _ in DIM}; none = {k: [] for k in G}
    def add(d, i, X):
        for k, (z, e) in X.items(): G[d].setdefault(k, [z, e, []])[2].append(i)
        if not X: none[d].append(i)
    for p in P:
        m = json.loads(p['meta'] or '{}'); i = p['id']; L = [o for o in m.get('orgs') or [] if o.get('lead')]; J = journals.full(p['journal'] or m.get('journal')); Y = str(p['year'] or m.get('year') or ''); U = [unit(o, C) for o in L]
        add('unit', i, {k: (z, e) for k, z, e in reversed(U)}); add('fund', i, funds(p, m, C)); add('journal', i, {report.norm(J): (J, J)} if J else {}); add('year', i, {Y: (Y, Y)} if Y else {}); add('land', i, {c: LAND.get(c, (c, c)) for c in {o.get('country') for o in L} if c})
        if i in top: add('kind', i, {k: KIND.get(k, ELSE) for k in sort[i]})
    return dict(papers=[[p['id'], top.get(p['id'], 0), p['status'] == 'bad'] for p in P], dims=[dict(id=k, name=n, none=none[k], rows=list(G[k].values())) for k, n in DIM])
def gain(k=0):
    """What the articles brought that came after a paper had been checked: findings before and since, for papers that were checked again."""
    w = ' and p.batch=?' if k else ''; A = [k] if k else []; T = {r['paper']: r['t'] for r in store.rows("select paper, max(at) t from events where kind='note' and (text like '%（论文正文）%' or text like '%就是这篇的正文%') group by paper")}
    P = {p['id']: p for p in store.rows(f"select p.id, p.status, (select max(at) from events where paper=p.id and kind='summary') done from papers p where p.id>0{w}", *A) if p['id'] in T}; F = {}; [F.setdefault(f['paper'], []).append(f) for f in store.rows('select paper, level, at, withdrawn from findings')]; out = []; wait = 0; low = lambda L: min(L, key=LV.index, default='')
    for i, p in P.items():
        t = T[i]; X = F.get(i, []); old = [f for f in X if f['at'] < t]
        if not old and not store.one("select 1 from events where paper=? and kind='summary' and at<?", i, t): continue                      # it had never been checked before
        if p['status'] not in OVER or (p['done'] or 0) < t: wait += p['status'] in ('wait', 'read', 'check', 'work'); continue
        live = [f for f in X if not f['withdrawn']]; new = [f for f in live if f['at'] >= t]; out.append(dict(id=i, was=low([f['level'] for f in old]), now=low([f['level'] for f in live]), old=len(old), gone=sum(bool(f['withdrawn']) for f in old), new=[sum(f['level'] == l for f in new) for l in LV]))
    return dict(papers=out, waiting=wait)
def rows(T, d):
    """[Chinese, English, checked, with findings, level 1, 2, 3, confirmed] of one table, most findings first"""
    L = {i: (l, y) for i, l, y in T['papers']}; R = []
    for z, e, I in next(x for x in T['dims'] if x['id'] == d)['rows']: v = [L[i] for i in I]; n = [sum(l == k for l, _ in v) for k in (1, 2, 3)]; R.append([z, e, len(I), sum(n), *n, sum(bool(l and y) for l, y in v)])
    return sorted(R, key=lambda r: (r[0],) if d == 'year' else (-r[3], -r[4], -r[5], -r[2], r[1]))
