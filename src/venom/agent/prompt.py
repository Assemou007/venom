"""Prompt système stable + contexte dynamique du tour.

Le prompt système et les schémas d'outils sont volontairement **stables** :
Ollama peut ainsi réutiliser son cache de préfixe entre deux tours, ce qui
divise la latence sur CPU. La date, l'heure et les souvenirs changeants sont
injectés dans le message utilisateur, après le préfixe caché.
"""

from __future__ import annotations

from datetime import datetime
from importlib.resources import files

from venom.config import Config
from venom.memory.store import MemoryStore

DAY_NAMES = [
    "lundi",
    "mardi",
    "mercredi",
    "jeudi",
    "vendredi",
    "samedi",
    "dimanche",
]
MONTH_NAMES = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]


def load_base_prompt(language: str = "fr") -> str:
    path = files("venom").joinpath("prompts", f"venom.{language}.md")
    try:
        return path.read_text(encoding="utf-8")
    except (FileNotFoundError, OSError):
        return (
            "Tu es Venom, un assistant personnel local. Réponds en français, "
            "de façon concise, et utilise les outils disponibles."
        )


def build_system_prompt(cfg: Config) -> str:
    """Partie stable du prompt : identité et règles uniquement."""
    return load_base_prompt(cfg.language).rstrip()


def build_turn_context(cfg: Config, store: MemoryStore) -> str:
    """Contexte variable ajouté au message utilisateur (après le cache)."""
    now = datetime.now().astimezone()
    owner = cfg.owner_name.strip() or "l'utilisateur"
    date_text = (
        f"{DAY_NAMES[now.weekday()]} {now.day} "
        f"{MONTH_NAMES[now.month - 1]} {now.year} à {now.strftime('%H:%M')}"
    )
    lines = [
        f"Contexte : {date_text}, utilisateur : {owner}.",
    ]
    facts = store.all_facts(limit=30)
    if facts:
        memory = "; ".join(f"{fact['key']} = {fact['value']}" for fact in facts)
        lines.append(f"Souvenirs : {memory}.")
    return "\n".join(lines)
