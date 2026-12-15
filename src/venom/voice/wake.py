"""Mot de réveil local : Vosk (défaut) ou openWakeWord (.onnx optionnel)."""

from __future__ import annotations

import importlib.util
import json
import logging
import re
import shutil
import unicodedata
import zipfile
from collections.abc import Callable
from pathlib import Path

import httpx

from venom.config import VoiceConfig, data_dir
from venom.voice.audio import MicStream, read_wav

logger = logging.getLogger(__name__)

VOSK_MODEL_NAME = "vosk-model-small-fr-0.22"
VOSK_MODEL_URL = f"https://alphacephei.com/vosk/models/{VOSK_MODEL_NAME}.zip"
FrameCallback = Callable[[float, float], None]


class WakeError(RuntimeError):
    pass


def default_vosk_model_path() -> Path:
    return data_dir() / "models" / VOSK_MODEL_NAME


def vosk_model_ready(path: Path) -> bool:
    return path.is_dir() and (path / "am").is_dir() and (path / "graph").is_dir()


def install_vosk_model(progress: Callable[[str], None] | None = None) -> Path:
    """Télécharge et installe le petit modèle Vosk français (≈ 66 Mo)."""
    target = default_vosk_model_path()
    if vosk_model_ready(target):
        if progress:
            progress(f"Modèle déjà présent : {target}")
        return target

    target.parent.mkdir(parents=True, exist_ok=True)
    archive = target.parent / f"{VOSK_MODEL_NAME}.zip.part"
    temporary = target.parent / f"{VOSK_MODEL_NAME}.tmp"
    shutil.rmtree(temporary, ignore_errors=True)

    if progress:
        progress(f"Téléchargement de {VOSK_MODEL_URL}")
    try:
        with httpx.stream(
            "GET",
            VOSK_MODEL_URL,
            follow_redirects=True,
            timeout=httpx.Timeout(300.0, connect=20.0),
        ) as response:
            response.raise_for_status()
            with archive.open("wb") as handle:
                for chunk in response.iter_bytes(65536):
                    handle.write(chunk)
        if progress:
            progress(f"Archive reçue ({archive.stat().st_size // 1024} Ko), extraction…")

        temporary.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive) as bundle:
            for member in bundle.infolist():
                parts = Path(member.filename).parts
                if member.filename.startswith("/") or ".." in parts:
                    raise WakeError("Archive Vosk invalide : chemin non sûr.")
            bundle.extractall(temporary)

        extracted = temporary / VOSK_MODEL_NAME
        if not vosk_model_ready(extracted):
            raise WakeError("Archive Vosk incomplète : modèle introuvable après extraction.")

        if target.exists():
            shutil.rmtree(target)
        extracted.rename(target)
    finally:
        shutil.rmtree(temporary, ignore_errors=True)
        archive.unlink(missing_ok=True)

    if progress:
        progress(f"Mot de réveil prêt : {target}")
    return target


def normalize_text(text: str) -> str:
    """Minuscules, sans accents ni ponctuation, pour comparer les transcriptions."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    ascii_text = "".join(char for char in decomposed if not unicodedata.combining(char))
    ascii_text = ascii_text.replace("'", " ").replace("’", " ")
    ascii_text = re.sub(r"[^a-z0-9]+", " ", ascii_text)
    return " ".join(ascii_text.split())


def phrase_variants(phrases: list[str]) -> list[str]:
    variants: set[str] = set()
    for phrase in phrases:
        normalized = normalize_text(phrase)
        if not normalized:
            continue
        variants.add(normalized)
        if normalized.startswith("hey "):
            variants.add("he " + normalized[4:])
            variants.add("et " + normalized[4:])
        if "venom" in normalized.split():
            variants.add(normalized.replace("venom", "venin"))
    return sorted(variants)


def _edit_distance(left: str, right: str) -> int:
    if left == right:
        return 0
    if abs(len(left) - len(right)) > 1:
        return 2
    previous = list(range(len(right) + 1))
    for i, char_left in enumerate(left, start=1):
        current = [i]
        for j, char_right in enumerate(right, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[j] + 1,
                    previous[j - 1] + (char_left != char_right),
                )
            )
        previous = current
    return previous[-1]


def _token_matches(text_token: str, phrase_token: str) -> bool:
    if text_token == phrase_token:
        return True
    return min(len(text_token), len(phrase_token)) >= 5 and _edit_distance(
        text_token, phrase_token
    ) <= 1


def _find_span(tokens: list[str], phrase_tokens: list[str]) -> int | None:
    if not phrase_tokens or len(phrase_tokens) > len(tokens):
        return None
    for start in range(len(tokens) - len(phrase_tokens) + 1):
        if all(
            _token_matches(tokens[start + offset], phrase_token)
            for offset, phrase_token in enumerate(phrase_tokens)
        ):
            return start
    return None


def _resample(sample_rate: int, audio, target_rate: int):
    import numpy as np

    if sample_rate == target_rate:
        return audio
    target = int(len(audio) * target_rate / sample_rate)
    return np.interp(
        np.linspace(0, len(audio), target, endpoint=False),
        np.arange(len(audio)),
        audio,
    ).astype("float32")


def force_c_numeric_locale() -> None:
    """Vosk formate ses flottants avec la locale ; JSON exige un point.

    Qt appelle `setlocale(LC_ALL, "")` au démarrage : sous une session
    française, Vosk écrit alors `0,985600` au lieu de `0.985600` et
    `json.loads` refuse le résultat. On force donc la locale numérique C.
    """
    import locale

    try:
        if locale.setlocale(locale.LC_NUMERIC) != "C":
            locale.setlocale(locale.LC_NUMERIC, "C")
    except locale.Error:
        logger.warning("Impossible de forcer LC_NUMERIC=C pour Vosk.")


def _parse_result(raw: str) -> dict:
    """Décode un résultat Vosk sans faire tomber la boucle de réveil."""
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        # Filet de sécurité si LC_NUMERIC n'a pas pu être forcé : Vosk écrit
        # alors les flottants avec une virgule (« conf » : 0,985).
        normalized = re.sub(r"(:\s*-?\d+),(\d+)", r"\1.\2", raw)
        if normalized != raw:
            try:
                parsed = json.loads(normalized)
            except json.JSONDecodeError:
                pass
            else:
                logger.warning(
                    "Résultat Vosk avec virgule décimale ; LC_NUMERIC devrait être C."
                )
                return parsed if isinstance(parsed, dict) else {}
        logger.warning("Résultat Vosk illisible (%s) : %r", exc, raw[:200])
        return {}
    return parsed if isinstance(parsed, dict) else {}


class VoskWakeWord:
    """Détection par grammaire Vosk : très léger, adapté au CPU."""

    def __init__(self, cfg: VoiceConfig) -> None:
        if importlib.util.find_spec("vosk") is None:
            raise WakeError(
                "Vosk n'est pas installé. Lance `uv sync --extra wake`."
            )
        self.cfg = cfg
        self.model_path = (
            Path(cfg.wakeword_model).expanduser()
            if cfg.wakeword_model
            else default_vosk_model_path()
        )
        if not vosk_model_ready(self.model_path):
            raise WakeError(
                f"Modèle Vosk introuvable : {self.model_path}. "
                "Lance `venom wake-setup`."
            )
        from vosk import Model, SetLogLevel

        SetLogLevel(-1)
        try:
            self.model = Model(str(self.model_path))
        except Exception as exc:  # pragma: no cover - dépend du modèle
            raise WakeError(f"Impossible de charger le modèle Vosk : {exc}") from exc
        self.phrases = phrase_variants(cfg.wakeword_phrases)

    def _recognizer(self):
        from vosk import KaldiRecognizer

        force_c_numeric_locale()
        grammar = sorted(set(self.phrases + ["[unk]"]))
        recognizer = KaldiRecognizer(
            self.model,
            self.cfg.sample_rate,
            json.dumps(grammar, ensure_ascii=False),
        )
        recognizer.SetWords(True)
        return recognizer

    def _match(self, text: str, words: list[dict]) -> tuple[str, float] | None:
        tokens = normalize_text(text).split()
        for phrase in self.phrases:
            phrase_tokens = phrase.split()
            start = _find_span(tokens, phrase_tokens)
            if start is None:
                continue
            span = words[start : start + len(phrase_tokens)]
            if len(span) == len(phrase_tokens):
                confidence = min(float(word.get("conf", 0.0)) for word in span)
            else:
                confidence = 1.0
            if confidence >= self.cfg.wakeword_min_confidence:
                return phrase, confidence
        return None

    def _accept(self, recognizer, pcm: bytes) -> tuple[str, float] | None:
        if not recognizer.AcceptWaveform(pcm):
            return None
        result = _parse_result(recognizer.Result())
        return self._match(result.get("text", ""), result.get("result", []))

    def wait(self, on_frame: FrameCallback | None = None) -> bool:
        import numpy as np

        from venom.voice.features import audio_features

        stream = MicStream(self.cfg.sample_rate, self.cfg.block_ms)
        recognizer = self._recognizer()
        try:
            while True:
                frame = np.clip(stream.read(), -1.0, 1.0)
                if on_frame:
                    on_frame(*audio_features(frame, self.cfg.sample_rate))
                pcm = (frame * 32767).astype(np.int16).tobytes()
                if self._accept(recognizer, pcm):
                    recognizer.FinalResult()
                    return True
        finally:
            stream.close()

    def detect_file(self, path: str | Path) -> tuple[bool, list[str]]:
        import numpy as np

        sample_rate, audio = read_wav(path)
        audio = _resample(sample_rate, audio, self.cfg.sample_rate)
        recognizer = self._recognizer()
        transcripts: list[str] = []
        chunk = max(1, int(self.cfg.sample_rate * self.cfg.block_ms / 1000))
        for start in range(0, len(audio), chunk):
            frame = np.clip(audio[start : start + chunk], -1.0, 1.0)
            pcm = (frame * 32767).astype(np.int16).tobytes()
            if recognizer.AcceptWaveform(pcm):
                result = _parse_result(recognizer.Result())
                text = result.get("text", "")
                if text:
                    transcripts.append(text)
                if self._match(text, result.get("result", [])):
                    return True, transcripts
        final = _parse_result(recognizer.FinalResult())
        text = final.get("text", "")
        if text:
            transcripts.append(text)
        return bool(self._match(text, final.get("result", []))), transcripts


class OpenWakeWord:
    """Détection openWakeWord avec un modèle .onnx fourni par l'utilisateur."""

    def __init__(self, cfg: VoiceConfig) -> None:
        if not cfg.wakeword_model:
            raise WakeError("Aucun modèle openWakeWord configuré.")
        self.model_path = Path(cfg.wakeword_model).expanduser()
        if not self.model_path.is_file():
            raise WakeError(f"Modèle openWakeWord introuvable : {self.model_path}")
        if importlib.util.find_spec("openwakeword") is None:
            raise WakeError(
                "openWakeWord n'est pas installé. Lance `uv sync --extra wake-oww`."
            )
        try:
            from openwakeword.model import Model

            self.model = Model(
                wakeword_models=[str(self.model_path)],
                inference_framework="onnx",
            )
        except Exception as exc:  # pragma: no cover - dépend du modèle
            raise WakeError(f"Impossible de charger le modèle : {exc}") from exc
        self.cfg = cfg

    def wait(self, on_frame: FrameCallback | None = None) -> bool:
        import numpy as np

        from venom.voice.features import audio_features

        stream = MicStream(self.cfg.sample_rate, 80)
        try:
            while True:
                frame = np.clip(stream.read(), -1.0, 1.0)
                if on_frame:
                    on_frame(*audio_features(frame, self.cfg.sample_rate))
                pcm = (frame * 32767).astype(np.int16)
                scores = self.model.predict(pcm)
                if max(scores.values(), default=0.0) >= self.cfg.wakeword_threshold:
                    self.model.reset()
                    return True
        finally:
            stream.close()

    def detect_file(self, path: str | Path) -> tuple[bool, list[str]]:
        import numpy as np

        sample_rate, audio = read_wav(path)
        audio = _resample(sample_rate, audio, self.cfg.sample_rate)
        chunk = int(self.cfg.sample_rate * 0.08)
        for start in range(0, len(audio), chunk):
            frame = np.clip(audio[start : start + chunk], -1.0, 1.0)
            pcm = (frame * 32767).astype(np.int16)
            scores = self.model.predict(pcm)
            if max(scores.values(), default=0.0) >= self.cfg.wakeword_threshold:
                self.model.reset()
                return True, []
        return False, []


WakeWord = VoskWakeWord | OpenWakeWord


def build_wake_word(cfg: VoiceConfig) -> WakeWord | None:
    engine = cfg.wake_engine.strip().lower()
    if engine in {"", "off", "none", "disabled"}:
        return None
    if engine == "vosk":
        return VoskWakeWord(cfg)
    if engine in {"openwakeword", "openwake", "oww"}:
        return OpenWakeWord(cfg)
    raise WakeError(f"Moteur de mot de réveil inconnu : `{cfg.wake_engine}`.")
