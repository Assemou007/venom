"""Fournisseur compatible OpenAI : Groq, OpenRouter, vLLM, LM Studio…"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import httpx

from venom import secrets
from venom.config import LLMConfig
from venom.llm.base import LLMError, LLMResponse, Message, ToolCall
from venom.llm.catalog import canonical_provider, preset_for

logger = logging.getLogger(__name__)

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
        self.provider = canonical_provider(cfg.provider)
        self.base_url = cfg.base_url.rstrip("/")
        self.api_key_env = cfg.api_key_env
        self.requires_key = True
        self._tools_unsupported = False

        preset = preset_for(self.provider)
        if preset:
            if not self.base_url or (
                self.base_url in LOCAL_PLACEHOLDERS and preset.base_url
            ):
                self.base_url = preset.base_url
            if cfg.api_key_env == "VENOM_LLM_API_KEY" and preset.api_key_env:
                self.api_key_env = preset.api_key_env
            self.requires_key = preset.requires_key
        if not self.base_url:
            raise LLMError(
                "URL du fournisseur LLM manquante. Renseigne `llm.base_url` "
                "ou lance `venom setup`."
            )

    def _api_key(self) -> str:
        key = os.environ.get(self.api_key_env, "").strip() if self.api_key_env else ""
        if not key:
            key = secrets.get_api_key(self.provider) or ""
        if not key and self.requires_key:
            hint = f"`{self.api_key_env}`" if self.api_key_env else "la clé API"
            raise LLMError(
                f"Clé API manquante : renseigne {hint} dans le trousseau "
                "système (via `venom setup`) ou exporte-la dans "
                "l'environnement."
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

    def _post(self, payload: dict[str, Any], headers: dict[str, str]) -> httpx.Response:
        try:
            return httpx.post(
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

    def chat(
        self,
        messages: list[Message],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        if self._tools_unsupported:
            tools = None
        payload: dict[str, Any] = {
            "model": self.cfg.model,
            "messages": [self._message(m) for m in messages],
            "temperature": self.cfg.temperature,
            "max_tokens": self.cfg.num_predict,
        }
        if tools:
            payload["tools"] = tools

        headers = {"Content-Type": "application/json"}
        api_key = self._api_key()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        response = self._post(payload, headers)
        if tools and response.status_code == 400:
            error_text = response.text.lower()
            if "not supported" in error_text and (
                "tool" in error_text or "function" in error_text
            ):
                logger.warning(
                    "Le modèle %s ne gère pas le tool calling ; réponse sans outils.",
                    self.cfg.model,
                )
                self._tools_unsupported = True
                payload.pop("tools", None)
                response = self._post(payload, headers)

        if response.status_code == 401:
            raise LLMError(
                "Clé API refusée (401). Vérifie la clé dans les réglages "
                "ou relance `venom setup`."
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
