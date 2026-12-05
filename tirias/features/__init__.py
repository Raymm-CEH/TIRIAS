"""Drop-in TIRIAS features.

Each module here (except base, and names starting with an underscore) defines build(core)
returning a Feature: skills for the gateway plus phrase rules. The loader registers the skills,
grants ONLY the permissions in GRANTABLE, and routes whole-sentence matches through the gateway.
"""

import importlib
import pkgutil
import re

GRANTABLE = frozenset({
    "desktop.interact", "system.read", "system.manage",
    "files.write", "network.read", "windows.control",
})

_FILLER = re.compile(
    r"^(?:(?:please|yo|hey|ok|okay|so|um|uh|well|tirias|jarvis|can you|could you|would you)[ ,]+)+",
    re.IGNORECASE,
)


def prepare(text):
    """Tidy a typed or spoken sentence for matching, keeping its original capitalization."""
    if not isinstance(text, str):
        return ""
    light = " ".join(text.replace("\u2019", "'").split())
    light = re.sub(r"[.!?]+$", "", light).strip()
    light = _FILLER.sub("", light)
    light = re.sub(r"[ ,]+please$", "", light, flags=re.IGNORECASE)
    light = re.sub(r"\bhows\b", "how's", light, flags=re.IGNORECASE)
    light = re.sub(r"\bwhats\b", "what's", light, flags=re.IGNORECASE)
    return light.strip()


def load_features(core):
    features, problems = [], []
    for info in sorted(pkgutil.iter_modules(__path__), key=lambda item: item.name):
        if info.name.startswith("_") or info.name == "base":
            continue
        try:
            module = importlib.import_module(f"{__name__}.{info.name}")
            features.append(module.build(core))
        except Exception as error:
            problems.append(f"{info.name}: {error}")
    return features, problems


def compile_rules(features):
    return [(re.compile(pattern, re.IGNORECASE), builder)
            for feature in features for pattern, builder in feature.rules]


def find_request(rules, text):
    """Return (skill_id, action, arguments) for the first rule that matches the whole sentence."""
    light = prepare(text)
    if not light:
        return None
    for pattern, builder in rules:
        match = pattern.fullmatch(light)
        if match is None:
            continue
        try:
            request = builder(match)
        except Exception:
            continue
        if request is not None:
            return request
    return None
