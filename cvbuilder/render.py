"""PDF engine (ReportLab). cv + style in, PDF bytes out.

Layouts ("templates"): single column, banner header, banner + two columns, header + two columns,
divider + two columns, colour sidebar, sidebar with name, accent card header, executive timeline,
modular cards. Also renders matching Cover Letters and Combined (Cover Letter + CV) PDFs.
"""

from __future__ import annotations

import datetime
import io
import math
import os
import re
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import Color, HexColor
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Flowable, Frame, FrameBreak, HRFlowable, KeepInFrame, KeepTogether,
                                NextPageTemplate, PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle)

from .model import CV, Item, Section, Style

TEMPLATES = [
    ("single", "Single column"),
    ("banner", "Banner header"),
    ("banner_split", "Banner + two columns"),
    ("split", "Header + two columns"),
    ("minimal_split", "Divider + two columns"),
    ("sidebar", "Colour sidebar"),
    ("sidebar_name", "Sidebar with name"),
    ("card_header", "Accent card header"),
    ("timeline", "Executive timeline"),
    ("boxed", "Modular cards"),
]

# ------------------------------------------------------------------------------------------------ fonts
_WIN_FONTS = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
              Path.home() / "AppData/Local/Microsoft/Windows/Fonts",
              Path("/usr/share/fonts/truetype/dejavu"), Path("/Library/Fonts"), Path("/System/Library/Fonts/Supplemental")]
# name -> (regular, bold, italic, bold-italic) file names
FONT_FILES = {
    "Arial": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    "Calibri": ("calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf"),
    "Segoe UI": ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf"),
    "Verdana": ("verdana.ttf", "verdanab.ttf", "verdanai.ttf", "verdanaz.ttf"),
    "Tahoma": ("tahoma.ttf", "tahomabd.ttf", "tahoma.ttf", "tahomabd.ttf"),
    "Trebuchet MS": ("trebuc.ttf", "trebucbd.ttf", "trebucit.ttf", "trebucbi.ttf"),
    "Candara": ("Candara.ttf", "Candarab.ttf", "Candarai.ttf", "Candaraz.ttf"),
    "Corbel": ("corbel.ttf", "corbelb.ttf", "corbeli.ttf", "corbelz.ttf"),
    "Georgia": ("georgia.ttf", "georgiab.ttf", "georgiai.ttf", "georgiaz.ttf"),
    "Times New Roman": ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"),
    "Cambria": ("cambria.ttc", "cambriab.ttf", "cambriai.ttf", "cambriaz.ttf"),
    "Consolas": ("consola.ttf", "consolab.ttf", "consolai.ttf", "consolaz.ttf"),
    "Courier New": ("cour.ttf", "courbd.ttf", "couri.ttf", "courbi.ttf"),
    "DejaVu Sans": ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans-Oblique.ttf", "DejaVuSans-BoldOblique.ttf"),
}
BUILTIN = {  # always available, but only Latin-1 (no č ć đ) - kept as a last resort
    "Helvetica": ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique"),
    "Times": ("Times-Roman", "Times-Bold", "Times-Italic", "Times-BoldItalic"),
    "Courier": ("Courier", "Courier-Bold", "Courier-Oblique", "Courier-BoldOblique"),
}
_family_cache: dict[str, tuple[str, str, str, str] | None] = {}


def _find(fn: str) -> Path | None:
    for d in _WIN_FONTS:
        p = d / fn
        if p.exists():
            return p
    return None


def _register(name: str):
    """Register a font family; returns (regular, bold, italic, bolditalic) PDF font names, or None."""
    if name in _family_cache:
        return _family_cache[name]
    result = None
    if name in BUILTIN:
        result = BUILTIN[name]
    elif name in FONT_FILES:
        files = [_find(f) for f in FONT_FILES[name]]
        if files[0]:
            names = []
            for i, (suffix, p) in enumerate(zip(("", "-B", "-I", "-BI"), files)):
                p = p or files[0]
                ps = f"CV-{name}{suffix}"
                try:
                    if ps not in pdfmetrics.getRegisteredFontNames():
                        pdfmetrics.registerFont(TTFont(ps, str(p), subfontIndex=0) if str(p).endswith(".ttc")
                                                else TTFont(ps, str(p)))
                    names.append(ps)
                except Exception:
                    names.append(names[0] if names else "Helvetica")
            if names and names[0] != "Helvetica":
                pdfmetrics.registerFontFamily(names[0], normal=names[0], bold=names[1], italic=names[2],
                                              boldItalic=names[3])
                result = tuple(names)
    _family_cache[name] = result
    return result


def available_fonts() -> list[str]:
    return [n for n in list(FONT_FILES) + list(BUILTIN) if _register(n)]


def family(name: str):
    return _register(name) or _register("Arial") or BUILTIN["Helvetica"]


# ----------------------------------------------------------------------------------------------- colours
def _rgb(h: str) -> tuple[float, float, float]:
    try:
        c = HexColor(h)
        return c.red, c.green, c.blue
    except Exception:
        return 0.0, 0.0, 0.0


def lum(h: str) -> float:
    def f(v):
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (f(v) for v in _rgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def on_color(bg: str) -> str:
    """Readable text colour for a background."""
    return "#FFFFFF" if contrast("#FFFFFF", bg) >= contrast("#111111", bg) else "#111111"


def mix(a: str, b: str, t: float) -> str:
    """t=0 -> a, t=1 -> b."""
    ra, rb = _rgb(a), _rgb(b)
    return "#%02X%02X%02X" % tuple(round(255 * (x * (1 - t) + y * t)) for x, y in zip(ra, rb))


def col(h: str) -> Color:
    try:
        return HexColor(h)
    except Exception:
        return Color(0, 0, 0)


# ------------------------------------------------------------------------------------------ text helpers
def esc(t: str) -> str:
    return escape(t or "")


def rich(t: str) -> str:
    """Escaped text with **bold**, *italic* and line breaks."""
    t = esc(t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", t)
    return t.replace("\n", "<br/>")


def safe_para(html: str, style: ParagraphStyle, bulletText=None) -> Paragraph:
    """Create a ReportLab Paragraph, falling back to plain escaped text if XML markup is malformed."""
    try:
        return Paragraph(html, style, bulletText=bulletText)
    except Exception:
        plain = re.sub(r"<[^>]+>", "", html)
        return Paragraph(esc(plain), style, bulletText=bulletText)


def short_url(u: str) -> str:
    return re.sub(r"^(https?://)?(www\.)?", "", (u or "").strip()).rstrip("/")


def full_url(u: str) -> str:
    u = (u or "").strip()
    if not u:
        return ""
    return u if re.match(r"^[a-z]+:", u, re.I) else "https://" + u


def _truncate_text(text: str, font: str, size: float, max_w: float) -> str:
    if max_w <= 0 or pdfmetrics.stringWidth(text, font, size) <= max_w:
        return text
    ell = "…"
    ew = pdfmetrics.stringWidth(ell, font, size)
    out = text
    while out and pdfmetrics.stringWidth(out, font, size) + ew > max_w:
        out = out[:-1]
    return (out + ell) if out else ell


def _draw_tracked_string(c, x: float, y: float, text: str, font: str, size: float, tracking: float) -> float:
    """Draw a string with optional letter spacing (tracking in pt); returns total drawn width."""
    if not tracking:
        c.drawString(x, y, text)
        return pdfmetrics.stringWidth(text, font, size)
    cx = x
    for i, ch in enumerate(text):
        c.drawString(cx, y, ch)
        cx += pdfmetrics.stringWidth(ch, font, size) + (tracking if i < len(text) - 1 else 0)
    return cx - x


def _tracked_width(text: str, font: str, size: float, tracking: float) -> float:
    base = pdfmetrics.stringWidth(text, font, size)
    return base + (max(0, len(text) - 1) * tracking if tracking else 0)


# ------------------------------------------------------------------------------------------- flowables
def draw_icon(c, kind: str, x: float, y: float, s: float, color: Color) -> None:
    c.saveState()
    c.setStrokeColor(color)
    c.setFillColor(color)
    c.setLineWidth(max(0.6, s * 0.09))
    c.setLineJoin(1)
    if kind == "email":
        c.rect(x, y + s * 0.15, s, s * 0.66, stroke=1, fill=0)
        p = c.beginPath()
        p.moveTo(x, y + s * 0.81)
        p.lineTo(x + s / 2, y + s * 0.42)
        p.lineTo(x + s, y + s * 0.81)
        c.drawPath(p, stroke=1, fill=0)
    elif kind == "phone":
        c.roundRect(x + s * 0.2, y, s * 0.6, s, s * 0.14, stroke=1, fill=0)
        c.circle(x + s / 2, y + s * 0.15, s * 0.05, stroke=0, fill=1)
        c.line(x + s * 0.4, y + s * 0.85, x + s * 0.6, y + s * 0.85)
    elif kind == "location":
        c.circle(x + s / 2, y + s * 0.64, s * 0.32, stroke=1, fill=0)
        p = c.beginPath()
        p.moveTo(x + s * 0.23, y + s * 0.5)
        p.lineTo(x + s / 2, y)
        p.lineTo(x + s * 0.77, y + s * 0.5)
        c.drawPath(p, stroke=1, fill=0)
        c.circle(x + s / 2, y + s * 0.64, s * 0.1, stroke=0, fill=1)
    else:  # link / globe
        c.circle(x + s / 2, y + s / 2, s / 2, stroke=1, fill=0)
        c.ellipse(x + s * 0.26, y, x + s * 0.74, y + s, stroke=1, fill=0)
        c.line(x, y + s / 2, x + s, y + s / 2)
    c.restoreState()


def _draw_star(c, cx: float, cy: float, r_outer: float, fill_color: Color) -> None:
    r_inner = r_outer * 0.44
    p = c.beginPath()
    for i in range(10):
        ang = math.radians(90 + i * 36)
        r = r_outer if i % 2 == 0 else r_inner
        px = cx + r * math.cos(ang)
        py = cy + r * math.sin(ang)
        if i == 0:
            p.moveTo(px, py)
        else:
            p.lineTo(px, py)
    p.close()
    c.setFillColor(fill_color)
    c.drawPath(p, stroke=0, fill=1)


class HeaderDivider(Flowable):
    """Optional decorative divider below the header."""

    def __init__(self, width: float, style: str, color: str, gap_before: float = 6, gap_after: float = 4):
        super().__init__()
        self.width, self.style, self.color = width, style, color
        self.spaceBefore, self.spaceAfter = gap_before, gap_after
        self.h = 4.0 if style == "double" else 2.5 if style == "thick" else 2.0

    def wrap(self, aw, ah):
        self.w = min(aw, self.width)
        return self.w, self.h

    def draw(self):
        c, w, st = self.canv, self.w, self.style
        c.saveState()
        c.setStrokeColor(col(self.color))
        if st == "line":
            c.setLineWidth(0.8)
            c.line(0, 1, w, 1)
        elif st == "thick":
            c.setLineWidth(2.2)
            c.line(0, 1.2, w, 1.2)
        elif st == "double":
            c.setLineWidth(1.1)
            c.line(0, 3.2, w, 3.2)
            c.setLineWidth(0.5)
            c.line(0, 0.8, w, 0.8)
        elif st == "dots":
            c.setLineWidth(1.2)
            c.setDash(1.2, 3.0)
            c.setLineCap(1)
            c.line(0, 1, w, 1)
        c.restoreState()


class Heading(Flowable):
    """Section heading drawn directly on the canvas, so every heading style shares one code path."""

    def __init__(self, text, width, font, size, color, style, gap_before, gap_after=5, tracking=0.0, radius=0.0):
        super().__init__()
        self.text, self.width, self.font, self.size = text, width, font, size
        self.color, self.style = color, style
        self.tracking, self.radius = tracking, radius
        self.spaceBefore, self.spaceAfter = gap_before, gap_after
        self.keepWithNext = True
        pad = 3.4 if style in ("filled", "boxed") else 1.2 if style == "bar" else 0
        self.bot = 4.5 if style in ("underline", "dotted") else pad
        self.top = 4.5 if style == "overline" else pad
        self.base = self.bot + size * 0.24
        self.h = self.base + size * 0.78 + self.top

    def wrap(self, aw, ah):
        self.w = min(aw, self.width)
        return self.w, self.h

    def draw(self):
        c, w, h, st = self.canv, self.w, self.h, self.style
        c.saveState()
        c.setFont(self.font, self.size)
        tw = _tracked_width(self.text, self.font, self.size, self.tracking)
        acc = col(self.color)
        rad = min(self.radius, h / 2.2)
        x = 0
        if st == "filled":
            c.setFillColor(acc)
            if rad > 0.2:
                c.roundRect(0, 0, w, h, rad, stroke=0, fill=1)
            else:
                c.rect(0, 0, w, h, stroke=0, fill=1)
            c.setFillColor(col(on_color(self.color)))
            x = 6
        elif st == "boxed":
            c.setStrokeColor(acc)
            c.setLineWidth(0.9)
            if rad > 0.2:
                c.roundRect(0, 0, w, h, rad, stroke=1, fill=0)
            else:
                c.rect(0, 0, w, h, stroke=1, fill=0)
            c.setFillColor(acc)
            x = 6
        elif st == "bar":
            c.setFillColor(acc)
            c.roundRect(0, 0, 3, h, min(1.5, rad), stroke=0, fill=1)
            x = 9
        else:
            c.setFillColor(acc)
        _draw_tracked_string(c, x, self.base, self.text, self.font, self.size, self.tracking)
        c.setStrokeColor(acc)
        c.setLineWidth(0.9)
        if st == "underline":
            c.line(0, 0.8, w, 0.8)
        elif st == "overline":
            c.line(0, h - 0.8, w, h - 0.8)
        elif st == "dotted":
            c.setDash(1, 2.2)
            c.setLineCap(1)
            c.line(0, 0.8, w, 0.8)
        elif st == "sideline" and tw + 10 < w:
            c.line(tw + 9, h * 0.42, w, h * 0.42)
        c.restoreState()


class Chips(Flowable):
    """Skill tags flowing over several lines (filled or outlined pills)."""

    def __init__(self, texts, width, font, size, bg, fg, gap=3.5, outlined=False, border_color=None, radius=None):
        super().__init__()
        self.texts, self.width, self.font, self.size = texts, width, font, size
        self.bg, self.fg, self.gap = bg, fg, gap
        self.outlined, self.border_color, self.radius = outlined, border_color or fg, radius
        self.padx, self.pady = size * 0.6, size * 0.34

    def _layout(self, aw):
        x = 0.0
        rows = [[]]
        ch = self.size + 2 * self.pady
        for t in self.texts:
            label = _truncate_text(t, self.font, self.size, max(8.0, aw - 2 * self.padx))
            cw = min(pdfmetrics.stringWidth(label, self.font, self.size) + 2 * self.padx, aw)
            if x and x + cw > aw:
                rows.append([])
                x = 0.0
            rows[-1].append((x, label, cw))
            x += cw + self.gap
        return rows, ch

    def wrap(self, aw, ah):
        self.w = min(aw, self.width)
        if not self.texts:
            self.rows, self.ch, self.h = [], 0, 0
            return self.w, 0
        self.rows, self.ch = self._layout(self.w)
        self.h = len(self.rows) * self.ch + (len(self.rows) - 1) * self.gap
        return self.w, self.h

    def draw(self):
        c = self.canv
        rad = min(self.ch / 2.0, self.radius if self.radius is not None else self.ch / 2.6)
        for ri, row in enumerate(self.rows):
            y = self.h - (ri + 1) * self.ch - ri * self.gap
            for x, t, cw in row:
                if self.outlined:
                    c.setStrokeColor(col(self.border_color))
                    c.setLineWidth(0.75)
                    c.roundRect(x, y, cw, self.ch, rad, stroke=1, fill=0)
                else:
                    c.setFillColor(col(self.bg))
                    c.roundRect(x, y, cw, self.ch, rad, stroke=0, fill=1)
                c.setFillColor(col(self.fg))
                c.setFont(self.font, self.size)
                c.drawString(x + self.padx, y + self.pady + self.size * 0.22, t)


class SkillRow(Flowable):
    """Skill name with a level bar, dots, or 5-star rating."""

    def __init__(self, name, level, width, font, size, leading, mode, color, text_color, track):
        super().__init__()
        self.name, self.level, self.width, self.font, self.size = name, level, width, font, size
        self.leading, self.mode, self.color, self.text_color, self.track = leading, mode, color, text_color, track

    def wrap(self, aw, ah):
        self.w = min(aw, self.width)
        if self.level:
            indicator_w = 48.0 if self.mode in ("dots", "stars") else self.w * 0.45
            self.name_w = max(24.0, min(self.w * 0.54, self.w - indicator_w - 6))
        else:
            self.name_w = self.w
        self.lines = simpleSplit(self.name, self.font, self.size, self.name_w) or [""]
        self.h = len(self.lines) * self.leading + 1.5
        return self.w, self.h

    def draw(self):
        c = self.canv
        c.setFont(self.font, self.size)
        c.setFillColor(col(self.text_color))
        top = self.h - self.size * 0.95
        for i, ln in enumerate(self.lines):
            c.drawString(0, top - i * self.leading, ln)
        if not self.level:
            return
        lvl = max(0, min(5, int(self.level)))
        cy = top + self.size * 0.3
        if self.mode == "bars":
            bx, bw, bh = self.w * 0.58, self.w * 0.42, 4.2
            c.setFillColor(col(self.track))
            c.roundRect(bx, cy - bh / 2, bw, bh, bh / 2, stroke=0, fill=1)
            if lvl:
                c.setFillColor(col(self.color))
                c.roundRect(bx, cy - bh / 2, bw * lvl / 5, bh, bh / 2, stroke=0, fill=1)
        elif self.mode == "stars":
            r, step = 3.3, 8.6
            x0 = self.w - 5 * step + step / 2
            for i in range(5):
                _draw_star(c, x0 + i * step, cy, r, col(self.color if i < lvl else self.track))
        else:  # dots
            r, step = 2.6, 8.2
            x0 = self.w - 5 * step + (step - 2 * r) / 2 + r
            for i in range(5):
                c.setFillColor(col(self.color if i < lvl else self.track))
                c.circle(x0 + i * step, cy, r, stroke=0, fill=1)


class ContactBlock(Flowable):
    """Email / phone / place / links - stacked (sidebar) or flowing in rows (header), with icons, text, or pills."""

    def __init__(self, items, width, font, size, color, link_color, mode, vertical, align="left",
                 underline=False, sep_color="#999999", pill_bg=None, radius=4.0):
        super().__init__()
        self.items, self.width, self.font, self.size = items, width, font, size
        self.color, self.link_color, self.mode, self.vertical = color, link_color, mode, vertical
        self.align, self.underline, self.sep_color = align, underline, sep_color
        self.pill_bg, self.radius = pill_bg, radius
        self.icons = mode in ("icons", "pills")
        self.pills = mode == "pills" and not vertical
        self.leading = size * 1.4

    def wrap(self, aw, ah):
        self.w = min(aw, self.width)
        iw = self.size * 1.0 if self.icons else 0
        ig = 4.5 if self.icons else 0
        px = 5.5 if self.pills else 0
        py = 2.5 if self.pills else 0
        self.place = []  # (x, baseline_y_from_top, text, kind, url, tw, pill_rect)
        y = 0.0
        if self.vertical:
            for kind, text, url in self.items:
                lines = simpleSplit(text, self.font, self.size, max(20.0, self.w - iw - ig)) or [text]
                for i, ln in enumerate(lines):
                    self.place.append((iw + ig, y + self.size, ln, kind if i == 0 else None, url,
                                       pdfmetrics.stringWidth(ln, self.font, self.size), None))
                y += len(lines) * self.leading + 2.5
            self.h = max(y - 2.5, 0)
        else:
            gap = 7 if self.pills else (16 if self.icons else 18)
            row_h = self.leading + (2 * py + 4 if self.pills else 2)
            rows, cur, cw = [], [], 0.0
            for kind, text, url in self.items:
                tw = pdfmetrics.stringWidth(text, self.font, self.size)
                itw = iw + ig + tw + 2 * px
                if cur and cw + gap + itw > self.w:
                    rows.append((cur, cw))
                    cur, cw = [], 0.0
                cw += (gap if cur else 0) + itw
                cur.append((kind, text, url, tw, itw))
            if cur:
                rows.append((cur, cw))
            for ri, (row, rw) in enumerate(rows):
                x = {"center": (self.w - rw) / 2, "right": self.w - rw}.get(self.align, 0)
                base_y = ri * row_h + self.size + py
                for k, (kind, text, url, tw, itw) in enumerate(row):
                    pill = (x, base_y - self.size - py + 1.5, itw, self.size + 2 * py + 2) if self.pills else None
                    self.place.append((x + px + iw + ig, base_y, text, kind, url, tw, pill))
                    if not self.icons and k < len(row) - 1:
                        self.place.append((x + itw + gap / 2, base_y, None, "sep", "", 0, None))
                    x += itw + gap
            self.h = max(len(rows) * row_h - 2, 0)
        return self.w, self.h

    def draw(self):
        c = self.canv
        for x, ytop, text, kind, url, tw, pill in self.place:
            y = self.h - ytop
            if kind == "sep":
                c.setStrokeColor(col(self.sep_color))
                c.setLineWidth(0.6)
                c.line(x, y - 2, x, y + self.size * 0.85)
                continue
            if pill and self.pill_bg:
                px, py_top, pw, ph = pill
                c.setFillColor(col(self.pill_bg))
                c.roundRect(px, self.h - py_top - ph, pw, ph, min(self.radius, ph / 2), stroke=0, fill=1)
            if self.icons and kind:
                draw_icon(c, kind, x - self.size - 4.5, y - self.size * 0.12, self.size * 0.92, col(self.color))
            c.setFont(self.font, self.size)
            c.setFillColor(col(self.link_color if url else self.color))
            c.drawString(x, y, text)
            if url:
                if self.underline:
                    c.setStrokeColor(col(self.link_color))
                    c.setLineWidth(0.5)
                    c.line(x, y - 1.3, x + tw, y - 1.3)
                c.linkURL(url, (x, y - 2, x + tw, y + self.size), relative=1, thickness=0)


class TimelineEntry(Flowable):
    """Wraps an entry's flowables with a vertical accent timeline rail and dot marker on the left."""

    def __init__(self, inner: list[Flowable], width: float, accent: str, rail_color: str, dot_y_offset: float = 5.5):
        super().__init__()
        self.inner = inner
        self.width = width
        self.accent = accent
        self.rail_color = rail_color
        self.dot_y_offset = dot_y_offset
        self.gutter = 14.0

    def wrap(self, aw, ah):
        self.w = min(aw, self.width)
        iw = max(20.0, self.w - self.gutter)
        h = 0.0
        self._sizes = []
        canv = getattr(self, "canv", None)
        for f in self.inner:
            sb = getattr(f, "spaceBefore", 0)
            sa = getattr(f, "spaceAfter", 0)
            _, fh = f.wrapOn(canv, iw, ah) if canv is not None else f.wrap(iw, ah)
            self._sizes.append((f, sb, fh, sa))
            h += sb + fh + sa
        self.h = h
        return self.w, self.h

    def draw(self):
        c = self.canv
        cx = 4.0
        # Vertical rail
        c.saveState()
        c.setStrokeColor(col(self.rail_color))
        c.setLineWidth(1.2)
        c.line(cx, 0, cx, self.h)
        # Accent dot near the top of the entry title
        dot_y = max(3.5, self.h - self.dot_y_offset)
        c.setFillColor(col(self.accent))
        c.circle(cx, dot_y, 3.2, stroke=0, fill=1)
        c.restoreState()
        # Draw inner flowables shifted right by gutter
        y = self.h
        for f, sb, fh, sa in self._sizes:
            y -= sb + fh
            f.drawOn(c, self.gutter, y)
            y -= sa


class RoundedBox(Flowable):
    """Draws a rounded tinted/bordered card around a list of child flowables (used by card_header and boxed layouts)."""

    def __init__(self, inner: list[Flowable], width: float, bg: str, border: str | None = None,
                 pad_x: float = 10, pad_y: float = 8, radius: float = 6.0, space_after: float = 8.0):
        super().__init__()
        flat: list[Flowable] = []
        for f in inner:
            if isinstance(f, KeepTogether):
                flat.extend(f._content)
            else:
                flat.append(f)
        self.inner, self.width, self.bg, self.border = flat, width, bg, border
        self.pad_x, self.pad_y, self.radius = pad_x, pad_y, radius
        self.spaceAfter = space_after

    def wrap(self, aw, ah):
        self.w = min(aw, self.width)
        iw = max(20.0, self.w - 2 * self.pad_x)
        h = 0.0
        self._sizes = []
        canv = getattr(self, "canv", None)
        for idx, f in enumerate(self.inner):
            sb = 0 if idx == 0 else getattr(f, "spaceBefore", 0)
            sa = getattr(f, "spaceAfter", 0)
            _, fh = f.wrapOn(canv, iw, ah) if canv is not None else f.wrap(iw, ah)
            self._sizes.append((f, sb, fh, sa))
            h += sb + fh + sa
        self.h = h + 2 * self.pad_y
        return self.w, self.h

    def split(self, aw, ah):
        """Split a tall section card cleanly across pages if it exceeds available height."""
        if len(self.inner) < 2 or ah < 2 * self.pad_y + 24:
            return []
        iw = max(20.0, min(aw, self.width) - 2 * self.pad_x)
        canv = getattr(self, "canv", None)
        used = 2 * self.pad_y
        part1 = []
        for idx, f in enumerate(self.inner):
            sb = 0 if idx == 0 else getattr(f, "spaceBefore", 0)
            sa = getattr(f, "spaceAfter", 0)
            _, fh = f.wrapOn(canv, iw, ah) if canv is not None else f.wrap(iw, ah)
            if used + sb + fh + sa > ah - 1.0:
                if not part1:
                    return []
                part2 = self.inner[idx:]
                return [
                    RoundedBox(part1, self.width, self.bg, self.border, self.pad_x, self.pad_y, self.radius, 0.0),
                    RoundedBox(part2, self.width, self.bg, self.border, self.pad_x, self.pad_y, self.radius, self.spaceAfter),
                ]
            part1.append(f)
            used += sb + fh + sa
        return []

    def draw(self):
        c = self.canv
        c.saveState()
        rad = min(self.radius, self.h / 2.0)
        c.setFillColor(col(self.bg))
        if self.border:
            c.setStrokeColor(col(self.border))
            c.setLineWidth(0.75)
            c.roundRect(0, 0, self.w, self.h, rad, stroke=1, fill=1)
        else:
            c.roundRect(0, 0, self.w, self.h, rad, stroke=0, fill=1)
        c.restoreState()
        y = self.h - self.pad_y
        for f, sb, fh, sa in self._sizes:
            y -= sb + fh
            f.drawOn(c, self.pad_x, y)
            y -= sa


class Photo(Flowable):
    def __init__(self, reader, size, shape, ring=None):
        super().__init__()
        self.reader, self.size, self.shape, self.ring = reader, size, shape, ring

    def wrap(self, aw, ah):
        return self.size, self.size

    def _path(self, c):
        s = self.size
        p = c.beginPath()
        if self.shape == "circle":
            p.circle(s / 2, s / 2, s / 2)
        elif self.shape == "rounded":
            p.roundRect(0, 0, s, s, s * 0.14)
        else:
            p.rect(0, 0, s, s)
        return p

    def draw(self):
        c, s = self.canv, self.size
        c.saveState()
        c.clipPath(self._path(c), stroke=0, fill=0)
        c.drawImage(self.reader, 0, 0, s, s)
        c.restoreState()
        if self.ring:
            c.saveState()
            c.setStrokeColor(col(self.ring))
            c.setLineWidth(max(2.0, s * 0.045))
            c.drawPath(self._path(c), stroke=1, fill=0)
            c.restoreState()


_photo_cache: dict = {}


def photo_reader(path: str, zoom: float = 1.0, fx: float = 0.5, fy: float = 0.35):
    """Square crop (zoom + focus point), EXIF-rotated, downscaled JPEG as an ImageReader; None if unreadable."""
    if not path:
        return None
    try:
        st = os.stat(path)
        key = (path, st.st_mtime_ns, st.st_size, round(zoom, 2), round(fx, 2), round(fy, 2))
        if key in _photo_cache:
            return _photo_cache[key]
        from PIL import Image, ImageOps
        im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        w, h = im.size
        side = max(8, int(min(w, h) / max(1.0, zoom)))
        x0 = int(min(max(fx * w - side / 2, 0), w - side))
        y0 = int(min(max(fy * h - side / 2, 0), h - side))
        im = im.crop((x0, y0, x0 + side, y0 + side)).resize((min(side, 700),) * 2)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=90)
        buf.seek(0)
        r = ImageReader(buf)
        if len(_photo_cache) > 40:
            _photo_cache.clear()
        _photo_cache[key] = r
        return r
    except Exception:
        return None


def cv_photo(cv: CV):
    s = cv.style
    return photo_reader(cv.profile.photo, s.photo_zoom, s.photo_x, s.photo_y) if s.show_photo else None


# ------------------------------------------------------------------------------------------------ build
class Look:
    """Paragraph styles + palette for one column (main or sidebar)."""

    def __init__(self, ctx: "Ctx", pal: dict, width: float, narrow: bool):
        s = ctx.s
        self.ctx, self.pal, self.width, self.narrow = ctx, pal, width, narrow
        fs = s.font_size * ctx.k
        reg, bold, ital, _ = ctx.fam
        self.fs, self.leading = fs, fs * s.line_spacing
        pgap = max(0.0, s.paragraph_gap * ctx.k)

        def ps(name, **kw):
            base = dict(fontName=reg, fontSize=fs, leading=fs * s.line_spacing, textColor=col(pal["text"]),
                        spaceBefore=0, spaceAfter=0)
            base.update(kw)
            return ParagraphStyle(name, **base)
        self.body = ps("body", alignment=4 if s.text_align == "justify" else 0, spaceAfter=pgap)
        self.inline = ps("inline", alignment=0)
        self.title = ps("title", fontName=bold if s.title_bold else reg, fontSize=fs * 1.07,
                        leading=fs * 1.07 * s.line_spacing)
        self.sub = ps("sub", textColor=col(pal["muted"]), fontSize=fs * 0.97)
        dfont = {"italic": ital, "bold": bold}.get(s.date_style, reg)
        dcol = col(pal["accent"] if s.date_style == "accent" else pal["muted"])
        self.date_r = ps("date_r", fontName=dfont, textColor=dcol, fontSize=fs * 0.92, alignment=2)
        self.date_l = ps("date_l", fontName=dfont, textColor=dcol, fontSize=fs * 0.92)
        bi = 0 if s.bullet == "none" else fs * 1.05
        self.bullet = ps("bullet", leftIndent=bi, bulletIndent=0, bulletFontName=reg, bulletFontSize=fs,
                         bulletColor=col(pal["accent"]), spaceAfter=pgap * 0.5)
        self.bullet_char = None if s.bullet == "none" else s.bullet

    def link(self, text_html: str, url: str) -> str:
        if not url:
            return text_html
        s = self.ctx.s
        inner = f"<u>{text_html}</u>" if s.link_style == "underline" else text_html
        color = self.pal["accent"] if s.link_style != "plain" else self.pal["text"]
        return f'<a href="{esc(full_url(url))}" color="{color}">{inner}</a>'


class Ctx:
    def __init__(self, cv: CV, k: float = 1.0, total_pages: int = 0):
        self.cv, self.s, self.k, self.total = cv, cv.style, k, total_pages
        self.fam = family(cv.style.font)
        self.hfam = family(cv.style.heading_font) if cv.style.heading_font else self.fam
        self.PW, self.PH = (letter if cv.style.page == "Letter" else A4)
        self.m = cv.style.margin * mm * (0.5 + 0.5 * k)  # margins shrink a little when fitting pages
        s = cv.style
        self.page_bg = s.page_bg or "#FFFFFF"
        # main palette
        self.main_pal = dict(text=s.text_color, muted=s.muted_color, accent=s.accent,
                             heading=s.heading_color or s.accent, bg=self.page_bg)
        # sidebar palette
        sb = s.sidebar_bg or "#F1F4F6"
        dark = {"light": True, "dark": False}.get(s.dark_sidebar_text, lum(sb) < 0.36)  # True = light text
        text = "#F4F4F4" if dark else s.text_color
        muted = mix(text, sb, 0.28) if dark else s.muted_color
        acc = s.accent if contrast(s.accent, sb) >= 3.6 else text
        self.side_pal = dict(text=text, muted=muted, accent=acc, heading=(s.heading_color or acc)
                             if contrast(s.heading_color or acc, sb) >= 2.4 else text, bg=sb, dark=dark)

    def dates(self, it: Item) -> str:
        a, b = it.start.strip(), it.end.strip()
        if it.current:
            b = self.cv.present_word()
        if a and b:
            return f"{a} – {b}"
        return a or b

    def p(self, v: float) -> float:
        return v * self.k


def heading_flow(ctx: Ctx, look: Look, text: str, first: bool = False):
    s = ctx.s
    t = text.upper() if s.heading_caps else text
    return Heading(t, look.width, ctx.hfam[1], s.heading_size * ctx.k, look.pal["heading"], s.heading_style,
                   gap_before=0 if first else ctx.p(s.section_gap), gap_after=ctx.p(5),
                   tracking=s.heading_tracking * ctx.k, radius=s.corner_radius)


def entry_flow(ctx: Ctx, look: Look, it: Item, timeline: bool = False) -> list:
    s = ctx.s
    dates = ctx.dates(it)
    raw_title = esc(it.title)
    if raw_title and s.title_bold:
        raw_title = f"<b>{raw_title}</b>"
    title = look.link(raw_title, it.url) if raw_title else ""
    org = esc(it.subtitle)
    if org:
        org = {"italic": f"<i>{org}</i>", "bold": f"<b>{org}</b>",
               "accent": f'<font color="{look.pal["accent"]}">{org}</font>'}.get(s.org_style, org)
    loc = esc(it.location) if s.show_location else ""
    pos = s.date_position
    eff_w = look.width - (14.0 if timeline else 0.0)
    if look.narrow and pos in ("right", "left"):
        pos = "below"
    if timeline and pos == "left":
        pos = "right"
    body: list = []
    if it.text.strip():
        body.append(safe_para(rich(it.text), look.body))
    for b in it.bullets:
        if b.strip():
            body.append(safe_para(rich(b.strip()), look.bullet, bulletText=look.bullet_char))
    gaps = [Spacer(1, ctx.p(s.item_gap) / (2 if s.entry_divider else 1))]
    if s.entry_divider:
        gaps += [HRFlowable(width="100%", thickness=0.5, color=col(mix(look.pal["muted"], look.pal["bg"], 0.65)),
                            spaceBefore=0, spaceAfter=0), Spacer(1, ctx.p(s.item_gap) / 2)]
    for g in gaps:
        g._gap = True
    ds = esc(dates)

    if pos == "inline":
        bits = [x for x in (title, org, loc) if x]
        line = "  |  ".join(bits)
        if ds:
            line += f'  <font color="{look.pal["muted"]}" size="{look.fs * 0.92:.1f}">({ds})</font>'
        head = [safe_para(line, look.inline)] if line else []
    else:
        head = []
        if title:
            head.append(safe_para(title, look.title))
        sub = "  ·  ".join(x for x in (org, loc) if x)
        if sub:
            head.append(safe_para(sub, look.sub))
        if pos == "below" and ds:
            head.append(safe_para(ds, look.date_l))
    if pos == "right" and ds and head:
        dw = min(pdfmetrics.stringWidth(dates, ctx.fam[0], look.fs * 0.92) + 8, eff_w * 0.42)
        t = Table([[head, safe_para(ds, look.date_r)]], colWidths=[eff_w - dw, dw])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
        head = [t]
    if pos == "left" and head:
        dw = max(eff_w * 0.2, 54)
        rows = [[safe_para(ds, look.date_l), head]] + [["", b] for b in body]
        t = Table(rows, colWidths=[dw, eff_w - dw])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
        return [t] + gaps
    if not head:
        return body + gaps if body else []
    if timeline:
        rail = mix(look.pal["accent"], look.pal["bg"], 0.72)
        te = TimelineEntry(head + body + [Spacer(1, ctx.p(s.item_gap) * 0.6)], look.width, look.pal["accent"], rail)
        return [te]
    first = [head[0]] + head[1:] + body[:1]
    return [KeepTogether(first)] + body[1:] + gaps


def section_flow(ctx: Ctx, look: Look, sec: Section, is_first: bool = False,
                 timeline: bool = False, boxed: bool = False) -> list:
    s = ctx.s
    kind = sec.kind
    if kind == "skill":
        items = [i for i in sec.items if i.visible and i.title.strip()]
    else:
        items = [i for i in sec.items if i.visible and (i.title or i.subtitle or i.text or i.bullets)]
    if kind == "text":
        if not sec.text.strip():
            return []
    elif not items:
        return []
    prefix: list = [PageBreak()] if (sec.page_break and not is_first) else []
    inner_look = Look(ctx, look.pal, max(40.0, look.width - 20.0), look.narrow) if boxed else look
    out: list = [heading_flow(ctx, inner_look, ctx.cv.section_title(sec), first=boxed)]
    pal = inner_look.pal
    if kind == "text":
        out.append(safe_para(rich(sec.text), inner_look.body))
    elif kind == "entry":
        use_tl = timeline and sec.type in ("experience", "education", "projects", "volunteering")
        for it in items:
            out += entry_flow(ctx, inner_look, it, timeline=use_tl)
        while out and getattr(out[-1], "_gap", False):
            out.pop()
    elif kind == "list":
        paras = []
        for it in items:
            line = inner_look.link(esc(it.title), it.url)
            if it.subtitle:
                line += f' <font color="{pal["muted"]}">— {esc(it.subtitle)}</font>'
            if it.start.strip():
                line += f' <font color="{pal["muted"]}">({esc(it.start.strip())})</font>'
            paras.append(safe_para(line, inner_look.bullet, bulletText=inner_look.bullet_char))
        out += grid(paras, sec.cols, inner_look.width)
    else:  # skill
        names = [it.title.strip() for it in items if it.title.strip()]
        st = sec.skill_style or s.skill_style
        reg = ctx.fam[0]
        if st in ("tags", "pills_outlined"):
            dark = pal.get("dark")
            bg = mix("#FFFFFF", pal["bg"], 0.82) if dark else mix(pal["accent"], pal["bg"], 0.86)
            fg = pal["accent"] if st == "pills_outlined" and not dark else pal["text"]
            out.append(Chips(names, inner_look.width, reg, inner_look.fs * 0.93, bg, fg,
                             outlined=(st == "pills_outlined"), border_color=pal["accent"], radius=s.corner_radius))
        elif st in ("bars", "dots", "stars"):
            track = mix(pal["text"], pal["bg"], 0.82)
            for it in items:
                out.append(SkillRow(it.title, it.level, inner_look.width, reg, inner_look.fs, inner_look.leading, st,
                                    pal["accent"], pal["text"], track))
                out.append(Spacer(1, 3))
            if out and isinstance(out[-1], Spacer):
                out.pop()
        elif st == "comma":
            out.append(safe_para("  ·  ".join(esc(n) for n in names), inner_look.body))
        else:  # text
            out += grid([safe_para(esc(n), inner_look.body) for n in names], sec.cols, inner_look.width)
    if boxed:
        card_bg = "#FFFFFF" if lum(ctx.page_bg) < 0.98 else mix(pal["accent"], ctx.page_bg, 0.96)
        border = mix(pal["muted"], ctx.page_bg, 0.78)
        return prefix + [Spacer(1, 0 if is_first else ctx.p(s.section_gap) * 0.55),
                         RoundedBox(out, look.width, card_bg, border=border, pad_x=10, pad_y=8,
                                    radius=s.corner_radius, space_after=2)]
    return prefix + out


def grid(paras: list, cols: int, width: float, gap: float = 10) -> list:
    """Paragraphs in 1-3 columns (1 = simple stack)."""
    if not paras:
        return []
    cols = max(1, min(3, int(cols or 1)))
    if cols == 1 or len(paras) < 2:
        out = []
        for p in paras:
            out += [p, Spacer(1, 1.5)]
        return out[:-1]
    cw = (width - gap * (cols - 1)) / cols
    n = -(-len(paras) // cols)  # fill column by column so the list reads top to bottom
    rows = [[paras[c * n + r] if c * n + r < len(paras) else "" for c in range(cols)] for r in range(n)]
    t = Table(rows, colWidths=[cw + gap] * (cols - 1) + [cw], hAlign="LEFT")
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-2, -1), gap), ("RIGHTPADDING", (-1, 0), (-1, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5)]))
    return [t]


def contact_items(cv: CV) -> list[tuple[str, str, str]]:
    p = cv.profile
    out = []
    if p.email.strip():
        out.append(("email", p.email.strip(), "mailto:" + p.email.strip()))
    if p.phone.strip():
        out.append(("phone", p.phone.strip(), "tel:" + re.sub(r"[^\d+]", "", p.phone)))
    if p.location.strip():
        out.append(("location", p.location.strip(), ""))
    for l in p.links:
        if l.url.strip() or l.label.strip():
            out.append(("link", l.label.strip() or short_url(l.url), full_url(l.url)))
    return out


def contact_block(ctx: Ctx, width: float, pal: dict, vertical: bool, align="left", color=None) -> Flowable | None:
    items = contact_items(ctx.cv)
    if not items:
        return None
    s = ctx.s
    mode = s.contact_style if s.contact_style in ("icons", "text", "pills") else "icons"
    link_color = color or (pal["accent"] if s.link_style != "plain" else pal["text"])
    dark = pal.get("dark") or lum(pal.get("bg", "#FFFFFF")) < 0.36
    pill_bg = mix("#FFFFFF", pal["bg"], 0.84) if dark else mix(pal["accent"], pal["bg"], 0.90)
    return ContactBlock(items, width, ctx.fam[0], s.font_size * ctx.k * 0.95, color or pal["text"],
                        link_color, mode, vertical, align, underline=s.link_style == "underline",
                        sep_color=mix(pal["text"], pal["bg"], 0.6), pill_bg=pill_bg, radius=s.corner_radius)


def name_paras(ctx: Ctx, width: float, text: str, head: str, align: str, shrink: bool = False):
    s, cv = ctx.s, ctx.cv
    al = {"left": 0, "center": 1, "right": 2}.get(align, 0)
    nm = cv.profile.name.strip() or "Your Name"
    if s.name_caps:
        nm = nm.upper()
    size = s.name_size * ctx.k
    if shrink:  # narrow column: make the longest word fit
        longest = max(nm.split(), key=len, default="")
        wmax = pdfmetrics.stringWidth(longest, ctx.hfam[1], size)
        if wmax > width:
            size = max(14, size * width / wmax * 0.98)
    ns = ParagraphStyle("name", fontName=ctx.hfam[1], fontSize=size, leading=size * 1.1, textColor=col(text), alignment=al)
    out = [safe_para(esc(nm), ns)]
    if cv.profile.headline.strip():
        hl = cv.profile.headline.strip()
        hs = ParagraphStyle("headline", fontName=ctx.fam[0], fontSize=s.headline_size * ctx.k,
                            leading=s.headline_size * ctx.k * 1.25, textColor=col(head), alignment=al, spaceBefore=2)
        out.append(safe_para(esc(hl.upper() if s.headline_caps else hl), hs))
    return out


_ZERO = [("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
         ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]


def header_flow(ctx: Ctx, width: float, text: str, head: str, pal: dict, link_color=None, ring=None,
                allow_photo: bool = True) -> list:
    """Name + headline + contact (+ photo) for single / banner / split / card / timeline / boxed layouts."""
    s, cv = ctx.s, ctx.cv
    align = s.name_align
    stack = name_paras(ctx, width, text, head, align)
    cb = contact_block(ctx, width, pal, False, align, link_color)
    reader = cv_photo(cv) if allow_photo else None
    ps = s.photo_size * mm * (0.6 + 0.4 * ctx.k)
    if reader is None:
        out = stack
        if cb:
            out = out + [Spacer(1, ctx.p(7)), cb]
        return out
    ph = Photo(reader, ps, s.photo_shape, ring if s.photo_ring else None)
    pos = s.photo_position
    if pos == "auto":
        pos = {"left": "right", "right": "left", "center": "top"}.get(align, "right")
    gap = 14
    if pos == "top":
        wrap_ph = Table([[ph]], colWidths=[width])
        wrap_ph.setStyle(TableStyle(_ZERO + [("ALIGN", (0, 0), (-1, -1), {"left": "LEFT", "right": "RIGHT"}.get(align, "CENTER"))]))
        out = [wrap_ph, Spacer(1, 6)] + stack
        if cb:
            out += [Spacer(1, ctx.p(7)), cb]
        return out
    tw = max(80.0, width - ps - gap)
    stack = name_paras(ctx, tw, text, head, align)
    cb = contact_block(ctx, tw, pal, False, align, link_color)
    cell = stack + ([Spacer(1, ctx.p(7)), cb] if cb else [])
    right = pos == "right"
    cells = [cell, ph] if right else [ph, cell]
    widths = [tw + gap, ps] if right else [ps + gap, tw]
    t = Table([cells], colWidths=widths)
    t.setStyle(TableStyle(_ZERO + [("RIGHTPADDING", (0, 0), (0, 0), gap)]))
    return [t]


def measure(flows: list, width: float) -> float:
    h = 0.0
    for f in flows:
        _, fh = f.wrap(width, 10000)
        h += fh + getattr(f, "spaceBefore", 0) + getattr(f, "spaceAfter", 0)
    return h


def _make_canvas_decorators(ctx: Ctx):
    s, cv, PW, PH, m = ctx.s, ctx.cv, ctx.PW, ctx.PH, ctx.m

    def footer(canv):
        if s.footer == "none":
            return
        canv.saveState()
        canv.setFont(ctx.fam[0], 7.5)
        canv.setFillColor(col(s.muted_color))
        parts = []
        if s.footer in ("name", "both") and cv.profile.name.strip():
            parts.append(cv.profile.name.strip())
        if s.footer in ("page", "both"):
            n = canv.getPageNumber()
            parts.append(f"{n} / {ctx.total}" if ctx.total > 1 else str(n))
        if parts:
            canv.drawCentredString(PW / 2, m * 0.45, "  ·  ".join(parts))
        canv.restoreState()

    def deco(canv):
        bar = s.accent_bar
        if bar != "none":
            canv.saveState()
            canv.setFillColor(col(s.accent))
            t = 7
            if bar == "top":
                canv.rect(0, PH - t, PW, t, stroke=0, fill=1)
            elif bar == "bottom":
                canv.rect(0, 0, PW, t, stroke=0, fill=1)
            elif bar == "left":
                canv.rect(0, 0, t, PH, stroke=0, fill=1)
            elif bar == "right":
                canv.rect(PW - t, 0, t, PH, stroke=0, fill=1)
            canv.restoreState()
        pb = s.page_border
        if pb != "none":
            canv.saveState()
            ins = max(6.0, m * 0.45)
            bcol = col(s.accent if pb == "accent" else mix(s.muted_color, ctx.page_bg, 0.5))
            canv.setStrokeColor(bcol)
            canv.setLineWidth(1.4 if pb == "accent" else 0.7)
            canv.rect(ins, ins, PW - 2 * ins, PH - 2 * ins, stroke=1, fill=0)
            if pb == "double":
                canv.setLineWidth(0.45)
                canv.rect(ins + 3, ins + 3, PW - 2 * (ins + 3), PH - 2 * (ins + 3), stroke=1, fill=0)
            canv.restoreState()

    def make_on(extra=None):
        def on(canv, doc):
            if ctx.page_bg.upper() != "#FFFFFF":
                canv.setFillColor(col(ctx.page_bg))
                canv.rect(0, 0, PW, PH, stroke=0, fill=1)
            if extra:
                extra(canv)
            deco(canv)
            footer(canv)
        return on

    return make_on


def _build_cv_parts(ctx: Ctx) -> tuple[list[PageTemplate], list]:
    """Build (pageTemplates, story) for the CV portion of a document."""
    cv, s, PW, PH, m = ctx.cv, ctx.s, ctx.PW, ctx.PH, ctx.m
    tpl = s.template
    cw = PW - 2 * m
    secs = [x for x in cv.sections if x.visible]
    name_col = s.accent if s.name_color == "accent" else s.text_color
    head_col = s.muted_color if s.name_color == "accent" else s.accent
    make_on = _make_canvas_decorators(ctx)
    keep_cols = s.multipage_mode == "keep_columns"

    def frame(x, y, w, h):
        return Frame(x, y, max(20.0, w), max(20.0, h), leftPadding=0, rightPadding=0,
                     topPadding=0, bottomPadding=0, showBoundary=0)

    def flows(look: Look, subset: list[Section], timeline: bool = False, boxed: bool = False) -> list:
        out: list = []
        first = True
        for sec in subset:
            sf = section_flow(ctx, look, sec, is_first=first, timeline=timeline, boxed=boxed)
            if sf:
                out += sf
                first = False
        return out

    def hdiv(width: float) -> list:
        if s.header_divider == "none":
            return []
        return [HeaderDivider(width, s.header_divider, s.accent)]

    story: list = []
    main_look = Look(ctx, ctx.main_pal, cw, False)
    left = s.side_position != "right"

    if tpl in ("single", "banner", "banner_split", "split", "minimal_split", "card_header", "timeline", "boxed"):
        two = tpl in ("split", "banner_split", "minimal_split")
        band = tpl in ("banner", "banner_split")
        card_hdr = tpl == "card_header"
        first: list = []
        extra_first = None

        if band:
            bg = s.header_bg or s.accent
            bt = on_color(bg)
            bpal = dict(text=bt, muted=bt, accent=bt, heading=bt, bg=bg)
            inner = header_flow(ctx, cw, bt, bt, bpal, link_color=bt, ring=bt)
            hdr_t = Table([[inner]], colWidths=[PW])
            hdr_t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), col(bg)), ("LEFTPADDING", (0, 0), (-1, -1), m),
                                       ("RIGHTPADDING", (0, 0), (-1, -1), m), ("TOPPADDING", (0, 0), (-1, -1), m * 0.85),
                                       ("BOTTOMPADDING", (0, 0), (-1, -1), m * 0.65), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
            _, hh = hdr_t.wrap(PW, PH)
            hh += 1
            first.append(frame(0, PH - hh, PW, hh))
            story += [hdr_t, FrameBreak()]
            body_top = PH - hh - m * 0.7
        elif card_hdr:
            cbg = s.header_bg or mix(s.accent, ctx.page_bg, 0.90)
            ct = on_color(cbg) if lum(cbg) < 0.36 else name_col
            ch = mix(ct, cbg, 0.25) if lum(cbg) < 0.36 else head_col
            cpal = dict(text=ct, muted=ch, accent=ct if lum(cbg) < 0.36 else s.accent, heading=ct, bg=cbg, dark=lum(cbg) < 0.36)
            inner = header_flow(ctx, cw - 24, ct, ch, cpal, link_color=ct if lum(cbg) < 0.36 else None,
                                ring=ct if lum(cbg) < 0.36 else s.accent)
            card = RoundedBox(inner, cw, cbg, border=s.accent, pad_x=12, pad_y=10, radius=s.corner_radius, space_after=4)
            story.append(card)
            story += hdiv(cw)
            body_top = PH - m
        elif two:
            hdr = header_flow(ctx, cw, name_col, head_col, ctx.main_pal, ring=s.accent)
            if tpl == "minimal_split" and s.header_divider == "none":
                hdr += [HeaderDivider(cw, "line", s.accent)]
            else:
                hdr += hdiv(cw)
            hh = measure(hdr, cw) + 2
            first.append(frame(m, PH - m - hh, cw, hh))
            story += hdr + [FrameBreak()]
            body_top = PH - m - hh - ctx.p(6)
        else:
            story += header_flow(ctx, cw, name_col, head_col, ctx.main_pal, ring=s.accent)
            story += hdiv(cw)
            body_top = PH - m

        bh = max(40.0, body_top - m)
        if two:
            gap = s.column_gap * mm
            sw = cw * s.sidebar_width / 100
            mw = cw - sw - gap
            sx = m if left else m + mw + gap
            mx = m + sw + gap if left else m
            side_look = Look(ctx, ctx.main_pal, sw, True)
            main_l = Look(ctx, ctx.main_pal, mw, False)
            main_secs = [x for x in secs if x.column != "side"]
            side_secs = [x for x in secs if x.column == "side"]
            first += [frame(sx, m, sw, bh), frame(mx, m, mw, bh)]
            if keep_cols:
                later = [frame(mx, m, mw, PH - 2 * m)]
            else:
                later = [frame(m, m, cw, PH - 2 * m)]
            side_f = flows(side_look, side_secs) or [Spacer(1, 1)]
            story += [KeepInFrame(sw, bh, side_f, mode="shrink"), FrameBreak()] + flows(main_l, main_secs)
            if tpl == "minimal_split":
                div_x = (sx + sw + gap / 2) if left else (mx + mw + gap / 2)
                div_top = body_top
                def draw_vdiv(canv, x=div_x, top=div_top):
                    canv.saveState()
                    canv.setStrokeColor(col(mix(s.muted_color, ctx.page_bg, 0.7)))
                    canv.setLineWidth(0.6)
                    canv.line(x, m, x, top)
                    canv.restoreState()
                extra_first = draw_vdiv
        else:
            first.append(frame(m, m, cw, bh))
            later = [frame(m, m, cw, PH - 2 * m)]
            story += flows(main_look, secs, timeline=(tpl == "timeline"), boxed=(tpl == "boxed"))

        on_first = make_on(extra_first)
        on_later = make_on(extra_first if (tpl == "minimal_split" and keep_cols) else None)
        templates = [PageTemplate("first", first, onPage=on_first, autoNextPageTemplate="later"),
                     PageTemplate("later", later, onPage=on_later)]

    else:  # sidebar / sidebar_name
        main_secs = [x for x in secs if x.column != "side"]
        side_secs = [x for x in secs if x.column == "side"]
        sbw = PW * s.sidebar_width / 100 + m * 0.35
        pad = m * 0.8
        sx = pad if left else PW - sbw + pad
        sw = sbw - 2 * pad
        mgap = m * 0.9
        mx = sbw + mgap if left else m
        mw = PW - sbw - mgap - m
        sp = ctx.side_pal
        side_look = Look(ctx, sp, sw, True)
        main_l = Look(ctx, ctx.main_pal, mw, False)
        side: list = []
        reader = cv_photo(cv)
        named = tpl == "sidebar_name"
        if reader is not None:
            ps = min(s.photo_size * mm * (0.6 + 0.4 * ctx.k), sw)
            t = Table([[Photo(reader, ps, s.photo_shape, sp["text"] if s.photo_ring else None)]], colWidths=[sw])
            al = {"left": "LEFT", "right": "RIGHT"}.get(s.name_align, "CENTER") if named else "CENTER"
            t.setStyle(TableStyle(_ZERO + [("ALIGN", (0, 0), (-1, -1), al)]))
            side += [t, Spacer(1, ctx.p(8))]
        if named:
            side += name_paras(ctx, sw, sp["text"], sp["muted"], s.name_align, shrink=True) + [Spacer(1, ctx.p(6))]
        cb = contact_block(ctx, sw, sp, True)
        if cb:
            side += [heading_flow(ctx, side_look, TITLES_CONTACT(cv)), cb]
        side += flows(side_look, side_secs)
        sh = PH - 2 * m
        first = [frame(sx, m, sw, sh), frame(mx, m, mw, sh)]
        later = [frame(mx, m, mw, sh)] if keep_cols else [frame(m, m, cw, sh)]
        head = [] if named else name_paras(ctx, mw, name_col, head_col, s.name_align) + hdiv(mw)
        story = [KeepInFrame(sw, sh, side or [Spacer(1, 1)], mode="shrink"), FrameBreak()] + head + flows(main_l, main_secs)
        bx = 0 if left else PW - sbw

        def side_bg(canv, bx=bx, sbw=sbw):
            canv.setFillColor(col(s.sidebar_bg or "#F1F4F6"))
            canv.rect(bx, 0, sbw, PH, stroke=0, fill=1)

        on_first = make_on(side_bg)
        on_later = make_on(side_bg if keep_cols else None)
        templates = [PageTemplate("first", first, onPage=on_first, autoNextPageTemplate="later"),
                     PageTemplate("later", later, onPage=on_later)]

    return templates, story


def _build_cover_parts(ctx: Ctx) -> tuple[list[PageTemplate], list]:
    """Build (pageTemplates, story) for a Cover Letter matching the CV's visual identity."""
    cv, s, cl, PW, PH, m = ctx.cv, ctx.s, ctx.cv.cover_letter, ctx.PW, ctx.PH, ctx.m
    cw = PW - 2 * m
    name_col = s.accent if s.name_color == "accent" else s.text_color
    head_col = s.muted_color if s.name_color == "accent" else s.accent
    make_on = _make_canvas_decorators(ctx)

    def frame(x, y, w, h):
        return Frame(x, y, max(20.0, w), max(20.0, h), leftPadding=0, rightPadding=0,
                     topPadding=0, bottomPadding=0, showBoundary=0)

    story: list = []
    first_frames: list = []
    band = s.template in ("banner", "banner_split")
    card_hdr = s.template == "card_header"

    if band:
        bg = s.header_bg or s.accent
        bt = on_color(bg)
        bpal = dict(text=bt, muted=bt, accent=bt, heading=bt, bg=bg)
        inner = header_flow(ctx, cw, bt, bt, bpal, link_color=bt, ring=bt, allow_photo=s.show_photo_in_cover)
        hdr_t = Table([[inner]], colWidths=[PW])
        hdr_t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), col(bg)), ("LEFTPADDING", (0, 0), (-1, -1), m),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), m), ("TOPPADDING", (0, 0), (-1, -1), m * 0.85),
                                   ("BOTTOMPADDING", (0, 0), (-1, -1), m * 0.65), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        _, hh = hdr_t.wrap(PW, PH)
        hh += 1
        first_frames.append(frame(0, PH - hh, PW, hh))
        story += [hdr_t, FrameBreak()]
        body_top = PH - hh - m * 0.8
    elif card_hdr:
        cbg = s.header_bg or mix(s.accent, ctx.page_bg, 0.90)
        ct = on_color(cbg) if lum(cbg) < 0.36 else name_col
        ch = mix(ct, cbg, 0.25) if lum(cbg) < 0.36 else head_col
        cpal = dict(text=ct, muted=ch, accent=ct if lum(cbg) < 0.36 else s.accent, heading=ct, bg=cbg, dark=lum(cbg) < 0.36)
        inner = header_flow(ctx, cw - 24, ct, ch, cpal, link_color=ct if lum(cbg) < 0.36 else None,
                            ring=ct if lum(cbg) < 0.36 else s.accent, allow_photo=s.show_photo_in_cover)
        story.append(RoundedBox(inner, cw, cbg, border=s.accent, pad_x=12, pad_y=10, radius=s.corner_radius, space_after=8))
        body_top = PH - m
    else:
        story += header_flow(ctx, cw, name_col, head_col, ctx.main_pal, ring=s.accent, allow_photo=s.show_photo_in_cover)
        story.append(HeaderDivider(cw, s.header_divider if s.header_divider != "none" else "line", s.accent, gap_before=8, gap_after=10))
        body_top = PH - m

    first_frames.append(frame(m, m, cw, max(40.0, body_top - m)))
    later_frames = [frame(m, m, cw, PH - 2 * m)]

    reg, bold, ital, _ = ctx.fam
    cfs = max(8.5, s.cover_font_size * ctx.k)
    lead = cfs * max(1.32, s.line_spacing)
    p_muted = ParagraphStyle("cl_muted", fontName=reg, fontSize=cfs * 0.92, leading=cfs * 1.3, textColor=col(s.muted_color))
    p_recip = ParagraphStyle("cl_recip", fontName=bold, fontSize=cfs, leading=cfs * 1.35, textColor=col(s.text_color))
    p_subj = ParagraphStyle("cl_subj", fontName=bold, fontSize=cfs * 1.08, leading=cfs * 1.4, textColor=col(s.accent), spaceBefore=10, spaceAfter=10)
    p_body = ParagraphStyle("cl_body", fontName=reg, fontSize=cfs, leading=lead, textColor=col(s.text_color),
                            alignment=4 if s.text_align == "justify" else 0, spaceAfter=cfs * 0.85)
    p_sign = ParagraphStyle("cl_sign", fontName=ctx.hfam[1], fontSize=cfs * 1.1, leading=cfs * 1.4, textColor=col(name_col), spaceBefore=4)

    date_str = cl.date.strip() or datetime.date.today().strftime("%B %d, %Y")
    story.append(Spacer(1, 6))
    story.append(safe_para(esc(date_str), p_muted))
    story.append(Spacer(1, 10))

    recip_lines = []
    if cl.recipient_name.strip():
        recip_lines.append(safe_para(esc(cl.recipient_name.strip()), p_recip))
    if cl.recipient_title.strip():
        recip_lines.append(safe_para(esc(cl.recipient_title.strip()), p_muted))
    if cl.company.strip():
        recip_lines.append(safe_para(esc(cl.company.strip()), p_recip if not cl.recipient_name.strip() else p_muted))
    if cl.company_address.strip():
        recip_lines.append(safe_para(rich(cl.company_address.strip()), p_muted))
    if recip_lines:
        story += recip_lines + [Spacer(1, 8)]

    if cl.subject.strip():
        story.append(safe_para(esc(cl.subject.strip()), p_subj))
    if cl.salutation.strip():
        story.append(safe_para(esc(cl.salutation.strip()), p_body))

    body_text = (cl.body or "").strip()
    if body_text:
        for para in re.split(r"\n\s*\n", body_text):
            para = para.strip()
            if para:
                story.append(safe_para(rich(para), p_body))
    else:
        story.append(safe_para("<i>Write your cover letter in the Cover Letter tab, or pick a starter template.</i>", p_muted))

    story.append(Spacer(1, 6))
    if cl.closing.strip():
        story.append(safe_para(esc(cl.closing.strip()), ParagraphStyle("cl_close", parent=p_body, spaceAfter=4)))
    sig = cl.signature.strip() or cv.profile.name.strip() or "Your Name"
    story.append(safe_para(esc(sig), p_sign))

    on = make_on()
    templates = [PageTemplate("cl_first", first_frames, onPage=on, autoNextPageTemplate="cl_later"),
                 PageTemplate("cl_later", later_frames, onPage=on)]
    return templates, story


def build(cv: CV, k: float = 1.0, total_pages: int = 0) -> tuple[bytes, int]:
    ctx = Ctx(cv, k, total_pages)
    buf = io.BytesIO()
    templates, story = _build_cv_parts(ctx)
    doc = BaseDocTemplate(buf, pagesize=(ctx.PW, ctx.PH), pageTemplates=templates, leftMargin=0, rightMargin=0,
                          topMargin=0, bottomMargin=0, title=f"{cv.profile.name or 'CV'} - CV",
                          author=cv.profile.name or "", creator="Sablja CV Builder")
    doc.build(story)
    return buf.getvalue(), doc.page


def build_cover_letter(cv: CV, total_pages: int = 0) -> tuple[bytes, int]:
    ctx = Ctx(cv, 1.0, total_pages)
    buf = io.BytesIO()
    templates, story = _build_cover_parts(ctx)
    doc = BaseDocTemplate(buf, pagesize=(ctx.PW, ctx.PH), pageTemplates=templates, leftMargin=0, rightMargin=0,
                          topMargin=0, bottomMargin=0, title=f"{cv.profile.name or 'CV'} - Cover Letter",
                          author=cv.profile.name or "", creator="Sablja CV Builder")
    doc.build(story)
    return buf.getvalue(), doc.page


def build_combined(cv: CV, k: float = 1.0, total_pages: int = 0) -> tuple[bytes, int]:
    """Cover Letter (page 1+) followed by the CV pages in one cohesive PDF."""
    ctx_cl = Ctx(cv, 1.0, total_pages)
    ctx_cv = Ctx(cv, k, total_pages)
    cl_tpls, cl_story = _build_cover_parts(ctx_cl)
    cv_tpls, cv_story = _build_cv_parts(ctx_cv)
    buf = io.BytesIO()
    story = cl_story + [NextPageTemplate("first"), PageBreak()] + cv_story
    doc = BaseDocTemplate(buf, pagesize=(ctx_cv.PW, ctx_cv.PH), pageTemplates=cl_tpls + cv_tpls,
                          leftMargin=0, rightMargin=0, topMargin=0, bottomMargin=0,
                          title=f"{cv.profile.name or 'CV'} - Application",
                          author=cv.profile.name or "", creator="Sablja CV Builder")
    doc.build(story)
    return buf.getvalue(), doc.page


def TITLES_CONTACT(cv: CV) -> str:
    from .model import TITLES
    return TITLES.get(cv.style.language, TITLES["en"])["contact"]


def render_pdf(cv: CV) -> tuple[bytes, int]:
    """Returns (pdf bytes, page count). Honours 'fit to N pages' and footers with page totals."""
    s = cv.style
    k = 1.0
    pdf, n = build(cv, k)
    if s.fit_pages and n > s.fit_pages:
        for k in (0.96, 0.92, 0.88, 0.84, 0.8, 0.76, 0.72, 0.68, 0.64, 0.6):
            pdf, n = build(cv, k)
            if n <= s.fit_pages:
                break
    if s.footer in ("page", "both") and n > 1:
        pdf, n = build(cv, k, total_pages=n)
    return pdf, n


def render_cover_letter_pdf(cv: CV) -> tuple[bytes, int]:
    """Render the Cover Letter as a standalone PDF matching the CV's style."""
    pdf, n = build_cover_letter(cv)
    if cv.style.footer in ("page", "both") and n > 1:
        pdf, n = build_cover_letter(cv, total_pages=n)
    return pdf, n


def render_combined_pdf(cv: CV) -> tuple[bytes, int]:
    """Render Cover Letter + CV together in one PDF (honouring fit_pages on the CV portion)."""
    s = cv.style
    k = 1.0
    if s.fit_pages:
        _, cn = build(cv, k)
        if cn > s.fit_pages:
            for k in (0.96, 0.92, 0.88, 0.84, 0.8, 0.76, 0.72, 0.68, 0.64, 0.6):
                _, cn = build(cv, k)
                if cn <= s.fit_pages:
                    break
    pdf, n = build_combined(cv, k)
    if s.footer in ("page", "both") and n > 1:
        pdf, n = build_combined(cv, k, total_pages=n)
    return pdf, n


def save_pdf(cv: CV, path) -> int:
    pdf, n = render_pdf(cv)
    Path(path).write_bytes(pdf)
    return n


def pdf_to_png(pdf: bytes, scale: float = 1.5) -> list[bytes]:
    """Rasterise every page (for the live preview)."""
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(pdf)
    out = []
    try:
        for i in range(len(doc)):
            img = doc[i].render(scale=scale).to_pil()
            b = io.BytesIO()
            img.save(b, "PNG")
            out.append(b.getvalue())
    finally:
        doc.close()
    return out
