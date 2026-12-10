"""Turns a stream of 'how many faces, how much movement' readings into events.

Pure logic, no camera code. It senses presence and activity only: who is there,
for how long, and whether it is late. It does not read emotions from faces.
"""
from __future__ import annotations

from collections import deque
from datetime import datetime


class PresenceTracker:
    def __init__(self, break_minutes=90, away_seconds=45, arrive_hits=2, company_seconds=5):
        self.break_minutes = break_minutes
        self.away_seconds = away_seconds
        self.arrive_hits = arrive_hits
        self.company_seconds = company_seconds
        self.present = False
        self._recent = deque(maxlen=5)  # last five readings: was a face seen?
        self._session_start = None
        self._last_break = None
        self._last_face = None
        self._last_left = None
        self._company_since = None
        self._company_flag = False
        self._late_flag = False

    def update(self, faces: int, motion: float, now: datetime) -> list:
        events = []
        if not self.present:
            self._recent.append(faces > 0)
            if sum(self._recent) >= self.arrive_hits:  # tolerates a flickery detector
                gap = None
                if self._last_left is not None:
                    gap = (now - self._last_left).total_seconds() / 60
                self.present = True
                self._session_start = self._last_break = self._last_face = now
                events.append(("arrived", gap))
            return events

        if faces > 0:
            self._last_face = now
            if faces >= 2:
                if self._company_since is None:
                    self._company_since = now
                elif (now - self._company_since).total_seconds() >= self.company_seconds and not self._company_flag:
                    self._company_flag = True
                    events.append(("company", faces))
            else:
                self._company_since = None
                self._company_flag = False
            session = (now - self._session_start).total_seconds() / 60
            if (now - self._last_break).total_seconds() / 60 >= self.break_minutes:
                self._last_break = now
                events.append(("break", session))
            if 0 <= now.hour < 5 and session >= 60 and not self._late_flag:
                self._late_flag = True
                events.append(("late", session))
        elif (now - self._last_face).total_seconds() >= self.away_seconds:
            session = (self._last_face - self._session_start).total_seconds() / 60
            self.present = False
            self._recent.clear()
            self._last_left = self._last_face
            self._company_since = None
            self._company_flag = False
            self._late_flag = False
            events.append(("left", session))
        return events
