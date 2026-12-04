"""Shared building blocks for TIRIAS feature modules."""

from dataclasses import dataclass, field

from tirias.skill_system.interface import ActionSpec
from tirias.skill_system.system_skills import NO_ARGS, _SystemSkill, _int_schema

int_schema = _int_schema
PLAIN_TEXT = r"^[^\x00-\x1f\x7f]+$"

_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
         "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen",
         "eighteen", "nineteen", "twenty"]
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
        "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
WORDS = {word: number for number, word in enumerate(_ONES)}
WORDS.update(TENS)
NUMBER_WORDS = "|".join(sorted(WORDS, key=len, reverse=True))
COMPOUND = (r"(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)"
            r"[ -](?:one|two|three|four|five|six|seven|eight|nine)")
NUM = r"(?:\d{1,6}|" + COMPOUND + "|" + NUMBER_WORDS + r"|an?)"
UNIT = r"(?:seconds?|secs?|minutes?|mins?|hours?|hrs?)"


@dataclass
class Feature:
    """Skills for the gateway plus phrase rules: (regex, builder(match) -> (skill, action, args))."""
    skills: list
    rules: list = field(default_factory=list)


class FeatureSkill(_SystemSkill):
    """A skill whose actions are methods named _do_<action>. List risky actions in SENSITIVE."""
    SENSITIVE = ()
    PRIVATE = ()
    QUESTIONS = {}

    def action_specs(self) -> dict:
        return {
            action: ActionSpec(permission=self.PERMISSION, schema=schema,
                               sensitive=action in self.SENSITIVE,
                               private_args=action in self.PRIVATE)
            for action, schema in self.SCHEMAS.items()
        }

    def describe_action(self, action, arguments):
        return self.QUESTIONS.get(action, f"Run {self.NAME}: {action}?")


def text_schema(name="text", max_len=300):
    return {
        "type": "object",
        "properties": {name: {"type": "string", "minLength": 1, "maxLength": max_len,
                              "pattern": PLAIN_TEXT}},
        "required": [name],
        "additionalProperties": False,
    }


def to_int(text):
    """'5', 'five' or 'forty five' to an int, else None."""
    cleaned = str(text).strip().lower().replace("-", " ")
    if cleaned.isdigit():
        return int(cleaned)
    if cleaned in ("a", "an"):
        return 1
    if cleaned in WORDS:
        return WORDS[cleaned]
    parts = cleaned.split()
    if len(parts) == 2 and parts[0] in TENS and parts[1] in WORDS and 1 <= WORDS[parts[1]] <= 9:
        return TENS[parts[0]] + WORDS[parts[1]]
    return None


def unit_seconds(number, unit):
    value = to_int(number)
    if value is None:
        return None
    unit = unit.lower()
    return value * (3600 if unit.startswith("h") else 60 if unit.startswith("m") else 1)


def spoken_duration(seconds):
    seconds = max(0, int(seconds))
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, secs = divmod(rest, 60)
    parts = []
    for value, word in ((days, "day"), (hours, "hour"), (minutes, "minute")):
        if value:
            parts.append(f"{value} {word}{'s' if value != 1 else ''}")
    if secs and not days and not hours:
        parts.append(f"{secs} second{'s' if secs != 1 else ''}")
    return " ".join(parts) if parts else "0 seconds"
