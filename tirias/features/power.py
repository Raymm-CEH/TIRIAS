"""Lock, sleep, log out, restart and shut down. The risky ones ask for confirmation first."""

import shutil
import subprocess

from tirias.features.base import NO_ARGS, Feature, FeatureSkill


def _spawn(command):
    """Start a fixed command and return at once (sleep, restart and shutdown never come back)."""
    executable = shutil.which(command[0])
    if executable is None:
        raise OSError(f"{command[0]} is not installed.")
    subprocess.Popen(
        [executable, *command[1:]], shell=False, stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
    )
    return ""


class PowerSkill(FeatureSkill):
    SKILL_ID = "power"
    NAME = "Power and Session"
    DESCRIPTION = "Lock the screen, sleep, log out, restart or shut down (risky ones ask first)."
    PERMISSION = "system.manage"
    SCHEMAS = {name: NO_ARGS for name in
               ("lock_screen", "sleep_computer", "log_out", "restart_computer", "shut_down")}
    SENSITIVE = ("log_out", "restart_computer", "shut_down")
    QUESTIONS = {
        "log_out": "Log out of your session? Unsaved work in open programs may be lost.",
        "restart_computer": "Restart the computer? Unsaved work may be lost.",
        "shut_down": "Shut down the computer? Unsaved work may be lost.",
    }

    def _run(self, command):
        return (self._runner or _spawn)(command)

    def _first(self, commands):
        last = OSError("No supported command was found.")
        for command in commands:
            try:
                self._run(command)
                return
            except OSError as error:
                last = error
        raise last

    def _do_lock_screen(self):
        self._first([["xflock4"], ["loginctl", "lock-session"]])
        return "Screen locked."

    def _do_sleep_computer(self):
        self._first([["systemctl", "suspend"]])
        return "Going to sleep."

    def _do_log_out(self):
        self._first([["xfce4-session-logout", "--logout"]])
        return "Logging out."

    def _do_restart_computer(self):
        self._first([["systemctl", "reboot"]])
        return "Restarting."

    def _do_shut_down(self):
        self._first([["systemctl", "poweroff"]])
        return "Shutting down."


def _fixed(action):
    return lambda m: ("power", action, {})


_DEVICE = r"(?:computer|laptop|pc|machine)"
RULES = [
    (r"lock(?: (?:the|my))? (?:screen|computer|laptop|pc)", _fixed("lock_screen")),
    (r"put (?:the |my )?(?:computer|laptop|pc) to sleep|(?:suspend|sleep) (?:the |my )?(?:computer|laptop|pc)",
     _fixed("sleep_computer")),
    (r"(?:log|sign) (?:me )?out|logout", _fixed("log_out")),
    (r"(?:restart|reboot)(?: (?:the |my )?" + _DEVICE + r")?", _fixed("restart_computer")),
    (r"(?:shut ?down|power off|turn off)(?: (?:the|my))? " + _DEVICE, _fixed("shut_down")),
]


def build(core):
    return Feature(skills=[PowerSkill()], rules=RULES)
