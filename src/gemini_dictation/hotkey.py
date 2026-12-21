"""Global push-to-talk hotkey.

Windows: a low-level keyboard hook that also *swallows* the hotkey, so Win+H no longer
reaches Windows' own dictation and nothing is typed into the focused app.
macOS / Linux X11: pynput listener (the key is not swallowed).
Linux Wayland: evdev, reading the keyboard device directly (needs the `input` group).
"""

from __future__ import annotations

import os
import queue
import sys
import threading
from typing import Callable

from pynput import keyboard

Callback = Callable[[], None]

if sys.platform == "win32":
    DEFAULT_HOTKEY = "<cmd>+h"  # Win+H: replaces Windows' built-in dictation
elif sys.platform == "darwin":
    DEFAULT_HOTKEY = "<ctrl>+<alt>+<space>"
else:
    DEFAULT_HOTKEY = "<ctrl>+<alt>+<space>"


def _modifier_name(key) -> str | None:
    for name in ("ctrl", "alt", "shift", "cmd"):
        if key in (getattr(keyboard.Key, name), getattr(keyboard.Key, f"{name}_l", None), getattr(keyboard.Key, f"{name}_r", None)):
            return name
    if key == getattr(keyboard.Key, "alt_gr", None):
        return "alt"
    return None


def parse_hotkey(spec: str):
    """Split a pynput hotkey string into (modifier names, main key)."""
    keys = keyboard.HotKey.parse(spec)
    mods = {m for k in keys if (m := _modifier_name(k))}
    mains = [k for k in keys if not _modifier_name(k)]
    if len(mains) != 1:
        raise SystemExit(f"Hotkey {spec!r} needs exactly one non-modifier key")
    return mods, mains[0]


class HotkeyListener:
    """Calls on_start / on_stop for hold-to-talk or toggle triggering."""

    def __init__(self, spec: str, trigger: str, on_start: Callback, on_stop: Callback) -> None:
        self.spec = spec
        self.trigger = trigger
        # The keyboard hook must return within a few hundred ms or Windows silently drops it.
        # So the hook only queues work; a worker thread runs the (slow) start/stop callbacks.
        self._work: queue.Queue[Callback] = queue.Queue()
        threading.Thread(target=self._worker, daemon=True).start()
        self._on_start = lambda: self._work.put(on_start)
        self._on_stop = lambda: self._work.put(on_stop)
        self._mods, self._main = parse_hotkey(spec)
        self._combo_down = False
        self._recording = False
        self._backend = None

    def _worker(self) -> None:
        while True:
            job = self._work.get()
            try:
                job()
            except Exception as exc:  # keep the worker alive
                print(f"hotkey callback failed: {exc}", flush=True)

    def reset(self) -> None:
        """Forget the recording state (used when the app stops a recording by itself)."""
        self._recording = False

    # Shared trigger logic ---------------------------------------------------
    def _combo_pressed(self) -> None:
        if self._combo_down:
            return  # key repeat
        self._combo_down = True
        if self.trigger == "toggle":
            self._recording = not self._recording
            (self._on_start if self._recording else self._on_stop)()
        else:
            self._recording = True
            self._on_start()

    def _combo_released(self) -> None:
        if not self._combo_down:
            return
        self._combo_down = False
        if self.trigger == "hold" and self._recording:
            self._recording = False
            self._on_stop()

    def modifiers_down(self) -> bool:
        """True while any hotkey key is still physically held (paste must wait)."""
        return self._backend.any_down() if self._backend else False

    def start(self) -> None:
        if sys.platform == "win32":
            self._backend = _WindowsHook(self._mods, self._main, self._combo_pressed, self._combo_released)
        elif sys.platform.startswith("linux") and os.environ.get("WAYLAND_DISPLAY"):
            self._backend = _EvdevListener(self._mods, self._main, self._combo_pressed, self._combo_released)
        else:
            self._backend = _PynputListener(self._mods, self._main, self._combo_pressed, self._combo_released)
        self._backend.start()

    def join(self) -> None:
        self._backend.join()

    def stop(self) -> None:
        if self._backend:
            self._backend.stop()


# Windows ----------------------------------------------------------------------
_WIN_MOD_VKS = {
    "ctrl": {0x11, 0xA2, 0xA3},
    "alt": {0x12, 0xA4, 0xA5},
    "shift": {0x10, 0xA0, 0xA1},
    "cmd": {0x5B, 0x5C},
}
_LLKHF_INJECTED = 0x10
_MASK_VK = 0xE8  # unassigned VK; tapping it stops Win/Alt release from opening Start/menu bar


def _win_vk(key) -> int:
    if isinstance(key, keyboard.KeyCode):
        if key.vk:
            return key.vk
        import ctypes

        # pynput declares VkKeyScanW(wchar), so pass the character itself.
        return ctypes.windll.user32.VkKeyScanW(key.char) & 0xFF
    return key.value.vk


class _WindowsHook:
    def __init__(self, mods, main, pressed: Callback, released: Callback) -> None:
        self._mods = mods
        self._main_vk = _win_vk(main)
        self._pressed, self._released = pressed, released
        self._down: set[int] = set()
        self._main_swallowed = False
        self._listener = keyboard.Listener(win32_event_filter=self._filter)

    def _mods_held(self) -> bool:
        return all(self._down & _WIN_MOD_VKS[m] for m in self._mods)

    def any_down(self) -> bool:
        wanted = set().union(*(_WIN_MOD_VKS[m] for m in self._mods)) | {self._main_vk}
        return bool(self._down & wanted)

    def _mask(self) -> None:
        import ctypes

        ctypes.windll.user32.keybd_event(_MASK_VK, 0, 0, 0)
        ctypes.windll.user32.keybd_event(_MASK_VK, 0, 2, 0)

    def _filter(self, msg, data):
        if data.flags & _LLKHF_INJECTED:
            return True
        vk = data.vkCode
        is_down = msg in (0x0100, 0x0104)  # WM_KEYDOWN, WM_SYSKEYDOWN
        if is_down:
            self._down.add(vk)
        else:
            self._down.discard(vk)

        if vk == self._main_vk:
            if is_down and self._mods_held():
                if not self._main_swallowed and self._mods & {"cmd", "alt"}:
                    self._mask()
                self._main_swallowed = True
                self._pressed()
                self._listener.suppress_event()
            if not is_down and self._main_swallowed:
                self._main_swallowed = False
                self._released()
                self._listener.suppress_event()
        elif not is_down and self._main_swallowed and any(vk in _WIN_MOD_VKS[m] for m in self._mods):
            # A modifier came up first: stop now (hold mode); the main key's own key-up is swallowed later.
            self._released()
        return True

    def start(self) -> None:
        self._listener.start()

    def join(self) -> None:
        self._listener.join()

    def stop(self) -> None:
        self._listener.stop()


# macOS / Linux X11 ------------------------------------------------------------
class _PynputListener:
    def __init__(self, mods, main, pressed: Callback, released: Callback) -> None:
        self._mods, self._main = mods, main
        self._pressed, self._released = pressed, released
        self._down_mods: set[str] = set()
        self._main_down = False
        self._listener = keyboard.Listener(on_press=self._on_press, on_release=self._on_release)

    def _is_main(self, key) -> bool:
        key = self._listener.canonical(key)
        return key == self._listener.canonical(self._main)

    def any_down(self) -> bool:
        return bool(self._down_mods) or self._main_down

    def _on_press(self, key) -> None:
        if (m := _modifier_name(key)) is not None:
            self._down_mods.add(m)
        elif self._is_main(key):
            self._main_down = True
            if self._mods <= self._down_mods:
                self._pressed()

    def _on_release(self, key) -> None:
        if (m := _modifier_name(key)) is not None:
            self._down_mods.discard(m)
            if m in self._mods:
                self._released()
        elif self._is_main(key):
            self._main_down = False
            self._released()

    def start(self) -> None:
        self._listener.start()

    def join(self) -> None:
        self._listener.join()

    def stop(self) -> None:
        self._listener.stop()


# Linux Wayland ----------------------------------------------------------------
class _EvdevListener:
    """Reads every keyboard device under /dev/input. User must be in the `input` group."""

    _MOD_CODES = {
        "ctrl": {"KEY_LEFTCTRL", "KEY_RIGHTCTRL"},
        "alt": {"KEY_LEFTALT", "KEY_RIGHTALT"},
        "shift": {"KEY_LEFTSHIFT", "KEY_RIGHTSHIFT"},
        "cmd": {"KEY_LEFTMETA", "KEY_RIGHTMETA"},
    }

    def __init__(self, mods, main, pressed: Callback, released: Callback) -> None:
        try:
            import evdev  # noqa: F401
        except ImportError as exc:  # pragma: no cover
            raise SystemExit(
                "On Wayland the hotkey needs evdev: `uv sync --extra wayland` and add yourself to the input group."
            ) from exc
        self._mods = mods
        if isinstance(main, keyboard.KeyCode) and main.char:
            self._main_name = f"KEY_{main.char.upper()}"
        else:
            self._main_name = f"KEY_{main.name.upper()}"
        self._pressed, self._released = pressed, released
        self._down: set[str] = set()
        self._threads: list[threading.Thread] = []
        self._stop = threading.Event()

    def any_down(self) -> bool:
        wanted = set().union(*(self._MOD_CODES[m] for m in self._mods)) | {self._main_name}
        return bool(self._down & wanted)

    def _mods_held(self) -> bool:
        return all(self._down & self._MOD_CODES[m] for m in self._mods)

    def _watch(self, device) -> None:
        import evdev

        for event in device.read_loop():
            if self._stop.is_set():
                return
            if event.type != evdev.ecodes.EV_KEY:
                continue
            name = evdev.ecodes.KEY.get(event.code)
            name = name[0] if isinstance(name, list) else name
            if not name:
                continue
            if event.value in (1, 2):  # down / repeat
                self._down.add(name)
                if name == self._main_name and self._mods_held():
                    self._pressed()
            elif event.value == 0:
                was_combo = name == self._main_name or any(name in self._MOD_CODES[m] for m in self._mods)
                self._down.discard(name)
                if was_combo:
                    self._released()

    def start(self) -> None:
        import evdev

        for path in evdev.list_devices():
            device = evdev.InputDevice(path)
            if evdev.ecodes.EV_KEY in device.capabilities():
                t = threading.Thread(target=self._watch, args=(device,), daemon=True)
                t.start()
                self._threads.append(t)
        if not self._threads:
            raise SystemExit("No keyboard found under /dev/input. Is your user in the `input` group?")

    def join(self) -> None:
        for t in self._threads:
            t.join()

    def stop(self) -> None:
        self._stop.set()
