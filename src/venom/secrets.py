"""Clés API dans le trousseau système, jamais dans le YAML."""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

SERVICE = "venom"


def secret_name(provider: str) -> str:
    return f"llm:{provider.strip().lower()}"


def _keyring():
    try:
        import keyring

        return keyring
    except ImportError:
        return None


def keyring_available() -> bool:
    keyring = _keyring()
    if keyring is None:
        return False
    try:
        backend = keyring.get_keyring()
        name = type(backend).__name__.lower()
        # Le backend « fail » de keyring ne stocke rien.
        return "fail" not in name and "null" not in name
    except Exception:  # noqa: BLE001 - dépend de la session desktop
        return False


def get_api_key(provider: str) -> str | None:
    keyring = _keyring()
    if keyring is None:
        return None
    try:
        value = keyring.get_password(SERVICE, secret_name(provider))
    except Exception as exc:  # noqa: BLE001 - trousseau indisponible
        logger.debug("Lecture du trousseau impossible : %s", exc)
        return None
    return value.strip() if value and value.strip() else None


def set_api_key(provider: str, value: str) -> bool:
    keyring = _keyring()
    if keyring is None:
        return False
    try:
        keyring.set_password(SERVICE, secret_name(provider), value.strip())
        return True
    except Exception as exc:  # noqa: BLE001 - trousseau indisponible
        logger.warning("Écriture dans le trousseau impossible : %s", exc)
        return False


def delete_api_key(provider: str) -> bool:
    keyring = _keyring()
    if keyring is None:
        return False
    try:
        keyring.delete_password(SERVICE, secret_name(provider))
        return True
    except Exception:  # noqa: BLE001 - absent ou trousseau indisponible
        return False
