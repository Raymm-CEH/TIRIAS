import pytest

from tirias.features import compile_rules, find_request
from tirias.features.base import Feature
from tirias.features.capabilities import CATALOG, KEYWORDS, RULES, CapabilitiesSkill
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager

ROUTE = compile_rules([Feature(skills=[], rules=RULES)])


def gateway(tmp_path, granted=("system.read",)):
    gw = SkillGateway(SkillManager(), (), audit_path=tmp_path / "audit.log")
    ok, errors = gw.add_skill(CapabilitiesSkill(), grantable=set(granted))
    assert ok, errors
    return gw


def test_catalog_and_keywords_agree():
    assert list(CATALOG) == list(KEYWORDS)
    for label, examples in CATALOG.values():
        assert label and 1 <= len(examples) <= 5


def test_list_names_every_area(tmp_path):
    message = gateway(tmp_path).request("capabilities", "list_capabilities", {}).message
    assert message.startswith("Done: I can help with opening programs")
    for label, _examples in CATALOG.values():
        assert label in message


def test_describe_one_area(tmp_path):
    message = gateway(tmp_path).request("capabilities", "describe_capability", {"topic": "sound"}).message
    assert message == "Done: For sound, you can say: turn the volume up; set volume to 40; mute."


@pytest.mark.parametrize("arguments", [{"topic": "everything"}, {}, {"topic": "sound", "x": 1}])
def test_bad_topics_are_denied(tmp_path, arguments):
    assert not gateway(tmp_path).request("capabilities", "describe_capability", arguments).allowed


def test_denied_without_permission(tmp_path):
    assert not gateway(tmp_path, granted=()).request("capabilities", "list_capabilities", {}).allowed


@pytest.mark.parametrize("text", [
    "what are your capabilities", "What features do you have?", "list your abilities",
    "tell me what you can do", "give me a demo", "what else can you help me with",
])
def test_list_phrases(text):
    assert find_request(ROUTE, text) == ("capabilities", "list_capabilities", {})


@pytest.mark.parametrize("text,topic", [
    ("what can you do with notes", "notes"), ("what can you do with the volume", "sound"),
    ("how do I use the timer", "timers"), ("what can you do with windows", "windows"),
    ("help me with reminders", "timers"), ("what can you do with memory", "memory"),
    ("what can you do with the battery", "system"), ("how can I use dictation", "keyboard"),
])
def test_topic_phrases(text, topic):
    assert find_request(ROUTE, text) == ("capabilities", "describe_capability", {"topic": topic})


@pytest.mark.parametrize("text", [
    "what can you do", "what can you do for me", "what can you do with my homework",
    "help me with my homework", "what are your hobbies", "who made you", "",
])
def test_other_phrases_are_left_alone(text):
    assert find_request(ROUTE, text) is None
