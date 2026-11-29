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


class FeatureRoutingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.notes = self.home / "TIRIAS-Workspace" / "notes.txt"
        self.core = TIRIASCore(
            home=self.home, audit_path=self.home / "audit.log",
            speech=QuietSpeech(), voice_input=QuietVoice(),
        )

    def ask(self, text):
        return self.core.handle_command(text)[1]

    def test_features_load_without_problems(self):
        self.ask("flip a coin")
        self.assertEqual(self.core.feature_problems, [])

    def test_date_question(self):
        self.assertTrue(self.ask("what day is it").startswith("Today is"))

    def test_calculator(self):
        self.assertEqual(self.ask("calculate 12 plus 30"), "The answer is 42.")

    def test_unit_conversion(self):
        self.assertEqual(self.ask("convert 5 miles to kilometers"), "5 miles is about 8.047 kilometers.")

    def test_note_is_saved_in_the_workspace(self):
        self.assertEqual(self.ask("take a note: buy milk"), "Note saved.")
        self.assertIn("buy milk", self.notes.read_text())

    def test_clearing_notes_asks_first_and_yes_confirms(self):
        self.ask("take a note: buy milk")
        self.assertIn("Delete all of your saved notes?", self.ask("clear my notes"))
        self.assertEqual(self.core.pending[0], "gateway")
        self.assertIn("buy milk", self.notes.read_text())
        self.assertEqual(self.ask("yes"), "Notes cleared.")
        self.assertEqual(self.notes.read_text(), "")

    def test_cancel_keeps_the_notes(self):
        self.ask("take a note: buy milk")
        self.ask("clear my notes")
        self.ask("cancel")
        self.ask("yes")
        self.assertIn("buy milk", self.notes.read_text())

    def test_ordinary_sentences_are_not_feature_commands(self):
        self.ask("flip a coin")
        self.assertIsNone(self.core._find_request(self.core._feature_rules, "tell me about volcanoes"))


if __name__ == "__main__":
    unittest.main()
