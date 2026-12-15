"""Tests des fournisseurs LLM, du catalogue et des clés API."""

import httpx
import pytest

from venom.config import LLMConfig
from venom.llm import build_llm
from venom.llm.catalog import (
    canonical_provider,
    default_model,
    list_model_infos,
    list_models,
    preset_for,
)
from venom.llm.openai_compat import OpenAICompatLLM


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("OpenAI", "openai"),
        ("openai-compatible", "custom"),
        ("vllm", "custom"),
        ("local", "ollama"),
        ("groq", "groq"),
    ],
)
def test_canonical_provider(raw, expected):
    assert canonical_provider(raw) == expected


def test_presets_and_defaults():
    preset = preset_for("openrouter")
    assert preset is not None
    assert preset.base_url.startswith("https://openrouter.ai")
    assert preset.requires_key is True
    assert default_model("groq") == "openai/gpt-oss-20b"
    assert default_model("groq") in preset_for("groq").preferred_models
    assert preset_for("ollama").requires_key is False


def test_list_models_openai_compatible(monkeypatch):
    seen = {}

    def fake_get(url, headers=None, timeout=None):
        seen["url"] = url
        seen["headers"] = headers
        request = httpx.Request("GET", url)
        return httpx.Response(
            200,
            request=request,
            json={"data": [{"id": "model-b"}, {"id": "model-a"}]},
        )

    monkeypatch.setattr(httpx, "get", fake_get)
    models = list_models("openrouter", "https://example.test/v1", "secret")
    assert models == ["model-a", "model-b"]
    assert seen["url"] == "https://example.test/v1/models"
    assert seen["headers"]["Authorization"] == "Bearer secret"


def test_list_models_ollama(monkeypatch):
    def fake_get(url, timeout=None):
        request = httpx.Request("GET", url)
        return httpx.Response(
            200,
            request=request,
            json={"models": [{"name": "qwen"}, {"name": "llama"}]},
        )

    monkeypatch.setattr(httpx, "get", fake_get)
    assert list_models("ollama", "http://127.0.0.1:11434") == ["llama", "qwen"]


def test_list_model_infos_exposes_tool_support(monkeypatch):
    def fake_get(url, headers=None, timeout=None):
        request = httpx.Request("GET", url)
        return httpx.Response(
            200,
            request=request,
            json={
                "data": [
                    {
                        "id": "openai/gpt-oss-20b",
                        "supported_features": ["tools", "json_mode"],
                    },
                    {"id": "allam-2-7b", "supported_features": ["json_mode"]},
                    {
                        "id": "modele-parametres-objets",
                        "supported_parameters": [{"name": "tools"}],
                    },
                    {"id": "modele-sans-metadonnees"},
                ]
            },
        )

    monkeypatch.setattr(httpx, "get", fake_get)
    infos = list_model_infos("groq", "https://example.test/v1", "secret")
    by_name = {info.name: info.supports_tools for info in infos}
    assert by_name["openai/gpt-oss-20b"] is True
    assert by_name["allam-2-7b"] is False
    assert by_name["modele-parametres-objets"] is True
    assert by_name["modele-sans-metadonnees"] is None


def test_tool_calling_unsupported_retries_without_tools(monkeypatch):
    payloads = []

    def fake_post(url, json=None, headers=None, timeout=None):
        payloads.append(dict(json or {}))
        request = httpx.Request("POST", url)
        if len(payloads) == 1:
            return httpx.Response(
                400,
                request=request,
                json={
                    "error": {
                        "message": "`tool calling` is not supported with this model"
                    }
                },
            )
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": "Bonjour"}}]},
        )

    monkeypatch.setattr(httpx, "post", fake_post)
    llm = OpenAICompatLLM(
        LLMConfig(
            provider="custom",
            base_url="https://example.test/v1",
            model="sans-outils",
            api_key_env="",
        )
    )
    tools = [{"type": "function", "function": {"name": "date"}}]
    response = llm.chat([], tools=tools)
    assert response.content == "Bonjour"
    assert "tools" in payloads[0]
    assert "tools" not in payloads[1]

    llm.chat([], tools=tools)
    assert "tools" not in payloads[2]


def test_openai_key_from_keyring(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(
        "venom.secrets.get_api_key", lambda provider: "keyring-secret"
    )
    cfg = LLMConfig(provider="openrouter", model="test/model")
    llm = build_llm(cfg)
    assert isinstance(llm, OpenAICompatLLM)
    assert llm._api_key() == "keyring-secret"
    assert llm.base_url.startswith("https://openrouter.ai")


def test_openai_missing_key_message(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr("venom.secrets.get_api_key", lambda provider: None)
    llm = OpenAICompatLLM(LLMConfig(provider="openrouter", model="test/model"))
    with pytest.raises(Exception, match="Clé API manquante"):
        llm._api_key()


def test_custom_provider_without_key(monkeypatch):
    monkeypatch.setattr("venom.secrets.get_api_key", lambda provider: None)
    llm = OpenAICompatLLM(
        LLMConfig(
            provider="custom",
            base_url="http://127.0.0.1:8000/v1",
            model="local",
            api_key_env="",
        )
    )
    assert llm._api_key() == ""
