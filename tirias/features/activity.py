"""Spoken activity report from the gateway log. It says WHAT was done, never the details."""

import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from tirias.features.base import NUM, Feature, FeatureSkill, to_int

FRIENDLY = {
    ("application_control", "*"): "opened an application",
    ("web_search", "*"): "ran a web search",
    ("web_shortcuts", "*"): "opened a website",
    ("volume_control", "*"): "changed the volume",
    ("brightness_control", "*"): "adjusted the brightness",
    ("media_control", "*"): "controlled the music",
    ("window_control", "*"): "closed a window",
    ("window_switch", "*"): "switched windows",
    ("window_layout", "*"): "arranged a window",
    ("keyboard_shortcuts", "press_shortcut"): "pressed a keyboard shortcut",
    ("keyboard_shortcuts", "type_text"): "typed some text for you",
    ("system_info", "*"): "reported on the system",
    ("screenshot", "*"): "took a screenshot",
    ("timers", "*"): "handled a timer",
    ("notes", "*"): "worked with your notes",
    ("calculator", "*"): "did some arithmetic",
    ("utilities", "*"): "answered an everyday question",
    ("diagnostics", "*"): "checked the network or running programs",
    ("power", "*"): "handled a power request",
    ("folder_access", "*"): "opened a folder",
    ("control_center", "*"): "opened the control center",
    ("memory", "*"): "handled your memory",
    ("briefing", "*"): "gave you a briefing",
    ("live_info", "*"): "looked something up online",
    ("live_settings", "*"): "changed the online-lookup setting",
    ("world_time", "*"): "told you the time somewhere",
    ("screen_reader", "*"): "read or summarized your screen or clipboard",
    ("capabilities", "*"): "told you what I can do",
    ("reminders", "*"): "handled a reminder",
    ("routines", "*"): "ran a routine",
    ("file_access", "*"): "looked for a file",
    ("activity", "*"): "reported on my own activity",
}


def describe(skill, action):
    return (FRIENDLY.get((skill, action)) or FRIENDLY.get((skill, "*"))
            or f"used {str(skill).replace('_', ' ')}")


def _label(days_ago):
    return "today" if days_ago == 0 else "yesterday" if days_ago == 1 else f"{days_ago} days ago"


def _plural(count, word):
    return f"{count} {word}{'s' if count != 1 else ''}"


class ActivitySkill(FeatureSkill):
    SKILL_ID = "activity"
    NAME = "Activity Report"
    DESCRIPTION = "Say what TIRIAS did, from its own log, without the details."
    PERMISSION = "system.read"
    SCHEMAS = {
        "today_report": {"type": "object", "additionalProperties": False,
                         "properties": {"days_ago": {"type": "integer", "minimum": 0, "maximum": 6}}},
        "last_actions": {"type": "object", "additionalProperties": False,
                         "properties": {"count": {"type": "integer", "minimum": 1, "maximum": 5}}},
    }

    def __init__(self, log_path, now=None):
        super().__init__()
        self._log_path = log_path
        self._now = now or datetime.now

    def _entries(self):
        try:
            lines = Path(self._log_path()).read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        entries = []
        for line in lines[-5000:]:
            try:
                data = json.loads(line)
            except ValueError:
                continue
            if isinstance(data, dict) and isinstance(data.get("time"), str):
                entries.append(data)
        return entries

    def _do_today_report(self, days_ago=0):
        day = (self._now() - timedelta(days=days_ago)).strftime("%Y-%m-%d")
        entries = [e for e in self._entries() if e["time"].startswith(day)]
        label = _label(days_ago)
        if not entries:
            return f"There is nothing in my log for {label}."
        phrases = Counter()
        refused = failed = asked = 0
        for entry in entries:
            outcome = entry.get("outcome")
            if outcome == "allowed":
                phrases[describe(entry.get("skill"), entry.get("action"))] += 1
            elif outcome == "denied":
                refused += 1
            elif outcome == "error":
                failed += 1
            elif outcome == "needs_confirmation":
                asked += 1
        total = sum(phrases.values())
        parts = [f"{phrase} {_plural(count, 'time')}" for phrase, count in phrases.most_common(5)]
        text = f"{label.capitalize()}, I carried out {_plural(total, 'action')}"
        if parts:
            text += ": " + ", ".join(parts)
        text += "."
        if refused:
            text += f" I refused {_plural(refused, 'request')}."
        if failed:
            text += f" {_plural(failed, 'action')} failed."
        if asked:
            text += f" I asked for your confirmation {_plural(asked, 'time')}."
        return text

    def _do_last_actions(self, count=1):
        allowed = [e for e in self._entries() if e.get("outcome") == "allowed"][-count:]
        if not allowed:
            return "I haven't done anything yet."
        items = [(e["time"][11:16], describe(e.get("skill"), e.get("action"))) for e in reversed(allowed)]
        if len(items) == 1:
            return f"My last action was at {items[0][0]}, when I {items[0][1]}."
        listed = "; ".join(f"at {when} I {what}" for when, what in items)
        return f"My last {len(items)} actions, newest first: {listed}."


def _last_few(match):
    number = to_int(match.group("n"))
    return None if number is None else ("activity", "last_actions", {"count": min(5, max(1, number))})


RULES = [
    (r"what (?:did you do|have you done|have you been doing|did you get up to)"
     r"(?: (?:so far|today|so far today))?",
     lambda m: ("activity", "today_report", {})),
    (r"what did you do yesterday", lambda m: ("activity", "today_report", {"days_ago": 1})),
    (r"(?:give me |show me )?(?:an |the |my )?activity (?:report|summary)(?: for today)?"
     r"|what(?:'s| is) (?:the |my )?activity (?:report|summary)",
     lambda m: ("activity", "today_report", {})),
    (r"what was the last thing you did|what did you (?:just )?do (?:last|just now)|what have you just done",
     lambda m: ("activity", "last_actions", {})),
    (r"what (?:were|are) the last (?P<n>" + NUM + r") things you did", _last_few),
]


def build(core):
    return Feature(
        skills=[ActivitySkill(lambda: Path(core.audit_path).with_name("gateway-audit.log"))],
        rules=RULES,
    )
