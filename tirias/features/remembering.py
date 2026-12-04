"""Natural-language memory: remember, recall and forget. Saved only on this computer, only when asked."""

import re
import sqlite3

from tirias.features.base import NO_ARGS, PLAIN_TEXT, Feature, FeatureSkill

SECRET_WORDS = re.compile(
    r"\b(?:password|passcode|passphrase|token|secret|private key|recovery code|api key|"
    r"seed phrase|security code|cvv|cvc|pin)\b",
    re.IGNORECASE,
)
REFUSAL = "I won't store passwords, PINs, card numbers, recovery codes or other secrets."
STOP = frozenset(
    "a an the my your our his her their this that these those is are was were of it its "
    "to for at on in and or about".split()
)


def _luhn_ok(digits):
    total = 0
    for index, char in enumerate(reversed(digits)):
        number = int(char)
        if index % 2:
            number *= 2
            if number > 9:
                number -= 9
        total += number
    return total % 10 == 0


def looks_secret(text):
    text = str(text)
    if SECRET_WORDS.search(text):
        return True
    for match in re.finditer(r"(?:\d[ -]?){13,19}", text):
        digits = re.sub(r"\D", "", match.group(0))
        if 13 <= len(digits) <= 19 and _luhn_ok(digits):
            return True
    return False


def _tokens(text):
    return [t for t in re.findall(r"[a-z0-9']+", str(text).lower()) if t not in STOP]


def find_keys(keys, query):
    """Stored keys that match what was asked, best first. One exact match wins outright."""
    wanted = _tokens(query)
    if not wanted:
        return []
    wanted_set = set(wanted)
    exact = [k for k in keys if sorted(_tokens(k)) == sorted(wanted)]
    if exact:
        return exact[:1]
    scored = []
    for key in keys:
        have = set(_tokens(key))
        if have and (have <= wanted_set or wanted_set <= have):
            scored.append((len(have & wanted_set), -len(have ^ wanted_set), key))
    scored.sort(reverse=True)
    return [key for _a, _b, key in scored]


_KEY = {"type": "string", "minLength": 1, "maxLength": 80, "pattern": PLAIN_TEXT}
_VALUE = {"type": "string", "minLength": 1, "maxLength": 500, "pattern": PLAIN_TEXT}


def _object(**properties):
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


class MemorySkill(FeatureSkill):
    SKILL_ID = "memory"
    NAME = "Memory"
    DESCRIPTION = "Remember, recall and forget things you ask it to keep, on this computer only."
    PERMISSION = "files.write"
    SCHEMAS = {
        "remember_fact": _object(key=_KEY, value=_VALUE),
        "recall_fact": _object(query=_KEY),
        "forget_fact": _object(query=_KEY),
        "list_facts": NO_ARGS,
        "forget_all": NO_ARGS,
    }
    SENSITIVE = ("forget_all",)
    PRIVATE = ("remember_fact", "recall_fact", "forget_fact")

    def __init__(self, memory, audit=None):
        super().__init__()
        self._source = memory
        self._audit = audit

    def _mem(self):
        return self._source()

    def _note(self, event):
        if self._audit:
            self._audit(event)

    def describe_action(self, action, arguments):
        if action == "forget_all":
            count = len(self._mem().list_keys())
            return "Delete your 1 saved memory?" if count == 1 else f"Delete all {count} saved memories?"
        return super().describe_action(action, arguments)

    def _do_remember_fact(self, key, value):
        key = " ".join(key.lower().split())
        value = " ".join(value.split())
        if looks_secret(key) or looks_secret(value):
            raise OSError(REFUSAL)
        try:
            self._mem().remember(key, value)
        except (ValueError, sqlite3.Error) as error:
            raise OSError(f"I couldn't save that: {error}") from error
        self._note("explicit_memory_saved")
        return f"Remembered: {key}."

    def _matches(self, query):
        return find_keys(self._mem().list_keys(), query)

    def _do_recall_fact(self, query):
        found = self._matches(query)
        if not found:
            return f"I don't have anything saved about {query}."
        if len(found) > 1:
            return f"I have several matches: {', '.join(found[:5])}. Which one?"
        value = self._mem().recall(found[0])
        if value is None:
            return f"I don't have anything saved about {query}."
        return f"For {found[0]}, I have: {value}"

    def _do_forget_fact(self, query):
        found = self._matches(query)
        if not found:
            return f"No saved entry exists for {query}."
        if len(found) > 1:
            raise OSError(f"That could mean several things: {', '.join(found[:5])}. Please say which one.")
        if self._mem().forget(found[0]):
            self._note("explicit_memory_deleted")
            return f"Forgot the saved entry for {found[0]}."
        return f"No saved entry exists for {found[0]}."

    def _do_list_facts(self):
        keys = self._mem().list_keys()
        if not keys:
            return "I have no saved memories."
        more = f" and {len(keys) - 10} more" if len(keys) > 10 else ""
        return (f"I remember {len(keys)} thing{'s' if len(keys) != 1 else ''}: "
                f"{', '.join(keys[:10])}{more}.")

    def _do_forget_all(self):
        count = sum(1 for key in self._mem().list_keys() if self._mem().forget(key))
        if count:
            self._note("explicit_memory_deleted")
        return f"Forgot all {count} saved {'memory' if count == 1 else 'memories'}."


def _squash(text):
    return " ".join(str(text).split())


def make_rules(keys):
    """Phrase rules. `keys` returns the stored memory names, so questions are claimed only when a name matches."""

    def known(query):
        try:
            return bool(find_keys(keys(), query))
        except Exception:
            return False

    def remember_is(match):
        key, value = _squash(match.group("k")).lower(), _squash(match.group("v"))
        if not key or len(key) > 80 or not value or len(value) > 500:
            return None
        return ("memory", "remember_fact", {"key": key, "value": value})

    def remember_free(match):
        text = _squash(match.group("t"))
        key = " ".join(re.findall(r"[A-Za-z0-9']+", text)[:6]).lower()
        if not key or not text or len(text) > 500:
            return None
        return ("memory", "remember_fact", {"key": key[:80], "value": text})

    def recall_explicit(match):
        query = _squash(match.group("k"))[:80]
        return ("memory", "recall_fact", {"query": query}) if query else None

    def recall_guess(match):
        query = _squash(match.group("k"))[:80]
        return ("memory", "recall_fact", {"query": query}) if query and known(query) else None

    def forget_one(match):
        query = _squash(match.group("k"))[:80]
        return ("memory", "forget_fact", {"query": query}) if query else None

    def fixed(action):
        return lambda match: ("memory", action, {})

    return [
        (r"remember(?: that)? (?:(?:my|the|our) )?(?P<k>.+?) (?:is|are|was|were) (?P<v>.+)", remember_is),
        (r"remember(?: that)? (?P<t>.+)", remember_free),
        (r"(?:what do you remember about|do you remember|remind me (?:of|about)|"
         r"tell me what you (?:know|remember) about) (?:(?:my|the) )?(?P<k>.+)", recall_explicit),
        (r"(?:what(?:'s| is| are| was)|when is|where is|who is|how much is|tell me) "
         r"(?:(?:my|the|our) )?(?P<k>.+)", recall_guess),
        (r"(?:what|which) (?:things |facts )?(?:do you|have you) (?:remember|saved|stored)"
         r"|what have i (?:told|asked) you to remember|list (?:my )?(?:saved )?(?:memories|facts)",
         fixed("list_facts")),
        (r"forget (?:all|everything)(?: of)?(?: (?:my|your))?"
         r"(?: (?:memories|memory|saved (?:facts|things|memories)))?"
         r"(?: you (?:know|have saved)(?: about me)?)?"
         r"|(?:forget|erase|delete|clear|wipe|reset|empty) (?:all )?(?:of )?"
         r"(?:(?:my|your|the) )?(?:saved )?(?:memories|memory)",
         fixed("forget_all")),
        (r"forget(?! (?:about )?(?:it|that|this|everything|all)\b)(?: about)? "
         r"(?:(?:my|the|our) )?(?P<k>.+)", forget_one),
    ]


def build(core):
    skill = MemorySkill(lambda: core.memory, getattr(core, "audit", None))
    return Feature(skills=[skill], rules=make_rules(lambda: core.memory.list_keys()))
