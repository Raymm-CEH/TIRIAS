import tempfile
import unittest
from pathlib import Path

import pytest

from main import TIRIASCore
from tirias.intent import looks_like_question, warm_up


@pytest.mark.parametrize("text", [
    "who is the president of france", "What's a hash table", "how do magnets work", "explain recursion",
    "tell me about volcanoes", "Why is the sky blue?", "do you know my name", "is it going to rain",
])
def test_questions_are_recognised(text):
    assert looks_like_question(text)


@pytest.mark.parametrize("text", [
    "it's too dark in here", "make it louder", "however loud it is", "I want to browse the web", "", None,
])
def test_requests_are_not_questions(text):
    assert not looks_like_question(text)


def test_warm_up_loads_the_model(monkeypatch):
    calls = []

    class FakeClient:
        def __init__(self, **kwargs):
            calls.append(("init", kwargs))

        def chat(self, **kwargs):
            calls.append(("chat", kwargs))

    monkeypatch.setattr("ollama.Client", FakeClient)
    monkeypatch.delenv("TIRIAS_WARMUP", raising=False)
    monkeypatch.setenv("TIRIAS_KEEP_ALIVE", "20m")
    assert warm_up("m") is True
    chat = [c for c in calls if c[0] == "chat"][0][1]
    assert chat["model"] == "m" and chat["keep_alive"] == "20m" and chat["messages"] == []


def test_warm_up_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("TIRIAS_WARMUP", "0")
    assert warm_up("m") is False


def test_warm_up_never_raises(monkeypatch):
    class Broken:
        def __init__(self, **kwargs):
            raise ConnectionError("down")

    monkeypatch.setattr("ollama.Client", Broken)
    monkeypatch.delenv("TIRIAS_WARMUP", raising=False)
    assert warm_up("m") is False


class QuietSpeech:
    available = True
    enabled = False

    def enable(self):
        return False

    def disable(self):
        pass

    def speak(self, text):
        return False


class QuietVoice:
    ready = True
    max_seconds = 10

    def status(self):
        return "test"


class RecordingRouter:
    def __init__(self):
        self.calls = []

    def propose(self, text):
        self.calls.append(text)
        return None


class QuestionRoutingTests(unittest.TestCase):
    def make(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        router = RecordingRouter()
        core = TIRIASCore(home=home, audit_path=home / "audit.log", speech=QuietSpeech(),
                          voice_input=QuietVoice(), intent_router=router)
        return core, router

    def test_questions_skip_the_model_router(self):
        core, router = self.make()
        core.handle_command("who is the president of france")
        self.assertEqual(router.calls, [])

    def test_requests_still_reach_the_model_router(self):
        core, router = self.make()
        core.handle_command("it is too dark in here")
        self.assertEqual(router.calls, ["it is too dark in here"])
