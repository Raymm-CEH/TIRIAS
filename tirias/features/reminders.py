"""Saved reminders for a clock time ("remind me at 5 pm to call mom"). They survive restarts."""

import json
import os
import shutil
import subprocess
import threading
from datetime import datetime, timedelta
from pathlib import Path

from tirias.features.base import NO_ARGS, NUM, PLAIN_TEXT, Feature, FeatureSkill, int_schema, to_int

WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
            "friday": 4, "saturday": 5, "sunday": 6}
STAMP = "%Y-%m-%d %H:%M"
MAX_REMINDERS = 100
MAX_AHEAD = timedelta(days=366)
DAMAGED = "The reminders file is damaged, so I left it alone."


def _default_hour(hour):
    """Business-hours guess when nobody said am or pm: 7 to 11 is morning, 12 and 1 to 6 are afternoon."""
    return hour if 7 <= hour <= 12 else hour + 12


def resolve_time(now, day, weekday, hour, minute, ampm):
    """Turn the pieces of a spoken time into a datetime, or None if they make no sense."""
    minute = 0 if minute is None else minute
    if not 0 <= minute <= 59:
        return None
    marker = (ampm or "").replace(".", "").lower()
    if marker:
        if not 1 <= hour <= 12:
            return None
        hours = [hour % 12 + (12 if marker == "pm" else 0)]
    elif hour == 0 or 13 <= hour <= 23:
        hours = [hour]
    elif 1 <= hour <= 12:
        first = _default_hour(hour)
        hours = [first, first - 12 if first >= 12 else first + 12]
    else:
        return None
    today = now.date()

    def at(date, hour_24):
        return datetime(date.year, date.month, date.day, hour_24, minute)

    if day == "tomorrow":
        return at(today + timedelta(days=1), hours[0])
    if weekday is not None:
        due = at(today + timedelta(days=(weekday - today.weekday()) % 7), hours[0])
        return due if due > now else due + timedelta(days=7)
    if day == "tonight":
        date = today
        if not marker and 1 <= hour <= 12:
            if hour == 12:
                hours, date = [0], today + timedelta(days=1)
            else:
                hours = [hour + 12]
        return at(date, hours[0])
    for hour_24 in hours:
        due = at(today, hour_24)
        if due > now:
            return due
    if day == "today":
        return at(today, hours[0])          # already passed; the skill will say so
    return at(today + timedelta(days=1), hours[0])


def _clock(due):
    return due.strftime("%I:%M %p").lstrip("0")


def when_phrase(now, due):
    days = (due.date() - now.date()).days
    if days == 0:
        return f"today at {_clock(due)}"
    if days == 1:
        return f"tomorrow at {_clock(due)}"
    if 1 < days < 7:
        return f"{due:%A} at {_clock(due)}"
    return f"{due:%B} {due.day} at {_clock(due)}"


class ReminderSkill(FeatureSkill):
    SKILL_ID = "reminders"
    NAME = "Reminders"
    DESCRIPTION = "Save reminders for a clock time and speak them when due, even after a restart."
    PERMISSION = "files.write"
    SCHEMAS = {
        "add_reminder": {
            "type": "object",
            "properties": {
                "when": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$"},
                "text": {"type": "string", "minLength": 1, "maxLength": 120, "pattern": PLAIN_TEXT},
            },
            "required": ["when", "text"],
            "additionalProperties": False,
        },
        "list_reminders": NO_ARGS,
        "cancel_reminder": int_schema("number", 1, 100),
        "cancel_all_reminders": NO_ARGS,
    }
    SENSITIVE = ("cancel_all_reminders",)
    PRIVATE = ("add_reminder",)
    QUESTIONS = {"cancel_all_reminders": "Cancel all of your saved reminders?"}

    def __init__(self, path, now=None):
        super().__init__()
        self._path = Path(path)
        self._now = now or datetime.now
        self._lock = threading.RLock()

    @staticmethod
    def _parse(text):
        try:
            return datetime.strptime(text, STAMP)
        except ValueError:
            return None

    def _load(self):
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except (OSError, ValueError) as error:
            raise OSError(DAMAGED) from error
        ok = isinstance(data, list) and all(
            isinstance(item, dict) and isinstance(item.get("due"), str) and isinstance(item.get("text"), str)
            for item in data)
        if not ok:
            raise OSError(DAMAGED)
        return data

    def _save(self, items):
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(json.dumps(items, indent=2), encoding="utf-8")
        os.replace(temporary, self._path)

    def describe_action(self, action, arguments):
        if action == "cancel_all_reminders":
            try:
                with self._lock:
                    count = len(self._load())
            except OSError:
                count = 0
            if count == 1:
                return "Cancel your saved reminder?"
            if count:
                return f"Cancel all {count} saved reminders?"
        return super().describe_action(action, arguments)

    def _do_add_reminder(self, when, text):
        due = self._parse(when)
        now = self._now()
        if due is None:
            raise OSError("I couldn't understand that time.")
        if due <= now:
            raise OSError("That time has already passed.")
        if due > now + MAX_AHEAD:
            raise OSError("That is too far ahead. I keep reminders for up to a year.")
        clean = " ".join(text.split())
        with self._lock:
            items = self._load()
            if len(items) >= MAX_REMINDERS:
                raise OSError("You have too many saved reminders.")
            items.append({"due": due.strftime(STAMP), "text": clean})
            self._save(sorted(items, key=lambda item: item["due"]))
        return f"Reminder set for {when_phrase(now, due)}: {clean}."

    def _do_list_reminders(self):
        with self._lock:
            items = sorted(self._load(), key=lambda item: item["due"])
        if not items:
            return "You have no saved reminders."
        now = self._now()
        parts = []
        for number, item in enumerate(items[:5], 1):
            due = self._parse(item["due"])
            when = when_phrase(now, due) if due else item["due"]
            parts.append(f"{number}. {when}, {item['text']}.")
        more = f" And {len(items) - 5} more." if len(items) > 5 else ""
        plural = "s" if len(items) != 1 else ""
        return f"You have {len(items)} reminder{plural}. " + " ".join(parts) + more

    def _do_cancel_reminder(self, number):
        with self._lock:
            items = sorted(self._load(), key=lambda item: item["due"])
            if number > len(items):
                raise OSError(f"There is no reminder number {number}.")
            gone = items.pop(number - 1)
            self._save(items)
        return f"Cancelled the reminder: {gone['text']}."

    def _do_cancel_all_reminders(self):
        with self._lock:
            count = len(self._load())
            if count:
                self._save([])
        if not count:
            return "You have no saved reminders."
        return f"Cancelled {count} reminder{'s' if count != 1 else ''}."

    def check_due(self, now=None):
        """Remove and return the reminders that are due, as (due, text), earliest first."""
        now = now or self._now()
        with self._lock:
            try:
                items = self._load()
            except OSError:
                return []
            fired, kept = [], []
            for item in items:
                due = self._parse(item["due"])
                if due is not None and due <= now:
                    fired.append((due, item["text"]))
                else:
                    kept.append(item)
            if fired:
                try:
                    self._save(kept)
                except OSError:
                    return []
        return sorted(fired)


class ReminderWatcher:
    """Checks the clock now and then and says due reminders aloud. Started by the listener, not by tests."""

    def __init__(self, skill, alert, interval=15.0, first_delay=45.0, now=None):
        self.skill, self.alert = skill, alert
        self.interval, self.first_delay = interval, first_delay
        self._now = now or datetime.now
        self._stop = threading.Event()
        self._thread = None

    def tick(self):
        now = self._now()
        for due, text in self.skill.check_due(now):
            if (now - due).total_seconds() > 120:
                message = f"You missed a reminder from {when_phrase(now, due)}: {text}."
            else:
                message = f"Reminder: {text}."
            try:
                self.alert(message)
            except Exception:
                pass

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="tirias-reminders")
        self._thread.start()

    def _loop(self):
        if self._stop.wait(self.first_delay):
            return
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:
                pass
            if self._stop.wait(self.interval):
                return

    def stop(self):
        self._stop.set()


_DAYS = "|".join(WEEKDAYS)
_DAY = rf"(?:(?P<day>today|tomorrow|tonight)|on (?:the )?(?P<wd>{_DAYS}))"
_TIME = r"(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s?(?P<ap>[ap]\.?m\.?)?"


def make_rules(now):
    def add(match):
        text = " ".join(match.group("w").split())[:120]
        if not text:
            return None
        day = (match.group("day") or "").lower() or None
        weekday = WEEKDAYS.get((match.group("wd") or "").lower())
        minute = int(match.group("m")) if match.group("m") else None
        when = resolve_time(now(), day, weekday, int(match.group("h")), minute, match.group("ap"))
        if when is None:
            return None
        return ("reminders", "add_reminder", {"when": when.strftime(STAMP), "text": text})

    def cancel_one(match):
        number = to_int(match.group("n"))
        if number is None or not 1 <= number <= 100:
            return None
        return ("reminders", "cancel_reminder", {"number": number})

    return [
        (rf"remind me (?:{_DAY} )?at {_TIME} to (?P<w>.+)", add),
        (rf"remind me to (?P<w>.+?)(?: {_DAY})? at {_TIME}", add),
        (r"(?:what are|list|show|read)(?: me)?(?: all)?(?: my| the)?(?: saved| upcoming)? reminders"
         r"|what reminders do i have|do i have any reminders",
         lambda m: ("reminders", "list_reminders", {})),
        (rf"(?:cancel|delete|remove) reminder (?:number )?(?P<n>{NUM})", cancel_one),
        (r"(?:cancel|clear|delete|remove)(?: all)?(?: of)?(?: my| the)?(?: saved| upcoming)? reminders",
         lambda m: ("reminders", "cancel_all_reminders", {})),
    ]


def build(core):
    skill = ReminderSkill(Path(core.workspace) / "reminders.json")

    def alert(message):
        if shutil.which("notify-send"):
            try:
                subprocess.Popen(["notify-send", "-u", "critical", "-a", "TIRIAS", "TIRIAS", message],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass
        core.speak_response(message)

    core.__dict__.setdefault("background_watchers", []).append(ReminderWatcher(skill, alert))
    return Feature(skills=[skill], rules=make_rules(datetime.now))
