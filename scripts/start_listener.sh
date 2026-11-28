#!/usr/bin/env bash
# Starts the TIRIAS wake-word listener with a log file. Used by the autostart entry.
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/tirias"
LOG="$LOG_DIR/listener.log"
mkdir -p "$LOG_DIR"
if [[ -f "$LOG" && $(stat -c %s "$LOG") -gt 5242880 ]]; then
    mv -f "$LOG" "$LOG.old"
fi
cd "$ROOT"
sleep "${TIRIAS_START_DELAY:-8}"
if pgrep -f "wake_listener.py" >/dev/null; then
    echo "$(date '+%F %T') listener already running; not starting another" >> "$LOG"
    exit 0
fi
exec ./.venv/bin/python wake_listener.py --stt whisper "$@" >> "$LOG" 2>&1
