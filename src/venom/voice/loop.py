"""Boucle vocale : mot de réveil ou push-to-talk, avec événements pour le HUD."""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable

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
from venom.voice.intents import detect_session_intent, session_response
from venom.voice.stt import STTError, WhisperSTT
from venom.voice.tts import PiperTTS, TTSError
from venom.voice.wake import WakeWord

AUDIO_INTERVAL_S = 1.0 / 15.0
SESSION_ACTIONS = {"hide", "quit"}

logger = logging.getLogger(__name__)


class VoiceLoopStopped(Exception):
    """Arrêt demandé depuis l'interface (tray, bouton Quitter)."""


class ListenRequested(Exception):
    """Push-to-talk demandé pendant l'attente du mot de réveil."""


class VoiceLoop:
    def __init__(
        self,
        cfg: Config,
        agent: Agent,
        stt: WhisperSTT,
        tts: PiperTTS | None,
        wake: WakeWord | None = None,
        events: EventBus | object | None = None,
        *,
        confirm_callback: Callable[[str], bool] | None = None,
        action_callback: Callable[[str], None] | None = None,
        terminal: bool = True,
        session: str = "voice",
    ) -> None:
        self.cfg = cfg
        self.agent = agent
        self.stt = stt
        self.tts = tts
        self.wake = wake
        self.events = events
        self.confirm_callback = confirm_callback
        self.action_callback = action_callback
        self.terminal = terminal
        self.session = session
        self._last_audio = 0.0
        self._stop = threading.Event()
        self._listen_request = threading.Event()

    # --------------------------------------------------------------- contrôle

    def stop(self) -> None:
        """Demande l'arrêt ; le flux micro est coupé au prochain bloc audio."""
        self._stop.set()
        self._listen_request.set()

    def request_listen(self) -> None:
        """Déclenche une écoute immédiate (bouton « Parler »)."""
        self._listen_request.set()

    def _check_stop(self) -> None:
        if self._stop.is_set():
            raise VoiceLoopStopped

    # ---------------------------------------------------------------- événements

    def _confirm(self, question: str) -> bool:
        if self.confirm_callback is not None:
            self._check_stop()
            return self.confirm_callback(question)
        print(f"⚠️  Confirmation requise : {question}")
        answer = input("Confirmer ? [o/N] ").strip().lower()
        return answer in {"o", "oui", "y", "yes"}

    def _idle_detail(self) -> str:
        if self.wake is not None:
            return "Dis « Hey Venom »"
        return "Clique sur Parler" if not self.terminal else "Appuie sur Entrée pour parler"

    def _state(self, state: str, detail: str = "") -> None:
        if self.events is None:
            return
        self.events.state(state, detail)
        # Les états sans audio (réflexion, transcription…) ne doivent pas
        # garder le niveau du dernier bloc micro/TTS.
        if state not in {"listening", "speaking"}:
            self.events.audio(0.0, 0.0)

    def _publish_frame(self, level: float, tone: float) -> None:
        if self.events is None:
            return
        now = time.monotonic()
        if now - self._last_audio < AUDIO_INTERVAL_S:
            return
        self._last_audio = now
        self.events.audio(level, tone)

    def _on_frame(self, level: float, tone: float) -> None:
        self._check_stop()
        self._publish_frame(level, tone)

    def _wake_frame(self, level: float, tone: float) -> None:
        self._check_stop()
        if self._listen_request.is_set():
            raise ListenRequested
        self._publish_frame(level, tone)

    def _print_tool(self, call: ToolCall) -> None:
        arguments = json.dumps(call.arguments, ensure_ascii=False)
        print(f"⚙ {call.name} {arguments}")
        self._state("thinking", f"Outil : {call.name}")

    # ------------------------------------------------------------------- boucle

    def _wait_for_listen(self) -> None:
        while not self._stop.is_set():
            if self._listen_request.wait(0.2):
                self._listen_request.clear()
                return
        raise VoiceLoopStopped

    def run(self, once: bool = False) -> None:
        print(f"🎙️  {self.cfg.name} — mode vocal. Ctrl+C pour quitter.")
        self._state("idle", self._idle_detail())
        while not self._stop.is_set():
            try:
                if self.wake is not None:
                    print("En attente du mot de réveil…")
                    try:
                        self.wake.wait(on_frame=self._wake_frame)
                    except ListenRequested:
                        self._listen_request.clear()
                    else:
                        self._state("wake", "Mot de réveil détecté")
                        try:
                            play_chime()
                        except AudioError:
                            pass
                else:
                    self._state("idle", self._idle_detail())
                    if self.terminal:
                        input("Appuie sur Entrée pour parler… ")
                    else:
                        self._wait_for_listen()

                # Une fois réveillé, on reste en conversation : plus besoin de
                # redire « Hey Venom » entre deux réponses. La boucle ne sort
                # que sur « au revoir », « mets-toi en veille » ou « quitte ».
                while not self._stop.is_set():
                    self._check_stop()
                    print("Écoute…")
                    self._state("listening", "Écoute…")
                    audio = record_until_silence(
                        self.cfg.voice, on_frame=self._on_frame
                    )
                    if len(audio) == 0:
                        print("Je n'ai rien entendu.")
                        if once:
                            return
                        self._state("listening", "Je vous écoute")
                        continue
                    intent = self._handle_audio(audio)
                    if once or self._stop.is_set():
                        return
                    if intent in SESSION_ACTIONS:
                        break
                    # Laisse retomber l'écho de la synthèse avant de réécouter.
                    self._stop.wait(0.2)
            except VoiceLoopStopped:
                print("\nÀ bientôt.")
                self._state("idle", "")
                return
            except KeyboardInterrupt:
                print("\nÀ bientôt.")
                self._state("idle", "")
                return
            except (AudioError, STTError, TTSError) as exc:
                print(f"Erreur audio : {exc}")
                self._state("error", str(exc))
                if once:
                    return
                self._stop.wait(2.0)
            except LLMError as exc:
                print(f"Erreur du modèle : {exc}")
                self._state("error", str(exc))
                if once:
                    return
                self._stop.wait(2.0)
            except Exception as exc:  # noqa: BLE001 - la veille ne doit pas mourir
                logger.exception("Erreur inattendue dans la boucle vocale")
                print(f"Erreur inattendue : {exc}")
                self._state("error", str(exc))
                if once:
                    return
                self._stop.wait(2.0)
            if not self._stop.is_set():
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

    def _speak(self, text: str, state_detail: str) -> None:
        if self.tts is None:
            return
        self._state("speaking", state_detail)
        self.tts.speak(text, on_frame=self._on_frame)

    def _handle_audio(self, audio) -> str | None:
        self._state("transcribing", "Transcription…")
        text = self.stt.transcribe(audio)
        if not text:
            print("Je n'ai pas compris.")
            self._state("idle", "Je n'ai pas compris")
            return None
        print(f"Vous : {text}")
        if self.events is not None:
            self.events.transcript(text)

        intent = detect_session_intent(text)
        if intent in SESSION_ACTIONS:
            response = session_response(intent)
            if self.events is not None:
                self.events.answer(response)
            print(f"{self.cfg.name} : {response}")
            try:
                self._speak(response, "Au revoir…")
            except TTSError as exc:
                print(f"Erreur audio : {exc}")
            finally:
                if self.action_callback is not None:
                    self.action_callback(intent)
                if intent == "quit":
                    self.stop()
            self._state("idle", self._idle_detail())
            return intent

        self._state("thinking", "Réflexion…")
        answer = self.agent.run(
            text,
            session=self.session,
            confirm=self._confirm,
            on_tool=self._print_tool,
        )
        print(f"{self.cfg.name} : {answer}")
        if self.events is not None:
            self.events.answer(answer)
        self._speak(answer, "Parle…")
        self._state("idle", self._idle_detail())
        return None
