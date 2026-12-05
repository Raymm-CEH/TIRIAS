"""Natural-language intent router.

A local model PROPOSES one action from a fixed menu. It never executes anything: its reply is
parsed as JSON, checked against the menu and a strict argument schema, and then handed to the
same gateway paths as typed commands (permissions, validation and the audit log still apply).

Try it without running anything:  python -m tirias.intent "it is too dark in here"
"""

import json
import os
import re
import sys
from dataclasses import dataclass

from jsonschema import Draft202012Validator

NO_ARGS = {"type": "object", "properties": {}, "additionalProperties": False}


def _one(name, schema):
    return {"type": "object", "properties": {name: schema},
            "required": [name], "additionalProperties": False}


def _gateway(skill, action):
    return lambda arguments: ("gateway", skill, action, dict(arguments))


_DELTA = {"type": "integer", "minimum": -50, "maximum": 50}

INTENTS = {
    "volume_change": ("make the speakers louder (positive delta) or quieter (negative delta), -50 to 50",
                      _one("delta", _DELTA), _gateway("volume_control", "change_volume")),
    "volume_set": ("set the speaker volume to an exact percentage, 0 to 100",
                   _one("level", {"type": "integer", "minimum": 0, "maximum": 100}),
                   _gateway("volume_control", "set_volume")),
    "mute": ("mute (muted true) or unmute (muted false) the speakers",
             _one("muted", {"type": "boolean"}), _gateway("volume_control", "set_mute")),
    "brightness_change": ("make the screen brighter (positive delta) or dimmer (negative delta), -50 to 50",
                          _one("delta", _DELTA), _gateway("brightness_control", "change_brightness")),
    "brightness_set": ("set the screen brightness to an exact percentage, 5 to 100",
                       _one("percent", {"type": "integer", "minimum": 5, "maximum": 100}),
                       _gateway("brightness_control", "set_brightness")),
    "media_play": ("start or resume playing music or video", NO_ARGS, _gateway("media_control", "play")),
    "media_pause": ("pause the music or video", NO_ARGS, _gateway("media_control", "pause")),
    "media_next": ("skip to the next song or track", NO_ARGS, _gateway("media_control", "next_track")),
    "media_previous": ("go back to the previous song or track", NO_ARGS,
                       _gateway("media_control", "previous_track")),
    "battery": ("report the battery level", NO_ARGS, _gateway("system_info", "get_battery")),
    "memory": ("report how much memory (RAM) is free", NO_ARGS, _gateway("system_info", "get_memory")),
    "disk": ("report how much disk space is free", NO_ARGS, _gateway("system_info", "get_disk")),
    "cpu": ("report how busy the processor is", NO_ARGS, _gateway("system_info", "get_cpu")),
    "screenshot": ("take a screenshot of the screen", NO_ARGS, _gateway("screenshot", "take_screenshot")),
    "open_app": ("open an application window",
                 _one("app", {"type": "string",
                              "enum": ["browser", "terminal", "settings", "files", "control-center"]}),
                 lambda a: ("launch", a["app"])),
    "switch_window": ("bring an already open window to the front by name, such as firefox",
                      _one("name", {"type": "string", "minLength": 1, "maxLength": 40,
                                    "pattern": r"^[A-Za-z0-9][A-Za-z0-9 ._-]*$"}),
                      _gateway("window_switch", "switch_window")),
}

EXAMPLES = [
    ("it's too quiet in here", "volume_change", {"delta": 10}),
    ("a lot louder please", "volume_change", {"delta": 30}),
    ("I can't see the screen, it's too dark", "brightness_change", {"delta": 20}),
    ("my eyes hurt, tone the screen down", "brightness_change", {"delta": -20}),
    ("is my laptop about to die", "battery", {}),
    ("am I running out of space", "disk", {}),
    ("I want to browse the web", "open_app", {"app": "browser"}),
    ("jump back to firefox", "switch_window", {"name": "firefox"}),
    ("not this song, the next one", "media_next", {}),
    ("who is the president of france", "none", {}),
    ("tell me a joke", "none", {}),
]


def _args_hint(schema):
    props = schema.get("properties", {})
    if not props:
        return "{}"
    parts = []
    for key, spec in props.items():
        if "enum" in spec:
            kind = " or ".join(f'"{v}"' for v in spec["enum"])
        elif spec.get("type") == "boolean":
            kind = "true or false"
        elif spec.get("type") == "integer":
            kind = "integer"
        else:
            kind = "text"
        parts.append(f'"{key}": {kind}')
    return "{" + ", ".join(parts) + "}"


def _build_prompt():
    lines = [
        "You turn a spoken request into exactly one action from a fixed menu.",
        'Reply with JSON only, in the form {"intent": "<name>", "args": {...}}.',
        'If the request is a question, chat, or does not clearly ask for one of these actions, reply '
        '{"intent": "none", "args": {}}.',
        "",
        "Menu:",
    ]
    for name, (description, schema, _route) in INTENTS.items():
        lines.append(f"- {name}: {description}. args: {_args_hint(schema)}")
    lines += ["", "Examples:"]
    for text, name, args in EXAMPLES:
        lines.append(f'"{text}" -> {json.dumps({"intent": name, "args": args})}')
    return "\n".join(lines)


SYSTEM_PROMPT = _build_prompt()


@dataclass(frozen=True)
class Intent:
    name: str
    route: tuple


def _coerce(value, spec):
    kind = spec.get("type")
    if kind == "integer":
        if isinstance(value, str) and re.fullmatch(r"-?\d{1,4}", value.strip()):
            return int(value.strip())
        if isinstance(value, float) and value.is_integer():
            return int(value)
    elif kind == "boolean" and isinstance(value, str):
        lowered = value.strip().casefold()
        if lowered in ("true", "false"):
            return lowered == "true"
    return value


def parse_intent_reply(raw):
    """Turn the model's raw reply into an Intent, or None if it is not a valid menu choice."""
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    name = data.get("intent")
    if not isinstance(name, str) or name not in INTENTS:
        return None
    arguments = data.get("args", {})
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        return None
    _description, schema, route = INTENTS[name]
    props = schema.get("properties", {})
    if not props:
        arguments = {}
    else:
        arguments = {k: (_coerce(v, props[k]) if k in props else v) for k, v in arguments.items()}
    if next(Draft202012Validator(schema).iter_errors(arguments), None) is not None:
        return None
    return Intent(name, route(arguments))


class IntentRouter:
    def __init__(self, client=None, model=None, timeout=20.0):
        self.model = (model or os.getenv("TIRIAS_INTENT_MODEL")
                      or os.getenv("TIRIAS_OLLAMA_MODEL", "qwen2.5:1.5b"))
        self._client = client
        self._timeout = timeout

    def _get_client(self):
        if self._client is None:
            import ollama
            self._client = ollama.Client(
                host=os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434"), timeout=self._timeout)
        return self._client

    def propose(self, text):
        """Return an Intent for a clear action request, else None. Never raises."""
        if not isinstance(text, str) or not text.strip() or len(text) > 300:
            return None
        try:
            response = self._get_client().chat(
                model=self.model,
                messages=[{"role": "system", "content": SYSTEM_PROMPT},
                          {"role": "user", "content": text.strip()}],
                format="json",
                options={"temperature": 0, "num_ctx": 2048},
                keep_alive=os.getenv("TIRIAS_KEEP_ALIVE", "15m"),
            )
            raw = response["message"]["content"]
        except Exception:
            return None
        return parse_intent_reply(raw)


_QUESTION = re.compile(
    r"^\s*(?:who|whom|whose|what|when|where|why|how|which|explain|define|describe|tell me|"
    r"do you know|is there|are there|is it|are you)\b",
    re.IGNORECASE,
)


def looks_like_question(text):
    """True for ordinary questions, which never need the action menu (saves a slow model call)."""
    return bool(_QUESTION.match(str(text or "")))


def warm_up(model=None):
    """Load the local model into memory in the background so the first request is not slow."""
    if os.environ.get("TIRIAS_WARMUP", "1").strip() == "0":
        return False
    try:
        import ollama

        client = ollama.Client(host=os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434"), timeout=60.0)
        name = model or os.getenv("TIRIAS_INTENT_MODEL") or os.getenv("TIRIAS_OLLAMA_MODEL", "qwen2.5:1.5b")
        client.chat(model=name, messages=[], keep_alive=os.getenv("TIRIAS_KEEP_ALIVE", "15m"))
        return True
    except Exception:
        return False


def make_intent_router():
    """The router used by TIRIAS. Set TIRIAS_INTENT=0 to turn natural-language actions off."""
    if os.environ.get("TIRIAS_INTENT", "1").strip() == "0":
        return None
    return IntentRouter()


if __name__ == "__main__":
    request = " ".join(sys.argv[1:]).strip()
    if not request:
        print('usage: python -m tirias.intent "it is too dark in here"')
        sys.exit(2)
    proposal = IntentRouter().propose(request)
    if proposal is None:
        print("Nothing proposed (this would be treated as normal conversation).")
    else:
        print(f"Proposed: {proposal.name} -> {proposal.route}  (nothing was run)")
