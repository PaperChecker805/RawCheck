"""Draws the icons: web/icon.png, web/icon.ico and web/busy.ico (with a dot, while papers are being checked). python packaging/icons.py"""
import os
from PIL import Image, ImageDraw
BG, FG, TICK, DOT = '#7a1f3d', '#ffffff', '#ffb3a7', '#3aa0ff'
def logo(n):
    """The letter R whose leg is a tick. Small sizes get a larger letter."""
    S = 1200; z = S / 120; I = Image.new('RGBA', (S, S)); d = ImageDraw.Draw(I); g = 1.16 if n <= 24 else 1.1 if n <= 48 else 1
    p = lambda x, y: ((60 + (x - 62.5) * g) * z, (60 + (y - 61) * g) * z); w = lambda v: round(v * g * z)
    def path(P, v, f): d.line([p(*q) for q in P], fill=f, width=w(v), joint='curve')
    d.rounded_rectangle((0, 0, S - 1, S - 1), 8 * z, fill=BG)
    path([(29, 104), (29, 18)], 14, FG); path([(22, 25), (55, 25)], 14, FG); path([(22, 65), (55, 65)], 14, FG)
    d.arc((*p(28, 18), *p(82, 72)), -91, 91, fill=FG, width=w(14)); path([(50, 72), (71, 98), (103, 57)], 14, TICK)
    return I.resize((n, n), Image.LANCZOS)
SZ = (16, 20, 24, 32, 40, 48, 64, 128, 256)
def busy(n):
    """The logo with a blue dot in the corner, set off by a ring"""
    k = 8; I = logo(n).resize((n * k, n * k), Image.LANCZOS); d = ImageDraw.Draw(I); r = n * k * .27; x = y = n * k - r - 1; g = n * k * .07; d.ellipse((x - r - g, y - r - g, x + r + g, y + r + g), fill=(0, 0, 0, 0)); d.ellipse((x - r, y - r, x + r, y + r), fill=DOT); return I.resize((n, n), Image.LANCZOS)
def make(web):
    logo(256).save(os.path.join(web, 'icon.png'))
    for f, draw, S in (('icon.ico', logo, SZ), ('busy.ico', busy, SZ[:6])): L = [draw(n) for n in S]; L[-1].save(os.path.join(web, f), sizes=[(n, n) for n in S], append_images=L[:-1])
if __name__ == '__main__': make(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'rawcheck', 'web'))
