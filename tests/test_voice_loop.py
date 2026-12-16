"""Tests de la boucle vocale sans micro : intentions et états."""

import venom.voice.loop as loop_module
from venom.config import Config
from venom.voice.loop import VoiceLoop


class FakeEvents:
    def __init__(self):
        self.states = []
        self.audio_frames = []
        self.transcripts = []
        self.answers = []

    def state(self, state, detail=""):
        self.states.append((state, detail))

    def audio(self, level, tone):
        self.audio_frames.append((level, tone))

    def transcript(self, text):
        self.transcripts.append(text)

    def answer(self, text):
        self.answers.append(text)


class FakeSTT:
    def __init__(self, text):
        self.text = text

    def transcribe(self, audio):
        return self.text


class SequenceSTT:
    def __init__(self, texts):
        self.texts = iter(texts)

    def transcribe(self, audio):
        return next(self.texts)


class FakeWake:
    def __init__(self):
        self.calls = 0

    def wait(self, on_frame=None):
        self.calls += 1
        return True


class FakeAgent:
    def __init__(self):
        self.calls = []

    def run(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return "Réponse de test."


class FakeTTS:
    def __init__(self):
        self.spoken = []

    def speak(self, text, on_frame=None):
        self.spoken.append(text)


def make_loop(text, action_callback=None):
    events = FakeEvents()
    agent = FakeAgent()
    tts = FakeTTS()
    loop = VoiceLoop(
        Config(),
        agent,
        FakeSTT(text),
        tts,
        events=events,
        action_callback=action_callback,
        terminal=False,
    )
    return loop, events, agent, tts


def test_hide_intent_speaks_and_does_not_call_agent():
    actions = []
    loop, events, agent, tts = make_loop("Au revoir, Venom.", actions.append)
    loop._handle_audio(object())

    assert actions == ["hide"]
    assert events.transcripts == ["Au revoir, Venom."]
    assert events.answers == ["À bientôt."]
    assert tts.spoken == ["À bientôt."]
    assert agent.calls == []
    assert loop._stop.is_set() is False


def test_quit_intent_requests_stop():
    actions = []
    loop, events, agent, tts = make_loop("quitte venom", actions.append)
    loop._handle_audio(object())

    assert actions == ["quit"]
    assert loop._stop.is_set() is True
    assert agent.calls == []


def test_normal_speech_goes_through_agent():
    loop, events, agent, tts = make_loop("Quelle heure est-il ?")
    loop._handle_audio(object())

    assert len(agent.calls) == 1
    assert agent.calls[0][0][0] == "Quelle heure est-il ?"
    assert events.answers == ["Réponse de test."]
    assert tts.spoken == ["Réponse de test."]
    assert loop._stop.is_set() is False


def test_conversation_continues_without_second_wake_word(monkeypatch):
    actions = []
    events = FakeEvents()
    agent = FakeAgent()
    tts = FakeTTS()
    wake = FakeWake()
    loop = None

    def on_action(action):
        actions.append(action)
        assert loop is not None
        loop.stop()

    loop = VoiceLoop(
        Config(),
        agent,
        SequenceSTT(["Quelle heure est-il ?", "mets-toi en veille"]),
        tts,
        wake=wake,
        events=events,
        action_callback=on_action,
        terminal=False,
    )
    monkeypatch.setattr(
        loop_module,
        "record_until_silence",
        lambda cfg, on_frame=None: [0.1],
    )
    monkeypatch.setattr(loop_module, "play_chime", lambda *args, **kwargs: None)

    loop.run()

    assert wake.calls == 1
    assert len(agent.calls) == 1
    assert actions == ["hide"]
    assert events.transcripts == ["Quelle heure est-il ?", "mets-toi en veille"]
    assert events.answers == ["Réponse de test.", "À bientôt."]
