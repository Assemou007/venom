"""Fournisseur Ollama (local, gratuit, modèles open weights)."""

from __future__ import annotations

import json
from typing import Any

import httpx

from venom.config import LLMConfig
from venom.llm.base import LLMError, LLMResponse, Message, ToolCall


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


class OllamaLLM:
    def __init__(self, cfg: LLMConfig) -> None:
        self.cfg = cfg
        self.base_url = cfg.base_url.rstrip("/")

    def _payload(
        self,
        messages: list[Message],
        tools: list[dict[str, Any]] | None,
        include_think: bool,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.cfg.model,
            "messages": [self._message(m) for m in messages],
            "stream": False,
            "keep_alive": self.cfg.keep_alive,
            "options": {
                "temperature": self.cfg.temperature,
                "num_ctx": self.cfg.num_ctx,
                "num_predict": self.cfg.num_predict,
            },
        }
        if include_think:
            payload["think"] = self.cfg.think
        if tools:
            payload["tools"] = tools
        return payload

    @staticmethod
    def _message(message: Message) -> dict[str, Any]:
        if message.role == "assistant" and message.tool_calls:
            return {
                "role": "assistant",
                "content": message.content,
                "tool_calls": [
                    {
                        "function": {
                            "name": call.name,
                            "arguments": call.arguments,
                        }
                    }
                    for call in message.tool_calls
                ],
            }
        if message.role == "tool":
            payload: dict[str, Any] = {"role": "tool", "content": message.content}
            if message.name:
                payload["tool_name"] = message.name
            return payload
        return {"role": message.role, "content": message.content}

    def chat(
        self,
        messages: list[Message],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        url = f"{self.base_url}/api/chat"
        headers = {"Content-Type": "application/json"}
        try:
            response = httpx.post(
                url,
                json=self._payload(messages, tools, include_think=True),
                headers=headers,
                timeout=httpx.Timeout(self.cfg.timeout_s, connect=5.0),
            )
            # Certains modèles ne connaissent pas le paramètre `think`.
            if response.status_code == 400 and "think" in response.text.lower():
                response = httpx.post(
                    url,
                    json=self._payload(messages, tools, include_think=False),
                    headers=headers,
                    timeout=httpx.Timeout(self.cfg.timeout_s, connect=5.0),
                )
        except httpx.ConnectError as exc:
            raise LLMError(
                f"Impossible de joindre Ollama sur {self.base_url}. "
                "Lance `ollama serve` puis réessaie."
            ) from exc
        except httpx.TimeoutException as exc:
            raise LLMError(
                "Ollama met trop de temps à répondre. Essaie un modèle plus petit "
                "ou augmente `llm.timeout_s`."
            ) from exc

        if response.status_code == 404:
            raise LLMError(
                f"Modèle `{self.cfg.model}` introuvable. "
                f"Lance : ollama pull {self.cfg.model}"
            )
        if response.status_code >= 400:
            detail = response.text.strip()[:500]
            raise LLMError(f"Erreur Ollama ({response.status_code}) : {detail}")

        try:
            data = response.json()
        except ValueError as exc:
            raise LLMError("Réponse Ollama illisible.") from exc

        message = data.get("message") or {}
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

    def list_models(self) -> list[str]:
        try:
            response = httpx.get(f"{self.base_url}/api/tags", timeout=5.0)
            response.raise_for_status()
        except httpx.HTTPError:
            return []
        data = response.json()
        return sorted(model.get("name", "") for model in data.get("models", []) if model.get("name"))
