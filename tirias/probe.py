"""Looks at this computer and reports what TIRIAS could use here.

Read only. It never records from the microphone, starts a program, changes a setting, or sends
anything anywhere. It only asks the system what is installed and what is plugged in.
The install hints are for Debian-based Linux (such as Kali, Ubuntu, Mint).
"""

import json
import os
import platform
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Finding:
    key: str
    title: str
    found: bool       # the tool or device exists
    usable: bool      # and TIRIAS has code that can use it today
    detail: str = ""
    hint: str = ""
    used_for: str = ""


class RealSystem:
    """The only place that touches the real computer, so tests can use a fake."""

    def which(self, name):
        return shutil.which(name)

    def getenv(self, name, default=""):
        return os.environ.get(name, default)

    def run(self, command, timeout=4):
        try:
            done = subprocess.run(command, shell=False, stdin=subprocess.DEVNULL, capture_output=True,
                                  text=True, timeout=timeout, check=False)
        except (OSError, subprocess.SubprocessError):
            return 127, "", ""
        return done.returncode, done.stdout, done.stderr

    def exists(self, path):
        return Path(path).exists()

    def platform(self):
        return platform.system(), platform.release()

    def ram_gb(self):
        import psutil
        return psutil.virtual_memory().total / 2 ** 30

    def cpu_threads(self):
        return os.cpu_count() or 1

    def has_battery(self):
        import psutil
        return psutil.sensors_battery() is not None

    def input_device_count(self):
        try:
            import sounddevice as sd
            return sum(1 for device in sd.query_devices() if device.get("max_input_channels", 0) > 0)
        except Exception:
            return 0

    def python_module(self, name):
        import importlib.util
        try:
            return importlib.util.find_spec(name) is not None
        except (ImportError, ValueError):
            return False

    def piper_voices(self):
        folder = Path(__file__).resolve().parents[1] / "models" / "piper"
        return sorted(path.stem for path in folder.glob("*.onnx")) if folder.is_dir() else []


def _tool(system, names):
    return next((name for name in names if system.which(name)), None)


def _session(system):
    kind = system.getenv("XDG_SESSION_TYPE").lower()
    if kind:
        return kind
    if system.getenv("DISPLAY"):
        return "x11"
    return "wayland" if system.getenv("WAYLAND_DISPLAY") else "none"


def probe_os(s):
    name, release = s.platform()
    return Finding("os", "Operating system", True, name == "Linux", f"{name} {release}",
                   "TIRIAS actions are written for Linux so far; Windows needs its own versions.", "everything")


def probe_session(s):
    kind = _session(s)
    if kind == "none":
        return Finding("session", "Desktop session", False, False, "no graphical session found",
                       "Run TIRIAS from your desktop, not a text-only terminal.", "windows, screenshots, popups")
    detail = kind if kind == "x11" else f"{kind} (window and keyboard tools do not work on this)"
    return Finding("session", "Desktop session", True, kind == "x11", detail,
                   "Log in with an X11 session if your system offers one.", "windows, screenshots, popups")


def probe_windows(s):
    missing = [name for name in ("wmctrl", "xdotool") if not s.which(name)]
    used = "switch, close and arrange windows; keyboard shortcuts and dictation"
    if missing:
        return Finding("windows", "Window and keyboard control", len(missing) < 2, False,
                       "missing: " + ", ".join(missing), "sudo apt install wmctrl xdotool", used)
    kind = _session(s)
    if kind != "x11":
        return Finding("windows", "Window and keyboard control", True, False,
                       f"installed, but this is a {kind} session and these tools only work on X11",
                       "Log in with an X11 session.", used)
    return Finding("windows", "Window and keyboard control", True, True, "wmctrl and xdotool on X11", "", used)


def probe_volume(s):
    backend = _tool(s, ("wpctl", "pactl", "amixer"))
    used = "volume up, down, mute"
    if backend is None:
        return Finding("volume", "Speaker volume", False, False, "", "sudo apt install pipewire-bin", used)
    if backend != "wpctl":
        return Finding("volume", "Speaker volume", True, False,
                       f"{backend} found; TIRIAS only supports wpctl so far", "", used)
    return Finding("volume", "Speaker volume", True, True, "wpctl", "", used)


def probe_brightness(s):
    used = "brighter, dimmer, set brightness"
    if not s.which("brightnessctl"):
        return Finding("brightness", "Screen brightness", False, False, "", "sudo apt install brightnessctl", used)
    code, out, err = s.run(["brightnessctl", "-m"])
    if code == 0 and out.strip():
        return Finding("brightness", "Screen brightness", True, True, "brightnessctl with a backlight", "", used)
    lines = (err or out).strip().splitlines()
    return Finding("brightness", "Screen brightness", True, False, lines[-1] if lines else "no backlight reported",
                   "sudo usermod -aG video $USER, then log out and in", used)


def probe_media(s):
    found = bool(s.which("playerctl"))
    return Finding("media", "Music controls", found, found, "playerctl" if found else "",
                   "sudo apt install playerctl", "pause, play, next, previous")


def probe_screenshot(s):
    tool = _tool(s, ("scrot", "gnome-screenshot", "grim"))
    usable = tool == "scrot"
    detail = "" if tool is None else ("scrot" if usable else f"{tool} found; TIRIAS only supports scrot so far")
    return Finding("screenshot", "Screenshots", tool is not None, usable, detail,
                   "sudo apt install scrot", "take a screenshot, read the screen")


def probe_ocr(s):
    used = "read and summarize the screen"
    if not s.which("tesseract"):
        return Finding("ocr", "Text recognition (OCR)", False, False, "", "sudo apt install tesseract-ocr", used)
    code, out, err = s.run(["tesseract", "--list-langs"])
    languages = (out + "\n" + err).split()
    if code == 0 and "eng" in languages:
        return Finding("ocr", "Text recognition (OCR)", True, True, "tesseract with English", "", used)
    return Finding("ocr", "Text recognition (OCR)", True, False, "no English language data",
                   "sudo apt install tesseract-ocr-eng", used)


def probe_clipboard(s):
    tool = _tool(s, ("xclip", "wl-paste"))
    usable = tool == "xclip"
    detail = "" if tool is None else ("xclip" if usable else f"{tool} found; TIRIAS only supports xclip so far")
    return Finding("clipboard", "Clipboard", tool is not None, usable, detail,
                   "sudo apt install xclip", "read or summarize what you copied")


def probe_sound_out(s):
    tool = _tool(s, ("paplay", "pw-play", "aplay"))
    detail = "" if tool is None else (tool if tool != "aplay" else "aplay (fails if another program holds the sound device)")
    return Finding("sound_out", "Playing sound", tool is not None, tool is not None, detail,
                   "sudo apt install pulseaudio-utils", "her voice and chimes")


def probe_microphone(s):
    count = s.input_device_count()
    detail = f"{count} input device{'s' if count != 1 else ''}" if count else ""
    return Finding("microphone", "Microphone", count > 0, count > 0, detail,
                   "Plug in or enable a microphone.", "voice commands")


def probe_battery(s):
    found = s.has_battery()
    return Finding("battery", "Battery", found, found, "present" if found else "", "", "battery level reports")


def probe_power(s):
    found = bool(s.which("systemctl"))
    lock = _tool(s, ("xflock4", "loginctl"))
    return Finding("power", "Lock, sleep and shut down", found, found,
                   ("systemctl" + (f", lock with {lock}" if lock else ", no screen locker found")) if found else "",
                   "", "lock, sleep, log out, restart, shut down (risky ones ask first)")


def probe_network(s):
    found = bool(s.which("nmcli"))
    return Finding("network", "Network information", found, found, "nmcli" if found else "",
                   "sudo apt install network-manager", "Wi-Fi name, online check")


def probe_notifications(s):
    found = bool(s.which("notify-send"))
    return Finding("notifications", "Desktop popups", found, found, "notify-send" if found else "",
                   "sudo apt install libnotify-bin", "listening and reply popups, reminders")


def probe_apps(s):
    from tirias.app_registry import list_applications

    applications = list_applications()
    ready = [app.name for app in applications if s.exists(app.executable)]
    missing = [app.name for app in applications if not s.exists(app.executable)]
    detail = ("ready: " + ", ".join(ready)) if ready else ""
    if missing:
        detail += ("; " if detail else "") + "not found: " + ", ".join(missing)
    return Finding("apps", "Approved programs", bool(ready), bool(ready), detail, "", "open the browser, files, terminal, settings")


def probe_local_ai(s):
    used = "understanding loose sentences and chatting offline"
    if not s.which("ollama"):
        return Finding("local_ai", "Local AI (Ollama)", False, False, "", "install Ollama from ollama.com", used)
    code, out, _err = s.run(["ollama", "list"], timeout=6)
    if code != 0:
        return Finding("local_ai", "Local AI (Ollama)", True, False, "installed, but the service is not answering",
                       "sudo systemctl start ollama", used)
    models = [line.split()[0] for line in out.splitlines()[1:] if line.strip()]
    return Finding("local_ai", "Local AI (Ollama)", True, bool(models),
                   ("models: " + ", ".join(models)) if models else "no models installed",
                   "ollama pull qwen2.5:1.5b", used)


def probe_speech_to_text(s):
    found = s.python_module("faster_whisper")
    return Finding("speech_to_text", "Speech recognition (Whisper)", found, found, "faster-whisper" if found else "",
                   "pip install faster-whisper", "voice commands")


def probe_wake_word(s):
    found = s.python_module("openwakeword")
    return Finding("wake_word", "Wake word (openWakeWord)", found, found, "openwakeword" if found else "",
                   "pip install openwakeword", "saying hey jarvis")


def probe_voice(s):
    module, voices = s.python_module("piper"), s.piper_voices()
    detail = (f"{len(voices)} voice file{'s' if len(voices) != 1 else ''}" if module else "piper-tts is not installed")
    return Finding("voice", "Spoken replies (Piper)", module, module and bool(voices), detail,
                   "pip install piper-tts, then python -m piper.download_voices", "her voice")


def probe_hardware(s):
    ram, threads = s.ram_gb(), s.cpu_threads()
    detail = f"{ram:.1f} GB memory, {threads} processor threads"
    if s.which("nvidia-smi"):
        detail += ", NVIDIA graphics card"
    return Finding("hardware", "This computer's power", True, True, detail, "", "choosing model sizes")


PROBES = [probe_os, probe_session, probe_windows, probe_volume, probe_brightness, probe_media, probe_screenshot,
          probe_ocr, probe_clipboard, probe_sound_out, probe_microphone, probe_battery, probe_power, probe_network,
          probe_notifications, probe_apps, probe_local_ai, probe_speech_to_text, probe_wake_word, probe_voice,
          probe_hardware]


def scan(system=None):
    system = system or RealSystem()
    findings = []
    for probe in PROBES:
        try:
            findings.append(probe(system))
        except Exception:
            key = probe.__name__.removeprefix("probe_")
            findings.append(Finding(key, key.replace("_", " ").capitalize(), False, False, "could not check"))
    return findings


def recommend(ram_gb, threads):
    """Guidance for model sizes. It is advice, not a rule."""
    if ram_gb < 6:
        return {"whisper": "tiny.en", "model": "a model under 1 GB (for example qwen2.5:0.5b)",
                "note": "Memory is tight: keep few programs open. Accuracy will be lower."}
    if ram_gb < 12:
        return {"whisper": "base.en", "model": "qwen2.5:1.5b",
                "note": "A 3B model is possible only if you close other programs."}
    return {"whisper": "small.en", "model": "qwen2.5:3b or llama3.2:3b",
            "note": "Check each model's licence before selling anything."}


def report(findings, advice=None):
    groups = (("Ready to use", [f for f in findings if f.usable]),
              ("Found, but TIRIAS cannot use it yet", [f for f in findings if f.found and not f.usable]),
              ("Not found", [f for f in findings if not f.found]))
    lines = []
    for title, items in groups:
        if not items:
            continue
        lines.append(f"\n{title} ({len(items)})")
        for finding in items:
            lines.append(f"  - {finding.title}: {finding.detail}" if finding.detail else f"  - {finding.title}")
            if title != "Ready to use" and finding.hint:
                lines.append(f"      how to fix: {finding.hint}")
    if advice:
        lines.append(f"\nFor this computer: speech {advice['whisper']}, AI {advice['model']}. {advice['note']}")
    return "\n".join(lines).lstrip("\n")


def to_state(findings):
    return {"version": 1, "findings": {f.key: {"found": f.found, "usable": f.usable, "detail": f.detail}
                                        for f in findings}}


def compare(old, new):
    if not old or "findings" not in old:
        return {"first_scan": True, "gained": [], "lost": []}
    before = {key: bool(value.get("usable")) for key, value in old["findings"].items()}
    now = {key: bool(value.get("usable")) for key, value in new["findings"].items()}
    return {"first_scan": False,
            "gained": sorted(key for key, usable in now.items() if usable and not before.get(key)),
            "lost": sorted(key for key, usable in before.items() if usable and not now.get(key))}


def default_state_path():
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / "tirias" / "scan.json"


def load_scan(path=None):
    try:
        data = json.loads(Path(path or default_state_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("findings"), dict) else None


def save_scan(path, findings):
    target = Path(path or default_state_path())
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(to_state(findings), indent=2), encoding="utf-8")
    os.replace(temporary, target)
