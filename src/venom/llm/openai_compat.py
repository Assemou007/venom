"""Fournisseur compatible OpenAI : Groq, OpenRouter, vLLM, LM Studio…"""

from __future__ import annotations

import json
import os
from typing import Any

import httpx

from venom.config import LLMConfig
from venom.llm.base import LLMError, LLMResponse, Message, ToolCall

PROVIDER_DEFAULTS = {
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
}
LOCAL_PLACEHOLDERS = {
    "",
    "http://127.0.0.1:11434",
    "http://localhost:11434",
}


def _arguments(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return {"_raw": raw}
        return parsed if isinstance(parsed, dict) else {"_raw": parsed}
    return {}


class OpenAICompatLLM:
    def __init__(self, cfg: LLMConfig) -> None:
        self.cfg = cfg
        self.base_url = cfg.base_url.rstrip("/")
        self.api_key_env = cfg.api_key_env

        defaults = PROVIDER_DEFAULTS.get(cfg.provider)
        if defaults:
            default_url, default_key_env = defaults
            if cfg.base_url in LOCAL_PLACEHOLDERS:
                self.base_url = default_url
            if cfg.api_key_env == "VENOM_LLM_API_KEY":
                self.api_key_env = default_key_env

    def _api_key(self) -> str:
        key = os.environ.get(self.api_key_env, "").strip()
        if not key:
            raise LLMError(
                f"Clé API manquante : exporte `{self.api_key_env}` "
                "ou renseigne `llm.api_key_env` dans la configuration."
            )
        return key

    @staticmethod
    def _message(message: Message) -> dict[str, Any]:
        if message.role == "assistant" and message.tool_calls:
            return {
                "role": "assistant",
                "content": message.content or None,
                "tool_calls": [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.name,
                            "arguments": json.dumps(call.arguments, ensure_ascii=False),
                        },
                    }
                    for call in message.tool_calls
                ],
            }
        if message.role == "tool":
            return {
                "role": "tool",
                "tool_call_id": message.tool_call_id or "",
                "content": message.content,
            }
        return {"role": message.role, "content": message.content}

    def chat(
        self,
        messages: list[Message],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self.cfg.model,
            "messages": [self._message(m) for m in messages],
            "temperature": self.cfg.temperature,
            "max_tokens": self.cfg.num_predict,
        }
        if tools:
            payload["tools"] = tools

        headers = {
            "Authorization": f"Bearer {self._api_key()}",
            "Content-Type": "application/json",
        }
        try:
            response = httpx.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=headers,
                timeout=httpx.Timeout(self.cfg.timeout_s, connect=10.0),
            )
        except httpx.ConnectError as exc:
            raise LLMError(
                f"Impossible de joindre le fournisseur LLM sur {self.base_url}."
            ) from exc
        except httpx.TimeoutException as exc:
            raise LLMError("Le fournisseur LLM met trop de temps à répondre.") from exc

        if response.status_code == 401:
            raise LLMError(
                f"Clé API refusée (401). Vérifie `{self.api_key_env}`."
            )
        if response.status_code == 429:
            raise LLMError(
                "Quota ou limite de débit atteint (429). "
                "Attends un peu ou change de fournisseur/modèle."
            )
        if response.status_code == 404:
            raise LLMError(
                f"Modèle `{self.cfg.model}` introuvable chez `{self.base_url}`."
            )
        if response.status_code >= 400:
            raise LLMError(f"Erreur LLM ({response.status_code}) : {response.text[:500]}")

        try:
            data = response.json()
        except ValueError as exc:
            raise LLMError("Réponse LLM illisible.") from exc

        choices = data.get("choices") or []
        if not choices:
            raise LLMError("Le fournisseur n'a renvoyé aucune réponse.")
        message = choices[0].get("message") or {}
        calls: list[ToolCall] = []
        for index, raw_call in enumerate(message.get("tool_calls") or []):
            function = raw_call.get("function") or {}
            calls.append(
                ToolCall(
                    id=raw_call.get("id") or f"call_{index}",
                    name=function.get("name", ""),
                    arguments=_arguments(function.get("arguments")),
                )
            )
        return LLMResponse(content=(message.get("content") or "").strip(), tool_calls=calls)
