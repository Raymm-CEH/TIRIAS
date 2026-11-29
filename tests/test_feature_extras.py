from datetime import datetime
from types import SimpleNamespace

import pytest

from tirias.features import compile_rules, find_request
from tirias.features.base import Feature
from tirias.features.extras import JOKES, RULES, UtilitiesSkill
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager

ROUTE = compile_rules([Feature(skills=[], rules=RULES)])


class FakeRng:
    def choice(self, seq):
        return seq[0]

    def randint(self, low, high):
        return low


def gateway(tmp_path, permissions=("system.read",)):
    skill = UtilitiesSkill(
        rng=FakeRng(),
        now=lambda: datetime(2026, 11, 29, 9, 0),
        psutil_module=SimpleNamespace(boot_time=lambda: 1000.0),
        time_fn=lambda: 1000.0 + 3 * 3600 + 12 * 60 + 5,
    )
    manager = SkillManager()
    ok, errors = manager.register_skill(skill)
    assert ok, errors
    assert manager.enable_skill("utilities")
    return SkillGateway(manager, permissions, audit_path=tmp_path / "audit.log")


def test_results(tmp_path):
    gw = gateway(tmp_path)
    assert gw.request("utilities", "flip_coin", {}).message == "Done: It's heads."
    assert gw.request("utilities", "roll_dice", {}).message == "Done: You rolled a 1."
    assert gw.request("utilities", "roll_dice", {"count": 3}).message == "Done: You rolled 1, 1, 1, total 3."
    assert gw.request("utilities", "random_number", {"low": 5, "high": 10}).message == "Done: Your number is 5."
    assert gw.request("utilities", "random_number", {"low": 10, "high": 5}).message == "Done: Your number is 5."
    assert gw.request("utilities", "tell_joke", {}).message == "Done: " + JOKES[0]
    assert gw.request("utilities", "get_date", {}).message == "Done: Today is Sunday, November 29, 2026."
    assert gw.request("utilities", "get_uptime", {}).message == "Done: The computer has been on for 3 hours 12 minutes."


@pytest.mark.parametrize("action,arguments", [
    ("roll_dice", {"sides": 1}), ("roll_dice", {"sides": 1001}), ("roll_dice", {"count": 11}),
    ("random_number", {"low": "a", "high": 5}), ("random_number", {"low": 1}),
    ("flip_coin", {"x": 1}),
])
def test_bad_arguments_are_denied(tmp_path, action, arguments):
    assert not gateway(tmp_path).request("utilities", action, arguments).allowed


def test_denied_without_permission(tmp_path):
    assert not gateway(tmp_path, permissions=()).request("utilities", "flip_coin", {}).allowed


@pytest.mark.parametrize("text,expected", [
    ("flip a coin", ("utilities", "flip_coin", {})),
    ("toss a coin", ("utilities", "flip_coin", {})),
    ("heads or tails", ("utilities", "flip_coin", {})),
    ("roll a dice", ("utilities", "roll_dice", {})),
    ("roll two dice", ("utilities", "roll_dice", {"count": 2})),
    ("roll a 20 sided die", ("utilities", "roll_dice", {"sides": 20})),
    ("pick a number between 1 and 10", ("utilities", "random_number", {"low": 1, "high": 10})),
    ("random number between 5 and 50", ("utilities", "random_number", {"low": 5, "high": 50})),
    ("tell me a joke", ("utilities", "tell_joke", {})),
    ("what's the date", ("utilities", "get_date", {})),
    ("what day is it", ("utilities", "get_date", {})),
    ("how long has my laptop been on", ("utilities", "get_uptime", {})),
])
def test_phrases(text, expected):
    assert find_request(ROUTE, text) == expected


@pytest.mark.parametrize("text", ["what is a coin", "roll over", "what date is the meeting", "who is elon musk"])
def test_conversation_is_not_a_utility_command(text):
    assert find_request(ROUTE, text) is None
