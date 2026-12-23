"""Writes 7_figure.pdf (made-up data): the curve of 7_curve_points.csv as a vector drawing. No library needed."""
import csv, os
H = os.path.dirname(os.path.abspath(__file__)); P = [(60 + 480 * float(a), 120 + 300 * float(b)) for a, b in list(csv.reader(open(os.path.join(H, '7_curve_points.csv'))))[1:]]
s = '1 w 0.06 0.39 0.31 RG ' + ' '.join(f'{x:.3f} {y:.3f} {"l" if k else "m"}' for k, (x, y) in enumerate(P)) + ' S BT /F 12 Tf 60 70 Td (Fig. 7. Response of one sample, recorded at 700 points.) Tj ET'
O = ['<</Type/Catalog/Pages 2 0 R>>', '<</Type/Pages/Kids[3 0 R]/Count 1>>', '<</Type/Page/Parent 2 0 R/MediaBox[0 0 600 500]/Contents 4 0 R/Resources<</Font<</F 5 0 R>>>>>>', f'<</Length {len(s)}>>stream\n{s}\nendstream', '<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>']
b = '%PDF-1.4\n'; at = []
for k, o in enumerate(O, 1): at.append(len(b)); b += f'{k} 0 obj{o}endobj\n'
q = len(b); b += f'xref\n0 6\n0000000000 65535 f \n' + ''.join(f'{a:010d} 00000 n \n' for a in at) + f'trailer<</Size 6/Root 1 0 R>>\nstartxref\n{q}\n%%EOF'
open(os.path.join(H, '7_figure.pdf'), 'wb').write(b.encode('latin1'))
