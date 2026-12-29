"""The Updates window: check, read what is new, download and install (the work is in updater.py)."""

import asyncio
import time
import webbrowser

import flet as ft

from . import __version__, updater


class Updates:
    def __init__(self, app):
        self.app, self.page, self.checking, self.stop = app, app.page, False, False
        self.status = ft.Text("", size=13, color=ft.Colors.ON_SURFACE_VARIANT)

    def say(self, text):
        self.status.value = text
        self.page.update()

    async def at_start(self):
        await asyncio.to_thread(updater.tidy)
        if self.app.store.get_state().get("update_auto", True) and not 0 <= time.time() - self.app.store.get_state().get("update_checked", 0) < updater.DAY:
            await asyncio.sleep(3)
            await self.check(quiet=True)

    async def check(self, e=None, quiet=False):
        """Quiet: say nothing unless there is a new version."""
        if self.checking:
            return
        self.checking = True
        self.say("Checking GitHub…")
        try:
            info = await asyncio.to_thread(updater.latest)
        except Exception as ex:
            self.say(f"Couldn't check: {ex}")
            return
        finally:
            self.checking = False
        self.app.store.set_state(update_checked=time.time())
        if not updater.newer(info["tag"]):
            self.say("You have the newest version.")
            return
        self.say(f"Version {info['tag'].lstrip('v')} is available.")
        if not quiet:
            self.page.pop_dialog()                 # the Updates window makes way
        self.offer(info)

    def release_page(self, e=None):
        webbrowser.open(updater.REPO + "/releases/latest")

    def window(self, e=None):
        def switch(e):
            self.app.store.set_state(update_auto=bool(e.control.value))
        self.status.value = ""
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Updates", size=20),
            content=ft.Column([
                ft.Text(f"Installed version: {__version__}"), self.status,
                ft.Switch(label="Check once a day when the app starts", value=self.app.store.get_state().get("update_auto", True),
                          on_change=switch),
                ft.Text("The check only asks GitHub for the newest version. Your CVs never leave this PC, and nothing is installed "
                        "without your OK.", size=13, color=ft.Colors.ON_SURFACE_VARIANT)], tight=True, width=480, spacing=10),
            actions=[ft.TextButton("Close", on_click=lambda e: self.page.pop_dialog()),
                     ft.TextButton("Open release page", on_click=self.release_page),
                     ft.FilledButton("Check now", icon=ft.Icons.REFRESH, on_click=self.check)]))
        self.page.update()

    def offer(self, info):
        can = updater.installed() and bool(info["asset"])

        async def install(e):
            self.page.pop_dialog()
            await self.install(info)
        note = ("The installer is downloaded and checked, then the app closes and opens again. Your CVs stay as they are." if can else
                "This copy was not made by the installer, so it can't update itself. Download the new one from the release page.")
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text(f"Version {info['tag'].lstrip('v')} is available", size=20),
            content=ft.Column([
                ft.Text(f"You have {__version__}.", size=13),
                ft.Container(ft.Column([ft.Markdown(info["notes"] or "See the release page for what is new.", selectable=True)],
                                       scroll=ft.ScrollMode.AUTO), height=240, padding=12, border_radius=10,
                             bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST),
                ft.Text(note, size=13, color=ft.Colors.ON_SURFACE_VARIANT)], tight=True, width=560, spacing=10),
            actions=[ft.TextButton("Later", on_click=lambda e: self.page.pop_dialog()),
                     (ft.TextButton if can else ft.FilledButton)("Open release page", on_click=self.release_page),
                     *([ft.FilledButton("Update now", icon=ft.Icons.DOWNLOAD, on_click=install)] if can else [])]))
        self.page.update()

    async def install(self, info):
        bar, text = ft.ProgressBar(value=0, width=420), ft.Text("", size=13)
        loop, self.stop = asyncio.get_running_loop(), False

        def show(done, total):
            bar.value, text.value = done / total, f"{done / 1e6:.0f} / {total / 1e6:.0f} MB"
            self.page.update()

        def step(done, total):
            loop.call_soon_threadsafe(show, done, total)
            return not self.stop

        def stop(e):
            self.stop = True
        self.page.show_dialog(ft.AlertDialog(modal=True, title=ft.Text("Downloading the update", size=20),
                                             content=ft.Column([bar, text], tight=True, spacing=10),
                                             actions=[ft.TextButton("Stop", on_click=stop)]))
        try:
            path = await asyncio.to_thread(updater.download, info, step)
            self.app.store.save(self.app.cv)
            updater.install(path)
        except Exception as ex:
            self.page.pop_dialog()
            if not isinstance(ex, updater.Stopped):
                self.app.toast(f"Couldn't update: {ex}", error=True)
            self.page.update()
            return
        await self.page.window.close()
