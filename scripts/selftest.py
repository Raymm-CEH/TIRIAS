#!/usr/bin/env python3
"""Runs about 120 phrases through the real TIRIAS command router with every action faked.

Nothing real happens: no windows open, no sound changes, no keys are pressed, no files outside a
temporary folder are touched. It only checks that each phrase is understood as a COMMAND and is
not passed to the chat brain.

  python scripts/selftest.py          routing check (no AI needed)
  python scripts/selftest.py --nl     also try loose sentences with the local model (Ollama must be running)
"""
import json
import os
import shutil
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

GROUPS = [
    ("Programs", ["open my browser", "open firefox", "open terminal", "open settings", "open my files",
                  "open control center", "open the text editor"]),
    ("Web", ["search for spotify", "open youtube", "search youtube for lofi music",
             "what's the weather in Mombasa", "directions to nairobi airport"]),
    ("Sound and screen", ["turn the volume up", "set volume to 40", "mute", "unmute", "brighter",
                          "set brightness to 70", "take a screenshot"]),
    ("Music", ["pause the music", "resume", "next song", "go back a song"]),
    ("Windows", ["switch to firefox", "minimize this window", "maximize this window", "go fullscreen",
                 "exit fullscreen", "show the desktop", "bring my windows back", "go to workspace two",
                 "close this window", "cancel"]),
    ("Keyboard", ["copy that", "paste", "select all", "save this", "new tab", "refresh the page",
                  "dictate hello world"]),
    ("System", ["how's the battery", "how much memory is free", "how much disk space is left", "cpu usage",
                "what's my ip address", "am i online", "what wifi am i connected to", "what's using my cpu"]),
    ("Timers and reminders", ["set a timer for 5 minutes", "how much time is left", "cancel the timer",
                              "remind me in 10 minutes to stretch",
                              "remind me tomorrow at 9 am to send the invoice", "what are my reminders",
                              "cancel all reminders", "cancel"]),
    ("Notes", ["take a note: buy milk", "read my notes", "add call dad to my to-do list",
               "what's on my to-do list", "mark task 1 as done", "clear my notes", "cancel"]),
    ("Memory", ["remember that my meeting time is three", "what's my meeting time", "list my memories",
                "forget everything", "cancel", "forget my meeting time",
                "remember that my password is hunter2"]),
    ("Maths", ["what is 15 times 23", "convert 5 miles to kilometers", "what's 15 percent of 200"]),
    ("Extras", ["flip a coin", "roll two dice", "pick a number between 1 and 10", "tell me a joke",
                "what day is it", "how long has my laptop been on"]),
    ("Files", ["find my budget file", "what did I download recently"]),
    ("Routines", ["list my routines", "work mode"]),
    ("Briefing, report, abilities", ["good morning", "what did you do today",
                                     "what was the last thing you did", "what are your capabilities",
                                     "what can you do with notes"]),
    ("Power", ["lock the screen", "put the computer to sleep", "shut down the computer", "cancel",
               "restart the computer", "cancel"]),
]
NL_PHRASES = ["it's too quiet in here", "it's way too bright", "is my laptop about to die",
              "I want to browse the web", "jump back to firefox", "not this song, the next one"]
NL_CHAT = ["who is the president of france"]

LISTING = "0x04600003  0 Navigator.firefox-esr  kali Mozilla Firefox\n"


def fake_run(command):
    """Stands in for every system command (xdotool, wmctrl, wpctl, brightnessctl, scrot, nmcli...)."""
    if command[:3] == ["xdotool", "getactivewindow", "getwindowclassname"]:
        return "Firefox\n"
    if command == ["xdotool", "getactivewindow"]:
        return "73400323\n"
    if command[:2] == ["xdotool", "getwindowpid"]:
        return "1\n"
    if command[:2] in (["wmctrl", "-lx"], ["wmctrl", "-l"]):
        return LISTING
    if command[0] == "brightnessctl" and "-m" in command:
        return "intel_backlight,backlight,9600,50%,19200\n"
    if command[0] == "nmcli":
        return "full\n" if "connectivity" in command else "yes:HomeNet\n"
    if command[0] == "scrot":
        Path(command[1]).write_bytes(b"png")
    return ""


class Quiet:
    available = True
    enabled = False
    ready = True
    max_seconds = 10

    def enable(self):
        return False

    def disable(self):
        pass

    def speak(self, text):
        return False

    def status(self):
        return "selftest"


class Chat:
    def respond(self, message, context=""):
        return "CHAT"


def routed(reply):
    return reply != "CHAT" and not str(reply).startswith("I don't recognize")


def check(core, title, phrases, want_chat=False):
    print(f"\n== {title} ==")
    failed = []
    for phrase in phrases:
        try:
            _keep, reply = core.handle_command(phrase)
        except Exception as error:
            print(f"  ERROR       {phrase}  ->  {type(error).__name__}: {error}")
            failed.append(phrase)
            continue
        good = (not routed(reply)) if want_chat else routed(reply)
        label = "ok" if good else ("SHOULD BE CHAT" if want_chat else "NOT A COMMAND")
        print(f"  {label:<14}{phrase}  ->  {str(reply)[:90]!r}")
        if not good:
            failed.append(phrase)
    return failed


def main():
    use_model = "--nl" in sys.argv
    router = None
    if use_model:
        from tirias.intent import IntentRouter
        router = IntentRouter()
    tmp = Path(tempfile.mkdtemp(prefix="tirias-selftest-"))
    config = tmp / "config" / "tirias"
    config.mkdir(parents=True)
    (config / "routines.json").write_text(json.dumps({"work mode": ["flip a coin"]}))
    os.environ["XDG_CONFIG_HOME"] = str(tmp / "config")
    failures = []
    total = 0
    try:
        with ExitStack() as stack:
            enter = stack.enter_context
            enter(patch("tirias.skill_system.system_skills._run", fake_run))
            enter(patch("tirias.skill_system.window_skill._run", fake_run))
            enter(patch("main.find_active_window", return_value=("0x04600003", "Notes")))
            enter(patch("tirias.features.power._spawn", return_value=""))
            enter(patch("tirias.app_controller.shutil.which", return_value="/usr/bin/fake"))
            enter(patch("tirias.skill_system.web_skill._open_in_firefox"))
            enter(patch("tirias.features.shortcuts._open_in_firefox"))
            enter(patch("tirias.skill_system.folder_skill._open_in_file_manager"))
            enter(patch("tirias.skill_system.control_center_skill._open_control_center"))
            enter(patch("tirias.features.files._open_default"))
            enter(patch("subprocess.Popen", MagicMock()))   # safety net: nothing can really start
            enter(patch("subprocess.run", side_effect=lambda *a, **k: SimpleNamespace(
                returncode=0, stdout="", stderr="")))
            from main import TIRIASCore
            core = TIRIASCore(home=tmp, audit_path=tmp / "audit.log", speech=Quiet(), voice_input=Quiet(),
                              memory_path=tmp / "memory.sqlite3", conversation=Chat(), intent_router=router)
            for title, phrases in GROUPS:
                total += len(phrases)
                failures += check(core, title, phrases)
            if use_model:
                total += len(NL_PHRASES) + len(NL_CHAT)
                failures += check(core, "Loose sentences (local model proposes, gateway decides)", NL_PHRASES)
                failures += check(core, "Questions must stay chat", NL_CHAT, want_chat=True)
            problems = getattr(core, "feature_problems", [])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{total - len(failures)} of {total} phrases behaved as expected.")
    if problems:
        print("Features that failed to load:", problems)
    if failures:
        print("Needs attention:", "; ".join(failures))
    return 1 if (failures or problems) else 0


if __name__ == "__main__":
    sys.exit(main())
