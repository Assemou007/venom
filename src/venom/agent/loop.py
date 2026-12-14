"""Boucle agent : LLM → outils → réponse, avec mémoire de session."""

from __future__ import annotations

from collections.abc import Callable

from venom.agent.prompt import build_system_prompt, build_turn_context
from venom.config import Config
from venom.llm.base import LLM, Message, ToolCall
from venom.memory.store import MemoryStore
from venom.tools.base import ToolRegistry

# Échange fixe placé au début de chaque prompt. Il sert de préfixe stable à
# Ollama : après le premier appel, le cache couvre système + outils + primer,
# et chaque nouvelle question ne coûte que quelques tokens à évaluer.
PRIMER_USER = "Initialisation. Réponds uniquement par OK."
PRIMER_ASSISTANT = "OK."


class Agent:
    def __init__(
        self,
        cfg: Config,
        llm: LLM,
        tools: ToolRegistry,
        store: MemoryStore,
    ) -> None:
        self.cfg = cfg
        self.llm = llm
        self.tools = tools
        self.store = store

    def run(
        self,
        user_text: str,
        session: str = "default",
        confirm: Callable[[str], bool] | None = None,
        on_tool: Callable[[ToolCall], None] | None = None,
    ) -> str:
        user_text = user_text.strip()
        if not user_text:
            return "Je n'ai rien entendu."

        context = build_turn_context(self.cfg, self.store)
        rendered_user = f"{context}\n\nDemande : {user_text}"
        self.store.add_message(session, "user", rendered_user)
        messages = [
            Message("system", build_system_prompt(self.cfg)),
            Message("user", PRIMER_USER),
            Message("assistant", PRIMER_ASSISTANT),
        ]
        for item in self.store.history(session, limit=self.cfg.memory.history_limit):
            messages.append(Message(item["role"], item["content"]))

        for _ in range(max(1, self.cfg.llm.max_tool_rounds)):
            response = self.llm.chat(messages, self.tools.schemas())

            if not response.tool_calls:
                answer = response.content.strip() or "Je n'ai pas de réponse."
                self.store.add_message(session, "assistant", answer)
                return answer

            messages.append(
                Message(
                    "assistant",
                    response.content,
                    tool_calls=response.tool_calls,
                )
            )
            for call in response.tool_calls:
                if on_tool:
                    on_tool(call)
                result = self.tools.execute(call.name, call.arguments, confirm=confirm)
                limit = max(200, self.cfg.llm.max_tool_result_chars)
                if len(result) > limit:
                    result = result[:limit] + "\n… [résultat tronqué]"
                messages.append(
                    Message(
                        "tool",
                        result,
                        tool_call_id=call.id,
                        name=call.name,
                    )
                )

        answer = (
            "Je n'ai pas réussi à terminer cette tâche en un nombre raisonnable "
            "d'étapes. Reformule ou découpe la demande."
        )
        self.store.add_message(session, "assistant", answer)
        return answer

    def reset(self, session: str = "default") -> None:
        self.store.clear_session(session)

    def warmup(self) -> None:
        """Préchauffe le modèle et le cache de prompt avec les vrais outils."""
        messages = [
            Message("system", build_system_prompt(self.cfg)),
            Message("user", PRIMER_USER),
        ]
        self.llm.chat(messages, self.tools.schemas())
