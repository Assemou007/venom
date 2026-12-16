"""Synthèse vocale locale avec Piper."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from collections.abc import Callable
from pathlib import Path

import httpx

from venom.config import TTSConfig, data_dir
from venom.voice.audio import play_wav, read_wav

VOICE_BASE_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/siwis/medium"
SUPPORTED_VOICES = {"fr_FR-siwis-medium"}


class TTSError(RuntimeError):
    pass


_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+|\n+")


def split_sentences(text: str, max_chars: int = 180) -> list[str]:
    """Découpe la réponse en morceaux prononçables pour commencer plus tôt."""
    parts = [part.strip() for part in _SENTENCE_END.split(text) if part.strip()]
    chunks: list[str] = []
    for part in parts:
        while len(part) > max_chars:
            cut = part.rfind(",", 0, max_chars)
            if cut < max_chars // 2:
                cut = part.rfind(" ", 0, max_chars)
            if cut < max_chars // 2:
                cut = max_chars
            head = part[:cut].strip()
            if head:
                chunks.append(head)
            part = part[cut:].lstrip(" ,;:")
        if part:
            chunks.append(part)
    return chunks


def voices_dir() -> Path:
    path = data_dir() / "voices"
    path.mkdir(parents=True, exist_ok=True)
    return path


def voice_paths(voice: str) -> tuple[Path, Path]:
    base = voices_dir() / voice
    return Path(str(base) + ".onnx"), Path(str(base) + ".onnx.json")


def download_voice(voice: str = "fr_FR-siwis-medium", progress=None) -> tuple[Path, Path]:
    if voice not in SUPPORTED_VOICES:
        raise TTSError(
            f"Voix `{voice}` non gérée par le téléchargement automatique. "
            f"Disponible : {', '.join(sorted(SUPPORTED_VOICES))}."
        )
    model_path, config_path = voice_paths(voice)
    for suffix, destination in ((".onnx", model_path), (".onnx.json", config_path)):
        if destination.is_file() and destination.stat().st_size > 1000:
            continue
        url = f"{VOICE_BASE_URL}/{voice}{suffix}"
        if progress:
            progress(f"Téléchargement de {url}")
        with httpx.stream(
            "GET",
            url,
            follow_redirects=True,
            timeout=httpx.Timeout(300.0, connect=15.0),
        ) as response:
            response.raise_for_status()
            temporary = destination.with_suffix(destination.suffix + ".part")
            with temporary.open("wb") as handle:
                for chunk in response.iter_bytes(65536):
                    handle.write(chunk)
            temporary.replace(destination)
        if progress:
            progress(f"OK : {destination} ({destination.stat().st_size // 1024} Ko)")
    return model_path, config_path


class PiperTTS:
    def __init__(self, cfg: TTSConfig) -> None:
        self.cfg = cfg
        self.model_path = (
            Path(cfg.model_path).expanduser()
            if cfg.model_path
            else voice_paths(cfg.voice)[0]
        )
        self.binary = self._find_binary()
        self._voice = None
        self._voice_error: Exception | None = None
        self._voice_lock = threading.Lock()

    @staticmethod
    def _find_binary() -> str | None:
        found = shutil.which("piper")
        if found:
            return found
        candidate = Path(sys.executable).with_name("piper")
        return str(candidate) if candidate.is_file() else None

    def ensure_model(self) -> None:
        if self.model_path.is_file():
            return
        try:
            download_voice(self.cfg.voice)
        except TTSError:
            raise
        except Exception as exc:
            raise TTSError(f"Téléchargement de la voix impossible : {exc}") from exc
        self.model_path = voice_paths(self.cfg.voice)[0]

    def _load_voice(self):
        """Charge Piper en Python (recommandé) avec repli sur le binaire."""
        if self._voice is not None:
            return self._voice
        with self._voice_lock:
            if self._voice is not None:
                return self._voice
            if self._voice_error is not None:
                return None
            try:
                from piper_tts import PiperVoice
            except ImportError:
                self._voice_error = ImportError("piper_tts absent")
                return None
            self.ensure_model()
            try:
                self._voice = PiperVoice.load(self.model_path)
            except Exception as exc:  # noqa: BLE001 - repli binaire
                self._voice_error = exc
                return None
            return self._voice

    def _synthesize_python(self, text: str, output: Path) -> bool:
        voice = self._load_voice()
        if voice is None:
            return False
        from piper_tts import SynthesisConfig

        syn_config = SynthesisConfig(
            length_scale=self.cfg.length_scale if self.cfg.length_scale != 1.0 else None,
            sentence_silence=0.06,
        )
        with wave.open(str(output), "wb") as wav_file:
            voice.synthesize_wav(text, wav_file, syn_config=syn_config)
        return output.is_file() and output.stat().st_size > 44

    def _synthesize_binary(self, text: str, output: Path) -> None:
        if not self.binary:
            raise TTSError(
                "Piper n'est pas installé. Lance `uv sync --extra voice` "
                "puis `venom voice-setup`."
            )
        command = [self.binary, "-m", str(self.model_path), "-f", str(output)]
        if self.cfg.length_scale != 1.0:
            command.extend(["--length-scale", str(self.cfg.length_scale)])
        proc = subprocess.run(
            command,
            input=text,
            text=True,
            capture_output=True,
            timeout=120,
            check=False,
        )
        if proc.returncode != 0 or not output.is_file():
            raise TTSError(f"Piper a échoué : {(proc.stderr or '').strip()[:500]}")

    def preload(self) -> None:
        """Charge la voix Piper une fois, hors du premier tour de parole."""
        self.ensure_model()
        self._load_voice()

    def speak(
        self,
        text: str,
        on_frame: Callable[[float, float], None] | None = None,
    ) -> None:
        text = text.strip()
        if not text:
            return
        self.ensure_model()
        for chunk in split_sentences(text):
            self._speak_chunk(chunk, on_frame)

    def _speak_chunk(
        self,
        text: str,
        on_frame: Callable[[float, float], None] | None = None,
    ) -> None:
        with tempfile.NamedTemporaryFile(
            suffix=".wav", dir=voices_dir(), delete=False
        ) as temporary:
            output = Path(temporary.name)
        try:
            if not self._synthesize_python(text, output):
                self._synthesize_binary(text, output)
            if on_frame is None:
                try:
                    play_wav(output)
                except Exception as exc:
                    raise TTSError(f"Lecture audio impossible : {exc}") from exc
            else:
                self._speak_animated(output, on_frame)
        finally:
            output.unlink(missing_ok=True)

    @staticmethod
    def _speak_animated(
        path: Path,
        on_frame: Callable[[float, float], None],
    ) -> None:
        """Joue le WAV et publie ses niveaux au rythme de la lecture."""
        from venom.voice.features import audio_features

        errors: list[Exception] = []

        def play() -> None:
            try:
                play_wav(path)
            except Exception as exc:  # noqa: BLE001 - renvoyé après la lecture
                errors.append(exc)

        thread = threading.Thread(target=play, daemon=True)
        thread.start()
        try:
            sample_rate, data = read_wav(path)
            frame_size = max(1, int(sample_rate * 0.05))
            deadline = time.monotonic()
            for start in range(0, len(data), frame_size):
                level, tone = audio_features(data[start : start + frame_size], sample_rate)
                on_frame(level, tone)
                deadline += frame_size / sample_rate
                delay = deadline - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
            on_frame(0.0, 0.0)
        finally:
            thread.join(timeout=5)
        if errors:
            raise TTSError(f"Lecture audio impossible : {errors[0]}") from errors[0]


def build_tts(cfg: TTSConfig) -> PiperTTS | None:
    engine = cfg.engine.lower().strip()
    if engine in {"none", "off", ""}:
        return None
    if engine == "piper":
        return PiperTTS(cfg)
    raise TTSError(f"Moteur TTS inconnu : `{cfg.engine}`. Utilise `piper` ou `none`.")
