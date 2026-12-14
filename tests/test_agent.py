from venom.agent.loop import Agent
from venom.config import Config
from venom.llm.base import LLMResponse, ToolCall
from venom.memory.store import MemoryStore
from venom.tools.base import Tool, ToolRegistry


class FakeLLM:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def chat(self, messages, tools):
        self.calls.append((messages, tools))
        return self.responses.pop(0)


def make_agent(tmp_path, responses):
    cfg = Config()
    cfg.memory.path = str(tmp_path / "memory.db")
    store = MemoryStore(cfg.memory.path)
    registry = ToolRegistry()
    registry.register(
        Tool(
            name="echo",
            description="Répète une valeur.",
            parameters={
                "type": "object",
                "properties": {"value": {"type": "string"}},
                "required": ["value"],
            },
            func=lambda value: f"echo:{value}",
        )
    )
    llm = FakeLLM(responses)
    return Agent(cfg, llm, registry, store), store, llm


def test_agent_runs_tool_then_answers(tmp_path):
    agent, store, llm = make_agent(
        tmp_path,
        [
            LLMResponse("", [ToolCall("call_1", "echo", {"value": "bonjour"})]),
            LLMResponse("C'est fait."),
        ],
    )

    answer = agent.run("Teste l'outil.", session="test")
    assert answer == "C'est fait."
    assert len(llm.calls) == 2

    history = store.history("test")
    assert history[0]["role"] == "user"
    assert "Teste l'outil." in history[0]["content"]
    assert history[-1] == {"role": "assistant", "content": "C'est fait."}


def test_agent_without_tool(tmp_path):
    agent, store, _llm = make_agent(tmp_path, [LLMResponse("Bonjour Carlos.")])
    assert agent.run("Salut", session="test") == "Bonjour Carlos."
    assert store.history("test")[-1]["content"] == "Bonjour Carlos."


def test_agent_stops_after_max_rounds(tmp_path):
    cfg = Config()
    cfg.memory.path = str(tmp_path / "memory.db")
    cfg.llm.max_tool_rounds = 2
    store = MemoryStore(cfg.memory.path)
    registry = ToolRegistry()
    registry.register(
        Tool(
            name="loop",
            description="Boucle.",
            parameters={"type": "object", "properties": {}},
            func=lambda: "encore",
        )
    )
    responses = [
        LLMResponse("", [ToolCall("1", "loop", {})]),
        LLMResponse("", [ToolCall("2", "loop", {})]),
    ]
    agent = Agent(cfg, FakeLLM(responses), registry, store)
    answer = agent.run("Boucle", session="test")
    assert "pas réussi" in answer
