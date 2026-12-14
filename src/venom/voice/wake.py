"""Détection du mot de réveil avec openWakeWord (modèle .onnx optionnel)."""

from __future__ import annotations

from pathlib import Path

from venom.config import VoiceConfig
from venom.voice.audio import MicStream


class WakeError(RuntimeError):
    pass


class WakeWord:
    def __init__(self, cfg: VoiceConfig) -> None:
        if not cfg.wakeword_model:
            raise WakeError("Aucun modèle de mot de réveil configuré.")
        self.model_path = Path(cfg.wakeword_model).expanduser()
        if not self.model_path.is_file():
            raise WakeError(f"Modèle openWakeWord introuvable : {self.model_path}")
        try:
            from openwakeword.model import Model
        except ImportError as exc:
            raise WakeError(
                "openWakeWord n'est pas installé. Lance `uv sync --extra wake`."
            ) from exc
        try:
            self.model = Model(
                wakeword_models=[str(self.model_path)],
                inference_framework="onnx",
            )
        except Exception as exc:
            raise WakeError(f"Impossible de charger le modèle : {exc}") from exc
        self.cfg = cfg

    def wait(self) -> bool:
        import numpy as np

        stream = MicStream(self.cfg.sample_rate, 80)
        try:
            while True:
                frame = np.clip(stream.read(), -1.0, 1.0)
                pcm = (frame * 32767).astype(np.int16)
                scores = self.model.predict(pcm)
                if max(scores.values(), default=0.0) >= self.cfg.wakeword_threshold:
                    self.model.reset()
                    return True
        finally:
            stream.close()
