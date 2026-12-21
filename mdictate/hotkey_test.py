"""Behaviour of the push-to-talk hotkey (hotkey.py).

Windows tests feed fake low-level keyboard events to the hook, so no real keyboard is needed.
"""

import sys
import threading
import time
from types import SimpleNamespace

import pytest

from mdictate import hotkey

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows keyboard hook")

WM_KEYDOWN, WM_KEYUP = 0x100, 0x101
VK_LWIN, VK_H, VK_A = 0x5B, 0x48, 0x41


# Helpers ---------------------------------------------------------------------------
class _Swallowed(Exception):
    """Raised by the fake suppress_event(): the hook swallowed the key."""


def _win_h_hook(monkeypatch, events: list) -> hotkey._WindowsHook:
    """A Win+H hook whose start/stop/mask actions are recorded in `events`."""
    monkeypatch.setattr(hotkey._WindowsHook, "_mask", lambda self: events.append("mask"))
    mods, main = hotkey.parse_hotkey("<cmd>+h")
    hook = hotkey._WindowsHook(mods, main, lambda: events.append("start"), lambda: events.append("stop"))

    def suppress():
        raise _Swallowed

    hook._listener = SimpleNamespace(suppress_event=suppress)
    return hook


def _key(hook, msg: int, vk: int) -> str:
    """Send one key event; returns 'passed' (reaches other apps) or 'swallowed'."""
    try:
        hook._filter(msg, SimpleNamespace(vkCode=vk, flags=0))
        return "passed"
    except _Swallowed:
        return "swallowed"


def _wait_for_worker(listener) -> None:
    deadline = time.monotonic() + 2
    while not listener._work.empty() and time.monotonic() < deadline:
        time.sleep(0.01)
    time.sleep(0.05)


# Windows hook ----------------------------------------------------------------------
@windows_only
def test_given_win_held_when_h_pressed_and_released_then_h_is_swallowed_and_recording_starts_and_stops(monkeypatch):
    # Given: the Win key is down
    events = []
    hook = _win_h_hook(monkeypatch, events)
    assert _key(hook, WM_KEYDOWN, VK_LWIN) == "passed"

    # When: H goes down (with key repeat), then H and Win come up
    h_down = _key(hook, WM_KEYDOWN, VK_H)
    h_repeat = _key(hook, WM_KEYDOWN, VK_H)
    h_up = _key(hook, WM_KEYUP, VK_H)
    win_up = _key(hook, WM_KEYUP, VK_LWIN)

    # Then: H never reaches Windows (no Win+H dictation pop-up), the Start menu is masked,
    # recording starts on the press and stops on the release
    assert (h_down, h_repeat, h_up, win_up) == ("swallowed", "swallowed", "swallowed", "passed")
    assert events == ["mask", "start", "start", "stop"]
    assert not hook.any_down()


@windows_only
def test_given_win_h_recording_when_win_released_before_h_then_recording_stops_at_once(monkeypatch):
    # Given: Win+H is held, so recording is on
    events = []
    hook = _win_h_hook(monkeypatch, events)
    _key(hook, WM_KEYDOWN, VK_LWIN)
    _key(hook, WM_KEYDOWN, VK_H)

    # When: Win is let go first, then H
    _key(hook, WM_KEYUP, VK_LWIN)
    h_up = _key(hook, WM_KEYUP, VK_H)

    # Then: recording stops when Win is released, and the late H release is still swallowed
    assert events[:3] == ["mask", "start", "stop"]
    assert h_up == "swallowed"


@windows_only
def test_given_no_modifier_when_h_typed_then_it_reaches_the_app_normally(monkeypatch):
    # Given: no modifier key is down
    events = []
    hook = _win_h_hook(monkeypatch, events)

    # When: H is typed
    down, up = _key(hook, WM_KEYDOWN, VK_H), _key(hook, WM_KEYUP, VK_H)

    # Then: the letter goes through and nothing is recorded
    assert (down, up) == ("passed", "passed")
    assert events == []


@windows_only
def test_given_win_held_when_another_letter_pressed_then_that_windows_shortcut_still_works(monkeypatch):
    # Given: the Win key is down
    events = []
    hook = _win_h_hook(monkeypatch, events)
    _key(hook, WM_KEYDOWN, VK_LWIN)

    # When: A is pressed (Win+A opens the Action Center)
    result = _key(hook, WM_KEYDOWN, VK_A)

    # Then: Win+A passes through untouched
    assert result == "passed"
    assert events == []


@windows_only
def test_given_app_idle_when_refresh_interval_passes_then_hook_is_reinstalled_and_app_keeps_running(monkeypatch):
    # Given: a listener whose hook refreshes every 50 ms (normally 10 minutes)
    made = []

    class FakeHook:
        def __init__(self, *_args):
            self.stopped = False
            made.append(self)

        def start(self):
            pass

        def stop(self):
            self.stopped = True

        def any_down(self):
            return False

    monkeypatch.setattr(hotkey, "HOOK_REFRESH_SECONDS", 0.05)
    monkeypatch.setattr(hotkey, "_WindowsHook", FakeHook)
    listener = hotkey.HotkeyListener("<cmd>+h", "hold", lambda: None, lambda: None)
    listener.start()
    app_main = threading.Thread(target=listener.join, daemon=True)
    app_main.start()

    # When: several refresh intervals pass
    time.sleep(0.3)

    # Then: old hooks were removed and replaced, exactly one is live, and the app has not exited
    assert len(made) >= 3
    assert all(h.stopped for h in made[:-1]) and not made[-1].stopped
    assert app_main.is_alive()

    # And when the app stops, the live hook is removed too
    listener.stop()
    app_main.join(1)
    assert not app_main.is_alive() and made[-1].stopped


# Hold / toggle triggers (all platforms) ---------------------------------------------
def _recorder(events: list, hook_thread: int):
    def make(name):
        def callback():
            assert threading.get_ident() != hook_thread, "must not run inside the keyboard hook"
            events.append(name)

        return callback

    return make


def test_given_hold_trigger_when_combo_held_with_repeat_then_released_then_one_start_and_one_stop():
    # Given: hold mode ("record while held")
    events = []
    rec = _recorder(events, threading.get_ident())
    listener = hotkey.HotkeyListener("<cmd>+h", "hold", rec("start"), rec("stop"))

    # When: the combo goes down twice (key repeat) and is released
    listener._combo_pressed()
    listener._combo_pressed()
    listener._combo_released()
    _wait_for_worker(listener)

    # Then: one start, one stop, both run off the hook thread
    assert events == ["start", "stop"]


def test_given_toggle_trigger_when_combo_tapped_twice_then_first_tap_starts_and_second_stops():
    # Given: toggle mode ("tap to start, tap again to stop")
    events = []
    rec = _recorder(events, threading.get_ident())
    listener = hotkey.HotkeyListener("<cmd>+h", "toggle", rec("start"), rec("stop"))

    # When: the combo is tapped twice
    for _ in range(2):
        listener._combo_pressed()
        listener._combo_released()
    _wait_for_worker(listener)

    # Then: the first tap starts recording and the second stops it
    assert events == ["start", "stop"]
