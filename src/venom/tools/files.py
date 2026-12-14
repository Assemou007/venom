"""Outils fichiers, limités au workspace configuré."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from venom.config import ToolsConfig
from venom.tools.base import Tool

MAX_READ_BYTES = 200_000
MAX_WRITE_CHARS = 100_000


def _workspace(cfg: ToolsConfig) -> Path:
    root = Path(cfg.workspace).expanduser()
    return root.resolve()


def _resolve(root: Path, path: str) -> Path:
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError(f"Chemin hors du workspace autorisé : {resolved}")
    return resolved


def build_file_tools(cfg: ToolsConfig) -> list[Tool]:
    root = _workspace(cfg)

    def list_files(path: str = ".", max_entries: int = 100) -> str:
        target = _resolve(root, path)
        if not target.exists():
            return f"Chemin introuvable : {target}"
        if target.is_file():
            return f"Fichier : {target} ({target.stat().st_size} octets)"
        entries = sorted(target.iterdir(), key=lambda item: (item.is_file(), item.name.lower()))
        lines = []
        for entry in entries[: max(1, min(int(max_entries), 300))]:
            if entry.is_dir():
                lines.append(f"d {entry.name}/")
            else:
                lines.append(f"f {entry.name} ({entry.stat().st_size} o)")
        if not lines:
            return "Dossier vide."
        return "\n".join(lines)

    def read_file(path: str, max_chars: int = 3000) -> str:
        target = _resolve(root, path)
        if not target.is_file():
            return f"Fichier introuvable : {target}"
        if target.stat().st_size > MAX_READ_BYTES:
            return f"Fichier trop volumineux (max {MAX_READ_BYTES // 1000} Ko)."
        data = target.read_bytes()
        if b"\x00" in data:
            return "Fichier binaire : lecture refusée."
        text = data.decode("utf-8", errors="replace")
        limit = max(200, min(int(max_chars), MAX_READ_BYTES))
        if len(text) > limit:
            return text[:limit] + f"\n… [tronqué à {limit} caractères]"
        return text

    def search_text(query: str, path: str = ".", max_results: int = 20) -> str:
        query = query.strip()
        if not query:
            return "Recherche vide."
        target = _resolve(root, path)
        limit = max(1, min(int(max_results), 100))
        if shutil.which("rg"):
            proc = subprocess.run(
                [
                    "rg",
                    "-n",
                    "--no-heading",
                    "--color",
                    "never",
                    "--max-count",
                    "3",
                    "--",
                    query,
                    str(target),
                ],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            output = (proc.stdout or "").strip()
            if output:
                return "\n".join(output.splitlines()[:limit])[:6000]
            if proc.returncode == 1:
                return "Aucun résultat."
            return (proc.stderr or "Aucun résultat.").strip()[:1000]

        # Repli sans ripgrep.
        results: list[str] = []
        files = [target] if target.is_file() else list(target.rglob("*"))
        for file in files:
            if len(results) >= limit or not file.is_file():
                continue
            try:
                if file.stat().st_size > MAX_READ_BYTES:
                    continue
                text = file.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for number, line in enumerate(text.splitlines(), start=1):
                if query.lower() in line.lower():
                    results.append(f"{file}:{number}:{line.strip()[:200]}")
                    if len(results) >= limit:
                        break
        return "\n".join(results) if results else "Aucun résultat."

    def write_file(path: str, content: str) -> str:
        target = _resolve(root, path)
        if len(content) > MAX_WRITE_CHARS:
            return f"Contenu trop long (max {MAX_WRITE_CHARS} caractères)."
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            backup = target.with_name(target.name + ".bak")
            try:
                backup.write_bytes(target.read_bytes())
            except OSError:
                pass
        target.write_text(content, encoding="utf-8")
        return f"Fichier écrit : {target} ({len(content)} caractères)."

    return [
        Tool(
            name="list_files",
            description="Liste les fichiers d'un dossier du workspace.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Chemin relatif au workspace (défaut : .).",
                    },
                    "max_entries": {"type": "integer", "default": 100},
                },
            },
            func=list_files,
        ),
        Tool(
            name="read_file",
            description="Lit un fichier texte du workspace.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Chemin du fichier."},
                    "max_chars": {"type": "integer", "default": 3000},
                },
                "required": ["path"],
            },
            func=read_file,
        ),
        Tool(
            name="search_text",
            description="Cherche un texte dans les fichiers du workspace (ripgrep).",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Texte à chercher."},
                    "path": {"type": "string", "description": "Dossier ou fichier (défaut : .)."},
                    "max_results": {"type": "integer", "default": 20},
                },
                "required": ["query"],
            },
            func=search_text,
        ),
        Tool(
            name="write_file",
            description="Écrit un fichier texte dans le workspace, avec sauvegarde .bak.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Chemin du fichier."},
                    "content": {"type": "string", "description": "Contenu à écrire."},
                },
                "required": ["path", "content"],
            },
            func=write_file,
            requires_confirmation=cfg.confirm_writes,
        ),
    ]
