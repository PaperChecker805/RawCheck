"""Puts the demo data into the page. Run demo/make_demo.py first."""
import csv, datetime, json, os, re
import numpy as np
import cases, channels
S = os.path.dirname(os.path.abspath(__file__)); H = os.path.join(S, '..', 'docs'); D = os.path.join(S, '..', 'demo')      # S: sources, H: the finished site, which GitHub Pages takes from docs/
T = lambda f: list(csv.reader(open(os.path.join(D, f), encoding='utf-8')))[1:]
C = lambda f, i: np.array([float(r[i]) for r in T(f)]); n = lambda a, k=4: [round(float(v), k) for v in a]
y = C('1_seeded_numpy.csv', 1); X = np.linspace(-1, 1, 60); V = np.vander(X, 5)
def fit(seed):                                              # best smooth curve + this seed's numbers
    z = np.random.RandomState(seed).randn(60); M = np.column_stack([V, z]); F = M @ np.linalg.lstsq(M, y, rcond=None)[0]; r = y - V @ np.linalg.lstsq(V, y, rcond=None)[0]; q = z - V @ np.linalg.lstsq(V, z, rcond=None)[0]
    return abs(float(np.corrcoef(r, q)[0, 1])), V @ np.linalg.lstsq(V, y, rcond=None)[0] + q * r.std() / q.std()
seeds = [3, 17, 88, 141, 256, 404, 777, 912, 1203, 1555, 1808, 2024]
d = dict(y=n(y), seeds=[dict(s=s, r=round(fit(s)[0], 3), z=n(fit(s)[1])) for s in seeds], xl=[r[1] for r in T('2_seeded_excel.csv')[:8]], a=n(C('3_copied.csv', 1)), b=n(C('3_copied.csv', 2)), c=n(C('4_scaled.csv', 1)), d=n(C('4_scaled.csv', 2)), rep=[n(map(float, r[1:])) for r in T('5_replicates.csv')], typed=[int(r[1][-1]) for r in T('6_typed.csv')], curve=n(C('7_curve_points.csv', 1), 3))
# One address per language, so search engines index both. Edit template.html, cases.py and channels.py, not the output.
SITE = 'https://paperchecker805.github.io/RawCheck/'
P = dict(
    en=dict(path='', lang='en', title='RawCheck: check whether the data in a research paper adds up', desc='RawCheck is a free Windows tool that checks research papers and their source data for copied, scaled, software-generated or made-up numbers, and shows the evidence.'),
    zh=dict(path='zh/', lang='zh-CN', title='RawCheck 论文数据核查工具：检查论文数据对不对得上', desc='RawCheck 是一个免费的 Windows 论文数据核查工具：读论文 PDF 和源数据，找出复制粘贴、按比例放大、软件生成、随手编造的数据，并列出证据。'))
C2 = dict(
    en=dict(path='cases/', lang='en', title='Case library: what odd data in a paper looks like | RawCheck', desc='Common ways the data in a research paper goes wrong: random numbers, copies, shuffled or scaled columns, typed numbers. What is odd, what else could explain it, and how to check it yourself.'),
    zh=dict(path='zh/cases/', lang='zh-CN', title='案例库：论文数据出问题时，长什么样 | RawCheck', desc='论文数据的常见问题：随机数、复制粘贴、打乱顺序、乘系数、随手编数。每一种都写了哪里不对、还有什么别的可能、自己怎么核对。'))
C3 = dict(
    en=dict(path='channels/', lang='en', title='Where to report problems in research papers | RawCheck', desc='Official contacts for reporting data problems in research papers: funders, universities, institutes, journals and publishers, with what to prepare and whether anonymous reports are accepted.'),
    zh=dict(path='zh/channels/', lang='zh-CN', title='举报渠道：论文数据有问题，找谁反映 | RawCheck', desc='论文数据有问题时的官方举报渠道：基金委、科技部、高校、中科院研究所、期刊和出版社，写明要准备什么、能不能匿名、出处和核对日期。'))
page = open(os.path.join(S, 'template.html'), encoding='utf-8').read().replace('/*DATA*/null', json.dumps(d))
style = re.search(r'<style>(.*?)</style>', page, re.S)[1]; header = re.search(r'<header>.*?</header>', page, re.S)[0]; footer = re.search(r'<footer>.*?</footer>', page, re.S)[0]
def sub_page(k, mod):                                      # same head, header and footer as the front page
    return f'<!doctype html>\n<html lang="{{{{LANG}}}}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n{{{{HEAD}}}}\n<style>{style}{mod.CSS}</style></head><body><div class="w">\n{header}\n{mod.page(k)}\n{footer}</div></body></html>\n'
AUTO = '''<script>(() => { let c; try { c = localStorage.getItem('lang') } catch {} const z = new URL('ZH', location.href); if (!c) c = document.referrer.split(/[?#]/)[0] === z.href ? 'en' : navigator.language || ''; if (c.toLowerCase().startsWith('zh')) { z.search = location.search; z.hash = location.hash; location.replace(z) } })()</script>
'''
def write(k, P, page, app):
    m = P[k]; root = '../' * m['path'].count('/'); url = SITE + m['path']; o = 'zh' if k == 'en' else 'en'; home = root + ('zh/' if k == 'zh' else '') or './'
    alt = ''.join(f'<link rel="alternate" hreflang="{h}" href="{SITE}{P[q]["path"]}">\n' for h, q in (('en', 'en'), ('zh', 'zh'), ('x-default', 'en')))
    ld = {'@context': 'https://schema.org', '@type': 'SoftwareApplication', 'name': 'RawCheck', 'url': url, 'description': m['desc'], 'inLanguage': m['lang'], 'applicationCategory': 'UtilitiesApplication', 'operatingSystem': 'Windows 10, Windows 11', 'image': SITE + 'share.png', 'sameAs': 'https://github.com/PaperChecker805/RawCheck', 'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'USD'}} if app else {'@context': 'https://schema.org', '@type': 'WebPage', 'name': m['title'], 'url': url, 'description': m['desc'], 'inLanguage': m['lang']}
    # The addresses without zh/ choose by the language of the browser, unless the reader has chosen or has just come from the Chinese page. A link to a zh/ page stays Chinese for everyone.
    auto = '' if k == 'zh' else AUTO.replace('ZH', root + P['zh']['path'])
    head = f"""{auto}<title>{m['title']}</title><meta name="description" content="{m['desc']}">
<link rel="canonical" href="{url}">
{alt}<link rel="icon" href="{root}logo.svg">
<meta property="og:type" content="website"><meta property="og:site_name" content="RawCheck"><meta property="og:title" content="{m['title']}"><meta property="og:description" content="{m['desc']}"><meta property="og:url" content="{url}"><meta property="og:image" content="{SITE}share.png"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta property="og:locale" content="{'zh_CN' if k == 'zh' else 'en_US'}"><meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>"""
    t = re.sub(rf'<span class="{o}">.*?</span>', '', page, flags=re.S); t = re.sub(rf'<span class="{k}">(.*?)</span>', r'\1', t, flags=re.S)
    switch = f'<a href="{root}{P[o]["path"]}" hreflang="{o}" lang="{o}" onclick="try{{localStorage.lang=this.lang}}catch{{}}">{"中文" if k == "en" else "English"}</a>'
    for a, v in (('{{LANG}}', m['lang']), ('{{HEAD}}', head), ('{{ROOT}}', root), ('{{HOME}}', home), ('{{REPO}}', 'https://github.com/PaperChecker805/RawCheck' + ('#选哪一个' if k == 'zh' else '/blob/main/README.en.md#which-one-to-take')), ('{{SWITCH}}', switch)): t = t.replace(a, v)
    os.makedirs(os.path.join(H, m['path']), exist_ok=True); open(os.path.join(H, m['path'], 'index.html'), 'w', encoding='utf-8', newline='\n').write(t)
for k in P: write(k, P, page, True); write(k, C2, sub_page(k, cases), False); write(k, C3, sub_page(k, channels), False)
today = datetime.date.today().isoformat()
# what the program reads once a day to see whether there is a newer version
import sys; sys.path.insert(0, os.path.join(S, '..')); from rawcheck.version import VERSION, notes
L = [x[2:].strip().replace('`', '') for x in notes().split('\n') if x.startswith('- ')]; zh = [x for x in L if re.search('[一-鿿]', re.sub('"[^"]*"', '', x))]; json.dump(dict(version=VERSION, date=today, zh=zh, en=[x for x in L if x not in zh]), open(os.path.join(H, 'version.json'), 'w', encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1)
open(os.path.join(H, 'sitemap.xml'), 'w', encoding='utf-8', newline='\n').write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + ''.join(f'<url><loc>{SITE}{m["path"]}</loc><lastmod>{today}</lastmod></url>\n' for Q in (P, C2, C3) for m in Q.values()) + '</urlset>\n')
print([(s['s'], s['r']) for s in d['seeds']])
