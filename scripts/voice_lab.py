#!/usr/bin/env python3
"""Hear Piper voices at different speeds and time them. Changes nothing in TIRIAS.

  python scripts/voice_lab.py                    default list of voices
  python scripts/voice_lab.py amy ryan           only voices whose name contains these words
  python scripts/voice_lab.py amy --speed 1.0 0.85    (below 1.0 is faster, above is slower)
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOICE_DIR = ROOT / "models" / "piper"
VOICES = [
    "en_US-amy-medium", "en_US-hfc_female-medium", "en_US-lessac-high",
    "en_US-ryan-high", "en_GB-jenny_dioco-medium", "en_GB-cori-high",
]
SHORT = "Turning the volume up."
LONG = ("Good morning Raymond. Your battery is at eighty percent, "
        "and you have two tasks on your list.")


def play(path):
    for name in ("paplay", "pw-play", "aplay"):
        exe = shutil.which(name)
        if exe:
            done = subprocess.run([exe, str(path)], capture_output=True, text=True)
            if done.returncode == 0:
                return
            print(f"   ({name} failed: {(done.stderr or '').strip()[:80]})")
    print("   could not play the sound")


def synth(voice, text, out, speed):
    command = [sys.executable, "-m", "piper", "-m", voice, "--data-dir", str(VOICE_DIR), "-f", str(out)]
    if abs(speed - 1.0) > 0.001:
        command += ["--length-scale", str(speed)]
    started = time.monotonic()
    done = subprocess.run(command, input=text, text=True, capture_output=True)
    return done, time.monotonic() - started


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*")
    parser.add_argument("--speed", type=float, nargs="+", default=[1.0, 0.85])
    args = parser.parse_args()
    voices = [v for v in VOICES if not args.names or any(n.lower() in v.lower() for n in args.names)]
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    results = []
    for voice in voices:
        if not (VOICE_DIR / f"{voice}.onnx").exists():
            print(f"\nDownloading {voice} ...")
            subprocess.run([sys.executable, "-m", "piper.download_voices", "--data-dir", str(VOICE_DIR), voice])
        if not (VOICE_DIR / f"{voice}.onnx").exists():
            print(f"  skipping {voice}: not available")
            continue
        for speed in args.speed:
            print(f"\n== {voice}  speed {speed} ==")
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "t.wav"
                done, seconds = synth(voice, SHORT, out, speed)
                if done.returncode != 0:
                    print(f"   this Piper rejected the setting: {(done.stderr or '').strip().splitlines()[-1:]}")
                    continue
                print(f"   short reply made in {seconds:.1f}s")
                play(out)
                done, seconds_long = synth(voice, LONG, out, speed)
                if done.returncode == 0:
                    print(f"   long reply made in {seconds_long:.1f}s")
                    play(out)
                results.append((voice, speed, seconds))
    print("\nSummary (time to make a short reply):")
    for voice, speed, seconds in results:
        print(f"  {voice:28s} speed {speed:<5} {seconds:5.1f}s")
    print("\nTell me: the voice name and speed you liked best.")


if __name__ == "__main__":
    main()
