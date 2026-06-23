"""
Chanakya – Utility Module
==========================
Shared helpers: cooldown timers, FPS counter, gesture stabiliser,
swipe detector, command flash, and formatting utilities.
"""

import time
import collections
from typing import Optional


# ─── Cooldown Timer ───────────────────────────────────────────────────────────

class CooldownTimer:
    """Prevents rapid re-triggering of the same gesture command."""

    def __init__(self):
        self._last: dict = {}

    def can_trigger(self, gesture: str, cooldown: float) -> bool:
        return (time.time() - self._last.get(gesture, 0.0)) >= cooldown

    def trigger(self, gesture: str) -> None:
        self._last[gesture] = time.time()

    def remaining(self, gesture: str, cooldown: float) -> float:
        remaining = cooldown - (time.time() - self._last.get(gesture, 0.0))
        return max(0.0, remaining)


# ─── FPS Counter ──────────────────────────────────────────────────────────────

class FPSCounter:
    """Sliding-window FPS calculator."""

    def __init__(self, window: int = 30):
        self._ts: collections.deque = collections.deque(maxlen=window)

    def tick(self) -> float:
        self._ts.append(time.time())
        if len(self._ts) < 2:
            return 0.0
        elapsed = self._ts[-1] - self._ts[0]
        return 0.0 if elapsed == 0 else (len(self._ts) - 1) / elapsed


# ─── Gesture Stabiliser ───────────────────────────────────────────────────────

class GestureStabilizer:
    """
    Requires a gesture to appear consistently for N frames before dispatch.
    Returns the stable gesture name exactly once per activation, then waits
    for the gesture to change before firing again.
    """

    def __init__(self, required_frames: int = 6):
        self._required    = required_frames
        self._current     = "NONE"
        self._streak      = 0
        self._dispatched  = False   # True once we've fired for this streak

    def update(self, gesture: str) -> Optional[str]:
        """
        Feed current frame gesture.
        Returns gesture name if it just became stable, else None.
        """
        if gesture == self._current:
            self._streak += 1
        else:
            # Gesture changed – reset
            self._current    = gesture
            self._streak     = 1
            self._dispatched = False

        if self._streak >= self._required and not self._dispatched:
            self._dispatched = True
            return self._current if self._current != "NONE" else None

        return None

    @property
    def current(self) -> str:
        return self._current

    @property
    def streak(self) -> int:
        return self._streak


# ─── Swipe Detector ───────────────────────────────────────────────────────────

class SwipeDetector:
    """
    Detects left/right swipe gestures from a rolling wrist-X buffer.
    Only fires when the pointing-finger posture is held throughout the swipe.
    """

    def __init__(self, buffer_size: int = 22, threshold: float = 0.09):
        self._buf       = collections.deque(maxlen=buffer_size)
        self._threshold = threshold
        self._fired     = False

    def update(self, wrist_x: float, index_up: bool, others_down: bool) -> Optional[str]:
        if not (index_up and others_down):
            self._buf.clear()
            self._fired = False
            return None

        self._buf.append(wrist_x)

        if len(self._buf) < self._buf.maxlen:
            return None

        delta = self._buf[-1] - self._buf[0]

        if abs(delta) >= self._threshold and not self._fired:
            self._fired = True
            return "NEXT_TRACK" if delta > 0 else "PREV_TRACK"

        if abs(delta) < self._threshold * 0.4:
            self._fired = False

        return None

    def reset(self):
        self._buf.clear()
        self._fired = False


# ─── Command Flash ────────────────────────────────────────────────────────────

class CommandFlash:
    """Visual flash overlay when a command fires."""

    def __init__(self, duration: float = 0.9):
        self._duration  = duration
        self._start     = None
        self.label: str = ""

    def trigger(self, label: str):
        self._start = time.time()
        self.label  = label

    @property
    def is_active(self) -> bool:
        return self._start is not None and (time.time() - self._start) < self._duration

    @property
    def alpha(self) -> float:
        if not self.is_active:
            return 0.0
        return max(0.0, 1.0 - (time.time() - self._start) / self._duration)


# ─── Helpers ──────────────────────────────────────────────────────────────────

def fmt_ms(ms: int) -> str:
    """Format milliseconds → 'm:ss'."""
    if not ms or ms <= 0:
        return "0:00"
    s = ms // 1000
    return f"{s // 60}:{s % 60:02d}"


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def truncate(text: str, max_len: int) -> str:
    return text if len(text) <= max_len else text[:max_len - 1] + "…"
