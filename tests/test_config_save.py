"""Tests de sauvegarde de configuration et du démarrage automatique."""

import os

import yaml

from venom import autostart
from venom.config import Config, load_config, save_config


def test_save_config_roundtrip_and_permissions(tmp_path):
    path = tmp_path / "venom" / "config.yaml"
    cfg = Config(owner_name="Carlos")
    cfg.llm.provider = "openrouter"
    cfg.llm.model = "test/model"
    cfg.llm.base_url = "https://openrouter.ai/api/v1"

    assert save_config(cfg, path) == path
    assert cfg.source == str(path)
    assert oct(path.stat().st_mode & 0o777) == "0o600"

    reloaded = load_config(path)
    assert reloaded.owner_name == "Carlos"
    assert reloaded.llm.provider == "openrouter"
    assert reloaded.llm.model == "test/model"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert "api_key" not in data["llm"]
    assert data["llm"]["api_key_env"] == "VENOM_LLM_API_KEY"


def test_autostart_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("VENOM_APP_EXEC", "/opt/venom/venom-app")

    assert autostart.is_enabled() is False
    path = autostart.enable_autostart()
    assert path.is_file()
    assert autostart.is_enabled() is True
    content = path.read_text(encoding="utf-8")
    assert "Exec=/opt/venom/venom-app --background" in content
    assert "X-GNOME-Autostart-enabled=true" in content
    assert autostart.disable_autostart() is True
    assert autostart.is_enabled() is False


def test_saved_yaml_keeps_nested_sections(tmp_path):
    path = tmp_path / "config.yaml"
    cfg = load_config(tmp_path / "missing.yaml")
    cfg.tools.email.address = "test@example.com"
    save_config(cfg, path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert data["tools"]["email"]["address"] == "test@example.com"
    assert "source" not in data
    assert os.path.isfile(path)
