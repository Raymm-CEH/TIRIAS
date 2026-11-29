#!/usr/bin/env bash
# Keeps the TIRIAS wake-word listener running. Started automatically when you log in.
set -u
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/tirias"
LOG="$STATE/listener.log"
mkdir -p "$STATE"
exec 9>"$STATE/listener.lock"
flock -n 9 || exit 0                       # another copy is already running
if [[ -f "$LOG" && $(stat -c %s "$LOG") -gt 5242880 ]]; then mv -f "$LOG" "$LOG.old"; fi
cd "$ROOT" || exit 1
sleep "${TIRIAS_START_DELAY:-8}"           # let the desktop and sound system finish starting
fails=0
while true; do
    started=$(date +%s)
    ./.venv/bin/python "${TIRIAS_LISTENER:-listen_loop.py}" --stt whisper "$@" >> "$LOG" 2>&1
    code=$?
    [[ $code -eq 0 ]] && exit 0            # a clean exit means you said goodbye
    ran=$(( $(date +%s) - started ))
    if [[ $ran -gt 60 ]]; then fails=0; else fails=$((fails + 1)); fi
    if [[ $fails -ge 5 ]]; then
        echo "$(date '+%F %T') five quick crashes in a row; giving up" >> "$LOG"
        exit 1
    fi
    echo "$(date '+%F %T') listener exited with code $code; restarting in 5 seconds" >> "$LOG"
    sleep 5
done
