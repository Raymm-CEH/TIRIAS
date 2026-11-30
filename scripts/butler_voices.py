#!/usr/bin/env python3
"""Hear male Piper voices say butler lines, at two speeds, and time them. Changes nothing.

  python scripts/butler_voices.py            the three British voices
  python scripts/butler_voices.py us         the American male voices
  python scripts/butler_voices.py alan       any voice whose name contains these words
  python scripts/butler_voices.py alan --speed 1.0 1.2 1.3   (above 1.0 is slower)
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
GROUPS = {
    "uk": ["en_GB-alan-medium", "en_GB-northern_english_male-medium", "en_GB-southern_english_male-medium"],
    "us": ["en_US-ryan-high", "en_US-joe-medium", "en_US-john-medium", "en_US-hfc_male-medium", "en_US-norman-medium"],
}
LINES = [
    "Good evening, sir. How may I be of service?",
    "Very good, sir. The volume is now at thirty percent.",
]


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
    base = [sys.executable, "-m", "piper", "-m", voice, "--data-dir", str(VOICE_DIR), "-f", str(out)]
    variants = [[]] if abs(speed - 1.0) < 0.001 else [["--length-scale", str(speed)], ["--length_scale", str(speed)]]
    message = ""
    for extra in variants:
        started = time.monotonic()
        done = subprocess.run(base + extra, input=text, text=True, capture_output=True)
        if done.returncode == 0 and out.exists():
            return True, time.monotonic() - started, ""
        lines = (done.stderr or "").strip().splitlines()
        message = lines[-1] if lines else "unknown error"
    return False, 0.0, message


def pick(names):
    if not names:
        return list(GROUPS["uk"])
    chosen = []
    for name in names:
        if name in GROUPS:
            chosen += GROUPS[name]
        else:
            chosen += [v for group in GROUPS.values() for v in group if name.lower() in v.lower()]
    return list(dict.fromkeys(chosen))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*")
    parser.add_argument("--speed", type=float, nargs="+", default=[1.0, 1.15])
    args = parser.parse_args()
    voices = pick(args.names)
    if not voices:
        print("No voice matched those words.")
        return 1
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    results = []
    for voice in voices:
        if not (VOICE_DIR / f"{voice}.onnx").exists():
            print(f"\nDownloading {voice} (about 64 MB, please wait)...")
            subprocess.run([sys.executable, "-m", "piper.download_voices", "--data-dir", str(VOICE_DIR), voice])
        if not (VOICE_DIR / f"{voice}.onnx").exists():
            print(f"  skipping {voice}: it could not be downloaded.")
            continue
        for speed in args.speed:
            print(f"\n== {voice}   speed {speed} ==")
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "t.wav"
                for line in LINES:
                    ok, seconds, problem = synth(voice, line, out, speed)
                    if not ok:
                        print(f"   failed: {problem}")
                        break
                    print(f"   made in {seconds:.1f}s: {line}")
                    play(out)
                    results.append((voice, speed, seconds))
    print("\nSummary (seconds to make one reply):")
    for voice, speed, seconds in results:
        print(f"  {voice:38s} speed {speed:<5} {seconds:5.1f}s")
    print("\nTell me: the voice name and the speed you liked best.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
