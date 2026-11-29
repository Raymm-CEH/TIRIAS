import pytest

from tirias.features import compile_rules, find_request
from tirias.features.base import Feature
from tirias.features.keys import KEYMAP, PHRASES, RULES, KeyboardSkill
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager

ROUTE = compile_rules([Feature(skills=[], rules=RULES)])


def make(tmp_path, calls, window_class="Firefox", permissions=("desktop.interact",)):
    def run(command):
        calls.append(command)
        if command[:3] == ["xdotool", "getactivewindow", "getwindowclassname"]:
            return window_class + "\n"
        return ""

    manager = SkillManager()
    ok, errors = manager.register_skill(KeyboardSkill(runner=run))
    assert ok, errors
    assert manager.enable_skill("keyboard_shortcuts")
    return SkillGateway(manager, permissions, audit_path=tmp_path / "audit.log")


def sent(calls):
    return [c for c in calls if c[:2] in (["xdotool", "key"], ["xdotool", "type"])]


def test_every_shortcut_has_phrases():
    assert set(PHRASES) == set(KEYMAP)


def test_copy(tmp_path):
    calls = []
    result = make(tmp_path, calls).request("keyboard_shortcuts", "press_shortcut", {"name": "copy"})
    assert result.message == "Done: Sent the copy shortcut."
    assert sent(calls) == [["xdotool", "key", "--clearmodifiers", "ctrl+c"]]


@pytest.mark.parametrize("name", sorted(KEYMAP))
def test_every_shortcut_runs(tmp_path, name):
    calls = []
    assert make(tmp_path, calls).request("keyboard_shortcuts", "press_shortcut", {"name": name}).allowed
    assert sent(calls) == [["xdotool", "key", "--clearmodifiers", KEYMAP[name]]]


@pytest.mark.parametrize("window_class", ["Xfce4-terminal", "gnome-terminal-server", "XTerm", "konsole", "Alacritty"])
def test_terminals_never_receive_keys(tmp_path, window_class):
    calls = []
    gw = make(tmp_path, calls, window_class=window_class)
    for action, arguments in (("press_shortcut", {"name": "paste"}), ("type_text", {"text": "rm -rf"})):
        result = gw.request("keyboard_shortcuts", action, arguments)
        assert result.message == "Failed: The active window is a terminal, so I won't send keystrokes to it."
    assert sent(calls) == []


def test_type_text(tmp_path):
    calls = []
    result = make(tmp_path, calls).request("keyboard_shortcuts", "type_text", {"text": "-rf hello world"})
    assert result.message == "Done: Typed your text."
    assert sent(calls) == [["xdotool", "type", "--clearmodifiers", "--delay", "10", "--", "-rf hello world"]]


@pytest.mark.parametrize("action,arguments", [
    ("press_shortcut", {"name": "delete_everything"}), ("press_shortcut", {"name": "copy", "extra": 1}),
    ("press_shortcut", {}), ("type_text", {"text": ""}), ("type_text", {"text": "a\nb"}),
    ("type_text", {"text": "x" * 301}), ("type_text", {"text": 5}),
])
def test_bad_arguments_are_denied(tmp_path, action, arguments):
    calls = []
    assert not make(tmp_path, calls).request("keyboard_shortcuts", action, arguments).allowed
    assert calls == []


def test_denied_without_permission(tmp_path):
    calls = []
    gw = make(tmp_path, calls, permissions=())
    assert not gw.request("keyboard_shortcuts", "press_shortcut", {"name": "copy"}).allowed
    assert calls == []


@pytest.mark.parametrize("text,name", [
    ("copy that", "copy"), ("Paste", "paste"), ("select all", "select_all"), ("save this", "save"),
    ("new tab", "new_tab"), ("next tab", "next_tab"), ("refresh the page", "refresh"),
    ("zoom in", "zoom_in"), ("go back", "go_back"), ("undo that", "undo"),
])
def test_shortcut_phrases(text, name):
    assert find_request(ROUTE, text) == ("keyboard_shortcuts", "press_shortcut", {"name": name})


@pytest.mark.parametrize("text,expected", [
    ("dictate hello world", "hello world"),
    ("Dictate: Meet me at five", "Meet me at five"),
    ("type out my address", "my address"),
])
def test_dictation_phrases(text, expected):
    assert find_request(ROUTE, text) == ("keyboard_shortcuts", "type_text", {"text": expected})


@pytest.mark.parametrize("text", [
    "copy and paste is useful", "what does paste mean", "type of car", "save the planet",
    "go back to sleep", "dictation is hard", "",
])
def test_other_phrases_are_not_key_commands(text):
    assert find_request(ROUTE, text) is None
