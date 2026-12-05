import json

import pytest

from tirias.intent import EXAMPLES, INTENTS, SYSTEM_PROMPT, IntentRouter, parse_intent_reply


def reply(name, args=None):
    return json.dumps({"intent": name, "args": args or {}})


def test_valid_volume_change():
    intent = parse_intent_reply(reply("volume_change", {"delta": 10}))
    assert intent.name == "volume_change"
    assert intent.route == ("gateway", "volume_control", "change_volume", {"delta": 10})


def test_numbers_and_booleans_are_coerced():
    assert parse_intent_reply(reply("volume_set", {"level": "40"})).route[3] == {"level": 40}
    assert parse_intent_reply(reply("mute", {"muted": "true"})).route[3] == {"muted": True}


def test_open_app_routes_to_launch():
    assert parse_intent_reply(reply("open_app", {"app": "browser"})).route == ("launch", "browser")


@pytest.mark.parametrize("raw", [
    reply("volume_set", {"level": 150}),
    reply("brightness_set", {"percent": 0}),
    reply("volume_change", {"delta": 90}),
    reply("open_app", {"app": "calculator"}),
    reply("delete_files", {"path": "/"}),
    reply("close_window"),
    reply("search_web", {"query": "x"}),
    reply("none"),
    reply("volume_change", {"delta": 10, "extra": 1}),
    reply("volume_change", {}),
    reply("switch_window", {"name": "bad;name"}),
    json.dumps({"intent": 5}),
    json.dumps(["volume_change"]),
    json.dumps({"intent": "volume_change", "args": "10"}),
    "not json at all",
    "",
    None,
])
def test_invalid_or_unsafe_proposals_are_rejected(raw):
    assert parse_intent_reply(raw) is None


def test_extra_arguments_are_ignored_for_no_argument_actions():
    assert parse_intent_reply(reply("battery", {"delta": 5})).route == (
        "gateway", "system_info", "get_battery", {})


def test_every_menu_item_and_example_is_valid():
    for name in INTENTS:
        assert name in SYSTEM_PROMPT
    for _text, name, args in EXAMPLES:
        if name == "none":
            assert parse_intent_reply(reply(name, args)) is None
        else:
            assert parse_intent_reply(reply(name, args)) is not None


class FakeClient:
    def __init__(self, content=None, error=None):
        self.content, self.error, self.calls = content, error, []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return {"message": {"content": self.content}}


def test_router_asks_for_json_with_zero_temperature():
    client = FakeClient(reply("battery"))
    intent = IntentRouter(client=client, model="m").propose("is my laptop about to die")
    assert intent.name == "battery"
    sent = client.calls[0]
    assert sent["format"] == "json"
    assert sent["options"]["temperature"] == 0
    assert sent["messages"][1]["content"] == "is my laptop about to die"


def test_router_never_raises():
    assert IntentRouter(client=FakeClient(error=ConnectionError("down"))).propose("hello there") is None
    assert IntentRouter(client=FakeClient("garbage")).propose("hello there") is None


def test_router_ignores_empty_and_oversized_input():
    client = FakeClient(reply("battery"))
    router = IntentRouter(client=client)
    assert router.propose("   ") is None
    assert router.propose("x" * 301) is None
    assert router.propose(None) is None
    assert client.calls == []
