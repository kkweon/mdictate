"""Behaviour of the status badge next to the cursor (overlay.py)."""

from mdictate import overlay

SCREEN = (0, 0, 1920, 1040)  # work area of a 1080p monitor, taskbar excluded
BADGE = (150, 30)


def test_given_recording_when_badge_drawn_then_it_says_listening_in_red():
    # Given / When: the app is recording
    look = overlay.look_for("recording")

    # Then: the badge reads "듣는 중" in red
    assert look == ("듣는 중", "#e5484d")


def test_given_waiting_for_gemini_when_badge_drawn_then_it_says_transcribing_in_amber():
    # Given / When: the clip was sent and the app waits for the text
    look = overlay.look_for("transcribing")

    # Then: the badge reads "받아쓰는 중" in amber
    assert look == ("받아쓰는 중", "#f5a524")


def test_given_idle_or_no_key_when_badge_drawn_then_it_is_hidden():
    # Given / When: nothing is happening, or no API key is set yet
    looks = [overlay.look_for("idle"), overlay.look_for("setup")]

    # Then: no badge is shown
    assert looks == [None, None]


def test_given_cursor_in_middle_of_screen_when_badge_placed_then_it_sits_below_right_of_cursor():
    # Given: the cursor is in the middle of the screen
    cursor = (900, 500)

    # When: the badge is placed
    x, y = overlay.place_near(cursor, BADGE, SCREEN)

    # Then: it sits just below and to the right of the cursor tip
    assert (x, y) == (900 + overlay.OFFSET[0], 500 + overlay.OFFSET[1])


def test_given_cursor_at_bottom_right_corner_when_badge_placed_then_it_flips_to_stay_on_screen():
    # Given: the cursor is near the bottom-right corner
    cursor = (1910, 1030)

    # When: the badge is placed
    x, y = overlay.place_near(cursor, BADGE, SCREEN)

    # Then: it flips above-left of the cursor and stays fully inside the screen
    assert x + BADGE[0] <= SCREEN[2] and y + BADGE[1] <= SCREEN[3]
    assert x < cursor[0] and y < cursor[1]


def test_given_second_monitor_left_of_main_when_badge_placed_then_it_stays_on_that_monitor():
    # Given: a monitor at negative coordinates (left of the main one), cursor at its left edge
    left_monitor = (-1920, 0, 0, 1040)
    cursor = (-1915, 5)

    # When: the badge is placed
    x, y = overlay.place_near(cursor, BADGE, left_monitor)

    # Then: it is on that monitor, not pushed onto the main one
    assert -1920 <= x and x + BADGE[0] <= 0 and y >= 0


def test_given_mic_levels_when_meter_drawn_then_cells_light_in_proportion_and_never_overflow():
    # Given: silence, half volume, full volume, and an out-of-range value
    levels = [0.0, 0.5, 1.0, 3.0]

    # When: the meter is drawn with 8 cells
    lit = [overlay.level_bar(level, cells=8) for level in levels]

    # Then: 0, half, all cells, and still all cells for the out-of-range value
    assert lit == [0, 4, 8, 8]


def test_given_not_windows_when_overlay_started_then_it_does_nothing(monkeypatch):
    # Given: a non-Windows platform
    monkeypatch.setattr(overlay.sys, "platform", "linux")
    badge = overlay.Overlay()

    # When: it is started and told the app is recording
    badge.start()
    badge.set_state("recording")

    # Then: no window thread was created
    assert not badge.enabled and badge._thread is None
    badge.stop()
