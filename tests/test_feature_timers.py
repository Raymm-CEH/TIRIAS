import pytest

from tirias.features import compile_rules, find_request
from tirias.features.base import Feature, spoken_duration
from tirias.features.timers import RULES, TimerSkill
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager

ROUTE = compile_rules([Feature(skills=[], rules=RULES)])


class FakeTimer:
    instances = []

    def __init__(self, interval, function, args=None):
        self.interval, self.function, self.args = interval, function, args or []
        self.daemon = False
        self.started = False
        self.cancelled = False
        FakeTimer.instances.append(self)

    def start(self):
        self.started = True

    def cancel(self):
        self.cancelled = True

    def fire(self):
        self.function(*self.args)


@pytest.fixture(autouse=True)
def clear_timers():
    FakeTimer.instances.clear()


def setup(tmp_path, clock, permissions=("desktop.interact",)):
    alerts = []
    manager = SkillManager()
    ok, errors = manager.register_skill(TimerSkill(alerts.append, factory=FakeTimer, clock=clock))
    assert ok, errors
    assert manager.enable_skill("timers")
    return SkillGateway(manager, permissions, audit_path=tmp_path / "audit.log"), alerts


def test_timer_fires_and_alerts(tmp_path):
    gw, alerts = setup(tmp_path, lambda: 100.0)
    result = gw.request("timers", "start_timer", {"seconds": 300})
    assert result.message == "Done: Timer set for 5 minutes."
    timer = FakeTimer.instances[0]
    assert timer.interval == 300 and timer.started and timer.daemon
    timer.fire()
    assert alerts == ["Your timer is done."]


def test_reminder_speaks_its_label(tmp_path):
    gw, alerts = setup(tmp_path, lambda: 100.0)
    gw.request("timers", "start_timer", {"seconds": 600, "label": "call mom", "kind": "reminder"})
    FakeTimer.instances[0].fire()
    assert alerts == ["Reminder: call mom."]


def test_time_left_and_cancel(tmp_path):
    now = [100.0]
    gw, alerts = setup(tmp_path, lambda: now[0])
    gw.request("timers", "start_timer", {"seconds": 300})
    now[0] = 190.0
    assert gw.request("timers", "time_left", {}).message == "Done: timer: 3 minutes 30 seconds left."
    assert gw.request("timers", "cancel_timers", {}).message == "Done: Cancelled 1 timer."
    assert FakeTimer.instances[0].cancelled
    assert gw.request("timers", "time_left", {}).message == "Done: Nothing is running."


def test_a_cancelled_timer_that_still_fires_stays_silent(tmp_path):
    gw, alerts = setup(tmp_path, lambda: 0.0)
    gw.request("timers", "start_timer", {"seconds": 60})
    gw.request("timers", "cancel_timers", {})
    FakeTimer.instances[0].fire()
    assert alerts == []


def test_too_many_timers(tmp_path):
    gw, _ = setup(tmp_path, lambda: 0.0)
    for _ in range(20):
        assert gw.request("timers", "start_timer", {"seconds": 60}).message.startswith("Done")
    assert gw.request("timers", "start_timer", {"seconds": 60}).message == "Failed: Too many timers are running."


@pytest.mark.parametrize("arguments", [
    {"seconds": 0}, {"seconds": 86401}, {"seconds": "5"}, {"seconds": 5, "label": "a\nb"},
    {"seconds": 5, "kind": "alarm"}, {"seconds": 5, "extra": 1}, {},
])
def test_bad_arguments_are_denied(tmp_path, arguments):
    gw, _ = setup(tmp_path, lambda: 0.0)
    assert not gw.request("timers", "start_timer", arguments).allowed
    assert FakeTimer.instances == []


def test_denied_without_permission(tmp_path):
    gw, _ = setup(tmp_path, lambda: 0.0, permissions=())
    assert not gw.request("timers", "start_timer", {"seconds": 60}).allowed


@pytest.mark.parametrize("seconds,expected", [
    (300, "5 minutes"), (90, "1 minute 30 seconds"), (3600, "1 hour"),
    (3690, "1 hour 1 minute"), (45, "45 seconds"), (90000, "1 day 1 hour"), (0, "0 seconds"),
])
def test_spoken_duration(seconds, expected):
    assert spoken_duration(seconds) == expected


@pytest.mark.parametrize("text,expected", [
    ("set a timer for 5 minutes", ("timers", "start_timer", {"seconds": 300, "kind": "timer"})),
    ("Set a timer for ten minutes.", ("timers", "start_timer", {"seconds": 600, "kind": "timer"})),
    ("set a 10 minute timer", ("timers", "start_timer", {"seconds": 600, "kind": "timer"})),
    ("set a timer for forty five seconds", ("timers", "start_timer", {"seconds": 45, "kind": "timer"})),
    ("timer 2 hours", ("timers", "start_timer", {"seconds": 7200, "kind": "timer"})),
    ("start a timer for an hour", ("timers", "start_timer", {"seconds": 3600, "kind": "timer"})),
    ("remind me in 20 minutes to call mom",
     ("timers", "start_timer", {"seconds": 1200, "kind": "reminder", "label": "call mom"})),
    ("remind me to stretch in 1 hour",
     ("timers", "start_timer", {"seconds": 3600, "kind": "reminder", "label": "stretch"})),
    ("how much time is left", ("timers", "time_left", {})),
    ("cancel the timer", ("timers", "cancel_timers", {})),
])
def test_timer_phrases(text, expected):
    assert find_request(ROUTE, text) == expected


@pytest.mark.parametrize("text", ["what is a timer", "set the table", "remind me", "cancel", ""])
def test_other_phrases_are_not_timer_commands(text):
    assert find_request(ROUTE, text) is None
