import json
from datetime import datetime

import pytest

from tirias.features import compile_rules, find_request
from tirias.features.activity import RULES, ActivitySkill, describe
from tirias.features.base import Feature

ROUTE = compile_rules([Feature(skills=[], rules=RULES)])


def now():
    return datetime(2026, 12, 2, 16, 0)


def entry(when, outcome, skill, action, arguments="<hidden>"):
    return json.dumps({"time": when, "outcome": outcome, "skill": skill,
                       "action": action, "arguments": arguments, "reason": ""})


LOG = [
    entry("2026-12-01T09:00:00-0500", "allowed", "utilities", "flip_coin"),
    entry("2026-12-02T06:39:11-0500", "allowed", "application_control", "launch_application"),
    entry("2026-12-02T06:40:02-0500", "allowed", "application_control", "launch_application"),
    entry("2026-12-02T06:41:30-0500", "allowed", "system_info", "get_battery"),
    entry("2026-12-02T06:42:00-0500", "denied", "volume_control", "set_volume"),
    entry("2026-12-02T06:43:00-0500", "needs_confirmation", "window_control", "close_window"),
    entry("2026-12-02T06:44:00-0500", "error", "notes", "add_note"),
]


def skill_for(tmp_path, lines=LOG):
    path = tmp_path / "gateway-audit.log"
    path.write_text("\n".join(lines) + "\nnot json at all\n", encoding="utf-8")
    return ActivitySkill(lambda: path, now=now)


def test_todays_report(tmp_path):
    assert skill_for(tmp_path).execute("today_report", {}) == (
        "Done: Today, I carried out 3 actions: opened an application 2 times, "
        "reported on the system 1 time. I refused 1 request. 1 action failed. "
        "I asked for your confirmation 1 time.")


def test_yesterdays_report(tmp_path):
    assert skill_for(tmp_path).execute("today_report", {"days_ago": 1}) == (
        "Done: Yesterday, I carried out 1 action: answered an everyday question 1 time.")


def test_empty_day_and_missing_log(tmp_path):
    assert skill_for(tmp_path).execute("today_report", {"days_ago": 3}) == \
        "Done: There is nothing in my log for 3 days ago."
    missing = ActivitySkill(lambda: tmp_path / "nope.log", now=now)
    assert missing.execute("today_report", {}) == "Done: There is nothing in my log for today."


def test_last_actions(tmp_path):
    skill = skill_for(tmp_path)
    assert skill.execute("last_actions", {}) == \
        "Done: My last action was at 06:41, when I reported on the system."
    assert skill.execute("last_actions", {"count": 2}) == (
        "Done: My last 2 actions, newest first: at 06:41 I reported on the system; "
        "at 06:40 I opened an application.")


def test_details_are_never_spoken(tmp_path):
    lines = [entry("2026-12-02T06:39:11-0500", "allowed", "notes", "add_note", "{'text': 'secret thing'}")]
    assert "secret thing" not in skill_for(tmp_path, lines).execute("today_report", {})


def test_describe_fallbacks():
    assert describe("volume_control", "set_volume") == "changed the volume"
    assert describe("keyboard_shortcuts", "type_text") == "typed some text for you"
    assert describe("weird_skill", "x") == "used weird skill"


@pytest.mark.parametrize("text,expected", [
    ("what did you do today", ("activity", "today_report", {})),
    ("what have you done", ("activity", "today_report", {})),
    ("What did you do yesterday?", ("activity", "today_report", {"days_ago": 1})),
    ("give me an activity report", ("activity", "today_report", {})),
    ("what was the last thing you did", ("activity", "last_actions", {})),
    ("what were the last three things you did", ("activity", "last_actions", {"count": 3})),
])
def test_phrases(text, expected):
    assert find_request(ROUTE, text) == expected


@pytest.mark.parametrize("text", ["what did you say", "what do you do", "report on sales", ""])
def test_other_phrases_are_not_activity_requests(text):
    assert find_request(ROUTE, text) is None
