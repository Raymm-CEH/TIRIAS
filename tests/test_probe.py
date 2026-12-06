import pytest

from tirias.probe import (Finding, RealSystem, compare, load_scan, recommend, report, save_scan, scan, to_state)


class FakeSystem:
    def __init__(self, tools=(), env=None, outputs=None, ram=8.0, threads=4, battery=True, inputs=1,
                 modules=(), voices=(), existing=(), os_name="Linux"):
        self.tools, self.env, self.outputs = set(tools), env or {}, outputs or {}
        self.ram, self.threads, self.battery, self.inputs = ram, threads, battery, inputs
        self.modules, self.voices, self.existing, self.os_name = set(modules), list(voices), set(existing), os_name

    def which(self, name):
        return f"/usr/bin/{name}" if name in self.tools else None

    def getenv(self, name, default=""):
        return self.env.get(name, default)

    def run(self, command, timeout=4):
        return self.outputs.get(tuple(command), (127, "", ""))

    def exists(self, path):
        return str(path) in self.existing

    def platform(self):
        return self.os_name, "6.18.12-kali"

    def ram_gb(self):
        return self.ram

    def cpu_threads(self):
        return self.threads

    def has_battery(self):
        return self.battery

    def input_device_count(self):
        return self.inputs

    def python_module(self, name):
        return name in self.modules

    def piper_voices(self):
        return self.voices


def find(findings, key):
    return next(f for f in findings if f.key == key)


X11 = {"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"}


def test_an_empty_computer_is_reported_without_crashing():
    findings = scan(FakeSystem(inputs=0, battery=False))
    assert all(isinstance(f, Finding) for f in findings)
    volume = find(findings, "volume")
    assert volume.found is False and volume.hint
    assert find(findings, "microphone").found is False and find(findings, "session").found is False


def test_volume_backends():
    assert find(scan(FakeSystem(tools={"wpctl"})), "volume").usable is True
    other = find(scan(FakeSystem(tools={"pactl"})), "volume")
    assert other.found is True and other.usable is False and "pactl" in other.detail


def test_brightness():
    good = {("brightnessctl", "-m"): (0, "intel_backlight,backlight,9600,50%,19200\n", "")}
    assert find(scan(FakeSystem(tools={"brightnessctl"}, outputs=good)), "brightness").usable is True
    blocked = {("brightnessctl", "-m"): (1, "", "Can't modify brightness: Permission denied")}
    result = find(scan(FakeSystem(tools={"brightnessctl"}, outputs=blocked)), "brightness")
    assert result.found is True and result.usable is False and "Permission denied" in result.detail
    assert find(scan(FakeSystem()), "brightness").found is False


def test_window_tools_need_both_programs_and_x11():
    both = {"wmctrl", "xdotool"}
    assert find(scan(FakeSystem(tools=both, env=X11)), "windows").usable is True
    wayland = find(scan(FakeSystem(tools=both, env={"XDG_SESSION_TYPE": "wayland", "WAYLAND_DISPLAY": "w0"})), "windows")
    assert wayland.found is True and wayland.usable is False and "wayland" in wayland.detail
    half = find(scan(FakeSystem(tools={"wmctrl"}, env=X11)), "windows")
    assert half.found is True and half.usable is False and "missing: xdotool" in half.detail
    assert find(scan(FakeSystem(env=X11)), "windows").found is False


def test_session_types():
    assert find(scan(FakeSystem(env=X11)), "session").usable is True
    wayland = find(scan(FakeSystem(env={"XDG_SESSION_TYPE": "wayland", "WAYLAND_DISPLAY": "w0"})), "session")
    assert wayland.found is True and wayland.usable is False
    assert find(scan(FakeSystem(env={"DISPLAY": ":0"})), "session").usable is True


def test_ocr_needs_english_data():
    good = {("tesseract", "--list-langs"): (0, "List of available languages (2):\neng\nosd\n", "")}
    assert find(scan(FakeSystem(tools={"tesseract"}, outputs=good)), "ocr").usable is True
    bad = {("tesseract", "--list-langs"): (0, "List of available languages (1):\nosd\n", "")}
    result = find(scan(FakeSystem(tools={"tesseract"}, outputs=bad)), "ocr")
    assert result.found is True and result.usable is False


def test_local_ai():
    listing = {("ollama", "list"): (0, "NAME ID SIZE MODIFIED\nqwen2.5:1.5b  65ec  986 MB  2 minutes ago\n", "")}
    ready = find(scan(FakeSystem(tools={"ollama"}, outputs=listing)), "local_ai")
    assert ready.usable is True and "qwen2.5:1.5b" in ready.detail
    down = find(scan(FakeSystem(tools={"ollama"}, outputs={("ollama", "list"): (1, "", "")})), "local_ai")
    assert down.found is True and down.usable is False
    assert find(scan(FakeSystem()), "local_ai").found is False


def test_approved_programs_are_looked_for_by_their_exact_path():
    result = find(scan(FakeSystem(existing={"/usr/bin/thunar"})), "apps")
    assert result.usable is True and "Thunar" in result.detail and "not found" in result.detail
    assert find(scan(FakeSystem()), "apps").found is False


def test_voice_needs_the_module_and_a_voice_file():
    assert find(scan(FakeSystem(modules={"piper"}, voices=["en_GB-x"])), "voice").usable is True
    assert find(scan(FakeSystem(modules={"piper"})), "voice").usable is False
    assert find(scan(FakeSystem(voices=["en_GB-x"])), "voice").found is False


def test_microphone_is_only_counted():
    assert find(scan(FakeSystem(inputs=2)), "microphone").detail == "2 input devices"
    assert find(scan(FakeSystem(inputs=1)), "microphone").detail == "1 input device"


def test_other_operating_systems_are_not_usable_yet():
    windows = find(scan(FakeSystem(os_name="Windows")), "os")
    assert windows.found is True and windows.usable is False and "Windows" in windows.detail


def test_hardware_and_advice():
    detail = find(scan(FakeSystem(ram=15.5, threads=14, tools={"nvidia-smi"})), "hardware").detail
    assert "15.5 GB" in detail and "14" in detail and "NVIDIA" in detail
    assert recommend(4.0, 4)["whisper"] == "tiny.en"
    assert recommend(8.0, 8)["whisper"] == "base.en"
    assert recommend(16.0, 8)["whisper"] == "small.en"


def test_a_probe_that_crashes_is_contained():
    class Exploding(FakeSystem):
        def which(self, name):
            raise RuntimeError("boom")

    findings = scan(Exploding())
    assert find(findings, "volume").detail == "could not check"
    assert all(isinstance(f, Finding) for f in findings)


def test_compare():
    old = {"findings": {"volume": {"usable": True}, "ocr": {"usable": False}, "battery": {"usable": True}}}
    new = {"findings": {"volume": {"usable": True}, "ocr": {"usable": True}, "battery": {"usable": False}}}
    assert compare(old, new) == {"first_scan": False, "gained": ["ocr"], "lost": ["battery"]}
    assert compare(None, new)["first_scan"] is True
    assert compare({"nonsense": 1}, new)["first_scan"] is True


def test_saving_keeps_no_personal_details(tmp_path):
    findings = scan(FakeSystem(tools={"wpctl"}, env={**X11, "USER": "raymond", "HOME": "/home/raymond"}))
    path = tmp_path / "scan.json"
    save_scan(path, findings)
    text = path.read_text().lower()
    assert "raymond" not in text and "/home/" not in text and "hostname" not in text
    assert load_scan(path) == to_state(findings)


def test_missing_or_damaged_scan_files_are_ignored(tmp_path):
    assert load_scan(tmp_path / "none.json") is None
    (tmp_path / "bad.json").write_text("{nope")
    assert load_scan(tmp_path / "bad.json") is None
    (tmp_path / "list.json").write_text("[]")
    assert load_scan(tmp_path / "list.json") is None


def test_report_groups_and_hints():
    text = report(scan(FakeSystem(tools={"wpctl", "pactl"}, env=X11)), recommend(8.0, 4))
    assert "Ready to use" in text and "Not found" in text
    assert "how to fix:" in text and "For this computer: speech base.en" in text


def test_the_real_system_scan_never_crashes():
    findings = scan(RealSystem())
    assert len(findings) >= 20 and all(isinstance(f, Finding) for f in findings)
