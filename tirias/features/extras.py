"""Everyday utilities: coin, dice, random numbers, jokes, today's date, uptime."""

import random
import time
from datetime import datetime

import psutil

from tirias.features.base import (NO_ARGS, NUM, Feature, FeatureSkill,
                                  int_schema, spoken_duration, to_int)

JOKES = [
    "Why do programmers prefer dark mode? Because light attracts bugs.",
    "There are ten kinds of people: those who understand binary and those who don't.",
    "I would tell you a UDP joke, but you might not get it.",
    "Why did the computer go to the doctor? It caught a virus.",
    "A SQL query walks into a bar, walks up to two tables and asks: can I join you?",
    "Why was the laptop cold? It left its windows open.",
]
_SIDES = {"type": "integer", "minimum": 2, "maximum": 1000}
_COUNT = {"type": "integer", "minimum": 1, "maximum": 10}
_BOUND = {"type": "integer", "minimum": -1000000, "maximum": 1000000}


class UtilitiesSkill(FeatureSkill):
    SKILL_ID = "utilities"
    NAME = "Everyday Utilities"
    DESCRIPTION = "Coin flips, dice, random numbers, jokes, the date and computer uptime."
    PERMISSION = "system.read"
    SCHEMAS = {
        "flip_coin": NO_ARGS,
        "roll_dice": {"type": "object", "properties": {"sides": _SIDES, "count": _COUNT},
                      "additionalProperties": False},
        "random_number": {"type": "object", "properties": {"low": _BOUND, "high": _BOUND},
                          "required": ["low", "high"], "additionalProperties": False},
        "tell_joke": NO_ARGS,
        "get_date": NO_ARGS,
        "get_uptime": NO_ARGS,
    }

    def __init__(self, rng=None, now=None, psutil_module=None, time_fn=time.time):
        super().__init__()
        self._rng = rng or random.SystemRandom()
        self._now = now or datetime.now
        self._psutil = psutil_module
        self._time = time_fn

    def _do_flip_coin(self):
        return f"It's {self._rng.choice(['heads', 'tails'])}."

    def _do_roll_dice(self, sides=6, count=1):
        rolls = [self._rng.randint(1, sides) for _ in range(count)]
        if count == 1:
            return f"You rolled a {rolls[0]}."
        return f"You rolled {', '.join(str(r) for r in rolls)}, total {sum(rolls)}."

    def _do_random_number(self, low, high):
        low, high = min(low, high), max(low, high)
        return f"Your number is {self._rng.randint(low, high)}."

    def _do_tell_joke(self):
        return self._rng.choice(JOKES)

    def _do_get_date(self):
        now = self._now()
        return f"Today is {now:%A}, {now:%B} {now.day}, {now.year}."

    def _do_get_uptime(self):
        boot = (self._psutil or psutil).boot_time()
        return f"The computer has been on for {spoken_duration(self._time() - boot)}."


def _fixed(action, **arguments):
    return lambda m: ("utilities", action, dict(arguments))


def _dice_count(match):
    count = to_int(match.group("c"))
    return None if count is None else ("utilities", "roll_dice", {"count": count})


def _number(match):
    return ("utilities", "random_number",
            {"low": int(match.group("lo")), "high": int(match.group("hi"))})


_RANGE = r"number between (?P<lo>-?\d{1,6}) and (?P<hi>-?\d{1,6})"
RULES = [
    (r"(?:flip|toss)(?: a)? coin|heads or tails", _fixed("flip_coin")),
    (r"roll(?: a| the)? (?:die|dice)", _fixed("roll_dice")),
    (r"roll (?P<c>" + NUM + r") dice", _dice_count),
    (r"roll(?: a| an)? (?P<s>\d{1,4})[ -]sided (?:die|dice)",
     lambda m: ("utilities", "roll_dice", {"sides": int(m.group("s"))})),
    (r"(?:pick|choose|give me|generate)(?: a)?(?: random)? " + _RANGE, _number),
    (r"(?:what(?:'s| is) a )?random " + _RANGE, _number),
    (r"tell me (?:a|another) joke|make me laugh|(?:another )?joke", _fixed("tell_joke")),
    (r"what(?:'s| is) (?:the date(?: today)?|today's date|today)|what day is it(?: today)?",
     _fixed("get_date")),
    (r"how long has (?:the|my|this) (?:computer|laptop|pc|machine|system) been (?:on|running|up)"
     r"|(?:system )?uptime", _fixed("get_uptime")),
]


def build(core):
    return Feature(skills=[UtilitiesSkill()], rules=RULES)
