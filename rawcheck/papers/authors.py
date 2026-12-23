"""Who the corresponding authors are, read from the paper itself: the sentence that says so, the addresses next to it, and the marks after the names.
A name counts only if it is one of the paper's authors; when nothing fits, nothing is returned."""
import re, unicodedata

MAIL = re.compile(r'(?:(?<=\()[\w.]+ )?[A-Za-z0-9][\w.+-]*\s?@\s?[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,6}\b')
SAY = [re.compile(p, re.I) for p in (
    r'correspondence\s+and\s+requests?\s+for\s+(?:materials|reprints)',
    r'to\s+whom\s+(?:all\s+)?correspondence\s+(?:should|may|can)\s+be\s+addressed',
    r'(?:address\s+)?correspondence\s*(?:should\s+be\s+(?:addressed|sent|directed)\s+)?(?:to\b|:)',
    r'\(?corresponding\s+authors?\b',
    r'authors?\s+(?:to\s+whom|for)\s+correspondence',
    r'lead\s+contacts?\b',
    r'通\s*[讯信]\s*(?:作\s*者|联系人)')]
FOOT = re.compile(r'(?:^|[\n*✉†‡§\s])e-?\s?mails?(?:\s+address(?:es)?)?\s*:', re.I)
END = re.compile(r'reprints\s+and\s+permission|peer\s+review\s+information|publisher.s\s+note|open\s+access\s+this|additional\s+information|received\s*:|these\s+authors?\s+contributed|digital\s+object|©|\babstract\b|\n\s*authors\s*\n|supplementary\s+information|keywords|manuscript\s+received|color\s+versions|https?://doi|\breferences\b|bibliography|\backnowledge?ments?\b|(?:is|are)\s+(?:also\s+)?with\s+the\b|\bis\s+with\b', re.I)


def plain(s):
    """letters only, without accents"""
    s = unicodedata.normalize('NFKD', s.replace('ß', 'ss').replace('ø', 'o').replace('Ø', 'O').replace('ł', 'l').replace('ı', 'i')); return ''.join(c for c in s if not unicodedata.combining(c))


def parts(name):
    """(given names, family name), lower case; 'Wang, Kang L.' and 'K.L. Wang' both work"""
    n = plain(name).strip()
    if ',' in n: a, b = n.split(',', 1); n = b.strip() + ' ' + a.strip()
    w = [x for x in re.split(r'[\s.\-‐‑–’\']+', n) if x and x.lower() not in ('jr', 'sr', 'ii', 'iii', 'phd', 'md')]
    return [x.lower() for x in w[:-1]], w[-1].lower() if w else ''


def in_text(name, t):
    """Is this person named in the text, in full or as 'K. L. Wang'?"""
    g, f = parts(name)
    if len(f) < 2 or not g: return name in t if re.search('[一-鿿]', name) else False
    s = r'[\s.,\-‐‑–\d*✉†‡§#]{0,4}'; full = s.join(map(re.escape, [*g, f])); short = s.join([re.escape(x[0]) + r'(?:' + re.escape(x[1:]) + ')?' for x in g] + [re.escape(f)]); rev = re.escape(f) + s + s.join(map(re.escape, g)); u = plain(t).lower()
    if len(g) > 1 and len(g[0]) > 1 and re.search(rf'(?<![a-z]){re.escape(g[0])}\s+{re.escape(f)}(?![a-z])', u): return True
    return bool(re.search(rf'(?<![a-z]){full}(?![a-z])|(?<![a-z]){rev}(?![a-z])', u)) or bool(re.search(rf'(?<![a-z]){short}(?![a-z])', u))


def initials(name): g, f = parts(name); return ''.join(x[0] for x in g) + f[:1]


def syl(q, j):
    """Can these two or three letters be the first letters of the syllables of this given name?"""
    if not 1 < len(q) < 4 or q[0] != j[:1]: return False
    k = 0
    for c in q[1:]:
        k = j.find(c, k + 1)
        if k < 0: return False
    return True


def by_mail(mail, names):
    """The one author whose name the address is made from, or None."""
    loc = re.sub(r'[^a-z]', '', plain(mail.split('@')[0]).lower()); B = []
    for n in names:
        g, f = parts(n)
        if not f or not loc: continue
        j = ''.join(g); i = ''.join(x[0] for x in g); s = 0
        if loc in (j + f, f + j): s = 10
        elif loc in (i + f, f + i): s = 9
        elif g and loc in (g[0] + f, f + g[0], g[0][0] + f, f + g[0][0]): s = 8
        elif g and loc in (g[0] + f[:1], j + f[:1]) and len(g[0]) > 2: s = 6
        elif len(f) > 2 and loc.startswith(i + f): s = 7
        elif g and len(f) > 1 and (loc.startswith(f) or loc.endswith(f)) and syl(loc[len(f):] if loc.startswith(f) else loc[:-len(f)], j): s = 6
        elif len(f) > 3 and f in loc and any(loc.replace(f, '', 1).startswith(x[0]) or loc.replace(f, '', 1).endswith(x[0]) for x in g): s = 6
        elif len(f) > 3 and loc == f: s = 5
        elif len(j) > 4 and j in loc: s = 5
        elif len(f) > 4 and f in loc: s = 4
        elif len(loc) < 5 and loc == i + f[:1]: s = 3
        if s: B.append((s, n))
    B.sort(key=lambda t: -t[0]); return B[0][1] if B and (len(B) == 1 or B[0][0] > B[1][0]) else None


def window(t, i, size=520):
    x = t[i:i + size]; e = END.search(x, 25); return x[:e.start()] if e else x


MARKS = '*✉†‡¶§#'
def marked(t, names, mark):
    """Authors whose name in the author list is followed by this mark, after at most a few letters and digits for the institutions."""
    u = (t if mark == '✉' else plain(t)).lower(); s = r'[\s.,\-‐‑–]{0,3}'; hit = []; tail = rf'[\s\d,.†‡§#¶]{{0,6}}(?:[a-z][\s\d,.†‡§#¶]{{1,3}}){{0,4}}{re.escape(mark)}' + (r'(?![a-z])' if mark.isalpha() else '')
    if mark.isalpha(): tail = r'\s?(?:[a-z\d]\s?,\s?){1,4}' + re.escape(mark) + r'(?![a-z])'                      # an Elsevier star that the PDF stores as a letter
    for n in names:
        g, f = parts(n)
        if g and f and (re.search(rf'(?<![a-z]){s.join(map(re.escape, [*g, f]))}{tail}', u) or re.search(rf'(?<![a-z]){s.join([re.escape(x[0]) for x in g] + [re.escape(f)])}{tail}', u)): hit.append(n)
    return hit


def find(pages, names):
    """pages: text of each page of the article. Returns dict(names, mails, page, quote, how) or None."""
    pages = [re.sub('[∗⁎＊﹡]', '*', (p or '').replace('\r', '').replace('￾', '-')) for p in pages]; names = [n for n in dict.fromkeys(names) if n]
    if not pages: return None
    order = list(dict.fromkeys([0, 1, *range(len(pages) - 1, 1, -1)])); order = [k for k in order if k < len(pages)]; best = None
    for k in order:
        t = pages[k]
        if k and re.search(r'corresponding\s+author\(s\)|nature\s+(?:portfolio|research)\s*\|?\s*reporting\s+summary', t[:700], re.I): continue                    # forms bound to the article, not the article
        spots = [(m.start(), m.end(), 'say') for p in SAY for m in p.finditer(t)] + ([(m.start(), m.end(), 'mail') for m in FOOT.finditer(t)] if k < 2 or k == len(pages) - 1 else [])
        for i, e, how in sorted(spots, key=lambda s: (s[2] != 'say', s[0])):
            w = window(t, i, 1900 if re.match(r'corresponding\s+authors\s*\n', t[i:i + 40], re.I) else 520); said = t[i:e]; after = t[e:i + len(w)]; many = bool(re.match(r'\(?s\)?', after)) and after[:1].lower() in 's(' or 'authors' in said.lower(); shut = t[max(0, i - 2):i + 1].count('(') and ')' in after
            if shut: after = after[:after.index(')')]; w = t[i:e] + after                                    # IEEE: (Corresponding author: A. Name.)
            lead = re.split(r'@|\(|\be-?\s?mails?\b|\n\s*\n|(?<=[a-z]{2})\.\s+(?=[A-Z])', after, maxsplit=1, flags=re.I)[0]
            M = list(dict.fromkeys(re.sub(r'\s', '_' if ' ' in m.split('@')[0] else '', m) for m in MAIL.findall(w))); hit = [n for n in names if how == 'say' and in_text(n, after if many or shut else lead)]; sure = bool(hit)
            if how == 'mail' and not M: continue
            if not sure or many:
                for c in re.findall(r'\(\s*((?:[A-Z]\s?[.\-‐]\s?){1,5}[A-Z]?\.?)\s*\)', w):                 # Science: address (K.L.W.)
                    q = re.sub(r'[^a-z]', '', c.lower()); same = [n for n in names if initials(n) == q]
                    if len(same) == 1 and same[0] not in hit: hit.append(same[0])
                for m in M:
                    n = by_mail(m, names)
                    if n and n not in hit: hit.append(n)
            star = any(c in t[max(0, i - 3):i + 1] for c in '*✉†')
            b = re.search(r'([' + MARKS + r'])\s*$', t[max(0, i - 3):i]) or re.search(r'(?:^|\n)\s*([a-z])\s+$', t[max(0, i - 4):i])           # the mark this line explains
            if b and not sure and how == 'say':
                x = marked(t, names, b[1])
                if 0 < len(x) <= 8: hit = x; sure = True
            if not M and not hit: continue
            if how == 'mail' and len(M) > 1 and re.search(r'\b(?:univ|dep|inst|school|college|laborator)', w[w.find('@'):w.rfind('@')], re.I): hit = []                # a list of who works where, not of whom to write to
            if how == 'mail' and not star and (len(hit) > 3 or len(hit) * 2 > len(names)): hit = []                   # conference papers print everybody's address
            if how == 'say' and not many and not sure and len(hit) > 1 and re.search(r'e-?mail\s+addresses', w, re.I): hit = marked(t, names, '*')       # Elsevier lists everybody after "Corresponding author."
            firm = how == 'say' or star or bool(hit) and k < 2 and set(hit) <= set(marked(pages[0], names, '*'))                             # an address alone does not say that its owner is the corresponding author
            if not firm and sum(1 for x in spots if x[2] == 'mail') > 1: hit = []
            if len(hit) > 8: hit = []
            q = re.sub(r'\s+', ' ', w).strip(); score = (len(hit) > 0, firm, how == 'say', sure, star, -abs(k))
            if (hit or M) and (best is None or score > best[0]): best = (score, dict(names=[n for n in names if n in hit], mails=M[:8], page=k + 1, quote=q[:420], how=how, firm=firm, left=[m for m in M if hit and not by_mail(m, hit)] if how == 'mail' or many else []))
        if best and best[0][0] and best[0][2]: break
    if best is None or not best[1]['names'] or not best[1]['firm']:                                                               # a star or an envelope after the name, explained on the same page
        for k in order[:2]:
            t = pages[k]; legend = re.search(r'([*✉])\s*(?:to\s+whom\s+)?(?:corresponding|correspondence|e-?mail)', t, re.I)
            if not legend: continue
            hit = marked(t, names, legend[1])
            if 0 < len(hit) <= 8: a = max(0, legend.start() - 20); return dict(names=hit, mails=(best[1]['mails'] if best else []), page=k + 1, quote=re.sub(r'\s+', ' ', t[a:a + 260]).strip(), how='mark', firm=True, left=[])
    return best[1] if best else None


def picture(path, page, quote):
    """The place in the paper where it says so, as a picture with a frame around it (PNG bytes)."""
    import io
    import pypdfium2 as P
    from PIL import ImageDraw
    d = P.PdfDocument(path); p = d[page - 1]; t = p.get_textpage(); z = 2.0; W, H = p.get_size(); box = None
    for n in (150, 60, 34, 18):
        k = re.sub(r'\s+', ' ', quote)[:n].strip()
        for s in (k, k.split(' ', 1)[-1]):
            f = t.search(s, match_case=False) if len(s) > 6 else None; r = f.get_next() if f else None
            if r:
                R = [t.get_rect(i) for i in range(t.count_rects(*r))] or [t.get_charbox(r[0])]
                K = [R[0]]                                                              # grow from the first piece: only the lines that belong together, not another column
                for x in R[1:]:
                    if min(k[1] for k in K) - x[3] < 14 and x[1] - max(k[3] for k in K) < 14 and x[0] < max(k[2] for k in K) + 14 and x[2] > min(k[0] for k in K) - 14: K.append(x)
                R = K
                box = [min(x[0] for x in R), min(x[1] for x in R), max(x[2] for x in R), max(x[3] for x in R)]; break
        if box: break
    im = p.render(scale=z).to_pil().convert('RGB')
    if box:
        a = [box[0] * z - 6, (H - box[3]) * z - 6, box[2] * z + 6, (H - box[1]) * z + 8]; ImageDraw.Draw(im).rectangle(a, outline=(219, 169, 44), width=4); y = max(0, int(a[1] - 150)); im = im.crop((0, y, im.width, min(im.height, int(a[3] + 170))))
    o = io.BytesIO(); im.save(o, 'PNG'); t.close(); d.close(); return o.getvalue()
