"""Look through the webcam for 15 seconds and print what it sees. Saves nothing."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tirias import camera  # noqa: E402

device = int(sys.argv[1]) if len(sys.argv) > 1 else 0
watcher = camera.CameraWatcher(lambda event: print("   event:", event), device=device, interval=1.0)
watcher.start()
print("Looking for 15 seconds. Sit in front of the camera, then move away.")
for _ in range(15):
    time.sleep(1)
    faces, motion, light = watcher.last_reading
    print(f"faces={faces}  movement={motion:.3f}  brightness={light:.2f}")
watcher.stop()
