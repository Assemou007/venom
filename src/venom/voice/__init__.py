"""Pipeline vocal de Venom."""

from venom.voice.audio import audio_backend, play_wav, record_until_silence
from venom.voice.loop import VoiceLoop
from venom.voice.stt import WhisperSTT
from venom.voice.tts import PiperTTS, build_tts, download_voice
from venom.voice.wake import WakeWord

__all__ = [
    "PiperTTS",
    "VoiceLoop",
    "WakeWord",
    "WhisperSTT",
    "audio_backend",
    "build_tts",
    "download_voice",
    "play_wav",
    "record_until_silence",
]
