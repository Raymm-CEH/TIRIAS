#!/usr/bin/env bash
# Stops the TIRIAS listener until the next login (or until you start it again).
pkill -f start_listener.sh 2>/dev/null
pkill -f wake_listener.py 2>/dev/null
pkill -f listen_loop.py 2>/dev/null
echo "TIRIAS listener stopped."
