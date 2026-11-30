#!/usr/bin/env python3
"""Hear several Piper voices say the same sentence, then pick one for TIRIAS.

Usage: python voice_demo.py            # all candidates
       python voice_demo.py amy jenny  # only voices whose name contains these words
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

VOICE_DIR = Path(__file__).resolve().parent / "models" / "piper"
CANDIDATES = [
    "en_US-lessac-medium",
    "en_US-amy-medium",
    "en_US-kristin-medium",
    "en_GB-jenny_dioco-medium",
    "en_GB-alba-medium",
]
SENTENCE = ("Hello Raymond. I am Tirias, your personal assistant. "
            "The volume is now at thirty percent, and your window is closed.")


def play(path):
    for player in (["aplay", "-q"], ["paplay"]):
        if shutil.which(player[0]):
            subprocess.run(player + [str(path)], check=False)
            return
    print("No audio player found (aplay or paplay).")


def synth(voice, text, out):
    return subprocess.run(
        [sys.executable, "-m", "piper", "-m", voice, "--data-dir", str(VOICE_DIR), "-f", str(out)],
        input=text, text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
    ).returncode == 0


def main():
    wanted = [w.lower() for w in sys.argv[1:]]
    voices = [v for v in CANDIDATES if not wanted or any(w in v.lower() for w in wanted)]
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    for voice in voices:
        if not (VOICE_DIR / f"{voice}.onnx").exists():
            print(f"Downloading {voice} ...")
            done = subprocess.run(
                [sys.executable, "-m", "piper.download_voices", "--data-dir", str(VOICE_DIR), voice],
                check=False)
            if done.returncode != 0 or not (VOICE_DIR / f"{voice}.onnx").exists():
                print(f"  could not get {voice}; skipping.")
                continue
        print(f"\n== {voice} ==")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "demo.wav"
            if synth(voice, f"This is voice {voice.split('-')[1].replace('_', ' ')}.", out):
                play(out)
            if synth(voice, SENTENCE, out):
                play(out)
            else:
                print("  synthesis failed.")
    print("\nTell me which name you liked best.")


if __name__ == "__main__":
    main()
