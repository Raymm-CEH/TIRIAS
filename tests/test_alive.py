import random
from datetime import datetime, timedelta
from tirias import alive


def at(h):
    return datetime(2026, 12, 9, h, 0)


def test_part_of_day():
    assert [alive.part_of_day(at(h)) for h in (6, 13, 19, 2)] == ["morning", "afternoon", "evening", "night"]


def test_greeting_depends_on_absence():
    rng = random.Random(1)
    assert alive.greeting(at(9), 500, rng) in alive._BACK
    assert alive.greeting(at(9), 3, rng) in ["Yes, sir?", "At your service.", "I'm here, sir.", "Go ahead, sir."]
    assert alive.greeting(at(9), 60, rng) in alive._GREET["morning"]
    assert alive.greeting(at(9), None, rng) in alive._GREET["morning"]


def test_special_phrases():
    assert "Welcome home" in alive.special_reply("wake up, daddy's home")
    assert "Welcome home" in alive.special_reply("I'm home")
    assert "Good night" in alive.special_reply("good night")
    assert alive.special_reply("what is a hash table") is None
    assert alive.special_reply(None) is None


def test_mood():
    assert alive.detect_mood("ugh this is so slow") == "annoyed"
    assert alive.detect_mood("I'm exhausted") == "tired"
    assert alive.detect_mood("open firefox") == "neutral"
    assert alive.mood_line("neutral") is None
    assert alive.mood_line("tired")


def test_room_context():
    text = alive.room_context(at(23), "tired", 400)
    assert "night" in text and "tired" in text and "absence" in text and "butler" in text


def test_seen_file_roundtrip(tmp_path):
    f = tmp_path / "s.json"
    assert alive.minutes_since_seen(at(10), f) is None
    alive.mark_seen(at(9), f)
    assert alive.minutes_since_seen(at(9) + timedelta(minutes=30), f) == 30
    f.write_text("garbage")
    assert alive.minutes_since_seen(at(10), f) is None
