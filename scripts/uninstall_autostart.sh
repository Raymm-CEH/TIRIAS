#!/usr/bin/env bash
rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/tirias.desktop"
rm -f "${XDG_DATA_HOME:-$HOME/.local/share}/applications/tirias-listener.desktop"
pkill -f start_listener.sh 2>/dev/null
pkill -f wake_listener.py 2>/dev/null
pkill -f listen_loop.py 2>/dev/null
echo "Autostart removed and the listener stopped."
