"""Chargement de la configuration Venom (YAML + variables d'environnement)."""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import Any

import yaml

APP_NAME = "venom"


def _xdg_dir(env_name: str, fallback: str) -> Path:
    value = os.environ.get(env_name)
    return Path(value).expanduser() if value else Path(fallback).expanduser()


def config_dir() -> Path:
    return _xdg_dir("XDG_CONFIG_HOME", "~/.config") / APP_NAME


def data_dir() -> Path:
    return _xdg_dir("XDG_DATA_HOME", "~/.local/share") / APP_NAME


def default_config_path() -> Path:
    """Priorité : VENOM_CONFIG > ./config.yaml > ~/.config/venom/config.yaml."""
    env = os.environ.get("VENOM_CONFIG")
    if env:
        return Path(env).expanduser()
    local = Path.cwd() / "config.yaml"
    if local.is_file():
        return local
    return config_dir() / "config.yaml"


@dataclass
class LLMConfig:
    provider: str = "ollama"
    model: str = "qwen3.5:2b-q4_K_M"
    base_url: str = "http://127.0.0.1:11434"
    api_key_env: str = "VENOM_LLM_API_KEY"
    temperature: float = 0.3
    num_ctx: int = 8192
    num_predict: int = 512
    think: bool = False
    keep_alive: str = "24h"
    max_tool_rounds: int = 6
    max_tool_result_chars: int = 1800
    timeout_s: float = 180.0


@dataclass
class STTConfig:
    model: str = "base-fr"
    language: str = "fr"
    device: str = "cpu"
    compute_type: str = "int8"
    cpu_threads: int = 4


@dataclass
class TTSConfig:
    engine: str = "piper"
    voice: str = "fr_FR-siwis-medium"
    model_path: str = ""
    length_scale: float = 1.0


@dataclass
class VoiceConfig:
    sample_rate: int = 16000
    block_ms: int = 30
    silence_ms: int = 800
    max_record_s: float = 20.0
    start_timeout_s: float = 8.0
    wake_engine: str = "vosk"
    wakeword_model: str = ""
    wakeword_phrases: list[str] = field(
        default_factory=lambda: ["hey venom", "venom"]
    )
    wakeword_threshold: float = 0.5
    wakeword_min_confidence: float = 0.6


@dataclass
class MemoryConfig:
    path: str = "~/.local/share/venom/venom.db"
    history_limit: int = 20


@dataclass
class WebConfig:
    enabled: bool = True
    timeout_s: float = 20.0
    max_chars: int = 6000
    searx_url: str = ""
    wikipedia_lang: str = "fr"


@dataclass
class HomeAssistantConfig:
    base_url: str = ""
    token_env: str = "HA_TOKEN"


@dataclass
class EmailConfig:
    address: str = ""
    username: str = ""
    password_env: str = "VENOM_EMAIL_PASSWORD"
    imap_host: str = ""
    imap_port: int = 993
    imap_ssl: bool = True
    imap_starttls: bool = False
    mailbox: str = "INBOX"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_ssl: bool = False
    smtp_starttls: bool = True
    timeout_s: float = 20.0


@dataclass
class CalendarConfig:
    ics_path: str = ""
    caldav_url: str = ""
    username: str = ""
    password_env: str = "VENOM_CALDAV_PASSWORD"
    days_ahead: int = 7
    timeout_s: float = 20.0


@dataclass
class ToolsConfig:
    workspace: str = "~"
    allow_shell: bool = True
    shell_allowlist: list[str] = field(
        default_factory=lambda: [
            "date",
            "uptime",
            "df",
            "free",
            "whoami",
            "uname",
            "hostname",
            "nproc",
            "lscpu",
            "ps",
            "ip",
        ]
    )
    confirm_writes: bool = True
    web: WebConfig = field(default_factory=WebConfig)
    home_assistant: HomeAssistantConfig = field(default_factory=HomeAssistantConfig)
    email: EmailConfig = field(default_factory=EmailConfig)
    calendar: CalendarConfig = field(default_factory=CalendarConfig)


@dataclass
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = 8765


@dataclass
class Config:
    name: str = "Venom"
    owner_name: str = ""
    language: str = "fr"
    llm: LLMConfig = field(default_factory=LLMConfig)
    stt: STTConfig = field(default_factory=STTConfig)
    tts: TTSConfig = field(default_factory=TTSConfig)
    voice: VoiceConfig = field(default_factory=VoiceConfig)
    memory: MemoryConfig = field(default_factory=MemoryConfig)
    tools: ToolsConfig = field(default_factory=ToolsConfig)
    server: ServerConfig = field(default_factory=ServerConfig)
    source: str = field(default="", repr=False, compare=False)


def _load_dotenv(path: Path) -> None:
    """Mini chargeur .env : n'écrase jamais une variable déjà définie."""
    if not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def _apply(obj: Any, data: dict[str, Any]) -> None:
    for f in fields(obj):
        if f.name not in data or data[f.name] is None:
            continue
        value = data[f.name]
        current = getattr(obj, f.name)
        if is_dataclass(current) and isinstance(value, dict):
            _apply(current, value)
        elif isinstance(current, list) and isinstance(value, list):
            setattr(obj, f.name, list(value))
        else:
            setattr(obj, f.name, value)


def load_config(path: str | Path | None = None) -> Config:
    cfg = Config()
    target = Path(path).expanduser() if path else default_config_path()

    _load_dotenv(Path.cwd() / ".env")
    _load_dotenv(target.parent / ".env")

    if target.is_file():
        raw = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            raise ValueError(f"La configuration {target} doit être un dictionnaire YAML.")
        _apply(cfg, raw)
        cfg.source = str(target)

    # Surcharges rapides pour le développement et les scripts.
    env_overrides = {
        "VENOM_MODEL": ("llm", "model"),
        "VENOM_LLM_PROVIDER": ("llm", "provider"),
        "VENOM_LLM_BASE_URL": ("llm", "base_url"),
        "VENOM_OWNER_NAME": ("owner_name",),
    }
    for env_name, path_parts in env_overrides.items():
        value = os.environ.get(env_name)
        if not value:
            continue
        if len(path_parts) == 1:
            setattr(cfg, path_parts[0], value)
        else:
            section, attr = path_parts
            setattr(getattr(cfg, section), attr, value)

    return cfg


def init_config(path: str | Path | None = None, force: bool = False) -> tuple[Path, bool]:
    """Crée une configuration complète. Retourne (chemin, créé)."""
    target = Path(path).expanduser() if path else default_config_path()
    if target.exists() and not force:
        return target, False

    target.parent.mkdir(parents=True, exist_ok=True)
    data = asdict(Config())
    data.pop("source", None)
    header = (
        "# Configuration Venom\n"
        "# Générée par `venom init`. Modifie ce fichier puis relance Venom.\n"
        "# Documentation : voir README.md dans le dépôt.\n\n"
    )
    content = header + yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
    target.write_text(content, encoding="utf-8")
    return target, True


def save_config(cfg: Config, path: str | Path | None = None) -> Path:
    """Écrit la configuration de façon atomique, lisible par l'utilisateur seul.

    Les clés API ne sont jamais écrites ici : elles vivent dans le trousseau.
    """
    target = (
        Path(path).expanduser()
        if path
        else (Path(cfg.source).expanduser() if cfg.source else config_dir() / "config.yaml")
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    data = asdict(cfg)
    data.pop("source", None)
    header = (
        "# Configuration Venom\n"
        "# Générée par `venom setup`. Les clés API restent dans le trousseau.\n"
        "# Documentation : README.md et docs/WAKE_WORD.md.\n\n"
    )
    content = header + yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.chmod(0o600)
    temporary.replace(target)
    cfg.source = str(target)
    return target
