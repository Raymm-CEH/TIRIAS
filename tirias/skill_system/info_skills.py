"""Information and capture skills: battery, memory, disk, CPU, screenshots. Gateway only."""

import time
from pathlib import Path

import psutil

from tirias.skill_system.system_skills import NO_ARGS, _SystemSkill

GB = 1024 ** 3


class SystemInfoSkill(_SystemSkill):
    SKILL_ID = "system_info"
    NAME = "System Information"
    DESCRIPTION = "Report battery, memory, disk and CPU status (read only)."
    PERMISSION = "system.read"
    SCHEMAS = {name: NO_ARGS for name in ("get_battery", "get_memory", "get_disk", "get_cpu")}

    def __init__(self, psutil_module=None, disk_path="/", runner=None):
        super().__init__(runner=runner)
        self._psutil = psutil_module
        self._disk_path = str(disk_path)

    def _ps(self):
        return self._psutil if self._psutil is not None else psutil

    def _do_get_battery(self):
        battery = self._ps().sensors_battery()
        if battery is None:
            return "No battery was found on this computer."
        percent = int(round(battery.percent))
        if battery.power_plugged:
            return f"Battery is at {percent} percent and plugged in."
        seconds = battery.secsleft
        if isinstance(seconds, (int, float)) and seconds > 0:
            hours, minutes = divmod(int(seconds) // 60, 60)
            left = (f"{hours} hour{'s' if hours != 1 else ''} " if hours else "")
            left += f"{minutes} minute{'s' if minutes != 1 else ''}"
            return f"Battery is at {percent} percent, on battery, about {left} left."
        return f"Battery is at {percent} percent and on battery power."

    def _do_get_memory(self):
        memory = self._ps().virtual_memory()
        return (f"Memory: {memory.available / GB:.1f} GB available of "
                f"{memory.total / GB:.1f} GB, {memory.percent:.0f} percent in use.")

    def _do_get_disk(self):
        usage = self._ps().disk_usage(self._disk_path)
        return f"Disk: {usage.free / GB:.1f} GB free of {usage.total / GB:.1f} GB."

    def _do_get_cpu(self):
        percent = self._ps().cpu_percent(interval=0.3)
        cores = self._ps().cpu_count()
        return f"CPU is at {percent:.0f} percent across {cores} cores."


class ScreenshotSkill(_SystemSkill):
    SKILL_ID = "screenshot"
    NAME = "Screenshot"
    DESCRIPTION = "Save a screenshot of the screen into one fixed folder."
    PERMISSION = "desktop.interact"
    SCHEMAS = {"take_screenshot": NO_ARGS}

    def __init__(self, directory, runner=None):
        super().__init__(runner=runner)
        self._directory = Path(directory)

    def _do_take_screenshot(self):
        self._directory.mkdir(parents=True, exist_ok=True)
        path = self._directory / f"tirias-{time.strftime('%Y%m%d-%H%M%S')}.png"
        if path.exists():
            raise OSError("A screenshot was just taken. Wait a second and try again.")
        self._run(["scrot", str(path)])
        if not path.is_file():
            raise OSError("The screenshot was not saved.")
        return f"Screenshot saved to {path}."
