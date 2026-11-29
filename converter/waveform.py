"""Decode short waveform windows for useful close-up inspection."""

import subprocess

import numpy as np

from .ffmpeg_utils import check_ffmpeg


def waveform_window(path, start, seconds, rate, points=12000, channels=1):
    if not 0 <= start or not 0 < seconds <= 30:
        raise ValueError("Detailed waveform windows must be between 0 and 30 seconds.")
    if channels not in (1, 2):
        raise ValueError("Detailed waveform windows support mono or stereo audio.")
    result = subprocess.run(
        [
            str(check_ffmpeg()),
            "-v",
            "error",
            "-nostdin",
            "-ss",
            f"{start:.9f}",
            "-i",
            str(path),
            "-map",
            "0:a:0",
            "-t",
            f"{seconds:.9f}",
            "-ac",
            str(channels),
            "-ar",
            str(rate),
            "-f",
            "f32le",
            "pipe:1",
        ],
        capture_output=True,
        timeout=30,
    )
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip())
    data = np.frombuffer(result.stdout, dtype="<f4")
    if not len(data):
        raise ValueError("No audio in this time window.")
    if len(data) % channels:
        raise ValueError("Could not decode a complete audio frame for this time window.")
    data = data.reshape(-1, channels)
    step = max(1, int(np.ceil(len(data) / points)))
    padding = (-len(data)) % step
    blocks = np.pad(data, ((0, padding), (0, 0)), mode="edge").reshape(-1, step, channels)
    low, high = blocks.min(axis=1).T, blocks.max(axis=1).T
    if channels == 1:
        low, high = low[0], high[0]
    return dict(start=start, seconds=len(data) / rate, low=low, high=high)
