"""Lets TIRIAS describe what she can do, by voice."""

import re

from tirias.features.base import NO_ARGS, Feature, FeatureSkill

CATALOG = {
    "apps": ("opening programs", ["open my browser", "open terminal", "open settings", "open my files", "open the text editor"]),
    "web": ("websites and searches", ["search for spotify", "open YouTube", "search YouTube for lofi music", "directions to the airport"]),
    "sound": ("sound", ["turn the volume up", "set volume to 40", "mute"]),
    "screen": ("screen brightness and screenshots", ["brighter", "set brightness to 70", "take a screenshot"]),
    "music": ("music controls", ["pause the music", "next song", "resume"]),
    "windows": ("windows", ["switch to Firefox", "minimize this window", "go fullscreen", "show the desktop", "close this window"]),
    "keyboard": ("keyboard shortcuts and dictation", ["copy that", "paste", "save this", "new tab", "dictate hello world"]),
    "system": ("system information", ["how's the battery", "how much memory is free", "how much disk space is left", "am I online"]),
    "timers": ("timers and reminders", ["set a timer for five minutes", "remind me at five pm to call mom", "what are my reminders"]),
    "notes": ("notes and tasks", ["take a note: buy milk", "read my notes", "add call dad to my to-do list", "what's on my to-do list"]),
    "memory": ("remembering things", ["remember that my meeting time is three", "what's my meeting time", "forget my meeting time"]),
    "math": ("calculations and conversions", ["what is fifteen times twenty three", "convert five miles to kilometers", "what's fifteen percent of two hundred"]),
    "files": ("finding and opening documents", ["open the budget spreadsheet", "find my invoice file", "what did I download recently"]),
    "routines": ("routines", ["work mode", "list my routines"]),
    "power": ("power and locking", ["lock the screen", "put the computer to sleep", "shut down the computer"]),
    "extras": ("everyday extras", ["flip a coin", "roll two dice", "tell me a joke", "what day is it", "how long has my laptop been on"]),
    "online": ("online lookups and the world clock", ["what's the weather in Mombasa", "what is 100 dollars in shillings", "what time is it in Tokyo", "turn on live lookups"]),
    "reader": ("reading your screen and clipboard", ["what's on my screen", "read my screen", "what did I copy", "summarize my clipboard"]),
    "briefing": ("briefings and activity reports", ["good morning", "what did you do today", "what was the last thing you did"]),
}
KEYWORDS = {
    "apps": {"apps", "applications", "programs", "launching", "opening"},
    "web": {"web", "website", "websites", "internet", "browser", "youtube", "maps", "weather", "search", "searching"},
    "sound": {"sound", "volume", "audio", "speakers"},
    "screen": {"screen", "brightness", "display", "screenshot", "screenshots"},
    "music": {"music", "media", "songs", "song", "playback"},
    "windows": {"window", "windows"},
    "keyboard": {"keyboard", "shortcuts", "shortcut", "typing", "dictation", "dictate"},
    "system": {"system", "battery", "cpu", "disk", "network", "wifi", "diagnostics"},
    "timers": {"timer", "timers", "reminder", "reminders", "alarm", "alarms"},
    "notes": {"note", "notes", "task", "tasks", "todo", "to-do", "list"},
    "memory": {"memory", "memories", "remembering", "remember"},
    "math": {"math", "maths", "calculator", "calculation", "calculations", "conversion", "conversions", "units"},
    "files": {"files", "file", "documents", "document", "downloads"},
    "routines": {"routine", "routines"},
    "power": {"power", "shutdown", "lock", "sleep", "restart"},
    "extras": {"extras", "fun", "games", "jokes", "joke", "dice", "coin", "utilities"},
    "online": {"online", "live", "lookup", "lookups", "currency", "exchange", "rates", "world", "clock"},
    "reader": {"clipboard", "reading", "reader", "ocr", "summarize", "summaries", "copied"},
    "briefing": {"briefing", "briefings", "activity", "report", "reports"},
}


class CapabilitiesSkill(FeatureSkill):
    SKILL_ID = "capabilities"
    NAME = "Capabilities"
    DESCRIPTION = "Say what TIRIAS can do, with example phrases (read only)."
    PERMISSION = "system.read"
    SCHEMAS = {
        "list_capabilities": NO_ARGS,
        "describe_capability": {
            "type": "object",
            "properties": {"topic": {"type": "string", "enum": list(CATALOG)}},
            "required": ["topic"],
            "additionalProperties": False,
        },
    }

    def _do_list_capabilities(self):
        labels = [label for label, _examples in CATALOG.values()]
        return ("I can help with " + ", ".join(labels[:-1]) + ", and " + labels[-1]
                + ". Ask what can you do with notes, for example.")

    def _do_describe_capability(self, topic):
        label, examples = CATALOG[topic]
        return f"For {label}, you can say: " + "; ".join(examples[:4]) + "."


def _topic(match):
    words = re.findall(r"[a-z0-9-]+", match.group("t").lower())
    for topic, keys in KEYWORDS.items():
        if any(word in keys for word in words):
            return ("capabilities", "describe_capability", {"topic": topic})
    return None


RULES = [
    (r"what are your (?:capabilities|abilities|features|skills)"
     r"|what (?:features|skills|abilities) do you have"
     r"|what (?:else )?can you help me with|tell me what you can do"
     r"|list (?:all )?(?:of )?(?:your )?(?:capabilities|abilities|features|skills)"
     r"|give me a (?:demo|tour)",
     lambda m: ("capabilities", "list_capabilities", {})),
    (r"what can you do (?:with|for) (?P<t>.+)", _topic),
    (r"how (?:do|can) i use (?:the |my )?(?P<t>.+)", _topic),
    (r"help (?:me )?with (?P<t>.+)", _topic),
]


def build(core):
    return Feature(skills=[CapabilitiesSkill()], rules=RULES)
