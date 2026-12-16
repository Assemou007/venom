"""Applications du bureau et ouverture de fichiers, dossiers et URL (XDG)."""

from __future__ import annotations

import configparser
import os
import re
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from venom.tools.base import Tool
from venom.tools.locations import describe_known_dir, normalize, resolve_existing

# Codes de champ freedesktop (%U, %f…) retirés avant de lancer une commande.
FIELD_CODE = re.compile(r"%[fFuUdDnNickvvm]")
OPEN_SCHEMES = ("http://", "https://")
BLOCKED_SUFFIXES = {".desktop", ".sh", ".bash", ".py", ".exe", ".deb", ".appimage"}
# Termes français prononcés à la voix, traduits vers les noms .desktop souvent anglais.
SYNONYMS: dict[str, tuple[str, ...]] = {
    "calculatrice": ("calculator", "calc"),
    "calcul": ("calculator", "calc"),
    "capture": ("screenshot", "screen"),
    "capture d ecran": ("screenshot", "screen"),
    "capture ecran": ("screenshot", "screen"),
    "console": ("terminal", "console"),
    "courrier": ("mail", "thunderbird"),
    "dossier": ("files", "folder", "nautilus"),
    "dossiers": ("files", "folder", "nautilus"),
    "editeur": ("editor", "text"),
    "editeur de texte": ("text editor", "editor"),
    "explorateur": ("files", "nautilus"),
    "fichier": ("files", "file", "nautilus", "folder"),
    "fichiers": ("files", "file", "nautilus", "folder"),
    "gestionnaire": ("manager",),
    "horloge": ("clock",),
    "logiciels": ("software", "store"),
    "magasin": ("software", "store"),
    "meteo": ("weather",),
    "musique": ("music", "audio", "rhythmbox"),
    "navigateur": ("browser", "web"),
    "parametre": ("settings", "preferences"),
    "parametres": ("settings", "preferences"),
    "photo": ("photo", "image", "pictures"),
    "photos": ("photo", "image", "pictures"),
    "reglage": ("settings", "preferences"),
    "reglages": ("settings", "preferences"),
    "terminaux": ("terminal",),
    "texte": ("text", "editor"),
    "video": ("video", "player", "vlc"),
    "videos": ("video", "player", "vlc"),
}


@dataclass(frozen=True)
class DesktopApp:
    desktop_id: str
    name: str
    generic: str
    keywords: tuple[str, ...]
    exec_line: str
    path: Path
    terminal: bool = False

    def searchable(self) -> str:
        parts = (self.name, self.generic, self.desktop_id, *self.keywords)
        return normalize(" ".join(part for part in parts if part))


def _application_dirs() -> list[Path]:
    data_home = Path(os.environ.get("XDG_DATA_HOME", "~/.local/share")).expanduser()
    raw = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share")
    data_dirs = [Path(part).expanduser() for part in raw.split(":") if part.strip()]
    roots = [data_home, *data_dirs]
    roots += [Path("/var/lib/snapd/desktop"), Path("/var/lib/flatpak/exports/share")]
    seen: set[Path] = set()
    directories: list[Path] = []
    for root in roots:
        directory = root / "applications"
        try:
            resolved = directory.resolve()
        except OSError:
            continue
        if resolved in seen or not directory.is_dir():
            continue
        seen.add(resolved)
        directories.append(directory)
    return directories


def _current_desktops() -> set[str]:
    raw = os.environ.get("XDG_CURRENT_DESKTOP", "")
    return {part.strip().lower() for part in raw.split(":") if part.strip()}


def _entry_list(section: configparser.SectionProxy, key: str) -> list[str]:
    raw = section.get(key, "") or ""
    return [item.strip().lower() for item in raw.split(";") if item.strip()]


def _localized(section: configparser.SectionProxy, key: str) -> str:
    for candidate in (f"{key}[fr]", f"{key}[fr_FR]", key):
        value = (section.get(candidate, "") or "").strip()
        if value:
            return value
    return ""


def _parse_entry(path: Path, desktop_id: str) -> DesktopApp | None:
    parser = configparser.RawConfigParser(
        interpolation=None, strict=False, delimiters=("=",)
    )
    parser.optionxform = str  # les clés .desktop sont sensibles à la casse
    try:
        parser.read_string(path.read_text(encoding="utf-8", errors="replace"), source=str(path))
    except (configparser.Error, OSError):
        return None
    if not parser.has_section("Desktop Entry"):
        return None
    section = parser["Desktop Entry"]
    if (section.get("Type", "Application") or "").strip() != "Application":
        return None
    if (section.get("Hidden", "false") or "").strip().lower() == "true":
        return None
    if (section.get("NoDisplay", "false") or "").strip().lower() == "true":
        return None
    current = _current_desktops()
    if current:
        only = _entry_list(section, "OnlyShowIn")
        if only and current.isdisjoint(only):
            return None
        not_show = _entry_list(section, "NotShowIn")
        if not_show and not current.isdisjoint(not_show):
            return None
    name = _localized(section, "Name")
    exec_line = (section.get("Exec", "") or "").strip()
    if not name or not exec_line:
        return None
    return DesktopApp(
        desktop_id=desktop_id,
        name=name,
        generic=_localized(section, "GenericName"),
        keywords=tuple(item for item in (section.get("Keywords", "") or "").split(";") if item),
        exec_line=exec_line,
        path=path,
        terminal=(section.get("Terminal", "false") or "").strip().lower() == "true",
    )


def desktop_apps() -> list[DesktopApp]:
    """Applications visibles, sans doublon, triées par nom."""
    apps: dict[str, DesktopApp] = {}
    for directory in _application_dirs():
        for path in sorted(directory.rglob("*.desktop")):
            relative = path.relative_to(directory)
            desktop_id = "-".join(relative.with_suffix("").parts)
            if desktop_id in apps:
                continue  # le premier dossier XDG gagne (utilisateur avant système)
            app = _parse_entry(path, desktop_id)
            if app is not None:
                apps[desktop_id] = app
    return sorted(apps.values(), key=lambda app: normalize(app.name))


def _term_score(app: DesktopApp, term: str) -> int:
    name = normalize(app.name)
    desktop_id = normalize(app.desktop_id)
    generic = normalize(app.generic)
    if term == name:
        return 100
    if term in name.split():
        return 98
    if name.startswith(term):
        return 92
    if term in name:
        return 88
    if term == desktop_id:
        return 90
    if generic and term in generic:
        return 78
    if term in app.searchable():
        return 60
    if term in desktop_id:
        return 55
    return 0


def _score(app: DesktopApp, query: str) -> int:
    query = normalize(query)
    if not query:
        return 0
    best = _term_score(app, query)
    for synonym in SYNONYMS.get(query, ()):
        best = max(best, _term_score(app, synonym) - 8)
    return best


def find_apps(query: str, limit: int = 5, apps: list[DesktopApp] | None = None) -> list[DesktopApp]:
    candidates = desktop_apps() if apps is None else apps
    ranked = [(app, _score(app, query)) for app in candidates]
    ranked = [(app, score) for app, score in ranked if score]
    ranked.sort(key=lambda item: (-item[1], len(item[0].name), normalize(item[0].name)))
    results: list[DesktopApp] = []
    seen: set[str] = set()
    for app, _score_value in ranked:
        key = normalize(app.name)
        if key in seen:
            continue
        seen.add(key)
        results.append(app)
        if len(results) >= max(1, limit):
            break
    return results


def _env_argv(exec_line: str) -> list[str] | None:
    try:
        parts = shlex.split(exec_line)
    except ValueError:
        return None
    argv = [FIELD_CODE.sub("", part) for part in parts]
    argv = [part for part in argv if part and not part.startswith("%")]
    if argv and Path(argv[0]).name == "env":
        argv = argv[1:]
        while argv and "=" in argv[0] and not argv[0].startswith(("/", ".")):
            argv = argv[1:]
    if not argv:
        return None
    binary = Path(argv[0]).name
    if binary in {"sh", "bash", "dash", "zsh", "fish", "python", "python3", "perl"}:
        return None
    if not (shutil.which(argv[0]) or (Path(argv[0]).is_absolute() and Path(argv[0]).exists())):
        return None
    return argv


def _run(command: list[str], timeout: float = 12.0) -> bool:
    try:
        proc = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return proc.returncode == 0


def _spawn(argv: list[str]) -> bool:
    try:
        subprocess.Popen(
            argv,
            cwd=str(Path.home()),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        return False
    return True


def launch_application(app: DesktopApp) -> str:
    """Lance une entrée .desktop sans passer par un shell."""
    if shutil.which("gtk-launch") and _run(["gtk-launch", app.desktop_id]):
        return f"Application lancée : {app.name}."
    if shutil.which("gio") and _run(["gio", "launch", str(app.path)]):
        return f"Application lancée : {app.name}."
    argv = _env_argv(app.exec_line)
    if argv is None:
        return f"Impossible de lancer {app.name} : commande non exécutable sans shell."
    if app.terminal:
        return f"{app.name} a besoin d'un terminal ; lance-la depuis le menu du bureau."
    if _spawn(argv):
        return f"Application lancée : {app.name}."
    return f"Impossible de lancer {app.name}."


def _open_path(path: Path) -> str:
    if path.suffix.lower() in BLOCKED_SUFFIXES:
        return f"Ouverture refusée pour un fichier {path.suffix} : demande-moi de le lancer explicitement."
    if path.is_file() and os.access(path, os.X_OK):
        return "Ouverture refusée : ce fichier est exécutable."
    if not shutil.which("xdg-open"):
        return "`xdg-open` n'est pas installé."
    if _spawn(["xdg-open", str(path)]):
        return f"Ouvert : {path}."
    return f"Impossible d'ouvrir : {path}."


def open_target(target: str) -> str:
    target = target.strip().strip('"').strip("'")
    if not target:
        return "Cible vide."
    if target.startswith(OPEN_SCHEMES):
        if not shutil.which("xdg-open"):
            return "`xdg-open` n'est pas installé."
        return "Ouvert." if _spawn(["xdg-open", target]) else f"Impossible d'ouvrir : {target}."
    if "://" in target:
        return "Seuls les liens http et https sont ouverts."

    path = resolve_existing(target)
    if path is None:
        known = describe_known_dir(target)
        if known is not None and known.exists():
            path = known
    if path is not None:
        return _open_path(path)

    matches = find_apps(target, limit=3)
    if matches:
        return launch_application(matches[0])

    executable = shutil.which(target)
    if executable:
        if _spawn([executable]):
            return f"Application lancée : {target}."
        return f"Impossible de lancer `{target}`."
    names = ", ".join(app.name for app in desktop_apps()[:8])
    return (
        f"Je ne trouve ni fichier, ni dossier, ni application nommée `{target}`. "
        f"Quelques applications : {names}…"
    )


def list_applications(query: str = "", max_results: int = 60) -> str:
    query = query.strip()
    limit = max(1, min(int(max_results), 200))
    if query:
        matches = find_apps(query, limit=limit)
        if not matches:
            return f"Aucune application ne correspond à « {query} »."
    else:
        apps = desktop_apps()
        matches = apps[:limit]
        if len(apps) > limit:
            return "\n".join(app.name for app in matches) + "\n…"
    return "\n".join(app.name for app in matches)


def build_launcher_tools() -> list[Tool]:
    return [
        Tool(
            name="list_applications",
            description="Liste les applications du bureau installées, filtrées par nom si besoin.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Nom ou mot-clé (facultatif)."},
                    "max_results": {"type": "integer", "default": 60},
                },
            },
            func=list_applications,
        ),
        Tool(
            name="open_target",
            description=(
                "Ouvre une URL http(s), un fichier, un dossier connu (mes documents, "
                "téléchargements, bureau…) ou une application par son nom."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "target": {
                        "type": "string",
                        "description": "URL, chemin, dossier XDG ou nom d'application.",
                    }
                },
                "required": ["target"],
            },
            func=open_target,
        ),
    ]
