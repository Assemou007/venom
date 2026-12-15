"""Tests des caractéristiques audio envoyées au HUD."""

from __future__ import annotations

import math

import pytest

np = pytest.importorskip("numpy")

from venom.voice.features import audio_features  # noqa: E402


def _sine(frequency: float, amplitude: float, seconds: float = 0.5) -> np.ndarray:
    rate = 16000
    samples = np.arange(int(rate * seconds), dtype=np.float32) / rate
    return (amplitude * np.sin(2 * math.pi * frequency * samples)).astype(np.float32)


def test_silence_has_no_energy() -> None:
    level, tone = audio_features(np.zeros(480, dtype=np.float32), 16000)
    assert level == 0.0
    assert tone == 0.0


def test_level_tracks_amplitude() -> None:
    quiet, _ = audio_features(_sine(440, 0.005), 16000)
    loud, _ = audio_features(_sine(440, 0.2), 16000)
    assert 0.0 < quiet < 0.5
    assert loud > quiet
    assert 0.0 <= loud <= 1.0


def test_tone_tracks_spectral_centroid() -> None:
    _, low = audio_features(_sine(180, 0.2), 16000)
    _, high = audio_features(_sine(3000, 0.2), 16000)
    assert 0.0 <= low < high <= 1.0
