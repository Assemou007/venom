"""Registre d'outils exposés au LLM."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    func: Callable[..., Any]
    requires_confirmation: bool = False

    def schema(self) -> dict[str, Any]:
        # Les descriptions de paramètres sont utiles à l'humain mais coûteuses
        # en tokens sur CPU. Les noms (`path`, `query`, `url`…) suffisent au modèle.
        parameters = json.loads(json.dumps(self.parameters))
        for spec in parameters.get("properties", {}).values():
            if isinstance(spec, dict):
                spec.pop("description", None)
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": parameters,
            },
        }


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", tool.name):
            raise ValueError(f"Nom d'outil invalide : {tool.name}")
        if tool.name in self._tools:
            raise ValueError(f"Outil déjà enregistré : {tool.name}")
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return sorted(self._tools)

    def schemas(self) -> list[dict[str, Any]]:
        return [tool.schema() for tool in self._tools.values()]

    def describe(self) -> list[dict[str, str]]:
        return [
            {"name": tool.name, "description": tool.description}
            for tool in self._tools.values()
        ]

    def execute(
        self,
        name: str,
        arguments: dict[str, Any] | None,
        confirm: Callable[[str], bool] | None = None,
    ) -> str:
        tool = self._tools.get(name)
        if tool is None:
            return (
                f"Outil inconnu : `{name}`. "
                f"Outils disponibles : {', '.join(self.names())}."
            )
        args = arguments or {}
        if not isinstance(args, dict):
            return "Arguments invalides : un objet JSON est attendu."

        if tool.requires_confirmation:
            preview = json.dumps(args, ensure_ascii=False)
            question = f"{tool.name} {preview}"
            if confirm is None or not confirm(question):
                return "Action annulée : l'utilisateur n'a pas confirmé."

        try:
            result = tool.func(**args)
        except TypeError as exc:
            return f"Arguments invalides pour `{name}` : {exc}"
        except Exception as exc:  # noqa: BLE001 - on renvoie l'erreur au modèle
            return f"Erreur de l'outil `{name}` : {exc}"
        return "OK" if result is None else str(result)
