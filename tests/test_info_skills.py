import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.info_phrases import parse_info_request
from tirias.skill_system.info_skills import ScreenshotSkill, SystemInfoSkill
from tirias.skill_system.manager import SkillManager

GB = 1024 ** 3


class FakePsutil:
    def __init__(self, battery="default"):
        self.battery = (SimpleNamespace(percent=80, power_plugged=True, secsleft=-2)
                        if battery == "default" else battery)

    def sensors_battery(self):
        return self.battery

    def virtual_memory(self):
        return SimpleNamespace(total=8 * GB, available=3 * GB, percent=60.0)

    def disk_usage(self, path):
        return SimpleNamespace(total=100 * GB, free=40 * GB, used=60 * GB, percent=60.0)

    def cpu_percent(self, interval=None):
        return 12.0

    def cpu_count(self):
        return 8


def gateway_for(tmp_path, skill, granted):
    manager = SkillManager()
    ok, errors = manager.register_skill(skill)
    assert ok, errors
    assert manager.enable_skill(skill.manifest.skill_id)
    return SkillGateway(manager, granted, audit_path=tmp_path / "audit.log")


def info_gateway(tmp_path, battery="default", granted=("system.read",)):
    skill = SystemInfoSkill(psutil_module=FakePsutil(battery), disk_path="/")
    return gateway_for(tmp_path, skill, granted)


@pytest.mark.parametrize("action,expected", [
    ("get_battery", "Done: Battery is at 80 percent and plugged in."),
    ("get_memory", "Done: Memory: 3.0 GB available of 8.0 GB, 60 percent in use."),
    ("get_disk", "Done: Disk: 40.0 GB free of 100.0 GB."),
    ("get_cpu", "Done: CPU is at 12 percent across 8 cores."),
])
def test_info_answers(tmp_path, action, expected):
    result = info_gateway(tmp_path).request("system_info", action, {})
    assert result.allowed and result.message == expected


def test_battery_with_time_left(tmp_path):
    battery = SimpleNamespace(percent=40, power_plugged=False, secsleft=7500)
    result = info_gateway(tmp_path, battery).request("system_info", "get_battery", {})
    assert result.message == "Done: Battery is at 40 percent, on battery, about 2 hours 5 minutes left."


def test_battery_without_time_estimate(tmp_path):
    battery = SimpleNamespace(percent=40, power_plugged=False, secsleft=-1)
    result = info_gateway(tmp_path, battery).request("system_info", "get_battery", {})
    assert result.message == "Done: Battery is at 40 percent and on battery power."


def test_no_battery(tmp_path):
    result = info_gateway(tmp_path, None).request("system_info", "get_battery", {})
    assert result.message == "Done: No battery was found on this computer."


def test_info_denied_without_permission(tmp_path):
    result = info_gateway(tmp_path, granted=()).request("system_info", "get_cpu", {})
    assert not result.allowed


def test_info_rejects_arguments(tmp_path):
    assert not info_gateway(tmp_path).request("system_info", "get_disk", {"path": "/etc"}).allowed


def screenshot_gateway(tmp_path, calls, fail=False, granted=("desktop.interact",)):
    def run(command):
        calls.append(command)
        if fail:
            raise OSError("scrot failed")
        Path(command[1]).write_bytes(b"png")
        return ""

    skill = ScreenshotSkill(tmp_path / "shots", runner=run)
    return gateway_for(tmp_path, skill, granted)


def test_screenshot_saved_with_timestamped_name(tmp_path):
    calls = []
    result = screenshot_gateway(tmp_path, calls).request("screenshot", "take_screenshot", {})
    assert result.allowed and result.message.startswith("Done: Screenshot saved to ")
    assert calls[0][0] == "scrot"
    saved = Path(calls[0][1])
    assert saved.parent == tmp_path / "shots"
    assert re.fullmatch(r"tirias-\d{8}-\d{6}\.png", saved.name)
    assert saved.is_file()


def test_screenshot_failure_is_reported(tmp_path):
    result = screenshot_gateway(tmp_path, [], fail=True).request("screenshot", "take_screenshot", {})
    assert result.message == "Failed: scrot failed"


def test_screenshot_denied_without_permission(tmp_path):
    calls = []
    result = screenshot_gateway(tmp_path, calls, granted=()).request("screenshot", "take_screenshot", {})
    assert not result.allowed and calls == []


def test_screenshot_cannot_choose_a_path(tmp_path):
    calls = []
    gw = screenshot_gateway(tmp_path, calls)
    assert not gw.request("screenshot", "take_screenshot", {"path": "/etc/passwd"}).allowed
    assert calls == []


@pytest.mark.parametrize("text,expected", [
    ("how's the battery", ("system_info", "get_battery", {})),
    ("What is the battery level?", ("system_info", "get_battery", {})),
    ("battery", ("system_info", "get_battery", {})),
    ("how much battery do i have left", ("system_info", "get_battery", {})),
    ("how much memory is free", ("system_info", "get_memory", {})),
    ("ram usage", ("system_info", "get_memory", {})),
    ("how much disk space is left", ("system_info", "get_disk", {})),
    ("how much space do i have left", ("system_info", "get_disk", {})),
    ("cpu usage", ("system_info", "get_cpu", {})),
    ("how busy is the computer", ("system_info", "get_cpu", {})),
    ("take a screenshot", ("screenshot", "take_screenshot", {})),
    ("please take a screenshot", ("screenshot", "take_screenshot", {})),
    ("screenshot", ("screenshot", "take_screenshot", {})),
    ("capture the screen", ("screenshot", "take_screenshot", {})),
])
def test_info_phrases_match(text, expected):
    assert parse_info_request(text) == expected


@pytest.mark.parametrize("text", [
    "what is a battery", "tell me about memory", "take a picture",
    "who is elon musk", "how much is the trip from kenya to dubai",
    "the battery of tests failed", "open my browser", "", None,
])
def test_conversation_is_not_an_info_command(text):
    assert parse_info_request(text) is None
