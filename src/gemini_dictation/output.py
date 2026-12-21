"""Put text at the cursor of the focused app: clipboard + paste shortcut, then restore the clipboard."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from typing import Callable

import pyperclip
from pynput.keyboard import Controller, Key

_keyboard = Controller()


def _wayland() -> bool:
    return sys.platform.startswith("linux") and bool(os.environ.get("WAYLAND_DISPLAY"))


def _send_paste() -> None:
    if _wayland():
        if shutil.which("wtype"):
            subprocess.run(["wtype", "-M", "ctrl", "v", "-m", "ctrl"], check=False)
        elif shutil.which("ydotool"):
            subprocess.run(["ydotool", "key", "29:1", "47:1", "47:0", "29:0"], check=False)  # Ctrl+V
        else:
            raise RuntimeError("On Wayland install wtype or ydotool to paste")
        return
    modifier = Key.cmd if sys.platform == "darwin" else Key.ctrl
    with _keyboard.pressed(modifier):
        _keyboard.press("v")
        _keyboard.release("v")


def type_text(text: str, keys_still_down: Callable[[], bool] | None = None) -> None:
    """Paste text into the focused app.

    keys_still_down: wait until it returns False, so the paste shortcut is not combined with
    keys the user is still holding (Win+V would open clipboard history instead).
    """
    if not text:
        return
    if keys_still_down:
        deadline = time.monotonic() + 5
        while keys_still_down() and time.monotonic() < deadline:
            time.sleep(0.02)

    try:
        previous = pyperclip.paste()
    except Exception:
        previous = None

    pyperclip.copy(text)
    time.sleep(0.05)
    _send_paste()
    # Give the target app time to read the clipboard before restoring it.
    time.sleep(0.4)
    if previous is not None:
        try:
            pyperclip.copy(previous)
        except Exception:
            pass
