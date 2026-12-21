"""Installer hooks and auto-update for the packaged app (Velopack).

Only active in the installed build (PyInstaller, sys.frozen). Running from source skips all of it.

- startup(): must run first thing. Velopack starts the exe with special arguments during
  install / update / uninstall; those runs do their hook work here and exit.
- Updater: checks the release feed at start and every 6 hours, downloads a newer version in
  the background, and applies it at the next start (or now, from the tray menu).
"""

from __future__ import annotations

import os
import sys
import threading
from typing import Callable

# Where releases are published. MDICTATE_UPDATE_URL overrides it (a URL or a local folder).
DEFAULT_UPDATE_URL = "https://github.com/kkweon/mdictate"
CHECK_EVERY_SECONDS = 6 * 3600


def is_installed_build() -> bool:
    return bool(getattr(sys, "frozen", False))


def startup() -> None:
    if not is_installed_build():
        return
    import velopack

    def after_install(_version) -> None:
        from . import autostart

        autostart.install(start_now=False)

    def before_uninstall(_version) -> None:
        from . import autostart
        from .app import _send_control

        _send_control("stop")
        autostart.uninstall()

    (
        velopack.App()
        .on_after_install_fast_callback(after_install)
        .on_after_update_fast_callback(after_install)  # re-point the login shortcut if needed
        .on_before_uninstall_fast_callback(before_uninstall)
        .run()
    )


def _source():
    import velopack

    url = os.environ.get("MDICTATE_UPDATE_URL") or DEFAULT_UPDATE_URL
    if url.startswith("https://github.com/"):
        return velopack.GithubSource(url)
    return url  # plain URL or local folder


class Updater:
    """Background update checks. on_ready(version) is called when an update is downloaded.

    status, as the settings window shows it: "unavailable" (not an installed copy), "idle",
    "checking", "downloading <version>", "ready <version>", "latest" or "failed".
    """

    def __init__(self, log: Callable[[str], None], on_ready: Callable[[str], None]) -> None:
        self._log = log
        self._on_ready = on_ready
        self._stop = threading.Event()
        self._checking = threading.Lock()
        self._pending = None
        self._manager = None
        self.status = "idle" if is_installed_build() else "unavailable"

    @property
    def current_version(self) -> str:
        try:
            return self._manager.get_current_version() if self._manager else ""
        except Exception:
            return ""

    def start(self) -> None:
        if not is_installed_build():
            return
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        import velopack

        try:
            self._manager = velopack.UpdateManager(_source())
        except Exception as exc:
            self._log(f"update check disabled: {exc}")
            return
        while True:
            self.check_now()
            if self._stop.wait(CHECK_EVERY_SECONDS):
                return

    def request_check(self) -> None:
        """Check now, in the background (the settings window's "Check for updates")."""
        if self._manager is not None:
            threading.Thread(target=self.check_now, daemon=True).start()

    def check_now(self) -> None:
        if self._manager is None or self._pending is not None:
            return
        if not self._checking.acquire(blocking=False):
            return  # a check is already running
        try:
            self.status = "checking"
            info = self._manager.check_for_updates()
            if info is None:
                self.status = "latest"
                return
            version = info.TargetFullRelease.Version
            self.status = f"downloading {version}"
            self._log(f"downloading update {version}")
            self._manager.download_updates(info)
            self._pending = info
            self.status = f"ready {version}"
            self._log(f"update {version} ready; applies at next start")
            self._on_ready(version)
        except Exception as exc:  # offline, feed missing, rate limit: try again later
            self.status = "failed"
            self._log(f"update check failed: {exc}")
        finally:
            self._checking.release()

    def apply_and_restart(self) -> None:
        if self._manager is not None and self._pending is not None:
            self._manager.apply_updates_and_restart(self._pending)
