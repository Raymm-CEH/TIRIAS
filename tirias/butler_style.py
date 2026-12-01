"""Rewrites short replies in a butler's manner. Only used for what is spoken aloud."""

import re

PREFIXES = ("Very good, sir.", "Certainly, sir.", "Right away, sir.")
_FAIL = re.compile(r"^I couldn't (.*)$", re.S)
_SKIP_START = ("i ", "i'", "good ", "very good", "certainly", "right away", "yes", "no ")


def butlerize(text, count=0):
    """Give short action confirmations a butler's prefix; soften failures. Leave the rest alone."""
    clean = " ".join(str(text or "").split())
    if not clean:
        return clean
    failed = _FAIL.match(clean)
    if failed:
        return "I'm afraid I couldn't " + failed.group(1)
    lowered = clean.lower()
    if "?" in clean or len(clean) > 45 or lowered.startswith(_SKIP_START):
        return clean
    return f"{PREFIXES[count % len(PREFIXES)]} {clean}"
