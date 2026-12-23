"""The case library page. build.py calls page('en') and page('zh'). Every number in this file is made up. The real papers are in papers.py."""
import csv, html, os
import numpy as np
import papers
H = os.path.dirname(os.path.abspath(__file__)); own = np.random.Generator(np.random.SFC64(50917))
T = lambda f: list(csv.reader(open(os.path.join(H, '..', 'demo', f), encoding='utf-8')))[1:]
C = lambda f, i: np.array([float(r[i]) for r in T(f)])
MINT, HOT, INK, DIM = '#4a86b8', '#d9540f', '#211d1e', '#66605f'

# ---------------------------------------------------------------- drawing: every panel is 440 x 230
W, B = 440, 230
def span(*a, lo=34, hi=200):                                # one scale for everything that shares a panel
    v = np.concatenate([np.ravel(x) for x in a]); m, M = v.min(), v.max(); return lambda q: hi - (np.asarray(q, float) - m) / (M - m) * (hi - lo)
def xs(n, a=8, b=W - 8): return np.linspace(a, b, n)
def line(x, y, c=MINT, w=2, o=1): return f'<polyline points="{" ".join(f"{p:.1f},{q:.1f}" for p, q in zip(x, y))}" fill="none" stroke="{c}" stroke-width="{w}" stroke-linejoin="round" stroke-linecap="round" opacity="{o}"/>'
def dots(x, y, c=MINT, r=3): return f'<g fill="{c}">' + ''.join(f'<circle cx="{p:.1f}" cy="{q:.1f}" r="{r}"/>' for p, q in zip(x, y)) + '</g>'
def text(s, x, y, c=DIM, a='start', b=400): return f'<text x="{x}" y="{y}" fill="{c}" text-anchor="{a}" font-weight="{b}">{html.escape(s)}</text>'
def svg(*p): return f'<svg viewBox="0 0 {W} {B}" aria-hidden="true">{"".join(p)}</svg>'
def table(head, rows): return '<table><tr>' + ''.join(f'<th>{h}</th>' for h in head) + '</tr>' + ''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in r) + '</tr>' for r in rows) + '</table>'
hot = lambda s: f'<mark>{s}</mark>'

# ---------------------------------------------------------------- made-up data
y1 = C('1_seeded_numpy.csv', 1); i60 = np.arange(60); s1 = 50 + 4 * np.sin(i60 / 17) + 1.7 * np.random.RandomState(2024).randn(60)
same = 5 + 1.5 * (1 - np.exp(-i60 / 18)) + own.normal(0, .16, 60)
bit = np.cumsum(own.normal(0, .5, 60)); bit = bit - np.linspace(0, bit[-1], 60) + own.normal(0, .5, 60); long = np.tile(bit, 8)
mix = own.normal(6, .8, 60); mixed = own.permutation(mix)
c4, d4 = C('4_scaled.csv', 1), C('4_scaled.csv', 2)
g5 = np.array([[float(v) for v in r[1:]] for r in T('5_replicates.csv')])
r6 = [r[1] for r in T('6_typed.csv')]; n6 = [sum(v[-1] == str(k) for v in r6) for k in range(10)]
x9 = np.arange(90); y9 = np.exp(-((x9 - 34) / 9) ** 2) + own.normal(0, .035, 90)
a7 = [f'{v:.4f}' for v in own.uniform(21, 29, 7)]; b7 = [f'{int(v[:2]) + k}{v[2:]}' for v, k in zip(a7, (2, -3, 1, 4, -2, 3, -1))]
up = 2 + 5 * (1 - np.exp(-i60 / 20)) + own.normal(0, .13, 60); down = 7 - 4.4 * (1 - np.exp(-i60 / 26)) + own.normal(0, .13, 60)
t11 = [f'{v:.4f}' for v in up[:7]]
i120 = np.arange(120); peak = 7 * np.exp(-((i120 - 44) / 5) ** 2); r12 = 4 + peak + 5 * np.exp(-((i120 - 88) / 7) ** 2) + own.normal(0, .28, 120); e12 = r12 * 1.12; e12[34:55] = (r12 - .75 * peak)[34:55] * 1.12 + own.normal(0, .28, 21)          # one curve times 1.12, one peak made smaller
i200 = np.arange(200); r13 = np.where(i200 < 90, 0., 5.) + own.normal(0, .45, 200); r13[140:180] = r13[20:60] + 5.2          # rows 20-59 used again, 5.2 higher
assert np.allclose(np.round(s1, 4), y1) and np.allclose(np.round(c4 * 1.37, 4), d4) and sorted(mix) == sorted(mixed) and all(u[2:] == v[2:] for u, v in zip(a7, b7))

# ---------------------------------------------------------------- the two panels of every case; L(en, zh) picks the language
def seed(L):
    y = span(y1, lo=20, hi=188); x = xs(60); return svg(line(x, y(y1), w=1.6), dots(x, y(y1))), svg(line(x, y(y1), w=6, o=.45), line(x, y(s1), HOT, 2), dots(x, y(s1), HOT, 2.2), text(L('Fitted curve + seed 2024', '拟合曲线 + 2024 号种子'), 8, 222, HOT, b=600), text(L('all 60 match', '60 个点全对上'), W - 8, 222, HOT, 'end'))
def back(L):
    y = span(g5, lo=20, hi=188); x = xs(12, 24, W - 24); q = (g5 - g5.min(1, keepdims=True)) / np.ptp(g5, 1)[:, None]; y2 = span([0, 1], lo=30, hi=180)
    return svg(*[line([a, a], y([g.min(), g.max()]), w=2, o=.5) + dots([a] * 5, y(g)) for a, g in zip(x, g5)], text(L('12 groups, 5 repeats each', '12 组，每组测 5 次'), 8, 222)), svg(*[line(x, y2(q[:, j]), HOT, 1.4, .55) for j in range(5)], *[dots([a] * 5, y2(g), HOT, 3.6) for a, g in zip(x, q)], text(L('Stretched to one size: all the same', '拉到一样大以后，组组相同'), 8, 222, HOT, b=600))
def edit(L):
    h = [L('Run 1', '第 1 次'), L('Run 2', '第 2 次')]; return table(h, zip(a7, b7)), table(h, [(u[:2] + hot(u[2:]), v[:2] + hot(v[2:])) for u, v in zip(a7, b7)])
def typed(L):
    x = np.linspace(8, W - 8, 11); k = 160 / max(n6); bars = ''.join(f'<rect x="{x[d] + 6:.1f}" y="{196 - n6[d] * k:.1f}" width="{x[1] - x[0] - 12:.1f}" height="{n6[d] * k:.1f}" rx="3" fill="{HOT if d in (6, 7, 8) else MINT}"/>' + text(str(d), round((x[d] + x[d + 1]) / 2, 1), 220, INK, 'middle') + text(str(n6[d]), round((x[d] + x[d + 1]) / 2, 1), round(190 - n6[d] * k, 1), HOT if d in (6, 7, 8) else DIM, 'middle') for d in range(10))
    return '<p class="nums">' + ' '.join(r6[:42]) + ' …</p>', svg(f'<line x1="8" x2="{W - 8}" y1="{196 - 12 * k:.1f}" y2="{196 - 12 * k:.1f}" stroke="{INK}" stroke-dasharray="4 5" opacity=".6"/>', text(L('How often each last digit appears', '每个末位数字出现几次'), 8, 18), bars, text(L('expected: about 12', '正常约 12 次'), 8, round(196 - 12 * k - 8, 1), INK))
def copied(L):
    x = xs(60); u, v = span(same, lo=28, hi=98), span(same, lo=138, hi=208); y = span(same, lo=20, hi=188)
    return svg(text(L('Sample 1', '1 号样品'), 8, 20), line(x, u(same)), text(L('Sample 7', '7 号样品'), 8, 130), line(x, v(same))), svg(line(x, y(same), w=7, o=.45), line(x, y(same), HOT, 2), text(L('Sample 1 = sample 7', '1 号 = 7 号'), 8, 222, HOT, b=600), text(L('all 60 points', '60 个点全部相同'), W - 8, 222, HOT, 'end'))
def paste(L):
    y = span(long, lo=60, hi=150); z = span(bit, lo=20, hi=180); e = xs(9)
    return svg(line(xs(480), y(long), w=1.4), text(L('480 readings in a row', '连续 480 个读数'), 8, 222)), svg(*[line(xs(60), z(long[k * 60:k * 60 + 60]), HOT if k == 7 else MINT, 2 if k == 7 else 7, 1 if k == 7 else .12) for k in range(8)], text(L('Cut into 8 pieces and stacked: one piece', '切成 8 段叠起来：是同一段'), 8, 222, HOT, b=600))
def shuffle(L):
    x = xs(60); u, v = span(mix, lo=28, hi=98), span(mix, lo=138, hi=208); s = np.sort(mix); y = span(s, lo=20, hi=188)
    return svg(text(L('Group A', 'A 组'), 8, 20), line(x, u(mix), w=1.6), text(L('Group B', 'B 组'), 8, 130), line(x, v(mixed), w=1.6)), svg(line(x, y(s), w=7, o=.45), dots(x, y(s), HOT, 2.6), text(L('Sorted by size: A = B', '从小到大排好：A = B'), 8, 222, HOT, b=600))
def scaled(L):
    x = xs(60); y = span(c4, d4, lo=20, hi=188); a, b = y(c4), y(d4)
    return svg(line(x, b), line(x, a, INK, 2, .7), text(L('Sample D', '样品 D'), 8, 48, MINT, b=600), text(L('Sample C', '样品 C'), W - 8, 184, INK, 'end', 600)), svg(line(x, b, w=7, o=.45), line(x, y(c4 * 1.37), HOT, 2), text(L('C × 1.37 = D', 'C × 1.37 = D'), 8, 222, HOT, b=600), text(L('at every point', '每个点都是'), W - 8, 222, HOT, 'end'))
def retouch(L):
    x = xs(120); y = span(r12, e12, r12 * 1.12, lo=24, hi=188); band = f'<rect x="{x[33]:.1f}" y="16" width="{x[55] - x[33]:.1f}" height="180" fill="#fde6d9"/>'
    return svg(line(x, y(e12)), line(x, y(r12), INK, 1.8, .7), text(L('Sample F', '样品 F'), W - 8, 60, MINT, 'end', 600), text(L('Sample E', '样品 E'), W - 8, 206, INK, 'end', 600)), svg(band, line(x, y(e12), w=7, o=.45), line(x, y(r12 * 1.12), HOT, 1.8), text(L('E × 1.12 = F', 'E × 1.12 = F'), 8, 222, HOT, b=600), text(L('except in the marked place', '只有标出的一处不同'), W - 8, 222, HOT, 'end'))
def repaste(L):
    x = xs(200); y = span(r13, lo=24, hi=186); a, b = r13[20:60], r13[140:180]; z = span(a, lo=24, hi=186)
    return svg(line(x, y(r13), w=1.6), text(L('One record from start to end', '一条记录，从头到尾'), 8, 222)), svg(line(xs(40), z(a), w=7, o=.45), line(xs(40), z(b - 5.2), HOT, 2), text(L('Points 141–180 minus 5.2 = points 21–60', '第 141–180 个点减 5.2 = 第 21–60 个点'), 8, 222, HOT, b=600))
def shift(L):
    y = span(y9, lo=36, hi=196); f = lambda v: 8 + np.asarray(v) / 116 * (W - 16)
    return svg(line(f(x9), y(y9)), line(f(x9 + 26), y(y9), INK, 2, .7), text(L('Sample A', '样品 A'), float(f(34).round(1)), 22, MINT, 'middle', 600), text(L('Sample B', '样品 B'), float(f(60).round(1)), 22, INK, 'middle', 600)), svg(line(f(x9), y(y9), w=7, o=.45), line(f(x9), y(y9), HOT, 2), text(L('B moved left by 26 = A', 'B 左移 26 = A'), 8, 222, HOT, b=600))
def words(L):
    v = ['7.81', '8.12', '7.92']; h = [L('Sample', '样品'), L('Value', '数值')]; q = L('“Mean of n = 5 samples: 8.42.”', '“取 n = 5 个样品，平均值 8.42。”')
    return f'<p class="cap">{q}</p>' + table(h, enumerate(v, 1)), table([L('', ''), L('Caption', '图注'), L('Table', '表格')], [(L('Samples', '样品数'), 5, hot(3)), (L('Mean', '平均值'), '8.42', hot('7.95'))])
def source(L):
    x = xs(60); y = span(up, down, lo=24, hi=190)
    return svg(line(x, y(up)), line(x, y(down), INK, 2, .7), text('A', W - 8, 72, MINT, 'end', 600), text('B', W - 8, 128, INK, 'end', 600)), table([L('Source data, A', '源数据 A 列'), L('Source data, B', '源数据 B 列')], [(hot(v), hot(v)) for v in t11])

# ---------------------------------------------------------------- the words
# key, picture, second caption, demo file, then for each language: title, what is odd, other reasons, how to check it yourself
G = [
 (('Where the numbers came from', '数字的来历不对'), [
  ('seed', seed, ('Next to a random list', '和随机数放在一起'), '1_seeded_numpy.csv',
   ('The “measurements” are random numbers', 'Software needs a starting number, called a seed, to make random numbers. The same seed always gives the same list. These values are a fitted curve plus the 60 numbers that seed 2024 gives, and every point matches.', 'The paper says the data is simulated, or that noise was added.', 'Run <code>np.random.RandomState(2024).randn(60)</code> in Python, multiply by 1.7, add the fitted curve, and compare row by row.'),
   ('“实测”数据，其实是随机数', '软件生成随机数，要先给一个编号，叫种子。编号一样，出来的数就一样。这些数就是拟合曲线加上 2024 号种子生成的 60 个数，每个点都对得上。', '论文写明是仿真数据，或者写明加了噪声。', '在 Python 里运行 <code>np.random.RandomState(2024).randn(60)</code>，乘 1.7，加上那条拟合曲线，再逐行比较。')),
  ('back', back, ('Every group stretched to one size', '把每组拉到一样大'), '5_replicates.csv',
   ('Repeats worked out backwards', 'Twelve groups have different averages and different spreads, yet the five numbers always sit in the same places relative to each other. It looks as if the average and the error came first and the repeats were filled in afterwards.', 'The five numbers were calculated from one formula, and the paper does not call them measurements.', 'In each group, subtract the average and divide by the standard deviation. Then compare the groups.'),
   ('像是倒推出来的“重复测量”', '12 组的平均值和误差各不相同，可每组 5 个数的相对位置完全一样。像是先定好平均值和误差，再倒推出每次的数。', '这 5 个数本来就是按同一个公式算的，论文也没说是测量值。', '每组先减去平均值，再除以标准差，然后一组一组对比。')),
  ('edit', edit, ('Look only after the decimal point', '只看小数点后面'), '',
   ('Numbers that look edited by hand', 'Two runs differ by a different whole number in every row, while all four decimals stay the same. A second measurement would change the decimals too.', 'A fixed offset was added. Then every row differs by the same amount, which is not the case here.', 'Keep only the part after the decimal point in both columns and subtract.'),
   ('像是手工改过的数字', '两次测量，每行差的整数都不一样，小数点后四位却全都相同。真的再测一次，小数也会变。', '整列加了一个固定的数。那样每行差得一样多，而这里不是。', '两列都只留小数部分，再相减。')),
  ('typed', typed, ('Count the last digits', '数一数末位数字'), '6_typed.csv',
   ('Numbers that look typed in', f'Of 120 readings, {sum(n6[6:9])} end in 6, 7 or 8. In real readings with this many digits, 0 to 9 turn up about equally often. People making numbers up lean on a few keys.', 'The instrument reads in steps, for example only 0 and 5. With few numbers, chance alone can do it.', 'Take the last digit of every number and count how often each one appears.'),
   ('像是随手打出来的数字', f'120 个读数里，有 {sum(n6[6:9])} 个以 6、7、8 结尾。真实读数的末位，0 到 9 应该差不多多。人随手编数，总爱按那几个键。', '仪器本来就一格一格地读，比如末位只有 0 和 5。数太少时，也可能是碰巧。', '把每个数的末位取出来，数一数各出现几次。'))]),
 (('The same data used again', '同一份数据用了好几次'), [
  ('copied', copied, ('One on top of the other', '叠在一起'), '',
   ('One measurement, shown as several', 'Two samples measured separately cannot share every small bump. Lay the two curves on top of each other and all 60 points are the same.', 'A column was pasted twice by mistake, or both figures use the same run on purpose and the caption says so.', 'Subtract one column from the other and see whether you get only zeros.'),
   ('一份数据，当成好几次测量', '两个样品各测各的，细小的起伏不可能全都一样。把两条线叠在一起，60 个点全部相同。', '整理时贴错了列；或者两张图本来就用同一次测量，图注里写明了。', '两列相减，看是不是全是 0。')),
  ('paste', paste, ('Cut up and stacked', '切开叠起来'), '',
   ('A short piece pasted into a long record', 'The record holds 480 readings. Cut it into eight pieces and they are one and the same piece. Noise does not start over like that.', 'The reading is flat, or the instrument has only a few possible values. Or the paper says one cycle was drawn repeatedly.', 'Pick a number with many decimals and search the sheet for it. See how many rows apart it comes back.'),
   ('一小段反复粘贴，凑成长时间记录', '这段记录有 480 个读数。切成 8 段叠起来，其实是同一段。真实的噪声不会这样从头再来。', '读数一直不变，或者仪器只有几个固定的读数；也可能论文写明是把一个周期重复画出来。', '挑一个小数位多的数，在表里搜索，看它隔多少行又出现。')),
  ('shuffle', shuffle, ('Both sorted by size', '都从小到大排好'), '',
   ('The same numbers in another order', 'Drawn in order, the two groups look different. Sort each from small to large and all 60 numbers are the same.', 'It is one group, listed in two orders, and the caption says so. Numbers with few decimals can also agree by chance.', 'Copy both columns, sort each one, and subtract.'),
   ('打乱顺序，再用一次', '两组数画出来不一样。各自从小到大排好以后，60 个数全部相同。', '本来就是同一组数换了排列顺序，图注写明了。小数位很少的数，也可能碰巧相同。', '把两列复制出来，各自排序，再相减。')),
  ('scaled', scaled, ('C multiplied by 1.37', '把 C 乘 1.37'), '4_scaled.csv',
   ('Multiplied into a second curve or group', 'Divide sample D by sample C and every row gives 1.37. Two real samples would each have their own small bumps. The same goes for a small table: five animals of one group cannot all be 0.95 times those of another.', 'A change of units, a normalisation, or D was calculated from C. Check the caption and the methods first.', 'Divide one column by the other and see whether the result stays the same.'),
   ('乘个系数，变成另一条或另一组', '样品 D 除以样品 C，每一行都是 1.37。两个真实的样品，会各有各的细小起伏。小表格也一样：一组 5 只动物，不可能每只都正好是另一组的 0.95 倍。', '换算单位、归一化，或者 D 本来就是由 C 算出来的。先看图注和方法。', '两列相除，看结果是不是一直不变。')),
  ('retouch', retouch, ('E multiplied by 1.12', '把 E 乘 1.12'), '',
   ('One curve, touched up in a few places', 'Apart from one peak, sample E times 1.12 covers sample F exactly, small bumps included. And that peak is the very result the figure is meant to show.', 'Both curves were worked out from one measurement, or a bad stretch was cut out and filled in, and the paper says so.', 'Divide one column by the other. Look for one value that keeps coming back, then see where it does not.'),
   ('大半条曲线没动，只改了几处', '除了一个峰，样品 E 乘 1.12 就和样品 F 完全重合，连细小的起伏都一样。而这个峰，正是图要说明的结果。', '两条线本来就由同一次测量算出来；或者有一段坏数据删掉重补了，论文写明了。', '两列相除，看是不是总出现同一个数，再看哪几行不是。')),
  ('repaste', repaste, ('The two stretches on top of each other', '把两段叠在一起'), '',
   ('A stretch raised a little and used again', 'Late in the record, 40 points repeat 40 earlier ones, 5.2 higher. The level is new, but the small bumps are old. A search for equal numbers finds nothing, because every number has changed.', 'The instrument has only a few possible values. Or the curve comes from a formula or a simulation, and the paper says so.', 'Subtract each number from the next one, in the whole column. Then search these differences for a stretch that comes back.'),
   ('一段数据抬高一点，又贴一次', '记录后面有 40 个点，和前面 40 个点一样，只是都高了 5.2。高度是新的，细小的起伏却是旧的。直接搜相同的数搜不到，因为每个数都变了。', '仪器只有几个固定的读数；或者曲线是用公式、仿真算出来的，论文写明了。', '整列里，每个数减去它上面的一个，再在这些差里找重复出现的一段。')),
  ('shift', shift, ('B moved back', '把 B 挪回去'), '',
   ('Moved along and renamed', 'The two peaks sit in different places. Move B left by 26 and it covers A exactly, small bumps included.', 'One curve was drawn twice with an offset to make it easier to read, and the caption says so.', 'Ignore the horizontal column. Compare only the vertical values.'),
   ('挪个位置，换个名字', '两个峰的位置不同。把 B 往左挪 26，就和 A 完全重合，连细小的起伏都一样。', '为了看得清楚，有意把同一条线错开画，图注写明了。', '先不管横坐标，只比较纵坐标那一列。'))]),
 (('The paper disagrees with itself', '前后对不上'), [
  ('words', words, ('Counted again', '重新数一遍'), '',
   ('The text and the table disagree', 'The caption says five samples with a mean of 8.42. The table holds three, and their mean is 7.95.', 'Some samples were left out by a rule the paper states, or the table shows only a part.', 'Recompute the count, the mean and the standard deviation from the table.'),
   ('文字和表格对不上', '图注写着 5 个样品，平均值 8.42。表里只有 3 个，平均值是 7.95。', '有的样品按论文写明的标准剔除了，或者表里只放了一部分。', '用表里的数，自己算一遍个数、平均值和标准差。')),
  ('source', source, ('The file that came with it', '一起交上来的表'), '',
   ('Wrong source data, right figure', 'In the figure the two lines go opposite ways. In the source file, columns A and B are identical. The file cannot be the one the figure was drawn from.', 'This is most often a slip while preparing files. Ask the authors for the right one.', 'Plot the source data yourself and put it next to the published figure.'),
   ('源数据贴错，图没错', '图里两条线的走势相反，源数据里 A、B 两列却一模一样。这份表不可能是画图用的那一份。', '多半是整理文件时贴错了，请作者提供正确的那份就行。', '用源数据自己画一遍，和论文里的图放在一起看。'))])]
CSS = """
h1{margin-bottom:10px;text-wrap:balance}.toc{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:26px;margin-top:30px;padding:20px 0;border-block:1px solid #e6e1e1}.toc b{display:block;margin-bottom:5px}.toc ol{list-style:none;padding:0;font-size:15.5px}.toc li+li{margin-top:3px}
section.case{padding:34px 0 38px;border-top:1px solid #e6e1e1;scroll-margin-top:12px}h2+section.case{border-top:0;padding-top:12px}.pair{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:16px 0 20px}figure{margin:0;min-width:0;display:flex;flex-direction:column;border:1px solid #e6e1e1;border-radius:8px;padding:12px 16px 14px}figcaption{font-size:14.5px;color:#66605f;margin-bottom:8px}figure svg{width:100%;display:block;margin:auto 0}figure svg text{paint-order:stroke;stroke:#fff;stroke-width:5px;stroke-linejoin:round;font-size:16px;font-family:system-ui,"Segoe UI","Microsoft YaHei UI","PingFang SC",sans-serif}
.pair table{width:100%;margin:auto 0;border-collapse:collapse;font-family:Mono,Consolas,"Microsoft YaHei UI",monospace;font-size:15.5px;line-height:1.35;font-variant-numeric:tabular-nums}.pair th{font:14.5px system-ui,"Microsoft YaHei UI",sans-serif;color:#66605f;text-align:left;padding:3px 8px 5px 0}.pair td{padding:4px 8px 4px 0;border-top:1px solid #f0ecec}mark{background:#fde6d9;color:#a53c06;border-radius:3px;padding:0 2px}.nums{font:15px/1.75 Mono,Consolas,monospace;margin:auto 0}.cap{margin:auto 0 6px;font-size:16px}.cap+table{margin-top:0;margin-bottom:auto}
dl{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:9px 18px;margin:0;max-width:78ch}dt{color:#66605f}dd{margin:0}
@media(max-width:720px){.toc,.pair{grid-template-columns:1fr}.toc{gap:16px}dl{grid-template-columns:1fr;gap:2px}dd{margin-bottom:10px}}""" + papers.CSS

def page(k):
    z = k == 'zh'; L = lambda e, c: c if z else e; n = 0; o = []; toc = []; N = sum(len(c) for _, c in G)
    for g, cs in G:
        li = ''; o.append(f'<h2>{L(*g)}</h2>')
        for key, draw, cap, demo, en, zh in cs:
            n += 1; t, how, ok, do = zh if z else en; a, b = draw(L); li += f'<li><a href="#{key}">{n}. {t}</a></li>'
            if demo: do += L(' Try it on ', '可以拿') + f'<a href="https://github.com/PaperChecker805/RawCheck/blob/main/demo/{demo}">{L("this demo file", "这个演示文件")}</a>' + L('.', '试。')
            o.append(f'<section class="case" id="{key}"><h3>{n}. {t}</h3><div class="pair"><figure><figcaption>{L("As published", "论文里的样子")}</figcaption>{a}</figure><figure><figcaption>{L(*cap)}</figcaption>{b}</figure></div><dl><dt>{L("What is odd", "哪里不对")}</dt><dd>{how}</dd><dt>{L("Other reasons", "别的可能")}</dt><dd>{ok}</dd><dt>{L("Check it yourself", "自己怎么核对")}</dt><dd>{do}</dd>' + '</dl>' + papers.show(key, z, '../../' if z else '../') + '</section>')
        toc.append(f'<div><b>{L(*g)}</b><ol>{li}</ol></div>')
    return f'<h1>{L("Case library: what odd data looks like", "案例库：数据出问题时，长什么样")}</h1>\n<p>{L(f"{N} common patterns. For each one: what is odd, what else could explain it, and how to check it yourself. The pairs of charts use made-up numbers; what is marked “Real case” comes from published papers.", f"{N} 种常见情况。每一种都写了哪里不对、还有什么别的可能、自己怎么核对。左右对照的小图，数字是编的；标着“真实案例”的，是真论文里公开的数据。")}</p>\n{papers.note(z)}\n<nav class="toc">{"".join(toc)}</nav>\n' + '\n'.join(o) + f'\n<script>{papers.JS}</script>'
