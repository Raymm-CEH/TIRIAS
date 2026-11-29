#!/usr/bin/env bash
# TIRIAS health check. Read only: it changes nothing.
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
ok()   { printf '  [ok]   %s\n' "$1"; }
warn() { printf '  [FIX]  %s\n' "$1"; }
echo "TIRIAS health check ($(pwd))"
echo; echo "Tools"
for t in python3 git ollama wmctrl xdotool scrot playerctl brightnessctl wpctl paplay aplay notify-send; do
    if command -v "$t" >/dev/null 2>&1; then ok "$t"; else warn "$t not found"; fi
done
echo; echo "Python environment"
PY=./.venv/bin/python
if [[ -x $PY ]]; then ok ".venv present"; else warn ".venv missing"; PY=python3; fi
for m in ollama openai psutil jsonschema faster_whisper sounddevice openwakeword piper; do
    if "$PY" -c "import $m" >/dev/null 2>&1; then ok "python module $m"; else warn "python module $m missing"; fi
done
echo; echo "Models"
[[ -d models/vosk-model-small-en-us-0.15/am ]] && ok "Vosk model is in this project" || warn "Vosk model not in models/ (copy it from the v0.5 folder)"
[[ -f models/piper/en_US-amy-medium.onnx ]] && ok "Piper voice amy" || warn "Piper voice amy missing (python voice_demo.py amy)"
if command -v ollama >/dev/null 2>&1; then
    if ollama list 2>/dev/null | grep -q "qwen2.5"; then ok "an Ollama qwen2.5 model is installed"; else warn "no qwen2.5 model (ollama pull qwen2.5:1.5b)"; fi
fi
echo; echo "Memory"; free -h | sed -n '1,2p'
echo; echo "Git"
echo "  branch: $(git branch --show-current 2>/dev/null)"
changes=$(git status --short 2>/dev/null | wc -l)
if [[ "$changes" -eq 0 ]]; then ok "working tree clean"; else warn "$changes uncommitted change(s): run git status --short"; fi
echo; echo "Tests"; "$PY" -m pytest -q 2>&1 | tail -3
echo; echo "Autostart"
[[ -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/tirias.desktop" ]] && ok "autostart installed" || warn "autostart not installed (bash scripts/install_autostart.sh)"
pgrep -f "wake_listener.py|listen_loop.py" >/dev/null && ok "listener is running" || echo "  [--]   listener not running"
