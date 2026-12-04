import tempfile
import unittest
from pathlib import Path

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


class MemoryRoutingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        home = Path(self.temp.name)
        self.core = TIRIASCore(home=home, audit_path=home / "audit.log", speech=QuietSpeech(),
                               voice_input=QuietVoice(), memory_path=home / "memory.sqlite3")

    def ask(self, text):
        return self.core.handle_command(text)[1]

    def test_remember_recall_forget_in_plain_english(self):
        self.assertEqual(self.ask("remember that my meeting time is three"), "Remembered: meeting time.")
        self.assertEqual(self.ask("what's my meeting time"), "For meeting time, I have: three")
        self.assertEqual(self.ask("forget my meeting time"), "Forgot the saved entry for meeting time.")
        self.assertIsNone(self.core.memory.recall("meeting time"))

    def test_the_old_exact_commands_still_work(self):
        self.assertIn("locally", self.ask("remember preferred editor as vim"))
        self.assertEqual(self.ask("what's my preferred editor"), "For preferred editor, I have: vim")
        self.assertIn("Forgot", self.ask("forget preferred editor"))
        self.assertIsNone(self.core.memory.recall("preferred editor"))

    def test_forget_it_is_not_a_memory_command(self):
        self.ask("remember that my meeting time is three")
        self.assertEqual(self.ask("forget it"), "There is no pending action to cancel.")
        self.assertEqual(self.core.memory.recall("meeting time"), "three")

    def test_forget_everything_asks_first(self):
        self.ask("remember that my meeting time is three")
        self.ask("remember my parking spot is level two")
        text = self.ask("forget everything")
        self.assertIn("Delete all 2 saved memories?", text)
        self.assertEqual(len(self.core.memory.list_keys()), 2)
        self.assertEqual(self.ask("yes"), "Forgot all 2 saved memories.")
        self.assertEqual(self.core.memory.list_keys(), [])

    def test_cancelling_keeps_the_memories(self):
        self.ask("remember that my meeting time is three")
        self.ask("forget everything")
        self.ask("cancel")
        self.assertEqual(self.core.memory.recall("meeting time"), "three")

    def test_secrets_are_refused(self):
        text = self.ask("remember that my password is hunter2")
        self.assertIn("won't store", text)
        self.assertEqual(self.core.memory.list_keys(), [])

    def test_good_morning_gives_a_briefing(self):
        text = self.ask("good morning")
        self.assertTrue(text.startswith("Good "))
        self.assertIn("sir", text)

    def test_activity_report_counts_what_was_done(self):
        self.ask("flip a coin")
        self.assertEqual(self.ask("what did you do today"),
                         "Today, I carried out 1 action: answered an everyday question 1 time.")


if __name__ == "__main__":
    unittest.main()
