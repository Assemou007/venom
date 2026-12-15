"""Boucle vocale : mot de réveil ou push-to-talk, avec événements pour le HUD."""

from __future__ import annotations

import json
import time

from venom.agent.loop import Agent
from venom.config import Config
from venom.events import EventBus
from venom.llm.base import LLMError, ToolCall
from venom.voice.audio import (
    AudioError,
    play_chime,
    read_wav,
    record_until_silence,
)
from venom.voice.stt import STTError, WhisperSTT
from venom.voice.tts import PiperTTS, TTSError
from venom.voice.wake import WakeWord

AUDIO_INTERVAL_S = 1.0 / 15.0


class VoiceLoop:
    def __init__(
        self,
        cfg: Config,
        agent: Agent,
        stt: WhisperSTT,
        tts: PiperTTS | None,
        wake: WakeWord | None = None,
        events: EventBus | None = None,
    ) -> None:
        self.cfg = cfg
        self.agent = agent
        self.stt = stt
        self.tts = tts
        self.wake = wake
        self.events = events
        self._last_audio = 0.0

    def _confirm(self, question: str) -> bool:
        print(f"⚠️  Confirmation requise : {question}")
        answer = input("Confirmer ? [o/N] ").strip().lower()
        return answer in {"o", "oui", "y", "yes"}

    def _idle_detail(self) -> str:
        if self.wake is not None:
            return "Dis « Hey Venom »"
        return "Appuie sur Entrée pour parler"

    def _state(self, state: str, detail: str = "") -> None:
        if self.events is None:
            return
        self.events.state(state, detail)
        # Les états sans audio (réflexion, transcription…) ne doivent pas
        # garder le niveau du dernier bloc micro/TTS.
        if state not in {"listening", "speaking"}:
            self.events.audio(0.0, 0.0)

    def _on_frame(self, level: float, tone: float) -> None:
        if self.events is None:
            return
        now = time.monotonic()
        if now - self._last_audio < AUDIO_INTERVAL_S:
            return
        self._last_audio = now
        self.events.audio(level, tone)

    def _print_tool(self, call: ToolCall) -> None:
        arguments = json.dumps(call.arguments, ensure_ascii=False)
        print(f"⚙ {call.name} {arguments}")
        self._state("thinking", f"Outil : {call.name}")

    def run(self, once: bool = False) -> None:
        print(f"🎙️  {self.cfg.name} — mode vocal. Ctrl+C pour quitter.")
        self._state("idle", self._idle_detail())
        while True:
            try:
                if self.wake is not None:
                    print("En attente du mot de réveil…")
                    self.wake.wait(on_frame=self._on_frame)
                    self._state("wake", "Mot de réveil détecté")
                    try:
                        play_chime()
                    except AudioError:
                        pass
                else:
                    self._state("idle", self._idle_detail())
                    input("Appuie sur Entrée pour parler… ")
                print("Écoute…")
                self._state("listening", "Écoute…")
                audio = record_until_silence(self.cfg.voice, on_frame=self._on_frame)
                if len(audio) == 0:
                    print("Je n'ai rien entendu.")
                    self._state("idle", "Je n'ai rien entendu")
                    if once:
                        return
                    continue
                self._handle_audio(audio)
                if once:
                    return
            except KeyboardInterrupt:
                print("\nÀ bientôt.")
                self._state("idle", "")
                return
            except (AudioError, STTError, TTSError) as exc:
                print(f"Erreur audio : {exc}")
                self._state("error", str(exc))
                return
            except LLMError as exc:
                print(f"Erreur du modèle : {exc}")
                self._state("error", str(exc))
                if once:
                    return
            self._state("idle", self._idle_detail())

    def run_file(self, path: str) -> None:
        """Teste le pipeline vocal complet sur un WAV, sans micro."""
        import numpy as np

        sample_rate, audio = read_wav(path)
        if sample_rate != self.cfg.voice.sample_rate:
            target = int(len(audio) * self.cfg.voice.sample_rate / sample_rate)
            audio = np.interp(
                np.linspace(0, len(audio), target, endpoint=False),
                np.arange(len(audio)),
                audio,
            ).astype(np.float32)
        print(f"Fichier : {path}")
        self._handle_audio(audio)

    def _handle_audio(self, audio) -> None:
        self._state("transcribing", "Transcription…")
        text = self.stt.transcribe(audio)
        if not text:
            print("Je n'ai pas compris.")
            self._state("idle", "Je n'ai pas compris")
            return
        print(f"Vous : {text}")
        if self.events is not None:
            self.events.transcript(text)

        self._state("thinking", "Réflexion…")
        answer = self.agent.run(
            text,
            session="voice",
            confirm=self._confirm,
            on_tool=self._print_tool,
        )
        print(f"{self.cfg.name} : {answer}")
        if self.events is not None:
            self.events.answer(answer)

        if self.tts is not None:
            self._state("speaking", "Parle…")
            self.tts.speak(answer, on_frame=self._on_frame)
        self._state("idle", self._idle_detail())
