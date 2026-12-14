from venom.agent.prompt import build_system_prompt, build_turn_context, load_base_prompt
from venom.config import Config
from venom.memory.store import MemoryStore


def test_base_prompt_is_stable_and_french():
    prompt = load_base_prompt("fr")
    assert "Venom" in prompt
    assert "français" in prompt
    # Le prompt système ne doit pas contenir d'heure : elle change à chaque tour
    # et casserait le cache de préfixe d'Ollama.
    assert "Contexte :" not in prompt


def test_system_prompt_matches_base():
    cfg = Config()
    assert build_system_prompt(cfg) == load_base_prompt(cfg.language).rstrip()


def test_turn_context_contains_owner_and_facts(tmp_path):
    cfg = Config()
    cfg.owner_name = "Carlos"
    store = MemoryStore(tmp_path / "memory.db")
    store.set_fact("boisson", "café noir")

    context = build_turn_context(cfg, store)
    assert "Carlos" in context
    assert "boisson = café noir" in context
    assert "Contexte :" in context
