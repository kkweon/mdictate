"""Behaviour of microphone helpers (audio.py) that do not need a real microphone."""

import numpy as np

from mdictate import audio


def _tone(amplitude: float, seconds: float = 0.1) -> bytes:
    t = np.arange(int(audio.SAMPLE_RATE * seconds)) / audio.SAMPLE_RATE
    return (amplitude * np.sin(2 * np.pi * 440 * t)).astype(np.int16).tobytes()


def test_given_silence_when_loudness_measured_then_meter_reads_zero():
    # Given: a chunk of digital silence
    chunk = bytes(audio.CHUNK_FRAMES * 2)

    # When: its loudness is measured
    level = audio.loudness(chunk)

    # Then: the meter shows nothing
    assert level == 0.0


def test_given_normal_speech_volume_when_loudness_measured_then_meter_reads_mid_range():
    # Given: a tone about as loud as normal speech into a laptop mic (RMS ~1 400)
    chunk = _tone(2_000)

    # When: its loudness is measured
    level = audio.loudness(chunk)

    # Then: the meter sits in the middle, leaving room for louder speech
    assert 0.4 < level < 0.8


def test_given_clipping_loud_input_when_loudness_measured_then_meter_caps_at_one():
    # Given: the loudest possible signal
    chunk = _tone(32_000)

    # When: its loudness is measured
    level = audio.loudness(chunk)

    # Then: the meter is full but never over 1
    assert level == 1.0


def test_given_recorder_never_started_when_level_read_then_it_is_zero():
    # Given: a recorder that has not started
    recorder = audio.Recorder()

    # When / Then: the overlay reads a level of 0 (no crash, empty meter)
    assert recorder.level == 0.0
