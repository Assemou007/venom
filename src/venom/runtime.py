"""Assemblage des composants de Venom."""

from __future__ import annotations

from dataclasses import dataclass

from venom.agent.loop import Agent
from venom.config import Config
from venom.llm import LLM, build_llm
from venom.memory.store import MemoryStore
from venom.tools import build_registry
from venom.tools.base import ToolRegistry


@dataclass
class Runtime:
    config: Config
    store: MemoryStore
    llm: LLM
    tools: ToolRegistry
    agent: Agent


def build_runtime(cfg: Config) -> Runtime:
    store = MemoryStore(cfg.memory.path)
    llm = build_llm(cfg.llm)
    tools = build_registry(cfg, store)
    agent = Agent(cfg, llm, tools, store)
    return Runtime(config=cfg, store=store, llm=llm, tools=tools, agent=agent)
