"""Tests de découpage TTS et des alias Whisper."""

from venom.config import STTConfig
from venom.voice.stt import INITIAL_PROMPT, MODEL_ALIASES, WhisperSTT
from venom.voice.tts import split_sentences


def test_split_sentences_keeps_short_replies_together():
    assert split_sentences("Bonjour. Comment vas-tu ?") == [
        "Bonjour.",
        "Comment vas-tu ?",
    ]
    assert split_sentences("") == []


def test_split_sentences_limits_long_paragraphs():
    chunks = split_sentences("mot " * 100, max_chars=60)
    assert chunks
    assert all(len(chunk) <= 60 for chunk in chunks)
    assert " ".join(chunks).replace(" ", "") == ("mot " * 100).replace(" ", "")


def test_french_base_alias_resolves():
    stt = WhisperSTT(STTConfig(model="base-fr"))
    assert stt.model_name() == MODEL_ALIASES["base-fr"]
    assert WhisperSTT(STTConfig(model="small")).model_name() == "small"


class _FakeSegment:
    text = " Mets-toi en veille. "


class _FakeModel:
    def __init__(self):
        self.kwargs = None

    def transcribe(self, audio, **kwargs):
        self.kwargs = kwargs
        return [_FakeSegment()], None


def test_transcribe_biases_commands_and_strips_text():
    stt = WhisperSTT(STTConfig(model="base-fr"))
    model = _FakeModel()
    stt._model = model
    assert stt.transcribe([0.0, 0.1]) == "Mets-toi en veille."
    assert model.kwargs["initial_prompt"] == INITIAL_PROMPT
    assert model.kwargs["beam_size"] == 1
    assert model.kwargs["condition_on_previous_text"] is False
