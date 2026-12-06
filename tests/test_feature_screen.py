import os

import pytest

from tirias.features import compile_rules, find_request
from tirias.features.base import Feature
from tirias.features.screen import RULES, ScreenSkill
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager

ROUTE = compile_rules([Feature(skills=[], rules=RULES)])


class Env:
    def __init__(self, screen="Invoice total 450 due Friday", clipboard="hello clipboard",
                 clip_error=None, summarizer=None, permissions=("desktop.interact",)):
        self.calls, self.popups, self.folders = [], [], []

        def run(command):
            self.calls.append(command)
            if command[0] == "scrot":
                self.folders.append(os.path.dirname(command[1]))
                return ""
            if command[0] == "tesseract":
                return screen
            if command[0] == "xclip":
                if clip_error:
                    raise OSError(clip_error)
                return clipboard
            return ""

        skill = ScreenSkill(runner=run, summarizer=summarizer, progress=self.popups.append)
        self.gateway = SkillGateway(SkillManager(), (), audit_path=None)
        ok, errors = self.gateway.add_skill(skill, grantable=set(permissions))
        assert ok, errors

    def ask(self, action):
        return self.gateway.request("screen_reader", action, {}).message


def test_read_the_screen_and_clean_up():
    env = Env()
    assert env.ask("read_screen") == "Done: The screen says: Invoice total 450 due Friday"
    assert [c[0] for c in env.calls] == ["scrot", "tesseract"]
    assert env.calls[1][2:] == ["stdout", "-l", "eng"]
    assert env.popups == ["Reading the screen..."]
    assert not os.path.exists(env.folders[0])


def test_long_text_is_shortened():
    assert Env(screen="word " * 100).ask("read_screen").endswith("... and more.")


def test_empty_screen_and_secrets():
    assert Env(screen="  ").ask("read_screen") == "Failed: I couldn't find any readable text on the screen."
    assert Env(screen="Your password is hunter2").ask("read_screen") == (
        "Failed: That text looks like it contains a password or card number, so I won't read it aloud. "
        "I can summarize it instead.")


def test_summaries_use_the_summarizer():
    seen = []
    env = Env(summarizer=lambda text, what: seen.append((text, what)) or "  Two   short sentences.  ")
    assert env.ask("summarize_screen") == "Done: Two short sentences."
    assert seen == [("Invoice total 450 due Friday", "screen text")]
    assert env.ask("summarize_clipboard") == "Done: Two short sentences."
    assert seen[1] == ("hello clipboard", "copied text")


def test_summary_failures():
    def broken(text, what):
        raise RuntimeError("down")

    assert Env(summarizer=broken).ask("summarize_screen") == \
        "Failed: The local model isn't available right now, so I can't summarize that."
    assert Env(summarizer=lambda text, what: "  ").ask("summarize_screen") == "Failed: The local model gave no summary."


def test_clipboard():
    assert Env().ask("read_clipboard") == "Done: You copied: hello clipboard"
    assert Env(clipboard="").ask("read_clipboard") == "Failed: Your clipboard is empty."
    assert Env(clip_error="Error: target STRING not available").ask("read_clipboard") == \
        "Failed: Your clipboard is empty or does not hold text."
    assert Env(clip_error="xclip is not installed.").ask("read_clipboard") == "Failed: xclip is not installed."


def test_a_missing_screenshot_tool_is_reported_and_cleaned_up():
    folders = []

    def run(command):
        if command[0] == "scrot":
            folders.append(os.path.dirname(command[1]))
            raise OSError("scrot is not installed.")
        return ""

    gateway = SkillGateway(SkillManager(), (), audit_path=None)
    gateway.add_skill(ScreenSkill(runner=run, progress=lambda m: None), grantable={"desktop.interact"})
    assert gateway.request("screen_reader", "read_screen", {}).message == "Failed: scrot is not installed."
    assert not os.path.exists(folders[0])


def test_no_arguments_and_permission():
    env = Env()
    assert not env.gateway.request("screen_reader", "read_screen", {"path": "/etc"}).allowed
    assert not Env(permissions=()).gateway.request("screen_reader", "read_screen", {}).allowed


@pytest.mark.parametrize("text,action", [
    ("what's on my screen", "summarize_screen"), ("what do you see on the screen", "summarize_screen"),
    ("summarize my screen", "summarize_screen"), ("describe what's on my screen", "summarize_screen"),
    ("read my screen", "read_screen"), ("read the screen aloud", "read_screen"),
    ("read what's on my screen", "read_screen"),
    ("what did I copy", "read_clipboard"), ("what's in my clipboard", "read_clipboard"),
    ("read my clipboard", "read_clipboard"),
    ("summarize my clipboard", "summarize_clipboard"), ("summarize what I copied", "summarize_clipboard"),
])
def test_phrases(text, action):
    assert find_request(ROUTE, text) == ("screen_reader", action, {})


@pytest.mark.parametrize("text", [
    "take a screenshot", "what is a screen", "read a book", "what did I say", "summarize the news", "",
])
def test_other_phrases_are_left_alone(text):
    assert find_request(ROUTE, text) is None
