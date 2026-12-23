"""Makes the demo data. Everything here is synthetic: no real paper, sample or author is involved.
One problem is planted in each file, and one file is left clean."""
import csv, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
own = np.random.Generator(np.random.SFC64(771203))          # stands in for honest measurement noise


def save(name, head, cols):
    with open(os.path.join(HERE, name), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f); w.writerow(head); w.writerows(zip(*cols))


def vba(n, x=327680):                                       # Excel VBA Rnd, fresh session
    out = []
    for _ in range(n): x = (x * 1140671485 + 12820163) % 2 ** 24; out.append(x / 2 ** 24)
    return np.array(out)


i = np.arange(60)
# 1  a smooth curve plus NumPy seed 2024
save('1_seeded_numpy.csv', ['No.', 'Response'], [i + 1, np.round(50 + 4 * np.sin(i / 17) + 1.7 * np.random.RandomState(2024).randn(60), 4)])
# 2  Excel's Rnd, first values of a fresh session
save('2_seeded_excel.csv', ['No.', 'Response'], [i + 1, np.round(10 + 2 * vba(60), 5)])
# 3  twenty values pasted from sample A into sample B
a = np.round(own.normal(8, .6, 60), 4); b = np.round(own.normal(8, .6, 60), 4); b[32:52] = a[8:28]
save('3_copied.csv', ['No.', 'Sample A', 'Sample B'], [i + 1, a, b])
# 4  sample D is sample C times 1.37
c = np.round(6 + .05 * i + own.normal(0, .35, 60), 4)
save('4_scaled.csv', ['No.', 'Sample C', 'Sample D'], [i + 1, c, np.round(c * 1.37, 4)])
# 5  replicates worked out backwards from a mean and an error
m = np.round(own.uniform(20, 80, 12), 2); s = np.round(m * own.uniform(.03, .08, 12), 3)
save('5_replicates.csv', ['Group', 'Repeat 1', 'Repeat 2', 'Repeat 3', 'Repeat 4', 'Repeat 5'], [np.arange(12) + 1, np.round(m - .8 * s, 4), np.round(m - .3 * s, 4), np.round(m + 1.1 * s, 4), np.round(m + .45 * s, 4), np.round(m - .45 * s, 4)])
# 6  last digits a person would type
d = own.choice(10, 120, p=[.02, .03, .03, .04, .04, .05, .25, .27, .24, .03])
save('6_typed.csv', ['No.', 'Reading'], [np.arange(120) + 1, [f'{int(v)}.{int(q)}{k}' for v, q, k in zip(own.integers(20, 90, 120), own.integers(0, 10, 120), d)]])
# 7  a curve in a figure: one stretch of its jitter is used twice (drawn to a PDF by make_figure.py)
j = own.normal(0, .035, 700); j[380:660] = j[40:320]; x = np.linspace(0, 1, 700)
save('7_curve_points.csv', ['x', 'y'], [np.round(x, 4), np.round(np.exp(-((x - .5) / .22) ** 2) + j, 5)])
# 8  clean
save('8_clean.csv', ['No.', 'Run 1', 'Run 2'], [i + 1, np.round(5 + own.normal(0, .2, 60), 4), np.round(5 + own.normal(0, .2, 60), 4)])
