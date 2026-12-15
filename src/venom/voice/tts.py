"""Synthèse vocale locale avec Piper."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

import httpx

from venom.config import TTSConfig, data_dir
from venom.voice.audio import play_wav, read_wav

VOICE_BASE_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/siwis/medium"
SUPPORTED_VOICES = {"fr_FR-siwis-medium"}


class TTSError(RuntimeError):
    pass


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

    def speak(
        self,
        text: str,
        on_frame: Callable[[float, float], None] | None = None,
    ) -> None:
        text = text.strip()
        if not text:
            return
        if not self.binary:
            raise TTSError(
                "Piper n'est pas installé. Lance `uv sync --extra voice` "
                "puis `venom voice-setup`."
            )
        self.ensure_model()
        with tempfile.NamedTemporaryFile(
            suffix=".wav", dir=voices_dir(), delete=False
        ) as temporary:
            output = Path(temporary.name)
        try:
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
