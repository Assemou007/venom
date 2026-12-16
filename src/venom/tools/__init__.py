"""Construction du registre d'outils selon la configuration."""

from __future__ import annotations

from venom.config import Config
from venom.memory.store import MemoryStore
from venom.tools.base import Tool, ToolRegistry
from venom.tools.calendar import build_calendar_tools
from venom.tools.files import build_file_tools
from venom.tools.home import build_home_tools
from venom.tools.launcher import build_launcher_tools
from venom.tools.mail import build_email_tools
from venom.tools.memory import build_memory_tools
from venom.tools.system import build_system_tools
from venom.tools.web import build_web_tools

__all__ = ["Tool", "ToolRegistry", "build_registry"]


def build_registry(cfg: Config, store: MemoryStore) -> ToolRegistry:
    registry = ToolRegistry()

    for tool in build_system_tools(cfg.tools):
        registry.register(tool)
    for tool in build_file_tools(cfg.tools):
        registry.register(tool)
    for tool in build_launcher_tools():
        registry.register(tool)
    for tool in build_memory_tools(store):
        registry.register(tool)

    if cfg.tools.web.enabled:
        for tool in build_web_tools(cfg.tools.web):
            registry.register(tool)
    if cfg.tools.home_assistant.base_url:
        for tool in build_home_tools(cfg.tools.home_assistant):
            registry.register(tool)
    if cfg.tools.email.address and (cfg.tools.email.imap_host or cfg.tools.email.smtp_host):
        for tool in build_email_tools(cfg.tools.email):
            registry.register(tool)
    if cfg.tools.calendar.ics_path or cfg.tools.calendar.caldav_url:
        for tool in build_calendar_tools(cfg.tools.calendar):
            registry.register(tool)

    return registry
