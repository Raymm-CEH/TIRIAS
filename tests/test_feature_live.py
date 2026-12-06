import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pytest

from tirias.features import compile_rules, find_request
from tirias.features.base import Feature
from tirias.features.live import (LiveInfoSkill, LiveSettingsSkill, WorldTimeSkill, _NoRedirect,
                                  fetch_json, live_enabled, make_rules, write_live, zone_for)
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager

GEO = {"results": [{"name": "Mombasa", "country": "Kenya", "latitude": -4.05, "longitude": 39.67}]}
FORECAST = {
    "current": {"temperature_2m": 29.4, "apparent_temperature": 33.1, "weather_code": 2, "wind_speed_10m": 12},
    "daily": {"temperature_2m_max": [31.2], "temperature_2m_min": [25.0], "precipitation_probability_max": [40]},
}
UPDATED = "Fri, 04 Dec 2026 00:02:31 +0000"
TABLE = {
    "https://geocoding-api.open-meteo.com/": GEO,
    "https://api.open-meteo.com/": FORECAST,
    "https://open.er-api.com/v6/latest/USD": {"result": "success", "rates": {"USD": 1, "KES": 129.5, "ZAR": 18.0},
                                              "time_last_update_utc": UPDATED},
    "https://open.er-api.com/v6/latest/KES": {"result": "success", "rates": {"KES": 1, "ZAR": 0.139},
                                              "time_last_update_utc": UPDATED},
}


def fake_fetch(calls, table=None):
    table = TABLE if table is None else table

    def fetch(url):
        calls.append(url)
        for prefix, data in table.items():
            if url.startswith(prefix):
                return data
        raise OSError("The online service could not be reached.")

    return fetch


def gateway_for(tmp_path, skill, permissions):
    gateway = SkillGateway(SkillManager(), (), audit_path=tmp_path / "audit.log")
    ok, errors = gateway.add_skill(skill, grantable=set(permissions))
    assert ok, errors
    return gateway


def info(tmp_path, calls=None, enabled=True, table=None, home="", clock=lambda: 0.0, permissions=("network.read",)):
    skill = LiveInfoSkill(fetch=fake_fetch([] if calls is None else calls, table),
                          enabled=lambda: enabled, home_place=lambda: home, clock=clock)
    return gateway_for(tmp_path, skill, permissions)


def test_weather_answer(tmp_path):
    calls = []
    result = info(tmp_path, calls).request("live_info", "get_weather", {"place": "Mombasa"})
    assert result.message == ("Done: In Mombasa, Kenya it's 29 degrees and partly cloudy, feeling like 33. "
                              "Today's high is 31 and the low is 25, with a 40 percent chance of rain. (Open-Meteo)")
    assert "name=Mombasa" in calls[0] and "latitude=-4.0500" in calls[1] and "current=temperature_2m,apparent" in calls[1]


def test_weather_uses_the_home_city_when_none_is_given(tmp_path):
    calls = []
    info(tmp_path, calls, home="Nairobi").request("live_info", "get_weather", {})
    assert "name=Nairobi" in calls[0]


def test_weather_without_any_city_asks_which(tmp_path):
    result = info(tmp_path).request("live_info", "get_weather", {})
    assert result.message.startswith("Failed: Which city?")


def test_weather_problems_are_reported(tmp_path):
    nothing = {"https://geocoding-api.open-meteo.com/": {"results": []}}
    assert info(tmp_path, table=nothing).request("live_info", "get_weather", {"place": "Atlantis"}).message == \
        "Failed: I couldn't find a place called Atlantis."
    broken = {"https://geocoding-api.open-meteo.com/": GEO, "https://api.open-meteo.com/": {}}
    assert info(tmp_path, table=broken).request("live_info", "get_weather", {"place": "Mombasa"}).message == \
        "Failed: The weather service gave an unusable answer."
    assert info(tmp_path, table={}).request("live_info", "get_weather", {"place": "Mombasa"}).message == \
        "Failed: The online service could not be reached."


def test_the_place_is_not_written_to_the_audit_log(tmp_path):
    info(tmp_path).request("live_info", "get_weather", {"place": "Mombasa"})
    assert "Mombasa" not in (tmp_path / "audit.log").read_text()


def test_lookups_are_refused_while_switched_off(tmp_path):
    calls = []
    gateway = info(tmp_path, calls, enabled=False)
    for action, arguments in (("get_weather", {"place": "Mombasa"}),
                              ("convert_currency", {"amount": 5, "from_code": "USD", "to_code": "KES"})):
        assert gateway.request("live_info", action, arguments).message == \
            "Failed: Live lookups are off. Say 'turn on live lookups' to allow it."
    assert calls == []


def test_currency_conversion(tmp_path):
    gateway = info(tmp_path)
    assert gateway.request("live_info", "convert_currency", {"amount": 100, "from_code": "USD", "to_code": "KES"}).message == (
        "Done: 100 US dollars is about 12,950 Kenyan shillings. Indicative rate from ExchangeRate-API, updated Fri, 04 Dec 2026.")
    assert gateway.request("live_info", "convert_currency", {"amount": 2000, "from_code": "KES", "to_code": "ZAR"}).message == (
        "Done: 2,000 Kenyan shillings is about 278 South African rand. Indicative rate from ExchangeRate-API, updated Fri, 04 Dec 2026.")


def test_rates_are_cached_for_a_while(tmp_path):
    calls, now = [], [0.0]
    gateway = info(tmp_path, calls, clock=lambda: now[0])
    gateway.request("live_info", "convert_currency", {"amount": 1, "from_code": "USD", "to_code": "KES"})
    gateway.request("live_info", "convert_currency", {"amount": 1, "from_code": "USD", "to_code": "ZAR"})
    assert len(calls) == 1
    now[0] = 7 * 3600
    gateway.request("live_info", "convert_currency", {"amount": 1, "from_code": "USD", "to_code": "KES"})
    assert len(calls) == 2


def test_currency_problems(tmp_path):
    gateway = info(tmp_path, table={**TABLE, "https://open.er-api.com/v6/latest/ABC":
                                    {"result": "error", "error-type": "unsupported-code"}})
    assert gateway.request("live_info", "convert_currency", {"amount": 5, "from_code": "USD", "to_code": "USD"}).message == \
        "Failed: Those are the same currency."
    assert gateway.request("live_info", "convert_currency", {"amount": 5, "from_code": "USD", "to_code": "XXX"}).message == \
        "Failed: I don't have a rate for XXX."
    assert gateway.request("live_info", "convert_currency", {"amount": 5, "from_code": "ABC", "to_code": "USD"}).message == \
        "Failed: I couldn't get rates for ABC."


@pytest.mark.parametrize("arguments", [
    {"amount": 0, "from_code": "USD", "to_code": "KES"}, {"amount": -5, "from_code": "USD", "to_code": "KES"},
    {"amount": "100", "from_code": "USD", "to_code": "KES"}, {"amount": 5, "from_code": "usd", "to_code": "KES"},
    {"amount": 5, "from_code": "USD", "to_code": "KES", "extra": 1}, {"amount": 5, "from_code": "USD"},
    {"amount": 2e9, "from_code": "USD", "to_code": "KES"},
])
def test_bad_currency_arguments_are_denied(tmp_path, arguments):
    calls = []
    assert not info(tmp_path, calls).request("live_info", "convert_currency", arguments).allowed
    assert calls == []


def test_denied_without_permission(tmp_path):
    calls = []
    gateway = info(tmp_path, calls, permissions=())
    assert not gateway.request("live_info", "get_weather", {"place": "Mombasa"}).allowed
    assert calls == []


def test_the_switch_asks_before_turning_on(tmp_path):
    path = tmp_path / "live.json"
    gateway = gateway_for(tmp_path, LiveSettingsSkill(lambda: path), {"files.write"})
    asked = gateway.request("live_settings", "enable_live", {})
    assert asked.needs_confirmation and asked.message.startswith("Allow me to look things up online?")
    assert not path.exists()
    assert gateway.request("live_settings", "enable_live", {}, confirmed=True).message == \
        "Done: Live lookups are on. I will say when an answer comes from online."
    assert live_enabled(path) is True
    assert gateway.request("live_settings", "live_status", {}).message == "Done: Live lookups are on."
    assert gateway.request("live_settings", "disable_live", {}).message == "Done: Live lookups are off."
    assert live_enabled(path) is False


def test_missing_or_damaged_config_means_off(tmp_path):
    assert live_enabled(tmp_path / "none.json") is False
    (tmp_path / "bad.json").write_text("{nope")
    assert live_enabled(tmp_path / "bad.json") is False
    (tmp_path / "str.json").write_text(json.dumps({"enabled": "true"}))
    assert live_enabled(tmp_path / "str.json") is False
    write_live(True, tmp_path / "ok.json")
    assert live_enabled(tmp_path / "ok.json") is True


@pytest.mark.parametrize("url", [
    "http://api.open-meteo.com/v1/forecast", "https://evil.example/v1/forecast",
    "https://api.open-meteo.com:8443/v1/forecast", "https://api.open-meteo.com.evil.example/x", "file:///etc/passwd",
])
def test_only_the_three_websites_are_reachable(url):
    with pytest.raises(OSError, match="not allowed"):
        fetch_json(url)


def test_redirects_are_never_followed():
    assert _NoRedirect().redirect_request(None, None, 301, "Moved", {}, "https://evil.example/") is None


def _tz_ok():
    try:
        ZoneInfo("Asia/Tokyo")
        return True
    except ZoneInfoNotFoundError:
        return False


needs_tz = pytest.mark.skipif(not _tz_ok(), reason="no time zone data on this computer")
NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)


@needs_tz
@pytest.mark.parametrize("place,expected", [
    ("Tokyo", "In Tokyo it is 9:00 PM on Friday."), ("nairobi", "In Nairobi it is 3:00 PM on Friday."),
    ("New York", "In New York it is 7:00 AM on Friday."), ("London", "In London it is 12:00 PM on Friday."),
])
def test_world_time(tmp_path, place, expected):
    gateway = gateway_for(tmp_path, WorldTimeSkill(now=lambda: NOW), {"system.read"})
    assert gateway.request("world_time", "world_time", {"place": place}).message == "Done: " + expected


def test_unknown_place_for_the_clock(tmp_path):
    gateway = gateway_for(tmp_path, WorldTimeSkill(now=lambda: NOW), {"system.read"})
    assert gateway.request("world_time", "world_time", {"place": "Atlantis"}).message == \
        "Failed: I don't know the time zone for Atlantis."
    assert zone_for("  New   York ") == "America/New_York" and zone_for("nowhere") is None


def route(enabled=True):
    return compile_rules([Feature(skills=[], rules=make_rules(lambda: enabled))])


@pytest.mark.parametrize("text,expected", [
    ("what's the weather in Mombasa", ("live_info", "get_weather", {"place": "Mombasa"})),
    ("what's the weather", ("live_info", "get_weather", {})),
    ("how's the weather today in Nairobi", ("live_info", "get_weather", {"place": "Nairobi"})),
    ("what is the weather in new york right now", ("live_info", "get_weather", {"place": "new york"})),
    ("will it rain today", ("live_info", "get_weather", {})),
    ("is it raining in London", ("live_info", "get_weather", {"place": "London"})),
    ("weather in Mombasa", ("live_info", "get_weather", {"place": "Mombasa"})),
    ("what time is it in Tokyo", ("world_time", "world_time", {"place": "Tokyo"})),
    ("turn on live lookups", ("live_settings", "enable_live", {})),
    ("disable live lookups", ("live_settings", "disable_live", {})),
    ("are live lookups on", ("live_settings", "live_status", {})),
])
def test_phrases(text, expected):
    assert find_request(route(), text) == expected


@pytest.mark.parametrize("text,expected", [
    ("what is 100 dollars in shillings", {"amount": 100.0, "from_code": "USD", "to_code": "KES"}),
    ("convert 2000 kes to zar", {"amount": 2000.0, "from_code": "KES", "to_code": "ZAR"}),
    ("what's 2000kes in zar", {"amount": 2000.0, "from_code": "KES", "to_code": "ZAR"}),
    ("how much is 50 euros in kenyan shillings", {"amount": 50.0, "from_code": "EUR", "to_code": "KES"}),
    ("what is 1,000 pounds in dollars", {"amount": 1000.0, "from_code": "GBP", "to_code": "USD"}),
    ("what is the exchange rate from dollars to shillings", {"amount": 1.0, "from_code": "USD", "to_code": "KES"}),
    ("what's the dollar to shilling rate", {"amount": 1.0, "from_code": "USD", "to_code": "KES"}),
])
def test_currency_phrases(text, expected):
    for enabled in (True, False):  # the skill, not the phrase, explains that lookups are off
        assert find_request(route(enabled), text) == ("live_info", "convert_currency", expected)


def test_weather_falls_through_when_switched_off():
    assert find_request(route(False), "what's the weather in Mombasa") is None
    assert find_request(route(False), "will it rain today") is None


@pytest.mark.parametrize("text", [
    "convert 5 miles to kilometers", "what is 15 times 23", "convert 5 dollars to dollars", "what time is it",
    "turn on the lights", "what is a weather balloon", "weather", "",
])
def test_other_phrases_are_left_alone(text):
    assert find_request(route(), text) is None
