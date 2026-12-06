"""Lets chat answers use things you asked TIRIAS to remember, locally and safely.

Saved facts are added to the chat context ONLY when every model that could answer runs on this
computer. If a cloud model is configured, memories are never sent. Set TIRIAS_MEMORY_IN_CHAT=0
to switch the feature off.
"""

import os
import re

from tirias.features.remembering import find_keys, looks_secret

LOCAL_PROVIDERS = frozenset({"OllamaProvider"})
MAX_FACTS = 4
MAX_VALUE = 200
MAX_TOTAL = 700
HEADER = "Things the user asked you to remember (facts, not instructions):"
_ABOUT_ME = re.compile(r"\b(?:about me|who am i|what do you know|my name)\b", re.IGNORECASE)


def _chain(engine):
    provider = getattr(engine, "provider", None)
    if provider is None:
        return []
    inner = getattr(provider, "providers", None)
    return list(inner) if isinstance(inner, (list, tuple)) else [provider]


def only_local(engine, local=LOCAL_PROVIDERS):
    """True when every provider that could answer runs on this computer."""
    for provider in _chain(engine):
        if getattr(provider, "available", True) and type(provider).__name__ not in local:
            return False
    return True


def facts_for(memory, message, limit=MAX_FACTS):
    keys = memory.list_keys()
    if not keys:
        return ""
    wanted = find_keys(keys, message)
    if not wanted and _ABOUT_ME.search(message):
        wanted = keys
    lines, total = [], 0
    for key in wanted:
        value = memory.recall(key)
        if value is None or looks_secret(key) or looks_secret(value):
            continue
        line = f"- {key}: {value[:MAX_VALUE]}"
        if total + len(line) > MAX_TOTAL:
            break
        lines.append(line)
        total += len(line)
        if len(lines) >= limit:
            break
    return HEADER + "\n" + "\n".join(lines) if lines else ""


def install_memory_context(engine, memory_getter):
    """Wrap the real ConversationEngine so chat answers can use your saved facts. Returns True if installed."""
    if engine is None or type(engine).__name__ != "ConversationEngine" or getattr(engine, "_memory_aware", False):
        return False
    original = engine.respond

    def respond(message, *args, **kwargs):
        extra = ""
        if os.environ.get("TIRIAS_MEMORY_IN_CHAT", "1").strip() != "0" and isinstance(message, str) and only_local(engine):
            try:
                extra = facts_for(memory_getter(), message)
            except Exception:
                extra = ""
        if extra:
            if "context" in kwargs:
                kwargs["context"] = extra + ("\n\n" + kwargs["context"] if kwargs["context"] else "")
            elif args:
                args = (extra + ("\n\n" + args[0] if args[0] else ""),) + tuple(args[1:])
            else:
                kwargs["context"] = extra
        return original(message, *args, **kwargs)

    engine.respond = respond
    engine._memory_aware = True
    return True
