"""Text of Word files and of the scripts that come with a paper. Scripts are only read, never run."""
import os, re, zipfile
WORD = ('docx', 'docm', 'md', 'rst'); CODE = ('py', 'ipynb', 'm', 'r', 'rmd', 'jl')
ext = lambda p: p.lower().rsplit('.', 1)[-1] if '.' in os.path.basename(p) else ''
def read_word(p, name):
    """Paragraphs in order, cut into parts of about 3000 characters (Word knows no fixed pages), and the tables: ([text], [(file, place, [[text]])])"""
    if ext(p) in ('md', 'rst'): return parts(open(p, encoding='utf-8', errors='replace').read(3_000_000)), []
    from lxml import etree; w = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'; math = '{http://schemas.openxmlformats.org/officeDocument/2006/math}t'; safe = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False); L, T = [], []
    def text(e): return ''.join(q.text or '' if q.tag in (w + 't', math) else '\t' if q.tag == w + 'tab' else '\n' if q.tag in (w + 'br', w + 'cr') else '' for q in e.iter())
    with zipfile.ZipFile(p) as z:
        for n in ['word/document.xml', *(x for x in ('word/footnotes.xml', 'word/endnotes.xml') if x in z.namelist())]:
            if z.getinfo(n).file_size > 200e6: raise ValueError('文件太大')
            root = etree.fromstring(z.read(n), safe)
            for e in root.iter(w + 'p', w + 'tbl'):
                if e.tag == w + 'tbl':
                    G = [[text(c).strip() for c in r.iterchildren(w + 'tc')] for r in e.iterchildren(w + 'tr')]
                    if len(G) >= 2 and max(map(len, G)) >= 2: T.append((name, f'表{len(T) + 1}', G)); L.append(f'〔表{len(T)}〕' + '\n' + '\n'.join('\t'.join(r) for r in G[:60]))
                elif not any(a.tag == w + 'tbl' for a in e.iterancestors()): L.append(text(e))
    return parts('\n'.join(L)), T
def parts(s, n=3000):
    out = []; k = 0
    for l in s.splitlines(True):
        if not out or k + len(l) > n and k: out.append(''); k = 0
        out[-1] += l; k += len(l)
    return out or ['']
RAND = re.compile(r'\b(?:np|numpy)\.random\b|\bdefault_rng\b|\bRandomState\b|\brandom\.(?:seed|random|gauss|uniform|normalvariate|randint)\b|\brandn?\s*\(|\brand[ip]\w*\s*\(|\brng\s*\(|\bnormrnd\b|\bawgn\s*\(|\bset\.seed\b|\br(?:norm|unif|exp)\s*\(|\bjitter\s*\(')
SHOW = re.compile(r'\bplt\.|\bplot\w*\s*\(|\bscatter\w*\s*\(|\berrorbar\s*\(|\bfill_between\b|\bgg?plot\b|\bsavefig\b|\bfigure\b|\bto_(?:csv|excel)\b|\bxlswrite\b|\bwrite(?:table|matrix|cell|\.csv|\.xlsx)\b|\bsavetxt\b')
def read_code(p):
    """The text of a script, in parts with line numbers, and the lines that draw random numbers in a script that also plots or writes tables: ([text], [(line, text)])"""
    if os.path.getsize(p) > 20e6: raise ValueError('文件太大')
    s = open(p, encoding='utf-8', errors='replace').read()
    if ext(p) == 'ipynb':
        import json; J = json.loads(s); s = '\n\n'.join(f'# ---- cell {i + 1}\n' + ''.join(c.get('source') or []) for i, c in enumerate(J.get('cells') or []) if c.get('cell_type') == 'code')
    L = s.splitlines(); mark = '%' if ext(p) == 'm' else '#'; hit = [(i + 1, l.strip()[:160]) for i, l in enumerate(L) if RAND.search(l.split(mark)[0])]
    return parts('\n'.join(f'{i + 1}\t{l[:400]}' for i, l in enumerate(L))), hit if SHOW.search(s) else []
