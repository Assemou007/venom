"""Entrée/sortie audio : sounddevice si disponible, sinon ALSA (arecord/aplay)."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import wave
from collections import deque
from collections.abc import Callable
from pathlib import Path

try:
    import numpy as np
except ImportError:  # pragma: no cover - dépend de l'extra `voice`
    np = None  # type: ignore[assignment]

from venom.config import VoiceConfig


class AudioError(RuntimeError):
    pass


def _require_numpy() -> None:
    if np is None:
        raise AudioError(
            "numpy est manquant. Installe les dépendances voix : "
            "`uv sync --extra voice`."
        )


def _sounddevice():
    try:
        import sounddevice as sd

        sd.query_devices(kind="input")
        return sd
    except Exception:
        return None


def audio_backend() -> str:
    if _sounddevice() is not None:
        return "sounddevice"
    if shutil.which("arecord"):
        return "arecord"
    return "none"


def input_devices() -> str:
    if shutil.which("arecord"):
        proc = subprocess.run(
            ["arecord", "-l"], capture_output=True, text=True, timeout=5, check=False
        )
        return (proc.stdout or proc.stderr).strip()
    return "arecord n'est pas disponible."


class MicStream:
    """Flux mono float32 [-1, 1], par blocs de `block_ms` millisecondes."""

    def __init__(self, sample_rate: int = 16000, block_ms: int = 30) -> None:
        _require_numpy()
        self.sample_rate = sample_rate
        self.block_size = max(1, int(sample_rate * block_ms / 1000))
        self._stream = None
        self._proc = None
        self._sd = _sounddevice()

        if self._sd is not None:
            try:
                self._stream = self._sd.InputStream(
                    samplerate=sample_rate,
                    channels=1,
                    dtype="float32",
                    blocksize=self.block_size,
                )
                self._stream.start()
            except Exception:
                self._stream = None

        if self._stream is None:
            if not shutil.which("arecord"):
                raise AudioError(
                    "Aucun backend audio. Installe `sounddevice` + PortAudio, "
                    "ou le paquet `alsa-utils` (arecord)."
                )
            self._proc = subprocess.Popen(
                [
                    "arecord",
                    "-q",
                    "-t",
                    "raw",
                    "-f",
                    "S16_LE",
                    "-r",
                    str(sample_rate),
                    "-c",
                    "1",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                bufsize=0,
            )

    def read(self) -> np.ndarray:
        if self._stream is not None:
            data, _overflowed = self._stream.read(self.block_size)
            return data[:, 0].astype("float32", copy=True)

        assert self._proc is not None and self._proc.stdout is not None
        raw = self._proc.stdout.read(self.block_size * 2)
        if not raw or len(raw) < self.block_size * 2:
            return np.zeros(self.block_size, dtype=np.float32)
        return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0

    def close(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        if self._proc is not None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=2)
            except Exception:
                self._proc.kill()
            self._proc = None

    def __enter__(self) -> MicStream:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()


def _rms(frame: np.ndarray) -> float:
    if frame.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(frame))))


def record_until_silence(
    cfg: VoiceConfig,
    on_frame: Callable[[float, float], None] | None = None,
) -> np.ndarray:
    """Écoute jusqu'à détecter une phrase, puis s'arrête après un silence."""
    _require_numpy()
    from venom.voice.features import audio_features

    block_s = cfg.block_ms / 1000
    stream = MicStream(cfg.sample_rate, cfg.block_ms)
    frames: list[np.ndarray] = []
    try:
        calibration: list[np.ndarray] = []
        for _ in range(max(1, int(0.4 / block_s))):
            frame = stream.read()
            calibration.append(frame)
            if on_frame:
                on_frame(*audio_features(frame, cfg.sample_rate))
        ambient = float(np.median([_rms(frame) for frame in calibration]))
        threshold = max(0.008, ambient * 2.5)
        pre = deque(calibration, maxlen=max(1, int(0.3 / block_s)))

        started = False
        silence = 0.0
        elapsed = 0.0
        while elapsed < cfg.max_record_s:
            frame = stream.read()
            elapsed += block_s
            level = _rms(frame)
            if on_frame:
                on_frame(*audio_features(frame, cfg.sample_rate))
            if not started:
                pre.append(frame)
                if level > threshold:
                    started = True
                    frames.extend(pre)
                    pre.clear()
                    silence = 0.0
                elif elapsed >= cfg.start_timeout_s:
                    break
            else:
                frames.append(frame)
                if level < threshold * 0.75:
                    silence += block_s
                    if silence * 1000 >= cfg.silence_ms:
                        break
                else:
                    silence = 0.0
    finally:
        stream.close()

    if not frames:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(frames)


def read_wav(path: str | Path) -> tuple[int, np.ndarray]:
    _require_numpy()
    with wave.open(str(path), "rb") as wav:
        if wav.getsampwidth() != 2:
            raise AudioError("Seuls les WAV 16 bits sont lus.")
        sample_rate = wav.getframerate()
        channels = wav.getnchannels()
        raw = wav.readframes(wav.getnframes())
    data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1)
    return sample_rate, data


def play_wav(path: str | Path) -> None:
    """Joue un WAV avec aplay, ffplay ou sounddevice."""
    path = Path(path)
    if shutil.which("aplay"):
        proc = subprocess.run(
            ["aplay", "-q", str(path)],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if proc.returncode == 0:
            return
    if shutil.which("ffplay"):
        proc = subprocess.run(
            ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", str(path)],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if proc.returncode == 0:
            return
    sd = _sounddevice()
    if sd is not None:
        sample_rate, data = read_wav(path)
        sd.play(data, sample_rate)
        sd.wait()
        return
    raise AudioError("Aucun lecteur audio disponible (aplay, ffplay ou sounddevice).")


def play_chime(sample_rate: int = 16000) -> None:
    """Petit carillon d'activation, façon interface de science-fiction."""
    _require_numpy()
    duration = 0.5
    t = np.arange(int(sample_rate * duration), dtype=np.float32) / sample_rate
    envelope = np.exp(-4.0 * t / duration) * np.minimum(1.0, t / 0.012)
    signal = (
        0.18 * np.sin(2 * np.pi * 740 * t)
        + 0.10 * np.sin(2 * np.pi * 1108 * t)
        + 0.05 * np.sin(2 * np.pi * 1480 * t)
    ) * envelope
    pcm = (np.clip(signal, -1.0, 1.0) * 32767).astype("<i2")

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temporary:
        path = Path(temporary.name)
    try:
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(sample_rate)
            wav.writeframes(pcm.tobytes())
        play_wav(path)
    finally:
        path.unlink(missing_ok=True)


def record_seconds(seconds: float, sample_rate: int = 16000) -> np.ndarray:
    """Enregistre un durée fixe (utile pour les tests de micro)."""
    _require_numpy()
    block_ms = 30
    stream = MicStream(sample_rate, block_ms)
    frames = []
    try:
        for _ in range(max(1, int(seconds * 1000 / block_ms))):
            frames.append(stream.read())
    finally:
        stream.close()
    return np.concatenate(frames) if frames else np.zeros(0, dtype=np.float32)
