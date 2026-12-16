"""Transcription locale avec faster-whisper."""

from __future__ import annotations

import logging
import threading

from venom.config import STTConfig, data_dir

logger = logging.getLogger(__name__)

# Modèle base spécialisé français : même vitesse que `base`, meilleure
# reconnaissance des tournures courantes (« Quelle heure est-il ? »).
MODEL_ALIASES = {
    "base-fr": "PhoenixR49/faster-whisper-base-french-cased-int8",
}
DEFAULT_MODEL = "base-fr"

# Biais léger vers les commandes et demandes courantes : sans cela,
# « mets-toi en veille » sort souvent en « mais toi en veille » avec un
# petit modèle. Le prompt reste court pour ne pas dégrader le reste.
INITIAL_PROMPT = (
    "Hey Venom. Mets-toi en veille. Au revoir. Quelle heure est-il ? "
    "Quel temps fera-t-il ? Ouvre un fichier. Hey Venom."
)


class STTError(RuntimeError):
    pass


class WhisperSTT:
    def __init__(self, cfg: STTConfig) -> None:
        self.cfg = cfg
        self._model = None
        self._lock = threading.Lock()
        self._loaded_name: str | None = None

    def model_name(self) -> str:
        return MODEL_ALIASES.get(self.cfg.model, self.cfg.model or DEFAULT_MODEL)

    def _load(self):
        if self._model is not None:
            return self._model
        with self._lock:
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
            requested = self.model_name()
            candidates = [requested]
            if requested != "base":
                candidates.append("base")
            last_error: Exception | None = None
            for name in candidates:
                logger.info("Chargement de Whisper %s…", name)
                try:
                    model = WhisperModel(
                        name,
                        device=self.cfg.device,
                        compute_type=self.cfg.compute_type,
                        cpu_threads=self.cfg.cpu_threads,
                        download_root=str(model_dir),
                    )
                except Exception as exc:  # noqa: BLE001 - repli sur base
                    last_error = exc
                    logger.warning("Whisper %s indisponible : %s", name, exc)
                    continue
                self._model = model
                self._loaded_name = name
                return model
            raise STTError(
                f"Impossible de charger Whisper {requested} : {last_error}"
            )

    def preload(self) -> None:
        """Charge le modèle en arrière-plan pour éviter l'attente au 1er tour."""
        try:
            self._load()
        except STTError:
            logger.exception("Préchargement de Whisper impossible")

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
            vad_parameters={"min_silence_duration_ms": 500, "speech_pad_ms": 200},
            condition_on_previous_text=False,
            without_timestamps=True,
            initial_prompt=INITIAL_PROMPT,
        )
        text = " ".join(segment.text.strip() for segment in segments if segment.text.strip())
        return " ".join(text.split())
