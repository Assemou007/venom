
from venom.config import Config, init_config, load_config


def test_defaults(tmp_path, monkeypatch):
    monkeypatch.delenv("VENOM_MODEL", raising=False)
    cfg = load_config(tmp_path / "missing.yaml")
    assert isinstance(cfg, Config)
    assert cfg.llm.provider == "ollama"
    assert cfg.llm.model == "qwen3.5:2b-q4_K_M"
    assert cfg.memory.history_limit == 20
    assert cfg.source == ""
    assert cfg.tools.email.address == ""
    assert cfg.tools.calendar.caldav_url == ""


def test_yaml_override_keeps_nested_defaults(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text(
        "owner_name: Carlos\nllm:\n  model: test:1b\n  temperature: 0.1\n",
        encoding="utf-8",
    )
    cfg = load_config(path)
    assert cfg.owner_name == "Carlos"
    assert cfg.llm.model == "test:1b"
    assert cfg.llm.temperature == 0.1
    assert cfg.llm.base_url == "http://127.0.0.1:11434"
    assert cfg.source == str(path)


def test_init_config(tmp_path):
    path = tmp_path / "venom" / "config.yaml"
    target, created = init_config(path)
    assert created is True
    assert target == path
    assert path.is_file()
    assert "llm:" in path.read_text(encoding="utf-8")

    _target, created_again = init_config(path)
    assert created_again is False


def test_env_override(tmp_path, monkeypatch):
    monkeypatch.setenv("VENOM_MODEL", "override:1b")
    cfg = load_config(tmp_path / "missing.yaml")
    assert cfg.llm.model == "override:1b"
