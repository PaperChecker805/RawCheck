"""The AI's tools. One Bench holds one paper. Every number the AI reports has to come from here, and carries an evidence number (E1, E2, ...)."""
import ast, json, os, re, tempfile, shutil, time
from collections import defaultdict
import scan, numpy as np, streams as S
import lang
import checks, loader, replay
from checks import Col, letter, short

LEVEL = '强中弱'

FIRM = -10                                                             # log10. Every match confirmed by hand is below -17; one real curve of 21 points came to -5 by luck
class Bench:
    def __init__(self, paths, tick=lambda f, s: None, start=0, state=None):
        self.n = start; self.tick = tick; self.lib = None; self.tmp = tempfile.mkdtemp(prefix='wb_', dir=os.environ.get('WB_TMP') or None); loader.NOTES.clear()
        self.cols, self.printed, self.text, self.pdf, self.bad, self.words, self.code = loader.load(paths, self.tmp, tick); self.notes = dict(loader.NOTES); self.cols = checks.drop_repeats(self.cols); self.sheets = {}; self.by = defaultdict(dict); num = {}
        late = set((state or {}).get('late') or ())                                      # files that came later: their tables are numbered after all the others, so that S3 stays the same table
        for turn in (False, True) if late else (False,):
            for k in self.cols:
                g = (k.file, k.sheet)
                if (k.file in late) != turn: continue
                if g not in num: num[g] = f'S{len(num) + 1}'; self.sheets[num[g]] = g
                s = num[g]; key = letter(k.c) if k.kind != 'curve' else f'#{len(self.by[s]) + 1}'; self.by[s][key] = k; k.u = (s, key)
            for g in self.notes:
                if (g[0] in late) == turn and g not in num and self.notes[g]: num[g] = f'S{len(num) + 1}'; self.sheets[num[g]] = g
        self.tabs = {f'T{i + 1}': t for i, t in enumerate(self.printed)}
        self.W = {f'W{i + 1}': n for i, n in enumerate(self.words)}; self.K = {f'C{i + 1}': n for i, n in enumerate(sorted(self.code, key=lambda n: (not self.code[n][1], n)))}      # Word files; scripts, those that draw random numbers first
        self.P = {f'P{i + 1}': n for i, n in enumerate(self.text)}; self.auto = (state or {}).get('auto'); self.addr = {id(k): '%s!%s' % k.u for k in self.cols}
    def close(self): shutil.rmtree(self.tmp, ignore_errors=True)
    # -------------------------------------------------- addresses
    def col(self, a):
        a = re.sub(r'(#\d+)\s*:\s*(\d+)\s*[:-]\s*(\d+)\s*$', r'\1@\2:\3', str(a)); cut = re.search(r'@(\d+):(\d+)$', a); a = re.sub(r'@.*', '', a)
        m = re.fullmatch(r"\s*(S\d+)\s*!\s*(#\d+|[A-Z]{1,3})(?:(?<!#)(?<!#\d)(?<!#\d\d)(\d+))?(?:\s*:\s*(?:#\d+|[A-Z]{1,3})?(\d+))?\s*", str(a), re.I)
        if not m: raise ValueError(f'地址“{a}”写法不对，应该像 S3!B、S3!B4:B104；PDF 曲线写成 S9!#2 或 S9!#2:5:20（第 5 到 20 点）')
        s, c = m[1].upper(), m[2].upper()
        if s not in self.sheets: raise ValueError(f'没有 {s} 这张表')
        k = self.by[s].get(c)
        if k is None: raise ValueError(f'{s} 里没有数字列 {c}。有的列：{"、".join(list(self.by[s])[:40])}')
        if cut: w = (k.rows >= int(cut[1])) & (k.rows <= int(cut[2])); return k, k.rows[w], k.v[w]
        if not m[3]: return k, k.rows, k.v
        w = (k.rows >= int(m[3])) & (k.rows <= int(m[4] or m[3])); return k, k.rows[w], k.v[w]
    def ev(self, kind, title, text, plots=(), **x): self.n += 1; return dict(id=f'E{self.n}', kind=kind, title=title, text=text, plots=list(plots), **x)
    def name(self, k): s, c = k.u if isinstance(k.u, tuple) else self.where[id(k)]; return f'{s}!{c}'
    # -------------------------------------------------- the whole paper, once, before the AI starts
    def library(self):
        if self.lib is None: self.lib = scan.Library(tick=lambda f: self.tick(f, '准备随机数表'))
        return self.lib
    def _part(self, only): new = self.auto is not None and set(only or ()); return lambda f: not new or f in new or f.split(' / ')[0] in new
    def need(self, only=None, fresh=False):
        """What the search for random numbers needs of this paper, so that several papers can be searched together."""
        if fresh: self.auto = None
        if self.auto is not None and not only or 'rng' not in (os.environ.get('WB_CHECKS') or 'rng').split(','): return [], []
        mine = self._part(only); C = [k for k in self.cols if mine(k.file) and len(k.v) >= 6 and np.ptp(k.v) > 0]; return [k.v[:20000] for k in C], self.repeats(C)
    def base(self, only=None, fresh=False, hits=None):
        """only: names of files that came later. They are compared, and what is known about the others stays. fresh: forget what is known."""
        if fresh: self.auto = None
        if self.auto is not None and not only: return self.auto
        new = self.auto is not None; mine = self._part(only)
        out = []; on = set((os.environ.get('WB_CHECKS') or 'rng,copy,scale,rep,typed,curve').split(',')); lib = self.library() if 'rng' in on and hits is None else None; C = [k for k in self.cols if mine(k.file) and len(k.v) >= 6 and np.ptp(k.v) > 0]; keep = {id(k): k.u for k in self.cols}
        t0 = time.time()
        def left(f):                                                                      # say how long it will take when it takes long
            s = (time.time() - t0) / f * (1 - f) if f > .04 else 0; self.tick(f, f'比对随机数，还要约 {round(s / 60)} 分钟' if s > 90 else '比对随机数')
        H = hits or [] if lib is None else scan.find_all([(i, k.v[:20000]) for i, k in enumerate(C)], lib, log=lambda *a: None, tick=left, groups=self.repeats(C))
        G = defaultdict(list)
        for h in H: G[(C[h['key']].file, C[h['key']].sheet, h['stream'], h['how'] in ('back', 'mean', 'pair') and h['how'])].append(h)
        for (f, s, name, _), L in sorted(G.items(), key=lambda t: min(h['chance'] for h in t[1]))[:60]: out.append(self.random_ev(C, L))
        for c, n in [x for x in self.K.items() if mine(x[1])][:40] if 'rng' in on else []:
            hit = self.code[n][1]
            if hit: out.append(self.ev('脚本', '画图或导出数据的脚本里用到了随机数', f'{c} {n[-80:]}：' + '；'.join(f'第 {i} 行 {t}' for i, t in hit[:8]) + (f'；还有 {len(hit) - 8} 行' if len(hit) > 8 else '') + '。模拟、训练模型、把散点左右错开都会用到随机数，那是正常的。要看这段代码画的是哪张图，论文说那是实测还是模拟。', strength='弱', file=n, sheet='', loc=c, mode='none'))
        self.tick(.9, '查复制、倍数和手打痕迹'); F = checks.run([k for k in self.cols if mine(k.file)], [t for t in self.printed if mine(t[0])], on=on); back = {(k.file, k.sheet): keep[id(k)][0] for k in self.cols}
        for h in F: out.append(self.ev(h['kind'], h['title'], f"{back.get((h['file'], h['sheet']), '')} {h['loc']}。{h['detail']}", h['plots'], strength=h['level'], file=h['file'], sheet=h['sheet'], loc=h['loc'], mode=h['mode'], marks=h.get('marks'), shift=h.get('shift')))
        for k in self.cols: k.u = keep[id(k)]
        self.auto = [*self.auto, *out] if new else out; return out
    def repeats(self, C):
        """Neighbouring columns with the same rows: they may be repeats of one measurement. Lists of positions in C."""
        out = []; run = []
        for i, k in enumerate(C):
            q = C[run[-1]] if run else None
            if q is not None and (k.file, k.sheet, k.kind, len(k.v)) == (q.file, q.sheet, q.kind, len(q.v)) and (k.kind == 'curve' or k.c == q.c + 1 and np.array_equal(k.rows, q.rows)) and len(run) < 12: run.append(i); continue
            len(run) > 1 and out.append(run); run = [i]
        return out + ([run] if len(run) > 1 else [])
    def random_ev(self, C, L, note=''):
        h = L[0]; k = C[h['key']]; how = h['how']; srt = how == 'sorted'; v = scan.undone(h, lambda q: C[q].v); at = k.rows[1:] if how in ('back', 'mean') else k.rows; a, n, st, off = h['first'], h['rows'], h['step'], h['offset']
        place = lambda q: q.u if isinstance(q.u, tuple) else ('', ''); stream = re.sub(r'^(MATLAB \w+) (seed (0|5489)|default)$', r'\1 默认状态', S.base(h['stream'])); i0 = off + (0 if srt else a * st); sheet, c = place(k)
        z = np.asarray(S.get(h['stream'], i0 + n * st), float)[i0::st][:n]; y = v[a:a + n]
        if srt: y, z = np.sort(y), np.sort(z)[::-1 if h['slope'] < 0 else 1]
        r = y - h['slope'] * z; w = min(9, n // 3) | 1; base = np.full(n, r.mean()) if n < 24 or srt else np.convolve(np.pad(r, w // 2, 'edge'), np.ones(w) / w, 'valid'); m = min(n, 160); x = [int(q) for q in (range(1, m + 1) if srt else at[a:a + m])]; line = lambda name, q, **o: dict(name=name, x=x, y=[short(p) for p in q[:m]], **o)
        two = C[h['other']] if how == 'pair' else None; where = f'{sheet}!{c}（{k.name or "无列名"}）' + (f'和 {place(two)[0]}!{place(two)[1]}（{two.name or "无列名"}）' if two else '') + f'第 {int(at[a])}–{int(at[a + n - 1])} 行{note}'
        O = scan.others(h, v if how == 'filter' else y); sel = h.get('at')
        if how == 'filter': fit, z, share, _ = scan.refit(h, v); y, n = y[:len(z)], len(z); base = fit; h = dict(h, slope=1., r=share ** .5); m = min(n, 160); x = x[:m]; t = lang.filtered(where, stream, max(i0, 0) + 1, n, share)
        elif how == 'cut': base = np.full(n, h['intercept']); t = lang.cut(where, stream, i0 + 1, len(sel), n - len(sel), h['r'], [short(e) for e in sorted({y.min(), y.max()}) if (y == e).sum() > 1])
        else: t = lang.match(where, stream, i0 + 1, st, srt, n, h['r'], h['slope']) if how not in ('back', 'mean', 'pair') else lang.worked(how, where, stream, i0 + 1, len(sel or z), h['r'], h.get('c', 0), h.get('k', 0))
        if how == 'pair' and sel: t += lang.left_out(n - len(sel)); y, z, base = y[sel], z[sel], np.full(len(sel), h['intercept']); O = [(q, r_, w_[sel]) for q, r_, w_ in O]; m = min(len(sel), 160); x = [int(q) for q in np.asarray(at)[a:a + n][sel][:m]]
        back = lambda q: np.clip(base + h['slope'] * q, y.min(), y.max()) if how == 'cut' else base + h['slope'] * q
        if '[skip' in h['stream']: t += '程序在这之前还抽过别的随机数，所以整串要错开一点才对得上。'
        P = [line({'back': '相邻两个数相减以后' if h.get('c') == 1 else '减掉上一处的影响以后', 'mean': '论文里相邻两个数的差', 'pair': '论文里两列的差'}.get(how, '论文里的数'), y), line('拟合曲线 + 随机数', back(z))]
        if O: t += lang.swap(O[0][0], [q[1] for q in O], len(O)); q = O[0][2]; P.append(line(f'换成种子 {O[0][0]}', back(q), control=True))
        firm = -25 if how == 'filter' else FIRM; weak = h['chance'] > firm; t += lang.luck(h['chance'], firm) + '。' + ('真的随机数通常对得准得多，只凭这一条不能下结论。' if weak else '')
        try: scripts = replay.scripts(h, k.v, f'{k.file} {k.sheet} {c}', None if two is None else two.v) if len(v) <= 20000 else {}
        except KeyError: scripts = {}
        if len(L) > 1: t += '同一张表里对上同一串的还有：' + '；'.join(f'{place(C[q["key"]])[1]} 列第 {q["offset"] + q["first"] * q["step"] + 1} 个数起，{q["rows"]} 个' for q in L[1:45]) + '。'
        return self.ev('随机数', f'和 {stream} 的随机数{"有点像" if weak else "对上"}', t, P, strength='中' if weak else '强', file=k.file, sheet=k.sheet, loc=f'{sheet}!{c}', mode='overlay', scripts=scripts, how=how, n=len(y))
    def t_figure(self, evidence=(), ask=None):
        """The comparison figure of a finding. Not a tool of the AI: the program calls it after record_finding, with what the AI asked for."""
        import figure
        f, bad = figure.asked(self, evidence, ask) if ask else (None, []); own = f is not None; f = f or figure.draw(self, evidence); return dict(text=('；'.join(bad) + '。' if bad else '') + (('对照图已画好：' if own or not ask else '改用自动画的：') + '；'.join(f'{"ABCD"[i]} {p["t"]}' for i, p in enumerate(f['panels'])) + '。' if f else ''), evidence=[], image=None, figure=f)
    # -------------------------------------------------- tools: each returns dict(text, evidence=[...], image=bytes or None)
    def call(self, name, a):
        try: r = getattr(self, 't_' + name)(**{k: v for k, v in (a or {}).items() if v not in (None, '')})
        except TypeError as e: r = f'参数不对：{e}'
        except Exception as e: r = f'出错：{e}' if isinstance(e, ValueError) else f'出错：{type(e).__name__} {e}'
        return r if isinstance(r, dict) else dict(text=r, evidence=[], image=None)
    def t_overview(self, page=1):
        o = []; L = []
        if page == 1:
            for p, n in self.P.items(): o.append(f'{p}  {n}（{len(self.text[n])} 页）')
            for p, n in self.P.items():
                cap = []
                for i, t in enumerate(self.text[n]):
                    for m in re.finditer(r'^\s*((?:Supplementary |Extended Data )?(?:Fig(?:ure)?|Table)\.?\s*S?\d+[.:|\s][^\n]{8,140})', t, re.M | re.I): cap.append(f'  {p} 第{i + 1}页  {m[1].strip()}')
                o += [f'\n{p} 的图注和表题：'] + cap[:70] + ([f'  …还有 {len(cap) - 70} 条，用 search_paper 查'] if len(cap) > 70 else []) if cap else []
            if self.W: o.append('\nWord 和说明文件（用 read_page 读，page 是第几段）：'); o += [f'{p}  {n[-90:]}（{len(self.words[n])} 段）' for p, n in list(self.W.items())[:30]]
            if self.K: o.append(f'\n脚本（共 {len(self.K)} 个，用 read_page 读，page 是第几段）：'); o += [f'{p}  {n[-90:]}（{len(self.code[n][0])} 段）' + (f'，画图或导出数据时用了随机数：第 {"、".join(str(i) for i, _ in self.code[n][1][:6])} 行' if self.code[n][1] else '') for p, n in list(self.K.items())[:40]]
            if self.bad: o.append('\n没读成的文件：' + '；'.join(f'{n}（{w}）' for n, w in self.bad[:15]))
        K = list(self.sheets.items()); n = 70; o.append(f'\n数据表（共 {len(K)} 张，第 {page} 页）：')
        for s, (f, sh) in K[(page - 1) * n:page * n]:
            q = self.by[s]; cur = q and next(iter(q.values())).kind == 'curve'; h = [f'{c}={k.name[:22]}' for c, k in list(q.items())[:7] if k.name]; o.append(f'{s}  {f[-60:]}{" → " + sh if sh else ""}  {f"PDF 曲线 {len(q)} 条，地址写成 {s}!#1" if cur else f"{len(q)} 列"}，最长 {max([len(k.v) for k in q.values()] or [0])} 行' + (f'  [{", ".join(h)}{" …" if len(q) > 7 else ""}]' if h and not cur else ''))
        if len(K) > page * n: o.append(f'…还有 {len(K) - page * n} 张，用 page={page + 1} 看')
        if page == 1 and self.tabs: back = {v: k for k, v in self.P.items()}; o.append(f'\nPDF 和 Word 里的表格（共 {len(self.tabs)} 张，用 read_table 读，例如 sheet="T1"）：'); o += [f'{t}  {back.get(f, f[-40:])} {place}  {len(G)} 行 × {max(map(len, G))} 列  [{" | ".join(re.sub(chr(92) + "s+", " ", c)[:18] for c in G[0] if c)[:90]}]' for t, (f, place, G) in list(self.tabs.items())[:60]]
        return '\n'.join(o)
    def t_auto_check(self, kind=None):
        A = [e for e in self.base() if not kind or e['kind'] == kind]
        if not A: return '基础检查没有发现异常。' if not kind else f'没有“{kind}”类的结果。'
        A.sort(key=lambda e: LEVEL.index(e.get('strength', '弱'))); return f'共 {len(A)} 条。“强中弱”是数字上有多不寻常，不代表有问题。\n' + '\n'.join(f"{e['id']} [{e['kind']}·{e['strength']}] {e['title']}：{e.get('sheet', '')} {e['text']}"[:520] for e in A[:45]) + (f'\n…其余 {len(A) - 45} 条用 kind 分类看' if len(A) > 45 else '')
    def t_search_paper(self, query, limit=6):
        q = [re.sub(r'\\?\s+', r'\\s*', re.escape(w.strip())) for w in str(query).split('|') if w.strip()]; o = []
        for p, T in self.texts():
            for i, t in enumerate(T):
                e = -1
                for m in re.finditer('|'.join(q), t, re.I):
                    if m.start() < e: continue
                    e = m.end() + 500; o.append((p, i + 1, re.sub(r'\s+', ' ', t[max(0, m.start() - 160):m.end() + 520])))
        o.sort(key=lambda x: not re.match(r'.{0,175}(Fig|Table)', x[2])); return (f'共 {len(o)} 处：\n' + '\n\n'.join(f'{p} 第{i}{"页" if p[0] == "P" else "段"}：…{t}…' for p, i, t in o[:max(1, min(int(limit), 15))])) if o else '没有找到。换个写法试试，比如 Figure 3 / Fig. 3 / Supplementary Fig。' if self.P or self.W or self.K else '这篇没有 PDF 和 Word 文件，查不了文字。'
    def texts(self): return [*((p, self.text[n]) for p, n in self.P.items()), *((p, self.words[n]) for p, n in self.W.items()), *((p, self.code[n][0]) for p, n in self.K.items())]
    def _pdf(self, p):
        p = str(p).upper()
        if p in self.W or p in self.K: raise ValueError(f'{p} 不是 PDF，没有页面图片，用 read_page 读它的文字')
        if p not in self.P: raise ValueError(f'没有 {p}。有的 PDF：{"、".join(f"{a}={b}" for a, b in self.P.items()) or "无"}')
        return self.P[p]
    def t_read_page(self, pdf, page):
        t = dict(self.texts()).get(str(pdf).upper()) or self.text[self._pdf(pdf)]
        if not 1 <= int(page) <= len(t): raise ValueError(f'只有 {len(t)} {"页" if str(pdf).upper() in self.P else "段"}')
        return t[int(page) - 1][:9000] or '这一页没有文字，可能是扫描图，用 look_at_page 看。'
    def t_look_at_page(self, pdf, page, region=None):
        n = self._pdf(pdf)
        if not 1 <= int(page) <= len(self.text[n]): raise ValueError(f'只有 {len(self.text[n])} 页')
        v = loader.region(region) if region else None; return dict(text=f'{pdf} 第 {page} 页的图片' + (f'，放大的是左 {v[0]:g}%、上 {v[1]:g}%、右 {v[2]:g}%、下 {v[3]:g}% 这一块。' if v else '。看不清图例、坐标轴或小图里的数字时，加上 region 放大再看。'), evidence=[], image=loader.picture(self.pdf[n], int(page) - 1, part=v))
    def t_read_table(self, sheet, rows='1:25', columns=None):
        s = str(sheet).upper().strip()
        if s in self.tabs: return self.printed_table(s, rows, columns)
        if s not in self.sheets: raise ValueError(f'没有 {s} 这张表')
        m = re.match(r'\s*(\d+)\s*(?:[:\-–]\s*(\d+))?', str(rows)); a = int(m[1]); b = min(int(m[2] or m[1]), a + 119); q = self.by[s]; note = [(i, letter(j), t) for i, j, t in self.notes.get(self.sheets[s], [])]; have = sorted(set(q) | {c for _, c, _ in note}, key=lambda c: (len(c), c)) if not any(c[0] == '#' for c in q) else list(q)
        if columns:
            want = []
            for p in str(columns).upper().replace(' ', '').split(','): x, _, y = p.partition(':'); want += [c for c in have if (len(x), x) <= (len(c), c) <= (len(y or x), y or x)]
        else: want = have[:14]
        want = want[:30]; cell = defaultdict(dict); [cell[i].__setitem__(c, t[:28].replace('\n', ' ')) for i, c, t in note if a <= i <= b and c in want]
        for c in want:
            if c in q: k = q[c]; w = (k.rows >= a) & (k.rows <= b); [cell[i].setdefault(c, f'{x:.10g}') for i, x in zip(k.rows[w].tolist(), k.v[w].tolist())]
        return f'{s} {self.sheets[s][0]} → {self.sheets[s][1]}，第 {a}–{b} 行\n行\t' + '\t'.join(want) + '\n' + '\n'.join(f'{i}\t' + '\t'.join(cell[i].get(c, '') for c in want) for i in range(a, b + 1) if cell.get(i)) + (f'\n（还有列：{"、".join(have[len(want):][:40])}）' if len(have) > len(want) and not columns else '')
    def printed_table(self, s, rows, columns):
        """A table printed in a PDF, as text."""
        f, place, G = self.tabs[s]; m = re.match(r'\s*(\d+)\s*(?:[:\-–]\s*(\d+))?', str(rows)); a = int(m[1]) if m else 1; b = min(int(m[2] or m[1]) if m else 25, a + 119, len(G)); n = max(map(len, G)); J = range(min(n, 30))
        if columns:
            J = []
            for p in str(columns).upper().replace(' ', '').split(','): x, _, y = p.partition(':'); J += [j for j in range(n) if (len(x), x) <= (len(letter(j + 1)), letter(j + 1)) <= (len(y or x), y or x)]
        cell = lambda r, j: re.sub(r'\s+', ' ', r[j] or '')[:140] if j < len(r) else ''
        return f'{s} {f} {place}，第 {a}–{b} 行，共 {len(G)} 行 {n} 列。{"这是从 PDF 里拆出来的，格子有可能错位；要写进结论的数，先放大原图对一遍。" if f in self.text else ""}\n行\t' + '\t'.join(letter(j + 1) for j in J) + '\n' + '\n'.join(f'{i}\t' + '\t'.join(cell(G[i - 1], j) for j in J) for i in range(a, b + 1))
    def t_describe_columns(self, columns):
        o = []
        for a in columns[:12]:
            k, r, v = self.col(a)
            if not len(v): o.append(f'{a}：这个范围没有数字'); continue
            d = checks.decimals(v[:3000]); dm = int(np.percentile(d, 95)); u = np.unique(v); t = f'{a}（{k.name or "无列名"}）：{len(v)} 个数，{v.min():.6g} 到 {v.max():.6g}，平均 {v.mean():.6g}，标准差 {v.std(ddof=1) if len(v) > 1 else 0:.4g}，不同的值 {len(u)} 个，小数位数多为 {dm} 位'
            if len(v) >= 12: x = np.arange(len(v)); s2 = np.diff(v, 2).std(); s0 = np.std(v - np.polyval(np.polyfit(x, v, 2), x)); t += f'，逐点起伏/整体残差 = {s2 / s0 / 2.45 if s0 else 0:.2f}（接近 1 是纯噪声，接近 0 是光滑曲线）'
            if len(v) >= 20 and 0 < dm <= 9 and np.abs(v).max() * 10. ** dm < 1e14: t += f'，末位数字 0–9 出现次数 {np.bincount((np.round(np.abs(v) * 10. ** dm) % 10).astype(int), minlength=10).tolist()}'
            o.append(t)
        return '\n'.join(o)
    def t_compare(self, a, b):
        A, ra, x = self.col(a); B, rb, y = self.col(b); o = []; plots = [dict(name=f'{a} {A.name}', x=[], y=[]), dict(name=f'{b} {B.name}', x=[], y=[])]
        n = min(len(x), len(y))
        if n < 4: raise ValueError('数太少，比不了')
        best = (0, 0, 0); pos = defaultdict(list)
        for j, q in enumerate(y[:60000].tolist()): pos[q].append(j)
        lag = defaultdict(int)
        for i, q in enumerate(x[:60000].tolist()):
            for j in pos.get(q, ())[:20]: lag[j - i] += 1
        for l, _ in sorted(lag.items(), key=lambda t: -t[1])[:12]:
            i0 = max(0, -l); m = min(len(x) - i0, len(y) - i0 - l); e = np.r_[0, (x[i0:i0 + m] == y[i0 + l:i0 + l + m]).astype(int), 0]; d = np.diff(e); s, t = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
            if len(s): j = int((t - s).argmax()); best = max(best, (int(t[j] - s[j]), i0 + int(s[j]), l))
        eq = int((x[:n] == y[:n]).sum()); o.append(f'长度 {len(x)} 和 {len(y)}。对齐后同一位置完全相同的有 {eq} 个（共 {n} 个）。最长连续相同 {best[0]} 个' + (f'：{a} 第 {ra[best[1]]} 行起，对 {b} 第 {rb[best[1] + best[2]]} 行起{"（两段从头对齐，不用挪）" if best[2] == 0 else f"（第二段要挪 {abs(best[2])} 个才对上）"}{"。注意：两个地址有重叠，对上的是同一批格子，不算重复" if a.split(":")[0] == b.split(":")[0] and ra[best[1]] == rb[best[1] + best[2]] else ""}。' if best[0] else '。')); X, Y = x[:n], y[:n]
        if X.std() and Y.std():
            c = np.corrcoef(X, Y)[0, 1]; f, g = np.polyfit(X, Y, 1); e = Y - f * X - g; z = X != 0; q = Y[z] / X[z]; o.append(f'相关系数 {c:.7f}。最佳直线：{b} = {f:.8g} × {a} + {g:.6g}，最大误差 {np.abs(e).max():.3g}（{b} 的变化范围是 {np.ptp(Y):.4g}）。')
            if len(q) and np.median(q): m = np.median(q); o.append(f'比值的中位数 {m:.8g}，{int((np.abs(q / m - 1) < 1e-5).sum())} 个数的比值和它相同（精确到十万分之一）。差值的中位数 {np.median(Y - X):.8g}，{int((np.abs(Y - X - np.median(Y - X)) < 1e-6 * np.ptp(Y)).sum())} 个数的差值和它相同。')
            if n > 12: d = np.corrcoef(np.diff(X, 2), np.diff(Y, 2))[0, 1]; o.append(f'只看逐点抖动的相关系数 {d:.6f}（两次独立测量应该接近 0）。')
        i = np.unique(np.linspace(0, n - 1, min(n, 700)).astype(int)); plots = [dict(name=f'{a} {A.name}', x=ra[i].tolist(), y=[short(q) for q in X[i]]), dict(name=f'{b} {B.name}', x=ra[i].tolist(), y=[short(q) for q in Y[i]])]; t = ' '.join(o); e = self.ev('比较', f'{a} 和 {b} 的比较', t, plots, file=A.file, sheet=A.sheet, loc=f'{a} 对 {b}', mode='twin'); return dict(text=f"{e['id']}：{t}", evidence=[e], image=None)
    def t_find_random(self, columns, minus=None):
        C = []; note = ''
        for a in columns[:200]:
            k, r, v = self.col(a)
            if minus:
                M = [self.col(q)[2] for q in str(minus).split(',')]; n = min([len(v), *map(len, M)]); v = v[:n] - np.mean([q[:n] for q in M], 0); r = r[:n]; note = f'（减去 {minus} 之后）'
            q = Col(k.file, k.sheet, k.c, r, v, k.name, k.kind); q.u = k.u; C.append(q)
        H = scan.find_all([(i, k.v[:20000]) for i, k in enumerate(C)], self.library(), log=lambda *a: None, tick=lambda f: self.tick(f, '比对随机数'), groups=[] if minus else self.repeats(C))
        if not H: return f'查了 {len(C)} 列{note}，没有对上任何常用种子的随机数。注意：没对上不能证明是真的，换用少见的种子就查不到。'
        E = [self.random_ev(C, [h], note) for h in H[:40]]; return dict(text='\n'.join(f"{e['id']}：{e['text']}" for e in E), evidence=E, image=None)
    def t_calculate(self, formula, variables=None):
        V = {}; seen = []
        for n, a in (variables or {}).items():
            if not re.fullmatch(r'[A-Za-z_]\w*', n): raise ValueError(f'变量名“{n}”不能用')
            if isinstance(a, str): k, r, v = self.col(a); V[n] = v; seen.append(f'{n} = {a}（{len(v)} 个数）')
            else: V[n] = np.asarray(a, float); seen.append(f'{n} = {a}（这是 AI 自己填的数，不是从文件里读的）')
        r = evaluate(formula, V)
        if isinstance(r, np.ndarray) and r.ndim: s = f'{len(r)} 个结果：' + ', '.join(f'{x:.6g}' for x in r.ravel()[:60].astype(float)) + (' …' if r.size > 60 else ''); p = [dict(name=formula, x=list(range(1, min(len(r), 700) + 1)), y=[short(x) if np.isfinite(x) else None for x in r.ravel()[:700].astype(float)])] if r.size >= 5 else []             # two or three numbers need no chart
        else: s = f'{float(r):.10g}'; p = []
        t = f'{formula} → {s}{("。其中 " + "；".join(seen)) if seen else ""}'[:3000]; e = self.ev('计算', formula[:60], t, p, mode='dots' if p else 'none', loc=''); return dict(text=f"{e['id']}：{t}", evidence=[e], image=None)

# ---------------------------------------------------------------- formulas: arithmetic only, nothing else can be reached
FUN = dict(mean=np.mean, std=lambda x: np.std(x, ddof=1), median=np.median, min=lambda *a: np.min(a[0]) if len(a) == 1 else np.minimum(*a), max=lambda *a: np.max(a[0]) if len(a) == 1 else np.maximum(*a), sum=np.sum, abs=np.abs, sqrt=np.sqrt, log=np.log, log10=np.log10, exp=np.exp, diff=np.diff, round=lambda x, n=0: np.round(x, int(n)), corr=lambda a, b: np.corrcoef(a, b)[0, 1], count=lambda x: np.count_nonzero(x) if np.asarray(x).dtype == bool else np.size(x), sort=np.sort, unique=np.unique, where=np.where)
BIN = {ast.Add: np.add, ast.Sub: np.subtract, ast.Mult: np.multiply, ast.Div: np.divide, ast.Mod: np.mod, ast.FloorDiv: np.floor_divide, ast.BitAnd: np.logical_and, ast.BitOr: np.logical_or}; CMP = {ast.Lt: np.less, ast.LtE: np.less_equal, ast.Gt: np.greater, ast.GtE: np.greater_equal, ast.Eq: np.equal, ast.NotEq: np.not_equal}
def evaluate(s, V):
    if len(s) > 2000: raise ValueError('公式太长')
    def go(n):
        if isinstance(n, ast.Expression): return go(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool): return float(n.value) if abs(n.value) > 1e6 else n.value
        if isinstance(n, ast.Name):
            if n.id in V: return V[n.id]
            if n.id in ('pi', 'e'): return getattr(np, n.id)
            raise ValueError(f'没有定义 {n.id}')
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)): return -go(n.operand) if isinstance(n.op, ast.USub) else go(n.operand)
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow):
            b = go(n.right)
            if np.max(np.abs(b)) > 64: raise ValueError('指数太大')
            return np.power(np.asarray(go(n.left), float), b)
        if isinstance(n, ast.BinOp) and type(n.op) in BIN: return BIN[type(n.op)](go(n.left), go(n.right))
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in CMP: return CMP[type(n.ops[0])](go(n.left), go(n.comparators[0]))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUN and not n.keywords: return FUN[n.func.id](*[go(a) for a in n.args])
        if isinstance(n, ast.List): return np.array([go(a) for a in n.elts], float)
        if isinstance(n, ast.Subscript) and isinstance(n.slice, (ast.Constant, ast.Slice, ast.UnaryOp)): g = lambda q: None if q is None else int(go(q)); q = n.slice; v = go(n.value); return v[slice(g(q.lower), g(q.upper), g(q.step))] if isinstance(q, ast.Slice) else v[int(go(q))]
        raise ValueError('公式里有不支持的写法')
    with np.errstate(all='ignore'): return go(ast.parse(s.strip(), mode='eval'))
