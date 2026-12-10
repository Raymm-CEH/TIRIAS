import json
from datetime import datetime, timedelta
from tirias.presence import PresenceTracker
from tirias import camera


def t(minutes=0, seconds=0, hour=14):
    return datetime(2026, 12, 10, hour, 0) + timedelta(minutes=minutes, seconds=seconds)


def feed(tracker, faces, start, count, step=1):
    out = []
    for i in range(count):
        out += tracker.update(faces, 0.1, start + timedelta(seconds=i * step))
    return out


def test_arrival_needs_two_hits_and_reports_gap():
    tr = PresenceTracker()
    assert tr.update(1, 0, t()) == []
    assert tr.update(1, 0, t(seconds=1)) == [("arrived", None)]


def test_flicker_does_not_leave():
    tr = PresenceTracker()
    feed(tr, 1, t(), 3)
    assert tr.update(0, 0, t(seconds=20)) == []
    assert tr.present


def test_leaves_after_away_seconds_then_welcome_back_gap():
    tr = PresenceTracker()
    feed(tr, 1, t(), 3)
    events = tr.update(0, 0, t(seconds=100))
    assert events and events[0][0] == "left"
    ev = feed(tr, 1, t(minutes=62), 2)
    assert ev[0][0] == "arrived" and 55 < ev[0][1] < 65


def test_break_reminder_once_per_interval():
    tr = PresenceTracker(break_minutes=90)
    feed(tr, 1, t(), 2)
    got = []
    for m in range(1, 200):
        got += tr.update(1, 0, t(minutes=m))
    assert [e[0] for e in got].count("break") == 2


def test_company_needs_sustained_second_face():
    tr = PresenceTracker()
    feed(tr, 1, t(), 3)
    assert tr.update(2, 0, t(seconds=10)) == []
    assert tr.update(2, 0, t(seconds=20)) == [("company", 2)]
    assert tr.update(2, 0, t(seconds=30)) == []


def test_late_warning_after_an_hour_past_midnight():
    tr = PresenceTracker()
    feed(tr, 1, t(hour=0), 2)
    ev = tr.update(1, 0, t(hour=0, minutes=61))
    assert any(e[0] == "late" for e in ev)


def test_describe_stays_quiet_for_short_gaps():
    assert camera.describe(("arrived", 5)) is None
    assert camera.describe(("arrived", None)) is None
    assert "Welcome back" in camera.describe(("arrived", 90))
    assert "90" in camera.describe(("break", 90))
    assert camera.describe(("left", 30)) is None


def test_config_defaults_and_off_by_default(tmp_path):
    assert camera.load_config(tmp_path / "none.json")["enabled"] is False
    assert camera.start_from_config(lambda e: None, tmp_path / "none.json") is None
    f = tmp_path / "c.json"
    f.write_text("garbage")
    assert camera.load_config(f)["device"] == 0
    f.write_text(json.dumps({"enabled": True, "interval": 2, "evil": 1}))
    cfg = camera.load_config(f)
    assert cfg["enabled"] and cfg["interval"] == 2 and "evil" not in cfg


def test_find_cascade_prefers_opencv_then_own_folder(tmp_path):
    class FakeData:
        haarcascades = str(tmp_path / "cv")

    class FakeCv:
        data = FakeData

    own = tmp_path / "own.xml"
    assert camera.find_cascade(FakeCv, own) is None
    own.write_text("x")
    assert camera.find_cascade(FakeCv, own) == own
    (tmp_path / "cv").mkdir()
    (tmp_path / "cv" / camera.CASCADE_NAME).write_text("x")
    assert camera.find_cascade(FakeCv, own) == tmp_path / "cv" / camera.CASCADE_NAME


def test_arrival_survives_a_flickery_detector():
    tr = PresenceTracker()
    events = []
    for i, faces in enumerate([1, 0, 0, 1, 0]):
        events += tr.update(faces, 0, t(seconds=i))
    assert events == [("arrived", None)]


def test_no_arrival_from_one_stray_detection():
    tr = PresenceTracker()
    events = []
    for i, faces in enumerate([1, 0, 0, 0, 0, 0, 0, 0]):
        events += tr.update(faces, 0, t(seconds=i))
    assert events == [] and not tr.present


def test_arrival_survives_a_flickery_detector():
    tr = PresenceTracker()
    events = []
    for i, faces in enumerate([1, 0, 0, 1, 0]):
        events += tr.update(faces, 0, t(seconds=i))
    assert events == [("arrived", None)]


def test_no_arrival_from_one_stray_detection():
    tr = PresenceTracker()
    events = []
    for i, faces in enumerate([1, 0, 0, 0, 0, 0, 0, 0]):
        events += tr.update(faces, 0, t(seconds=i))
    assert events == [] and not tr.present
