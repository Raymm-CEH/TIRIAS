"""Optional webcam presence sensing. OFF unless ~/.config/tirias/camera.json says so.

Frames live in memory for a fraction of a second and are never saved or sent anywhere.
While it runs, your webcam light stays on; that is the honest indicator.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path

from tirias.presence import PresenceTracker

CONFIG = Path.home() / ".config/tirias/camera.json"
DEFAULTS = {"enabled": False, "device": 0, "interval": 1.0, "break_minutes": 90}
CASCADE_NAME = "haarcascade_frontalface_default.xml"
OWN_CASCADE = Path.home() / ".local/share/tirias" / CASCADE_NAME
CASCADE_HELP = (
    "(face model file not found; download it once with: mkdir -p ~/.local/share/tirias && curl -L -o "
    "~/.local/share/tirias/" + CASCADE_NAME + " https://raw.githubusercontent.com/opencv/opencv/4.x/"
    "data/haarcascades/" + CASCADE_NAME + ")"
)


def find_cascade(cv2_module=None, own=None):
    """Where the face model is: OpenCV's own copy first, then our folder."""
    candidates = []
    data = getattr(cv2_module, "data", None)
    if data is not None:
        candidates.append(Path(data.haarcascades) / CASCADE_NAME)
    candidates.append(Path(own or OWN_CASCADE))
    for path in candidates:
        if path.is_file():
            return path
    return None


def load_config(path=None) -> dict:
    cfg = dict(DEFAULTS)
    try:
        data = json.loads(Path(path or CONFIG).read_text())
        if isinstance(data, dict):
            for key in DEFAULTS:
                if key in data:
                    cfg[key] = data[key]
    except (OSError, ValueError):
        pass
    return cfg


def describe(event) -> str | None:
    """Words for a popup, or None when the event should stay quiet."""
    kind, value = event
    if kind == "arrived":
        return "Welcome back, sir." if value is not None and value >= 30 else None
    if kind == "break":
        return f"You've been at it {int(value)} minutes, sir. A short break would do you good."
    if kind == "late":
        return "It's rather late, sir. Mind the hour."
    if kind == "company":
        return "Another person is in view, sir."
    return None


class CameraWatcher:
    def __init__(self, on_event, device=0, interval=1.0, break_minutes=90, clock=datetime.now):
        self.on_event = on_event
        self.device = device
        self.interval = max(0.2, float(interval))
        self.tracker = PresenceTracker(break_minutes=break_minutes)
        self.clock = clock
        self._stop = threading.Event()
        self.thread = None
        self.last_reading = (0, 0.0, 0.0)

    def stop(self):
        self._stop.set()

    def run(self):
        import cv2  # imported here so TIRIAS runs fine without it

        path = find_cascade(cv2)
        if path is None:
            print(CASCADE_HELP)
            return
        cascade = cv2.CascadeClassifier(str(path))
        if cascade.empty():
            print("(face model file could not be read; delete it and download it again)\n" + CASCADE_HELP)
            return
        cap = cv2.VideoCapture(self.device)
        if not cap.isOpened():
            print("(camera could not be opened; check the device number in ~/.config/tirias/camera.json)")
            return
        previous = None
        try:
            while not self._stop.is_set():
                ok, frame = cap.read()
                if ok:
                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    scale = 480.0 / gray.shape[1]
                    gray = cv2.resize(gray, (480, int(gray.shape[0] * scale)))
                    motion = 0.0
                    if previous is not None:
                        motion = float(cv2.absdiff(gray, previous).mean()) / 255.0
                    previous = gray
                    faces = len(cascade.detectMultiScale(cv2.equalizeHist(gray), 1.1, 4, minSize=(50, 50)))
                    self.last_reading = (faces, motion, float(gray.mean()) / 255.0)
                    for event in self.tracker.update(faces, motion, self.clock()):
                        try:
                            self.on_event(event)
                        except Exception:
                            pass
                self._stop.wait(self.interval)
        finally:
            cap.release()  # frame is never written anywhere

    def start(self):
        self.thread = threading.Thread(target=self.run, name="tirias-camera", daemon=True)
        self.thread.start()
        return self


def start_from_config(on_event, path=None):
    """Start watching only when the user turned it on. Returns the watcher or None."""
    cfg = load_config(path)
    if not cfg["enabled"]:
        return None
    try:
        import cv2  # noqa: F401
    except ImportError:
        print("(camera is enabled but OpenCV is missing: pip install opencv-python-headless)")
        return None
    return CameraWatcher(on_event, cfg["device"], cfg["interval"], cfg["break_minutes"]).start()
