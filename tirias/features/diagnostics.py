"""Network status and which programs use the most CPU or memory (read only)."""

import socket
import time

import psutil

from tirias.features.base import NO_ARGS, Feature, FeatureSkill


class DiagnosticsSkill(FeatureSkill):
    SKILL_ID = "diagnostics"
    NAME = "Diagnostics"
    DESCRIPTION = "Report network status and the biggest CPU and memory users (read only)."
    PERMISSION = "system.read"
    SCHEMAS = {name: NO_ARGS for name in
               ("get_ip", "get_wifi", "check_connection", "top_cpu", "top_memory")}

    def __init__(self, psutil_module=None, runner=None, sleep=time.sleep):
        super().__init__(runner=runner)
        self._psutil = psutil_module
        self._sleep = sleep

    def _ps(self):
        return self._psutil if self._psutil is not None else psutil

    def _do_get_ip(self):
        found = []
        for name, items in sorted(self._ps().net_if_addrs().items()):
            if name == "lo":
                continue
            for item in items:
                if item.family == socket.AF_INET and not item.address.startswith("127."):
                    found.append(f"{name} {item.address}")
        if not found:
            raise OSError("No network address was found. You may be offline.")
        return "Your local IP address is " + ", ".join(found) + "."

    def _do_get_wifi(self):
        output = self._run(["nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi"])
        for line in output.splitlines():
            if line.startswith("yes:"):
                name = line[4:].replace("\\:", ":").strip()
                if name:
                    return f"You are connected to the Wi-Fi network {name}."
        return "You are not connected to a Wi-Fi network."

    def _do_check_connection(self):
        state = self._run(["nmcli", "networking", "connectivity"]).strip().lower()
        messages = {
            "full": "You are online.",
            "limited": "You are connected to a network, but the internet may not be reachable.",
            "portal": "You need to sign in to this network first.",
            "none": "You are not connected to any network.",
        }
        return messages.get(state, f"The connection state is {state or 'unknown'}.")

    def _top(self, measure, label):
        processes = list(self._ps().process_iter(["name"]))
        if measure == "cpu":
            for process in processes:
                try:
                    process.cpu_percent(None)
                except Exception:
                    pass
            self._sleep(0.5)
        totals = {}
        for process in processes:
            try:
                value = process.cpu_percent(None) if measure == "cpu" else process.memory_percent()
                name = process.info.get("name") or "unknown"
            except Exception:
                continue
            totals[name] = totals.get(name, 0.0) + float(value or 0.0)
        ranked = sorted(totals.items(), key=lambda item: item[1], reverse=True)
        top = [f"{name} {value:.0f} percent" for name, value in ranked[:3] if value >= 0.5]
        if not top:
            return f"Nothing is using much {label} right now."
        return f"Using the most {label}: " + ", ".join(top) + "."

    def _do_top_cpu(self):
        return self._top("cpu", "CPU")

    def _do_top_memory(self):
        return self._top("memory", "memory")


def _fixed(action):
    return lambda m: ("diagnostics", action, {})


RULES = [
    (r"what(?:'s| is) (?:my|the)(?: local)? ip(?: address)?", _fixed("get_ip")),
    (r"(?:what|which) wi-?fi(?: network)?(?: am i| are we)?(?: connected to| on| using)?"
     r"|what(?:'s| is) my wi-?fi(?: name| network)?|which network am i on", _fixed("get_wifi")),
    (r"am i (?:online|connected)(?: to the internet)?|is the internet (?:working|up|down)"
     r"|check (?:my )?(?:internet )?connection|do i have internet", _fixed("check_connection")),
    (r"what(?:'s| is) (?:using|eating|hogging|taking)(?: up)?(?: all)?(?: my| the)? (?:cpu|processor)"
     r"|what(?:'s| is) slowing(?: down)? my (?:computer|laptop|pc)|(?:top|busiest) processes",
     _fixed("top_cpu")),
    (r"what(?:'s| is) (?:using|eating|taking)(?: up)?(?: all)?(?: my| the)? (?:memory|ram)"
     r"|which (?:app|program) uses the most (?:memory|ram)", _fixed("top_memory")),
]


def build(core):
    return Feature(skills=[DiagnosticsSkill()], rules=RULES)
