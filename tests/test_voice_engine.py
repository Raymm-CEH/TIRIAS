from pathlib import Path
from types import SimpleNamespace

import pytest

from main import SpeechOutput
from tirias.speech_piper import PiperSpeechOutput
from tirias.voice_engine import DEFAULTS, FALLBACK_VOICE, ButlerSpeech, load_config, make_speech


class FakeRunner:
    def __init__(self, piper_ok=True, player_ok=True, reject_flags=()):
        self.piper_ok, self.player_ok, self.reject_flags = piper_ok, player_ok, reject_flags
        self.calls, self.inputs = [], []

    def __call__(self, command, **kwargs):
        self.calls.append(command)
        if "piper" in command:
            self.inputs.append(kwargs.get("input"))
            flag = next((f for f in ("--length-scale", "--length_scale") if f in command), None)
            if not self.piper_ok or flag in self.reject_flags:
                return SimpleNamespace(returncode=2, stdout="", stderr="error: unrecognized arguments")
            Path(command[command.index("-f") + 1]).write_bytes(b"RIFF")
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        if self.player_ok:
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return SimpleNamespace(returncode=1, stdout="", stderr="device busy")


def which_for(*names):
    return lambda name: f"/usr/bin/{name}" if name in names else None


def make(tmp_path, runner, voices=("v",), config=None, espeak="", players=("paplay",)):
    for name in voices:
        (tmp_path / f"{name}.onnx").write_bytes(b"x")
    return ButlerSpeech(config=config or {"voice": "v", "speed": 1.0}, voice_dir=tmp_path,
                        runner=runner, which=which_for(*players),
                        log_path=tmp_path / "voice.log", binary=espeak)


def test_config_defaults_when_missing(tmp_path):
    assert load_config(tmp_path / "none.json") == DEFAULTS


def test_config_reads_voice_and_speed(tmp_path):
    (tmp_path / "c.json").write_text('{"voice": "en_GB-alan-medium", "speed": 1.2}')
    assert load_config(tmp_path / "c.json") == {"voice": "en_GB-alan-medium", "speed": 1.2, "style": "plain"}


@pytest.mark.parametrize("voice", ["../../etc/passwd", "a b", "", 5, "x" * 61])
def test_config_rejects_unsafe_voice_names(tmp_path, voice):
    import json
    (tmp_path / "c.json").write_text(json.dumps({"voice": voice}))
    assert load_config(tmp_path / "c.json")["voice"] == DEFAULTS["voice"]


@pytest.mark.parametrize("given,expected", [(5, 1.6), (0.1, 0.7), ("fast", 1.0), (True, 1.0)])
def test_config_clamps_speed(tmp_path, given, expected):
    import json
    (tmp_path / "c.json").write_text(json.dumps({"speed": given}))
    assert load_config(tmp_path / "c.json")["speed"] == expected


def test_config_bad_json(tmp_path):
    (tmp_path / "c.json").write_text("{nope")
    assert load_config(tmp_path / "c.json") == DEFAULTS


def test_speaks_through_piper_then_player(tmp_path):
    runner = FakeRunner()
    speech = make(tmp_path, runner)
    assert speech.speak("hello there") is True
    assert runner.calls[0][2:5] == ["piper", "-m", "v"]
    assert runner.calls[1][0] == "/usr/bin/paplay" and runner.calls[1][-1].endswith("reply.wav")
    assert speech.last_engine == "piper"
    assert "engine=piper voice=v" in (tmp_path / "voice.log").read_text()


def test_slower_speed_passes_the_length_flag(tmp_path):
    runner = FakeRunner()
    make(tmp_path, runner, config={"voice": "v", "speed": 1.15}).speak("hello")
    assert "--length-scale" in runner.calls[0] and "1.15" in runner.calls[0]


def test_other_flag_spelling_is_tried_and_remembered(tmp_path):
    runner = FakeRunner(reject_flags=("--length-scale",))
    speech = make(tmp_path, runner, config={"voice": "v", "speed": 1.15})
    assert speech.speak("hello") is True
    assert len(runner.calls) == 3 and "--length_scale" in runner.calls[1]
    assert speech.speak("again") is True
    assert len(runner.calls) == 5
    assert "--length_scale" in runner.calls[3] and "--length-scale" not in runner.calls[3]


def test_player_failure_falls_back_to_the_robot_voice(tmp_path, monkeypatch):
    spoken = []
    monkeypatch.setattr(SpeechOutput, "speak", lambda self, text: spoken.append(text) or True)
    speech = make(tmp_path, FakeRunner(player_ok=False), espeak="/fake/espeak-ng")
    assert speech.speak("hello") is True
    assert spoken == ["hello"] and speech.last_engine == "espeak"
    assert "player failed" in (tmp_path / "voice.log").read_text()


def test_piper_failure_without_robot_voice_returns_false(tmp_path):
    speech = make(tmp_path, FakeRunner(piper_ok=False))
    assert speech.speak("hello") is False
    assert speech.last_engine == "none"


def test_missing_voice_uses_the_fallback_voice(tmp_path):
    speech = make(tmp_path, FakeRunner(), voices=(FALLBACK_VOICE,), config={"voice": "missing", "speed": 1.0})
    assert speech.voice == FALLBACK_VOICE and speech.piper_ready


def test_no_voice_files_means_robot_only(tmp_path, monkeypatch):
    spoken = []
    monkeypatch.setattr(SpeechOutput, "speak", lambda self, text: spoken.append(text) or True)
    speech = make(tmp_path, FakeRunner(), voices=(), espeak="/fake/espeak-ng")
    assert speech.piper_ready is False
    assert speech.speak("hello") is True and spoken == ["hello"]


def test_disabled_is_silent(tmp_path):
    runner = FakeRunner()
    speech = make(tmp_path, runner)
    speech.disable()
    assert speech.speak("hello") is False and runner.calls == []


def test_long_text_is_shortened_like_before(tmp_path):
    runner = FakeRunner()
    make(tmp_path, runner).speak("word " * 100)
    assert len(runner.inputs[0]) <= 300 and "More details are displayed on screen" in runner.inputs[0]


def test_make_speech_switch(tmp_path, monkeypatch):
    monkeypatch.setenv("TIRIAS_VOICE", "old")
    assert isinstance(make_speech(), PiperSpeechOutput)
    monkeypatch.delenv("TIRIAS_VOICE")
    (tmp_path / "v.onnx").write_bytes(b"x")
    speech = make_speech(config={"voice": "v", "speed": 1.0}, voice_dir=tmp_path, runner=FakeRunner(),
                         which=which_for("paplay"), log_path=tmp_path / "voice.log", binary="")
    assert isinstance(speech, ButlerSpeech)


def test_paplay_is_not_given_the_quiet_flag(tmp_path):
    runner = FakeRunner()
    assert make(tmp_path, runner).speak("hello") is True
    assert runner.calls[1][0] == "/usr/bin/paplay" and "-q" not in runner.calls[1]


def test_aplay_is_given_the_quiet_flag(tmp_path):
    runner = FakeRunner()
    make(tmp_path, runner, players=("aplay",)).speak("hello")
    assert runner.calls[1][:2] == ["/usr/bin/aplay", "-q"]


def test_butler_style_is_spoken_only_when_switched_on(tmp_path):
    runner = FakeRunner()
    make(tmp_path, runner, config={"voice": "v", "speed": 1.0, "style": "butler"}).speak("Volume up.")
    assert runner.inputs[0].startswith("Certainly, sir. Volume up.") or runner.inputs[0].startswith("Very good, sir. Volume up.")
    plain = FakeRunner()
    make(tmp_path, plain, config={"voice": "v", "speed": 1.0}).speak("Volume up.")
    assert plain.inputs[0] == "Volume up."


def test_style_setting_is_validated(tmp_path):
    import json
    (tmp_path / "c.json").write_text(json.dumps({"style": "pirate"}))
    assert load_config(tmp_path / "c.json")["style"] == "plain"
    (tmp_path / "c.json").write_text(json.dumps({"style": "butler"}))
    assert load_config(tmp_path / "c.json")["style"] == "butler"
