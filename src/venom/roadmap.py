"""Feuille de route de Venom, lisible et modifiable sans reconstruire l'app."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path

import yaml

from venom.config import config_dir

STATUSES = ("done", "doing", "todo")
STATUS_LABELS = {"done": "FAIT", "doing": "EN COURS", "todo": "À FAIRE"}


@dataclass
class RoadmapItem:
    label: str
    status: str = "todo"
    detail: str = ""

    def normalized(self) -> RoadmapItem:
        status = self.status if self.status in STATUSES else "todo"
        return RoadmapItem(self.label.strip(), status, self.detail.strip())


DEFAULT_ROADMAP: tuple[RoadmapItem, ...] = (
    RoadmapItem(
        "Correctifs Vosk et Groq",
        "done",
        "JSON Vosk sous Qt, modèle gpt-oss-20b et repli sans outils (0.2.1).",
    ),
    RoadmapItem(
        "Conversation continue",
        "done",
        "Rester à l'écoute après chaque réponse jusqu'à « au revoir » "
        "ou « mets-toi en veille ».",
    ),
    RoadmapItem(
        "Transcription française rapide",
        "done",
        "Whisper base fine-tuné français, préchargé au démarrage.",
    ),
    RoadmapItem(
        "Fenêtre réactive",
        "done",
        "Réafficher la fenêtre dès le mot de réveil ou une nouvelle prise de parole.",
    ),
    RoadmapItem(
        "Panneau droit : feuille de route",
        "done",
        "Remplacer le chat par le suivi des tâches, actualisé sans redémarrage.",
    ),
    RoadmapItem(
        "Application 100 % vocale",
        "done",
        "Retirer le chat et la saisie texte de l'application.",
    ),
    RoadmapItem(
        "Outils fichiers et applications",
        "done",
        "Recherche par nom, dossiers XDG (« mes documents »), ouverture de "
        "fichiers et lancement d'applications .desktop sans shell ; exécutables "
        "et scripts refusés.",
    ),
    RoadmapItem(
        "Streaming LLM et TTS",
        "todo",
        "Commencer à parler pendant la génération pour réduire la latence perçue.",
    ),
    RoadmapItem(
        "Clés API et abonnements",
        "done",
        "Fournisseur, modèle et clé dans les Réglages ; ChatGPT Plus et Claude "
        "Pro ne donnent pas d'API, Claude passe par OpenRouter. Guide dans "
        "docs/LLM_PROVIDERS.md.",
    ),
    RoadmapItem(
        "README dans le panneau droit",
        "done",
        "Onglets README et ROADMAP ; mode d'emploi modifiable dans "
        "~/.config/venom/README.md, rechargé à chaud.",
    ),
)


def roadmap_path() -> Path:
    return config_dir() / "roadmap.yaml"


def _target(path: str | Path | None) -> Path:
    return Path(path).expanduser() if path else roadmap_path()


def save_roadmap(items: list[RoadmapItem] | tuple[RoadmapItem, ...], path: str | Path | None = None) -> Path:
    """Écrit la feuille de route de façon atomique et lisible."""
    target = _target(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "title": "Feuille de route Venom",
        "updated": dt.date.today().isoformat(),
        "items": [
            {
                "label": item.label,
                "status": item.status if item.status in STATUSES else "todo",
                "detail": item.detail,
            }
            for item in items
        ],
    }
    content = yaml.safe_dump(payload, allow_unicode=True, sort_keys=False)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(target)
    return target


def load_roadmap(path: str | Path | None = None) -> list[RoadmapItem]:
    """Charge la feuille de route ; crée le fichier par défaut au premier lancement."""
    target = _target(path)
    if not target.is_file():
        save_roadmap(DEFAULT_ROADMAP, target)
        return [item.normalized() for item in DEFAULT_ROADMAP]
    try:
        data = yaml.safe_load(target.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return [item.normalized() for item in DEFAULT_ROADMAP]
    raw_items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(raw_items, list):
        return [item.normalized() for item in DEFAULT_ROADMAP]
    items: list[RoadmapItem] = []
    for raw in raw_items:
        if not isinstance(raw, dict) or not str(raw.get("label", "")).strip():
            continue
        items.append(
            RoadmapItem(
                str(raw["label"]),
                str(raw.get("status", "todo")),
                str(raw.get("detail", "")),
            ).normalized()
        )
    return items or [item.normalized() for item in DEFAULT_ROADMAP]
