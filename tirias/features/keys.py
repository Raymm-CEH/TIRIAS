"""Keyboard shortcuts and dictation for the focused window. Never sends keys to a terminal."""

import re

from tirias.features.base import Feature, FeatureSkill, text_schema

KEYMAP = {
    "copy": "ctrl+c", "cut": "ctrl+x", "paste": "ctrl+v", "undo": "ctrl+z",
    "redo": "ctrl+shift+z", "select_all": "ctrl+a", "save": "ctrl+s", "find": "ctrl+f",
    "new_tab": "ctrl+t", "next_tab": "ctrl+Tab", "previous_tab": "ctrl+shift+Tab",
    "refresh": "F5", "zoom_in": "ctrl+equal", "zoom_out": "ctrl+minus",
    "go_back": "alt+Left", "go_forward": "alt+Right",
}
PHRASES = {
    "copy": ["copy", "copy that", "copy this", "copy it", "copy the selection"],
    "cut": ["cut", "cut that", "cut this"],
    "paste": ["paste", "paste that", "paste it", "paste this", "paste here"],
    "undo": ["undo", "undo that", "undo this", "undo it"],
    "redo": ["redo", "redo that"],
    "select_all": ["select all", "select everything"],
    "save": ["save", "save this", "save that", "save it", "save the file", "save the document"],
    "find": ["find", "find on page", "find in page", "find on this page", "search this page"],
    "new_tab": ["new tab", "open a new tab", "open new tab"],
    "next_tab": ["next tab", "go to the next tab"],
    "previous_tab": ["previous tab", "go to the previous tab", "last tab"],
    "refresh": ["refresh", "refresh the page", "refresh this page", "reload", "reload the page",
                "reload this page"],
    "zoom_in": ["zoom in"],
    "zoom_out": ["zoom out"],
    "go_back": ["go back", "back", "go back a page"],
    "go_forward": ["go forward", "forward", "go forward a page"],
}
TERMINAL_WORDS = ("term", "rxvt", "konsole", "kitty", "alacritty", "tilix", "tmux",
                  "yakuake", "guake", "wezterm")


class KeyboardSkill(FeatureSkill):
    SKILL_ID = "keyboard_shortcuts"
    NAME = "Keyboard Shortcuts"
    DESCRIPTION = "Send a fixed set of shortcuts and typed text to the focused window (never a terminal)."
    PERMISSION = "desktop.interact"
    SCHEMAS = {
        "press_shortcut": {
            "type": "object",
            "properties": {"name": {"type": "string", "enum": sorted(KEYMAP)}},
            "required": ["name"],
            "additionalProperties": False,
        },
        "type_text": text_schema("text", 300),
    }

    PRIVATE = ("type_text",)

    def _guard(self):
        window_class = self._run(["xdotool", "getactivewindow", "getwindowclassname"]).strip().casefold()
        if not window_class:
            raise OSError("I can't tell which window is active.")
        if any(word in window_class for word in TERMINAL_WORDS):
            raise OSError("The active window is a terminal, so I won't send keystrokes to it.")

    def _do_press_shortcut(self, name):
        self._guard()
        self._run(["xdotool", "key", "--clearmodifiers", KEYMAP[name]])
        return f"Sent the {name.replace('_', ' ')} shortcut."

    def _do_type_text(self, text):
        self._guard()
        self._run(["xdotool", "type", "--clearmodifiers", "--delay", "10", "--", text])
        return "Typed your text."


def _shortcut_rule(name, phrases):
    pattern = "|".join(re.escape(phrase) for phrase in sorted(phrases, key=len, reverse=True))
    return (pattern, lambda m, shortcut=name: ("keyboard_shortcuts", "press_shortcut", {"name": shortcut}))


def _dictate(match):
    text = " ".join(match.group("t").split())[:300]
    return ("keyboard_shortcuts", "type_text", {"text": text}) if text else None


RULES = [_shortcut_rule(name, phrases) for name, phrases in PHRASES.items()]
RULES.append((r"(?:dictate|type out)(?: this| the following)?:? (?P<t>.+)", _dictate))


def build(core):
    return Feature(skills=[KeyboardSkill()], rules=RULES)
