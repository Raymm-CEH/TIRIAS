# TIRIAS

A private, local-first voice assistant for Linux, in the spirit of Jarvis. You say a wake word, speak naturally, and it opens apps, controls the volume and brightness, sets timers, takes notes, answers questions and talks back in a butler's voice. Speech recognition, the language model and the voice all run on your own computer. Nothing is sent to the cloud unless you choose to add a cloud provider yourself.

> **Core rule: the AI only proposes; my own code decides.**
> The language model never runs anything. It suggests one action from a fixed menu, and a permission gateway written in plain code checks it before anything happens.

**Status:** early, actively developed, single developer. It works well on the machine it was built on (Kali Linux, X11). Other systems are untested. See [Limitations](#limitations).

## What it can do

| Area | Examples |
|---|---|
| Apps and web | "open my browser and search for spotify", "open terminal", "open my files" |
| System | volume up/down/set, mute, brightness, play/pause/next, Bluetooth, power actions (with confirmation) |
| Time | timers, reminders, routines |
| Notes and memory | "remember my editor is vim", "what do you remember about my editor", "forget it" (secrets are refused) |
| Files | find recent downloads and files, open folders (inside your home folder only) |
| Questions | answered by a local model through Ollama |
| Briefing and activity | a short spoken summary, and what you did recently |
| Presence ("alive") | greets by time of day, welcomes you back after a long absence, answers phrases like "I'm home" and "good night", and gives the model the time and your mood as context |
| Self-knowledge | `scripts/scan.py` checks what this computer can actually do |

Some of the newer features have had less real-world testing than the core. The automated tests cover them, but they have not all been proven on a live microphone.

## How it works

```
 microphone
     |
 wake word (openWakeWord, "hey jarvis")
     |
 speech to text (faster-whisper, local)
     |
 command router
     |-- phrase rules  ->  skill gateway  ->  skill  ->  action
     |-- local model (Ollama) proposes ONE action as JSON -> validated -> gateway
     |-- questions     ->  local model chat
     |
 spoken reply (Piper voice, eSpeak fallback)  +  desktop popup
```

Every action goes through the **skill gateway**, which checks, in order:

1. the skill is enabled
2. the action is declared by that skill
3. the permission it needs is declared and granted
4. the arguments match a strict JSON schema
5. sensitive actions get a spoken yes or cancel (30 second expiry)
6. the action runs, and an audit entry is written

## Safety model

- No `shell=True`. Commands are fixed argument lists.
- The assistant never types keystrokes into terminals.
- File access is limited to your home folder.
- Private text (notes, memory) is shown as `<hidden>` in logs.
- Audio is processed in memory and never saved.
- Passwords, tokens and recovery codes are refused by the memory feature.
- A cloud model is used only if you configure one, and memory is added to chat only when every provider is local.

## Requirements

- Linux with an X11 session (Wayland is untested)
- Python 3.12 or newer
- About 8 GB of RAM (it runs on less, but slowly)
- A microphone and speakers
- [Ollama](https://ollama.com) for the local language model

## Install

```bash
# system packages (Debian, Ubuntu, Kali)
sudo apt install python3-venv python3-tk espeak-ng libportaudio2 pulseaudio-utils libnotify-bin

# project
git clone https://github.com/Raymm-CEH/TIRIAS.git
cd TIRIAS
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-lock.txt

# local model
ollama pull qwen2.5:1.5b

# butler voice (about 64 MB)
python -m piper.download_voices --data-dir models/piper en_GB-northern_english_male-medium
```

The first run also downloads the speech recognition model. The install steps above were written from the working setup and have not yet been tested on a clean machine.

## Run

```bash
source .venv/bin/activate
python main.py                          # type commands in the terminal
python wake_listener.py --stt whisper   # voice: say "hey jarvis", wait for the popup, then speak
bash scripts/start_listener.sh          # always-on, restarts itself if it crashes
bash scripts/stop_listener.sh
```

To start it at login, run `bash scripts/install_autostart.sh`. To remove that, run `bash scripts/uninstall_autostart.sh`.

## Helper scripts

| Script | Purpose |
|---|---|
| `scripts/doctor.sh` | checks that the pieces are in place |
| `scripts/selftest.py` | quick check of what works |
| `scripts/scan.py` | scans what this computer can do (no personal details saved) |
| `scripts/bench.py` | measures speed of speech, recognition and the model |
| `scripts/mic_level.py` | shows microphone level |
| `scripts/butler_voices.py`, `scripts/voice_lab.py` | try different voices and speeds |
| `scripts/router_eval.py` | tests how well the model picks actions |
| `scripts/scrub_audit.py` | cleans old audit entries |

## Configuration

Files live in `~/.config/tirias/`:

| File | What it does |
|---|---|
| `voice.json` | voice name, speed and style |
| `personality.md` | the chat personality (up to 8000 characters) |
| `listener.args` | options for the always-on listener, for example `--cue beep` |
| `routines.json` | your saved routines |

State lives in `~/.local/state/tirias/` (audit log, memory database, `last_seen.json`, which holds only a timestamp).

## Add a feature

Each file in `tirias/features/` defines `build(core)` and returns a `Feature` with its skills and phrase rules. A rule is a regular expression plus a function that turns the match into `(skill, action, arguments)`. The gateway validates and runs it. A skill declares its actions, the permission each needs, and a schema for the arguments. Look at an existing file such as `tirias/features/timers.py` and copy its shape.

## Tests

```bash
source .venv/bin/activate
python -m pytest -q
```

About 1,150 tests pass. Two tests currently fail and are known: one phrase in the file finder ("what are my latest downloads") and one router test.

## Project layout

```
main.py                 core and command router
wake_listener.py        always-listening voice loop
tirias/
  skill_system/         gateway, skill interface and manager, built-in skills
  features/             one file per feature
  providers/            Ollama, cloud fallback
  alive.py              greetings, mood, welcome phrases
  conversation.py       chat with the model
  intent.py             model proposes one action
  memory.py             local sqlite memory
  probe.py              system scan
scripts/                helper scripts
tests/
```

## Limitations

- Tested mainly on one Linux machine with X11.
- The wake word "hey jarvis" is a stock model, so it can miss or trigger by mistake.
- A small local model gives short, sometimes wrong answers. It can invent facts, so do not rely on it for anything that matters.
- Speed on 8 GB of RAM is modest, and the first reply after idle can take several seconds while the model loads.
- Speech recognition can mishear and occasionally invents words from silence.
- Speaker recognition, the camera and extra wake phrases are planned and do not exist yet.

## Roadmap

- Recognise your voice and greet you personally
- Camera presence and face recognition, off by default and permission-gated
- A per-computer permission scan and setup, so each machine only gets what it supports and you approve
- A custom "Tirias" wake word
- A portable USB version

## Licence and third-party notes

No licence has been chosen yet, so all rights are reserved until one is added. Before sharing or selling anything, check these:

- **openWakeWord** pretrained models are non-commercial (CC BY-NC-SA 4.0).
- **Piper** is GPL-3.0, and each voice has its own licence.
- **Open-Meteo** weather needs a paid plan for commercial use.
- **Exchange-rate data** from the free endpoint requires attribution.
- **Ollama models** have their own licences.

## Privacy

Everything runs locally by default. Audio is never saved. Memory is stored only on your computer and only when you ask. Nothing is sent anywhere unless you set up a cloud provider yourself.
EOF
echo "== personal words (should print nothing) =="; grep -inE "mombasa|kenya|raymond|dad|kali" README.md
echo "== files the README names that do NOT exist =="; for f in requirements-lock.txt main.py wake_listener.py tirias/alive.py tirias/probe.py tirias/memory.py tirias/intent.py tirias/conversation.py tirias/features/timers.py scripts/start_listener.sh scripts/stop_listener.sh scripts/install_autostart.sh scripts/uninstall_autostart.sh scripts/doctor.sh scripts/selftest.py scripts/scan.py scripts/bench.py scripts/mic_level.py scripts/butler_voices.py scripts/voice_lab.py scripts/router_eval.py scripts/scrub_audit.py; do [[ -e $f ]] || echo "MISSING: $f"; done
