import pytest

from tirias.features import compile_rules, find_request
from tirias.features.base import Feature
from tirias.features.layout import RULES, LayoutSkill
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager

ROUTE = compile_rules([Feature(skills=[], rules=RULES)])
MAX = "maximized_vert,maximized_horz"


def make(tmp_path, calls, active="73400323", permissions=("windows.control",)):
    def run(command):
        calls.append(command)
        return active + "\n" if command == ["xdotool", "getactivewindow"] else ""

    manager = SkillManager()
    ok, errors = manager.register_skill(LayoutSkill(runner=run))
    assert ok, errors
    assert manager.enable_skill("window_layout")
    return SkillGateway(manager, permissions, audit_path=tmp_path / "audit.log")


@pytest.mark.parametrize("action,arguments,command,message", [
    ("minimize_window", {}, ["xdotool", "windowminimize", "73400323"], "Done: Window minimized."),
    ("maximize_window", {}, ["wmctrl", "-i", "-r", "0x04600003", "-b", f"add,{MAX}"], "Done: Window maximized."),
    ("restore_window", {}, ["wmctrl", "-i", "-r", "0x04600003", "-b", f"remove,{MAX}"], "Done: Window restored."),
    ("fullscreen_on", {}, ["wmctrl", "-i", "-r", "0x04600003", "-b", "add,fullscreen"], "Done: Fullscreen on."),
    ("fullscreen_off", {}, ["wmctrl", "-i", "-r", "0x04600003", "-b", "remove,fullscreen"], "Done: Fullscreen off."),
    ("show_desktop", {}, ["wmctrl", "-k", "on"], "Done: Showing the desktop."),
    ("hide_desktop", {}, ["wmctrl", "-k", "off"], "Done: Windows are back."),
    ("go_to_workspace", {"number": 3}, ["wmctrl", "-s", "2"], "Done: Switched to workspace 3."),
])
def test_actions(tmp_path, action, arguments, command, message):
    calls = []
    result = make(tmp_path, calls).request("window_layout", action, arguments)
    assert result.message == message
    assert calls[-1] == command


def test_no_active_window(tmp_path):
    calls = []
    result = make(tmp_path, calls, active="").request("window_layout", "minimize_window", {})
    assert result.message == "Failed: No active window was reported."


@pytest.mark.parametrize("arguments", [{"number": 0}, {"number": 10}, {"number": "2"}, {}, {"number": 2, "x": 1}])
def test_bad_workspace_arguments_are_denied(tmp_path, arguments):
    calls = []
    assert not make(tmp_path, calls).request("window_layout", "go_to_workspace", arguments).allowed
    assert calls == []


def test_denied_without_permission(tmp_path):
    calls = []
    assert not make(tmp_path, calls, permissions=()).request("window_layout", "minimize_window", {}).allowed
    assert calls == []


@pytest.mark.parametrize("text,action,arguments", [
    ("minimize this window", "minimize_window", {}), ("minimise", "minimize_window", {}),
    ("Maximize the window", "maximize_window", {}),
    ("restore this window", "restore_window", {}),
    ("go fullscreen", "fullscreen_on", {}), ("make this fullscreen", "fullscreen_on", {}),
    ("full screen", "fullscreen_on", {}),
    ("exit fullscreen", "fullscreen_off", {}), ("leave full screen", "fullscreen_off", {}),
    ("show the desktop", "show_desktop", {}), ("minimize everything", "show_desktop", {}),
    ("bring my windows back", "hide_desktop", {}),
    ("go to workspace two", "go_to_workspace", {"number": 2}),
    ("go to desktop 3", "go_to_workspace", {"number": 3}),
])
def test_phrases(text, action, arguments):
    assert find_request(ROUTE, text) == ("window_layout", action, arguments)


@pytest.mark.parametrize("text", ["minimize the volume", "fullscreen mode is nice", "go to the desktop", "show me a movie"])
def test_other_phrases_are_not_layout_commands(text):
    assert find_request(ROUTE, text) is None
