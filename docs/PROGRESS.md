# TIRIAS progress notes (keep this short and current)

## Rules of the project
- The AI only proposes. The local core and the skill gateway decide and act.
- Every action passes: skill enabled, action declared, permission granted, arguments valid,
  confirmation if sensitive, then it runs and is written to the audit log.
- No arbitrary shell text is ever executed.

## Working
- Local AI via Ollama (qwen2.5:1.5b), OpenAI only as an optional fallback.
- Launchers, web search, volume, brightness, media, window close (with confirmation), window switch.
- Battery, memory, disk, CPU and screenshots.
- Wake word "hey jarvis" (openWakeWord), Whisper for commands, chime + popup, yes/cancel follow-up.
- Natural-language intent router (the model proposes a menu action; the gateway decides).

## Decisions
- Wake word stays "hey jarvis" for now (Colab training broke on Python 3.13).
- Piper voice chosen: en_US-amy-medium. Voice quality work is parked.

## Next ideas
- Confirm and tune intent accuracy; try qwen2.5:3b if RAM allows.
- Memory commands ("remember that ..."), a control-center page for the audit log.
- Custom "Tirias" wake word when a training route works.
- Later: portable USB environment.
