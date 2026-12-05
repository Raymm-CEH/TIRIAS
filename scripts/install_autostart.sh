#!/usr/bin/env bash
# Starts TIRIAS listening at every login. Undo with scripts/uninstall_autostart.sh
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
case "$ROOT" in *" "*) echo "Move the project to a folder path without spaces first." >&2; exit 1;; esac
[[ -x "$ROOT/.venv/bin/python" ]] || { echo "No .venv found at $ROOT/.venv" >&2; exit 1; }
command -v flock >/dev/null || { echo "flock is missing (package util-linux)." >&2; exit 1; }
chmod +x "$ROOT"/scripts/*.sh
AUTO="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$AUTO" "$APPS"
cat > "$AUTO/tirias.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=TIRIAS
Comment=TIRIAS wake-word voice assistant
Exec=$ROOT/scripts/start_listener.sh
Path=$ROOT
Terminal=false
X-GNOME-Autostart-enabled=true
DESKTOP
cat > "$APPS/tirias-listener.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=TIRIAS Voice Assistant
Comment=Start or restart the TIRIAS wake-word listener
Exec=$ROOT/scripts/start_listener.sh
Path=$ROOT
Terminal=false
Categories=Utility;
DESKTOP
echo "Installed. TIRIAS will start listening about 8 seconds after you log in."
echo "You can also start it from the applications menu: TIRIAS Voice Assistant."
echo "Log: ${XDG_STATE_HOME:-$HOME/.local/state}/tirias/listener.log"
echo "The microphone is on while it runs. Audio is processed in memory, never saved or uploaded."
