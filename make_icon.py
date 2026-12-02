#!/usr/bin/env python3
"""Developer tool: draws goupconverter/icon.png, JustGoUp's climber icon as a
1024 px app icon (rounded square). Needs Pillow. PyInstaller turns it into the
Mac (.icns) and Windows (.ico) icons."""
import math
from pathlib import Path

from PIL import Image, ImageDraw

# ---- the climber, as in the watch app's store icon (200 x 200 design units) ----
SC = 8
S = 200 * SC
BLUE = (85, 170, 255); COPPER = (255, 170, 85)
def seg_d(px, py, ax, ay, bx, by):
    vx, vy = bx-ax, by-ay; wx, wy = px-ax, py-ay
    t = max(0, min(1, (wx*vx+wy*vy)/(vx*vx+vy*vy or 1)))
    return math.hypot(px-(ax+t*vx), py-(ay+t*vy))
R = 13   # limb half-width at 200px
E = 4.5  # outline thickness
# climber as polylines (200x200 canvas)
lines = [
    [(106, 92), (96, 132)],                         # torso
    [(108, 94), (128, 70), (134, 30)],              # right arm reaching up
    [(104, 98), (78, 96), (60, 116)],               # left arm out and down to a hold
    [(96, 132), (130, 140), (136, 172)],            # right leg bent, foot on hold
    [(96, 132), (84, 160), (74, 184)],              # left leg hanging
]
head = (82, 60, 17)  # cx, cy, r (ring)
holds = [(148, 26, 12), (46, 124, 12), (150, 180, 12), (60, 194, 10), (164, 108, 10), (44, 40, 10)]
def pix(x, y):
    x, y = x / SC, y / SC
    d = min(seg_d(x, y, *a, *b) for l in lines for a, b in zip(l, l[1:]))
    hd = math.hypot(x-head[0], y-head[1])
    if R - E <= d <= R: return BLUE              # hollow limbs: only the outline
    if abs(hd - head[2]) <= E / 2 + 0.5 and d > R: return BLUE
    if d < R or hd < head[2]: return None        # inside the climber stays empty
    for hx, hy, r in holds:   # half-moon holds: upper half of a disc
        if math.hypot(x-hx, y-hy) <= r and y <= hy + 3: return COPPER
    return None

art = Image.new("RGB", (S, S), (24, 24, 28))
px = art.load()
for y in range(S):
    for x in range(S):
        p = pix(x + .5, y + .5)
        if p:
            px[x, y] = p
art = art.resize((824, 824), Image.LANCZOS).convert("RGBA")
mask = Image.new("L", (824 * 4, 824 * 4), 0)
ImageDraw.Draw(mask).rounded_rectangle((0, 0, 824 * 4 - 1, 824 * 4 - 1), radius=185 * 4, fill=255)
art.putalpha(mask.resize((824, 824), Image.LANCZOS))
icon = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
icon.paste(art, (100, 100), art)
out = Path(__file__).parent / "goupconverter" / "icon.png"
icon.save(out)
print(out)
