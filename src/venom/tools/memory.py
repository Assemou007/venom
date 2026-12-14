"""Outils de mémoire durable."""

from __future__ import annotations

from venom.memory.store import MemoryStore
from venom.tools.base import Tool


def build_memory_tools(store: MemoryStore) -> list[Tool]:
    def remember(key: str, value: str) -> str:
        store.set_fact(key, value)
        return f"Mémorisé : {key} = {value}"

    def recall(query: str = "") -> str:
        facts = store.search_facts(query, limit=20) if query else store.all_facts(limit=50)
        if not facts:
            return "Aucun souvenir trouvé."
        return "\n".join(f"- {fact['key']} : {fact['value']}" for fact in facts)

    def forget(key: str) -> str:
        return "Souvenir supprimé." if store.delete_fact(key) else "Souvenir introuvable."

    return [
        Tool(
            name="remember",
            description="Mémorise un fait durable sur l'utilisateur (préférence, routine, info utile).",
            parameters={
                "type": "object",
                "properties": {
                    "key": {"type": "string", "description": "Clé courte et stable."},
                    "value": {"type": "string", "description": "Valeur à retenir."},
                },
                "required": ["key", "value"],
            },
            func=remember,
        ),
        Tool(
            name="recall",
            description="Retrouve des souvenirs par mot-clé (ou liste tout si la requête est vide).",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Mot-clé de recherche."}
                },
            },
            func=recall,
        ),
        Tool(
            name="forget",
            description="Supprime un souvenir par sa clé.",
            parameters={
                "type": "object",
                "properties": {
                    "key": {"type": "string", "description": "Clé du souvenir à supprimer."}
                },
                "required": ["key"],
            },
            func=forget,
        ),
    ]
