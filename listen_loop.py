#!/usr/bin/env python3
"""TIRIAS always-listening voice loop (v2): one open microphone, adaptive and precise.

    python listen_loop.py --dry-run         hear and print only; nothing is executed
    python listen_loop.py                   the full loop
    python listen_loop.py --sensitivity high --cue none --follow-up 6 --trace

Audio stays in memory. Nothing is saved or uploaded. --trace saves what she HEARD (text and
confidence, never audio) to ~/.local/state/tirias/listen-trace.jsonl so we can tune her.
"""
import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

from main import CANCEL_ALIASES, CONFIRM_ALIASES, dispatch_voice_transcript
from tirias.listening import FRAME, Listener, settings_for, transcript_from_segments
from wake_listener import DEFAULT_MODEL, build_core, make_cue_file, notify, play_cue

PROMPT = ("Commands for a computer assistant: open settings, open the terminal, volume up, "
          "turn the brightness down, take a screenshot, set a timer for five minutes, "
          "take a note, switch to Firefox, lock the screen, yes, cancel.")


class MicStream:
    """One microphone stream that stays open. Reads 80 ms frames of 16 kHz audio."""

    def __init__(self, device=None):
        import sounddevice as sd

        last = None
        for rate in (16000, 48000):
            factor = rate // 16000
            try:
                stream = sd.InputStream(samplerate=rate, channels=1, dtype="int16",
                                        blocksize=FRAME * factor, device=device)
                stream.start()
                self._stream, self._factor = stream, factor
                return
            except Exception as error:
                last = error
        raise SystemExit(f"Could not open the microphone: {last}")

    def read_frame(self):
        data, _overflowed = self._stream.read(FRAME * self._factor)
        audio = data[:, 0]
        if self._factor > 1:
            from scipy.signal import resample_poly
            audio = np.clip(resample_poly(audio.astype(np.float32), 1, self._factor),
                            -32768, 32767).astype(np.int16)
        return audio

    def flush(self):
        """Throw away audio that piled up while she was busy (or speaking)."""
        try:
            waiting = self._stream.read_available
            if waiting:
                self._stream.read(waiting)
        except Exception:
            pass

    def close(self):
        try:
            self._stream.stop()
            self._stream.close()
        except Exception:
            pass


class WakeDetector:
    def __init__(self, model_path, vad=0.0):
        self.path, self.vad = model_path, vad
        self._build()

    def _build(self):
        from openwakeword.model import Model

        attempts = ([{"vad_threshold": self.vad}] if self.vad > 0 else []) + [{}, {"inference_framework": "onnx"}]
        last = None
        for extra in attempts:
            try:
                self._model = Model(wakeword_model_paths=[self.path], **extra)
                if self.vad > 0 and "vad_threshold" not in extra:
                    print("Voice-activity filter unavailable; continuing without it.")
                return
            except Exception as error:
                last = error
        raise SystemExit(f"Could not load the wake word model: {last}")

    def score(self, frame):
        scores = self._model.predict(frame)
        return max(scores.values()) if scores else 0.0

    def reset(self):
        """Clear the model's memory of the last phrase so it cannot trigger on its own echo."""
        try:
            silence = np.zeros(FRAME, dtype=np.int16)
            for _ in range(25):
                self._model.predict(silence)
        except Exception:
            self._build()


class WhisperTranscriber:
    def __init__(self, model_name="base.en", beam_size=3):
        from faster_whisper import WhisperModel

        self.beam_size = beam_size
        self._model = WhisperModel(model_name, device="cpu", compute_type="int8")

    def transcribe(self, audio):
        samples = audio.astype(np.float32) / 32768.0
        segments, _info = self._model.transcribe(
            samples, language="en", vad_filter=True, beam_size=self.beam_size,
            temperature=0.0, condition_on_previous_text=False, initial_prompt=PROMPT,
        )
        return transcript_from_segments(segments, len(audio) / 16000)


class Cues:
    """The chime and the on-screen note. With sound off you still get the popup."""

    def __init__(self, sound=True):
        self.plays_sound = sound
        self._listen = make_cue_file([(660, 0.09), (880, 0.09)]) if sound else None
        self._giveup = make_cue_file([(440, 0.12), (330, 0.14)]) if sound else None
        self._ready = make_cue_file([(523, 0.09), (659, 0.09), (784, 0.16)]) if sound else None

    def ready(self):
        notify("TIRIAS is listening. Say 'hey jarvis'.")
        play_cue(self._ready)

    def wake(self):
        notify("Listening...")
        play_cue(self._listen)

    def prompt(self):
        notify("Say yes or cancel.")
        play_cue(self._listen)

    def giveup(self):
        notify("Didn't catch that.")
        play_cue(self._giveup)


def make_trace():
    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    path = base / "tirias" / "listen-trace.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)

    def write(event):
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event) + "\n")

    return write, path


def main():
    parser = argparse.ArgumentParser(description="TIRIAS always-listening voice loop")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="wake word .onnx file")
    parser.add_argument("--device", default=None, help="input device number")
    parser.add_argument("--sensitivity", choices=["high", "normal", "low"], default="normal")
    parser.add_argument("--threshold", type=float, default=None, help="wake score needed (overrides sensitivity)")
    parser.add_argument("--frames", type=int, default=None, help="frames in a row needed (overrides sensitivity)")
    parser.add_argument("--vad", type=float, default=0.4, help="voice filter for the wake word; 0 turns it off")
    parser.add_argument("--stt", choices=["whisper"], default="whisper", help="speech recognizer")
    parser.add_argument("--whisper-model", default="base.en", help="tiny.en, base.en or small.en")
    parser.add_argument("--beam", type=int, default=3, help="Whisper search width (higher is slower and more exact)")
    parser.add_argument("--cue", choices=["beep", "none"], default="beep", help="chime when the wake word is heard")
    parser.add_argument("--tts", choices=["piper", "espeak"], default="piper", help="voice for spoken replies")
    parser.add_argument("--silence", type=int, default=None, help="milliseconds of quiet that end a command")
    parser.add_argument("--follow-up", type=float, default=None, help="seconds to keep listening without the wake word")
    parser.add_argument("--min-level", type=float, default=None, help="lowest mic level counted as speech")
    parser.add_argument("--dry-run", action="store_true", help="print what was heard; run nothing")
    parser.add_argument("--trace", action="store_true", help="save what she heard (text only) for tuning")
    args = parser.parse_args()

    settings = settings_for(
        args.sensitivity, threshold=args.threshold, frames=args.frames, silence_ms=args.silence,
        follow_up=args.follow_up, min_level=args.min_level, dry_run=args.dry_run or None,
    )
    core = build_core()
    if args.tts == "piper":
        from tirias.speech_piper import PiperSpeechOutput

        speech = PiperSpeechOutput()
        print("Speech: Piper voice." if speech.piper_ready else "Speech: Piper voice not found; using eSpeak NG.")
        core.speech = speech

    print(f"Loading speech recognition ({args.whisper_model})...")
    transcriber = WhisperTranscriber(args.whisper_model, args.beam)
    detector = WakeDetector(args.model, args.vad)
    stream = MicStream(int(args.device) if args.device is not None else None)
    trace = None
    if args.trace:
        trace, trace_path = make_trace()
        print(f"Tracing what she hears to {trace_path} (text only, no audio).")

    cues = Cues(args.cue == "beep")
    listener = Listener(
        core, stream, detector, transcriber, settings,
        dispatch=dispatch_voice_transcript, yes_words=CONFIRM_ALIASES, no_words=CANCEL_ALIASES,
        cues=cues, trace=trace, voice_quit=False,
    )
    mode = "DRY RUN (nothing is executed)" if settings.dry_run else "live"
    print(f"Listening [{mode}]: wake score {settings.threshold}, {settings.frames} frames, "
          f"voice filter {args.vad}. Say the wake word. Ctrl+C to stop.")
    cues.ready()
    try:
        return listener.run()
    except KeyboardInterrupt:
        print("\nStopped.")
        return 0
    finally:
        stream.close()


if __name__ == "__main__":
    sys.exit(main())
