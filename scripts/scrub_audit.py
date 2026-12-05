#!/usr/bin/env python3
"""Hides the details of private actions in the old gateway log. Makes a backup first."""
import json
import shutil
from pathlib import Path

PRIVATE = {
    ("notes", "add_note"), ("notes", "add_task"), ("keyboard_shortcuts", "type_text"),
    ("timers", "start_timer"), ("web_shortcuts", "search_site"), ("web_shortcuts", "directions"),
    ("web_shortcuts", "weather"), ("web_search", "search_web"), ("memory", "remember_fact"),
    ("memory", "recall_fact"), ("memory", "forget_fact"),
}
path = Path.home() / ".local" / "state" / "tirias" / "gateway-audit.log"
if not path.exists():
    raise SystemExit("No gateway log found.")
hidden, out = 0, []
for line in path.read_text(encoding="utf-8").splitlines():
    try:
        data = json.loads(line)
    except ValueError:
        out.append(line)
        continue
    if isinstance(data, dict) and (data.get("skill"), data.get("action")) in PRIVATE:
        if data.get("arguments") != "<hidden>":
            data["arguments"] = "<hidden>"
            hidden += 1
        if str(data.get("reason", "")).startswith("invalid arguments"):
            data["reason"] = "<hidden>"
    out.append(json.dumps(data))
if hidden:
    backup = path.with_name(path.name + ".bak")
    shutil.copy2(path, backup)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"Hid the details of {hidden} entries. Backup (still has the details): {backup}")
    print("After checking the log looks right, delete the backup: rm", backup)
else:
    print("Nothing to hide.")
