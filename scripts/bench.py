#!/usr/bin/env python3
"""Times each stage of a TIRIAS voice command. Plays no sound and runs no commands."""
import math
import os
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import numpy as np
import psutil


def stamp(label, started):
    print(f"{time.monotonic() - started:6.2f}s  {label}", flush=True)


def memory(tag):
    mem, swap = psutil.virtual_memory(), psutil.swap_memory()
    print(f"        [{tag}] {mem.available / 2**30:.1f} GB available, swap used {swap.used / 2**30:.1f} GB", flush=True)


def main():
    from tirias.speech_piper import VOICE, VOICE_DIR

    memory("start")
    audio = None
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "reply.wav"
        for run in (1, 2):
            started = time.monotonic()
            done = subprocess.run(
                [sys.executable, "-m", "piper", "-m", VOICE, "--data-dir", str(VOICE_DIR), "-f", str(wav)],
                input="Turning the volume up.", text=True, capture_output=True, timeout=120)
            stamp(f"Piper makes a short reply (run {run}){'' if done.returncode == 0 else ' FAILED'}", started)
        if wav.is_file():
            from scipy.signal import resample_poly
            with wave.open(str(wav), "rb") as handle:
                rate, raw = handle.getframerate(), handle.readframes(handle.getnframes())
            samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            divisor = math.gcd(16000, rate)
            audio = resample_poly(samples, 16000 // divisor, rate // divisor).astype(np.float32)
    memory("after Piper")

    if audio is not None:
        from faster_whisper import WhisperModel
        for name in ("base.en", "tiny.en"):
            started = time.monotonic()
            model = WhisperModel(name, device="cpu", compute_type="int8")
            stamp(f"load Whisper {name}", started)
            for beam in (3, 1):
                started = time.monotonic()
                segments, _info = model.transcribe(
                    audio, language="en", vad_filter=True, beam_size=beam,
                    temperature=0.0, condition_on_previous_text=False)
                text = " ".join(s.text.strip() for s in segments)
                stamp(f"Whisper {name} beam {beam} on {len(audio) / 16000:.1f}s of audio -> {text!r}", started)
            del model
        memory("after Whisper")

    try:
        from tirias.intent import IntentRouter
        router = IntentRouter()
        for run in (1, 2):
            started = time.monotonic()
            intent = router.propose("it's too dark in here")
            stamp(f"Ollama intent guess (run {run}) -> {intent.name if intent else None}", started)
        from tirias.providers.ollama_provider import OllamaProvider
        provider = OllamaProvider()
        for run in (1, 2):
            started = time.monotonic()
            reply = provider.generate("Say hello in one sentence.", "You are a helpful assistant.")
            stamp(f"Ollama chat reply (run {run}) -> {reply[:40]!r}", started)
    except Exception as error:
        print(f"Ollama test failed: {error}")
    memory("end")


if __name__ == "__main__":
    main()
