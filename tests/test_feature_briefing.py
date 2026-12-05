from datetime import datetime
from types import SimpleNamespace

import pytest

from tirias.features import compile_rules, find_request
from tirias.features.base import Feature
from tirias.features.briefing import RULES, BriefingSkill

ROUTE = compile_rules([Feature(skills=[], rules=RULES)])


class FakeGateway:
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def request(self, skill, action, arguments):
        self.calls.append((skill, action))
        answer = self.answers.get((skill, action))
        if answer is None:
            return SimpleNamespace(allowed=False, message="Denied: no.")
        return SimpleNamespace(allowed=True, message=answer)


FULL = {
    ("utilities", "get_date"): "Done: Today is Wednesday, December 2, 2026.",
    ("system_info", "get_battery"): "Done: Battery is at 80 percent and plugged in.",
    ("notes", "list_tasks"): "Done: You have 1 task. 1. call dad.",
    ("timers", "time_left"): "Done: Nothing is running.",
}


def brief(hour, answers=FULL):
    fake = FakeGateway(answers)
    skill = BriefingSkill(lambda: fake, now=lambda: datetime(2026, 12, 2, hour, 0))
    return skill.execute("daily_briefing", {}), fake


def test_full_briefing_in_the_afternoon():
    text, fake = brief(15)
    assert text == ("Done: Good afternoon, sir. Today is Wednesday, December 2, 2026. "
                    "Battery is at 80 percent and plugged in. You have 1 task. 1. call dad.")
    assert [c[0] for c in fake.calls] == ["utilities", "system_info", "notes", "timers"]


@pytest.mark.parametrize("hour,word", [(8, "morning"), (12, "afternoon"), (20, "evening")])
def test_greeting_fits_the_hour(hour, word):
    assert brief(hour)[0].startswith(f"Done: Good {word}, sir.")


def test_missing_and_empty_parts_are_skipped():
    answers = {("utilities", "get_date"): "Done: Today is Wednesday.",
               ("notes", "list_tasks"): "Done: Your to-do list is empty."}
    assert brief(9, answers)[0] == "Done: Good morning, sir. Today is Wednesday."


@pytest.mark.parametrize("text", [
    "good morning", "Good evening Jarvis", "brief me", "give me my briefing", "catch me up", "start my day",
])
def test_phrases(text):
    assert find_request(ROUTE, text) == ("briefing", "daily_briefing", {})


@pytest.mark.parametrize("text", ["what is a briefing", "good night", "morning", "tell me about my day off"])
def test_other_phrases_are_not_briefings(text):
    assert find_request(ROUTE, text) is None
