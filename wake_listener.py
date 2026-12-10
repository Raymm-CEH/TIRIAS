#!/usr/bin/env python3
"""TIRIAS wake-word voice loop: wake word -> listen -> command router -> spoken reply.

Run from the project folder with the .venv active:
    python wake_listener.py --dry-run     # hear and print only, execute nothing
    python wake_listener.py               # full loop
    python wake_listener.py --model path/to/tirias.onnx   # custom wake word later

Audio stays in memory. The wake-word microphone stream is closed while Tirias listens
for a command and while it speaks, so it can never trigger on its own voice.
"""
import argparse
import atexit
import os
import shutil
import subprocess
import sys
import tempfile
import time
import wave

import numpy as np
import openwakeword
import sounddevice as sd
from openwakeword.model import Model

from main import (CANCEL_ALIASES, CONFIRM_ALIASES, TIRIASCore, VoiceInputError,
                  dispatch_voice_transcript, normalize)
from tirias.conversation import ConversationEngine
from tirias.intent import make_intent_router
from tirias.providers.fallback import FallbackProvider
from tirias.providers.ollama_provider import OllamaProvider
from tirias.providers.openai_provider import OpenAIProvider

FRAME = 1280  # 80 ms at 16 kHz
DEBUG = os.environ.get("TIRIAS_DEBUG") == "1"
DEFAULT_MODEL = os.path.join(
    os.path.dirname(openwakeword.__file__), "resources", "models", "hey_jarvis_v0.1.onnx"
)


def load_model(path):
    try:
        return Model(wakeword_model_paths=[path])
    except TypeError:
        return Model(wakeword_model_paths=[path], inference_framework="onnx")


def build_core():
    conversation = ConversationEngine(
        provider=FallbackProvider([OllamaProvider(), OpenAIProvider()])
    )
    return TIRIASCore(conversation=conversation, intent_router=make_intent_router())


def open_stream(device):
    for rate in (16000, 48000):
        factor = rate // 16000
        try:
            stream = sd.InputStream(
                samplerate=rate, channels=1, dtype="int16",
                blocksize=FRAME * factor, device=device,
            )
            stream.start()
            return stream, factor
        except Exception as err:
            last_error = err
    raise SystemExit(f"Could not open the microphone: {last_error}")


def wait_for_wake(stream, factor, model, threshold, consecutive):
    """Block until the score stays at or above the threshold for N frames in a row."""
    streak = 0
    while True:
        data, _ = stream.read(FRAME * factor)
        audio = data[:, 0]
        if factor > 1:
            audio = audio.reshape(-1, factor).astype(np.float32).mean(axis=1).astype(np.int16)
        score = max(model.predict(audio).values())
        streak = streak + 1 if score >= threshold else 0
        if DEBUG and score >= 0.2:
            print(f"  score {score:.2f} streak {streak}", flush=True)
        if streak >= consecutive:
            return score


def make_cue_file(tones):
    """Write a short chime (list of (Hz, seconds)) to a temp WAV file; return its path."""
    rate = 16000
    parts = []
    for freq, seconds in tones:
        t = np.linspace(0, seconds, int(rate * seconds), endpoint=False)
        parts.append(np.sin(2 * np.pi * freq * t) * np.hanning(t.size) * 0.4)
    pcm = (np.concatenate(parts) * 32767).astype(np.int16)
    handle = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    handle.close()
    with wave.open(handle.name, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(pcm.tobytes())
    atexit.register(lambda path=handle.name: os.path.exists(path) and os.remove(path))
    return handle.name


def play_cue(path):
    player = shutil.which("paplay") or shutil.which("pw-play") or shutil.which("aplay")
    if not path or not player:
        return
    command = [player] + (["-q"] if os.path.basename(player) == "aplay" else []) + [path]
    try:
        subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        pass


_NOTIFY_ID = None


def notify(message, timeout=8000):
    """Show a popup. Each new one replaces the last, so they never pile up."""
    global _NOTIFY_ID
    exe = shutil.which("notify-send")
    if not exe:
        return
    text = " ".join(str(message).split())[:250]
    try:
        command = [exe, "-a", "TIRIAS", "-t", str(timeout), "-p"]
        if _NOTIFY_ID:
            command += ["-r", _NOTIFY_ID]
        done = subprocess.run(command + ["TIRIAS", text], capture_output=True, text=True, timeout=3)
        if done.returncode == 0 and done.stdout.strip().isdigit():
            _NOTIFY_ID = done.stdout.strip()
            return
        subprocess.run([exe, "-a", "TIRIAS", "-t", str(timeout), "TIRIAS", text],
                       capture_output=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        pass


from datetime import datetime as _dt
from tirias import alive
from tirias import camera as _camera


def greeting_text(hour):
    """A butler's greeting that fits the time of day."""
    part = "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"
    return f"Good {part}, sir. TIRIAS is at your service."


def run(args):
    core = build_core()
    core.start_background_tasks()
    import threading
    from tirias.intent import warm_up
    threading.Thread(target=warm_up, daemon=True).start()
    listen_cue = make_cue_file([(660, 0.09), (880, 0.09)]) if args.cue == "beep" else None
    giveup_cue = make_cue_file([(440, 0.12), (330, 0.14)]) if args.cue == "beep" else None
    if args.stt == "whisper":
        from tirias.voice_whisper import WhisperVoiceInput
        core.voice_input = WhisperVoiceInput(model_name=args.whisper_model, device=args.device)
    if args.tts == "piper":
        from tirias.voice_engine import make_speech
        speech = make_speech()
        print(f"Speech: {getattr(speech, 'voice', None) or 'Piper voice'}." if speech.piper_ready
              else "Speech: Piper voice not found; using eSpeak NG.")
        core.speech = speech
    # Popups: what she heard, and what she did.
    _listen_once = core.voice_input.listen_once

    def _listen_with_popup():
        heard = _listen_once()
        if heard:
            notify(f'Heard: "{heard}"', 5000)
        return heard

    core.voice_input.listen_once = _listen_with_popup
    _speak = core.speak_response

    def _speak_with_popup(response):
        notify(response, 6000)
        return _speak(response)

    core.speak_response = _speak_with_popup
    notify("TIRIAS is on. Say 'hey jarvis' and wait for the popup.", 10000)
    print(core.voice_input.status())
    model = load_model(args.model)
    mode = "DRY RUN (nothing is executed)" if args.dry_run else "live"
    print(f"Wake listener ready [{mode}]. Say the wake word. Ctrl+C to stop.")
    def _on_camera_event(event):
        words = _camera.describe(event)
        if words:
            notify(words, 8000)
    _watcher = _camera.start_from_config(_on_camera_event)
    if _watcher:
        notify("Camera presence is ON (your webcam light is on). Frames are never saved.", 8000)
    if args.greeting == "butler" and not args.dry_run:
        core.speak_response(greeting_text(time.localtime().tm_hour))
        alive.mark_seen(_dt.now())

    while True:
        stream, factor = open_stream(args.device)
        try:
            score = wait_for_wake(stream, factor, model, args.threshold, args.frames)
        finally:
            stream.stop()
            stream.close()

        _now = _dt.now()
        _gap = alive.minutes_since_seen(_now)
        print(f"\nWake word heard (score {score:.2f}). Listening for your command...")
        if _gap is not None and _gap >= 180:
            core.speak_response(alive.greeting(_now, _gap))  # welcome back after a long absence
        notify("Listening... say your command now", 9000)
        play_cue(listen_cue)  # blocking and short, so it is over before capture starts
        try:
            transcript = core.voice_input.listen_once()
        except VoiceInputError as exc:
            print(exc)
            transcript = ""
            time.sleep(2)

        if not transcript:
            print("(no command heard)")
            notify("Didn't catch a command.")
            play_cue(giveup_cue)
        else:
            print(f'You said: "{transcript}"')
            if not args.dry_run:
                special = alive.special_reply(transcript) if len(transcript.split()) <= 7 else None
                if special:
                    keep, text = True, special
                else:
                    keep, text = dispatch_voice_transcript(core, transcript)
                print(f"TIRIAS > {text}")
                core.speak_response(text)  # blocking; the mic is closed meanwhile
                if not keep:
                    return
                if core.pending:
                    # She just asked a yes/no question: listen once for the answer, no wake word.
                    notify("Say yes or cancel.")
                    play_cue(listen_cue)
                    try:
                        follow_up_transcript = core.voice_input.listen_once()
                    except VoiceInputError as exc:
                        print(exc)
                        follow_up_transcript = ""
                    answer = normalize(follow_up_transcript or "")
                    if answer.startswith("please "):
                        answer = answer[7:]
                    print(f'You said: "{follow_up_transcript}"')
                    if answer in CONFIRM_ALIASES or answer in CANCEL_ALIASES:
                        keep, text = dispatch_voice_transcript(core, follow_up_transcript)
                    else:
                        core.pending = None
                        core.audit("cancelled_pending_action")
                        play_cue(giveup_cue)
                        keep = True
                        text = ("I didn't hear a yes, so I cancelled it."
                                if answer else "I didn't hear an answer, so I cancelled it.")
                    print(f"TIRIAS > {text}")
                    core.speak_response(text)
                    if not keep:
                        return

        # ongoing chat: keep talking without the wake word while it is a conversation
        _turns = 0
        while (not args.dry_run and transcript and not core.pending and _turns < 6
               and alive.is_chat(transcript, text)):
            _turns += 1
            notify("Go on, sir...", 4000)
            play_cue(listen_cue)
            try:
                nxt = core.voice_input.listen_once()
            except VoiceInputError as exc:
                print(exc)
                nxt = ""
            if not nxt:
                break
            print(f'You said: "{nxt}"')
            special = alive.special_reply(nxt) if len(nxt.split()) <= 7 else None
            if special:
                keep, text = True, special
            else:
                keep, text = dispatch_voice_transcript(core, nxt)
            print(f"TIRIAS > {text}")
            core.speak_response(text)
            if not keep:
                return
            transcript = nxt
        alive.mark_seen(_dt.now())
        model = load_model(args.model)  # fresh detector state after every wake
        time.sleep(args.cooldown)


def main():
    parser = argparse.ArgumentParser(description="TIRIAS wake-word voice loop")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="wake word .onnx file")
    parser.add_argument("--device", default=None, help="input device number")
    parser.add_argument("--threshold", type=float, default=0.6)
    parser.add_argument("--frames", type=int, default=2, help="consecutive frames needed")
    parser.add_argument("--cooldown", type=float, default=2.0, help="seconds to ignore after a wake")
    parser.add_argument("--tts", choices=["piper", "espeak"], default="piper",
                        help="voice for spoken replies")
    parser.add_argument("--stt", choices=["vosk", "whisper"], default="vosk",
                        help="speech recognizer for the command after the wake word")
    parser.add_argument("--whisper-model", default="base.en", help="tiny.en, base.en or small.en")
    parser.add_argument("--cue", choices=["beep", "none"], default="none",
                        help="chime when the wake word is heard")
    parser.add_argument("--greeting", choices=["butler", "none"], default="butler",
                        help="spoken greeting when TIRIAS starts")
    parser.add_argument("--dry-run", action="store_true", help="print what was heard; run nothing")
    args = parser.parse_args()
    if args.device is not None:
        args.device = int(args.device)
    try:
        run(args)
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
