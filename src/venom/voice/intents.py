"""Intentions de session : « au revoir » masque la fenêtre, « quitte » arrête tout.

La détection est volontairement stricte : une phrase complète doit correspondre.
« Comment quitter Venom ? » ne doit pas éteindre l'assistant.
"""

from __future__ import annotations

import re
import unicodedata

HIDE_PHRASES = frozenset(
    {
        "au revoir",
        "au revoir venom",
        "bonne nuit",
        "bonne nuit venom",
        "tu peux partir",
        "tu peux te retirer",
        "tu peux y aller",
        "retire toi",
        "cache toi",
        "ferme la fenetre",
        "ferme le hud",
        "a plus",
        "a bientot",
        "bye",
        "bye venom",
        "mets toi en veille",
        "mets toi en veille venom",
        "met toi en veille",
        "met toi en veille venom",
        "mette toi en veille",
        "mette toi en veille venom",
        "mais toi en veille",
        "mais toi en veille venom",
        "mets toi en vielle",
        "met toi en vielle",
        "mette toi en vielle",
        "mais toi en vielle",
        "va en veille",
        "va en veille venom",
        "passe en veille",
        "retourne en veille",
        "mode veille",
        "mets toi en pause",
        "met toi en pause",
        "tu peux te mettre en veille",
        "tu peux dormir",
        "dors",
        "dors venom",
    }
)

QUIT_PHRASES = frozenset(
    {
        "quitte venom",
        "quitte",
        "arrete venom",
        "arrete toi",
        "arrete toi venom",
        "ferme venom",
        "eteins toi",
        "eteins venom",
        "coupe venom",
        "stop venom",
        "deconnecte toi",
        "tu peux t arreter",
    }
)

RESPONSES = {
    "hide": "À bientôt.",
    "quit": "Je m'arrête. À bientôt.",
}

_PREFIXES = ("hey venom ", "venom ")


def normalize(text: str) -> str:
    """Minuscules, sans accents ni ponctuation, espaces simples."""
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    text = text.replace("'", " ").replace("’", " ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def detect_session_intent(text: str) -> str | None:
    """Retourne ``hide``, ``quit`` ou ``None`` pour une phrase complète."""
    cleaned = normalize(text)
    if not cleaned:
        return None
    candidates = {cleaned}
    for prefix in _PREFIXES:
        if cleaned.startswith(prefix):
            candidates.add(cleaned[len(prefix) :])
    if candidates & QUIT_PHRASES:
        return "quit"
    if candidates & HIDE_PHRASES:
        return "hide"
    return None


def session_response(intent: str) -> str:
    return RESPONSES.get(intent, "")
