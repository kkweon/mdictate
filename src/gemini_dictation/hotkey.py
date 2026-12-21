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
HOOK_REFRESH_SECONDS = 600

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
        self._paused = False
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

    def _make_backend(self):
        if sys.platform == "win32":
            return _WindowsHook(self._mods, self._main, self._combo_pressed, self._combo_released)
        if sys.platform.startswith("linux") and os.environ.get("WAYLAND_DISPLAY"):
            return _EvdevListener(self._mods, self._main, self._combo_pressed, self._combo_released)
        return _PynputListener(self._mods, self._main, self._combo_pressed, self._combo_released)

    def pause(self) -> None:
        """Release the hotkey (e.g. while the settings window records a new one)."""
        if not self._paused and self._backend:
            self._paused = True
            self._backend.stop()

    def resume(self) -> None:
        if self._paused:
            self._backend = self._make_backend()
            self._backend.start()
            self._paused = False

    def start(self) -> None:
        self._stopped = threading.Event()
        self._paused = False
        self._backend = self._make_backend()
        self._backend.start()
        if sys.platform == "win32":
            threading.Thread(target=self._refresh_loop, daemon=True).start()

    def _refresh_loop(self) -> None:
        """Windows may silently unhook a low-level keyboard hook (slow callback, heavy load,
        sleep/resume). Re-install it every few minutes while idle so the hotkey never stays dead."""
        while not self._stopped.wait(HOOK_REFRESH_SECONDS):
            if self._paused or self._recording or self._combo_down or self.modifiers_down():
                continue
            old, new = self._backend, self._make_backend()
            new.start()
            self._backend = new
            old.stop()

    def join(self) -> None:
        self._stopped.wait()

    def stop(self) -> None:
        if hasattr(self, "_stopped"):
            self._stopped.set()
        if self._backend:
            self._backend.stop()


def key_to_spec(key, vk: int | None = None) -> str | None:
    """pynput key -> hotkey-string part ('h', '<space>', '<f9>'); None for modifiers."""
    if _modifier_name(key):
        return None
    if isinstance(key, keyboard.Key):
        return f"<{key.name}>"
    # With Ctrl held, char is a control character; prefer the virtual-key code for A-Z / 0-9.
    code = vk if vk is not None else getattr(key, "vk", None)
    if code is not None and (0x30 <= code <= 0x39 or 0x41 <= code <= 0x5A) and sys.platform == "win32":
        return chr(code).lower()
    if getattr(key, "char", None) and key.char.isprintable():
        return key.char.lower()
    return f"<{code}>" if code is not None else None


def capture_hotkey(timeout: float = 15.0) -> str | None:
    """Wait for the user to press a key combination; return it as a hotkey string.

    On Windows the final key is swallowed, so pressing Win+H here does not open anything.
    """
    held: list[str] = []
    result: list[str] = []
    done = threading.Event()
    order = ["ctrl", "alt", "shift", "cmd"]

    def finish(main_part: str) -> None:
        mods = [m for m in order if m in held]
        result.append("+".join([f"<{m}>" for m in mods] + [main_part]))
        done.set()

    def on_press(key):
        if done.is_set():
            return False
        if (m := _modifier_name(key)) is not None:
            if m not in held:
                held.append(m)
            return None
        part = key_to_spec(key)
        if part:
            finish(part)
            return False
        return None

    def on_release(key):
        if (m := _modifier_name(key)) is not None and m in held:
            held.remove(m)

    kwargs = {}
    if sys.platform == "win32":
        listener_ref: list = []

        def win_filter(msg, data):
            if done.is_set() or data.vkCode in set().union(*_WIN_MOD_VKS.values()):
                return True
            if msg in (0x0100, 0x0104) and held:
                part = key_to_spec(keyboard.KeyCode.from_vk(data.vkCode), vk=data.vkCode)
                if part:
                    if {"cmd", "alt"} & set(held):
                        _tap_mask_key()  # keep Start menu / menu bar from opening on release
                    finish(part)
                    listener_ref[0].suppress_event()
            return True

        kwargs["win32_event_filter"] = win_filter
    listener = keyboard.Listener(on_press=on_press, on_release=on_release, **kwargs)
    if sys.platform == "win32":
        listener_ref.append(listener)
    listener.start()
    done.wait(timeout)
    listener.stop()
    return result[0] if result else None


# Windows ----------------------------------------------------------------------
_WIN_MOD_VKS = {
    "ctrl": {0x11, 0xA2, 0xA3},
    "alt": {0x12, 0xA4, 0xA5},
    "shift": {0x10, 0xA0, 0xA1},
    "cmd": {0x5B, 0x5C},
}
_LLKHF_INJECTED = 0x10
_MASK_VK = 0xE8  # unassigned VK; tapping it stops Win/Alt release from opening Start/menu bar


def _tap_mask_key() -> None:
    import ctypes

    ctypes.windll.user32.keybd_event(_MASK_VK, 0, 0, 0)
    ctypes.windll.user32.keybd_event(_MASK_VK, 0, 2, 0)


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
        _tap_mask_key()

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
