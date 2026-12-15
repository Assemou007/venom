"""Fournisseurs LLM, URL par défaut et découverte des modèles."""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from venom.config import LLMConfig


@dataclass(frozen=True)
class ProviderPreset:
    key: str
    label: str
    base_url: str
    api_key_env: str
    requires_key: bool
    hint: str = ""


PRESETS: dict[str, ProviderPreset] = {
    "ollama": ProviderPreset(
        key="ollama",
        label="Ollama (local, gratuit)",
        base_url="http://127.0.0.1:11434",
        api_key_env="",
        requires_key=False,
        hint="Aucune donnée ne quitte la machine. Il faut Ollama et un modèle tiré.",
    ),
    "openrouter": ProviderPreset(
        key="openrouter",
        label="OpenRouter (multi-modèles en ligne)",
        base_url="https://openrouter.ai/api/v1",
        api_key_env="OPENROUTER_API_KEY",
        requires_key=True,
        hint="Accès à de nombreux modèles avec une seule clé. Le prompt sort de la machine.",
    ),
    "groq": ProviderPreset(
        key="groq",
        label="Groq (en ligne, très rapide)",
        base_url="https://api.groq.com/openai/v1",
        api_key_env="GROQ_API_KEY",
        requires_key=True,
        hint="Latence faible sur les modèles Llama. Le prompt sort de la machine.",
    ),
    "openai": ProviderPreset(
        key="openai",
        label="OpenAI (en ligne)",
        base_url="https://api.openai.com/v1",
        api_key_env="OPENAI_API_KEY",
        requires_key=True,
        hint="Modèles GPT. Le prompt sort de la machine.",
    ),
    "custom": ProviderPreset(
        key="custom",
        label="Compatible OpenAI (vLLM, LM Studio, autre)",
        base_url="",
        api_key_env="VENOM_LLM_API_KEY",
        requires_key=False,
        hint="Tout serveur exposant /v1/chat/completions.",
    ),
}

PROVIDER_ALIASES = {
    "openai-compatible": "custom",
    "compatible": "custom",
    "vllm": "custom",
    "lmstudio": "custom",
    "local": "ollama",
}

DEFAULT_MODELS = {
    "ollama": "qwen3.5:2b-q4_K_M",
    "openrouter": "openai/gpt-4o-mini",
    "groq": "llama-3.3-70b-versatile",
    "openai": "gpt-4o-mini",
    "custom": "",
}


def canonical_provider(provider: str) -> str:
    key = provider.strip().lower()
    return PROVIDER_ALIASES.get(key, key)


def preset_for(provider: str) -> ProviderPreset | None:
    return PRESETS.get(canonical_provider(provider))


def default_model(provider: str) -> str:
    return DEFAULT_MODELS.get(canonical_provider(provider), "")


def _headers(api_key: str | None) -> dict[str, str]:
    if not api_key:
        return {}
    return {"Authorization": f"Bearer {api_key}"}


def list_models(
    provider: str,
    base_url: str,
    api_key: str | None = None,
    timeout: float = 12.0,
) -> list[str]:
    """Liste les modèles du fournisseur, ou lève une erreur lisible."""
    provider = canonical_provider(provider)
    base = (base_url or (preset_for(provider).base_url if preset_for(provider) else "")).rstrip("/")
    if not base:
        raise ValueError("URL du fournisseur manquante.")
    try:
        if provider == "ollama":
            response = httpx.get(f"{base}/api/tags", timeout=timeout)
            response.raise_for_status()
            data = response.json()
            return sorted(
                model.get("name", "")
                for model in data.get("models", [])
                if model.get("name")
            )
        response = httpx.get(
            f"{base}/models",
            headers=_headers(api_key),
            timeout=timeout,
        )
        if response.status_code == 401:
            raise ValueError("Clé API refusée (401).")
        response.raise_for_status()
        data = response.json()
        items = data.get("data") if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise ValueError("Réponse inattendue : liste `data` absente.")
        return sorted(
            item.get("id", "")
            for item in items
            if isinstance(item, dict) and item.get("id")
        )
    except httpx.ConnectError as exc:
        raise ValueError(f"Fournisseur injoignable : {base}") from exc
    except httpx.TimeoutException as exc:
        raise ValueError(f"Fournisseur trop lent : {base}") from exc
    except httpx.HTTPStatusError as exc:
        raise ValueError(
            f"Erreur HTTP {exc.response.status_code} : {exc.response.text[:200]}"
        ) from exc
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001 - message utilisateur
        raise ValueError(f"Impossible de lister les modèles : {exc}") from exc


def provider_from_config(cfg: LLMConfig) -> ProviderPreset | None:
    return preset_for(cfg.provider)
