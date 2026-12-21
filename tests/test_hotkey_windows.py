"""Logic test for the Windows Win+H hook, using fake hook events (no real keyboard needed)."""

import sys
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows hook only")

WM_KEYDOWN, WM_KEYUP = 0x100, 0x101
VK_LWIN, VK_H, VK_A = 0x5B, 0x48, 0x41


class Suppressed(Exception):
    pass


def make_hook(monkeypatch, events):
    from gemini_dictation import hotkey

    monkeypatch.setattr(hotkey._WindowsHook, "_mask", lambda self: events.append("mask"))
    mods, main = hotkey.parse_hotkey("<cmd>+h")
    hook = hotkey._WindowsHook(mods, main, lambda: events.append("start"), lambda: events.append("stop"))

    def suppress():
        raise Suppressed

    hook._listener = SimpleNamespace(suppress_event=suppress)
    return hook


def send(hook, msg, vk):
    try:
        hook._filter(msg, SimpleNamespace(vkCode=vk, flags=0))
        return "passed"
    except Suppressed:
        return "swallowed"


def test_win_h_hold(monkeypatch):
    events = []
    hook = make_hook(monkeypatch, events)
    assert send(hook, WM_KEYDOWN, VK_LWIN) == "passed"
    assert send(hook, WM_KEYDOWN, VK_H) == "swallowed"
    assert send(hook, WM_KEYDOWN, VK_H) == "swallowed"  # key repeat
    assert hook.any_down()
    assert send(hook, WM_KEYUP, VK_H) == "swallowed"
    assert send(hook, WM_KEYUP, VK_LWIN) == "passed"
    assert not hook.any_down()
    assert events == ["mask", "start", "start", "stop"]


def test_win_released_first(monkeypatch):
    events = []
    hook = make_hook(monkeypatch, events)
    send(hook, WM_KEYDOWN, VK_LWIN)
    send(hook, WM_KEYDOWN, VK_H)
    send(hook, WM_KEYUP, VK_LWIN)
    assert send(hook, WM_KEYUP, VK_H) == "swallowed"
    assert events[:3] == ["mask", "start", "stop"]


def test_plain_h_and_other_win_combos_pass(monkeypatch):
    events = []
    hook = make_hook(monkeypatch, events)
    assert send(hook, WM_KEYDOWN, VK_H) == "passed"
    assert send(hook, WM_KEYUP, VK_H) == "passed"
    send(hook, WM_KEYDOWN, VK_LWIN)
    assert send(hook, WM_KEYDOWN, VK_A) == "passed"  # Win+A still works
    assert events == []


def test_hook_is_refreshed_while_idle_and_join_survives(monkeypatch):
    """The Windows hook is re-installed periodically; join() keeps waiting across refreshes."""
    import threading
    import time

    from gemini_dictation import hotkey

    made = []

    class FakeBackend:
        def __init__(self, *a):
            self.stopped = False
            made.append(self)

        def start(self):
            pass

        def stop(self):
            self.stopped = True

        def any_down(self):
            return False

    monkeypatch.setattr(hotkey, "HOOK_REFRESH_SECONDS", 0.05)
    monkeypatch.setattr(hotkey, "_WindowsHook", FakeBackend)
    listener = hotkey.HotkeyListener("<cmd>+h", "hold", lambda: None, lambda: None)
    listener.start()
    joiner = threading.Thread(target=listener.join, daemon=True)
    joiner.start()
    time.sleep(0.3)
    assert len(made) >= 3
    assert all(b.stopped for b in made[:-1]) and not made[-1].stopped
    assert joiner.is_alive()  # refresh must not end the app
    listener.stop()
    joiner.join(1)
    assert not joiner.is_alive()
    assert made[-1].stopped


def _drain(listener):
    import time

    deadline = time.monotonic() + 2
    while not listener._work.empty() and time.monotonic() < deadline:
        time.sleep(0.01)
    time.sleep(0.05)


def test_hold_and_toggle_triggers():
    """Callbacks run on a worker thread, so the keyboard hook itself returns immediately."""
    import threading

    from gemini_dictation.hotkey import HotkeyListener

    events = []
    hook_thread = threading.get_ident()

    def record(name):
        def cb():
            assert threading.get_ident() != hook_thread
            events.append(name)

        return cb

    hold = HotkeyListener("<cmd>+h", "hold", record("start"), record("stop"))
    hold._combo_pressed(); hold._combo_pressed(); hold._combo_released()
    _drain(hold)
    assert events == ["start", "stop"]

    events.clear()
    toggle = HotkeyListener("<cmd>+h", "toggle", record("start"), record("stop"))
    toggle._combo_pressed(); toggle._combo_released()
    toggle._combo_pressed(); toggle._combo_released()
    _drain(toggle)
    assert events == ["start", "stop"]
