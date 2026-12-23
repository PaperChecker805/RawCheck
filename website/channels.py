"""The page with the reporting channels, made from the program's own directory (rawcheck/reports/contacts.json). build.py calls page('en') and page('zh').
Left out here: addresses that belong to a named person (the link to the official page stands instead), and remarks that only matter to the program."""
import html, json, os, re, sys
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(H, '..', 'rawcheck'); sys.path.insert(0, os.path.join(R, 'engine'))
import lang; lang.load(os.path.join(R, 'web', 'en.txt'))
ALL = json.load(open(os.path.join(R, 'reports', 'contacts.json'), encoding='utf-8'))
PERSON = re.compile(r'laurence\.guyard@|claudine\.pique@|rob\.anderson@|jiongyan@|shile@|ronald\.cy\.chu@|zhuoz@|ashum@|xuewx@|aw@ece\.|p\.pundir@|k\.j\.kuhn@|i\.hendricks@|macq@')
INNER = re.compile(r'匹配|搜索摘要|未核实线索|主字段|自动读取|\bmatch(es|ing)?\b|search (snippet|summar)|unverified lead|main fields|automated reading', re.I)
KIND = (('基金', '基金', 'Funders'), ('学校', '学校和研究所', 'Universities and institutes'), ('期刊', '期刊', 'Journals'), ('出版社', '出版社', 'Publishers'), ('上级部门', '主管部门', 'Higher authorities'), ('公开平台', '公开平台', 'Public platforms')); MAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+', re.A); URL = re.compile(r'https?://[^\s；;，,。）)”"]+')
def tidy(s):
    """Without the sentences that name a private address or speak to the program"""
    return ''.join(x for x in re.findall(r'.+?(?:[。；]|[.;](?=\s)|$)\s*', s or '', re.S) if not PERSON.search(x) and not INNER.search(x)).strip().rstrip('；;')
def text(s):
    """Escaped, with links and addresses to click"""
    s = html.escape(s, quote=False); s = URL.sub(lambda m: f'<a href="{m[0]}" rel="nofollow noopener">{m[0]}</a>', s); return re.sub(r'(?<![\w/>.@-])' + MAIL.pattern, lambda m: f'<a href="mailto:{m[0]}">{m[0]}</a>', s, flags=re.A)
def entry(c, z, L):
    e = c['en']; tel = lambda s: s if z else re.sub(r'\s*[；、]\s*', ', ', re.sub(r'（[^）]*）', '', s)); g = lambda k: (lambda s: '' if not z and re.search('[一-鿿]', s) else s)(tel(c.get('phone') or '')) if k == 'phone' else tidy(c.get(k) if z else e.get(k) if k in e else c.get(k) if k == 'address' and not re.search('[一-鿿]', c.get(k) or '') else ''); name = c['name'] if z else e['name']; mail = c.get('email') or ''; own = bool(PERSON.search(mail)); u = c.get('url') or ''
    also = ' '.join(dict.fromkeys([c['name'], e['name'], *c.get('english', []), *(m for m in c.get('match', []) if not m.endswith('*'))])).lower()
    way = [] if own or not mail else [' '.join(f'<a href="mailto:{m}">{m}</a>' for m in MAIL.findall(mail))]
    if u: way.append(f'<a href="{html.escape(u)}" rel="nofollow noopener">{L("Official page", "官网页面")}</a>')
    more = [(L('Office', '哪个部门'), text(g('unit'))), (L('Phone', '电话'), text(g('phone'))), (L('Address', '地址'), text(g('address'))), (L('When to use it', '什么情况投这里'), text(g('when'))), (L('What to prepare', '要准备什么'), text(g('needs'))), (L('Anonymous?', '能不能匿名'), text(g('anonymous'))), (L('Note', '备注'), text((L('The address on the official page belongs to a person, so please take it from there. ', '官网给的是个人工作邮箱，请到官网页面上看。') if own else '') + g('note')))]
    S = [x for x in URL.findall(c.get('source') or '') if x.rstrip('/') != u.rstrip('/')]; S and more.append((L('Sources', '出处'), ' '.join(f'<a href="{html.escape(x)}" rel="nofollow noopener">{i}</a>' for i, x in enumerate(S[:6], 1)))); more.append((L('Checked', '核对日期'), c['checked']))
    use = {'专用': f'<em>{L("for research misconduct", "专收科研诚信")}</em>', '一般': f'<em class="g">{L("general contact", "一般联系方式")}</em>'}.get(c.get('use'), '')
    return f'<details data-n="{html.escape(also)}"><summary><b>{html.escape(name)}</b>{use}<span class="way">{" ".join(way)}</span></summary><dl>' + ''.join(f'<dt>{a}</dt><dd>{b}</dd>' for a, b in more if b) + '</dl></details>'
CSS = """
h1{margin-bottom:10px;text-wrap:balance}.steps{margin-top:20px;max-width:70ch}.steps li+li{margin-top:9px}.find{position:sticky;top:0;background:#fff;padding:14px 0 12px;margin-top:34px;border-bottom:1px solid #e6e1e1;z-index:2}.find input{width:100%;font:inherit;padding:10px 14px;border:1px solid #c4bbbd;border-radius:8px;color:inherit;background:#fff}.chips{display:flex;flex-wrap:wrap;gap:7px;margin-top:11px}.chips button{text-decoration:none;border:1px solid #d8d1d2;border-radius:99px;padding:2px 13px;font-size:15px;color:#211d1e}.chips button[aria-pressed=true]{background:#7a1f3d;border-color:#7a1f3d;color:#fff}
.sec h2{margin:34px 0 4px}.sec h3{margin:20px 0 4px;font-size:16px;color:#66605f;font-weight:600}.sec details{border-top:1px solid #ebe6e6}.sec summary{cursor:pointer;list-style:none;display:flex;flex-wrap:wrap;gap:2px 12px;align-items:baseline;padding:9px 0 9px 20px;position:relative}.sec summary::-webkit-details-marker{display:none}.sec summary::before{content:"▸";color:#66605f;font-size:13px;position:absolute;left:0;top:12px}.sec details[open]>summary::before{content:"▾"}.sec summary b{font-weight:600}.sec em{font-style:normal;font-size:13px;color:#7a1f3d;background:#f6e4e9;border-radius:4px;padding:0 7px}.sec em.g{color:#66605f;background:#f0edec}.way{margin-left:auto;display:flex;flex-wrap:wrap;gap:2px 16px;font-size:15px;overflow-wrap:anywhere}
.sec dl{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:7px 18px;margin:2px 0 16px 20px;font-size:15.5px}.sec dt{color:#66605f}.sec dd{margin:0;overflow-wrap:anywhere}.sec dd a+a{margin-left:9px}#none{margin-top:26px}
@media(max-width:720px){.chips{flex-wrap:nowrap;overflow-x:auto;padding-bottom:4px}.chips button{flex:none}.way{margin-left:0;width:100%}.sec dl{grid-template-columns:1fr;gap:1px;margin-left:4px}.sec dd{margin-bottom:8px}}"""
JS = """const q=document.getElementById('q'),B=[...document.querySelectorAll('.chips button')],D=[...document.querySelectorAll('.sec details')],none=document.getElementById('none');let kind='';
function go(){const w=q.value.trim().toLowerCase().split(/\\s+/).filter(Boolean);let n=0;for(const s of document.querySelectorAll('.sec')){let a=0;const on=!kind||s.dataset.k===kind;for(const g of s.querySelectorAll('.grp')){let b=0;for(const d of g.querySelectorAll('details')){const y=on&&w.every(x=>d.dataset.n.includes(x));d.hidden=!y;b+=y}g.hidden=!b;a+=b}s.hidden=!a;n+=a}none.hidden=n>0;if(w.length&&n===1){const d=D.find(d=>!d.hidden);d&&(d.open=true)}}
q.addEventListener('input',go);B.forEach(b=>b.onclick=()=>{kind=b.dataset.k;B.forEach(x=>x.setAttribute('aria-pressed',x===b));go()});document.querySelectorAll('.way a').forEach(a=>a.addEventListener('click',e=>e.stopPropagation()));"""
STEPS = ((('Check it yourself first.', 'Open the original file, compute the numbers again and look for a normal explanation. Write down file, sheet and cells.'), ('先自己核对。', '打开原文件重新算一遍，想想有没有正常的解释，记下文件、表名和单元格。')),
 (('Write to the journal.', 'It can ask for the original data, publish a correction or retract the paper.'), ('写给期刊。', '期刊可以要求作者交原始数据，也可以更正或撤稿。')),
 (('Tell the funders.', 'They are named in the acknowledgements. In China, NSFC takes papers marked with its grants, and the Ministry of Science and Technology those of the National Key R&D Program.'), ('看论文挂了哪些基金，投给基金单位。', '致谢里会写。标了国家自然科学基金的，投基金委；国家重点研发计划的，投科技部。')),
 (("Write to the authors' institution.", "By the Chinese rules, the first institution of the first corresponding author leads the investigation."), ('投给作者单位。', '按国家的调查处理规则，由第一通讯作者的第一署名单位牵头查。')),
 (('If nobody takes it up, go one level higher.', 'In China: the Ministry of Education for universities, the Chinese Academy of Sciences for its institutes. PubPeer is open to everyone and can be used anonymously.'), ('没人受理，再找主管部门。', '高校找教育部，中科院的研究所找中科院。想匿名公开讨论，可以用 PubPeer。')))
def page(k):
    z = k == 'zh'; L = lambda e, c: c if z else e; T = lambda s: s if z else lang.to_en(s); o = []; N = {a: sum(c['kind'] == a for c in ALL) for a, *_ in KIND}
    for a, zh, en in KIND:
        G = {}; [G.setdefault(c.get('sub') or '', []).append(c) for c in ALL if c['kind'] == a]; o.append(f'<section class="sec" data-k="{a}"><h2>{L(en, zh)}</h2>' + ''.join('<div class="grp">' + (f'<h3>{T(s)}</h3>' if s else '') + ''.join(entry(c, z, L) for c in X) + '</div>' for s, X in G.items()) + '</section>')
    chips = f'<button type="button" data-k="" aria-pressed="true">{L("All", "全部")} {len(ALL)}</button>' + ''.join(f'<button type="button" data-k="{a}" aria-pressed="false">{L(en, zh)} {N[a]}</button>' for a, zh, en in KIND); day = max(c['checked'] for c in ALL)
    return f'''<h1>{L("Where to report a problem with a paper", "发现论文数据有问题，找谁反映")}</h1>
<p>{L(f"{len(ALL)} contacts of funders, universities, institutes, journals and publishers, taken from their official websites and last checked on {day}. Addresses change, so open the official page before you send anything.", f"{len(ALL)} 个基金、学校、研究所、期刊和出版社的联系方式，取自各单位官网，{day} 核对。联系方式会变，投之前先打开官网页面看一眼。")}</p>
<ol class="steps">{"".join(f"<li><b>{x[z][0]}</b> {x[z][1]}</li>" for x in STEPS)}</ol>
<p style="margin-top:16px">{L("Write only facts: which numbers, where, and how to compute them again. Leave out words like fraud and guesses about motives. In China, a report signed with your real name is answered within 15 working days on whether it is accepted, and the investigation should end within 6 months.", "信里只写事实：哪些数、在哪里、怎么重新算出来。不写“造假”，不猜动机。实名举报的，单位会在 15 个工作日内答复是否受理，一般 6 个月内查完。")}{L(" ", "")}{L("RawCheck can draft these letters for you.", "RawCheck 能帮你起草这样的信。")}</p>
<div class="find"><input id="q" type="search" autocomplete="off" placeholder="{L("Search: university, journal, funder, or the start of a DOI such as 10.1038/s41586", "搜学校、期刊、基金，中英文都行，也可以搜 DOI 开头，例如 10.1038/s41586")}" aria-label="{L("Search", "搜索")}"><div class="chips">{chips}</div></div>
{chr(10).join(o)}
<p id="none" hidden>{L("Nothing found. Try a shorter name, or look on the official website for research integrity or academic misconduct.", "没找到。换个短一点的名字试试，或者到对方官网搜“学术不端 举报”。")}</p>
<script>{JS}</script>'''
