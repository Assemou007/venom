"""Tests du mot de réveil, sans modèle ni micro."""

from __future__ import annotations

import locale
from pathlib import Path

import pytest

from venom.config import VoiceConfig
from venom.voice import wake
from venom.voice.wake import (
    VoskWakeWord,
    WakeError,
    _find_span,
    build_wake_word,
    normalize_text,
    phrase_variants,
    vosk_model_ready,
)


def test_force_c_numeric_locale_for_vosk() -> None:
    previous = locale.setlocale(locale.LC_NUMERIC)
    try:
        try:
            locale.setlocale(locale.LC_NUMERIC, "fr_FR.UTF-8")
        except locale.Error:
            pytest.skip("locale fr_FR indisponible")
        wake.force_c_numeric_locale()
        assert locale.setlocale(locale.LC_NUMERIC) == "C"
    finally:
        locale.setlocale(locale.LC_NUMERIC, previous)


def test_parse_result_ignores_malformed_json() -> None:
    assert wake._parse_result('{"text": "hey",}') == {}
    assert wake._parse_result('{"text": "hey venom"}') == {"text": "hey venom"}


def test_parse_result_accepts_french_decimal_comma() -> None:
    raw = '{\n  "result" : [{\n      "conf" : 0,985600\n    }],\n  "text" : "hey venom"\n}'
    assert wake._parse_result(raw)["text"] == "hey venom"


def test_normalize_text_removes_accents_and_punctuation() -> None:
    assert normalize_text("  Hé, Venom ! ") == "he venom"
    assert normalize_text("L’HEURE, s’il te plaît.") == "l heure s il te plait"
    assert normalize_text("") == ""


def test_phrase_variants_cover_common_mishearings() -> None:
    variants = phrase_variants(["Hey Venom", "Venin"])
    assert "hey venom" in variants
    assert "he venom" in variants
    assert "et venom" in variants
    assert "hey venin" in variants
    assert "venin" in variants


def test_find_span_tolerates_one_typo_on_long_words() -> None:
    assert _find_span(["salut", "he", "venom", "comment"], ["he", "venom"]) == 1
    assert _find_span(["salut", "hey", "venon"], ["hey", "venom"]) == 1
    assert _find_span(["salut", "bonjour", "venom"], ["hey", "venom"]) is None
    assert _find_span([], ["hey", "venom"]) is None


def test_find_span_does_not_match_short_partial_words() -> None:
    assert _find_span(["he"], ["hey"]) is None
    assert _find_span(["veni"], ["venom"]) is None


def test_vosk_model_ready_checks_layout(tmp_path: Path) -> None:
    assert not vosk_model_ready(tmp_path)
    (tmp_path / "am").mkdir()
    (tmp_path / "graph").mkdir()
    assert vosk_model_ready(tmp_path)


def test_build_wake_word_disabled_returns_none() -> None:
    for engine in ("off", "none", "disabled", ""):
        cfg = VoiceConfig(wake_engine=engine)
        assert build_wake_word(cfg) is None


def test_build_wake_word_rejects_unknown_engine() -> None:
    with pytest.raises(WakeError, match="inconnu"):
        build_wake_word(VoiceConfig(wake_engine="magic"))


def test_missing_model_has_actionable_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wake.importlib.util, "find_spec", lambda _name: object())
    cfg = VoiceConfig(wakeword_model=str(tmp_path / "absent"))
    with pytest.raises(WakeError, match="wake-setup"):
        VoskWakeWord(cfg)
