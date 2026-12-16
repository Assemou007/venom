"""Thread vocal Qt : réveil, écoute, agent et TTS, avec signaux vers l'UI."""

from __future__ import annotations

import logging
import threading

from PySide6.QtCore import QObject, QThread, Signal

from venom.config import Config
from venom.desktop.services import LockedAgent

logger = logging.getLogger(__name__)


class VoiceSignals(QObject):
    """Implémente l'interface des événements attendue par VoiceLoop."""

    state_changed = Signal(str, str)
    audio_frame = Signal(float, float)
    transcript_ready = Signal(str)
    answer_ready = Signal(str)
    action_requested = Signal(str)
    failed = Signal(str)
    notice = Signal(str)
    confirm_requested = Signal(str)

    def state(self, state: str, detail: str = "") -> None:
        self.state_changed.emit(state, detail)

    def audio(self, level: float, tone: float) -> None:
        self.audio_frame.emit(level, tone)

    def transcript(self, text: str) -> None:
        self.transcript_ready.emit(text)

    def answer(self, text: str) -> None:
        self.answer_ready.emit(text)


class VoiceWorker(QThread):
    def __init__(self, cfg: Config, agent: LockedAgent, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.agent = agent
        self.signals = VoiceSignals(self)
        self._loop = None
        self._stop = threading.Event()
        self._confirm_event = threading.Event()
        self._confirm_answer = False

    def run(self) -> None:  # noqa: D401 - API QThread
        self.signals.state_changed.emit("idle", "Chargement de la voix…")
        try:
            from venom.voice.audio import audio_backend
            from venom.voice.loop import VoiceLoop
            from venom.voice.stt import WhisperSTT
            from venom.voice.tts import TTSError, build_tts
            from venom.voice.wake import WakeError, build_wake_word
        except ImportError as exc:
            self.signals.failed.emit(
                f"Dépendances voix manquantes : {exc}. Installe l'extra desktop complet."
            )
            return

        if audio_backend() == "none":
            self.signals.failed.emit(
                "Aucun micro détecté (arecord ou sounddevice). Branche un micro puis relance Venom."
            )
            self.signals.state_changed.emit("error", "Micro indisponible")
            return

        wake = None
        if self.cfg.voice.wake_engine.strip().lower() not in {"", "off", "none", "disabled"}:
            try:
                wake = build_wake_word(self.cfg.voice)
            except WakeError as exc:
                self.signals.notice.emit(
                    f"Mot de réveil indisponible : {exc} — utilise le bouton Parler."
                )
        if wake is None:
            self.signals.notice.emit(
                "Mot de réveil inactif : clique sur « Parler » pour donner la parole à Venom."
            )

        try:
            tts = build_tts(self.cfg.tts)
        except TTSError as exc:
            self.signals.notice.emit(f"Synthèse vocale désactivée : {exc}")
            tts = None

        stt = WhisperSTT(self.cfg.stt)
        threading.Thread(
            target=stt.preload,
            name="venom-stt-preload",
            daemon=True,
        ).start()
        if tts is not None:
            threading.Thread(
                target=self._preload_tts,
                args=(tts,),
                name="venom-tts-preload",
                daemon=True,
            ).start()
        loop = VoiceLoop(
            self.cfg,
            self.agent,
            stt,
            tts,
            wake,
            events=self.signals,
            confirm_callback=self._confirm,
            action_callback=self.signals.action_requested.emit,
            terminal=False,
            session="desktop",
        )
        self._loop = loop
        try:
            loop.run()
        except Exception as exc:  # noqa: BLE001 - remonté à l'interface
            logger.exception("Erreur de la boucle vocale")
            self.signals.failed.emit(f"Erreur de la boucle vocale : {exc}")
            self.signals.state_changed.emit("error", str(exc))
        finally:
            self._loop = None

    @staticmethod
    def _preload_tts(tts) -> None:
        try:
            tts.preload()
        except Exception as exc:  # noqa: BLE001 - la voix reste optionnelle
            logger.warning("Préchargement de Piper impossible : %s", exc)

    # ------------------------------------------------------------- confirmation

    def _confirm(self, question: str) -> bool:
        if self._stop.is_set():
            return False
        self._confirm_answer = False
        self._confirm_event.clear()
        self.signals.confirm_requested.emit(question)
        if not self._confirm_event.wait(180):
            return False
        return self._confirm_answer

    def resolve_confirmation(self, value: bool) -> None:
        self._confirm_answer = bool(value)
        self._confirm_event.set()

    # --------------------------------------------------------------- commandes

    def listen_now(self) -> None:
        if self._loop is not None:
            self._loop.request_listen()

    def shutdown(self) -> None:
        self._stop.set()
        self._confirm_event.set()
        if self._loop is not None:
            self._loop.stop()
        if not self.wait(4000):
            # Dernier recours à la fermeture : une lib native peut bloquer.
            self.terminate()
            self.wait(1000)
