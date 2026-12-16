"""Tests des intentions de session."""

import pytest

from venom.voice.intents import detect_session_intent, normalize, session_response


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("au revoir", "hide"),
        ("Au revoir, Venom.", "hide"),
        ("bonne nuit", "hide"),
        ("Tu peux partir", "hide"),
        ("venom, tu peux te retirer", "hide"),
        ("à plus", "hide"),
        ("Mets-toi en veille", "hide"),
        ("venom, mets-toi en veille", "hide"),
        ("Mais toi en veille", "hide"),
        ("Mette-toi en veille", "hide"),
        ("va en veille", "hide"),
        ("quitte venom", "quit"),
        ("Quitte-toi ?", None),
        ("Arrête-toi", "quit"),
        ("ferme Venom", "quit"),
        ("éteins-toi", "quit"),
    ],
)
def test_detect_session_intent(text, expected):
    assert detect_session_intent(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "",
        "comment quitter venom",
        "comment fermer la fenêtre",
        "comment te mettre en veille",
        "au revoir est une formule",
        "quitte la pièce",
        "parle-moi de Jarvis",
    ],
)
def test_does_not_match_questions_or_long_sentences(text):
    assert detect_session_intent(text) is None


def test_normalize():
    assert normalize("  Hé, Venom !  ") == "he venom"
    assert normalize("ARRÊTE-TOI") == "arrete toi"


def test_session_response():
    assert session_response("hide") == "À bientôt."
    assert session_response("quit").startswith("Je m'arrête")
    assert session_response("unknown") == ""
