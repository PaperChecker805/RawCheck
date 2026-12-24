"""What each file of a paper is (the article, a supplement, data) and what the paper still lacks."""
import json, os, re
from words import WORD, CODE, read_word
from rawcheck import store
from rawcheck.papers import refs

SI = re.compile(r'suppl?(?!y)|supporting|MOESM|_sm\b|_si\b|\bmmc\d|\bsapp\b|peer.?review|reporting|补充|发表的图|published.?figures', re.I)      # names that publishers give to supplements
USE = {'pdf', 'xlsx', 'xlsm', 'xls', 'csv', 'txt', 'dat', 'tsv', 'xy', 'mat', 'fig', 'npy', 'npz', 'h5', 'hdf5', 'rds', 'rda', 'rdata', 'zip', 'rar', '7z', 'tar', 'gz', 'tgz', *WORD, *CODE}      # what the program can read
MISSING = dict(text='缺正文', data='没有数据表')


def by_name(n):
    """'' when the name alone does not say it."""
    b = os.path.basename(n.replace('\\', '/'))
    e = b.lower().rsplit('.', 1)[-1]
    if e in CODE or e in ('md', 'rst'): return 'code'                                            # scripts and notes: neither text nor data of the paper
    if e not in ('pdf', 'docx', 'docm'): return 'data'
    return 'pdf' if re.fullmatch(r'(正文|Article)(_\d+)?\.pdf', b) else 'si' if SI.search(b) else ''


def front(path, n=3):
    """Text of the first pages, one string per page."""
    if not path.lower().endswith('.pdf'): return read_word(path, '')[0][:n]
    import pypdfium2 as P
    with refs.PDF:
        d = P.PdfDocument(path)
        try: return [d[i].get_textpage().get_text_range().replace('\ufffe', '') for i in range(min(n, len(d)))]
        finally: d.close()


def by_text(T):
    """The article or a supplement, from the first pages. An article may mention its supplement near the top, a supplement names itself first."""
    t = re.sub(r'\s+', ' ', ' '.join(T[:1])).strip(); S = r'(?:supplement(?:ary|al)|supporting)\s+(?:information|materials?|data|figures?|notes?|methods?|text|appendix)'
    if re.match(rf'\W*(?:\S+\s+){{0,6}}?{S}\b', t[:160], re.I) and not re.search(r'cite this|article recommendations', t[:900], re.I): return 'si'
    return 'si' if re.search(rf'{S}\s+(?:for|to)\b', t[:1500], re.I) or re.match(r'\W*(?:\S+\s+){0,12}?(?:reporting summary|peer review (?:file|information)|补充材料|补充信息)', t[:300], re.I) else 'pdf'


def only_abstract(path):
    """A saved web page of a paper behind a paywall: abstract and captions, but no body. It is not the article."""
    H = {re.sub(r'[\d.\s:]+', ' ', x).strip().lower() for t in read_word(path, '')[0] for x in str(t).splitlines() if len(x) < 40}
    return bool(H & {'abstract', '摘要'}) and not H & {'main', 'introduction', 'methods', 'method', 'results', 'materials and methods', 'experimental section', 'results and discussion', 'discussion', '引言', '方法', '结果', '讨论'}


def belongs(T, doi, title):
    """Do these pages belong to the paper? By its DOI, or by the words of its title."""
    t = ' '.join(T); d = (doi or '').lower()
    if d and d in re.sub(r'\s+', '', t).lower(): return True
    w = refs.words(title or ''); return len(w) >= 3 and len(w & refs.words(t[:6000])) >= .8 * len(w)


def sort(pid):
    """Say what the files are that have not been looked at yet."""
    for f in store.rows("select id, name, path from files where paper=? and kind=''", pid):
        k = by_name(f['name'])
        if not k:
            try:
                k = by_text(front(f['path'], 1))
                if k == 'pdf' and f['name'].lower().endswith(('.docx', '.docm')) and only_abstract(f['path']): k = 'si'
            except Exception: k = 'si'                                                   # cannot be read: at least not the article
        store.run('update files set kind=? where id=?', k, f['id'])


def count(pid):
    n = dict(pdf=0, si=0, data=0); n.update({r['kind']: r['n'] for r in store.rows("select kind, count(*) n from files where paper=? and kind<>'' group by kind", pid)}); return n


def update(pid):
    """Write down what the paper lacks: 'text', 'data', both or nothing. Without any file nothing is said, that is a state of its own."""
    p = store.paper(pid)
    if not p: return ''
    sort(pid); n = count(pid); m = json.loads(p['meta'] or '{}'); L = [k for k, no in (('text', not n['pdf'] and not m.get('inside')), ('data', not n['data'])) if no] if sum(n.values()) else []
    v = ' '.join(L); v == p['lack'] or store.put(pid, lack=v); return v


def did(pid):
    """What the basic checks had to work with: 'data' (original data), 'main' and 'si' (figures and tables in the article and in the supplement), 'code' (scripts of the authors). A check of the code itself adds 'code' here, and the list on the left then shows a group for it."""
    n = {r['kind'] for r in store.rows('select distinct kind from files where paper=?', pid)}; v = ' '.join(k for k, on in (('data', 'data' in n), ('main', 'pdf' in n), ('si', 'si' in n)) if on); old = (store.paper(pid) or {}).get('did') or ''; return v + (' code' if 'code' in old.split() else '')


def blocked(p):
    """No letter is written while nobody has read the article: it may say that the numbers are simulated."""
    return 'text' in (p['lack'] or '') and not json.loads(p['meta'] or '{}').get('read')


def catch_up():
    """Papers from before this was recorded."""
    for r in store.rows("select id from papers where id>0 and lack='?'"): update(r['id'])
