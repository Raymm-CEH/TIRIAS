import json
import threading
from datetime import datetime

import pytest

from tirias.features import compile_rules, find_request
from tirias.features.base import Feature
from tirias.features.reminders import (ReminderSkill, ReminderWatcher, make_rules, resolve_time,
                                       when_phrase)
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager

NOW = datetime(2026, 12, 3, 15, 40)  # a Thursday


def dt(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute)


@pytest.mark.parametrize("day,weekday,hour,minute,ampm,expected", [
    (None, None, 5, None, "pm", dt(3, 17)),
    (None, None, 5, None, "p.m.", dt(3, 17)),
    (None, None, 5, None, None, dt(3, 17)),
    (None, None, 9, None, None, dt(3, 21)),
    (None, None, 4, None, None, dt(3, 16)),
    (None, None, 17, 30, None, dt(3, 17, 30)),
    (None, None, 12, None, "pm", dt(4, 12)),
    (None, None, 12, None, "am", dt(4, 0)),
    ("tomorrow", None, 9, None, None, dt(4, 9)),
    ("tomorrow", None, 3, None, None, dt(4, 15)),
    ("tomorrow", None, 8, 30, "pm", dt(4, 20, 30)),
    ("tonight", None, 8, None, None, dt(3, 20)),
    ("tonight", None, 12, None, None, dt(4, 0)),
    ("tonight", None, 11, None, "pm", dt(3, 23)),
    ("today", None, 9, None, None, dt(3, 21)),
    ("today", None, 3, None, "pm", dt(3, 15)),
    (None, 4, 3, None, "pm", dt(4, 15)),
    (None, 3, 5, None, "pm", dt(3, 17)),
    (None, 3, 3, None, "pm", dt(10, 15)),
    (None, 0, 9, None, "am", dt(7, 9)),
])
def test_resolve_time(day, weekday, hour, minute, ampm, expected):
    assert resolve_time(NOW, day, weekday, hour, minute, ampm) == expected


def test_both_meanings_passed_means_tomorrow():
    assert resolve_time(datetime(2026, 12, 3, 18, 0), None, None, 5, None, None) == dt(4, 17)


@pytest.mark.parametrize("hour,minute,ampm", [(13, None, "pm"), (0, None, "am"), (25, None, None), (5, 75, None)])
def test_impossible_times_are_refused(hour, minute, ampm):
    assert resolve_time(NOW, None, None, hour, minute, ampm) is None


@pytest.mark.parametrize("due,expected", [
    (dt(3, 17), "today at 5:00 PM"), (dt(3, 12, 5), "today at 12:05 PM"), (dt(3, 0, 30), "today at 12:30 AM"),
    (dt(4, 9), "tomorrow at 9:00 AM"), (dt(7, 9), "Monday at 9:00 AM"), (dt(10, 15), "December 10 at 3:00 PM"),
])
def test_when_phrase(due, expected):
    assert when_phrase(NOW, due) == expected


def make(tmp_path, granted=("files.write",)):
    path = tmp_path / "reminders.json"
    skill = ReminderSkill(path, now=lambda: NOW)
    gateway = SkillGateway(SkillManager(), (), audit_path=tmp_path / "audit.log")
    ok, errors = gateway.add_skill(skill, grantable=set(granted))
    assert ok, errors
    return gateway, skill, path


def add(gateway, when, text):
    return gateway.request("reminders", "add_reminder", {"when": when, "text": text})


def test_add_and_list(tmp_path):
    gateway, _skill, path = make(tmp_path)
    assert add(gateway, "2026-12-04 09:00", "send the invoice").message == \
        "Done: Reminder set for tomorrow at 9:00 AM: send the invoice."
    assert add(gateway, "2026-12-03 17:00", "call mom").message == \
        "Done: Reminder set for today at 5:00 PM: call mom."
    assert [i["text"] for i in json.loads(path.read_text())] == ["call mom", "send the invoice"]
    assert gateway.request("reminders", "list_reminders", {}).message == (
        "Done: You have 2 reminders. 1. today at 5:00 PM, call mom. 2. tomorrow at 9:00 AM, send the invoice.")


def test_empty_list_and_singular(tmp_path):
    gateway, *_rest = make(tmp_path)
    assert gateway.request("reminders", "list_reminders", {}).message == "Done: You have no saved reminders."
    add(gateway, "2026-12-03 17:00", "call mom")
    assert gateway.request("reminders", "list_reminders", {}).message == \
        "Done: You have 1 reminder. 1. today at 5:00 PM, call mom."


def test_bad_times_are_refused(tmp_path):
    gateway, _skill, path = make(tmp_path)
    assert add(gateway, "2026-12-03 15:00", "x").message == "Failed: That time has already passed."
    assert add(gateway, "2028-01-01 09:00", "x").message == \
        "Failed: That is too far ahead. I keep reminders for up to a year."
    assert add(gateway, "2026-02-30 09:00", "x").message == "Failed: I couldn't understand that time."
    assert not path.exists()


@pytest.mark.parametrize("arguments", [
    {"when": "tomorrow", "text": "x"}, {"when": "2026-12-04 09:00", "text": ""},
    {"when": "2026-12-04 09:00", "text": "a\nb"}, {"when": "2026-12-04 09:00", "text": "x" * 121},
    {"when": "2026-12-04 09:00", "text": "x", "extra": 1}, {"when": "2026-12-04 09:00"},
])
def test_bad_arguments_are_denied(tmp_path, arguments):
    gateway, _skill, path = make(tmp_path)
    assert not gateway.request("reminders", "add_reminder", arguments).allowed
    assert not path.exists()


def test_denied_without_permission(tmp_path):
    gateway, *_rest = make(tmp_path, granted=())
    assert not add(gateway, "2026-12-04 09:00", "x").allowed


def test_reminder_text_never_reaches_the_audit_log(tmp_path):
    gateway, *_rest = make(tmp_path)
    add(gateway, "2026-12-04 09:00", "call mom")
    assert "call mom" not in (tmp_path / "audit.log").read_text()


def test_too_many(tmp_path):
    gateway, *_rest = make(tmp_path)
    for number in range(100):
        assert add(gateway, "2026-12-05 09:00", f"r{number}").allowed
    assert add(gateway, "2026-12-05 09:00", "one more").message == "Failed: You have too many saved reminders."


def test_cancel_one_and_all(tmp_path):
    gateway, _skill, path = make(tmp_path)
    add(gateway, "2026-12-03 17:00", "call mom")
    add(gateway, "2026-12-04 09:00", "send the invoice")
    assert gateway.request("reminders", "cancel_reminder", {"number": 1}).message == \
        "Done: Cancelled the reminder: call mom."
    assert gateway.request("reminders", "cancel_reminder", {"number": 5}).message == \
        "Failed: There is no reminder number 5."
    add(gateway, "2026-12-05 10:00", "third")
    asked = gateway.request("reminders", "cancel_all_reminders", {})
    assert asked.needs_confirmation and asked.message == "Cancel all 2 saved reminders?"
    assert len(json.loads(path.read_text())) == 2
    assert gateway.request("reminders", "cancel_all_reminders", {}, confirmed=True).message == \
        "Done: Cancelled 2 reminders."
    assert json.loads(path.read_text()) == []


def test_damaged_file_is_left_alone(tmp_path):
    gateway, _skill, path = make(tmp_path)
    path.write_text("{bad", encoding="utf-8")
    assert gateway.request("reminders", "list_reminders", {}).message == \
        "Failed: The reminders file is damaged, so I left it alone."
    assert path.read_text() == "{bad"


def test_check_due_returns_and_removes_only_due_ones(tmp_path):
    gateway, skill, path = make(tmp_path)
    add(gateway, "2026-12-03 17:00", "call mom")
    add(gateway, "2026-12-03 18:00", "send the report")
    assert skill.check_due(dt(3, 17, 5)) == [(dt(3, 17), "call mom")]
    assert [i["text"] for i in json.loads(path.read_text())] == ["send the report"]
    assert skill.check_due(dt(3, 17, 6)) == []


def test_tick_speaks_due_reminders(tmp_path):
    gateway, skill, _path = make(tmp_path)
    add(gateway, "2026-12-03 17:00", "call mom")
    alerts = []
    ReminderWatcher(skill, alerts.append, now=lambda: datetime(2026, 12, 3, 17, 0, 30)).tick()
    assert alerts == ["Reminder: call mom."]


def test_missed_reminders_say_so(tmp_path):
    gateway, skill, _path = make(tmp_path)
    add(gateway, "2026-12-03 17:00", "call mom")
    add(gateway, "2026-12-03 18:00", "send the report")
    alerts = []
    ReminderWatcher(skill, alerts.append, now=lambda: datetime(2026, 12, 3, 19, 0)).tick()
    assert alerts == ["You missed a reminder from today at 5:00 PM: call mom.",
                      "You missed a reminder from today at 6:00 PM: send the report."]


def test_a_failing_alert_does_not_stop_anything(tmp_path):
    gateway, skill, path = make(tmp_path)
    add(gateway, "2026-12-03 17:00", "call mom")

    def broken(message):
        raise RuntimeError("no sound")

    ReminderWatcher(skill, broken, now=lambda: datetime(2026, 12, 3, 17, 0, 10)).tick()
    assert json.loads(path.read_text()) == []


def test_the_background_thread_fires_a_reminder(tmp_path):
    gateway, skill, _path = make(tmp_path)
    add(gateway, "2026-12-03 17:00", "call mom")
    done, alerts = threading.Event(), []
    watcher = ReminderWatcher(skill, lambda m: (alerts.append(m), done.set()), interval=0.01,
                              first_delay=0, now=lambda: datetime(2026, 12, 3, 17, 0, 10))
    watcher.start()
    assert done.wait(3)
    watcher.stop()
    assert alerts == ["Reminder: call mom."]


ROUTE = compile_rules([Feature(skills=[], rules=make_rules(lambda: NOW))])


@pytest.mark.parametrize("text,when,what", [
    ("remind me at 5 pm to call mom", "2026-12-03 17:00", "call mom"),
    ("please remind me at 5pm to call the bank", "2026-12-03 17:00", "call the bank"),
    ("Remind me tomorrow at 9 am to send the invoice", "2026-12-04 09:00", "send the invoice"),
    ("remind me to call mom tomorrow at 9", "2026-12-04 09:00", "call mom"),
    ("remind me on friday at 3 pm to book the hall", "2026-12-04 15:00", "book the hall"),
    ("remind me at 17:30 to leave", "2026-12-03 17:30", "leave"),
    ("remind me to take a break at 4:15 p.m.", "2026-12-03 16:15", "take a break"),
    ("remind me tonight at 8 to take my medicine", "2026-12-03 20:00", "take my medicine"),
])
def test_phrases(text, when, what):
    assert find_request(ROUTE, text) == ("reminders", "add_reminder", {"when": when, "text": what})


@pytest.mark.parametrize("text,expected", [
    ("what are my reminders", ("reminders", "list_reminders", {})),
    ("do I have any reminders", ("reminders", "list_reminders", {})),
    ("cancel reminder 2", ("reminders", "cancel_reminder", {"number": 2})),
    ("delete reminder number three", ("reminders", "cancel_reminder", {"number": 3})),
    ("cancel all reminders", ("reminders", "cancel_all_reminders", {})),
    ("clear my reminders", ("reminders", "cancel_all_reminders", {})),
])
def test_other_phrases(text, expected):
    assert find_request(ROUTE, text) == expected


@pytest.mark.parametrize("text", [
    "remind me in 20 minutes to call mom", "remind me to stretch in 5 minutes", "what is a reminder",
    "remind me at 25 to x", "remind me", "cancel the timer", "",
])
def test_timers_and_chat_are_left_alone(text):
    assert find_request(ROUTE, text) is None
