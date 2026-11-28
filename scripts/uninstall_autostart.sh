#!/usr/bin/env bash
# Turns auto-start off and stops any running listener.
rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/tirias.desktop"
pkill -f wake_listener.py 2>/dev/null || true
echo "Autostart removed and the listener stopped."
