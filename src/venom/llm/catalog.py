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
    preferred_models: tuple[str, ...] = ()


@dataclass(frozen=True)
class ModelInfo:
    """Modèle exposé par un fournisseur et capacités qu'il déclare."""

    name: str
    features: frozenset[str] | None = None

    @property
    def supports_tools(self) -> bool | None:
        """True/False si le fournisseur documente les outils, sinon None."""
        if self.features is None:
            return None
        return "tools" in self.features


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
        hint="Accès à de nombreux modèles (GPT, Claude, Gemini…) avec une seule clé. Le prompt sort de la machine.",
    ),
    "groq": ProviderPreset(
        key="groq",
        label="Groq (en ligne, très rapide)",
        base_url="https://api.groq.com/openai/v1",
        api_key_env="GROQ_API_KEY",
        requires_key=True,
        hint="Latence faible sur les modèles Llama. Le prompt sort de la machine.",
        preferred_models=(
            "openai/gpt-oss-20b",
            "qwen/qwen3.8-27b",
            "llama-3.3-70b-versatile",
            "llama-3.1-8b-instant",
        ),
    ),
    "openai": ProviderPreset(
        key="openai",
        label="OpenAI (en ligne)",
        base_url="https://api.openai.com/v1",
        api_key_env="OPENAI_API_KEY",
        requires_key=True,
        hint="Modèles GPT. Clé API facturée à l'usage ; ChatGPT Plus ne donne pas de clé API. Le prompt sort de la machine.",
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
    "groq": "openai/gpt-oss-20b",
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


def list_model_infos(
    provider: str,
    base_url: str,
    api_key: str | None = None,
    timeout: float = 12.0,
) -> list[ModelInfo]:
    """Liste les modèles et leurs capacités déclarées, si disponibles."""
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
                (
                    ModelInfo(model["name"])
                    for model in data.get("models", [])
                    if model.get("name")
                ),
                key=lambda info: info.name,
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
        infos: list[ModelInfo] = []
        for item in items:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            raw_features = item.get("supported_features")
            if raw_features is None:
                raw_features = item.get("supported_parameters")
            features = (
                frozenset(
                    str(feature.get("name") if isinstance(feature, dict) else feature)
                    for feature in raw_features
                )
                if isinstance(raw_features, list)
                else None
            )
            infos.append(ModelInfo(str(item["id"]), features))
        return sorted(infos, key=lambda info: info.name)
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


def list_models(
    provider: str,
    base_url: str,
    api_key: str | None = None,
    timeout: float = 12.0,
) -> list[str]:
    """Liste les noms de modèles du fournisseur, ou lève une erreur lisible."""
    return [
        info.name
        for info in list_model_infos(provider, base_url, api_key, timeout=timeout)
    ]


def provider_from_config(cfg: LLMConfig) -> ProviderPreset | None:
    return preset_for(cfg.provider)
