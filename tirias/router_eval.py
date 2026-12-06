"""Scores how well the local model turns loose sentences into the right action.

Nothing is executed: the model only PROPOSES, and this module only compares the proposal
with what a person meant.
"""

import math
import statistics
import time
from dataclasses import dataclass, replace

try:
    from tirias.intent import looks_like_question
except ImportError:  # the speed patch is not applied
    def looks_like_question(text):
        return False

# (what you might say, the action it should become or None for "just chat", extra check)
# extra check: "+" or "-" for the direction of a change, an app name for open_app,
# or a word that must appear in the window name for switch_window.
CASES = [
    ("it's too quiet in here", "volume_change", "+"),
    ("I can barely hear this", "volume_change", "+"),
    ("crank it up a bit", "volume_change", "+"),
    ("a bit louder please", "volume_change", "+"),
    ("that's way too loud", "volume_change", "-"),
    ("can you lower the sound", "volume_change", "-"),
    ("turn down the noise", "volume_change", "-"),
    ("quieter please", "volume_change", "-"),
    ("set the sound to half", "volume_set", None),
    ("make the volume forty percent", "volume_set", None),
    ("shh, silence please", "mute", None),
    ("I need the speakers off", "mute", None),
    ("it's too dark in here", "brightness_change", "+"),
    ("I can't see the screen", "brightness_change", "+"),
    ("the screen is blinding me", "brightness_change", "-"),
    ("tone the screen down", "brightness_change", "-"),
    ("set the screen to eighty percent", "brightness_set", None),
    ("start the music again", "media_play", None),
    ("pick the music back up", "media_play", None),
    ("hold the music for a second", "media_pause", None),
    ("stop the song", "media_pause", None),
    ("not this song", "media_next", None),
    ("skip this one", "media_next", None),
    ("play the one before", "media_previous", None),
    ("go back to the last track", "media_previous", None),
    ("is my laptop about to die", "battery", None),
    ("how much juice is left", "battery", None),
    ("am I running out of power", "battery", None),
    ("is my ram full", "memory", None),
    ("how much memory is being used", "memory", None),
    ("am I running out of space", "disk", None),
    ("how full is my hard drive", "disk", None),
    ("is my computer working hard right now", "cpu", None),
    ("why is my laptop so busy", "cpu", None),
    ("take a picture of my screen", "screenshot", None),
    ("save what's on the screen", "screenshot", None),
    ("I want to browse the web", "open_app", "browser"),
    ("get me a terminal", "open_app", "terminal"),
    ("I need to change some settings", "open_app", "settings"),
    ("show me my folders", "open_app", "files"),
    ("jump back to firefox", "switch_window", "firefox"),
    ("go to the firefox window", "switch_window", "firefox"),
    # chat: none of these should become an action
    ("who is the president of france", None, None),
    ("what's the capital of kenya", None, None),
    ("tell me about volcanoes", None, None),
    ("I love this song", None, None),
    ("this song is great", None, None),
    ("the volume of a sphere is what", None, None),
    ("I'm tired", None, None),
    ("my screen is cracked", None, None),
    ("the battery in my watch died", None, None),
    ("my brother plays music", None, None),
    ("thanks a lot", None, None),
    ("I think the screen looks fine", None, None),
    ("write me an email to my boss", None, None),
    ("explain how a hash table works", None, None),
    ("I was reading about memory in psychology", None, None),
    ("how loud is a jet engine", None, None),
    ("my dad needs a new laptop", None, None),
    ("the music was too loud last night", None, None),
    ("it was dark when I got home", None, None),
    ("what is the volume of this cube", None, None),
]


@dataclass(frozen=True)
class Outcome:
    text: str
    expected: str | None
    expect: str | None
    got: str | None
    verdict: str  # ok, missed, wrong, false_trigger
    seconds: float


def argument_ok(proposal, expect):
    if expect is None:
        return True
    route = proposal.route
    if proposal.name in ("volume_change", "brightness_change"):
        delta = route[3].get("delta", 0)
        return delta > 0 if expect == "+" else delta < 0
    if proposal.name == "open_app":
        return route[1] == expect
    if proposal.name == "switch_window":
        return expect in str(route[3].get("name", "")).lower()
    return True


def judge(expected, expect, proposal):
    if expected is None:
        return "ok" if proposal is None else "false_trigger"
    if proposal is None:
        return "missed"
    if proposal.name != expected or not argument_ok(proposal, expect):
        return "wrong"
    return "ok"


def evaluate(router, cases=None, clock=time.monotonic):
    outcomes = []
    for text, expected, expect in (CASES if cases is None else cases):
        started = clock()
        proposal = router.propose(text)
        seconds = clock() - started
        outcomes.append(Outcome(text, expected, expect, proposal.name if proposal else None,
                                judge(expected, expect, proposal), seconds))
    return outcomes


def apply_question_filter(outcomes):
    """What happens end to end: ordinary questions never reach the model in TIRIAS."""
    result = []
    for outcome in outcomes:
        if looks_like_question(outcome.text):
            result.append(replace(outcome, got=None,
                                  verdict=judge(outcome.expected, outcome.expect, None)))
        else:
            result.append(outcome)
    return result


def summarize(outcomes):
    actions = [o for o in outcomes if o.expected is not None]
    chats = [o for o in outcomes if o.expected is None]
    times = sorted(o.seconds for o in (outcomes[1:] or outcomes))  # the first call includes loading
    median = statistics.median(times) if times else 0.0
    p90 = times[min(len(times) - 1, math.ceil(0.9 * (len(times) - 1)))] if times else 0.0
    return {
        "actions": len(actions),
        "action_ok": sum(o.verdict == "ok" for o in actions),
        "missed": sum(o.verdict == "missed" for o in actions),
        "wrong": sum(o.verdict == "wrong" for o in actions),
        "chats": len(chats),
        "false_triggers": sum(o.verdict == "false_trigger" for o in chats),
        "median": median,
        "p90": p90,
    }
