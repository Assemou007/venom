"""Boucle vocale push-to-talk (ou wake word si un modèle est configuré)."""

from __future__ import annotations

from venom.agent.loop import Agent
from venom.config import Config
from venom.llm.base import LLMError
from venom.voice.audio import AudioError, read_wav, record_until_silence
from venom.voice.stt import STTError, WhisperSTT
from venom.voice.tts import PiperTTS, TTSError
from venom.voice.wake import WakeWord


class VoiceLoop:
    def __init__(
        self,
        cfg: Config,
        agent: Agent,
        stt: WhisperSTT,
        tts: PiperTTS | None,
        wake: WakeWord | None = None,
    ) -> None:
        self.cfg = cfg
        self.agent = agent
        self.stt = stt
        self.tts = tts
        self.wake = wake

    def _confirm(self, question: str) -> bool:
        print(f"⚠️  Confirmation requise : {question}")
        answer = input("Confirmer ? [o/N] ").strip().lower()
        return answer in {"o", "oui", "y", "yes"}

    def run(self, once: bool = False) -> None:
        print(f"🎙️  {self.cfg.name} — mode vocal. Ctrl+C pour quitter.")
        while True:
            try:
                if self.wake is not None:
                    print("En attente du mot de réveil…")
                    self.wake.wait()
                else:
                    input("Appuie sur Entrée pour parler… ")
                print("Écoute…")
                audio = record_until_silence(self.cfg.voice)
                if len(audio) == 0:
                    print("Je n'ai rien entendu.")
                    if once:
                        return
                    continue
                self._handle_audio(audio)
                if once:
                    return
            except KeyboardInterrupt:
                print("\nÀ bientôt.")
                return
            except (AudioError, STTError, TTSError) as exc:
                print(f"Erreur audio : {exc}")
                return
            except LLMError as exc:
                print(f"Erreur du modèle : {exc}")
                if once:
                    return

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
        text = self.stt.transcribe(audio)
        if not text:
            print("Je n'ai pas compris.")
            return
        print(f"Vous : {text}")
        answer = self.agent.run(
            text,
            session="voice",
            confirm=self._confirm,
        )
        print(f"{self.cfg.name} : {answer}")
        if self.tts is not None:
            self.tts.speak(answer)
