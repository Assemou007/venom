"""Démarrage automatique de Venom à l'ouverture de session (XDG)."""

from __future__ import annotations

import os
import shlex
import shutil
import sys
from pathlib import Path

APP_ID = "venom"


def autostart_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    return Path(base).expanduser() / "autostart" if base else Path("~/.config/autostart").expanduser()


def autostart_path() -> Path:
    return autostart_dir() / f"{APP_ID}.desktop"


def app_command() -> str:
    override = os.environ.get("VENOM_APP_EXEC", "").strip()
    if override:
        return override
    found = shutil.which("venom-app")
    if found:
        return found
    candidate = Path(sys.executable).with_name("venom-app")
    if candidate.is_file():
        return str(candidate)
    return f"{shlex.quote(sys.executable)} -m venom.desktop.app"


def desktop_entry(command: str) -> str:
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Venom\n"
        "Comment=Assistant personnel vocal local-first\n"
        f"Exec={command} --background\n"
        "Icon=venom\n"
        "Terminal=false\n"
        "Categories=Utility;AudioVideo;\n"
        "StartupNotify=false\n"
        "X-GNOME-Autostart-enabled=true\n"
        "X-GNOME-Autostart-Delay=2\n"
    )


def enable_autostart(command: str | None = None) -> Path:
    target = autostart_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(desktop_entry(command or app_command()), encoding="utf-8")
    target.chmod(0o644)
    return target


def disable_autostart() -> bool:
    target = autostart_path()
    if target.exists():
        target.unlink()
        return True
    return False


def is_enabled() -> bool:
    return autostart_path().is_file()
