import pytest

from tirias.features import compile_rules, find_request
from tirias.features.base import Feature
from tirias.features.remembering import REFUSAL, MemorySkill, find_keys, looks_secret, make_rules
from tirias.memory import LocalMemory
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager


def setup(tmp_path, granted=("files.write",)):
    memory = LocalMemory(tmp_path / "m.sqlite3")
    audits = []
    gateway = SkillGateway(SkillManager(), (), audit_path=tmp_path / "audit.log")
    ok, errors = gateway.add_skill(MemorySkill(lambda: memory, audits.append), grantable=set(granted))
    assert ok, errors
    return gateway, memory, audits


def save(gateway, key, value):
    return gateway.request("memory", "remember_fact", {"key": key, "value": value})


def test_remember_then_recall(tmp_path):
    gateway, memory, audits = setup(tmp_path)
    assert save(gateway, "Meeting Time", "at three").message == "Done: Remembered: meeting time."
    assert memory.recall("meeting time") == "at three"
    assert audits == ["explicit_memory_saved"]
    result = gateway.request("memory", "recall_fact", {"query": "my meeting time"})
    assert result.message == "Done: For meeting time, I have: at three"
    assert gateway.request("memory", "recall_fact", {"query": "meeting"}).message == result.message


def test_unknown_recall(tmp_path):
    gateway, *_rest = setup(tmp_path)
    result = gateway.request("memory", "recall_fact", {"query": "banana"})
    assert result.message == "Done: I don't have anything saved about banana."


def test_ambiguous_recall_lists_the_choices(tmp_path):
    gateway, *_rest = setup(tmp_path)
    save(gateway, "meeting time", "three")
    save(gateway, "meeting room", "b12")
    message = gateway.request("memory", "recall_fact", {"query": "meeting"}).message
    assert "several" in message and "meeting time" in message and "meeting room" in message


def test_forget_one(tmp_path):
    gateway, memory, audits = setup(tmp_path)
    save(gateway, "meeting time", "three")
    result = gateway.request("memory", "forget_fact", {"query": "my meeting time"})
    assert result.message == "Done: Forgot the saved entry for meeting time."
    assert memory.recall("meeting time") is None
    assert audits[-1] == "explicit_memory_deleted"
    assert gateway.request("memory", "forget_fact", {"query": "banana"}).message == \
        "Done: No saved entry exists for banana."


def test_ambiguous_forget_deletes_nothing(tmp_path):
    gateway, memory, _audits = setup(tmp_path)
    save(gateway, "meeting time", "three")
    save(gateway, "meeting room", "b12")
    result = gateway.request("memory", "forget_fact", {"query": "meeting"})
    assert result.message.startswith("Failed: That could mean several things")
    assert len(memory.list_keys()) == 2


def test_list(tmp_path):
    gateway, *_rest = setup(tmp_path)
    assert gateway.request("memory", "list_facts", {}).message == "Done: I have no saved memories."
    save(gateway, "Meeting Time", "three")
    save(gateway, "Parking Spot", "level two")
    assert gateway.request("memory", "list_facts", {}).message == \
        "Done: I remember 2 things: meeting time, parking spot."


def test_forget_all_asks_first(tmp_path):
    gateway, memory, _audits = setup(tmp_path)
    save(gateway, "a one", "1")
    save(gateway, "b two", "2")
    asked = gateway.request("memory", "forget_all", {})
    assert asked.needs_confirmation and not asked.allowed
    assert asked.message == "Delete all 2 saved memories?"
    assert len(memory.list_keys()) == 2
    done = gateway.request("memory", "forget_all", {}, confirmed=True)
    assert done.message == "Done: Forgot all 2 saved memories."
    assert memory.list_keys() == []


@pytest.mark.parametrize("key,value", [
    ("my password", "hunter2"), ("wifi", "the passcode is 1234"), ("api key", "abc"),
    ("card", "4111 1111 1111 1111"), ("bank", "my pin is 4321"),
])
def test_secrets_are_refused(tmp_path, key, value):
    gateway, memory, _audits = setup(tmp_path)
    assert save(gateway, key, value).message == "Failed: " + REFUSAL
    assert memory.list_keys() == []


def test_ordinary_numbers_are_not_secrets():
    assert not looks_secret("call mom on 0712345678")
    assert not looks_secret("the meeting is at 3 pm")
    assert looks_secret("4111-1111-1111-1111")


@pytest.mark.parametrize("arguments", [
    {"key": "x" * 81, "value": "v"}, {"key": "k", "value": ""}, {"key": "k\nj", "value": "v"},
    {"key": "k", "value": "v", "extra": 1}, {"key": "k"},
])
def test_bad_arguments_are_denied(tmp_path, arguments):
    gateway, memory, _audits = setup(tmp_path)
    assert not gateway.request("memory", "remember_fact", arguments).allowed
    assert memory.list_keys() == []


def test_denied_without_permission(tmp_path):
    gateway, memory, _audits = setup(tmp_path, granted=())
    assert not save(gateway, "k", "v").allowed
    assert memory.list_keys() == []


def test_find_keys():
    keys = ["meeting time", "parking spot", "dog's name"]
    assert find_keys(keys, "my meeting time") == ["meeting time"]
    assert find_keys(keys, "meeting") == ["meeting time"]
    assert find_keys(keys, "when is my parking spot today") == ["parking spot"]
    assert find_keys(keys, "weather") == []
    assert find_keys(keys, "it") == []


def route(keys=()):
    return compile_rules([Feature(skills=[], rules=make_rules(lambda: list(keys)))])


@pytest.mark.parametrize("text,expected", [
    ("remember that my meeting time is three",
     ("memory", "remember_fact", {"key": "meeting time", "value": "three"})),
    ("Remember the dentist is on Friday",
     ("memory", "remember_fact", {"key": "dentist", "value": "on Friday"})),
    ("remember I parked on level two",
     ("memory", "remember_fact", {"key": "i parked on level two", "value": "I parked on level two"})),
    ("do you remember my wifi name", ("memory", "recall_fact", {"query": "wifi name"})),
    ("what have I told you to remember", ("memory", "list_facts", {})),
    ("list my memories", ("memory", "list_facts", {})),
    ("forget everything", ("memory", "forget_all", {})),
    ("forget all my memories", ("memory", "forget_all", {})),
    ("clear my memory", ("memory", "forget_all", {})),
    ("forget my parking spot", ("memory", "forget_fact", {"query": "parking spot"})),
    ("please forget about the dentist", ("memory", "forget_fact", {"query": "dentist"})),
])
def test_phrases(text, expected):
    assert find_request(route(["meeting time"]), text) == expected


def test_questions_are_claimed_only_when_a_memory_matches():
    rules = route(["meeting time"])
    assert find_request(rules, "what's my meeting time") == ("memory", "recall_fact", {"query": "meeting time"})
    assert find_request(rules, "when is my meeting") == ("memory", "recall_fact", {"query": "meeting"})
    assert find_request(rules, "what's the weather like") is None
    assert find_request(rules, "who is elon musk") is None
    assert find_request(rules, "what time is it") is None
    assert find_request(route(), "what's my meeting time") is None


@pytest.mark.parametrize("text", [
    "forget it", "forget that", "forget this", "forget about it", "delete everything",
    "remembering is hard", "I remember when", "",
])
def test_cancel_words_and_chat_are_left_alone(text):
    assert find_request(route(["meeting time"]), text) is None
