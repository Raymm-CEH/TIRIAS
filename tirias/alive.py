"""Makes TIRIAS feel present: time of day, mood, absence and special welcomes.

Pure helpers with no side effects except one tiny timestamp file. Nothing the user
says is stored; mood is worked out per sentence and thrown away.
"""
from __future__ import annotations

import json
import random
import re
from datetime import datetime
from pathlib import Path

SEEN_FILE = Path.home() / ".local/state/tirias/last_seen.json"


def part_of_day(now: datetime) -> str:
    h = now.hour
    if 5 <= h < 12:
        return "morning"
    if 12 <= h < 17:
        return "afternoon"
    if 17 <= h < 22:
        return "evening"
    return "night"


# ---- presence: only a timestamp is kept ------------------------------------
def minutes_since_seen(now: datetime, path: Path = None) -> float | None:
    path = Path(path or SEEN_FILE)
    try:
        then = datetime.fromisoformat(json.loads(path.read_text())["t"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return max(0.0, (now - then).total_seconds() / 60)


def mark_seen(now: datetime, path: Path = None) -> None:
    path = Path(path or SEEN_FILE)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"t": now.isoformat(timespec="seconds")}))
    except OSError:
        pass


# ---- greetings --------------------------------------------------------------
_GREET = {
    "morning": ["Good morning, sir.", "Morning, sir. I trust you slept well.", "Good morning. Shall we begin?"],
    "afternoon": ["Good afternoon, sir.", "Afternoon, sir. How is the day treating you?"],
    "evening": ["Good evening, sir.", "Evening, sir. How was the day?"],
    "night": ["Rather late, sir. How may I help?", "Good evening, sir. Burning the midnight oil, I see."],
}
_BACK = [
    "Welcome back, sir. I kept everything in order.",
    "Good to have you back, sir.",
    "There you are, sir. I was beginning to wonder.",
]


def greeting(now: datetime, gap_minutes: float | None = None, rng=random) -> str:
    """A greeting that fits the hour and how long you were away."""
    if gap_minutes is not None and gap_minutes >= 180:
        return rng.choice(_BACK)
    if gap_minutes is not None and gap_minutes < 10:
        return rng.choice(["Yes, sir?", "At your service.", "I'm here, sir.", "Go ahead, sir."])
    return rng.choice(_GREET[part_of_day(now)])


# ---- special welcome phrases (said after the wake word) ---------------------
_SPECIAL = [
    (r"\b(wake up|rise and shine)\b.*\b(home|back|here)\b|\bdaddy'?s home\b|\bi'?m (home|back)\b",
     "Welcome home, sir. Everything is as you left it."),
    (r"\bwake up\b", "Awake and attentive, sir."),
    (r"\bgood (night|nite)\b|\bi'?m (going to|off to) (bed|sleep)\b",
     "Good night, sir. I'll keep watch."),
    (r"\bi'?m (leaving|heading out|off)\b", "Very good, sir. Safe travels."),
    (r"\bthank(s| you)\b", "My pleasure, sir."),
]


def special_reply(text: str) -> str | None:
    t = (text or "").lower().replace("\u2019", "'")
    for pattern, reply in _SPECIAL:
        if re.search(pattern, t):
            return reply
    return None


# ---- mood (per sentence, never stored) --------------------------------------
_MOODS = [
    ("tired", r"\b(tired|exhausted|sleepy|drained|worn out|long day)\b"),
    ("stressed", r"\b(stressed|overwhelmed|anxious|swamped|deadline|too much)\b"),
    ("sad", r"\b(sad|down|lonely|depressed|miserable|upset)\b"),
    ("annoyed", r"\b(annoyed|angry|frustrated|furious|ugh|hate this|so slow)\b"),
    ("happy", r"\b(happy|great news|awesome|amazing|excited|yes!|it worked|finally)\b"),
]


def detect_mood(text: str) -> str:
    t = (text or "").lower()
    for mood, pattern in _MOODS:
        if re.search(pattern, t):
            return mood
    return "neutral"


_MOOD_LINE = {
    "tired": "You sound worn out, sir. I'll keep this brief.",
    "stressed": "One thing at a time, sir. I'll handle what I can.",
    "sad": "I'm sorry to hear that, sir. I'm here if you want to talk.",
    "annoyed": "Understood, sir. Let's fix it.",
    "happy": "Splendid, sir. Good to hear.",
}


def mood_line(mood: str) -> str | None:
    return _MOOD_LINE.get(mood)


# ---- context handed to the language model -----------------------------------
def room_context(now: datetime, mood: str = "neutral", gap_minutes: float | None = None) -> str:
    parts = [f"It is {part_of_day(now)} ({now.strftime('%A %H:%M')})."]
    if gap_minutes is not None and gap_minutes >= 180:
        parts.append("The user has just returned after a long absence.")
    if mood != "neutral":
        parts.append(f"The user sounds {mood}; respond with fitting warmth and keep it short.")
    if part_of_day(now) == "night":
        parts.append("It is late; be calm and quiet in tone.")
    parts.append("Speak like a composed, dry-witted butler who knows this user. Never say you are just an AI model.")
    return " ".join(parts)


# ---- ongoing chat -------------------------------------------------------------
_QUESTION_START = re.compile(
    r"^(who|what|why|how|when|where|which|can you|could you|would you|do you|are you|is it|is there|"
    r"tell me|explain|describe|what's|how's|should i|i wonder|i was thinking|so )\b")


def is_chat(heard: str, reply: str = "") -> bool:
    """True when the exchange is a conversation worth keeping open without the wake word."""
    h = (heard or "").strip().lower()
    if not h:
        return False
    if re.search(r"\b(open|launch|set|turn|mute|volume|brightness|timer|remind|remember|forget|search|"
                 r"shut ?down|restart|play|pause|skip)\b", h):
        return False
    if len(h.split()) < 3:
        return False
    return bool(_QUESTION_START.match(h) or h.endswith("?") or (reply or "").rstrip().endswith("?"))
