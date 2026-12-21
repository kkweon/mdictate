"""Microphone capture (16 kHz mono 16-bit PCM) and feedback beeps."""

from __future__ import annotations

import io
import threading
import wave
from typing import Callable

import numpy as np

# sounddevice is imported only when sound is needed: importing it initialises PortAudio,
# which fails on machines without an audio server (CI runners, headless Linux).

SAMPLE_RATE = 16_000
CHUNK_FRAMES = 1_600  # 100 ms, the chunk size the Live API docs recommend


class Recorder:
    """Records from the default microphone until stop() is called.

    on_chunk, if given, receives each 100 ms chunk of raw PCM bytes as it arrives
    (used for live streaming).
    """

    def __init__(self, on_chunk: Callable[[bytes], None] | None = None) -> None:
        self._on_chunk = on_chunk
        self._chunks: list[bytes] = []
        self._lock = threading.Lock()
        self._stream = None  # sounddevice.RawInputStream while recording
        self.level = 0.0  # loudness of the latest chunk, 0..1 (for the on-screen meter)

    def start(self) -> None:
        self._chunks = []
        self.level = 0.0
        import sounddevice as sd

        self._stream = sd.RawInputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16",
            blocksize=CHUNK_FRAMES,
            callback=self._callback,
        )
        self._stream.start()

    def _callback(self, indata, frames, time_info, status) -> None:  # noqa: ARG002
        data = bytes(indata)
        self.level = loudness(data)
        with self._lock:
            self._chunks.append(data)
        if self._on_chunk:
            self._on_chunk(data)

    def stop(self) -> bytes:
        """Stop recording and return all captured PCM bytes."""
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        self.level = 0.0
        with self._lock:
            return b"".join(self._chunks)


def pcm_to_wav(pcm: bytes, sample_rate: int = SAMPLE_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm)
    return buf.getvalue()


def wav_to_pcm16k(wav_bytes: bytes) -> bytes:
    """Read a WAV file and return 16 kHz mono int16 PCM (simple linear resample)."""
    with wave.open(io.BytesIO(wav_bytes), "rb") as wav:
        channels, width, rate = wav.getnchannels(), wav.getsampwidth(), wav.getframerate()
        raw = wav.readframes(wav.getnframes())
    if width != 2:
        raise ValueError("Only 16-bit WAV files are supported")
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    if rate != SAMPLE_RATE:
        n_out = int(len(samples) * SAMPLE_RATE / rate)
        samples = np.interp(np.linspace(0, len(samples) - 1, n_out), np.arange(len(samples)), samples)
    return samples.clip(-32768, 32767).astype(np.int16).tobytes()


def duration_seconds(pcm: bytes) -> float:
    return len(pcm) / 2 / SAMPLE_RATE


def loudness(pcm: bytes) -> float:
    """0..1 loudness of a PCM chunk on a log scale: quiet room ~0, normal speech ~0.5-0.8."""
    if not pcm:
        return 0.0
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    rms = float(np.sqrt(np.mean(samples**2)))
    if rms < 1:
        return 0.0
    # 100 RMS (room noise) -> 0, 10 000 RMS (loud speech) -> 1
    return min(max((np.log10(rms) - 2.0) / 2.0, 0.0), 1.0)


def is_silent(pcm: bytes, threshold: float = 300.0) -> bool:
    """True when the clip has no speech-level signal (avoids paying for empty clips)."""
    if not pcm:
        return True
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    return float(np.sqrt(np.mean(samples**2))) < threshold


def beep(freq: float, ms: int = 90) -> None:
    """Short non-blocking tone; failures are ignored (no output device, etc.)."""
    try:
        import sounddevice as sd

        t = np.linspace(0, ms / 1000, int(44_100 * ms / 1000), endpoint=False)
        tone = 0.2 * np.sin(2 * np.pi * freq * t) * np.hanning(len(t))
        sd.play(tone.astype(np.float32), 44_100, blocking=False)
    except Exception:
        pass
