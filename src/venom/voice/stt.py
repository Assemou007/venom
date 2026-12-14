"""Transcription locale avec faster-whisper."""

from __future__ import annotations

import logging

from venom.config import STTConfig, data_dir

logger = logging.getLogger(__name__)


class STTError(RuntimeError):
    pass


class WhisperSTT:
    def __init__(self, cfg: STTConfig) -> None:
        self.cfg = cfg
        self._model = None

    def _load(self):
        if self._model is not None:
            return self._model
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise STTError(
                "faster-whisper n'est pas installé. Lance `uv sync --extra voice`."
            ) from exc
        model_dir = data_dir() / "models" / "whisper"
        model_dir.mkdir(parents=True, exist_ok=True)
        logger.info("Chargement de Whisper %s…", self.cfg.model)
        self._model = WhisperModel(
            self.cfg.model,
            device=self.cfg.device,
            compute_type=self.cfg.compute_type,
            cpu_threads=self.cfg.cpu_threads,
            download_root=str(model_dir),
        )
        return self._model

    def transcribe(self, audio) -> str:
        if audio is None or len(audio) == 0:
            return ""
        model = self._load()
        segments, _info = model.transcribe(
            audio,
            language=self.cfg.language,
            beam_size=1,
            best_of=1,
            vad_filter=True,
            condition_on_previous_text=False,
            without_timestamps=True,
        )
        text = " ".join(segment.text.strip() for segment in segments if segment.text.strip())
        return " ".join(text.split())
