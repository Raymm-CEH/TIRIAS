import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from main import TIRIASCore
from tirias.skill_system.application_skill import ApplicationSkill
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager

FIREFOX = "/usr/lib/firefox-esr/firefox-esr"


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


class BrowserGatewayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        self.core = TIRIASCore(
            home=self.home,
            audit_path=self.home / "audit.log",
            speech=QuietSpeech(),
            voice_input=QuietVoice(),
        )
        self.gateway_log = self.home / "gateway-audit.log"

    def tearDown(self):
        self.temp.cleanup()

    def test_browser_launch_goes_through_gateway(self):
        with patch("tirias.app_controller.shutil.which", return_value=FIREFOX), \
             patch("tirias.app_controller.subprocess.Popen") as popen:
            result = self.core.launch("browser")
        popen.assert_called_once()
        self.assertEqual(popen.call_args.args[0], [FIREFOX])
        self.assertEqual(result, "Opening browser.")
        outcomes = [json.loads(line)["outcome"]
                    for line in self.gateway_log.read_text().splitlines()]
        self.assertEqual(outcomes, ["allowed"])

    def test_denied_by_gateway_never_starts_a_process(self):
        manager = SkillManager()
        manager.register_skill(ApplicationSkill())
        manager.enable_skill("application_control")
        self.core.gateway = SkillGateway(
            manager, granted_permissions=(), audit_path=self.gateway_log
        )
        with patch("tirias.app_controller.shutil.which", return_value=FIREFOX), \
             patch("tirias.app_controller.subprocess.Popen") as popen:
            result = self.core.launch("browser")
        popen.assert_not_called()
        self.assertIn("couldn't open", result)
        outcomes = [json.loads(line)["outcome"]
                    for line in self.gateway_log.read_text().splitlines()]
        self.assertEqual(outcomes, ["denied"])

    def test_open_firefox_routes_to_browser_launch(self):
        with patch.object(self.core, "launch", return_value="Opening browser.") as launch:
            self.core.handle_command("open firefox")
        launch.assert_called_once_with("browser")


if __name__ == "__main__":
    unittest.main()


class SearchRoutingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        self.core = TIRIASCore(
            home=self.home,
            audit_path=self.home / "audit.log",
            speech=QuietSpeech(),
            voice_input=QuietVoice(),
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_search_command_goes_through_gateway(self):
        with patch("tirias.skill_system.web_skill._open_in_firefox") as opener:
            _, text = self.core.handle_command("open my browser and search for spotify")
        opener.assert_called_once_with("https://duckduckgo.com/?q=spotify")
        self.assertEqual(text, "Searching the web for spotify.")

    def test_normal_question_does_not_search(self):
        with patch("tirias.skill_system.web_skill._open_in_firefox") as opener:
            self.core.handle_command("what is a search engine")
        opener.assert_not_called()


class MigratedLaunchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        self.core = TIRIASCore(
            home=self.home,
            audit_path=self.home / "audit.log",
            speech=QuietSpeech(),
            voice_input=QuietVoice(),
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_terminal_and_settings_launch_through_gateway(self):
        for app, path in (
            ("terminal", "/usr/bin/x-terminal-emulator"),
            ("settings", "/usr/bin/xfce4-settings-manager"),
        ):
            with patch("tirias.app_controller.shutil.which", return_value=path), \
                 patch("tirias.app_controller.subprocess.Popen") as popen:
                result = self.core.launch(app)
            popen.assert_called_once()
            self.assertEqual(popen.call_args.args[0], [path])
            self.assertEqual(result, f"Opening {app}.")

    def test_files_launch_goes_through_folder_skill(self):
        with patch("tirias.skill_system.folder_skill._open_in_file_manager") as opener:
            result = self.core.launch("files", self.core.home)
        opener.assert_called_once_with(self.core.home)
        self.assertEqual(result, "Opening files.")

    def test_files_outside_home_is_denied(self):
        with patch("tirias.skill_system.folder_skill._open_in_file_manager") as opener:
            result = self.core.launch("files", "/etc")
        opener.assert_not_called()
        self.assertIn("couldn't open", result)

    def test_control_center_goes_through_gateway(self):
        with patch("tirias.skill_system.control_center_skill._open_control_center") as opener:
            result = self.core.launch("control-center")
        opener.assert_called_once()
        self.assertEqual(result, "Opening the TIRIAS Control Center.")

    def test_unknown_app_is_refused(self):
        self.assertIn("approved", self.core.launch("calculator"))


class SystemRoutingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        self.core = TIRIASCore(
            home=self.home,
            audit_path=self.home / "audit.log",
            speech=QuietSpeech(),
            voice_input=QuietVoice(),
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_volume_up_goes_through_gateway(self):
        with patch("tirias.skill_system.system_skills._run", return_value="") as run:
            _, text = self.core.handle_command("turn the volume up")
        run.assert_any_call(
            ["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "10%+"]
        )
        self.assertEqual(text, "Volume up.")

    def test_next_song_goes_through_gateway(self):
        with patch("tirias.skill_system.system_skills._run", return_value="") as run:
            _, text = self.core.handle_command("next song")
        run.assert_called_once_with(["playerctl", "next"])
        self.assertEqual(text, "Next track.")

    def test_plain_question_does_not_touch_the_system(self):
        with patch("tirias.skill_system.system_skills._run") as run:
            self.core.handle_command("what is a volume knob")
        run.assert_not_called()


class WindowConfirmationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        self.core = TIRIASCore(
            home=self.home,
            audit_path=self.home / "audit.log",
            speech=QuietSpeech(),
            voice_input=QuietVoice(),
        )
        self.calls = []

        def fake_run(command):
            self.calls.append(command)
            return "0x04600003  0 kali Notes\n" if command[:2] == ["wmctrl", "-l"] else ""

        self.fake_run = fake_run

    def tearDown(self):
        self.temp.cleanup()

    def closes(self):
        return [c for c in self.calls if c[:3] == ["wmctrl", "-i", "-c"]]

    def ask(self):
        with patch("main.find_active_window", return_value=("0x04600003", "Notes")):
            return self.core.handle_command("close this window")[1]

    def test_asks_first_and_does_not_close(self):
        with patch("tirias.skill_system.window_skill._run", self.fake_run):
            text = self.ask()
        self.assertIn("Close the window 'Notes'?", text)
        self.assertEqual(self.core.pending[0], "gateway")
        self.assertEqual(self.closes(), [])

    def test_yes_closes_exactly_that_window(self):
        with patch("tirias.skill_system.window_skill._run", self.fake_run):
            self.ask()
            _, text = self.core.handle_command("yes")
        self.assertEqual(self.closes(), [["wmctrl", "-i", "-c", "0x04600003"]])
        self.assertIsNone(self.core.pending)
        self.assertIn("Notes", text)

    def test_cancel_discards_without_closing(self):
        with patch("tirias.skill_system.window_skill._run", self.fake_run):
            self.ask()
            self.core.handle_command("cancel")
            _, text = self.core.handle_command("yes")
        self.assertEqual(self.closes(), [])
        self.assertIn("no pending action", text)

    def test_expired_request_is_not_run(self):
        with patch("tirias.skill_system.window_skill._run", self.fake_run):
            self.ask()
            self.core.pending[1]["expires"] = 0
            _, text = self.core.handle_command("yes")
        self.assertEqual(self.closes(), [])
        self.assertIn("expired", text)

    def test_refusal_for_own_window_sets_nothing_pending(self):
        with patch("main.find_active_window", side_effect=OSError("That is the window I'm running in")):
            _, text = self.core.handle_command("close this window")
        self.assertIn("running in", text)
        self.assertIsNone(self.core.pending)


class InfoRoutingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        self.core = TIRIASCore(
            home=self.home,
            audit_path=self.home / "audit.log",
            speech=QuietSpeech(),
            voice_input=QuietVoice(),
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_battery_question_goes_through_gateway(self):
        from types import SimpleNamespace
        battery = SimpleNamespace(percent=80, power_plugged=True, secsleft=-2)
        with patch("psutil.sensors_battery", return_value=battery):
            _, text = self.core.handle_command("how's the battery")
        self.assertEqual(text, "Battery is at 80 percent and plugged in.")

    def test_screenshot_is_saved_in_the_screenshot_folder(self):
        def fake_run(command):
            Path(command[1]).write_bytes(b"png")
            return ""

        with patch("tirias.skill_system.system_skills._run", fake_run):
            _, text = self.core.handle_command("take a screenshot")
        shots = list((self.home / "Pictures" / "TIRIAS-Screenshots").glob("tirias-*.png"))
        self.assertEqual(len(shots), 1)
        self.assertIn("Screenshot saved", text)

    def test_plain_question_is_not_a_status_request(self):
        with patch("psutil.sensors_battery") as battery:
            self.core.handle_command("what is a battery")
        battery.assert_not_called()


class WindowSwitchRoutingTests(unittest.TestCase):
    LISTING = "0x04600003  0 Navigator.firefox-esr  kali Mozilla Firefox\n"

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        self.core = TIRIASCore(
            home=self.home,
            audit_path=self.home / "audit.log",
            speech=QuietSpeech(),
            voice_input=QuietVoice(),
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_switch_to_firefox_goes_through_gateway(self):
        calls = []

        def fake_run(command):
            calls.append(command)
            return self.LISTING if command[:2] == ["wmctrl", "-lx"] else ""

        with patch("tirias.skill_system.system_skills._run", fake_run):
            _, text = self.core.handle_command("switch to firefox")
        self.assertIn(["wmctrl", "-i", "-a", "0x04600003"], calls)
        self.assertEqual(text, "Switched to Mozilla Firefox.")

    def test_missing_window_is_reported(self):
        with patch("tirias.skill_system.system_skills._run", return_value=self.LISTING):
            _, text = self.core.handle_command("switch to mousepad")
        self.assertIn("No open window matches", text)


class FakeIntentRouter:
    def __init__(self, intent=None):
        self.intent = intent
        self.calls = []

    def propose(self, text):
        self.calls.append(text)
        return self.intent


class NaturalLanguageRoutingTests(unittest.TestCase):
    def make_core(self, router):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        home = Path(self.temp.name)
        return TIRIASCore(
            home=home,
            audit_path=home / "audit.log",
            speech=QuietSpeech(),
            voice_input=QuietVoice(),
            intent_router=router,
        )

    def test_proposal_runs_through_the_gateway(self):
        from tirias.intent import parse_intent_reply
        router = FakeIntentRouter(parse_intent_reply('{"intent": "volume_change", "args": {"delta": 10}}'))
        core = self.make_core(router)
        with patch("tirias.skill_system.system_skills._run", return_value="") as run:
            _, text = core.handle_command("it is way too quiet in here")
        run.assert_any_call(["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "10%+"])
        self.assertEqual(text, "Volume up.")
        self.assertEqual(router.calls, ["it is way too quiet in here"])

    def test_fixed_phrases_never_consult_the_model(self):
        router = FakeIntentRouter()
        core = self.make_core(router)
        core.handle_command("what time is it")
        self.assertEqual(router.calls, [])

    def test_unknown_text_is_offered_to_the_router_once(self):
        router = FakeIntentRouter(None)
        core = self.make_core(router)
        core.handle_command("tell me something interesting about volcanoes")
        self.assertEqual(len(router.calls), 1)

    def test_router_is_off_by_default(self):
        core = self.make_core(None)
        self.assertIsNone(core.intent_router)
