"""Outils système : heure, état de la machine, shell en lecture seule, audio, etc."""

from __future__ import annotations

import os
import platform
import shlex
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from venom.config import ToolsConfig
from venom.tools.base import Tool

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


def _no_args() -> dict[str, Any]:
    return {"type": "object", "properties": {}}


def _workspace(cfg: ToolsConfig) -> Path:
    path = Path(cfg.workspace).expanduser()
    return path if path.is_dir() else Path.home()


def _battery() -> str | None:
    for base in Path("/sys/class/power_supply").glob("BAT*"):
        try:
            capacity = (base / "capacity").read_text().strip()
            status = (base / "status").read_text().strip()
        except OSError:
            continue
        return f"{capacity}% ({status.lower()})"
    return None


def _memory_summary() -> str:
    try:
        lines = Path("/proc/meminfo").read_text().splitlines()
    except OSError:
        return ""
    values: dict[str, int] = {}
    for line in lines:
        key, _, rest = line.partition(":")
        parts = rest.split()
        if parts and parts[0].isdigit():
            values[key] = int(parts[0])
    total = values.get("MemTotal", 0) / 1024 / 1024
    available = values.get("MemAvailable", 0) / 1024 / 1024
    if total:
        return f"{available:.1f} Go disponibles sur {total:.1f} Go"
    return ""


def build_system_tools(cfg: ToolsConfig) -> list[Tool]:
    workspace = _workspace(cfg)

    def get_datetime() -> str:
        now = datetime.now().astimezone()
        return (
            f"Nous sommes le {DAY_NAMES[now.weekday()]} {now.day} "
            f"{MONTH_NAMES[now.month - 1]} {now.year}, il est "
            f"{now.strftime('%H:%M')} ({now.tzname() or 'heure locale'})."
        )

    def system_status() -> str:
        info = [f"Système : {platform.system()} {platform.release()} ({platform.machine()})"]
        try:
            uptime_seconds = float(Path("/proc/uptime").read_text().split()[0])
            hours, remainder = divmod(int(uptime_seconds), 3600)
            minutes = remainder // 60
            info.append(f"Uptime : {hours} h {minutes} min")
        except (OSError, ValueError):
            pass
        memory = _memory_summary()
        if memory:
            info.append(f"Mémoire : {memory}")
        try:
            usage = shutil.disk_usage(Path.home())
            info.append(
                f"Disque home : {usage.free / 1024**3:.1f} Go libres "
                f"sur {usage.total / 1024**3:.1f} Go"
            )
        except OSError:
            pass
        try:
            load = os.getloadavg()
            info.append(f"Charge : {load[0]:.2f} / {load[1]:.2f} / {load[2]:.2f}")
        except OSError:
            pass
        battery = _battery()
        if battery:
            info.append(f"Batterie : {battery}")
        return "\n".join(info)

    def run_shell(command: str) -> str:
        if not cfg.allow_shell:
            return (
                "L'exécution de commandes est désactivée. "
                "Active `tools.allow_shell` dans la configuration si tu veux l'autoriser."
            )
        try:
            parts = shlex.split(command)
        except ValueError as exc:
            return f"Commande illisible : {exc}"
        if not parts:
            return "Commande vide."
        executable = Path(parts[0]).name
        if executable not in cfg.shell_allowlist:
            return (
                f"Commande `{executable}` non autorisée. "
                f"Allowlist : {', '.join(cfg.shell_allowlist)}."
            )
        try:
            proc = subprocess.run(
                parts,
                cwd=workspace,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return "La commande a dépassé 30 secondes."
        except OSError as exc:
            return f"Impossible de lancer la commande : {exc}"
        output = (proc.stdout or "").strip()
        error = (proc.stderr or "").strip()
        chunks = []
        if output:
            chunks.append(output)
        if error:
            chunks.append(f"[stderr]\n{error}")
        if proc.returncode != 0:
            chunks.append(f"[code retour {proc.returncode}]")
        return "\n".join(chunks)[:4000] or "Commande exécutée sans sortie."

    def open_target(target: str) -> str:
        target = target.strip()
        if not target:
            return "Cible vide."
        expanded = Path(target).expanduser()
        if target.startswith(("http://", "https://")) or expanded.exists():
            try:
                subprocess.Popen(
                    ["xdg-open", str(expanded) if not target.startswith("http") else target],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                return f"Ouvert : {target}"
            except OSError as exc:
                return f"Impossible d'ouvrir `{target}` : {exc}"
        executable = shutil.which(target)
        if executable:
            try:
                subprocess.Popen(
                    [executable],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                return f"Application lancée : {target}"
            except OSError as exc:
                return f"Impossible de lancer `{target}` : {exc}"
        if shutil.which("gtk-launch"):
            proc = subprocess.run(
                ["gtk-launch", target],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if proc.returncode == 0:
                return f"Application lancée : {target}"
        return f"Je ne trouve ni fichier, ni URL, ni application nommée `{target}`."

    def notify(title: str, message: str) -> str:
        if not shutil.which("notify-send"):
            return "`notify-send` n'est pas installé."
        proc = subprocess.run(
            ["notify-send", title, message],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode != 0:
            return f"Échec de la notification : {proc.stderr.strip()}"
        return "Notification envoyée."

    def _audio_command(command: list[str]) -> str:
        proc = subprocess.run(command, capture_output=True, text=True, timeout=10, check=False)
        if proc.returncode != 0:
            return f"Échec du contrôle audio : {proc.stderr.strip()}"
        return "C'est fait."

    def set_volume(level: int) -> str:
        level = max(0, min(100, int(level)))
        if shutil.which("wpctl"):
            return _audio_command(
                ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{level}%"]
            )
        if shutil.which("pactl"):
            return _audio_command(
                ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{level}%"]
            )
        return "Ni `wpctl` ni `pactl` ne sont disponibles."

    def toggle_mute() -> str:
        if shutil.which("wpctl"):
            return _audio_command(
                ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"]
            )
        if shutil.which("pactl"):
            return _audio_command(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"])
        return "Ni `wpctl` ni `pactl` ne sont disponibles."

    def screenshot() -> str:
        pictures = Path.home() / "Images"
        if not pictures.is_dir():
            pictures = Path.home() / "Pictures"
        pictures.mkdir(parents=True, exist_ok=True)
        target = pictures / f"venom-{datetime.now():%Y%m%d-%H%M%S}.png"
        candidates = [
            ("grim", [str(target)]),
            ("scrot", [str(target)]),
            ("gnome-screenshot", ["-f", str(target)]),
            ("import", ["-window", "root", str(target)]),
        ]
        for binary, args in candidates:
            if shutil.which(binary):
                proc = subprocess.run(
                    [binary, *args], capture_output=True, text=True, timeout=20, check=False
                )
                if proc.returncode == 0 and target.exists():
                    return f"Capture enregistrée : {target}"
        return (
            "Aucun outil de capture disponible. "
            "Installe `grim` (Wayland) ou `scrot` (X11)."
        )

    return [
        Tool(
            name="get_datetime",
            description="Donne la date, l'heure et le fuseau horaire locaux.",
            parameters=_no_args(),
            func=get_datetime,
        ),
        Tool(
            name="system_status",
            description="Donne l'état de la machine : OS, uptime, mémoire, disque, charge, batterie.",
            parameters=_no_args(),
            func=system_status,
        ),
        Tool(
            name="run_shell",
            description=(
                "Exécute une commande système en lecture seule, sans shell, "
                "uniquement si son binaire est dans l'allowlist."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "Commande complète, par exemple `df -h`.",
                    }
                },
                "required": ["command"],
            },
            func=run_shell,
        ),
        Tool(
            name="open_target",
            description="Ouvre une URL, un fichier ou une application avec xdg-open.",
            parameters={
                "type": "object",
                "properties": {
                    "target": {
                        "type": "string",
                        "description": "URL, chemin de fichier ou nom d'application.",
                    }
                },
                "required": ["target"],
            },
            func=open_target,
        ),
        Tool(
            name="notify",
            description="Affiche une notification de bureau.",
            parameters={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Titre court."},
                    "message": {"type": "string", "description": "Corps du message."},
                },
                "required": ["title", "message"],
            },
            func=notify,
        ),
        Tool(
            name="set_volume",
            description="Règle le volume du haut-parleur par défaut (0 à 100).",
            parameters={
                "type": "object",
                "properties": {
                    "level": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": 100,
                        "description": "Volume en pourcentage.",
                    }
                },
                "required": ["level"],
            },
            func=set_volume,
        ),
        Tool(
            name="toggle_mute",
            description="Active ou désactive le son du haut-parleur par défaut.",
            parameters=_no_args(),
            func=toggle_mute,
        ),
        Tool(
            name="screenshot",
            description="Prend une capture d'écran et renvoie son chemin.",
            parameters=_no_args(),
            func=screenshot,
        ),
    ]
