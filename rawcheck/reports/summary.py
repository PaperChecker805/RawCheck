"""The report on a whole batch: how far it got, what was found, how the reporting stands, and what was not checked."""
import html, json, os, re, time, zipfile
import lang
from rawcheck import ROOT, store
from rawcheck.ai import runner
from rawcheck.papers import kinds
from rawcheck.reports import stats
from rawcheck.folders import D
LV = ('一级', '二级', '三级'); MEAN = ('解释不通，而且影响结论，几乎不可能是正常测出来的', '确实不对劲，但可能是贴错或没写明，有可能解释得通', '笔误或小重复，影响很小'); ST = dict(seek='等着找文件', find='正在找文件', nofile='没拿到文件', empty='没有文件', wait='排队', read='正在查', check='正在查', work='正在查', ask='正在查', yours='等你核对', bad='有问题', fine='没有问题', clean='初筛没有异常', basic='只做了基础检查', stop='已停下', fail='没查完')
RS = dict(writing='正在写', draft='写好了，还没发', fail='没写成', sent='已发，等回音', answered='有回音', closed='已了结')
day = lambda t: time.strftime('%Y-%m-%d', time.localtime(t)) if t else ''
def full(p, F, en=None): return dict(id=p['id'], codes=store.codes(p, ' '.join([p['summary'] or '', *(f['title'] + ' ' + ' '.join(str(v) for v in json.loads(f['body']).values()) for f in F), *(r['text'] for f in F for r in store.rows(f"select text from evidence where paper=? and id in ({','.join('?' * len(json.loads(f['evidence'])))})", p['id'], *json.loads(f['evidence'])))]), en), title=p['title'], doi=p['doi'], journal=p.get('journal') or '', summary=p['summary'], findings=[dict(f, body=json.loads(f['body']), fig=lang.figure(json.loads(f.get('fig') or 'null'), en), evidence=[lang.evidence(dict(id=e['id'], kind=e['kind'], title=e['title'], text=e['text'], **json.loads(e['data'])), en) for e in (store.one('select * from evidence where paper=? and id=?', p['id'], x) for x in json.loads(f['evidence'])[:8]) if e]) for f in F])
def pic_file(L):
    """Where a picture that is kept as evidence lies. Only files inside the data folder."""
    if not L: return ''
    b = os.path.normpath(runner.BASE['data']); f = os.path.normpath(os.path.join(b, L[0].get('file') or '')); return f if f.startswith(b + os.sep) and os.path.isfile(f) else ''
def with_pics(e):
    """For a page that is passed on: the pictures go into the page, made smaller."""
    if not e.get('pics'): return e
    import base64, io; from PIL import Image; o = []
    for c in e['pics']:
        try: im = Image.open(pic_file([c])).convert('RGB'); im.thumbnail((1400, 2000)); b = io.BytesIO(); im.save(b, 'JPEG', quality=82); o.append(dict(name=c.get('name') or '', src='data:image/jpeg;base64,' + base64.b64encode(b.getvalue()).decode()))
        except Exception: pass                                                          # the picture is gone: the text stays
    return dict(e, pics=o)
read = lambda f: open(os.path.join(ROOT, 'web', f), encoding='utf-8').read()
CSS = 'html,body.rep{height:auto;overflow:auto;display:block;background:var(--card)}.rep main{max-width:900px;margin:0 auto;padding:32px 20px 80px;display:grid;gap:14px}.rep h1{font-size:24px}.rep h2{font-size:18px;margin-top:26px;border-bottom:1px solid var(--line);padding-bottom:6px}.rep h3{font-size:15px}.rep table{border-collapse:collapse;width:100%;font-size:13px}.rep th,.rep td{border-bottom:1px solid var(--line);padding:6px 10px 6px 0;text-align:left;vertical-align:top;overflow-wrap:anywhere}.rep th{color:var(--ink2);font-weight:600}.rep .ev .eid{justify-self:start}.rep .nw,.rep th{white-space:nowrap}.rep .flow{display:grid;grid-template-columns:repeat(8,minmax(0,1fr));gap:4px}@media(max-width:560px){.rep .flow{grid-template-columns:repeat(4,1fr)}}.rep .flow div{background:var(--soft);border-radius:7px;padding:10px 12px}.rep .flow b{display:block;font:700 22px/1.3 var(--num)}@media print{:root{color-scheme:light}.rep .cmpfig{container-type:normal;break-inside:avoid}.rep .pic,.rep .fp{break-inside:avoid}.rep .pic img{max-height:235mm;width:auto;max-width:100%}.rep main{padding:0;max-width:none}.ev,tr,.find .top{break-inside:avoid}.find .top{break-after:avoid}.find{border:0;border-top:1px solid var(--line);border-radius:0;padding:12px 0}.tip{display:none}}'
def page(P, title, cover=True, head='', en=None):
    """Self-contained page with the charts. P: papers from full(). en: the language of the page if it is not that of the window: a letter to a foreign journal is in English whatever the window is in."""
    en = lang.EN[0] if en is None else en
    D = json.dumps([dict(p, findings=[dict(f, evidence=[with_pics({k: v for k, v in e.items() if k != 'scripts'}) for e in f['evidence']]) for f in p['findings']]) for p in P], ensure_ascii=False).replace('</', '<\\/'); s = read('style.css') + CSS + ('' if cover else ':root{color-scheme:light}')
    return read('report.html').replace('/*CSS*/', s).replace('/*CHART*/', read('chart.js') + read('figure.js')).replace('"%DATA%"', D).replace('/*LANG*/', ('window.EN=1;' if en else '') + ('window.COVER=1;' if cover else '')).replace('lang="zh-CN"', 'lang="en"' if en else 'lang="zh-CN"').replace('%TITLE%', html.escape(lang.T(title, en))).replace('%HEAD%', lang.page(head, en)).replace('%NOTE%', lang.T(f'{time.strftime("%Y-%m-%d")}。这里写的是“数据异常”，不是“造假认定”。', en) if cover else '')
def numbers(P):
    """The funnel. P: rows of papers."""
    ids = [p['id'] for p in P] or [0]; q = ','.join(map(str, ids)); F = {r['paper']: r['n'] for r in store.rows(f'select paper, count(*) n from files where paper in ({q}) group by paper')}; R = store.rows(f'select paper, status from reports where paper in ({q})'); over = ('yours', 'bad', 'fine', 'clean', 'basic'); return dict(all=len(P), doi=sum(bool(p['doi']) for p in P), files=sum(p['id'] in F for p in P), data=store.one(f"select count(distinct paper) n from files where kind='data' and paper in ({q})")['n'], done=sum(p['status'] in over for p in P), found=sum(p['status'] in ('yours', 'bad') for p in P), mine=sum(p['status'] == 'bad' for p in P), wrote=len({r['paper'] for r in R if r['status'] != 'fail'}), sent=len({r['paper'] for r in R if r['status'] in ('sent', 'answered', 'closed')}), answered=len({r['paper'] for r in R if r['status'] in ('answered', 'closed')}))
def used(p, k, i=None):
    """Tokens of one paper: k is check or letter; i=1 only what came from the cache."""
    v = json.loads(p['usage'] or '{}').get(k) or [0] * 5; return sum(v[:4]) if i is None else v[i]
def write(bid):
    b = store.one('select * from batches where id=?', bid) if bid else dict(id=0, name='全部论文', created=0, mode=''); P = store.rows('select * from papers where id>0' + (' and batch=?' if bid else '') + ' order by id', *([bid] if bid else [])); n = numbers(P); e = html.escape; q = ','.join(str(p['id']) for p in P) or '0'; Fs = store.rows(f"select * from findings where paper in ({q}) and withdrawn='' order by instr('一二三', substr(level, 1, 1)), id"); live = [f for f in Fs if f['mine'] != 'no']; T = {p['id']: p for p in P}; rank = lambda p: min([LV.index(f['level']) for f in live if f['paper'] == p['id']] or [9]); H = []
    H.append('<div class="flow">' + ''.join(f'<div><b>{n[k]}</b>{t}</div>' for k, t in (('all', '清单里'), ('files', '拿到文件'), ('data', '有源数据'), ('done', '查完'), ('found', '有疑点'), ('mine', '已确认'), ('sent', '已举报'), ('answered', '有回音'))) + '</div>')
    lv = {l: len({f['paper'] for f in live if f['level'] == l}) for l in LV}; top = {l: sum(1 for p in P if rank(p) == i) for i, l in enumerate(LV)}
    H.append(f'<h2>分级</h2><table><tr><th>级别</th><th>含义</th><th>论文数（按最高级别）</th><th>结论条数</th></tr>' + ''.join(f'<tr><td>{l}</td><td>{t}</td><td>{top[l]}</td><td>{sum(f["level"] == l for f in live)}</td></tr>' for l, t in zip(LV, MEAN)) + '</table>'); un = sum(not f['mine'] for f in live)
    if un: H.append(f'<p>其中 {un} 条是 AI 查出来的，<strong>还没有人核对</strong>。没核对的不要拿去举报。</p>')
    lost = lambda p: 'text' in p['lack'] and not json.loads(p['meta'] or '{}').get('read'); no = lambda p: ' <strong>（缺正文）</strong>' if lost(p) else ''
    bad = sorted((p for p in P if rank(p) < 9), key=lambda p: (rank(p), p['id']))
    if any(map(lost, bad)): H.append(f'<p>其中 {sum(map(lost, bad))} 篇缺正文：只查了补充材料和数据。正文里如果写明是模拟或处理过的数据，结论就要改，所以先补上正文，再下结论。</p>')
    if bad: H.append('<h2>有疑点的论文</h2><table><tr><th>级别</th><th>论文</th><th>期刊</th><th>最主要的问题</th><th>核对</th></tr>' + ''.join(f'<tr><td class="nw">{LV[rank(p)]}</td><td>{e(p["title"])}{no(p)}<br><small>{e(p["doi"])}</small></td><td>{e(p["journal"])} {e(p["year"])}</td><td>{e(next(f["title"] for f in live if f["paper"] == p["id"]))}</td><td class="nw">{dict(yours="还没核对完", bad="已确认").get(p["status"], ST.get(p["status"], ""))}</td></tr>' for p in bad) + '</table>')
    X = stats.table(P); nm = lambda r: r[1] if lang.EN[0] else r[0] or r[1]; sheet = [['按什么算', '名称', '查过', '有疑点', '一级', '二级', '三级', '我确认过的']]; tab = ''
    for k, t in stats.DIM:
        R = stats.rows(X, k); sheet += [[t, nm(r), *r[2:]] for r in R]; Y = [r for r in R if r[3]]
        if Y and k != 'year': tab += f'<h3>{t}</h3><table><tr><th>名称</th><th>有疑点</th><th>一级</th><th>二级</th><th>三级</th>{"<th>查过</th>" if k != "kind" else ""}</tr>' + ''.join(f'<tr><td>{e(nm(r))}</td><td>{r[3]}</td><td>{r[4]}</td><td>{r[5]}</td><td>{r[6]}</td>{f"<td>{r[2]}</td>" if k != "kind" else ""}</tr>' for r in Y[:15]) + '</table>'
    if tab: H.append(f'<h2>统计</h2><p>数的是论文篇数。一篇有几个通讯单位或基金，就各算一次。清单是挑出来的，篇数也少，不能用来比较谁家问题更多。每张表最多列 15 行，全部在同名的 Excel 表里。</p>{tab}')
    L = store.rows(f'select * from reports where paper in ({q}) order by paper, id'); H.append('<h2>举报进度</h2>' + ('<table><tr><th>论文</th><th>投给</th><th>状态</th><th>发出</th><th>回执</th><th>下次跟进</th></tr>' + ''.join(f'<tr><td>{e(T[r["paper"]]["title"][:70])}</td><td>{e(r["name"])}</td><td class="nw">{RS.get(r["status"], r["status"])}</td><td class="nw">{day(r["sent"])}</td><td>{e(r["receipt"])}{"<br>" + e(r["note"]) if r["note"] else ""}</td><td class="nw">{day(r["next"])}</td></tr>' for r in L) + '</table>' if L else '<p>还没有写举报信。</p>'))
    rest = [p for p in P if p['status'] in ('nofile', 'empty', 'fail', 'stop', 'basic', 'seek', 'find', 'wait')]
    if rest: H.append('<h2>没查成的论文</h2><table><tr><th>论文</th><th>原因</th></tr>' + ''.join(f'<tr><td>{e(p["title"])}<br><small>{e(p["doi"])}</small></td><td>{e(ST.get(p["status"], ""))}{"：" + e(p["note"]) if p["note"] else ""}</td></tr>' for p in rest) + '</table>')
    cl = [p for p in P if p['status'] in ('fine', 'clean')]
    if cl: H.append('<h2>没有发现问题的论文</h2><p>没有发现问题不等于没有问题。“初筛没有异常”的只比对过数字，AI 没有细读；“没有读到正文”的更不能当成没有问题。</p><table><tr><th>论文</th><th>查到什么程度</th></tr>' + ''.join(f'<tr><td>{e(p["title"])}<br><small>{e(p["doi"])}</small></td><td>{"AI 查过，没有问题" if p["status"] == "fine" and not any(f["paper"] == p["id"] for f in Fs) else "AI 提出过疑点，你都排除了" if p["status"] == "fine" else "只做了初筛"}{"，没有读到正文" if lost(p) else ""}{"，没有源数据" if "data" in p["lack"] else ""}</td></tr>' for p in cl) + '</table>')
    H.append('<h2>怎么查的，有什么查不到</h2><p>程序先比对常用软件的种子随机数、整段复制、乘系数、倒推的重复测量、手打痕迹和论文表格里的算术，再由 AI 读论文、核对图注和数据是否一致。少见种子的随机数、位图里的曲线、没有公开的数据都查不到。</p><h2>AI 用量</h2><p>' + f'这一批一共用了 {sum(p["tokens"] or 0 for p in P):,} 个 token，其中 {sum(used(p, "check", 1) + used(p, "letter", 1) for p in P):,} 个命中缓存，写信用了 {sum(used(p, "letter") for p in P):,} 个。每篇用了多少，在同名的 Excel 表里。' + '</p><h2>逐篇结论</h2>')
    X = [full(p, [f for f in live if f['paper'] == p['id']]) for p in bad]; d = os.path.join(runner.BASE['data'], D('输出')); os.makedirs(d, exist_ok=True); n_ = re.sub(r'[<>:"/\\|?*]+', '_', lang.T(b['name']))[:50]; f = os.path.join(d, lang.T(f'{n_}_总报告_{time.strftime("%Y-%m-%d_%H%M")}.html')); open(f, 'w', encoding='utf-8').write(page(X, f'{b["name"]}：核查总报告', head=''.join(H)))
    R = [('编号 论文 DOI 期刊 年份 状态 最高级别 结论 我的核对 缺什么 正文 补充材料 数据文件 备注 token合计 命中缓存 写信用的').split()]
    for p in P: g = kinds.count(p['id']); k = [x for x in Fs if x['paper'] == p['id']]; R.append([p['id'], p['title'], p['doi'], p['journal'], p['year'], ST.get(p['status'], p['status']), LV[rank(p)] if rank(p) < 9 else '', '\n'.join(f'{lang.T(x["level"])} {x["title"]}' for x in k), '\n'.join({'yes': '确认', 'no': '排除'}.get(x['mine'], '没核对') for x in k), '、'.join(kinds.MISSING[x] for x in p['lack'].split() if x in kinds.MISSING), g['pdf'], g['si'], g['data'], p['note'], p['tokens'] or 0, used(p, 'check', 1) + used(p, 'letter', 1), used(p, 'letter')])
    Q = [['论文', 'DOI', '投给', '状态', '发出', '回执', '下次跟进', '备注']] + [[T[r['paper']]['title'], T[r['paper']]['doi'], r['name'], RS.get(r['status'], ''), day(r['sent']), r['receipt'], day(r['next']), r['note']] for r in L]
    xlsx(f[:-5] + '.xlsx', {'每篇论文': (R, [6, 46, 28, 22, 7, 14, 9, 46, 9, 12, 6, 9, 9, 30, 12, 12, 12]), '统计': (sheet, [12, 46, 8, 8, 8, 8, 8, 12]), '举报进度': (Q, [46, 28, 30, 14, 12, 20, 12, 30])}); return f
def xlsx(path, sheets):
    """A plain Excel file: bold header that stays in view, wrapped text, filter buttons. sheets: {name: (rows, widths)}"""
    e = lambda t: html.escape(re.sub(r'[\x00-\x08\x0b-\x1f]', '', str(t)), quote=False); col = lambda n: chr(65 + n) if n < 26 else chr(64 + n // 26) + chr(65 + n % 26); N = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'; X = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    cell = lambda v, r, c, s: (lambda v: f'<c r="{col(c)}{r}" s="{s}"><v>{v}</v></c>' if isinstance(v, (int, float)) else f'<c r="{col(c)}{r}" s="{s}" t="inlineStr"><is><t xml:space="preserve">{e(v)[:32000]}</t></is></c>' if v not in ('', None) else '')(lang.T(v) if isinstance(v, str) and (s or len(v) < 200) else v)
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', f'{X}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>' + ''.join(f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(len(sheets))) + '</Types>')
        z.writestr('_rels/.rels', f'{X}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr('xl/workbook.xml', f'{X}<workbook {N} xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>' + ''.join(f'<sheet name="{e(lang.T(n))[:31]}" sheetId="{i + 1}" r:id="rId{i + 1}"/>' for i, n in enumerate(sheets)) + '</sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels', f'{X}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + ''.join(f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i + 1}.xml"/>' for i in range(len(sheets))) + '<Relationship Id="rId99" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        z.writestr('xl/styles.xml', f'{X}<styleSheet {N}><fonts count="2"><font><sz val="11"/><name val="等线"/></font><font><b/><sz val="11"/><name val="等线"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FFDCEBE5"/></patternFill></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf><xf fontId="1" fillId="2" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center"/></xf></cellXfs></styleSheet>')
        for i, (R, W) in enumerate(sheets.values()): z.writestr(f'xl/worksheets/sheet{i + 1}.xml', f'{X}<worksheet {N}><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>' + ''.join(f'<col min="{c + 1}" max="{c + 1}" width="{w}" customWidth="1"/>' for c, w in enumerate(W)) + '</cols><sheetData>' + ''.join(f'<row r="{r}">' + ''.join(cell(v, r, c, int(r == 1)) for c, v in enumerate(q)) + '</row>' for r, q in enumerate(R, 1)) + f'</sheetData><autoFilter ref="A1:{col(len(W) - 1)}{max(1, len(R))}"/></worksheet>')

def choose(ids, only, levels):
    """Papers with the findings that belong in the list. The levels are those of the worst finding of a paper: a paper that is chosen comes with all its findings, the lighter ones too."""
    P = []
    for i in ids:
        p = store.paper(i); F = [f for f in store.rows("select * from findings where paper=? and withdrawn='' order by instr('一二三', substr(level, 1, 1)), id", i) if f['mine'] == 'yes' or only != 'yes' and f['mine'] != 'no'] if p else []
        if F and min((f['level'] for f in F), key=lambda l: LV.index(l) if l in LV else 9) in levels: P.append(full(p, F))
    return sorted(P, key=lambda p: (min(LV.index(f['level']) for f in p['findings']), p['id']))
def export(P, parts):
    """The list of problems, as a folder someone else can open: page, PDF, Excel, scripts."""
    import shutil
    from rawcheck.reports import report, translate; d = os.path.join(runner.BASE['data'], D('输出'), D('疑点清单') + time.strftime('_%Y-%m-%d_%H%M%S')); os.makedirs(d); n = sum(len(p['findings']) for p in P); un = sum(not f['mine'] for p in P for f in p['findings']); bad = []; S = []; translate.walk(P, lambda s, k: S.append((s, k)) or s); own = [sum((translate.own(store.paper(p['id']))[j] for p in P), []) for j in (0, 1)]
    if lang.EN[0] and any(translate.stray(s, own) for s, k in S if k == 'said'):               # findings written while the window was in Chinese
        try: H = translate.into(S, True, P[0]['id'], own) if n <= 40 and store.get('engine', '') else None
        except translate.Untranslated as e: H = None; bad.append(str(e).split('。AI')[0])
        if H: translate.walk(P, lambda s, k: H.get(s, s))
        else: bad.append('有些结论当初是用中文写的，这份清单里照原样放着，没有翻译')
    lead = f'<p>共 {len(P)} 篇论文、{n} 条疑点' + (f'，其中 {un} 条<strong>还没有人核对</strong>' if un else '，都已经由人核对过') + '。</p>' + '<ul>' + ''.join(f'<li><strong>{l}</strong>：{t}</li>' for l, t in zip(LV, MEAN) if any(f['level'] == l for p in P for f in p['findings'])) + '</ul>'; h = os.path.join(d, lang.T('疑点清单.html')); open(h, 'w', encoding='utf-8').write(page(P, '论文疑点清单', head=lead))
    if 'pdf' in parts and not report.to_pdf(h, os.path.join(d, lang.T('疑点清单.pdf'))): bad.append('没有生成 PDF，可以打开网页版自己打印')
    if 'html' not in parts and not bad: os.remove(h)
    if 'xlsx' in parts:
        R = ['级别 论文 期刊 DOI 异常 说明 位置 论文怎么说 其他解释 影响 要作者提供 我的判断 备注 证据'.split()]
        for f, p in sorted(((f, p) for p in P for f in p['findings']), key=lambda t: LV.index(t[0]['level'])): b = f['body']; R.append([f['level'], p['title'], p['journal'], p['doi'], f['title'], b['what'], b['where'], b['paper_says'], b['other_explanation'], b['affects'], b['ask_author'], {'yes': '确认'}.get(f['mine'], '没有核对'), f['note'], '\n'.join(e['id'] + (': ' if lang.EN[0] else '：') + e['text'] for e in f['evidence'])[:3000]])
        xlsx(os.path.join(d, lang.T('疑点清单.xlsx')), {'疑点清单': (R, [7, 40, 20, 26, 34, 50, 36, 40, 40, 34, 34, 10, 20, 60])})
    if 'py' in parts:
        for p in P:
            for f in p['findings']:
                for e in f['evidence']:
                    for x, t in (e.get('scripts') or {}).items(): os.makedirs(os.path.join(d, D('复现脚本')), exist_ok=True); open(os.path.join(d, D('复现脚本'), lang.T(f'论文{p["id"]}_结论{f["id"]}_{e["id"]}.{x}')), 'w', encoding='utf-8').write(t)
    out = sorted(os.listdir(d))
    if 'zip' in parts: shutil.make_archive(d, 'zip', d)
    return dict(path=d, files=out, zip=d + '.zip' if 'zip' in parts else '', papers=len(P), findings=n, note=bad)
