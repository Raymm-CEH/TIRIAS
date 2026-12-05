"""Notes and a to-do list, stored in the TIRIAS workspace folder."""

import json
import os
from datetime import datetime
from pathlib import Path

from tirias.features.base import (NO_ARGS, NUM, Feature, FeatureSkill,
                                  int_schema, text_schema, to_int)


class NotesSkill(FeatureSkill):
    SKILL_ID = "notes"
    NAME = "Notes and Tasks"
    DESCRIPTION = "Save notes and a to-do list in the TIRIAS workspace folder."
    PERMISSION = "files.write"
    MAX_NOTES = 500
    MAX_TASKS = 200
    SCHEMAS = {
        "add_note": text_schema("text"),
        "read_notes": NO_ARGS,
        "clear_notes": NO_ARGS,
        "add_task": text_schema("text"),
        "list_tasks": NO_ARGS,
        "finish_task": int_schema("number", 1, 200),
    }
    SENSITIVE = ("clear_notes",)
    PRIVATE = ("add_note", "add_task")
    QUESTIONS = {"clear_notes": "Delete all of your saved notes?"}

    def __init__(self, directory, now=None):
        super().__init__()
        self._dir = Path(directory)
        self._now = now or datetime.now

    def _notes_file(self):
        return self._dir / "notes.txt"

    def _tasks_file(self):
        return self._dir / "todo.json"

    def _note_lines(self):
        try:
            text = self._notes_file().read_text(encoding="utf-8")
        except FileNotFoundError:
            return []
        except OSError as error:
            raise OSError(f"I couldn't read the notes file: {error}") from error
        return [line for line in text.splitlines() if line.strip()]

    def _do_add_note(self, text):
        if len(self._note_lines()) >= self.MAX_NOTES:
            raise OSError("Your notes file is full.")
        self._dir.mkdir(parents=True, exist_ok=True)
        stamp = self._now().strftime("%Y-%m-%d %H:%M")
        with self._notes_file().open("a", encoding="utf-8") as handle:
            handle.write(f"{stamp} | {' '.join(text.split())}\n")
        return "Note saved."

    def _do_read_notes(self):
        notes = [line.split(" | ", 1)[-1] for line in self._note_lines()]
        if not notes:
            return "You have no notes."
        plural = "s" if len(notes) != 1 else ""
        return f"You have {len(notes)} note{plural}. Latest: {'; '.join(notes[-3:])}."

    def _do_clear_notes(self):
        self._dir.mkdir(parents=True, exist_ok=True)
        self._notes_file().write_text("", encoding="utf-8")
        return "Notes cleared."

    def _load_tasks(self):
        damaged = "The task file is damaged, so I left it alone."
        try:
            data = json.loads(self._tasks_file().read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except (OSError, ValueError) as error:
            raise OSError(damaged) from error
        if not isinstance(data, list) or not all(
                isinstance(task, dict) and isinstance(task.get("text"), str) for task in data):
            raise OSError(damaged)
        return data

    def _save_tasks(self, tasks):
        self._dir.mkdir(parents=True, exist_ok=True)
        temporary = self._tasks_file().with_suffix(".tmp")
        temporary.write_text(json.dumps(tasks, indent=2), encoding="utf-8")
        os.replace(temporary, self._tasks_file())

    def _do_add_task(self, text):
        tasks = self._load_tasks()
        if len(tasks) >= self.MAX_TASKS:
            raise OSError("Your task list is full.")
        clean = " ".join(text.split())
        tasks.append({"text": clean, "done": False})
        self._save_tasks(tasks)
        return f"Added to your list: {clean}."

    def _do_list_tasks(self):
        open_tasks = [task["text"] for task in self._load_tasks() if not task.get("done")]
        if not open_tasks:
            return "Your to-do list is empty."
        shown = " ".join(f"{i}. {text}." for i, text in enumerate(open_tasks[:5], 1))
        extra = f" And {len(open_tasks) - 5} more." if len(open_tasks) > 5 else ""
        plural = "s" if len(open_tasks) != 1 else ""
        return f"You have {len(open_tasks)} task{plural}. {shown}{extra}"

    def _do_finish_task(self, number):
        tasks = self._load_tasks()
        open_indexes = [i for i, task in enumerate(tasks) if not task.get("done")]
        if number > len(open_indexes):
            raise OSError(f"There is no task number {number}.")
        task = tasks[open_indexes[number - 1]]
        task["done"] = True
        self._save_tasks(tasks)
        return f"Marked as done: {task['text']}."


def _text(action):
    return lambda m: ("notes", action, {"text": " ".join(m.group("t").split())[:300]})


def _finish(match):
    number = to_int(match.group("n"))
    return None if number is None else ("notes", "finish_task", {"number": number})


RULES = [
    (r"(?:take|make|add|save|write)(?: down)?(?: a| another)? note(?: that|:)? (?P<t>.+)", _text("add_note")),
    (r"(?:read|show|list)(?: me)?(?: my| the)? notes|what(?:'s| is) in my notes|what are my notes",
     lambda m: ("notes", "read_notes", {})),
    (r"(?:clear|delete|erase|wipe)(?: all)?(?: of)?(?: my| the)? notes",
     lambda m: ("notes", "clear_notes", {})),
    (r"(?:add|put) (?P<t>.+?) (?:to|on|onto) (?:my |the )?(?:to[- ]?do|task)(?: list)?", _text("add_task")),
    (r"add (?:a )?task:? (?P<t>.+)", _text("add_task")),
    (r"(?:what(?:'s| is) on|read|show|list)(?: me)?(?: my| the)? (?:to[- ]?do|tasks?)(?: list)?"
     r"|what are my (?:tasks|to[- ]?dos)",
     lambda m: ("notes", "list_tasks", {})),
    (r"(?:finish|complete|mark|check off|tick off) task (?:number )?(?P<n>" + NUM + r")"
     r"(?: as done| as complete| as completed| done| off)?", _finish),
]


def build(core):
    return Feature(skills=[NotesSkill(Path(core.workspace))], rules=RULES)
