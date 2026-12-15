"""Sélection du fournisseur LLM."""

from __future__ import annotations

from venom.config import LLMConfig
from venom.llm.base import LLM, LLMError, LLMResponse, Message, ToolCall
from venom.llm.catalog import canonical_provider
from venom.llm.ollama import OllamaLLM
from venom.llm.openai_compat import OpenAICompatLLM

__all__ = [
    "LLM",
    "LLMError",
    "LLMResponse",
    "Message",
    "ToolCall",
    "build_llm",
]


def build_llm(cfg: LLMConfig) -> LLM:
    provider = canonical_provider(cfg.provider)
    if provider == "ollama":
        return OllamaLLM(cfg)
    if provider in {"openai", "custom", "groq", "openrouter"}:
        return OpenAICompatLLM(cfg)
    raise LLMError(
        f"Fournisseur LLM inconnu : `{cfg.provider}`. "
        "Utilise `ollama`, `openrouter`, `groq`, `openai` ou `custom`."
    )
