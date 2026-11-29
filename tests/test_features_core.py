from types import SimpleNamespace

import pytest

from tirias.features import GRANTABLE, compile_rules, find_request, load_features, prepare
from tirias.features.base import NO_ARGS, Feature, FeatureSkill
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager


class Demo(FeatureSkill):
    SKILL_ID = "demo"
    NAME = "Demo"
    DESCRIPTION = "demo"
    PERMISSION = "files.read"
    SCHEMAS = {"ping": NO_ARGS}

    def _do_ping(self):
        return "pong"


class Risky(FeatureSkill):
    SKILL_ID = "risky"
    NAME = "Risky"
    DESCRIPTION = "risky"
    PERMISSION = "system.manage"
    SCHEMAS = {"boom": NO_ARGS}
    SENSITIVE = ("boom",)
    QUESTIONS = {"boom": "Really?"}

    def _do_boom(self):
        return "boom"


@pytest.mark.parametrize("text,expected", [
    ("Yo, hows the battery?", "how's the battery"),
    ("please set a timer for 5 minutes", "set a timer for 5 minutes"),
    ("Hey Jarvis can you flip a coin", "flip a coin"),
    ("  Take a note:   Buy MILK  ", "Take a note: Buy MILK"),
    ("what's today's date please", "what's today's date"),
])
def test_prepare(text, expected):
    assert prepare(text) == expected


def test_prepare_handles_non_text():
    assert prepare(None) == ""


def test_load_features_finds_modules_without_problems():
    core = SimpleNamespace(workspace="/tmp/tirias-check", speak_response=lambda text: True)
    features, problems = load_features(core)
    assert problems == []
    assert len(features) >= 5


def test_find_request_uses_first_match_and_skips_none():
    feature = Feature(skills=[], rules=[
        (r"hello (?P<n>\d+)", lambda m: None),
        (r"hello (?P<n>\w+)", lambda m: ("s", "a", {"n": m.group("n")})),
    ])
    rules = compile_rules([feature])
    assert find_request(rules, "Hello 5") == ("s", "a", {"n": "5"})
    assert find_request(rules, "goodbye") is None


def test_find_request_survives_a_broken_builder():
    def broken(match):
        raise RuntimeError("boom")

    rules = compile_rules([Feature(skills=[], rules=[(r"hi", broken)])])
    assert find_request(rules, "hi") is None


def gateway(tmp_path):
    return SkillGateway(SkillManager(), (), audit_path=tmp_path / "audit.log")


def test_add_skill_grants_only_what_policy_allows(tmp_path):
    denied = gateway(tmp_path)
    ok, errors = denied.add_skill(Demo(), grantable=GRANTABLE)
    assert ok, errors
    assert not denied.request("demo", "ping", {}).allowed

    allowed = gateway(tmp_path)
    allowed.add_skill(Demo(), grantable={"files.read"})
    assert allowed.request("demo", "ping", {}).message == "Done: pong"


def test_sensitive_action_asks_first_then_runs_when_confirmed(tmp_path):
    gw = gateway(tmp_path)
    gw.add_skill(Risky(), grantable=GRANTABLE)
    asked = gw.request("risky", "boom", {})
    assert asked.needs_confirmation and not asked.allowed
    assert asked.message == "Really?"
    assert gw.request("risky", "boom", {}, confirmed=True).message == "Done: boom"
