"""Timers and spoken reminders. They live while TIRIAS is running."""

import shutil
import subprocess
import threading
import time

from tirias.features.base import (NO_ARGS, NUM, UNIT, Feature, FeatureSkill,
                                  spoken_duration, unit_seconds)

_LABEL = {"type": "string", "maxLength": 80, "pattern": r"^[^\x00-\x1f\x7f]*$"}


class TimerSkill(FeatureSkill):
    SKILL_ID = "timers"
    NAME = "Timers and Reminders"
    DESCRIPTION = "Run timers and spoken reminders while TIRIAS is running."
    PERMISSION = "desktop.interact"
    MAX_ACTIVE = 20
    PRIVATE = ("start_timer",)
    SCHEMAS = {
        "start_timer": {
            "type": "object",
            "properties": {
                "seconds": {"type": "integer", "minimum": 1, "maximum": 86400},
                "label": _LABEL,
                "kind": {"type": "string", "enum": ["timer", "reminder"]},
            },
            "required": ["seconds"],
            "additionalProperties": False,
        },
        "time_left": NO_ARGS,
        "cancel_timers": NO_ARGS,
    }

    def __init__(self, alert, factory=threading.Timer, clock=time.monotonic):
        super().__init__()
        self._alert = alert
        self._factory = factory
        self._clock = clock
        self._entries = {}
        self._next_id = 1
        self._lock = threading.Lock()

    def _do_start_timer(self, seconds, label="", kind="timer"):
        with self._lock:
            if len(self._entries) >= self.MAX_ACTIVE:
                raise OSError("Too many timers are running.")
            entry_id = self._next_id
            self._next_id += 1
            handle = self._factory(seconds, self._fire, args=[entry_id])
            handle.daemon = True
            self._entries[entry_id] = {
                "end": self._clock() + seconds, "label": label.strip(),
                "kind": kind, "handle": handle,
            }
            handle.start()
        name = "Reminder" if kind == "reminder" else "Timer"
        return f"{name} set for {spoken_duration(seconds)}."

    def _fire(self, entry_id):
        with self._lock:
            entry = self._entries.pop(entry_id, None)
        if entry is None:
            return
        label = entry["label"]
        if entry["kind"] == "reminder":
            message = f"Reminder: {label}." if label else "Reminder."
        else:
            message = f"Your {label} timer is done." if label else "Your timer is done."
        try:
            self._alert(message)
        except Exception:
            pass

    def _do_time_left(self):
        with self._lock:
            entries = sorted(self._entries.values(), key=lambda entry: entry["end"])
        if not entries:
            return "Nothing is running."
        now = self._clock()
        parts = []
        for entry in entries[:5]:
            left = max(0, int(entry["end"] - now))
            parts.append(f"{entry['label'] or entry['kind']}: {spoken_duration(left)} left")
        return "; ".join(parts) + "."

    def _do_cancel_timers(self):
        with self._lock:
            entries = list(self._entries.values())
            self._entries.clear()
        for entry in entries:
            entry["handle"].cancel()
        if not entries:
            return "Nothing was running."
        return f"Cancelled {len(entries)} timer{'s' if len(entries) != 1 else ''}."


def _timer(match):
    seconds = unit_seconds(match.group("n"), match.group("u"))
    if seconds is None:
        return None
    return ("timers", "start_timer", {"seconds": seconds, "kind": "timer"})


def _reminder(match):
    seconds = unit_seconds(match.group("n"), match.group("u"))
    label = " ".join(match.group("w").split())[:80]
    if seconds is None or not label:
        return None
    return ("timers", "start_timer", {"seconds": seconds, "kind": "reminder", "label": label})


_IN = "(?P<n>" + NUM + ") (?P<u>" + UNIT + ")"

RULES = [
    (r"(?:set|start|make)(?: a| the| me a)? (?:timer|alarm) for " + _IN, _timer),
    (r"(?:set|start|make)(?: me)? (?:a|an) (?P<n>" + NUM + r")[ -](?P<u>" + UNIT + r") (?:timer|alarm)", _timer),
    (r"timer (?:for )?" + _IN, _timer),
    (r"remind me in " + _IN + r" to (?P<w>.+)", _reminder),
    (r"remind me to (?P<w>.+?) in " + _IN, _reminder),
    (r"how much time is left|how long is left(?: on (?:the|my) timer)?|timer status"
     r"|what(?:'s| is) left on (?:the|my) timer|how long until (?:the|my) timer(?: goes off| ends)?",
     lambda m: ("timers", "time_left", {})),
    (r"(?:cancel|stop|clear|delete)(?: all)?(?: (?:the|my))?(?: timers?| reminders?| alarms?)",
     lambda m: ("timers", "cancel_timers", {})),
]


def build(core):
    def alert(message):
        if shutil.which("notify-send"):
            try:
                subprocess.Popen(["notify-send", "-u", "critical", "TIRIAS", message],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass
        core.speak_response(message)

    return Feature(skills=[TimerSkill(alert)], rules=RULES)
