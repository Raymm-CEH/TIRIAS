from collections import deque
from types import SimpleNamespace

import numpy as np
import pytest

from tirias.listening import (FRAME, Endpointer, Listener, ListenSettings, NoiseFloor, Transcript,
                              classify_answer, judge_transcript, rms, settings_for,
                              strip_wake_phrase, transcript_from_segments)

SILENCE = np.zeros(FRAME, dtype=np.int16)
SPEECH = np.full(FRAME, 3000, dtype=np.int16)


def test_rms():
    assert rms(SILENCE) == 0.0
    assert rms(SPEECH) == pytest.approx(3000)
    assert rms([]) == 0.0
    assert rms(None) == 0.0


def test_noise_floor_and_threshold():
    quiet = NoiseFloor(minimum=150)
    for _ in range(10):
        quiet.update(10)
    assert quiet.threshold == 150
    noisy = NoiseFloor(minimum=150)
    for _ in range(10):
        noisy.update(100)
    assert noisy.threshold == 300
    mixed = NoiseFloor(minimum=150)
    for level in [10] * 8 + [5000] * 2:
        mixed.update(level)
    assert mixed.floor == 10
    assert NoiseFloor().floor == 0.0


def test_endpointer_finishes_after_speech_then_silence():
    ep = Endpointer(start_timeout=4, silence_ms=900, max_seconds=12)
    assert [ep.feed(3000, 300) for _ in range(3)] == ["continue"] * 3
    assert [ep.feed(0, 300) for _ in range(11)] == ["continue"] * 11
    assert ep.feed(0, 300) == "done"


def test_endpointer_gives_up_when_nobody_speaks():
    ep = Endpointer(start_timeout=4)
    assert [ep.feed(0, 300) for _ in range(49)] == ["continue"] * 49
    assert ep.feed(0, 300) == "nothing"


def test_a_single_loud_blip_is_not_speech():
    ep = Endpointer(start_timeout=4)
    assert ep.feed(3000, 300) == "continue"
    assert ep.feed(0, 300) == "continue"
    assert ep.started is False


def test_endpointer_caps_long_speech():
    ep = Endpointer(start_timeout=4, silence_ms=900, max_seconds=2)
    states = [ep.feed(3000, 300) for _ in range(25)]
    assert states[-2] == "continue" and states[-1] == "done"


@pytest.mark.parametrize("text,expected", [
    ("Hey Jarvis, open settings.", "open settings."),
    ("Jarvis turn the volume up", "turn the volume up"),
    ("okay jarvis", ""),
    ("hey jarvis hey jarvis lock the screen", "lock the screen"),
    ("open settings", "open settings"),
    ("hey there", "hey there"),
    ("", ""),
    (None, ""),
])
def test_strip_wake_phrase(text, expected):
    assert strip_wake_phrase(text) == expected


def test_transcript_from_segments():
    segments = [SimpleNamespace(text=" turn the", avg_logprob=-0.2, no_speech_prob=0.1),
                SimpleNamespace(text=" volume up", avg_logprob=-0.4, no_speech_prob=0.3)]
    transcript = transcript_from_segments(segments, 2.0)
    assert transcript.text == "turn the volume up"
    assert transcript.logprob == pytest.approx(-0.3)
    assert transcript.no_speech == pytest.approx(0.3)
    assert transcript_from_segments([]).text == ""


@pytest.mark.parametrize("text,logprob,no_speech,accepted", [
    ("turn the volume up", -0.3, 0.01, True),
    ("volume up", -0.5, 0.8, True),
    ("", -0.2, 0.0, False),
    ("Thank you.", -0.2, 0.1, False),
    ("you", -0.2, 0.1, False),
    ("volume up", -2.0, 0.1, False),
    ("hmm", -0.9, 0.8, False),
])
def test_judge_transcript(text, logprob, no_speech, accepted):
    assert judge_transcript(Transcript(text, logprob, no_speech))[0] is accepted


@pytest.mark.parametrize("text,verdict", [
    ("Yes.", "yes"), ("yeah", "yes"), ("Sure", "yes"), ("go ahead", "yes"),
    ("No", "no"), ("cancel", "no"), ("never mind", "no"), ("Nope.", "no"),
    ("volume up", "other"), ("", "other"), ("yes no", "other"), ("maybe", "other"),
])
def test_classify_answer(text, verdict):
    assert classify_answer(text) == verdict


def test_classify_answer_accepts_extra_words():
    assert classify_answer("affirmative please", extra_yes=["affirmative please"]) == "yes"


def test_settings_for():
    assert (settings_for("high").threshold, settings_for("high").frames) == (0.4, 2)
    assert (settings_for("low").threshold, settings_for("low").frames) == (0.65, 3)
    assert settings_for("weird").threshold == 0.5
    custom = settings_for("normal", threshold=0.45, follow_up=None, dry_run=True)
    assert custom.threshold == 0.45 and custom.follow_up == 0.0 and custom.dry_run is True


class FakeStream:
    def __init__(self, frames):
        self.frames = deque(frames)

    def read_frame(self):
        if not self.frames:
            raise EOFError
        return self.frames.popleft()

    def flush(self):
        pass


class FakeDetector:
    def __init__(self, scores):
        self.scores = deque(scores)
        self.resets = 0

    def score(self, frame):
        return self.scores.popleft() if self.scores else 0.0

    def reset(self):
        self.resets += 1


class FakeTranscriber:
    def __init__(self, *results):
        self.results = deque(results)
        self.audio = []

    def transcribe(self, audio):
        self.audio.append(audio)
        return self.results.popleft()


class FakeCues:
    def __init__(self, plays_sound=False):
        self.plays_sound = plays_sound
        self.events = []

    def wake(self):
        self.events.append("wake")

    def prompt(self):
        self.events.append("prompt")

    def giveup(self):
        self.events.append("giveup")


class FakeCore:
    def __init__(self):
        self.commands, self.spoken, self.audits = [], [], []
        self.pending = None

    def handle_command(self, text):
        self.commands.append(text)
        if text == "close this window":
            self.pending = ("gateway", {})
            return True, "Close the window 'Notes'?"
        if text == "yes":
            self.pending = None
            return True, "Closed."
        if text == "cancel":
            self.pending = None
            return True, "Cancelled."
        if text == "goodbye":
            return False, "Goodbye."
        return True, f"ok {text}"

    def speak_response(self, text):
        self.spoken.append(text)
        return True

    def audit(self, event):
        self.audits.append(event)


def heard(text, logprob=-0.3, no_speech=0.05):
    return Transcript(text, logprob, no_speech, 2.0)


def utterance():
    return [SPEECH] * 3 + [SILENCE] * 14


WAKE = [SILENCE, SILENCE]


def make(frames, scores, transcripts, plays_sound=False, **overrides):
    core, cues = FakeCore(), FakeCues(plays_sound)
    stream, detector = FakeStream(frames), FakeDetector(scores)
    transcriber = FakeTranscriber(*transcripts)
    listener = Listener(core, stream, detector, transcriber, ListenSettings(**overrides),
                        dispatch=lambda c, t: c.handle_command(t), cues=cues,
                        sleep=lambda s: None, log=lambda m: None)
    return listener, core, stream, detector, transcriber, cues


def test_wake_then_command_runs_through_the_router():
    listener, core, stream, detector, transcriber, cues = make(
        WAKE + utterance(), [0.9, 0.9], [heard("Jarvis, turn the volume up")])
    assert listener.run() == 0
    assert core.commands == ["turn the volume up"]
    assert core.spoken == ["ok turn the volume up"]
    assert len(transcriber.audio[0]) == 17 * FRAME      # 2 pre-roll frames + 15 captured
    assert detector.resets == 1
    assert cues.events == ["wake"]


def test_a_chime_clears_the_pre_roll():
    listener, core, stream, detector, transcriber, cues = make(
        WAKE + utterance(), [0.9, 0.9], [heard("volume up")], plays_sound=True)
    listener.run()
    assert len(transcriber.audio[0]) == 15 * FRAME
    assert core.commands == ["volume up"]


def test_silence_after_the_wake_word_gives_up():
    listener, core, stream, detector, transcriber, cues = make(
        WAKE + [SILENCE] * 60, [0.9, 0.9], [])
    listener.run()
    assert core.commands == [] and transcriber.audio == []
    assert cues.events == ["wake", "giveup"]


def test_low_confidence_speech_is_ignored():
    listener, core, *_rest, cues = make(
        WAKE + utterance(), [0.9, 0.9], [heard("volume up", logprob=-2.0)])
    listener.run()
    assert core.commands == []
    assert cues.events == ["wake", "giveup"]


def test_only_the_wake_word_is_not_a_command():
    listener, core, *_rest, cues = make(WAKE + utterance(), [0.9, 0.9], [heard("Hey Jarvis.")])
    listener.run()
    assert core.commands == []
    assert cues.events == ["wake", "giveup"]


def test_dry_run_hears_but_does_nothing():
    listener, core, stream, detector, transcriber, cues = make(
        WAKE + utterance(), [0.9, 0.9], [heard("volume up")], dry_run=True)
    listener.run()
    assert core.commands == [] and core.spoken == []
    assert len(transcriber.audio) == 1
    assert cues.events == ["wake"]


def test_goodbye_stops_the_loop():
    listener, core, stream, *_rest = make(WAKE + utterance(), [0.9, 0.9], [heard("goodbye")])
    assert listener.run() == 0
    assert core.spoken == ["Goodbye."]
    assert len(stream.frames) == 2


def test_noise_and_blips_do_not_wake_her():
    listener, core, stream, detector, transcriber, cues = make(
        [SILENCE] * 10, [0.3] * 10, [])
    listener.run()
    blip, core2, _s, _d, transcriber2, _c = make([SILENCE] * 4, [0.9, 0.0, 0.9, 0.0], [])
    blip.run()
    assert core.commands == [] and core2.commands == []
    assert transcriber.audio == [] and transcriber2.audio == []


def test_confirmation_yes_is_heard_without_the_wake_word():
    listener, core, stream, detector, transcriber, cues = make(
        WAKE + utterance() + utterance(), [0.9, 0.9],
        [heard("close this window"), heard("Yes.")])
    listener.run()
    assert core.commands == ["close this window", "yes"]
    assert core.pending is None
    assert core.spoken == ["Close the window 'Notes'?", "Closed."]
    assert cues.events == ["wake", "prompt"]


def test_confirmation_cancel_word():
    listener, core, *_rest = make(
        WAKE + utterance() + utterance(), [0.9, 0.9],
        [heard("close this window"), heard("cancel")])
    listener.run()
    assert core.commands == ["close this window", "cancel"]
    assert core.pending is None


def test_an_unclear_answer_cancels_instead_of_running_anything():
    listener, core, stream, detector, transcriber, cues = make(
        WAKE + utterance() + utterance(), [0.9, 0.9],
        [heard("close this window"), heard("volume up")])
    listener.run()
    assert core.commands == ["close this window"]
    assert core.pending is None
    assert "cancelled_pending_action" in core.audits
    assert core.spoken[-1] == "I didn't hear a yes, so I cancelled it."
    assert cues.events == ["wake", "prompt", "giveup"]


def test_no_answer_cancels():
    listener, core, *_rest, cues = make(
        WAKE + utterance() + [SILENCE] * 80, [0.9, 0.9], [heard("close this window")])
    listener.run()
    assert core.commands == ["close this window"]
    assert core.pending is None
    assert core.spoken[-1] == "I didn't hear an answer, so I cancelled it."


def test_follow_up_command_needs_no_wake_word():
    listener, core, *_rest = make(
        WAKE + utterance() + utterance(), [0.9, 0.9],
        [heard("volume up"), heard("pause")], follow_up=6.0)
    listener.run()
    assert core.commands == ["volume up", "pause"]


def test_spoken_goodbye_does_not_stop_the_listener_when_disabled():
    core, cues = FakeCore(), FakeCues()
    listener = Listener(core, FakeStream(WAKE + utterance()), FakeDetector([0.9, 0.9]),
                        FakeTranscriber(heard("Goodbye.")), ListenSettings(),
                        dispatch=lambda c, t: c.handle_command(t), cues=cues,
                        sleep=lambda s: None, log=lambda m: None, voice_quit=False)
    assert listener.run() == 0
    assert core.commands == []
    assert core.spoken == ["I'll keep listening. To switch me off, run the stop script."]
