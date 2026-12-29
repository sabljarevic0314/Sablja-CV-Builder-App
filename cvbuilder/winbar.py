"""Minimize, maximize and close in the app's own top row: the Windows title bar is hidden, so the window is one piece."""

import flet as ft


def hide_title_bar(page: ft.Page) -> None:
    page.window.title_bar_hidden = page.window.title_bar_buttons_hidden = True


def button_style(close: bool = False) -> ft.ButtonStyle:
    """A plain icon that gets a clearly visible box under the mouse, red for close."""
    over, down = (("#E81123", "#B00D1B") if close else
                  (ft.Colors.with_opacity(0.24, ft.Colors.ON_SURFACE), ft.Colors.with_opacity(0.36, ft.Colors.ON_SURFACE)))
    state, ink = ft.ControlState, ft.Colors.ON_SURFACE
    hot = ft.Colors.WHITE if close else ink
    return ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8), overlay_color=ft.Colors.TRANSPARENT, padding=0,
                          bgcolor={state.PRESSED: down, state.HOVERED: over, state.DEFAULT: ft.Colors.TRANSPARENT},
                          icon_color={state.PRESSED: hot, state.HOVERED: hot, state.DEFAULT: ink})


def window_buttons(page: ft.Page) -> ft.Row:
    w = page.window

    def mini(e):
        w.minimized = True
        page.update()

    def zoom(e):
        w.maximized = not w.maximized
        page.update()

    async def close(e):
        await w.close()
    return ft.Row([ft.Container(width=1, height=22, bgcolor=ft.Colors.OUTLINE_VARIANT, margin=ft.Margin.symmetric(horizontal=6)),
                   *[ft.IconButton(icon, icon_size=18, tooltip=tip, on_click=fn, width=40, height=36,
                                   style=button_style(tip == "Close")) for icon, tip, fn in (
                       (ft.Icons.REMOVE, "Minimize", mini), (ft.Icons.CROP_SQUARE, "Maximize", zoom),
                       (ft.Icons.CLOSE, "Close", close))]], spacing=2, tight=True)
