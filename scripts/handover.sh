#!/usr/bin/env bash
# Prints a project summary to paste into a new chat. Read only.
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
PY=./.venv/bin/python; [[ -x $PY ]] || PY=python3
echo "=== TIRIAS handover ($(date '+%Y-%m-%d %H:%M')) ==="
echo "Project: personal Jarvis-style assistant. The local core owns permissions; the AI only proposes. Kali Linux, Python."
echo "Branch: $(git branch --show-current)  |  last commit: $(git log -1 --format='%h %s')"
echo "Uncommitted files: $(git status --short | wc -l)"
echo; echo "Recent commits:"; git log -8 --format='  %h %s'
echo; echo "Skill and phrase files:"; ls tirias/skill_system/*_skill*.py tirias/skill_system/*phrases.py 2>/dev/null | sed 's|^|  |'
echo; echo "Tests: $("$PY" -m pytest -q 2>&1 | tail -1)"
echo; echo "Wired into main.py (number of lines mentioning each):"
for k in parse_system_request parse_info_request parse_window_request parse_switch_request parse_search_request intent_router; do
    printf '  %-24s %s\n' "$k" "$(grep -c "$k" main.py)"
done
echo; echo "Autostart: $([[ -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/tirias.desktop" ]] && echo installed || echo not installed)"
echo; echo "Progress notes (docs/PROGRESS.md):"; sed -n '1,60p' docs/PROGRESS.md 2>/dev/null
