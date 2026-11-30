"""Listening engine for TIRIAS: wake word -> capture command -> recognise -> router -> reply.

Everything here is plain logic with injected parts (microphone, wake detector, transcriber),
so it is tested without audio hardware. The real parts live in listen_loop.py.
"""

import math
import re
import time
from collections import deque
from dataclasses import dataclass

import numpy as np

FRAME = 1280      # samples per frame at 16 kHz
FRAME_MS = 80     # milliseconds per frame

OK, UNCLEAR, STOP = "ok", "unclear", "stop"
SENSITIVITY = {"high": (0.40, 2), "normal": (0.50, 2), "low": (0.65, 3)}
HALLUCINATIONS = frozenset({
    "thank you", "thanks", "thanks for watching", "thank you for watching", "you",
    "bye", "bye bye", "the end", "subscribe", "please subscribe",
})
YES_WORDS = frozenset({"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "confirm", "do it",
                       "go ahead", "proceed", "yes please", "please do", "affirmative"})
NO_WORDS = frozenset({"no", "nope", "nah", "cancel", "stop", "never mind", "nevermind", "don't",
                      "do not", "negative", "cancel that", "forget it"})
_WAKE = re.compile(
    r"^\W*(?:(?:hey|hi|okay|ok|hay)[\s,]+)?"
    r"(?:jarvis|jarvas|jarvus|jervis|gervais|jarvice)\b[\s,.:;!?-]*",
    re.IGNORECASE,
)


def rms(frame):
    if frame is None or len(frame) == 0:
        return 0.0
    samples = np.asarray(frame, dtype=np.float32)
    return float(np.sqrt(np.mean(samples * samples)))


class NoiseFloor:
    """Tracks how loud the room is when nobody is talking (20th percentile of recent levels)."""

    def __init__(self, size=60, minimum=150.0, factor=3.0):
        self._levels = deque(maxlen=size)
        self.minimum = minimum
        self.factor = factor

    def update(self, level):
        self._levels.append(float(level))

    @property
    def floor(self):
        if not self._levels:
            return 0.0
        ordered = sorted(self._levels)
        return ordered[int(len(ordered) * 0.2)]

    @property
    def threshold(self):
        return max(self.minimum, self.floor * self.factor)


class Endpointer:
    """Decides when a spoken command has started and when it has finished."""

    def __init__(self, start_timeout=4.0, silence_ms=900, max_seconds=12.0, min_speech_frames=2):
        self.start_frames = math.ceil(start_timeout * 1000 / FRAME_MS)
        self.silence_frames = math.ceil(silence_ms / FRAME_MS)
        self.max_frames = math.ceil(max_seconds * 1000 / FRAME_MS)
        self.min_speech = min_speech_frames
        self.frames = 0
        self.loud = 0
        self.quiet = 0
        self.started = False

    def feed(self, level, threshold):
        """Return 'continue', 'done' (command captured) or 'nothing' (nobody spoke)."""
        self.frames += 1
        if level > threshold:
            self.loud += 1
            self.quiet = 0
            if self.loud >= self.min_speech:
                self.started = True
        else:
            self.loud = 0
            if self.started:
                self.quiet += 1
        if self.started:
            if self.quiet >= self.silence_frames or self.frames >= self.max_frames:
                return "done"
        elif self.frames >= self.start_frames:
            return "nothing"
        return "continue"


@dataclass(frozen=True)
class Transcript:
    text: str = ""
    logprob: float = 0.0
    no_speech: float = 0.0
    seconds: float = 0.0


def transcript_from_segments(segments, seconds=0.0):
    segments = list(segments)
    if not segments:
        return Transcript("", 0.0, 0.0, seconds)
    text = " ".join(str(getattr(s, "text", "")).strip() for s in segments).strip()
    logprob = sum(float(getattr(s, "avg_logprob", 0.0)) for s in segments) / len(segments)
    no_speech = max(float(getattr(s, "no_speech_prob", 0.0)) for s in segments)
    return Transcript(text, logprob, no_speech, seconds)


def judge_transcript(transcript):
    """Return (accepted, reason). Rejects empty, invented and very unsure transcripts."""
    text = transcript.text.strip()
    if not text:
        return False, "no words"
    bare = " ".join(re.sub(r"[^a-z' ]", " ", text.lower()).split())
    if bare in HALLUCINATIONS:
        return False, "looks like an invented transcript"
    if transcript.no_speech > 0.7 and transcript.logprob < -0.8:
        return False, "probably not speech"
    if transcript.logprob < -1.5:
        return False, "too uncertain"
    return True, ""


def strip_wake_phrase(text):
    out = str(text or "").strip()
    for _ in range(2):
        shorter = _WAKE.sub("", out, count=1).strip()
        if shorter == out:
            break
        out = shorter
    return out


def _plain(text):
    return " ".join(re.sub(r"[^a-z' ]", " ", str(text or "").lower()).split())


def classify_answer(text, extra_yes=(), extra_no=()):
    """'yes', 'no' or 'other'. Anything unclear counts as 'other' (and cancels)."""
    plain = _plain(text)
    if not plain:
        return "other"
    yes = YES_WORDS | {_plain(word) for word in extra_yes}
    no = NO_WORDS | {_plain(word) for word in extra_no}
    if plain in no and plain not in yes:
        return "no"
    if plain in yes and plain not in no:
        return "yes"
    return "other"


@dataclass
class ListenSettings:
    threshold: float = 0.5
    frames: int = 2
    start_timeout: float = 4.0
    silence_ms: int = 900
    max_seconds: float = 12.0
    cooldown: float = 1.0
    post_speech_ms: int = 400
    confirm_timeout: float = 6.0
    follow_up: float = 0.0
    preroll_frames: int = 3
    min_level: float = 150.0
    dry_run: bool = False


def settings_for(sensitivity="normal", **overrides):
    threshold, frames = SENSITIVITY.get(sensitivity, SENSITIVITY["normal"])
    values = {"threshold": threshold, "frames": frames}
    values.update({key: value for key, value in overrides.items() if value is not None})
    return ListenSettings(**values)


QUIT_PHRASES = frozenset({"quit", "exit", "goodbye", "good bye", "bye", "close tirias",
                          "shut down tirias", "stop tirias"})


class NoCues:
    plays_sound = False

    def wake(self):
        pass

    def prompt(self):
        pass

    def giveup(self):
        pass


class Listener:
    def __init__(self, core, stream, detector, transcriber, settings=None, *, dispatch,
                 yes_words=(), no_words=(), cues=None, sleep=time.sleep, log=print, trace=None, voice_quit=True):
        self.core = core
        self.stream = stream
        self.detector = detector
        self.transcriber = transcriber
        self.settings = settings or ListenSettings()
        self.dispatch = dispatch
        self.yes_words = tuple(yes_words)
        self.no_words = tuple(no_words)
        self.cues = cues or NoCues()
        self.sleep = sleep
        self.log = log
        self.trace = trace
        self.voice_quit = voice_quit
        self.noise = NoiseFloor(minimum=self.settings.min_level)

    def run(self):
        """Listen until the stream ends or the user says goodbye. Returns 0."""
        s = self.settings
        streak = 0
        preroll = deque(maxlen=max(1, s.preroll_frames))
        while True:
            try:
                frame = self.stream.read_frame()
            except EOFError:
                return 0
            self.noise.update(rms(frame))
            preroll.append(frame)
            score = self.detector.score(frame)
            streak = streak + 1 if score >= s.threshold else 0
            if streak < s.frames:
                continue
            streak = 0
            stop = self._cycle(score, list(preroll))
            preroll.clear()
            if stop:
                return 0

    def _cycle(self, score, seed):
        s = self.settings
        self.log(f"\nWake word heard (score {score:.2f}).")
        self._trace("wake", score=round(float(score), 2))
        self.cues.wake()
        if getattr(self.cues, "plays_sound", False):
            self.stream.flush()
            seed = []
        audio = self._capture(s.start_timeout, seed)
        if audio is None:
            self._giveup(f"no speech heard (level threshold {self.noise.threshold:.0f}, "
                         f"room noise {self.noise.floor:.0f})")
            result = UNCLEAR
        else:
            result = self._command(audio)
        stop = result == STOP
        if result == OK and s.follow_up > 0 and not s.dry_run:
            stop = self._follow_up_loop()
        self.sleep(s.cooldown)
        self.stream.flush()
        self.detector.reset()
        return stop

    def _capture(self, start_timeout, seed):
        s = self.settings
        endpointer = Endpointer(start_timeout, s.silence_ms, s.max_seconds)
        threshold = self.noise.threshold
        frames = list(seed)
        while True:
            try:
                frame = self.stream.read_frame()
            except EOFError:
                return np.concatenate(frames) if frames and endpointer.started else None
            frames.append(frame)
            state = endpointer.feed(rms(frame), threshold)
            if state == "done":
                return np.concatenate(frames)
            if state == "nothing":
                return None

    def _hear(self, audio):
        started = time.monotonic()
        try:
            transcript = self.transcriber.transcribe(audio)
            self.log(f"[timing] recognise {time.monotonic() - started:.1f}s for {transcript.seconds:.1f}s of audio")
        except Exception as error:
            self.log(f"Speech recognition failed: {error}")
            self._trace("error", reason=str(error))
            return ""
        accepted, reason = judge_transcript(transcript)
        self._trace("heard", text=transcript.text, logprob=round(transcript.logprob, 2),
                    no_speech=round(transcript.no_speech, 2), accepted=accepted, reason=reason)
        if not accepted:
            self.log(f"(ignored: {reason})")
            return ""
        return strip_wake_phrase(transcript.text)

    def _command(self, audio):
        text = self._hear(audio)
        if not text:
            self._giveup("no command understood")
            return UNCLEAR
        self.log(f'You said: "{text}"')
        if self.settings.dry_run:
            return OK
        if not self.voice_quit and _plain(text).removeprefix("please ") in QUIT_PHRASES:
            reply = "I'll keep listening. To switch me off, run the stop script."
            self.log(f"TIRIAS > {reply}")
            self._say(reply)
            return OK
        started = time.monotonic()
        keep, response = self.dispatch(self.core, text)
        self.log(f"[timing] command {time.monotonic() - started:.1f}s")
        self.log(f"TIRIAS > {response}")
        self._say(response)
        if not keep:
            return STOP
        if getattr(self.core, "pending", None):
            return STOP if self._confirm() else OK
        return OK

    def _confirm(self):
        """She just asked a yes/no question: listen once for the answer, no wake word needed."""
        self.cues.prompt()
        if getattr(self.cues, "plays_sound", False):
            self.stream.flush()
        audio = self._capture(self.settings.confirm_timeout, [])
        answer = self._hear(audio) if audio is not None else ""
        verdict = classify_answer(answer, self.yes_words, self.no_words)
        self.log(f'Answer: "{answer}" -> {verdict}')
        if verdict == "other":
            self.core.pending = None
            self.core.audit("cancelled_pending_action")
            self.cues.giveup()
            self._say("I didn't hear a yes, so I cancelled it." if answer
                      else "I didn't hear an answer, so I cancelled it.")
            return False
        keep, response = self.dispatch(self.core, "yes" if verdict == "yes" else "cancel")
        self.log(f"TIRIAS > {response}")
        self._say(response)
        return not keep

    def _follow_up_loop(self):
        for _ in range(5):
            audio = self._capture(self.settings.follow_up, [])
            if audio is None:
                return False
            result = self._command(audio)
            if result == STOP:
                return True
            if result != OK:
                return False
        return False

    def _say(self, text):
        spoke_at = time.monotonic()
        try:
            self.core.speak_response(text)
        except Exception as error:
            self.log(f"(speech failed: {error})")
        self.log(f"[timing] speak {time.monotonic() - spoke_at:.1f}s")
        self.sleep(self.settings.post_speech_ms / 1000)
        self.stream.flush()

    def _giveup(self, reason):
        self.log(f"({reason})")
        self._trace("giveup", reason=reason)
        self.cues.giveup()
        self.stream.flush()

    def _trace(self, event, **fields):
        if self.trace is None:
            return
        try:
            self.trace({"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event, **fields})
        except Exception:
            pass
