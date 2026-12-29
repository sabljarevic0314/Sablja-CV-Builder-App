"""Generate the app icon as PNG + multi-size Windows .ico: a CV (side column with photo,
lines of text) and a big "S" that a sabre cuts.

    .venv/Scripts/python tools/make_icon.py

Sizes <= 48 px get a simplified drawing. Requires Pillow (dev-only).
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
FONT = Path(r"C:\Windows\Fonts\seguibl.ttf")  # Segoe UI Black
SIZES = [16, 24, 32, 48, 64, 128, 256]
GOLD, GOLD_DARK = (255, 200, 61), (206, 138, 16)
STEEL, STEEL_SHADE = (255, 255, 255), (186, 198, 216)


class Canvas:
    """Everything is placed in 1024 units. `full` shows more background around the tile: Android cuts its own shape
    out of the picture, often a circle, so the drawing must stay in the middle."""

    def __init__(self, size: int, full: bool):
        self.simple, self.full = size <= 48, full
        self.S = S = min(max(size * 4, 1024), 2048)
        self.edge = 290 if full else 0
        self.k = S / (1024 + 2 * self.edge)

    def p(self, x, y):
        return (x + self.edge) * self.k, (y + self.edge) * self.k

    def layer(self):
        return Image.new("RGBA", (self.S, self.S), (0, 0, 0, 0))

    def mask(self):
        return Image.new("L", (self.S, self.S), 0)

    def vertical(self, stops):
        """Top-to-bottom gradient; `stops` are (y, colour)."""
        column = Image.new("RGB", (1, self.S))
        for py in range(self.S):
            y = py / self.k - self.edge
            lo, hi = stops[0], stops[-1]
            for a, b in zip(stops, stops[1:]):
                if a[0] <= y <= b[0]:
                    lo, hi = a, b
                    break
            f = min(max((y - lo[0]) / ((hi[0] - lo[0]) or 1), 0), 1)
            column.putpixel((0, py), tuple(round(u + (v - u) * f) for u, v in zip(lo[1], hi[1])))
        return column.resize((self.S, self.S)).convert("RGBA")

    def grow(self, mask, r):
        r *= self.k
        return mask.filter(ImageFilter.GaussianBlur(r / 1.6)).point(lambda a: min(255, max(0, (a - 14) * 12)))

    def put(self, img, mask, colour, opacity=1.0, blur=0, dx=0, dy=0):
        """Paint `colour` through a mask."""
        if blur:
            mask = mask.filter(ImageFilter.GaussianBlur(blur * self.k))
        lay = Image.new("RGBA", mask.size, colour + (0,))
        lay.putalpha(mask.point(lambda a: int(a * opacity)))
        img.alpha_composite(lay, (int(dx * self.k), int(dy * self.k)))

    def letter(self, x=520, y=500):
        """Mask of the big "S" shared by the Sablja apps."""
        font = ImageFont.truetype(str(FONT), int((900 if self.simple else 790) * self.k))
        m = self.mask()
        ImageDraw.Draw(m).text(self.p(x if not self.simple else 512, y if not self.simple else 505), "S", font=font, anchor="mm", fill=255)
        return m

    def sabre(self, grip, angle=45):
        """(coloured layer, blade mask). angle 45: the point is at the top right, 225: at the bottom left."""
        lay, blade, simple = self.layer(), self.mask(), self.simple
        d, b, k = ImageDraw.Draw(lay), ImageDraw.Draw(blade), self.k

        def P(x, y):
            return self.p(512 + x, 512 + y)
        guard, tip = (-226, 520) if simple else (-236, 500)
        wide, bend = 46 if simple else 27, 84

        def axis(t):
            return guard + (tip - guard) * t, -bend * t * t
        steps = [i / 60 for i in range(61)]
        spine, edge = [], []
        for t in steps:
            x, y = axis(t)
            taper = 1.0 if t < 0.76 else max(0.0, 1 - (t - 0.76) / 0.24)
            flare = 1.0 + 0.25 * max(0.0, 1 - abs(t - 0.76) / 0.16)
            spine.append(P(x, y - wide * min(taper * 1.15, 1.0)))
            edge.append(P(x, y + wide * flare * taper ** 0.7))
        outline = spine + edge[::-1]
        d.polygon(outline, fill=STEEL)
        d.polygon([P(*axis(t)) for t in steps] + edge[::-1], fill=STEEL_SHADE)
        b.polygon(outline, fill=255)
        cw, ch = (58, 132) if simple else (36, 98)
        d.rounded_rectangle([P(guard - cw, -ch), P(guard, ch)], radius=cw * k / 2, fill=GOLD)
        end = guard - cw - (128 if simple else 142)
        g = 44 if simple else 27
        d.rounded_rectangle([P(end, -g), P(guard - cw + 4, g)], radius=10 * k, fill=grip)
        if not simple:
            for x in range(end + 30, guard - cw - 12, 34):
                d.line([P(x - 9, -g + 3), P(x + 9, g - 3)], fill=GOLD, width=int(9 * k))
        pm = 50 if simple else 34
        d.ellipse([P(end - pm, -pm), P(end + pm * 0.7, pm)], fill=GOLD)
        q = (guard - cw / 2, ch - 14), ((guard + end) / 2 - 30, ch + 82), (end - 6, pm - 8)
        d.line([P(*((1 - t) ** 2 * q[0][i] + 2 * (1 - t) * t * q[1][i] + t * t * q[2][i] for i in (0, 1))) for t in steps],
               fill=GOLD, width=int((40 if simple else 24) * k), joint="curve")

        def turn(im):
            return im.rotate(angle, resample=Image.BICUBIC, center=self.p(512, 512))
        return turn(lay), turn(blade)

    def finish(self, img, rim=None):
        """Round the corners, except for the phone, which does that itself."""
        if self.full:
            return img
        margin, radius = (16, 210) if self.simple else (48, 230)

        def tile(m, r):
            t = self.mask()
            ImageDraw.Draw(t).rounded_rectangle([self.p(m, m), self.p(1024 - m, 1024 - m)], radius=r * self.k, fill=255)
            return t
        mask = tile(margin, radius)
        if rim and not self.simple:
            self.put(img, ImageChops.subtract(mask, tile(margin + 12, radius - 12)), rim)
        img.putalpha(mask)
        return img

# ----- this app's drawing -----
INK = (8, 30, 46)
TEAL, TEAL_DARK = (20, 184, 166), (8, 92, 110)
PAPER, LINE = (250, 252, 255), (198, 212, 224)
YELLOW, ORANGE = (255, 206, 64), (255, 112, 40)


def _cv(c: Canvas) -> Image.Image:
    """The whole tile is a CV: a coloured side column with the photo, and lines of text beside it."""
    img = c.vertical([(0, TEAL), (1024, TEAL_DARK)])
    d = ImageDraw.Draw(img)
    split = 400
    d.rectangle([c.p(split, -c.edge), (c.S, c.S)], fill=PAPER)
    if c.simple:
        return img
    d.ellipse([c.p(130, 120), c.p(320, 310)], fill=PAPER)
    d.ellipse([c.p(190, 156), c.p(260, 226)], fill=TEAL_DARK)
    d.chord([c.p(158, 238), c.p(292, 372)], 195, 345, fill=TEAL_DARK)
    for y, w in ((130, 440), (214, 300), (800, 440), (884, 330)):
        d.rounded_rectangle([c.p(490, y), c.p(490 + w, y + 40)], radius=20 * c.k, fill=TEAL if y == 130 else LINE)
    return img


def render(size: int, full: bool = False) -> Image.Image:
    c = Canvas(size, full)
    simple = c.simple
    img = _cv(c)
    letter = c.letter(y=520)
    sabre, blade = c.sabre(grip=INK)
    cut = ImageChops.subtract(letter, c.grow(blade, 30 if simple else 24))
    ink = c.grow(cut, 34 if simple else 24)
    c.put(img, ink, INK, 0.45, blur=16, dx=6, dy=16)
    c.put(img, ink, INK)
    face = c.vertical([(280, YELLOW), (780, ORANGE)])
    face.putalpha(cut)
    img.alpha_composite(face)
    edge = c.grow(sabre.getchannel("A"), 26 if simple else 14)
    c.put(img, edge, INK, 0.45, blur=14, dx=6, dy=14)
    c.put(img, edge, INK)
    img.alpha_composite(sabre)
    return c.finish(img, INK).resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    big = render(1024)
    big.save(OUT / "icon.png")
    frames = {s: render(s) for s in SIZES}
    frames[256].save(OUT / "icon.ico", sizes=[(s, s) for s in SIZES], append_images=[frames[s] for s in SIZES if s != 256])
    sheet = Image.new("RGBA", (1024 + 40 + 256 + 20, 1024), (255, 255, 255, 255))
    sheet.alpha_composite(big, (0, 0))
    y = 20
    for s in (256, 64, 48, 32, 24, 16):
        sheet.alpha_composite(frames[s], (1064, y))
        y += s + 20
    sheet.save(ROOT / "tools" / "icon_preview.png")
    print("wrote", ", ".join(p.name for p in OUT.iterdir() if p.is_file()))


if __name__ == "__main__":
    main()
