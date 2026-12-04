import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from main import TIRIASCore
from tirias.features.activity import describe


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


class NewFeatureRoutingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.config = self.home / "config"
        env = patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.config)})
        env.start()
        self.addCleanup(env.stop)
        self.core = self.make_core()

    def make_core(self):
        return TIRIASCore(home=self.home, audit_path=self.home / "audit.log", speech=QuietSpeech(),
                          voice_input=QuietVoice(), memory_path=self.home / "memory.sqlite3")

    def ask(self, text):
        return self.core.handle_command(text)[1]

    def write_routines(self, data):
        path = self.config / "tirias" / "routines.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))

    def test_reminders_are_saved_listed_and_cancelled(self):
        self.assertEqual(self.ask("remind me tomorrow at 9 am to send the invoice"),
                         "Reminder set for tomorrow at 9:00 AM: send the invoice.")
        self.assertEqual(self.ask("what are my reminders"),
                         "You have 1 reminder. 1. tomorrow at 9:00 AM, send the invoice.")
        self.assertIn("Cancel your saved reminder?", self.ask("cancel all reminders"))
        self.assertEqual(self.ask("yes"), "Cancelled 1 reminder.")
        self.assertEqual(self.ask("what are my reminders"), "You have no saved reminders.")

    def test_reminders_survive_a_restart(self):
        self.ask("remind me tomorrow at 9 am to send the invoice")
        again = self.make_core()
        self.assertIn("send the invoice", again.handle_command("what are my reminders")[1])

    def test_a_time_that_has_passed_is_refused(self):
        self.assertEqual(self.ask("remind me today at 12 am to test"),
                         "I couldn't do that: That time has already passed.")

    def test_background_tasks_start_the_reminder_watcher(self):
        self.core._ensure_features()
        started = []

        class Fake:
            def start(self):
                started.append(True)

        self.core.background_watchers[:] = [Fake()]
        self.core.start_background_tasks()
        self.assertEqual(started, [True])

    def test_routines_run_their_steps(self):
        self.write_routines({"work mode": ["flip a coin", "what day is it"]})
        self.assertEqual(self.ask("work mode"), "Work Mode: 2 of 2 steps done.")
        self.assertEqual(self.ask("run my work mode routine"), "Work Mode: 2 of 2 steps done.")
        self.assertEqual(self.ask("list my routines"), "You have 1 routine: work mode.")

    def test_a_routine_never_confirms_risky_steps_for_you(self):
        self.write_routines({"night": ["shut down the computer"]})
        self.assertEqual(
            self.ask("run night"),
            "Night: 0 of 1 steps done. Skipped: shut down the computer (needs your confirmation).")
        self.assertIsNone(self.core.pending)
        self.assertIn("no pending action", self.ask("yes"))

    def test_open_a_document_by_name(self):
        docs = self.home / "Documents"
        docs.mkdir()
        (docs / "budget 2026.xlsx").write_text("x")
        opened = []
        with patch("tirias.features.files._open_default", side_effect=opened.append):
            self.assertEqual(self.ask("open the budget spreadsheet"), "Opening budget 2026.xlsx.")
        self.assertEqual(opened, [(docs / "budget 2026.xlsx").resolve()])

    def test_recent_downloads(self):
        downloads = self.home / "Downloads"
        downloads.mkdir()
        (downloads / "invoice.pdf").write_text("x")
        self.assertEqual(self.ask("what did I download recently"), "Your newest downloads are: invoice.pdf.")

    def test_activity_names_for_the_new_skills(self):
        self.assertEqual(describe("reminders", "add_reminder"), "handled a reminder")
        self.assertEqual(describe("routines", "run_routine"), "ran a routine")
        self.assertEqual(describe("file_access", "open_file"), "looked for a file")


if __name__ == "__main__":
    unittest.main()
