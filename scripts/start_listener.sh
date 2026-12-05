#!/usr/bin/env bash
# Keeps the TIRIAS voice listener running. Started automatically when you log in.
set -u
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/tirias"
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/tirias"
LOG="$STATE/listener.log"
mkdir -p "$STATE" "$CONFIG"
exec 9>"$STATE/listener.lock"
flock -n 9 || exit 0                       # another copy is already running
if [[ -f "$LOG" && $(stat -c %s "$LOG") -gt 5242880 ]]; then mv -f "$LOG" "$LOG.old"; fi
cd "$ROOT" || exit 1

# Options you want every time go in ~/.config/tirias/listener.args, e.g.:  --sensitivity high --follow-up 6
OPTIONS=()
if [[ -f "$CONFIG/listener.args" ]]; then
    read -r -a OPTIONS < "$CONFIG/listener.args" || true
fi

sleep "${TIRIAS_START_DELAY:-5}"
# Wait up to 60 seconds for the sound system, so the chime and her voice work right after login.
for _ in $(seq 30); do
    systemctl --user is-active --quiet pipewire-pulse && break
    sleep 2
done

fails=0
while true; do
    started=$(date +%s)
    ./.venv/bin/python "${TIRIAS_LISTENER:-wake_listener.py}" --stt whisper "${OPTIONS[@]}" "$@" >> "$LOG" 2>&1
    code=$?
    if [[ $code -eq 0 ]]; then
        echo "$(date '+%F %T') listener stopped cleanly; starting again in 3 seconds" >> "$LOG"
        sleep 3
        continue
    fi
    ran=$(( $(date +%s) - started ))
    if [[ $ran -gt 60 ]]; then fails=0; else fails=$((fails + 1)); fi
    if [[ $fails -ge 5 ]]; then
        echo "$(date '+%F %T') five quick crashes in a row; giving up" >> "$LOG"
        exit 1
    fi
    echo "$(date '+%F %T') listener exited with code $code; restarting in 5 seconds" >> "$LOG"
    sleep 5
done
