#!/usr/bin/env python3
"""Shows how loud your microphone is: room noise versus your voice."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from listen_loop import MicStream
from tirias.listening import rms


def measure(stream, seconds):
    levels = [rms(stream.read_frame()) for _ in range(int(seconds * 12.5))]
    return sorted(levels)


def show(label, levels):
    print(f"{label}: quietest {levels[0]:.0f} | typical {levels[len(levels) // 2]:.0f} | loudest {levels[-1]:.0f}")


stream = MicStream()
stream.read_frame()
input("Press Enter, then stay completely quiet for 4 seconds... ")
quiet = measure(stream, 4)
show("Room noise", quiet)
input("Press Enter, then say 'hey jarvis, volume up' normally for 4 seconds... ")
voice = measure(stream, 4)
show("Your voice", voice)
stream.close()
print("\nScale: 0 to 32768. Healthy: room noise under 300, voice typical 1500 to 6000.")
print("Room noise above 1500 means the mic gain is too high or something is playing.")
print("Loudest near 32000 means the mic is clipping (too hot).")
