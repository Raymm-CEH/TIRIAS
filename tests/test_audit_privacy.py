import json

from tirias.features.notes import NotesSkill
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager


def make(tmp_path):
    gateway = SkillGateway(SkillManager(), (), audit_path=tmp_path / "audit.log")
    ok, errors = gateway.add_skill(NotesSkill(tmp_path / "ws"), grantable={"files.write"})
    assert ok, errors
    return gateway


def last_entry(tmp_path):
    return json.loads((tmp_path / "audit.log").read_text().splitlines()[-1])


def test_note_text_never_reaches_the_audit_log(tmp_path):
    gateway = make(tmp_path)
    assert gateway.request("notes", "add_note", {"text": "the launch plan"}).allowed
    assert "launch plan" not in (tmp_path / "audit.log").read_text()
    entry = last_entry(tmp_path)
    assert entry["outcome"] == "allowed" and entry["arguments"] == "<hidden>"


def test_bad_private_arguments_are_hidden_too(tmp_path):
    gateway = make(tmp_path)
    gateway.request("notes", "add_note", {"text": "bad\nline with secret words"})
    assert "secret words" not in (tmp_path / "audit.log").read_text()
    assert last_entry(tmp_path)["outcome"] == "denied"


def test_non_private_actions_still_log_their_arguments(tmp_path):
    gateway = make(tmp_path)
    gateway.request("notes", "finish_task", {"number": 7})
    assert last_entry(tmp_path)["arguments"] == "{'number': 7}"
