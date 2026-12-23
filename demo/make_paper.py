"""Writes 0_paper.pdf: a short text that claims things about the made-up data files, so that there is something to check them against. No library needed."""
import os
H = os.path.dirname(os.path.abspath(__file__))
TEXT = """# Response of eight example samples
! An example for trying RawCheck. The samples, the numbers and the experiment do not exist. The text is written
! the way a paper would put it and is meant to be checked against the data files next to it.

## Methods
All values are direct readings of one instrument, given as recorded. No data were simulated, scaled, smoothed or
filled in. Samples A to D were prepared and measured separately. Repeats are independent measurements on
different days.

## Figure captions
Fig. 1. Response of sample 1, measured at 60 positions (1_seeded_numpy.csv).
Fig. 2. Response of sample 2, measured at 60 positions (2_seeded_excel.csv).
Fig. 3. Samples A and B, prepared separately, 60 readings each (3_copied.csv).
Fig. 4. Samples C and D, prepared separately, 60 readings each, same units (4_scaled.csv).
Fig. 5. Twelve groups with five independent repeats each (5_replicates.csv).
Fig. 6. 120 independent readings of the display (6_typed.csv).
Fig. 7. Response of one sample, recorded at 700 points (7_figure.pdf).
Fig. 8. Two runs on the same sample, 60 readings each (8_clean.csv).

## Conclusions
Samples 1 and 2 show stable responses with small random noise. Sample D responds more strongly than sample C.
The five repeats agree well in all twelve groups, which shows that the method is reproducible."""
y = 760; s = ''
for l in TEXT.split('\n'):
    f, z, t, g = ('/B', 17, l[2:], 30) if l.startswith('# ') else ('/B', 12, l[3:], 20) if l.startswith('## ') else ('/I', 10, l[2:], 14) if l.startswith('! ') else ('/F', 10.5, l, 16 if l else 8)
    y -= g; s += f'BT {f} {z} Tf 56 {y} Td ({t.replace("(", chr(92) + "(").replace(")", chr(92) + ")")}) Tj ET\n' if t else ''
font = lambda n: f'<</Type/Font/Subtype/Type1/BaseFont/{n}/Encoding/WinAnsiEncoding>>'
O = ['<</Type/Catalog/Pages 2 0 R>>', '<</Type/Pages/Kids[3 0 R]/Count 1>>', '<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F 5 0 R/B 6 0 R/I 7 0 R>>>>>>', f'<</Length {len(s)}>>stream\n{s}\nendstream', font('Helvetica'), font('Helvetica-Bold'), font('Helvetica-Oblique')]
b = '%PDF-1.4\n'; at = []
for k, o in enumerate(O, 1): at.append(len(b)); b += f'{k} 0 obj{o}endobj\n'
q = len(b); b += f'xref\n0 {len(O) + 1}\n0000000000 65535 f \n' + ''.join(f'{a:010d} 00000 n \n' for a in at) + f'trailer<</Size {len(O) + 1}/Root 1 0 R>>\nstartxref\n{q}\n%%EOF'
open(os.path.join(H, '0_paper.pdf'), 'wb').write(b.encode('latin1'))
