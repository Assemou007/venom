"""Caractéristiques audio pour l'interface réactive.

`level` mesure l'énergie (0–1) et `tone` le centroïde spectral normalisé
(0 = grave, 1 = aigu). Ces deux valeurs suffisent à faire respirer le cercle
et à déplacer sa teinte pendant que Venom parle.
"""

from __future__ import annotations

import math

import numpy as np

MIN_FREQ = 90.0
MAX_FREQ = 4000.0
FULL_SCALE_RMS = 0.18


def audio_features(frame: np.ndarray, sample_rate: int) -> tuple[float, float]:
    """Retourne (niveau, tonalité) dans [0, 1]."""
    if frame.size == 0 or sample_rate <= 0:
        return 0.0, 0.0

    rms = float(np.sqrt(np.mean(np.square(frame))))
    level = min(1.0, max(0.0, (rms / FULL_SCALE_RMS) ** 0.7))

    windowed = frame * np.hanning(frame.size)
    spectrum = np.abs(np.fft.rfft(windowed))
    total = float(spectrum.sum())
    if total <= 1e-9:
        return level, 0.0

    freqs = np.fft.rfftfreq(frame.size, d=1.0 / sample_rate)
    centroid = float((spectrum * freqs).sum() / total)
    centroid = max(MIN_FREQ, min(MAX_FREQ, centroid))
    tone = math.log(centroid / MIN_FREQ) / math.log(MAX_FREQ / MIN_FREQ)
    return level, min(1.0, max(0.0, tone))
