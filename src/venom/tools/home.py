"""Outils Home Assistant (API REST locale)."""

from __future__ import annotations

import json
import os
from typing import Any

import httpx

from venom.config import HomeAssistantConfig
from venom.tools.base import Tool


def build_home_tools(cfg: HomeAssistantConfig) -> list[Tool]:
    base = cfg.base_url.rstrip("/")
    if not base:
        return []

    def _headers() -> dict[str, str]:
        token = os.environ.get(cfg.token_env, "").strip()
        if not token:
            raise RuntimeError(
                f"Token Home Assistant manquant : exporte `{cfg.token_env}`."
            )
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    def _request(method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        response = httpx.request(
            method,
            f"{base}{path}",
            headers=_headers(),
            json=payload,
            timeout=httpx.Timeout(15.0, connect=5.0),
        )
        if response.status_code == 401:
            raise RuntimeError("Token Home Assistant refusé (401).")
        response.raise_for_status()
        if not response.content:
            return {}
        return response.json()

    def ha_get_state(entity_id: str) -> str:
        data = _request("GET", f"/api/states/{entity_id}")
        attributes = data.get("attributes") or {}
        name = attributes.get("friendly_name", entity_id)
        unit = attributes.get("unit_of_measurement", "")
        state = data.get("state", "inconnu")
        return f"{name} : {state}{(' ' + unit) if unit else ''}"

    def ha_call_service(
        domain: str,
        service: str,
        entity_id: str = "",
        data: dict[str, Any] | str | None = None,
    ) -> str:
        if isinstance(data, str):
            data = json.loads(data) if data.strip() else {}
        payload: dict[str, Any] = dict(data or {})
        if entity_id:
            payload["entity_id"] = entity_id
        result = _request("POST", f"/api/services/{domain}/{service}", payload)
        if isinstance(result, list):
            return f"Service {domain}.{service} appelé sur {len(result)} entité(s)."
        return f"Service {domain}.{service} appelé."

    return [
        Tool(
            name="ha_get_state",
            description="Lit l'état d'une entité Home Assistant (capteur, lumière, thermostat…).",
            parameters={
                "type": "object",
                "properties": {
                    "entity_id": {
                        "type": "string",
                        "description": "Ex. light.salon ou sensor.temperature.",
                    }
                },
                "required": ["entity_id"],
            },
            func=ha_get_state,
        ),
        Tool(
            name="ha_call_service",
            description=(
                "Appelle un service Home Assistant : allumer/éteindre une lumière, "
                "régler un thermostat, etc. À utiliser uniquement sur demande explicite."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "domain": {"type": "string", "description": "Ex. light, switch, climate."},
                    "service": {"type": "string", "description": "Ex. turn_on, turn_off."},
                    "entity_id": {"type": "string", "description": "Entité ciblée."},
                    "data": {
                        "type": "object",
                        "description": "Paramètres additionnels du service.",
                        "additionalProperties": True,
                    },
                },
                "required": ["domain", "service"],
            },
            func=ha_call_service,
        ),
    ]
