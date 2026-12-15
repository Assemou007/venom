"""Services partagés entre l'interface, le chat et la boucle vocale."""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal

from venom.agent.loop import Agent
from venom.llm.base import ToolCall
from venom.voice.intents import detect_session_intent, session_response


class ConfirmationBroker(QObject):
    """Demande une confirmation à l'interface et bloque le thread appelant."""

    requested = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._event = threading.Event()
        self._answer = False
        self._lock = threading.Lock()

    def ask(self, question: str) -> bool:
        with self._lock:
            self._answer = False
            self._event.clear()
            self.requested.emit(question)
            if not self._event.wait(180):
                return False
            return self._answer

    def resolve(self, value: bool) -> None:
        self._answer = bool(value)
        self._event.set()

    def cancel(self) -> None:
        self._answer = False
        self._event.set()


class LockedAgent:
    """Sérialise les appels au même agent (voix et texte)."""

    def __init__(self, agent: Agent) -> None:
        self._agent = agent
        self._lock = threading.Lock()

    @property
    def store(self):
        return self._agent.store

    def run(self, *args, **kwargs):
        with self._lock:
            return self._agent.run(*args, **kwargs)

    def warmup(self) -> None:
        with self._lock:
            self._agent.warmup()


class ChatService(QObject):
    reply = Signal(str)
    failed = Signal(str)
    thinking = Signal(bool)
    action = Signal(str)
    tool = Signal(str)

    def __init__(
        self,
        agent: LockedAgent,
        confirm: ConfirmationBroker,
        session: str = "desktop",
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.agent = agent
        self.confirm = confirm
        self.session = session
        self._busy = False
        self._busy_lock = threading.Lock()

    def history(self, limit: int = 12) -> list[dict[str, str]]:
        items = self.agent.store.history(self.session, limit=limit)
        cleaned: list[dict[str, str]] = []
        for item in items:
            content = item["content"]
            if item["role"] == "user" and "Demande : " in content:
                content = content.split("Demande : ", 1)[1]
            cleaned.append({"role": item["role"], "content": content})
        return cleaned

    def submit(self, text: str) -> bool:
        text = text.strip()
        if not text:
            return False
        with self._busy_lock:
            if self._busy:
                return False
            self._busy = True
        intent = detect_session_intent(text)
        if intent:
            response = session_response(intent)
            self.reply.emit(response)
            self.action.emit(intent)
            with self._busy_lock:
                self._busy = False
            return True
        threading.Thread(target=self._work, args=(text,), daemon=True).start()
        return True

    def _work(self, text: str) -> None:
        self.thinking.emit(True)

        def on_tool(call: ToolCall) -> None:
            self.tool.emit(call.name)

        try:
            answer = self.agent.run(
                text,
                session=self.session,
                confirm=self.confirm.ask,
                on_tool=on_tool,
            )
        except Exception as exc:  # noqa: BLE001 - affiché dans l'interface
            self.failed.emit(str(exc))
        else:
            self.reply.emit(answer)
        finally:
            self.thinking.emit(False)
            with self._busy_lock:
                self._busy = False
