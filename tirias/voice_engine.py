"""Configurable spoken replies for TIRIAS.

The voice and its speed come from ~/.config/tirias/voice.json, so changing the voice never means
changing code. If the chosen voice cannot be played, the robot voice speaks instead, and the
voice log says exactly why: ~/.local/state/tirias/voice.log

Set TIRIAS_VOICE=old to use the previous speech code (speech_piper.py) instead.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from main import SpeechOutput

DEFAULTS = {"voice": "en_GB-northern_english_male-medium", "speed": 1.0, "style": "plain"}
FALLBACK_VOICE = "en_US-amy-medium"
VOICE_DIR = Path(__file__).resolve().parents[1] / "models" / "piper"
_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,60}$")


def _config_path():
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "tirias" / "voice.json"


def _log_path():
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / "tirias" / "voice.log"


def load_config(path=None):
    """Read voice.json. Anything missing or unsafe falls back to the defaults."""
    config = dict(DEFAULTS)
    try:
        data = json.loads(Path(path or _config_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return config
    if not isinstance(data, dict):
        return config
    voice = data.get("voice")
    if isinstance(voice, str) and _NAME.fullmatch(voice):
        config["voice"] = voice
    speed = data.get("speed")
    if isinstance(speed, (int, float)) and not isinstance(speed, bool):
        config["speed"] = min(1.6, max(0.7, float(speed)))
    if data.get("style") in ("plain", "butler"):
        config["style"] = data["style"]
    return config


class ButlerSpeech(SpeechOutput):
    """Same interface as SpeechOutput, with a configurable Piper voice and a logged fallback."""

    def __init__(self, config=None, voice_dir=None, runner=None, which=None, log_path=None, **kwargs):
        super().__init__(**kwargs)
        self._run = runner or subprocess.run
        which = which or shutil.which
        self._log = Path(log_path) if log_path else _log_path()
        self.voice_dir = Path(voice_dir) if voice_dir else VOICE_DIR
        self.config = load_config() if config is None else {**DEFAULTS, **config}
        self.last_engine = "none"
        self.last_note = ""
        self._flag = None
        self.voice = self._pick_voice()
        self.player = next((p for p in (which("paplay"), which("pw-play"), which("aplay")) if p), None)
        self.piper_ready = bool(self.voice and self.player)
        if self.piper_ready:
            self.available = True
            self.enabled = True

    def _styled(self, text):
        if self.config.get("style") != "butler":
            return text
        from tirias.butler_style import butlerize
        self._style_count = getattr(self, "_style_count", 0) + 1
        return butlerize(text, self._style_count)

    def _pick_voice(self):
        for name in (self.config["voice"], FALLBACK_VOICE):
            if (self.voice_dir / f"{name}.onnx").is_file():
                if name != self.config["voice"]:
                    self._note(f"voice {self.config['voice']} not found; using {name}")
                return name
        return None

    def _note(self, message):
        self.last_note = message
        try:
            self._log.parent.mkdir(parents=True, exist_ok=True)
            if self._log.exists() and self._log.stat().st_size > 1_000_000:
                self._log.replace(self._log.with_suffix(".log.old"))
            with self._log.open("a", encoding="utf-8") as handle:
                handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
        except OSError:
            pass

    def _speak_piper(self, text):
        """Return None on success, or the reason it failed."""
        speed = self.config["speed"]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "reply.wav"
            base = [sys.executable, "-m", "piper", "-m", self.voice,
                    "--data-dir", str(self.voice_dir), "-f", str(out)]
            if abs(speed - 1.0) < 0.001:
                variants = [[]]
            else:
                flags = [self._flag] if self._flag else ["--length-scale", "--length_scale"]
                variants = [[flag, str(speed)] for flag in flags]
            reason = "piper failed"
            for extra in variants:
                try:
                    done = self._run(base + extra, input=text, text=True,
                                     capture_output=True, timeout=40)
                except (OSError, subprocess.SubprocessError) as error:
                    return f"piper could not start: {error}"
                if done.returncode == 0 and out.is_file():
                    if extra:
                        self._flag = extra[0]
                    break
                lines = (done.stderr or "").strip().splitlines()
                reason = f"piper failed: {lines[-1] if lines else 'no message'}"
            else:
                return reason
            command = [self.player] + (["-q"] if Path(self.player).name == "aplay" else []) + [str(out)]
            try:
                played = self._run(command, capture_output=True, text=True, timeout=60)
            except (OSError, subprocess.SubprocessError) as error:
                return f"player could not start: {error}"
            if played.returncode != 0:
                return f"player failed: {(played.stderr or '').strip()[-80:]}"
        return None

    def speak(self, text):
        if not self.enabled or not self.available or not str(text).strip():
            return False
        text = self._styled(text)
        started = time.monotonic()
        if self.piper_ready:
            reason = self._speak_piper(self.prepare_text(text))
            if reason is None:
                self.last_engine = "piper"
                self._note(f"engine=piper voice={self.voice} speed={self.config['speed']} "
                           f"seconds={time.monotonic() - started:.1f}")
                return True
        else:
            reason = "voice file or audio player not found"
        if self.binary:
            self.last_engine = "espeak"
            self._note(f"engine=espeak reason={reason}")
            return SpeechOutput.speak(self, text)
        self.last_engine = "none"
        self._note(f"engine=none reason={reason}")
        return False


def make_speech(**kwargs):
    """The speech object TIRIAS uses. TIRIAS_VOICE=old gives the previous speech code."""
    if os.environ.get("TIRIAS_VOICE", "").strip().lower() == "old":
        from tirias.speech_piper import PiperSpeechOutput
        return PiperSpeechOutput()
    return ButlerSpeech(**kwargs)
