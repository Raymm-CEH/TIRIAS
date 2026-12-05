import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from main import TIRIASCore


class QuietSpeech:
    available = True
    enabled = False

    def enable(self):
        return False

    def disable(self):
        pass

    def speak(self, text):
        return False


class QuietVoice:
    ready = True
    max_seconds = 10

    def status(self):
        return "test"


class Part2RoutingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        home = Path(self.temp.name)
        self.core = TIRIASCore(home=home, audit_path=home / "audit.log",
                               speech=QuietSpeech(), voice_input=QuietVoice())
        self.calls = []

    def ask(self, text):
        return self.core.handle_command(text)[1]

    def fake_run(self, window_class="Firefox"):
        def run(command):
            self.calls.append(command)
            if command[:3] == ["xdotool", "getactivewindow", "getwindowclassname"]:
                return window_class + "\n"
            if command == ["xdotool", "getactivewindow"]:
                return "73400323\n"
            return ""
        return run

    def spawn(self):
        return patch("tirias.features.power._spawn",
                     side_effect=lambda command: self.calls.append(command) or "")

    def test_lock_runs_without_asking(self):
        with self.spawn():
            self.assertEqual(self.ask("lock the screen"), "Screen locked.")
        self.assertEqual(self.calls, [["xflock4"]])

    def test_shutdown_asks_then_yes_runs_it(self):
        with self.spawn():
            self.assertIn("Shut down the computer?", self.ask("shut down the computer"))
            self.assertEqual(self.calls, [])
            self.assertEqual(self.ask("yes"), "Shutting down.")
        self.assertEqual(self.calls, [["systemctl", "poweroff"]])

    def test_shutdown_cancel_runs_nothing(self):
        with self.spawn():
            self.ask("shut down the computer")
            self.ask("cancel")
            self.ask("yes")
        self.assertEqual(self.calls, [])

    def test_copy_shortcut(self):
        with patch("tirias.skill_system.system_skills._run", self.fake_run()):
            self.assertEqual(self.ask("copy that"), "Sent the copy shortcut.")
        self.assertIn(["xdotool", "key", "--clearmodifiers", "ctrl+c"], self.calls)

    def test_terminal_is_protected(self):
        with patch("tirias.skill_system.system_skills._run", self.fake_run("Xfce4-terminal")):
            text = self.ask("paste")
        self.assertEqual(
            text, "I couldn't do that: The active window is a terminal, so I won't send keystrokes to it.")
        self.assertNotIn(["xdotool", "key", "--clearmodifiers", "ctrl+v"], self.calls)

    def test_dictation(self):
        with patch("tirias.skill_system.system_skills._run", self.fake_run()):
            self.assertEqual(self.ask("dictate hello world"), "Typed your text.")
        self.assertIn(["xdotool", "type", "--clearmodifiers", "--delay", "10", "--", "hello world"], self.calls)

    def test_minimize(self):
        with patch("tirias.skill_system.system_skills._run", self.fake_run()):
            self.assertEqual(self.ask("minimize this window"), "Window minimized.")
        self.assertIn(["xdotool", "windowminimize", "73400323"], self.calls)

    def test_youtube_search(self):
        with patch("tirias.features.shortcuts._open_in_firefox") as opener:
            self.assertEqual(self.ask("search youtube for lofi"), "Searching YouTube for lofi.")
        opener.assert_called_once_with("https://www.youtube.com/results?search_query=lofi")

    def test_weather(self):
        with patch("tirias.features.shortcuts._open_in_firefox") as opener:
            self.assertEqual(self.ask("what's the weather in Mombasa"), "Looking up the weather in Mombasa.")
        opener.assert_called_once_with("https://duckduckgo.com/?q=weather+Mombasa")

    def test_open_text_editor(self):
        with patch("tirias.app_controller.shutil.which", return_value="/usr/bin/mousepad"), \
             patch("tirias.app_controller.subprocess.Popen") as popen:
            self.assertEqual(self.ask("open the text editor"), "Opening Mousepad.")
        self.assertEqual(popen.call_args.args[0], ["/usr/bin/mousepad"])


if __name__ == "__main__":
    unittest.main()
