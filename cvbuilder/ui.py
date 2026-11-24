"""Flet UI: editor on the left (Content / Style tabs), live PDF preview on the right."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import shutil
import time
from pathlib import Path

import flet as ft

from . import model as M
from .presets import PALETTES, PRESETS
from .render import TEMPLATES, available_fonts, lum, pdf_to_png, render_pdf

ROOT = Path(__file__).resolve().parent.parent
ICON_ICO, ICON_PNG = ROOT / "assets" / "icon.ico", ROOT / "assets" / "icon.png"
TINY_PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")

SWATCHES = ["#111111", "#33383D", "#4A6572", "#1B3A6B", "#1F6F8B", "#0F8B8D", "#2F6B4F", "#5B8C2A", "#B07D1A",
            "#D9622B", "#C0392B", "#8A1C3B", "#C2456B", "#5B3FA0", "#7A4EAB", "#1F2A37", "#0F1720", "#F1F4F6",
            "#EAF2F5", "#FBEEE6", "#F6E9ED", "#E9F2EC", "#FFFFFF", "#666666"]
# kept when a preset is applied: the user's own choices about photo / page / language
KEEP_ON_PRESET = {"show_photo", "language", "page", "fit_pages", "footer", "photo_position", "photo_zoom", "photo_x",
                  "photo_y", "margin"}

OPT = {
    "heading_style": [("underline", "Underline"), ("overline", "Overline"), ("bar", "Left bar"), ("filled", "Filled band"),
                      ("boxed", "Boxed"), ("dotted", "Dotted line"), ("sideline", "Line beside title"), ("plain", "Plain")],
    "date_position": [("right", "Right-aligned"), ("below", "Below title"), ("inline", "Inline"), ("left", "Left column (timeline)")],
    "date_style": [("muted", "Muted"), ("italic", "Italic"), ("accent", "Accent colour"), ("bold", "Bold")],
    "bullet": [("•", "Dot  •"), ("–", "Dash  –"), ("›", "Arrow  ›"), ("none", "None")],
    "org_style": [("italic", "Italic"), ("bold", "Bold"), ("plain", "Plain"), ("accent", "Accent colour")],
    "skill_style": [("tags", "Tags"), ("bars", "Level bars"), ("dots", "Level dots"), ("text", "Plain list"), ("comma", "One line")],
    "contact_style": [("icons", "Icons"), ("text", "Text only")],
    "photo_shape": [("circle", "Circle"), ("rounded", "Rounded square"), ("square", "Square")],
    "photo_position": [("auto", "Automatic"), ("right", "Right of name"), ("left", "Left of name"), ("top", "Above name")],
    "name_align": [("left", "Left"), ("center", "Centre"), ("right", "Right")],
    "name_color": [("text", "Text colour"), ("accent", "Accent colour")],
    "text_align": [("left", "Left"), ("justify", "Justified")],
    "accent_bar": [("none", "None"), ("top", "Top"), ("bottom", "Bottom"), ("left", "Left edge"), ("right", "Right edge")],
    "link_style": [("accent", "Accent colour"), ("underline", "Accent + underline"), ("plain", "Plain")],
    "footer": [("none", "None"), ("page", "Page numbers"), ("name", "Name"), ("both", "Name + page numbers")],
    "page": [("A4", "A4"), ("Letter", "US Letter")],
    "side_position": [("left", "Left"), ("right", "Right")],
    "dark_sidebar_text": [("auto", "Automatic"), ("light", "Light text"), ("dark", "Dark text")],
    "fit_pages": [(0, "Off"), (1, "1 page"), (2, "2 pages")],
    "cols": [(1, "1 column"), (2, "2 columns"), (3, "3 columns")],
}
LABELS = {  # field labels per section type: (title, subtitle)
    "experience": ("Job title", "Company"), "education": ("Degree / programme", "School"),
    "projects": ("Project", "Role / link text"), "volunteering": ("Role", "Organisation"),
    "publications": ("Title", "Publisher / venue"), "references": ("Name", "Position, company"),
}
TWO_COL = ("split", "banner_split", "sidebar", "sidebar_name")
SIDEBAR_TPL = ("sidebar", "sidebar_name")


def small_png(path: str, px: int = 80) -> bytes | None:
    try:
        from PIL import Image, ImageOps
        im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        w, h = im.size
        s = min(w, h)
        im = im.crop(((w - s) // 2, 0, (w - s) // 2 + s, s)).resize((px, px))
        b = io.BytesIO()
        im.save(b, "PNG")
        return b.getvalue()
    except Exception:
        return None


def logo_bytes() -> bytes | None:
    try:
        from PIL import Image
        im = Image.open(ICON_PNG).convert("RGBA").resize((64, 64), Image.LANCZOS)
        b = io.BytesIO()
        im.save(b, "PNG")
        return b.getvalue()
    except Exception:
        return None


def variant(cv: M.CV, overrides: dict, keep: set | None = None) -> M.CV:
    """A throw-away copy of the CV with some style overrides (for gallery thumbnails)."""
    c = M.cv_from_dict(M.cv_to_dict(cv))
    for k, v in overrides.items():
        if keep and k in keep:
            continue
        setattr(c.style, k, v)
    return c


class App:
    def __init__(self, page: ft.Page):
        self.page = page
        self.store = M.Store()
        self.tab = "content"
        self.open_sections: set[str] = set()
        self.open_items: set[str] = set()
        self.open_groups: set[str] = {"Layout", "Presets"}
        self.dirty = False
        self.rendering = False
        self.last_pdf: bytes = b""
        self.zoom = 0.9
        self._pngs: list[bytes] = []
        self.fp = ft.FilePicker()
        page.services.append(self.fp)
        self.cv = self._initial_cv()
        self.fonts = available_fonts()
        # undo / redo
        self.undo: list[dict] = []
        self.redo: list[dict] = []
        self._snap: dict = M.cv_to_dict(self.cv)
        self._last_change = 0.0
        # gallery thumbnails
        self._thumb_cache: dict[str, bytes] = {}
        self._thumb_token = 0
        # widgets
        self.cv_pick = ft.Dropdown(dense=True, width=220, on_select=self._pick_cv)
        self.status = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.pages_col = ft.Column(spacing=16, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        self.preview = ft.Column([self.pages_col], scroll=ft.ScrollMode.AUTO, expand=True,
                                 horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        self.editor = ft.Column(scroll=ft.ScrollMode.AUTO, expand=True, spacing=10)
        self.tab_btns = ft.Row(spacing=6)
        self.undo_btn = ft.IconButton(ft.Icons.UNDO, tooltip="Undo", on_click=self.do_undo, disabled=True)
        self.redo_btn = ft.IconButton(ft.Icons.REDO, tooltip="Redo", on_click=self.do_redo, disabled=True)

    # ------------------------------------------------------------------------------------ state / io
    def _initial_cv(self) -> M.CV:
        lst = self.store.list()
        last = self.store.get_state().get("last")
        for cid, _, _ in lst:
            if cid == last:
                return self.store.load(cid)
        if lst:
            return self.store.load(lst[0][0])
        cv = M.sample_cv()
        cv.name = "Sample CV"
        self.store.save(cv)
        return cv

    def toast(self, msg: str, error: bool = False) -> None:
        self.page.show_dialog(ft.SnackBar(ft.Text(msg, color=ft.Colors.WHITE),
                                          bgcolor=ft.Colors.RED_700 if error else ft.Colors.BLUE_GREY_800))

    def changed(self) -> None:
        """Content or style edited: autosave + refresh preview (debounced); starts an undo step per burst."""
        now = time.monotonic()
        if now - self._last_change > 1.2:
            self.undo.append(self._snap)
            del self.undo[:-80]
            self.redo.clear()
            self.undo_btn.disabled, self.redo_btn.disabled = False, True
        self._last_change = now
        self.dirty = True
        if not self.rendering:
            self.rendering = True
            self.page.run_task(self._render_loop)

    def _restore(self, d: dict) -> None:
        self.cv = M.cv_from_dict(d)
        self._snap = d
        self._last_change = time.monotonic()  # don't count the restore itself as a new edit
        self.undo_btn.disabled, self.redo_btn.disabled = not self.undo, not self.redo
        self.dirty = True
        self.build_editor()
        if not self.rendering:
            self.rendering = True
            self.page.run_task(self._render_loop)
        self.page.update()

    def do_undo(self, e=None) -> None:
        if self.undo:
            self.redo.append(M.cv_to_dict(self.cv))
            self._restore(self.undo.pop())

    def do_redo(self, e=None) -> None:
        if self.redo:
            self.undo.append(M.cv_to_dict(self.cv))
            self._restore(self.redo.pop())

    async def _render_loop(self) -> None:
        try:
            while self.dirty:
                await asyncio.sleep(0.3)
                self.dirty = False
                d = M.cv_to_dict(self.cv)
                snap = M.cv_from_dict(d)
                self._snap = d
                try:
                    pdf, n = await asyncio.to_thread(render_pdf, snap)
                    pngs = await asyncio.to_thread(pdf_to_png, pdf, 1.6)
                    await asyncio.to_thread(self.store.save, snap)
                    self.store.set_state(last=snap.id)
                except Exception as err:  # keep the last good preview, show the problem
                    self.status.value = f"Render error: {err}"
                    self.status.color = ft.Colors.ERROR
                    self.page.update()
                    continue
                self.last_pdf = pdf
                self.status.value = f"{n} page{'s' if n != 1 else ''} · saved"
                self.status.color = ft.Colors.ON_SURFACE_VARIANT
                self._show_pages(pngs)
                self.page.update()
        finally:
            self.rendering = False

    def _show_pages(self, pngs: list[bytes]) -> None:
        w = 640 * self.zoom
        h = w * (792 / 612 if self.cv.style.page == "Letter" else 297 / 210)
        self._pngs = pngs
        self.pages_col.controls = [
            ft.Container(ft.Image(src=b, width=w, height=h, fit=ft.BoxFit.FILL), bgcolor=ft.Colors.WHITE,
                         shadow=ft.BoxShadow(blur_radius=14, color=ft.Colors.with_opacity(0.3, ft.Colors.BLACK)))
            for b in pngs]

    def _set_zoom(self, e) -> None:
        self.zoom = e.control.value
        if self._pngs:
            self._show_pages(self._pngs)
            self.page.update()

    # ------------------------------------------------------------------------------------- widgets
    def tf(self, label, obj, attr, multiline=False, **kw) -> ft.TextField:
        def ch(e):
            setattr(obj, attr, e.control.value)
            self.changed()
        if multiline:
            kw.setdefault("min_lines", 2)
            kw.setdefault("max_lines", 8)
        return ft.TextField(label=label, value=getattr(obj, attr) or "", on_change=ch, dense=True,
                            multiline=multiline, **kw)

    def dd(self, label, obj, attr, options, width=None, rebuild=False, expand=False) -> ft.Dropdown:
        cur = getattr(obj, attr)

        def sel(e):
            v = e.control.value
            setattr(obj, attr, type(cur)(v) if isinstance(cur, (int, float)) and not isinstance(cur, bool) else v)
            self.changed()
            if rebuild:
                self.rebuild()
        return ft.Dropdown(label=label, value=str(cur), dense=True, width=width, expand=expand, on_select=sel,
                           options=[ft.DropdownOption(key=str(k), text=t) for k, t in options])

    def sw(self, label, obj, attr, rebuild=False) -> ft.Switch:
        def ch(e):
            setattr(obj, attr, bool(e.control.value))
            self.changed()
            if rebuild:
                self.rebuild()
        return ft.Switch(label=label, value=bool(getattr(obj, attr)), on_change=ch)

    def slider(self, label, obj, attr, lo, hi, step, fmt="{:.1f}") -> ft.Column:
        val = ft.Text(fmt.format(getattr(obj, attr)), size=12, color=ft.Colors.ON_SURFACE_VARIANT)

        def ch(e):
            v = round(e.control.value / step) * step
            setattr(obj, attr, round(v, 3))
            val.value = fmt.format(v)
            self.page.update()
            self.changed()
        return ft.Column([ft.Row([ft.Text(label, size=13, expand=True), val]),
                          ft.Slider(min=lo, max=hi, value=float(getattr(obj, attr)),
                                    divisions=max(1, int(round((hi - lo) / step))), on_change=ch)], spacing=0)

    def color_row(self, label, obj, attr, allow_empty=False, empty_hint="") -> ft.Row:
        box = ft.Container(width=30, height=30, border_radius=6, border=ft.Border.all(1, ft.Colors.OUTLINE),
                           tooltip="Pick a colour")
        field = ft.TextField(label=label, dense=True, expand=True, hint_text=empty_hint if allow_empty else None)

        def paint():
            v = getattr(obj, attr)
            try:
                box.bgcolor = v if v else None
            except Exception:
                pass

        def ch(e):
            v = (e.control.value or "").strip()
            if allow_empty and not v:
                setattr(obj, attr, "")
            elif len(v) in (4, 7) and v.startswith("#") and all(c in "0123456789abcdefABCDEF" for c in v[1:]):
                setattr(obj, attr, v.upper())
            else:
                return
            paint()
            self.changed()
            self.page.update()
        field.value = getattr(obj, attr)
        field.on_change = ch

        def choose(hexv):
            setattr(obj, attr, hexv)
            field.value = hexv
            paint()
            self.page.pop_dialog()
            self.changed()
            self.page.update()

        def open_dialog(e):
            sws = [ft.Container(width=34, height=34, bgcolor=c, border_radius=17,
                                border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT), on_click=lambda ev, c=c: choose(c))
                   for c in SWATCHES]
            self.page.show_dialog(ft.AlertDialog(
                title=ft.Text(label), content=ft.Container(ft.Row(sws, wrap=True, spacing=8, run_spacing=8), width=330),
                actions=[ft.TextButton("Close", on_click=lambda ev: self.page.pop_dialog())]))
        box.on_click = open_dialog
        paint()
        return ft.Row([box, field], spacing=8)

    def group(self, title: str, *controls, icon=None, collapsible: bool = False, hint: str = "") -> ft.Container:
        opened = (title in self.open_groups) or not collapsible

        def toggle(e):
            (self.open_groups.discard if title in self.open_groups else self.open_groups.add)(title)
            self.rebuild()
        head = ft.Row(([ft.Icon(icon, size=18, color=ft.Colors.PRIMARY)] if icon else [])
                      + [ft.Text(title, size=15, weight=ft.FontWeight.W_600, expand=True)]
                      + ([ft.Icon(ft.Icons.EXPAND_LESS if opened else ft.Icons.EXPAND_MORE)] if collapsible else []),
                      spacing=8)
        body = [head]
        if collapsible:
            body = [ft.Container(head, on_click=toggle, ink=True, border_radius=8)]
        if opened:
            if hint:
                body.append(ft.Text(hint, size=12, color=ft.Colors.ON_SURFACE_VARIANT))
            body += list(controls)
        return ft.Container(ft.Column(body, spacing=10), padding=14, border_radius=14,
                            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW)

    def rebuild(self) -> None:
        self.build_editor()
        self.page.update()

    # ----------------------------------------------------------------------------------- thumbnails
    def gallery(self, entries: list[tuple[str, M.CV, bool, callable]]) -> ft.Row:
        """Visual picker: thumbnails of the user's own CV in each look. entries = (label, cv variant, selected, on_pick)."""
        tiles, jobs = [], []
        for label, cv_variant, selected, on_pick in entries:
            img = ft.Image(src=TINY_PNG, width=104, height=147, fit=ft.BoxFit.FILL)
            jobs.append((img, cv_variant))
            tiles.append(ft.Container(
                ft.Column([ft.Container(img, bgcolor=ft.Colors.WHITE, border_radius=4,
                                        shadow=ft.BoxShadow(blur_radius=6, color=ft.Colors.with_opacity(0.25, ft.Colors.BLACK))),
                           ft.Text(label, size=11, text_align=ft.TextAlign.CENTER, width=104, max_lines=1)],
                          spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                padding=6, border_radius=10, ink=True, on_click=on_pick, tooltip=label,
                border=ft.Border.all(2, ft.Colors.PRIMARY if selected else ft.Colors.TRANSPARENT)))
        self._jobs = getattr(self, "_jobs", []) + jobs
        return ft.Row(tiles, wrap=True, spacing=4, run_spacing=4)

    async def _fill_thumbs(self, jobs, token) -> None:
        for n, (img, v) in enumerate(jobs):
            if token != self._thumb_token:
                return
            key = json.dumps(M.cv_to_dict(v), sort_keys=True)
            png = self._thumb_cache.get(key)
            if png is None:
                try:
                    pdf, _ = await asyncio.to_thread(render_pdf, v)
                    png = (await asyncio.to_thread(pdf_to_png, pdf, 0.34))[0]
                except Exception:
                    continue
                if len(self._thumb_cache) > 120:
                    self._thumb_cache.clear()
                self._thumb_cache[key] = png
            img.src = png
            if n % 3 == 2 or n == len(jobs) - 1:
                self.page.update()
        self.page.update()

    # -------------------------------------------------------------------------------- content tab
    def content_tab(self) -> list[ft.Control]:
        cv, p, s = self.cv, self.cv.profile, self.cv.style
        photo_png = small_png(p.photo) if p.photo else None
        thumb = ft.Container(ft.Image(src=photo_png, width=52, height=52, fit=ft.BoxFit.COVER) if photo_png else
                             ft.Icon(ft.Icons.PERSON, size=28, color=ft.Colors.ON_SURFACE_VARIANT), width=52, height=52,
                             border_radius=26, bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
                             clip_behavior=ft.ClipBehavior.ANTI_ALIAS, alignment=ft.Alignment.CENTER)

        async def pick_photo(e):
            files = await self.fp.pick_files(dialog_title="Choose a photo", allow_multiple=False,
                                             allowed_extensions=["jpg", "jpeg", "png", "webp"],
                                             file_type=ft.FilePickerFileType.CUSTOM)
            if files and files[0].path:
                dst = M.data_dir() / "photos"
                dst.mkdir(exist_ok=True)
                target = dst / f"{cv.id}{Path(files[0].path).suffix.lower()}"
                shutil.copyfile(files[0].path, target)
                p.photo = str(target)
                s.show_photo = True
                self.changed()
                self.rebuild()

        def clear_photo(e):
            p.photo = ""
            self.changed()
            self.rebuild()

        def set_photo_mode(on: bool):
            s.show_photo = on
            self.changed()
            self.rebuild()
        mode = ft.Row([(ft.FilledButton if s.show_photo else ft.OutlinedButton)("With photo", icon=ft.Icons.FACE,
                                                                               on_click=lambda e: set_photo_mode(True)),
                       (ft.OutlinedButton if s.show_photo else ft.FilledButton)("Photo-less", icon=ft.Icons.HIDE_IMAGE,
                                                                               on_click=lambda e: set_photo_mode(False))],
                      spacing=8)
        photo_note = ""
        if s.show_photo and not p.photo:
            photo_note = "Add a photo below, or switch to Photo-less."
        elif p.photo:
            photo_note = Path(p.photo).name
        links = []
        for l in p.links:
            def rm(e, l=l):
                p.links.remove(l)
                self.changed()
                self.rebuild()
            links.append(ft.Row([self.tf("Label", l, "label", expand=1), self.tf("URL", l, "url", expand=2),
                                 ft.IconButton(ft.Icons.CLOSE, on_click=rm, tooltip="Remove")], spacing=6))

        def add_link(e):
            p.links.append(M.Link())
            self.rebuild()
        prof = self.group(
            "Personal details",
            mode,
            ft.Row([thumb, ft.FilledTonalButton("Choose photo", icon=ft.Icons.PHOTO, on_click=pick_photo),
                    ft.Text(photo_note, size=12, color=ft.Colors.ON_SURFACE_VARIANT, expand=True),
                    ft.IconButton(ft.Icons.DELETE_OUTLINE, on_click=clear_photo, tooltip="Remove photo",
                                  visible=bool(p.photo))], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.tf("Full name", p, "name"), self.tf("Headline / job title", p, "headline"),
            ft.Row([self.tf("Email", p, "email", expand=1), self.tf("Phone", p, "phone", expand=1)], spacing=8),
            self.tf("Location", p, "location"),
            ft.Text("Links (website, LinkedIn, GitHub ...)", size=12, color=ft.Colors.ON_SURFACE_VARIANT),
            *links, ft.TextButton("Add link", icon=ft.Icons.ADD, on_click=add_link),
            icon=ft.Icons.PERSON)
        out: list[ft.Control] = [prof]

        def expand_all(on: bool):
            self.open_sections = {x.id for x in cv.sections} if on else set()
            self.rebuild()
        two_col = s.template in TWO_COL
        out.append(ft.Row([ft.Text("Sections", size=15, weight=ft.FontWeight.W_600, expand=True),
                           ft.TextButton("Expand all", on_click=lambda e: expand_all(True)),
                           ft.TextButton("Collapse all", on_click=lambda e: expand_all(False))]))
        for i, sec in enumerate(cv.sections):
            out.append(self.section_card(i, sec, two_col))
        items = [ft.PopupMenuItem(content=ft.Text(label), on_click=lambda e, t=t: self.add_section(t))
                 for t, label in M.SECTION_TYPES]
        out.append(ft.Row([ft.PopupMenuButton(content=ft.Container(
            ft.Row([ft.Icon(ft.Icons.ADD), ft.Text("Add section")], tight=True, spacing=6),
            padding=ft.Padding.symmetric(horizontal=14, vertical=10), border_radius=20,
            border=ft.Border.all(1, ft.Colors.OUTLINE)), items=items)]))
        return out

    def add_section(self, typ: str) -> None:
        sec = M.Section(type=typ, column="side" if typ in ("skills", "languages", "interests") else "main")
        if M.KINDS[typ] != "text":
            it = M.Item()
            sec.items.append(it)
            self.open_items.add(it.id)
        self.cv.sections.append(sec)
        self.open_sections.add(sec.id)
        self.changed()
        self.rebuild()

    def _move(self, lst: list, i: int, d: int) -> None:
        j = i + d
        if 0 <= j < len(lst):
            lst[i], lst[j] = lst[j], lst[i]
            self.changed()
            self.rebuild()

    def section_card(self, i: int, sec: M.Section, two_col: bool) -> ft.Control:
        cv = self.cv
        opened = sec.id in self.open_sections

        def toggle(e):
            (self.open_sections.discard if sec.id in self.open_sections else self.open_sections.add)(sec.id)
            self.rebuild()

        def vis(e):
            sec.visible = bool(e.control.value)
            self.changed()

        def dup(e):
            c = M.clone_cv(M.CV(sections=[sec])).sections[0]
            cv.sections.insert(i + 1, c)
            self.open_sections.add(c.id)
            self.changed()
            self.rebuild()

        def delete(e):
            def yes(ev):
                cv.sections.remove(sec)
                self.page.pop_dialog()
                self.changed()
                self.rebuild()
            self.page.show_dialog(ft.AlertDialog(
                title=ft.Text("Delete section?"), content=ft.Text(f"'{cv.section_title(sec)}' and its content will be removed."),
                actions=[ft.TextButton("Cancel", on_click=lambda ev: self.page.pop_dialog()),
                         ft.FilledButton("Delete", on_click=yes)]))
        tag = "  ·  side column" if two_col and sec.column == "side" else ""
        head = ft.Row([
            ft.Icon(ft.Icons.EXPAND_LESS if opened else ft.Icons.EXPAND_MORE),
            ft.Text(cv.section_title(sec) + tag, size=15, weight=ft.FontWeight.W_600, expand=True),
            ft.Switch(value=sec.visible, on_change=vis, tooltip="Show in PDF"),
            ft.IconButton(ft.Icons.ARROW_UPWARD, icon_size=18, on_click=lambda e: self._move(cv.sections, i, -1), tooltip="Move up"),
            ft.IconButton(ft.Icons.ARROW_DOWNWARD, icon_size=18, on_click=lambda e: self._move(cv.sections, i, 1), tooltip="Move down"),
            ft.IconButton(ft.Icons.CONTENT_COPY, icon_size=18, on_click=dup, tooltip="Duplicate section"),
            ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_size=18, on_click=delete, tooltip="Delete section")],
            spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        header = ft.Container(head, on_click=toggle, ink=True, border_radius=12, padding=ft.Padding.only(left=8, right=2))
        body: list[ft.Control] = []
        if opened:
            row1 = [self.tf("Section title (empty = default)", sec, "title", expand=True,
                            hint_text=M.TITLES[cv.style.language].get(sec.type, ""))]
            if two_col:
                row1.append(self.dd("Column", sec, "column", [("main", "Main"), ("side", "Side column")], width=150, rebuild=True))
            body.append(ft.Container(ft.Row(row1, spacing=8), padding=ft.Padding.symmetric(horizontal=8)))
            extra = []
            if sec.kind == "skill":
                gl = dict(OPT["skill_style"]).get(cv.style.skill_style, "")
                extra.append(self.dd("Display", sec, "skill_style", [("", f"Same as global ({gl})")] + OPT["skill_style"], expand=True))
            if sec.kind == "list" or (sec.kind == "skill" and (sec.skill_style or cv.style.skill_style) == "text"):
                extra.append(self.dd("Columns", sec, "cols", OPT["cols"], width=150))
            if extra:
                body.append(ft.Container(ft.Row(extra, spacing=8), padding=ft.Padding.symmetric(horizontal=8)))
            body += self.section_body(sec)
        return ft.Container(ft.Column([header, *body], spacing=8), padding=ft.Padding.symmetric(horizontal=6, vertical=6),
                            border_radius=14, bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
                            opacity=1.0 if sec.visible else 0.6)

    def section_body(self, sec: M.Section) -> list[ft.Control]:
        kind = sec.kind

        def pad(c):
            return ft.Container(c, padding=ft.Padding.symmetric(horizontal=8))
        if kind == "text":
            return [pad(self.tf("Text  (supports **bold** and *italic*)", sec, "text", multiline=True, min_lines=4))]
        out: list[ft.Control] = []
        for n, it in enumerate(sec.items):
            out.append(pad(self.item_card(sec, n, it)))

        def add(e):
            it = M.Item()
            sec.items.append(it)
            self.open_items.add(it.id)
            self.changed()
            self.rebuild()
        out.append(pad(ft.TextButton("Add item", icon=ft.Icons.ADD, on_click=add)))
        return out

    def item_card(self, sec: M.Section, n: int, it: M.Item) -> ft.Control:
        kind = sec.kind
        lt, ls = LABELS.get(sec.type, ("Title", "Subtitle"))

        def rm(e):
            sec.items.remove(it)
            self.changed()
            self.rebuild()

        def dup(e):
            c = M.cv_from_dict({"sections": [{"type": sec.type, "items": [M.asdict(it)]}]}).sections[0].items[0]
            c.id = M.uid()
            sec.items.insert(n + 1, c)
            self.open_items.add(c.id)
            self.changed()
            self.rebuild()

        def vis(e):
            it.visible = bool(e.control.value)
            self.changed()
        ctl = [ft.IconButton(ft.Icons.ARROW_UPWARD, icon_size=16, on_click=lambda e: self._move(sec.items, n, -1), tooltip="Move up"),
               ft.IconButton(ft.Icons.ARROW_DOWNWARD, icon_size=16, on_click=lambda e: self._move(sec.items, n, 1), tooltip="Move down"),
               ft.IconButton(ft.Icons.CONTENT_COPY, icon_size=16, on_click=dup, tooltip="Duplicate"),
               ft.IconButton(ft.Icons.CLOSE, icon_size=16, on_click=rm, tooltip="Remove")]
        if kind == "skill":
            def lvl(e):
                it.level = int(e.control.value)
                self.changed()
            return ft.Row([self.tf("Name", it, "title", expand=True),
                           ft.Dropdown(label="Level", dense=True, width=110, value=str(it.level), on_select=lvl,
                                       options=[ft.DropdownOption(key=str(i), text="–" if i == 0 else "●" * i) for i in range(6)]),
                           *ctl], spacing=0)
        if kind == "list":
            return ft.Row([self.tf("Title", it, "title", expand=3), self.tf("Detail", it, "subtitle", expand=2),
                           self.tf("Year", it, "start", width=80), *ctl], spacing=0)
        opened = it.id in self.open_items

        def toggle(e):
            (self.open_items.discard if it.id in self.open_items else self.open_items.add)(it.id)
            self.rebuild()
        summary = (it.title or "New item") + (f"  —  {it.subtitle}" if it.subtitle else "")
        dates = f"{it.start} – {it.end or ('present' if it.current else '')}".strip(" –") if it.start or it.end else ""
        head = ft.Container(ft.Row([
            ft.Icon(ft.Icons.EXPAND_LESS if opened else ft.Icons.EXPAND_MORE, size=20),
            ft.Column([ft.Text(summary, weight=ft.FontWeight.W_600, size=13, max_lines=1),
                       ft.Text(dates, size=11, color=ft.Colors.ON_SURFACE_VARIANT, visible=bool(dates))], spacing=0, expand=True),
            ft.Switch(value=it.visible, on_change=vis, tooltip="Show in PDF", scale=0.8), *ctl], spacing=0,
            vertical_alignment=ft.CrossAxisAlignment.CENTER), on_click=toggle, ink=True, border_radius=8)
        inner: list[ft.Control] = [head]
        if opened:
            def cur(e):
                it.current = bool(e.control.value)
                self.changed()

            def bl(e):
                it.bullets = [x.lstrip("-•– ").rstrip() for x in (e.control.value or "").splitlines() if x.strip()]
                self.changed()
            bullets = ft.TextField(label="Bullet points (one per line)", value="\n".join(it.bullets), on_change=bl,
                                   dense=True, multiline=True, min_lines=2, max_lines=10)
            inner += [
                self.tf(lt, it, "title"),
                ft.Row([self.tf(ls, it, "subtitle", expand=3), self.tf("Location", it, "location", expand=2)], spacing=8),
                ft.Row([self.tf("Start", it, "start", expand=1), self.tf("End", it, "end", expand=1),
                        ft.Switch(label="Current", value=it.current, on_change=cur)], spacing=8),
                self.tf("Description  (**bold**, *italic*)", it, "text", multiline=True),
                bullets, self.tf("Link (optional)", it, "url")]
        return ft.Container(ft.Column(inner, spacing=8), padding=8, border_radius=10,
                            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT), opacity=1.0 if it.visible else 0.55)

    # ---------------------------------------------------------------------------------- style tab
    def style_tab(self) -> list[ft.Control]:
        cv, s = self.cv, self.cv.style
        d = self.dd
        two = s.template in TWO_COL
        sidebar = s.template in SIDEBAR_TPL
        self._jobs = []

        def pick_layout(t):
            def go(e):
                s.template = t
                self.changed()
                self.rebuild()
            return go

        def pick_preset(name):
            def go(e):
                for k, v in PRESETS[name].items():
                    if k not in KEEP_ON_PRESET:
                        setattr(s, k, v)
                if self.fonts and s.font not in self.fonts:
                    s.font = self.fonts[0]
                if self.fonts and s.heading_font and s.heading_font not in self.fonts:
                    s.heading_font = ""
                self.changed()
                self.rebuild()
            return go
        layouts = self.gallery([(label, variant(cv, {"template": t}), s.template == t, pick_layout(t))
                                for t, label in TEMPLATES])
        presets = self.gallery([(n, variant(cv, p, KEEP_ON_PRESET), False, pick_preset(n)) for n, p in PRESETS.items()])

        def pal(name, acc, tint):
            def go(e):
                s.accent = acc
                if s.template == "banner" or s.template == "banner_split":
                    s.header_bg = ""
                if s.template in SIDEBAR_TPL and lum(s.sidebar_bg) >= 0.36:
                    s.sidebar_bg = tint
                self.changed()
                self.rebuild()
            return ft.Container(width=30, height=30, border_radius=15, bgcolor=acc, tooltip=name, on_click=go,
                                border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT))
        palettes = ft.Row([pal(*p) for p in PALETTES], wrap=True, spacing=8, run_spacing=8)
        font_opts = [(f, f) for f in self.fonts]
        hfont_opts = [("", "Same as body")] + font_opts
        out = [
            self.group("Layout", layouts,
                       *([d("Side column position", s, "side_position", OPT["side_position"])] if two else []),
                       *([self.slider("Side column width (%)", s, "sidebar_width", 20, 50, 1, "{:.0f}")] if two else []),
                       *([self.slider("Column gap (mm)", s, "column_gap", 3, 14, 1, "{:.0f}")] if two and not sidebar else []),
                       icon=ft.Icons.VIEW_QUILT, collapsible=True,
                       hint="Click a layout. Thumbnails show your own CV." + ("  Tip: move sections to the side column in the Content tab." if two else "")),
            self.group("Presets", presets, icon=ft.Icons.AUTO_AWESOME, collapsible=True,
                       hint="One-click looks - they keep your photo choice, language and page size."),
            self.group("Colours", ft.Text("Accent palettes", size=12, color=ft.Colors.ON_SURFACE_VARIANT), palettes,
                       self.color_row("Accent", s, "accent"), self.color_row("Text", s, "text_color"),
                       self.color_row("Muted text", s, "muted_color"),
                       *([self.color_row("Sidebar background", s, "sidebar_bg"),
                          d("Sidebar text", s, "dark_sidebar_text", OPT["dark_sidebar_text"])] if sidebar else []),
                       *([self.color_row("Banner colour", s, "header_bg", True, "same as accent")]
                         if s.template in ("banner", "banner_split") else []),
                       self.color_row("Heading colour", s, "heading_color", True, "same as accent"),
                       self.color_row("Page background", s, "page_bg"), icon=ft.Icons.PALETTE, collapsible=True),
            self.group("Typography", d("Font", s, "font", font_opts), d("Heading font", s, "heading_font", hfont_opts),
                       self.slider("Text size (pt)", s, "font_size", 7.5, 12.5, 0.1),
                       self.slider("Line spacing", s, "line_spacing", 1.0, 1.7, 0.02, "{:.2f}"),
                       self.slider("Space between sections (pt)", s, "section_gap", 4, 30, 1, "{:.0f}"),
                       self.slider("Space between entries (pt)", s, "item_gap", 1, 16, 1, "{:.0f}"),
                       d("Paragraph alignment", s, "text_align", OPT["text_align"]),
                       icon=ft.Icons.TEXT_FIELDS, collapsible=True),
            self.group("Name & header", d("Name alignment", s, "name_align", OPT["name_align"]),
                       d("Name colour", s, "name_color", OPT["name_color"]),
                       self.slider("Name size (pt)", s, "name_size", 18, 48, 1, "{:.0f}"),
                       self.slider("Headline size (pt)", s, "headline_size", 9, 18, 0.5),
                       ft.Row([self.sw("Name in capitals", s, "name_caps"), self.sw("Headline in capitals", s, "headline_caps")], wrap=True),
                       d("Contact details", s, "contact_style", OPT["contact_style"]),
                       icon=ft.Icons.BADGE, collapsible=True),
            self.group("Section headings", d("Style", s, "heading_style", OPT["heading_style"]),
                       self.slider("Size (pt)", s, "heading_size", 8, 16, 0.5),
                       self.sw("Capital letters", s, "heading_caps"), icon=ft.Icons.TITLE, collapsible=True),
            self.group("Entries", d("Dates", s, "date_position", OPT["date_position"]),
                       d("Date look", s, "date_style", OPT["date_style"]),
                       d("Bullet", s, "bullet", OPT["bullet"]), d("Company / school style", s, "org_style", OPT["org_style"]),
                       ft.Row([self.sw("Bold titles", s, "title_bold"), self.sw("Show location", s, "show_location"),
                               self.sw("Lines between entries", s, "entry_divider")], wrap=True),
                       icon=ft.Icons.WORK, collapsible=True),
            self.group("Skills & languages", d("Display", s, "skill_style", OPT["skill_style"]),
                       icon=ft.Icons.STAR, collapsible=True,
                       hint="Each section can override this in the Content tab. Bars/dots use each item's level."),
            self.group("Photo", self.sw("Show photo (off = photo-less version)", s, "show_photo"),
                       d("Shape", s, "photo_shape", OPT["photo_shape"]),
                       d("Position (header layouts)", s, "photo_position", OPT["photo_position"]),
                       self.slider("Size (mm)", s, "photo_size", 20, 55, 1, "{:.0f}"),
                       self.sw("Ring around photo", s, "photo_ring"),
                       self.slider("Zoom", s, "photo_zoom", 1.0, 3.0, 0.05, "{:.2f}"),
                       self.slider("Focus: horizontal", s, "photo_x", 0.0, 1.0, 0.02, "{:.2f}"),
                       self.slider("Focus: vertical", s, "photo_y", 0.0, 1.0, 0.02, "{:.2f}"),
                       icon=ft.Icons.PORTRAIT, collapsible=True),
            self.group("Page & extras", ft.Row([d("Page size", s, "page", OPT["page"], expand=True),
                                                d("Fit to", s, "fit_pages", OPT["fit_pages"], expand=True)], spacing=8),
                       self.slider("Page margin (mm)", s, "margin", 8, 28, 1, "{:.0f}"),
                       d("Accent stripe on page edge", s, "accent_bar", OPT["accent_bar"]),
                       d("Footer", s, "footer", OPT["footer"]), d("Links", s, "link_style", OPT["link_style"]),
                       d("Language (section titles)", s, "language", list(M.LANGUAGES.items())),
                       icon=ft.Icons.TUNE, collapsible=True),
        ]
        return out

    # ------------------------------------------------------------------------------------- shell
    def build_editor(self) -> None:
        self.editor.controls = self.content_tab() if self.tab == "content" else self.style_tab()
        self.tab_btns.controls = [
            (ft.FilledButton if self.tab == k else ft.OutlinedButton)(label, icon=icon, on_click=lambda e, k=k: self.set_tab(k))
            for k, label, icon in (("content", "Content", ft.Icons.EDIT_NOTE), ("style", "Style", ft.Icons.PALETTE))]
        jobs = getattr(self, "_jobs", [])
        self._thumb_token += 1
        if self.tab == "style" and jobs:
            self.page.run_task(self._fill_thumbs, list(jobs), self._thumb_token)
        self._jobs = []

    def set_tab(self, k: str) -> None:
        self.tab = k
        self.rebuild()

    def refresh_cv_list(self) -> None:
        self.cv_pick.options = [ft.DropdownOption(key=i, text=n) for i, n, _ in self.store.list()]
        self.cv_pick.value = self.cv.id

    def load_cv(self, cv: M.CV) -> None:
        self.cv = cv
        self.open_sections, self.open_items = set(), set()
        self.undo.clear()
        self.redo.clear()
        self.undo_btn.disabled = self.redo_btn.disabled = True
        self._snap = M.cv_to_dict(cv)
        self._last_change = time.monotonic()
        self.store.set_state(last=cv.id)
        self.refresh_cv_list()
        self.build_editor()
        self.page.update()
        self.dirty = True
        if not self.rendering:
            self.rendering = True
            self.page.run_task(self._render_loop)

    def _pick_cv(self, e) -> None:
        if e.control.value and e.control.value != self.cv.id:
            self.load_cv(self.store.load(e.control.value))

    def new_cv(self, e) -> None:
        name = ft.TextField(label="Name of this CV", value="My CV", autofocus=True)
        kind = ft.Dropdown(label="Start from", value="blank", options=[
            ft.DropdownOption(key="blank", text="Blank"), ft.DropdownOption(key="sample", text="Sample content"),
            ft.DropdownOption(key="copy", text="Copy of the current CV"),
            ft.DropdownOption(key="nophoto", text="Photo-less copy of the current CV"),
            ft.DropdownOption(key="photo", text="Copy of the current CV with photo")])

        def go(ev):
            self.page.pop_dialog()
            nm = name.value.strip() or "My CV"
            if kind.value in ("copy", "nophoto", "photo"):
                cv = M.clone_cv(self.cv, nm)
                if kind.value == "nophoto":
                    cv.style.show_photo = False
                elif kind.value == "photo":
                    cv.style.show_photo = True
            else:
                cv = M.sample_cv() if kind.value == "sample" else M.blank_cv()
                cv.name = nm
            self.store.save(cv)
            self.load_cv(cv)
        self.page.show_dialog(ft.AlertDialog(title=ft.Text("New CV"), content=ft.Column([name, kind], tight=True, width=360),
                                             actions=[ft.TextButton("Cancel", on_click=lambda ev: self.page.pop_dialog()),
                                                      ft.FilledButton("Create", on_click=go)]))

    def rename_cv(self, e) -> None:
        name = ft.TextField(label="Name", value=self.cv.name, autofocus=True)

        def go(ev):
            self.cv.name = name.value.strip() or self.cv.name
            self.page.pop_dialog()
            self.store.save(self.cv)
            self.refresh_cv_list()
            self.page.update()
        self.page.show_dialog(ft.AlertDialog(title=ft.Text("Rename CV"), content=name, actions=[
            ft.TextButton("Cancel", on_click=lambda ev: self.page.pop_dialog()), ft.FilledButton("Rename", on_click=go)]))

    def delete_cv(self, e) -> None:
        def go(ev):
            self.page.pop_dialog()
            self.store.delete(self.cv.id)
            rest = self.store.list()
            if rest:
                self.load_cv(self.store.load(rest[0][0]))
            else:
                cv = M.blank_cv("My CV")
                self.store.save(cv)
                self.load_cv(cv)
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Delete this CV?"), content=ft.Text(f"'{self.cv.name}' will be deleted permanently."),
            actions=[ft.TextButton("Cancel", on_click=lambda ev: self.page.pop_dialog()), ft.FilledButton("Delete", on_click=go)]))

    async def export_pdf(self, e) -> None:
        if not self.last_pdf:
            self.toast("Nothing rendered yet", error=True)
            return
        safe = "".join(c for c in (self.cv.profile.name or self.cv.name) if c.isalnum() or c in " -_").strip() or "CV"
        path = await self.fp.save_file(dialog_title="Save CV as PDF", file_name=f"{safe} - CV.pdf",
                                       allowed_extensions=["pdf"], file_type=ft.FilePickerFileType.CUSTOM)
        if not path:
            return
        path = Path(path)
        if path.suffix.lower() != ".pdf":
            path = path.with_suffix(".pdf")
        try:
            path.write_bytes(self.last_pdf)
            self.toast(f"Saved {path.name}")
        except OSError as err:
            self.toast(f"Couldn't save: {err}", error=True)

    def open_pdf(self, e) -> None:
        if self.last_pdf:
            p = M.data_dir() / "preview.pdf"
            p.write_bytes(self.last_pdf)
            os.startfile(p)  # noqa: S606 - user's own file, default PDF viewer

    async def export_json(self, e) -> None:
        path = await self.fp.save_file(dialog_title="Export CV data", file_name=f"{self.cv.name}.json",
                                       allowed_extensions=["json"], file_type=ft.FilePickerFileType.CUSTOM)
        if path:
            M.export_json(self.cv, Path(path))
            self.toast("CV data exported")

    async def import_json(self, e) -> None:
        files = await self.fp.pick_files(dialog_title="Import CV data", allowed_extensions=["json"],
                                         file_type=ft.FilePickerFileType.CUSTOM)
        if files and files[0].path:
            try:
                cv = M.import_json(Path(files[0].path))
            except Exception as err:
                self.toast(f"Couldn't read that file: {err}", error=True)
                return
            self.store.save(cv)
            self.load_cv(cv)

    def toggle_theme(self, e) -> None:
        dark = self.page.theme_mode != ft.ThemeMode.DARK
        self.page.theme_mode = ft.ThemeMode.DARK if dark else ft.ThemeMode.LIGHT
        self.store.set_state(theme="dark" if dark else "light")
        self.page.update()

    def on_key(self, e: ft.KeyboardEvent) -> None:
        if e.ctrl and e.key.upper() == "Z":
            self.do_redo() if e.shift else self.do_undo()
        elif e.ctrl and e.key.upper() == "Y":
            self.do_redo()

    def build(self) -> None:
        self.refresh_cv_list()
        self.build_editor()
        logo = logo_bytes()
        bar = ft.Row([
            ft.Image(src=logo, width=30, height=30) if logo else ft.Icon(ft.Icons.DESCRIPTION, color=ft.Colors.PRIMARY),
            ft.Text("Sablja CV Builder", size=18, weight=ft.FontWeight.BOLD), self.cv_pick,
            ft.IconButton(ft.Icons.NOTE_ADD, tooltip="New CV (also: photo-less copy)", on_click=self.new_cv),
            ft.IconButton(ft.Icons.DRIVE_FILE_RENAME_OUTLINE, tooltip="Rename", on_click=self.rename_cv),
            ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="Delete this CV", on_click=self.delete_cv),
            ft.VerticalDivider(width=8), self.undo_btn, self.redo_btn, ft.VerticalDivider(width=8),
            ft.IconButton(ft.Icons.FILE_UPLOAD_OUTLINED, tooltip="Import CV data (.json)", on_click=self.import_json),
            ft.IconButton(ft.Icons.FILE_DOWNLOAD_OUTLINED, tooltip="Export CV data (.json)", on_click=self.export_json),
            ft.Container(expand=True), self.status,
            ft.IconButton(ft.Icons.BRIGHTNESS_6, tooltip="Light / night", on_click=self.toggle_theme),
            ft.OutlinedButton("Open PDF", icon=ft.Icons.OPEN_IN_NEW, on_click=self.open_pdf),
            ft.FilledButton("Export PDF", icon=ft.Icons.PICTURE_AS_PDF, on_click=self.export_pdf)],
            vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=4)
        left = ft.Container(ft.Column([self.tab_btns, self.editor], spacing=10, expand=True), width=580,
                            padding=ft.Padding.only(right=8))
        zoom = ft.Row([ft.Icon(ft.Icons.ZOOM_IN, size=18),
                       ft.Slider(min=0.5, max=1.5, value=self.zoom, divisions=20, on_change=self._set_zoom, width=200)],
                      alignment=ft.MainAxisAlignment.CENTER)
        right = ft.Container(ft.Column([zoom, self.preview], expand=True), expand=True, border_radius=14,
                             bgcolor=ft.Colors.SURFACE_CONTAINER, padding=8)
        self.page.add(ft.Column([bar, ft.Row([left, right], expand=True, spacing=8,
                                             vertical_alignment=ft.CrossAxisAlignment.STRETCH)], expand=True, spacing=6))


async def main(page: ft.Page) -> None:
    page.title = "Sablja CV Builder"
    if ICON_ICO.exists():
        page.window.icon = str(ICON_ICO)
    page.window.width, page.window.height = 1500, 920
    page.window.min_width, page.window.min_height = 1100, 650
    page.padding = ft.Padding.symmetric(horizontal=12, vertical=8)
    page.theme = ft.Theme(color_scheme_seed=ft.Colors.TEAL)
    page.dark_theme = ft.Theme(color_scheme_seed="#FF8A1F")
    app = App(page)
    page.theme_mode = ft.ThemeMode.DARK if app.store.get_state().get("theme") == "dark" else ft.ThemeMode.LIGHT
    page.on_keyboard_event = app.on_key
    app.build()
    page.update()
    app.changed()
