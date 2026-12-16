"""README d'utilisation affiché dans le panneau droit, modifiable à chaud."""

from __future__ import annotations

from pathlib import Path

from venom.config import config_dir

DEFAULT_README = """# Venom — mode d'emploi

## Réveil et conversation
- « Hey Venom » ouvre la fenêtre et lance l'écoute.
- Une fois réveillé, enchaîne les demandes sans répéter le mot de réveil.
- « Au revoir » ou « mets-toi en veille » masque la fenêtre.
- « Quitte Venom » ferme complètement l'application.
- Le bouton « Parler » écoute immédiatement, sans mot de réveil.

## Commandes courantes
- « Quelle heure est-il ? »
- « Ouvre mes documents »
- « Ouvre le dossier de mes téléchargements »
- « Trouve le fichier de factures le plus récent »
- « Ouvre Firefox » ou « Lance l'application Calculatrice »
- « Mets le volume à 40 » ou « Coupe le son »
- « Prends une capture d'écran »
- « Retiens que je préfère des réponses courtes »

## Fichiers et applications
- Les dossiers XDG sont compris : bureau, documents, téléchargements,
  images, musique, vidéos.
- La recherche porte sur les noms de fichiers ; lecture et écriture restent
  dans le workspace (`~` par défaut).
- Avant d'écrire, Venom demande confirmation et conserve un `.bak`.
- Il refuse d'ouvrir un exécutable, un script ou un fichier `.desktop`.

## Modèle et clés API
- Le fournisseur, le modèle et la clé se règlent dans « Réglages ».
- Les clés API vivent dans le trousseau système, jamais dans `config.yaml`.
- ChatGPT Plus et Claude Pro ne donnent pas de clé API ; pour Claude,
  passe par OpenRouter.
- Avec Ollama, le modèle reste local et fonctionne sans réseau.

## Voix et confidentialité
- Réveil Vosk, transcription Whisper `base-fr`, synthèse Piper : tout est local.
- Le micro n'est jamais envoyé au fournisseur ; seul le texte part en ligne.
- Les réponses vocales sont volontairement courtes ; demande « plus de détails »
  si tu veux une explication développée.

## Dépannage
- `venom doctor` vérifie le modèle, l'audio, le réveil et les intégrations.
- `venom warmup` précharge le LLM pour réduire le premier délai.
- Journaux : `~/.local/share/venom/venom.log`.
- Après un changement de modèle ou de voix, relance Venom.

## Personnaliser ce README
Ce fichier vit dans le dossier de configuration de Venom. Modifie-le puis
clique sur ↻ : le panneau se recharge sans redémarrer l'application.
"""


def readme_path() -> Path:
    return config_dir() / "README.md"


def _target(path: str | Path | None) -> Path:
    return Path(path).expanduser() if path else readme_path()


def save_readme(text: str, path: str | Path | None = None) -> Path:
    """Écrit le README de façon atomique."""
    target = _target(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(target)
    return target


def load_readme(path: str | Path | None = None) -> str:
    """Charge le README ; crée le modèle par défaut au premier lancement."""
    target = _target(path)
    if not target.is_file():
        save_readme(DEFAULT_README, target)
        return DEFAULT_README
    try:
        text = target.read_text(encoding="utf-8")
    except OSError:
        return DEFAULT_README
    return text if text.strip() else DEFAULT_README


def parse_readme(text: str) -> list[tuple[str, str]]:
    """Découpe un Markdown simple en blocs (titre, section, puce, paragraphe)."""
    blocks: list[tuple[str, str]] = []
    paragraph: list[str] = []

    def flush() -> None:
        if paragraph:
            blocks.append(("p", " ".join(paragraph)))
            paragraph.clear()

    for raw in text.splitlines():
        stripped = raw.strip()
        if not stripped:
            flush()
        elif stripped.startswith("### "):
            flush()
            blocks.append(("h3", stripped[4:].strip()))
        elif stripped.startswith("## "):
            flush()
            blocks.append(("h2", stripped[3:].strip()))
        elif stripped.startswith("# "):
            flush()
            blocks.append(("h1", stripped[2:].strip()))
        elif stripped.startswith(("- ", "* ")):
            flush()
            blocks.append(("li", stripped[2:].strip()))
        else:
            paragraph.append(stripped)
    flush()
    return blocks
