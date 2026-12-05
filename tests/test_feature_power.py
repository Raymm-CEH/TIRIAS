import pytest

from tirias.features import compile_rules, find_request
from tirias.features.base import Feature
from tirias.features.power import RULES, PowerSkill
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager

ROUTE = compile_rules([Feature(skills=[], rules=RULES)])


def make(tmp_path, calls, missing=(), permissions=("system.manage",)):
    def run(command):
        calls.append(command)
        if command[0] in missing:
            raise OSError(f"{command[0]} is not installed.")
        return ""

    manager = SkillManager()
    ok, errors = manager.register_skill(PowerSkill(runner=run))
    assert ok, errors
    assert manager.enable_skill("power")
    return SkillGateway(manager, permissions, audit_path=tmp_path / "audit.log")


def test_lock_screen(tmp_path):
    calls = []
    assert make(tmp_path, calls).request("power", "lock_screen", {}).message == "Done: Screen locked."
    assert calls == [["xflock4"]]


def test_lock_falls_back_when_xflock4_is_missing(tmp_path):
    calls = []
    result = make(tmp_path, calls, missing=("xflock4",)).request("power", "lock_screen", {})
    assert result.message == "Done: Screen locked."
    assert calls == [["xflock4"], ["loginctl", "lock-session"]]


def test_lock_fails_cleanly_when_nothing_works(tmp_path):
    calls = []
    result = make(tmp_path, calls, missing=("xflock4", "loginctl")).request("power", "lock_screen", {})
    assert result.message == "Failed: loginctl is not installed."


def test_sleep_runs_without_asking(tmp_path):
    calls = []
    assert make(tmp_path, calls).request("power", "sleep_computer", {}).message == "Done: Going to sleep."
    assert calls == [["systemctl", "suspend"]]


@pytest.mark.parametrize("action,question,command,done", [
    ("log_out", "Log out of your session? Unsaved work in open programs may be lost.",
     ["xfce4-session-logout", "--logout"], "Done: Logging out."),
    ("restart_computer", "Restart the computer? Unsaved work may be lost.",
     ["systemctl", "reboot"], "Done: Restarting."),
    ("shut_down", "Shut down the computer? Unsaved work may be lost.",
     ["systemctl", "poweroff"], "Done: Shutting down."),
])
def test_risky_actions_ask_first(tmp_path, action, question, command, done):
    calls = []
    gw = make(tmp_path, calls)
    asked = gw.request("power", action, {})
    assert asked.needs_confirmation and not asked.allowed and asked.message == question
    assert calls == []
    assert gw.request("power", action, {}, confirmed=True).message == done
    assert calls == [command]


def test_denied_without_permission(tmp_path):
    calls = []
    gw = make(tmp_path, calls, permissions=())
    assert not gw.request("power", "shut_down", {}, confirmed=True).allowed
    assert not gw.request("power", "lock_screen", {}).allowed
    assert calls == []


def test_extra_arguments_are_denied(tmp_path):
    calls = []
    assert not make(tmp_path, calls).request("power", "lock_screen", {"x": 1}).allowed
    assert calls == []


@pytest.mark.parametrize("text,action", [
    ("lock the screen", "lock_screen"), ("lock my computer", "lock_screen"), ("Lock screen.", "lock_screen"),
    ("put the computer to sleep", "sleep_computer"), ("suspend my laptop", "sleep_computer"),
    ("log me out", "log_out"), ("sign out", "log_out"),
    ("restart the computer", "restart_computer"), ("reboot", "restart_computer"),
    ("restart my laptop", "restart_computer"),
    ("shut down the computer", "shut_down"), ("turn off my laptop", "shut_down"),
    ("power off the pc", "shut_down"), ("shutdown the computer", "shut_down"),
])
def test_phrases(text, action):
    assert find_request(ROUTE, text) == ("power", action, {})


@pytest.mark.parametrize("text", [
    "shut down tirias", "restart the timer", "lock the door", "turn off the lights",
    "what is a reboot", "go to sleep", "log the results", "",
])
def test_other_phrases_are_not_power_commands(text):
    assert find_request(ROUTE, text) is None
