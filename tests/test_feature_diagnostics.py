import socket
from types import SimpleNamespace

import pytest

from tirias.features import compile_rules, find_request
from tirias.features.base import Feature
from tirias.features.diagnostics import RULES, DiagnosticsSkill
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager

ROUTE = compile_rules([Feature(skills=[], rules=RULES)])


class FakeProc:
    def __init__(self, name, cpu, mem):
        self.info = {"name": name}
        self._cpu, self._mem = cpu, mem

    def cpu_percent(self, interval=None):
        return self._cpu

    def memory_percent(self):
        return self._mem


class FakePsutil:
    def net_if_addrs(self):
        return {
            "lo": [SimpleNamespace(family=socket.AF_INET, address="127.0.0.1")],
            "wlan0": [SimpleNamespace(family=socket.AF_INET, address="192.168.1.5")],
        }

    def process_iter(self, attrs=None):
        return [FakeProc("firefox", 30.0, 12.0), FakeProc("firefox", 20.0, 8.0),
                FakeProc("python", 5.0, 3.0), FakeProc("idle", 0.0, 0.0)]


def gateway(tmp_path, outputs=None, psutil_module=None, permissions=("system.read",)):
    def run(command):
        if "networking" in command:
            return (outputs or {}).get("connectivity", "full\n")
        return (outputs or {}).get("wifi", "no:Neighbor\nyes:HomeNet\n")

    skill = DiagnosticsSkill(psutil_module=psutil_module or FakePsutil(), runner=run, sleep=lambda s: None)
    manager = SkillManager()
    ok, errors = manager.register_skill(skill)
    assert ok, errors
    assert manager.enable_skill("diagnostics")
    return SkillGateway(manager, permissions, audit_path=tmp_path / "audit.log")


def test_ip_skips_loopback(tmp_path):
    assert gateway(tmp_path).request("diagnostics", "get_ip", {}).message == "Done: Your local IP address is wlan0 192.168.1.5."


def test_ip_when_offline(tmp_path):
    offline = SimpleNamespace(net_if_addrs=lambda: {"lo": []})
    result = gateway(tmp_path, psutil_module=offline).request("diagnostics", "get_ip", {})
    assert result.message.startswith("Failed: No network address")


def test_wifi(tmp_path):
    assert gateway(tmp_path).request("diagnostics", "get_wifi", {}).message == "Done: You are connected to the Wi-Fi network HomeNet."
    none = gateway(tmp_path, outputs={"wifi": "no:Neighbor\n"})
    assert none.request("diagnostics", "get_wifi", {}).message == "Done: You are not connected to a Wi-Fi network."


@pytest.mark.parametrize("state,expected", [
    ("full\n", "Done: You are online."),
    ("none\n", "Done: You are not connected to any network."),
    ("weird\n", "Done: The connection state is weird."),
])
def test_connection(tmp_path, state, expected):
    gw = gateway(tmp_path, outputs={"connectivity": state})
    assert gw.request("diagnostics", "check_connection", {}).message == expected


def test_top_processes_are_grouped_by_name(tmp_path):
    gw = gateway(tmp_path)
    assert gw.request("diagnostics", "top_cpu", {}).message == "Done: Using the most CPU: firefox 50 percent, python 5 percent."
    assert gw.request("diagnostics", "top_memory", {}).message == "Done: Using the most memory: firefox 20 percent, python 3 percent."


def test_denied_without_permission(tmp_path):
    assert not gateway(tmp_path, permissions=()).request("diagnostics", "get_ip", {}).allowed


@pytest.mark.parametrize("text,action", [
    ("what's my ip address", "get_ip"), ("what is my ip", "get_ip"),
    ("what wifi am I connected to", "get_wifi"), ("which wifi am i on", "get_wifi"),
    ("what's my wifi name", "get_wifi"),
    ("am I online", "check_connection"), ("is the internet working", "check_connection"),
    ("what's using my cpu", "top_cpu"), ("what is slowing down my computer", "top_cpu"),
    ("what's eating my memory", "top_memory"),
])
def test_phrases(text, action):
    assert find_request(ROUTE, text) == ("diagnostics", action, {})


@pytest.mark.parametrize("text", ["what is an ip address", "tell me about wifi", "am i dreaming"])
def test_conversation_is_not_a_diagnostic_command(text):
    assert find_request(ROUTE, text) is None
