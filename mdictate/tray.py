"""System tray / menu bar icon: shows state (idle, recording, transcribing, needs setup) and offers Settings, Log, Quit."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Callable

from . import __version__
from .i18n import t

COLORS = {
    "idle": (90, 120, 200),  # blue
    "recording": (220, 50, 50),  # red
    "transcribing": (235, 160, 30),  # amber
    "setup": (128, 128, 128),  # grey: no API key yet
}


def _icon_image(state: str):
    from PIL import Image, ImageDraw

    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    color = COLORS[state]
    d.ellipse((2, 2, size - 2, size - 2), fill=color)
    white = (255, 255, 255, 255)
    d.rounded_rectangle((24, 12, 40, 38), radius=8, fill=white)  # microphone head
    d.arc((17, 22, 47, 46), start=0, end=180, fill=white, width=4)  # holder
    d.line((32, 46, 32, 53), fill=white, width=4)  # stand
    d.line((24, 53, 40, 53), fill=white, width=4)  # base
    return img


def _open_file(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(exist_ok=True)
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


class Tray:
    """Wraps pystray. run() blocks (it must own the main thread on macOS)."""

    def __init__(self, summary: str, log_file: Path, on_quit: Callable[[], None],
                 on_settings: Callable[[], None], state: str = "idle") -> None:
        import pystray

        self._pystray = pystray
        self._on_quit = on_quit
        self._summary = summary
        self._log_file = log_file
        self._state = state
        self._update_version = ""
        self.on_update = None  # set by the app: apply a downloaded update and restart
        menu = pystray.Menu(
            pystray.MenuItem(lambda _item: t("tray.version", version=__version__), None, enabled=False),
            pystray.MenuItem(lambda _item: t(f"state.{self._state}"), None, enabled=False),
            pystray.MenuItem(lambda _item: self._summary, None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                lambda _item: t("tray.update", version=self._update_version),
                lambda: self.on_update and self.on_update(),
                visible=lambda _item: bool(self._update_version),
            ),
            pystray.MenuItem(lambda _item: t("tray.settings"), lambda: on_settings(), default=True),  # default = double-click
            pystray.MenuItem(lambda _item: t("tray.log"), lambda: _open_file(self._log_file)),
            pystray.MenuItem(lambda _item: t("tray.quit"), self._quit),
        )
        self.icon = pystray.Icon("mdictate", _icon_image(state), self._title(), menu)

    def _title(self) -> str:
        return f"mdictate {__version__} — {t(f'state.{self._state}')}"

    def set_state(self, state: str) -> None:
        if state == self._state:
            return
        self._state = state
        self.icon.icon = _icon_image(state)
        self.icon.title = self._title()

    def set_update_ready(self, version: str) -> None:
        self._update_version = version
        try:
            self.icon.update_menu()
            self.icon.notify(t("tray.update_ready", version=version), "mdictate")
        except Exception:
            pass

    def set_summary(self, summary: str) -> None:
        """New summary line; also redraws menu and tooltip (e.g. after the screen language changed)."""
        self._summary = summary
        try:
            self.icon.title = self._title()
            self.icon.update_menu()
        except Exception:
            pass

    def _quit(self) -> None:
        self._on_quit()
        self.icon.stop()

    def run(self) -> None:
        self.icon.run()

    def stop(self) -> None:
        self.icon.stop()
