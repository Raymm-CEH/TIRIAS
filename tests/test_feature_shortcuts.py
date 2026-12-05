import pytest

from tirias.features import compile_rules, find_request
from tirias.features.base import Feature
from tirias.features.shortcuts import RULES, WebShortcutsSkill
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager
from tirias.skill_system.web_skill import SEARCH_URL

ROUTE = compile_rules([Feature(skills=[], rules=RULES)])


def make(tmp_path, opened, permissions=("network.read",), opener=None):
    manager = SkillManager()
    ok, errors = manager.register_skill(WebShortcutsSkill(opener=opener or opened.append))
    assert ok, errors
    assert manager.enable_skill("web_shortcuts")
    return SkillGateway(manager, permissions, audit_path=tmp_path / "audit.log")


def test_open_site(tmp_path):
    opened = []
    result = make(tmp_path, opened).request("web_shortcuts", "open_site", {"site": "youtube"})
    assert result.message == "Done: Opening YouTube."
    assert opened == ["https://www.youtube.com/"]


def test_search_is_url_encoded(tmp_path):
    opened = []
    make(tmp_path, opened).request("web_shortcuts", "search_site", {"site": "youtube", "query": "a&b=c #x --new-window"})
    assert opened == ["https://www.youtube.com/results?search_query=a%26b%3Dc+%23x+--new-window"]


def test_directions_and_weather(tmp_path):
    opened = []
    gw = make(tmp_path, opened)
    assert gw.request("web_shortcuts", "directions", {"place": "Nairobi airport"}).message == "Done: Getting directions to Nairobi airport."
    assert gw.request("web_shortcuts", "weather", {"place": "Mombasa"}).message == "Done: Looking up the weather in Mombasa."
    assert gw.request("web_shortcuts", "weather", {}).message == "Done: Looking up the weather."
    assert opened == [
        "https://www.google.com/maps/dir/?api=1&destination=Nairobi+airport",
        SEARCH_URL + "weather+Mombasa",
        SEARCH_URL + "weather",
    ]


@pytest.mark.parametrize("action,arguments", [
    ("open_site", {"site": "evil.example"}), ("open_site", {"site": "youtube", "url": "x"}),
    ("search_site", {"site": "google", "query": "x"}), ("search_site", {"site": "youtube", "query": ""}),
    ("search_site", {"site": "youtube", "query": "a\nb"}), ("directions", {"place": "x" * 151}),
    ("weather", {"place": ""}),
])
def test_bad_arguments_are_denied(tmp_path, action, arguments):
    opened = []
    assert not make(tmp_path, opened).request("web_shortcuts", action, arguments).allowed
    assert opened == []


def test_denied_without_permission(tmp_path):
    opened = []
    assert not make(tmp_path, opened, permissions=()).request("web_shortcuts", "open_site", {"site": "gmail"}).allowed
    assert opened == []


def test_browser_failure_is_reported(tmp_path):
    def broken(url):
        raise OSError("Firefox was not found.")

    result = make(tmp_path, [], opener=broken).request("web_shortcuts", "open_site", {"site": "gmail"})
    assert result.message == "Failed: Firefox was not found."


@pytest.mark.parametrize("text,expected", [
    ("open youtube", ("web_shortcuts", "open_site", {"site": "youtube"})),
    ("go to Gmail", ("web_shortcuts", "open_site", {"site": "gmail"})),
    ("open google maps", ("web_shortcuts", "open_site", {"site": "maps"})),
    ("open my google drive", ("web_shortcuts", "open_site", {"site": "drive"})),
    ("search youtube for lofi music", ("web_shortcuts", "search_site", {"site": "youtube", "query": "lofi music"})),
    ("play calm piano on youtube", ("web_shortcuts", "search_site", {"site": "youtube", "query": "calm piano"})),
    ("look up alan turing on wikipedia", ("web_shortcuts", "search_site", {"site": "wikipedia", "query": "alan turing"})),
    ("show me pizza on maps", ("web_shortcuts", "search_site", {"site": "maps", "query": "pizza"})),
    ("directions to nairobi airport", ("web_shortcuts", "directions", {"place": "nairobi airport"})),
    ("how do i get to the train station", ("web_shortcuts", "directions", {"place": "the train station"})),
    ("what's the weather", ("web_shortcuts", "weather", {})),
    ("what's the weather in Mombasa", ("web_shortcuts", "weather", {"place": "Mombasa"})),
    ("how's the weather in Nairobi", ("web_shortcuts", "weather", {"place": "Nairobi"})),
])
def test_phrases(text, expected):
    assert find_request(ROUTE, text) == expected


@pytest.mark.parametrize("text", [
    "open my browser", "who is the youtube ceo", "tell me about maps", "what is the weather forecast model",
    "open youtubes", "",
])
def test_other_phrases_are_not_shortcut_commands(text):
    assert find_request(ROUTE, text) is None
