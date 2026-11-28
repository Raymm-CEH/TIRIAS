import pytest

from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager
from tirias.skill_system.window_switch_skill import WindowSwitchSkill, parse_switch_request

LISTING = (
    "0x04600003  0 Navigator.firefox-esr  kali Mozilla Firefox\n"
    "0x04800005  0 mousepad.Mousepad  kali Untitled - Mousepad\n"
    "0x04a00007 -1 xfce4-panel.Xfce4-Panel  kali xfce4-panel\n"
)


def make(tmp_path, calls, granted=("windows.control",)):
    def run(command):
        calls.append(command)
        return LISTING if command[:2] == ["wmctrl", "-lx"] else ""

    manager = SkillManager()
    ok, errors = manager.register_skill(WindowSwitchSkill(runner=run))
    assert ok, errors
    assert manager.enable_skill("window_switch")
    return SkillGateway(manager, granted, audit_path=tmp_path / "audit.log")


def switches(calls):
    return [c for c in calls if c[:3] == ["wmctrl", "-i", "-a"]]


def test_switch_by_window_class(tmp_path):
    calls = []
    result = make(tmp_path, calls).request("window_switch", "switch_window", {"name": "firefox"})
    assert result.allowed and result.message == "Done: Switched to Mozilla Firefox."
    assert switches(calls) == [["wmctrl", "-i", "-a", "0x04600003"]]


def test_alias_browser_means_firefox(tmp_path):
    calls = []
    make(tmp_path, calls).request("window_switch", "switch_window", {"name": "browser"})
    assert switches(calls) == [["wmctrl", "-i", "-a", "0x04600003"]]


def test_switch_by_title(tmp_path):
    calls = []
    make(tmp_path, calls).request("window_switch", "switch_window", {"name": "untitled"})
    assert switches(calls) == [["wmctrl", "-i", "-a", "0x04800005"]]


def test_no_match_is_reported_and_nothing_runs(tmp_path):
    calls = []
    result = make(tmp_path, calls).request("window_switch", "switch_window", {"name": "zzz"})
    assert result.message == "Failed: No open window matches 'zzz'."
    assert switches(calls) == []


@pytest.mark.parametrize("name", ["", "bad;name", "$(reboot)", "x" * 41, "-rf", 5])
def test_bad_names_are_denied(tmp_path, name):
    calls = []
    assert not make(tmp_path, calls).request("window_switch", "switch_window", {"name": name}).allowed
    assert calls == []


def test_denied_without_permission(tmp_path):
    calls = []
    gw = make(tmp_path, calls, granted=())
    assert not gw.request("window_switch", "switch_window", {"name": "firefox"}).allowed
    assert calls == []


@pytest.mark.parametrize("text,expected", [
    ("switch to firefox", "firefox"),
    ("Switch to the Terminal window.", "terminal"),
    ("focus on mousepad", "mousepad"),
    ("bring up my files", "files"),
])
def test_switch_phrases(text, expected):
    assert parse_switch_request(text) == expected


@pytest.mark.parametrize("text", [
    "switch to", "focus", "go to my downloads", "switch off the lights",
    "switch to firefox; reboot", "who is elon musk", "", None,
])
def test_other_phrases_are_not_switch_commands(text):
    assert parse_switch_request(text) is None
