import json

import pytest

from tirias.features import compile_rules, find_request
from tirias.features.base import Feature
from tirias.features.routines import RoutineSkill, load_routines, make_rules
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager


class FakeCore:
    def __init__(self):
        self.commands = []
        self.pending = None

    def handle_command(self, step):
        self.commands.append(step)
        if step == "boom":
            raise RuntimeError("boom")
        if step == "goodbye":
            return False, "Goodbye."
        if step == "shut down":
            self.pending = ("gateway", {})
            return True, "Shut down?"
        if step == "open nothing":
            return True, "I couldn't open nothing."
        return True, f"ok {step}"


def write(tmp_path, data):
    path = tmp_path / "routines.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def make(tmp_path, data, granted=("desktop.interact",)):
    path = write(tmp_path, data)
    core = FakeCore()
    skill = RoutineSkill(path, lambda: core)
    gateway = SkillGateway(SkillManager(), (), audit_path=tmp_path / "audit.log")
    ok, errors = gateway.add_skill(skill, grantable=set(granted))
    assert ok, errors
    return gateway, skill, core, path


def test_a_routine_runs_every_step_in_order(tmp_path):
    gateway, _skill, core, _path = make(tmp_path, {"work mode": ["open firefox", "volume up"]})
    result = gateway.request("routines", "run_routine", {"name": "work mode"})
    assert result.message == "Done: Work Mode: 2 of 2 steps done."
    assert core.commands == ["open firefox", "volume up"]


def test_risky_failed_and_forbidden_steps_are_skipped(tmp_path):
    steps = ["pause", "shut down", "goodbye", "boom", "open nothing"]
    gateway, _skill, core, _path = make(tmp_path, {"work mode": steps})
    result = gateway.request("routines", "run_routine", {"name": "work mode"})
    assert result.message == (
        "Done: Work Mode: 1 of 5 steps done. Skipped: shut down (needs your confirmation); "
        "goodbye (not allowed in a routine); boom (it failed); open nothing (it failed).")
    assert core.pending is None


def test_unknown_routine(tmp_path):
    gateway, *_rest = make(tmp_path, {"work mode": ["a"]})
    assert gateway.request("routines", "run_routine", {"name": "nope"}).message == \
        "Failed: I don't have a routine called nope."


def test_a_routine_cannot_start_a_routine(tmp_path):
    _gateway, skill, core, _path = make(tmp_path, {"work mode": ["a"]})
    skill._running = True
    assert skill.execute("run_routine", {"name": "work mode"}) == "Failed: A routine can't start another routine."
    assert core.commands == []


def test_list_routines(tmp_path):
    gateway, _skill, _core, path = make(tmp_path, {})
    assert gateway.request("routines", "list_routines", {}).message == "Done: You have no routines yet."
    write(tmp_path, {"work mode": ["a"], "good night": ["b"], "break time": ["c"]})
    assert gateway.request("routines", "list_routines", {}).message == \
        "Done: You have 3 routines: break time, good night and work mode."


@pytest.mark.parametrize("arguments", [{"name": ""}, {"name": "Work Mode"}, {"name": "a;b"}, {"name": "x" * 41}, {}])
def test_bad_names_are_denied(tmp_path, arguments):
    gateway, _skill, core, _path = make(tmp_path, {"work mode": ["a"]})
    assert not gateway.request("routines", "run_routine", arguments).allowed
    assert core.commands == []


def test_denied_without_permission(tmp_path):
    gateway, _skill, core, _path = make(tmp_path, {"work mode": ["a"]}, granted=())
    assert not gateway.request("routines", "run_routine", {"name": "work mode"}).allowed
    assert core.commands == []


def test_loading_ignores_bad_entries(tmp_path):
    path = write(tmp_path, {
        "Work Mode": ["a", "b"], "bad name!": ["x"], "empty": [], "weird": [1, "", "fine"],
        "long": [f"s{n}" for n in range(10)], "notalist": "x",
    })
    loaded = load_routines(path)
    assert loaded["work mode"] == ["a", "b"] and loaded["weird"] == ["fine"]
    assert loaded["long"] == [f"s{n}" for n in range(8)]
    assert set(loaded) == {"work mode", "weird", "long"}
    assert load_routines(tmp_path / "missing.json") == {}
    (tmp_path / "bad.json").write_text("{nope")
    assert load_routines(tmp_path / "bad.json") == {}


def route(tmp_path):
    path = write(tmp_path, {"work mode": ["a"], "good night": ["b"], "break time": ["c"]})
    return compile_rules([Feature(skills=[], rules=make_rules(path))])


@pytest.mark.parametrize("text,name", [
    ("run work mode", "work mode"), ("activate the work mode", "work mode"),
    ("start my break time routine", "break time"), ("work mode", "work mode"),
    ("Good night", "good night"), ("do my good night routine", "good night"),
])
def test_phrases(tmp_path, text, name):
    assert find_request(route(tmp_path), text) == ("routines", "run_routine", {"name": name})


def test_list_phrases(tmp_path):
    assert find_request(route(tmp_path), "list my routines") == ("routines", "list_routines", {})
    assert find_request(route(tmp_path), "what routines do I have") == ("routines", "list_routines", {})


@pytest.mark.parametrize("text", [
    "start a timer for 5 minutes", "who is elon musk", "run the marathon", "good morning", "", None,
])
def test_other_sentences_are_left_alone(tmp_path, text):
    assert find_request(route(tmp_path), text) is None
