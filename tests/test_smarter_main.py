import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from main import TIRIASCore
from tirias.conversation import ConversationEngine

GEO = {"results": [{"name": "Mombasa", "country": "Kenya", "latitude": -4.05, "longitude": 39.67}]}
FORECAST = {"current": {"temperature_2m": 29.4, "apparent_temperature": 33.1, "weather_code": 2},
            "daily": {"temperature_2m_max": [31.2], "temperature_2m_min": [25.0],
                      "precipitation_probability_max": [40]}}


def fake_fetch(url):
    return GEO if url.startswith("https://geocoding-api.open-meteo.com/") else FORECAST


class OllamaProvider:
    available = True

    def __init__(self):
        self.prompts = []

    def generate(self, message, instructions):
        self.prompts.append(message)
        return "Noted."


class OpenAIProvider:
    available = True


class Chain:
    available = True

    def __init__(self, *providers):
        self.providers = list(providers)

    def generate(self, message, instructions):
        return self.providers[0].generate(message, instructions)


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


def tz_ok():
    try:
        ZoneInfo("Asia/Tokyo")
        return True
    except ZoneInfoNotFoundError:
        return False


class SmarterTests(unittest.TestCase):
    def make(self, provider=None):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        env = patch.dict(os.environ, {"XDG_CONFIG_HOME": str(home / "config")})
        env.start()
        self.addCleanup(env.stop)
        self.provider = provider or OllamaProvider()
        return TIRIASCore(home=home, audit_path=home / "audit.log", speech=QuietSpeech(),
                          voice_input=QuietVoice(), memory_path=home / "memory.sqlite3",
                          conversation=ConversationEngine(provider=self.provider))

    def test_memory_reaches_the_local_chat_prompt(self):
        core = self.make()
        core.memory.remember("meeting time", "three")
        core.conversation.respond("I'm nervous about my meeting time, any advice?")
        self.assertTrue(any("meeting time: three" in prompt for prompt in self.provider.prompts))

    def test_memory_never_reaches_a_chat_that_may_use_the_cloud(self):
        local = OllamaProvider()
        core = self.make(provider=Chain(local, OpenAIProvider()))
        core.memory.remember("meeting time", "three")
        core.conversation.respond("I'm nervous about my meeting time, any advice?")
        self.assertFalse(any("three" in prompt for prompt in local.prompts))

    def test_live_lookups_are_off_until_you_allow_them(self):
        core = self.make()
        text = core.handle_command("what is 100 dollars in shillings")[1]
        self.assertIn("Live lookups are off", text)

    def test_live_weather_after_turning_it_on(self):
        core = self.make()
        self.assertIn("Allow me to look things up online?", core.handle_command("turn on live lookups")[1])
        self.assertEqual(core.handle_command("yes")[1],
                         "Live lookups are on. I will say when an answer comes from online.")
        with patch("tirias.features.live.fetch_json", fake_fetch):
            text = core.handle_command("what's the weather in Mombasa")[1]
        self.assertTrue(text.startswith("In Mombasa, Kenya it's 29 degrees"))

    @unittest.skipUnless(tz_ok(), "no time zone data")
    def test_world_clock_needs_no_internet(self):
        core = self.make()
        self.assertTrue(core.handle_command("what time is it in Tokyo")[1].startswith("In Tokyo it is"))

    def test_reading_the_screen_and_clipboard(self):
        core = self.make()

        def run(command):
            if command[0] == "tesseract":
                return "hello screen"
            if command[0] == "xclip":
                return "hello clipboard"
            return ""

        with patch("tirias.features.screen._slow_run", run), patch("tirias.features.screen._popup"), \
             patch("tirias.features.screen.local_summary", lambda text, what: "A short summary."):
            self.assertEqual(core.handle_command("read my screen")[1], "The screen says: hello screen")
            self.assertEqual(core.handle_command("what did I copy")[1], "You copied: hello clipboard")
            self.assertEqual(core.handle_command("what's on my screen")[1], "A short summary.")

    def test_the_new_abilities_are_listed(self):
        core = self.make()
        self.assertIn("reading your screen and clipboard", core.handle_command("what are your capabilities")[1])


if __name__ == "__main__":
    unittest.main()
