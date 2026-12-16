"""Résolution des dossiers XDG et des chemins demandés à la voix."""

from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path

XDG_DEFAULTS = {
    "DESKTOP": "Desktop",
    "DOWNLOAD": "Downloads",
    "TEMPLATES": "Templates",
    "PUBLICSHARE": "Public",
    "DOCUMENTS": "Documents",
    "MUSIC": "Music",
    "PICTURES": "Pictures",
    "VIDEOS": "Videos",
}

# Noms français et anglais prononcés à la voix.
ALIASES: dict[str, str] = {
    "bureau": "DESKTOP",
    "desktop": "DESKTOP",
    "mes documents": "DOCUMENTS",
    "mon dossier documents": "DOCUMENTS",
    "document": "DOCUMENTS",
    "documents": "DOCUMENTS",
    "docs": "DOCUMENTS",
    "telechargement": "DOWNLOAD",
    "telechargements": "DOWNLOAD",
    "mes telechargements": "DOWNLOAD",
    "download": "DOWNLOAD",
    "downloads": "DOWNLOAD",
    "images": "PICTURES",
    "image": "PICTURES",
    "mes images": "PICTURES",
    "photos": "PICTURES",
    "musique": "MUSIC",
    "ma musique": "MUSIC",
    "music": "MUSIC",
    "videos": "VIDEOS",
    "video": "VIDEOS",
    "mes videos": "VIDEOS",
    "modeles": "TEMPLATES",
    "templates": "TEMPLATES",
    "public": "PUBLICSHARE",
    "publique": "PUBLICSHARE",
    "maison": "HOME",
    "home": "HOME",
    "dossier personnel": "HOME",
    "mon dossier personnel": "HOME",
}


def normalize(text: str) -> str:
    """Minuscules, sans accents ni apostrophes, espaces simples."""
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    text = text.replace("’", " ").replace("'", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _config_home() -> Path:
    raw = os.environ.get("XDG_CONFIG_HOME", "").strip()
    return Path(raw).expanduser() if raw else Path.home() / ".config"


def user_dirs() -> dict[str, Path]:
    """Dossiers XDG de l'utilisateur, avec repli sur les noms standards."""
    values: dict[str, Path] = {
        key: Path.home() / default for key, default in XDG_DEFAULTS.items()
    }
    path = _config_home() / "user-dirs.dirs"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []
    for line in lines:
        line = line.strip()
        if not line.startswith("XDG_") or "=" not in line:
            continue
        key, _, raw = line.partition("=")
        key = key.removeprefix("XDG_").removesuffix("_DIR")
        if key not in XDG_DEFAULTS:
            continue
        raw = raw.strip().strip('"').strip("'")
        raw = raw.replace("${HOME}", str(Path.home())).replace("$HOME", str(Path.home()))
        if raw:
            values[key] = Path(raw).expanduser()
    return values


def xdg_dir(key: str) -> Path | None:
    if key == "HOME":
        return Path.home()
    return user_dirs().get(key)


def resolve_existing(target: str, workspace: str | Path = "~") -> Path | None:
    """Résout un fichier/dossier existant, y compris « mes documents »."""
    target = target.strip().strip('"').strip("'")
    if not target:
        return None
    root = Path(workspace).expanduser()
    candidate = Path(target).expanduser()
    candidates: list[Path] = []
    if candidate.is_absolute():
        candidates.append(candidate)
    else:
        candidates.extend((root / candidate, Path.home() / candidate, Path.cwd() / candidate))
        parts = candidate.parts
        if parts:
            alias = ALIASES.get(normalize(parts[0]))
            base = xdg_dir(alias) if alias else None
            if base is not None:
                candidates.append(base.joinpath(*parts[1:]))
    for item in candidates:
        try:
            if item.exists():
                return item.resolve()
        except OSError:
            continue
    return None


def describe_known_dir(target: str) -> Path | None:
    """Retourne un dossier XDG même s'il n'existe pas encore."""
    alias = ALIASES.get(normalize(target))
    return xdg_dir(alias) if alias else None


def alias_for(target: str) -> str | None:
    """Nom XDG correspondant au premier segment (« mes documents/x » → DOCUMENTS)."""
    parts = Path(target.strip()).parts
    if not parts:
        return None
    return ALIASES.get(normalize(parts[0]))


def resolve_alias(target: str) -> Path | None:
    """Chemin mappé vers un dossier XDG, sans exiger que le fichier existe."""
    parts = Path(target.strip()).parts
    if not parts:
        return None
    base = describe_known_dir(parts[0])
    if base is None:
        return None
    return base.joinpath(*parts[1:])
