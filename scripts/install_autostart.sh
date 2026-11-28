#!/usr/bin/env bash
# Makes TIRIAS start listening when you log in. Undo with scripts/uninstall_autostart.sh
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
case "$ROOT" in *" "*) echo "Move the project to a folder path without spaces first." >&2; exit 1;; esac
[[ -x "$ROOT/.venv/bin/python" ]] || { echo "No .venv found at $ROOT/.venv" >&2; exit 1; }
chmod +x "$ROOT/scripts/start_listener.sh"
DIR="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
mkdir -p "$DIR"
cat > "$DIR/tirias.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=TIRIAS
Comment=TIRIAS wake-word voice assistant
Exec=$ROOT/scripts/start_listener.sh
Path=$ROOT
Terminal=false
X-GNOME-Autostart-enabled=true
DESKTOP
echo "Installed: $DIR/tirias.desktop"
echo "TIRIAS will start listening about 8 seconds after you log in."
echo "Its log: ${XDG_STATE_HOME:-$HOME/.local/state}/tirias/listener.log"
echo "The microphone is on while it runs. Audio is processed in memory and never saved or uploaded."
