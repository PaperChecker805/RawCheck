"""Turn the files of one paper into number columns, printed tables, page text and page pictures. No fixed paths, no external programs except Windows' own tar."""
import os, re, shutil, subprocess, sys, tarfile, zipfile, gzip
import numpy as np
import tabread, readers
from words import WORD, CODE, read_word, read_code
from checks import Col
TABLE = ('xlsx', 'xlsm', 'csv', 'txt', 'dat', 'tsv', 'xy', 'xls', 'npy', 'npz', 'mat', 'h5', 'hdf5', *readers.EXT); PACK = ('zip', 'rar', '7z', 'tar', 'gz', 'tgz')
ext = lambda p: p.lower().rsplit('.', 1)[-1] if '.' in os.path.basename(p) else ''
def unpack(p, out, depth=0):
    """Extract into out. Returns the files inside, nested archives included."""
    os.makedirs(out, exist_ok=True); e = ext(p)
    if e == 'zip':
        with zipfile.ZipFile(p) as z:
            for i in z.infolist():
                if i.is_dir() or i.file_size > 3e9: continue
                n = i.filename
                if not i.flag_bits & 0x800:                                          # old zips carry Chinese names in GBK
                    try: n = n.encode('cp437').decode('gbk')
                    except (UnicodeEncodeError, UnicodeDecodeError): pass
                q = os.path.normpath(os.path.join(out, *[re.sub(r'[<>:"|?*\x00-\x1f]', '_', s).strip(' .')[:90] for s in re.split(r'[\\/]', n) if s not in ('', '.', '..')]))
                if not q.startswith(os.path.normpath(out)): continue
                os.makedirs(os.path.dirname(q), exist_ok=True)
                with z.open(i) as a, open(q, 'wb') as b: shutil.copyfileobj(a, b)
    elif e in ('tar', 'tgz') or p.lower().endswith('.tar.gz'):
        with tarfile.open(p) as t: t.extractall(out, filter='data')
    elif e == 'gz':
        with gzip.open(p) as a, open(os.path.join(out, os.path.basename(p)[:-3]), 'wb') as b: shutil.copyfileobj(a, b)
    else:                                                                            # rar and 7z: tar.exe that comes with Windows 10 and later reads both; elsewhere the same program is called bsdtar
        t = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'tar.exe') if sys.platform == 'win32' else shutil.which('bsdtar')
        if not t: raise ValueError('rar 和 7z 要先装 bsdtar（libarchive-tools）才能打开')
        r = subprocess.run([t, '-xf', p, '-C', out], capture_output=True, creationflags=0x08000000 if sys.platform == 'win32' else 0)
        if r.returncode: raise ValueError('压缩包打不开')
    L = []
    for d, _, fs in os.walk(out):
        for f in fs:
            q = os.path.join(d, f)
            if ext(f) in PACK and depth < 2:
                try: L += unpack(q, q + '_', depth + 1)
                except Exception: L.append(q)
            elif '__MACOSX' not in q and not f.startswith(('._', '~$')) and q not in L: L.append(q)
    return list(dict.fromkeys(L))

def comma(path):
    """Text tables that write 3,14 for 3.14."""
    b = open(path, 'rb').read(200000); s = b.decode('utf-16' if b[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8', 'replace'); L = [l for l in s.splitlines() if l.strip()][3:200]
    return bool(L) and sum(bool(re.search(r'(^|[\t; ])-?\d+,\d+(E[+-]?\d+)?($|[\t; ])', l)) and not re.search(r'\d\.\d', l) and ('\t' in l or ';' in l) for l in L) > .6 * len(L)
NOTES = {}                                                                          # (file, sheet) -> text cells, kept for the AI to read
def read_table(p, name):
    e = ext(p)
    if e in ('csv', 'txt', 'dat', 'tsv', 'xy'):
        if comma(p):
            b = open(p, 'rb').read(); s = b.decode('utf-16' if b[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8', 'replace'); q = p + '.point.txt'; open(q, 'w', encoding='utf-8').write(re.sub(r'(?<=\d),(?=\d)', '.', s)); R = tabread.text(q); os.remove(q)
        else: R = tabread.text(p)
    else: R = tabread.xlsx(p) if e in ('xlsx', 'xlsm') else readers.read(p) if e in readers.EXT else tabread.other(p, e)
    out = []; arr = e in ('mat', 'npy', 'npz', 'h5', 'hdf5')
    for sh, D in (R or {}).items():
        head = {}; line = {}; NOTES[(name, '' if sh == '(text)' else sh)] = D['txt'][:6000]
        for i, j, t in D['txt']: head.setdefault(j, []).append((i, t)); line.setdefault(i, []).append((j, t))
        for c, (r, v) in sorted(D['num'].items()):
            ok = np.isfinite(v); r, v = np.asarray(r)[ok][:600000], np.asarray(v)[ok][:600000]
            if len(v) < 6: continue
            h = [(i, t.strip()) for i, t in head.get(c, []) if i <= r[0] and t.strip()][-1:]; k = Col(name, '' if sh == '(text)' else sh, c, r, v, h[0][1][:60] if h else '', 'array' if arr else 'table'); k.top = above(line, c, r[0], h[0][0] if h else 0); out.append(k)
    return out
def above(line, c, first, own=0):
    """The labels over the column name, such as the sample a pair of columns belongs to. A label written once over several columns stands at the left one. line: {row: [(column, text)]}"""
    out = []
    for i in range(max(1, first - 6), first + 1):
        q = [(j, t.strip()) for j, t in line.get(i, ()) if t.strip()]
        if i != own and len(q) > 1 and (q := [t for j, t in sorted(q, key=lambda z: z[0]) if j <= c]) and q[-1][:40] not in out: out.append(q[-1][:40])
    return ' '.join(out)[:80]

# ---------------------------------------------------------------- PDF
def _pdf():
    import pypdfium2 as P, pypdfium2.raw as R; return P, R
def _paths(page, R, limit=1500000):
    """Every drawn path: (points, kind of each piece, colour, filled or not). Page units, y downwards."""
    from ctypes import byref, c_float, c_uint
    H = page.get_height(); x, y = c_float(), c_float(); n = 0
    def mat(o): m = R.FS_MATRIX(); R.FPDFPageObj_GetMatrix(o, byref(m)); return np.array([[m.a, m.b, 0], [m.c, m.d, 0], [m.e, m.f, 1]])
    def objs(o, M, d):
        nonlocal n; t = R.FPDFPageObj_GetType(o)
        if t == R.FPDF_PAGEOBJ_FORM and d < 6:
            Q = mat(o) @ M
            for i in range(R.FPDFFormObj_CountObjects(o)): yield from objs(R.FPDFFormObj_GetObject(o, i), Q, d + 1)
        elif t == R.FPDF_PAGEOBJ_PATH and n < limit:
            k = R.FPDFPath_CountSegments(o); n += k; A = np.empty((k, 3)); T = np.empty(k, int)
            for i in range(k): s = R.FPDFPath_GetPathSegment(o, i); R.FPDFPathSegment_GetPoint(s, byref(x), byref(y)); A[i] = x.value, y.value, 1; T[i] = R.FPDFPathSegment_GetType(s)
            if not k: return
            Q = (A @ (mat(o) @ M))[:, :2]; Q[:, 1] = H - Q[:, 1]; c = [c_uint() for _ in range(4)]; fill, stroke = c_int_(), c_int_(); R.FPDFPath_GetDrawMode(o, byref(fill), byref(stroke)); (R.FPDFPageObj_GetFillColor if fill.value and not stroke.value else R.FPDFPageObj_GetStrokeColor)(o, *[byref(q) for q in c]); yield Q, T, tuple(q.value for q in c[:3]), bool(fill.value)
    from ctypes import c_int as c_int_
    for i in range(R.FPDFPage_CountObjects(page.raw)): yield from objs(R.FPDFPage_GetObject(page.raw, i), np.eye(3), 0)
def _legs(P):
    """A line that turns back in x (hysteresis loop, cyclic voltammogram), taken apart where it turns; one piece when it only trembles: [(first, last + 1, to the right?)]. [] when it does not look like data."""
    x, y = P.T; w, h = np.ptp(x), np.ptp(y)
    if len(P) < 24 or w < 30 or h < 12: return []
    if np.hypot(*(P[0] - P[-1])) < 1 and np.std(np.hypot((x - (x.max() + x.min()) / 2) / w * 2, (y - (y.max() + y.min()) / 2) / h * 2)) < .02: return []          # a circle or an ellipse
    A = np.column_stack([2 * P, np.ones(len(P))])[[len(P) // 4, len(P) // 2, len(P) * 3 // 4]]; q = (P[[len(P) // 4, len(P) // 2, len(P) * 3 // 4]] ** 2).sum(1)
    if abs(np.linalg.det(A)) > 1e-6:
        c = np.linalg.solve(A, q); rad = np.sqrt(max(c[2] + c[0] ** 2 + c[1] ** 2, 0))
        if rad < 1.2 * max(w, h) and (abs(np.hypot(x - c[0], y - c[1]) - rad) < .01 * rad + .05).mean() > .8: return []          # a slice of a pie chart, an arc
    tol = max(.6, .03 * w); cut = [0]; way = 0; top = 0                                   # top: the furthest point reached in the present direction
    for i in range(1, len(x)):
        if way == 0:
            if abs(x[i] - x[0]) > tol: way = 1 if x[i] > x[0] else -1; top = i
        elif (x[i] - x[top]) * way >= 0: top = i
        elif (x[top] - x[i]) * way > tol: cut.append(top); way = -way; top = i
    cut.append(len(x) - 1); L = [(a, b + 1) for a, b in zip(cut, cut[1:])]
    if len(L) > 60: return []
    good = [(a, b, x[b - 1] > x[a]) for a, b in L if b - a >= 12 and np.ptp(x[a:b]) > 8 and max((np.diff(x[a:b]) >= -1e-3).mean(), (np.diff(x[a:b]) <= 1e-3).mean()) > .85]
    return good if sum(b - a for a, b, _ in good) >= .8 * len(x) else []
def _curves(page, R):
    """(name, points) for lines with 12 or more straight pieces and for runs of small equal marks."""
    marks = {}; runs = []; last = None; j = 0; loops = []
    for Q, T, c, fill in _paths(page, R):
        w, h = np.ptp(Q, 0); k = len(Q)
        if k >= 12 and (T != R.FPDF_SEGMENT_BEZIERTO).mean() > .9 and max(w, h) > 12:
            for a, b in zip(s := [*np.nonzero(T == R.FPDF_SEGMENT_MOVETO)[0].tolist(), k], s[1:]):
                P = Q[a:b]
                if len(P) >= 12 and np.ptp(P[:, 0]) > 8:
                    d = np.diff(P[:, 0])
                    if max((d >= -1e-3).mean(), (d <= 1e-3).mean()) > .98: j += 1; yield f'曲线{j}', P[:, 0], P[:, 1] if d.mean() >= 0 else P[::-1, 1]
                    elif not fill and len(loops) <= 200 and (g := _legs(P)): j += 1; loops.append((j, P, g))
        elif 0 < max(w, h) < 12:
            key = (c, round(w, 1), round(h, 1)); q = ((Q[:, 0].min() + Q[:, 0].max()) / 2, (Q[:, 1].min() + Q[:, 1].max()) / 2); m = marks.setdefault(key, [])
            if m and abs(m[-1][0] - q[0]) + abs(m[-1][1] - q[1]) < 1e-3: continue          # filled and outlined separately: one mark, not two
            m.append(q)
            if key != last: runs.append([]); last = key
            runs[-1].append(q); continue
        last = None
    for n, P, g in loops if len(loops) <= 200 else ():                                  # hundreds of them on one page are a map or a contour plot
        for i, (a, b, right) in enumerate(g): yield f'曲线{n}' + (f' 第{i + 1}段（{"往右" if right else "往左"}）' if len(g) > 1 else ''), P[a:b, 0], P[a:b, 1] if right else P[a:b][::-1, 1]
    for i, P in enumerate([v for v in runs if len(v) >= 6] + [v for v in marks.values() if len(v) >= 24]):
        P = np.array(P); yield f'散点{i + 1} 横坐标', None, P[:, 0]; yield f'散点{i + 1} 纵坐标', None, P[:, 1]
def read_pdf(p, name, tick=lambda f: None):
    P, R = _pdf(); d = P.PdfDocument(p); cols, text = [], []; seen = set()
    try:
        for n in range(len(d)):
            tick(n / len(d)); page = d[n]; t = page.get_textpage(); text.append(t.get_text_range()); t.close()
            for k, x, y in _curves(page, R):
                h = np.round(y[:60], 2).tobytes() + bytes([len(y) % 251])
                if (n, h) not in seen and len(cols) < 6000: seen.add((n, h)); cols.append(Col(name, f'第{n + 1}页', 1, np.arange(1, len(y) + 1), y, k, 'curve'))
            page.close()
        T = []; want = [n for n, s in enumerate(text) if re.search(r'^\s*(Supplementary |Extended Data )?Table\s*\w*[\dIVX]+|^\s*表\s*\d', s, re.M | re.I)][:25]
        if want:
            import pdfplumber
            with pdfplumber.open(p) as q:
                for n in want:
                    try:
                        for i, G in enumerate(q.pages[n].extract_tables() or q.pages[n].extract_tables(dict(vertical_strategy='text', horizontal_strategy='text'))):
                            if len(G) >= 2 and sum(bool(re.search(r'\d', c or '')) for r in G for c in r) >= 2 and max(map(len, G)) >= 2: T.append((name, f'第{n + 1}页 表{i + 1}', G))
                    except Exception: pass
                    q.pages[n].flush_cache() if hasattr(q.pages[n], 'flush_cache') else None
        return cols, T, text
    finally: d.close()
PLACE = dict(左=(0, 0, 50, 100), 右=(50, 0, 100, 100), 上=(0, 0, 100, 50), 下=(0, 50, 100, 100), 中=(25, 25, 75, 75), 左上=(0, 0, 50, 50), 右上=(50, 0, 100, 50), 左下=(0, 50, 50, 100), 右下=(50, 50, 100, 100))
def region(s):
    """'右上' or '50,0,100,40' (left, top, right, bottom in percent of the page) -> four numbers"""
    s = str(s).strip(); k = re.sub(r'[半角侧边部间方的 ]|面', '', s); k = {'上左': '左上', '上右': '右上', '下左': '左下', '下右': '右下'}.get(k, k)
    if k in PLACE: return PLACE[k]
    v = [float(q) for q in re.findall(r'\d*\.\d+|\d+', s)]
    if len(v) != 4: raise ValueError('region 写法不对，应该像 "右上" 或 "50,0,100,40"（左、上、右、下，占页面的百分比）')
    if max(v) <= 1: v = [q * 100 for q in v]
    a, b, c, e = [min(100., q) for q in v]
    if c - a < 3 or e - b < 3: raise ValueError('region 太小或左右、上下写反了，四个数是左、上、右、下，每边至少 3%')
    return a, b, c, e
def picture(p, n, width=1100, part=None):
    """Page n (from 0) as JPEG bytes; part: (left, top, right, bottom) in percent, drawn again in high resolution."""
    import io; P, R = _pdf(); d = P.PdfDocument(p)
    try:
        page = d[n]; W, H = page.get_size(); z = width / W; cut = (0, 0, 0, 0)
        if part: a, b, c, e = part; w, h = W * (c - a) / 100, H * (e - b) / 100; z = min(1568 / max(w, h), 12); cut = (W * a / 100, H * (100 - e) / 100, W * (100 - c) / 100, H * b / 100)          # 1568: larger pictures are made smaller again by the AI services
        if part and page.get_rotation(): z = min(z, 6); im = page.render(scale=z).to_pil().convert('RGB').crop([round(q * z) for q in (cut[0], cut[3], W - cut[2], H - cut[1])])          # cropping while drawing counts from the unturned page
        else: im = page.render(scale=z, crop=cut).to_pil().convert('RGB')
        b = io.BytesIO(); im.save(b, 'JPEG', quality=90 if part else 82); return b.getvalue()
    finally: d.close()

def load(paths, tmp, tick=lambda f, s: None):
    """paths: [(path, shown name)]. Returns columns, printed tables, {pdf: [page text]}, {pdf: path}, [(file, problem)], {Word file: [text]}, {script: ([text], [(line, random numbers)])}"""
    cols, T, text, pdfs, bad, todo, words, code = [], [], {}, {}, [], [], {}, {}
    for p, name in paths:
        if ext(p) in PACK:
            tick(0, f'解压 {name}')
            try: q = os.path.join(tmp, str(len(todo))); todo += [(f, name + ' / ' + os.path.relpath(f, q).replace(os.sep, '/')) for f in unpack(p, q)]
            except Exception as e: bad.append((name, str(e)[:200] or '压缩包打不开'))
        else: todo.append((p, name))
    size = sum(os.path.getsize(p) for p, _ in todo) or 1; done = 0
    for p, name in todo:
        e = ext(p); z = os.path.getsize(p); tick(done / size, f'读 {name[-60:]}')
        try:
            if e == 'pdf': c, t, x = read_pdf(p, name, lambda f: tick((done + f * z) / size, f'读 {name[-60:]}')); cols += c; T += t; text[name] = x; pdfs[name] = p
            elif e in TABLE:
                if z > 400e6: bad.append((name, '超过 400 MB，没有读'))
                else: cols += read_table(p, name)
            elif e in WORD: words[name], t = read_word(p, name); T += t
            elif e in CODE: code[name] = read_code(p)
            elif e in ('doc', 'rtf', 'odt'): bad.append((name, '旧的 Word 格式读不了，另存为 .docx 再加进来'))
            elif e not in ('png', 'jpg', 'jpeg', 'tif', 'tiff', 'gif', 'html', 'htm', 'json', 'xml', 'mp4', 'avi', 'mov', 'ris'): bad.append((name, f'不支持 .{e} 格式'))
        except Exception as x: bad.append((name, f'读不了：{type(x).__name__} {str(x)[:120]}'))
        done += z
    return cols, T, text, pdfs, bad, words, code
