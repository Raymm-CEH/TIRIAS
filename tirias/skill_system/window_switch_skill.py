"""Window switching: bring an open window to the front by name. Gateway only."""

import re

from tirias.skill_system.system_phrases import _clean
from tirias.skill_system.system_skills import _SystemSkill

ALIASES = {
    "browser": "firefox", "web browser": "firefox", "internet": "firefox",
    "files": "thunar", "file manager": "thunar",
    "editor": "mousepad", "text editor": "mousepad",
}
NAME_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string", "minLength": 1, "maxLength": 40,
                 "pattern": r"^[A-Za-z0-9][A-Za-z0-9 ._-]*$"},
    },
    "required": ["name"],
    "additionalProperties": False,
}
_SWITCH = re.compile(
    r"(?:switch(?: over)? to|focus(?: on)?|bring up)\s+(?:the |my )?(.+?)(?: window| app| application)?"
)
_NAME = re.compile(r"[a-z0-9][a-z0-9 ._-]{0,39}")
_WINDOW_ID = re.compile(r"0x[0-9a-fA-F]{1,10}")


def parse_switch_request(text):
    """Return the window name for 'switch to X' style commands, else None."""
    if not isinstance(text, str):
        return None
    match = _SWITCH.fullmatch(_clean(text))
    if not match:
        return None
    name = match.group(1).strip()
    return name if _NAME.fullmatch(name) else None


class WindowSwitchSkill(_SystemSkill):
    SKILL_ID = "window_switch"
    NAME = "Window Switching"
    DESCRIPTION = "Bring an open application window to the front by name."
    PERMISSION = "windows.control"
    SCHEMAS = {"switch_window": NAME_SCHEMA}

    def _do_switch_window(self, name):
        wanted = name.casefold().strip()
        wanted = ALIASES.get(wanted, wanted)
        by_class, by_title = [], []
        for line in self._run(["wmctrl", "-lx"]).splitlines():
            parts = line.split(None, 4)
            if len(parts) < 4 or not _WINDOW_ID.fullmatch(parts[0]):
                continue
            title = parts[4].strip() if len(parts) == 5 else ""
            if wanted in parts[2].casefold():
                by_class.append((parts[0], title or parts[2]))
            elif title and wanted in title.casefold():
                by_title.append((parts[0], title))
        matches = by_class or by_title
        if not matches:
            raise OSError(f"No open window matches '{name}'.")
        window_id, title = matches[0]
        self._run(["wmctrl", "-i", "-a", window_id])
        return f"Switched to {title}."
