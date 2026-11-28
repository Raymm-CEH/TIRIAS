import pytest

from tirias.skill_system.info_phrases import parse_info_request
from tirias.skill_system.system_phrases import parse_system_request


@pytest.mark.parametrize("text,expected", [
    ("yo hows the battery", ("system_info", "get_battery", {})),
    ("hey whats the battery", ("system_info", "get_battery", {})),
    ("ok take a screenshot", ("screenshot", "take_screenshot", {})),
    ("so how much memory is free", ("system_info", "get_memory", {})),
])
def test_casual_info_phrases(text, expected):
    assert parse_info_request(text) == expected


def test_casual_system_phrase():
    assert parse_system_request("yo turn the volume up") == (
        "volume_control", "change_volume", {"delta": 10})


@pytest.mark.parametrize("text", ["hey there", "yo what is a battery", "so tell me a story"])
def test_casual_conversation_still_not_a_command(text):
    assert parse_info_request(text) is None
    assert parse_system_request(text) is None
