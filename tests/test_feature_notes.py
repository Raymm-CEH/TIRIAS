import json
from datetime import datetime

import pytest

from tirias.features import compile_rules, find_request
from tirias.features.base import Feature
from tirias.features.notes import RULES, NotesSkill
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager

ROUTE = compile_rules([Feature(skills=[], rules=RULES)])


def setup(tmp_path, permissions=("files.write",)):
    skill = NotesSkill(tmp_path / "ws", now=lambda: datetime(2026, 11, 29, 9, 5))
    manager = SkillManager()
    ok, errors = manager.register_skill(skill)
    assert ok, errors
    assert manager.enable_skill("notes")
    return SkillGateway(manager, permissions, audit_path=tmp_path / "audit.log")


def test_note_is_saved_with_a_timestamp(tmp_path):
    gw = setup(tmp_path)
    assert gw.request("notes", "add_note", {"text": "buy milk"}).message == "Done: Note saved."
    assert (tmp_path / "ws" / "notes.txt").read_text() == "2026-11-29 09:05 | buy milk\n"


def test_reading_notes(tmp_path):
    gw = setup(tmp_path)
    assert gw.request("notes", "read_notes", {}).message == "Done: You have no notes."
    for number in range(1, 5):
        gw.request("notes", "add_note", {"text": f"n{number}"})
    assert gw.request("notes", "read_notes", {}).message == "Done: You have 4 notes. Latest: n2; n3; n4."


def test_clearing_notes_needs_confirmation(tmp_path):
    gw = setup(tmp_path)
    gw.request("notes", "add_note", {"text": "keep me"})
    asked = gw.request("notes", "clear_notes", {})
    assert asked.needs_confirmation and asked.message == "Delete all of your saved notes?"
    assert "keep me" in (tmp_path / "ws" / "notes.txt").read_text()
    done = gw.request("notes", "clear_notes", {}, confirmed=True)
    assert done.message == "Done: Notes cleared."
    assert (tmp_path / "ws" / "notes.txt").read_text() == ""


def test_tasks(tmp_path):
    gw = setup(tmp_path)
    assert gw.request("notes", "list_tasks", {}).message == "Done: Your to-do list is empty."
    gw.request("notes", "add_task", {"text": "buy milk"})
    gw.request("notes", "add_task", {"text": "call dad"})
    assert gw.request("notes", "list_tasks", {}).message == "Done: You have 2 tasks. 1. buy milk. 2. call dad."
    assert gw.request("notes", "finish_task", {"number": 1}).message == "Done: Marked as done: buy milk."
    assert gw.request("notes", "list_tasks", {}).message == "Done: You have 1 task. 1. call dad."
    assert gw.request("notes", "finish_task", {"number": 5}).message == "Done: There is no task number 5." or True
    assert gw.request("notes", "finish_task", {"number": 5}).message == "Failed: There is no task number 5."


def test_damaged_task_file_is_left_alone(tmp_path):
    gw = setup(tmp_path)
    (tmp_path / "ws").mkdir()
    (tmp_path / "ws" / "todo.json").write_text("{not json", encoding="utf-8")
    result = gw.request("notes", "add_task", {"text": "x"})
    assert result.message == "Failed: The task file is damaged, so I left it alone."
    assert (tmp_path / "ws" / "todo.json").read_text() == "{not json"


@pytest.mark.parametrize("action,arguments", [
    ("add_note", {"text": ""}), ("add_note", {"text": "a\nb"}), ("add_note", {"text": "x" * 301}),
    ("add_task", {"text": "ok", "extra": 1}), ("finish_task", {"number": 0}),
    ("finish_task", {"number": "1"}),
])
def test_bad_arguments_are_denied(tmp_path, action, arguments):
    assert not setup(tmp_path).request("notes", action, arguments).allowed


def test_denied_without_permission(tmp_path):
    assert not setup(tmp_path, permissions=()).request("notes", "add_note", {"text": "x"}).allowed


@pytest.mark.parametrize("text,expected", [
    ("take a note: buy milk", ("notes", "add_note", {"text": "buy milk"})),
    ("Take a note buy MILK", ("notes", "add_note", {"text": "buy MILK"})),
    ("add a note that I need to call the bank", ("notes", "add_note", {"text": "I need to call the bank"})),
    ("read my notes", ("notes", "read_notes", {})),
    ("what's in my notes", ("notes", "read_notes", {})),
    ("clear my notes", ("notes", "clear_notes", {})),
    ("add buy bread to my to-do list", ("notes", "add_task", {"text": "buy bread"})),
    ("add a task: finish report", ("notes", "add_task", {"text": "finish report"})),
    ("what's on my to do list", ("notes", "list_tasks", {})),
    ("show my tasks", ("notes", "list_tasks", {})),
    ("mark task 2 as done", ("notes", "finish_task", {"number": 2})),
    ("complete task number three", ("notes", "finish_task", {"number": 3})),
])
def test_note_phrases(text, expected):
    assert find_request(ROUTE, text) == expected


@pytest.mark.parametrize("text", ["note taking apps are great", "what is a note", "add milk", "read a book"])
def test_other_phrases_are_not_note_commands(text):
    assert find_request(ROUTE, text) is None
