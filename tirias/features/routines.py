"""Routines: named lists of commands that you write yourself, run by voice.

Every step goes through the normal command router, so permissions, limits and logging all
apply. A step that needs your confirmation (power, deleting) is skipped, never auto-confirmed.
The file is ~/.config/tirias/routines.json
"""

import json
import os
import re
from pathlib import Path

from tirias.features.base import NO_ARGS, Feature, FeatureSkill

MAX_STEPS = 8
NAME_OK = re.compile(r"^[a-z0-9][a-z0-9 ]{0,39}$")
FAILED_PREFIXES = ("i couldn't", "i can't", "i don't recognize", "i don't have", "i'm afraid",
                   "blocked", "rejected")
STARTER = {
    "work mode": ["open my browser", "open the text editor"],
    "break time": ["pause the music", "set a timer for 10 minutes"],
    "good night": ["pause the music", "set brightness to 10"],
}


def routines_path():
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "tirias" / "routines.json"


def load_routines(path):
    """Read the routines file. Anything invalid is quietly ignored."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    routines = {}
    for name, steps in data.items():
        if not isinstance(name, str) or not isinstance(steps, list):
            continue
        name = " ".join(name.lower().split())
        clean = [" ".join(step.split()) for step in steps
                 if isinstance(step, str) and 0 < len(step.strip()) <= 100]
        if NAME_OK.fullmatch(name) and clean:
            routines[name] = clean[:MAX_STEPS]
    return routines


def _join(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


class RoutineSkill(FeatureSkill):
    SKILL_ID = "routines"
    NAME = "Routines"
    DESCRIPTION = "Run named sequences of commands that you wrote yourself."
    PERMISSION = "desktop.interact"
    SCHEMAS = {
        "run_routine": {
            "type": "object",
            "properties": {"name": {"type": "string", "minLength": 1, "maxLength": 40,
                                    "pattern": r"^[a-z0-9][a-z0-9 ]*$"}},
            "required": ["name"],
            "additionalProperties": False,
        },
        "list_routines": NO_ARGS,
    }

    def __init__(self, path, core):
        super().__init__()
        self._path = Path(path)
        self._core = core
        self._running = False

    def _do_list_routines(self):
        names = sorted(load_routines(self._path))
        if not names:
            return "You have no routines yet."
        return f"You have {len(names)} routine{'s' if len(names) != 1 else ''}: {_join(names)}."

    def _do_run_routine(self, name):
        if self._running:
            raise OSError("A routine can't start another routine.")
        steps = load_routines(self._path).get(name)
        if steps is None:
            raise OSError(f"I don't have a routine called {name}.")
        core = self._core()
        done, skipped = 0, []
        self._running = True
        try:
            for step in steps:
                try:
                    keep, reply = core.handle_command(step)
                except Exception:
                    skipped.append(f"{step} (it failed)")
                    continue
                if getattr(core, "pending", None):
                    core.pending = None
                    skipped.append(f"{step} (needs your confirmation)")
                elif not keep:
                    skipped.append(f"{step} (not allowed in a routine)")
                elif str(reply).strip().lower().startswith(FAILED_PREFIXES):
                    skipped.append(f"{step} (it failed)")
                else:
                    done += 1
        finally:
            self._running = False
        text = f"{name.title()}: {done} of {len(steps)} steps done."
        if skipped:
            text += " Skipped: " + "; ".join(skipped) + "."
        return text


def make_rules(path):
    def find(name):
        known = load_routines(path)
        name = " ".join(str(name).lower().split())
        candidates = [name] + [name[: -len(s)] for s in (" routine", " mode") if name.endswith(s)]
        return next((c for c in candidates if c in known), None)

    def run(match):
        name = find(match.group("n"))
        return ("routines", "run_routine", {"name": name}) if name else None

    return [
        (r"(?:run|start|activate|begin|launch|do|enter|go into)(?: my| the)? (?P<n>.+)", run),
        (r"(?:list|show|what are)(?: me)?(?: all)?(?: my)? routines|what routines do i have",
         lambda m: ("routines", "list_routines", {})),
        (r"(?P<n>.+)", run),
    ]


def build(core):
    path = routines_path()
    return Feature(skills=[RoutineSkill(path, lambda: core)], rules=make_rules(path))
