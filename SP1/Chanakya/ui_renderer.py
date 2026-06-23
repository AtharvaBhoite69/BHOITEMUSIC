"""
Chanakya – UI Renderer
========================
Draws the complete futuristic dark HUD onto an OpenCV frame.

Layout (1280 × 720):
  ┌─ Top Bar (52px) ──────────────────────────────────────────────────────┐
  │  CHANAKYA logo       FPS  CONF  STATUS                                │
  ├─ Camera Panel (800px wide) ──┬─ Side Panel (480px wide) ──────────────┤
  │                              │  NOW PLAYING                            │
  │   Live webcam feed           │  Track / Artist / Progress bar         │
  │   Hand skeleton overlay      │  ─────────────────────────────────────  │
  │   Bounding box               │  DETECTED GESTURE                       │
  │                              │  Name + Confidence bar                  │
  │                              │  ─────────────────────────────────────  │
  │                              │  GESTURE GUIDE                          │
  │                              │  8-gesture reference                    │
  └──────────────────────────────┴─────────────────────────────────────────┘
"""

import cv2
import numpy as np
import time
from typing import Optional

import config
from config import C
from utils import truncate, fmt_ms, CommandFlash
from gesture_engine import GestureResult
from spotify_controller import TrackInfo


# Reusable font alias
FONT = cv2.FONT_HERSHEY_SIMPLEX


def _text(img, text, pos, scale, color, thick=1, aa=True):
    flag = cv2.LINE_AA if aa else cv2.LINE_8
    cv2.putText(img, str(text), pos, FONT, scale, color, thick, flag)


def _rect(img, x, y, w, h, color, alpha=0.0, filled=True):
    """Draw a rectangle, optionally with transparency."""
    if alpha > 0:
        overlay = img.copy()
        cv2.rectangle(overlay, (x, y), (x + w, y + h), color, -1)
        cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0, img)
    else:
        thick = -1 if filled else 1
        cv2.rectangle(img, (x, y), (x + w, y + h), color, thick, cv2.LINE_AA)


def _hline(img, y, x1, x2, color):
    cv2.line(img, (x1, y), (x2, y), color, 1, cv2.LINE_AA)


def _bar(img, x, y, w, h, frac, fg_color, bg_color=None):
    """Draw a progress/confidence bar."""
    bg = bg_color or C["dark_gray"]
    cv2.rectangle(img, (x, y), (x + w, y + h), bg, -1)
    filled_w = int(w * max(0.0, min(1.0, frac)))
    if filled_w > 0:
        cv2.rectangle(img, (x, y), (x + filled_w, y + h), fg_color, -1)
    cv2.rectangle(img, (x, y), (x + w, y + h), C["border"], 1, cv2.LINE_AA)


# ─── Renderer ─────────────────────────────────────────────────────────────────

class UIRenderer:
    """Stateful renderer – call draw() every frame."""

    # Gesture guide entries  (label, hint)
    _GUIDE = [
        ("V / Peace",      "Play / Pause"),
        ("Open Palm",      "Volume Up"),
        ("Closed Fist",    "Volume Down"),
        ("Thumbs Up",      "Like Song"),
        ("Thumbs Down",    "Unlike Song"),
        ("Shaka",          "Toggle Shuffle"),
        ("Swipe Right >>", "Next Track"),
        ("Swipe Left <<",  "Prev Track"),
    ]

    def __init__(self):
        self._flash    = CommandFlash(duration=0.9)
        self._conf_smooth = 0.0   # Smoothed confidence for bar animation

    # ── Public ────────────────────────────────────────────────────────────────

    def trigger_flash(self, command_label: str):
        self._flash.trigger(command_label)

    def draw(self,
             cam_frame:   np.ndarray,
             gesture:     GestureResult,
             track:       TrackInfo,
             fps:         float,
             spotify_ok:  bool,
             error_msg:   str = "") -> np.ndarray:
        """
        Compose the full 1280×720 UI frame.
        cam_frame  – annotated camera frame (any width; will be letterboxed to CAM_PANEL_W)
        """
        canvas = np.full((config.CAMERA_HEIGHT, config.CAMERA_WIDTH, 3),
                         C["bg"], dtype=np.uint8)

        self._draw_top_bar(canvas, fps, spotify_ok, gesture)
        self._paste_camera(canvas, cam_frame)
        self._draw_side_panel(canvas, track, gesture, spotify_ok, error_msg)
        self._draw_flash(canvas)

        return canvas

    # ── Top Bar ───────────────────────────────────────────────────────────────

    def _draw_top_bar(self, canvas, fps, spotify_ok, gesture: GestureResult):
        H = config.TOP_BAR_H
        W = config.CAMERA_WIDTH

        # Background
        cv2.rectangle(canvas, (0, 0), (W, H), (18, 14, 12), -1)
        _hline(canvas, H, 0, W, C["gold"])

        # Brand name
        _text(canvas, "C H A N A K Y A", (14, 33), 0.80, C["gold_bright"], 2)

        # Tagline
        _text(canvas, "AI Gesture Controller", (245, 28), 0.42, C["gray"], 1)

        # FPS
        fps_color = C["green"] if fps >= 20 else C["red"]
        _text(canvas, f"FPS {fps:4.1f}", (W - 380, 32), 0.52, fps_color, 1)

        # Confidence
        conf_color = C["gold"] if gesture.confidence >= 0.75 else C["gray"]
        _text(canvas, f"CONF {gesture.confidence:.0%}", (W - 270, 32), 0.52, conf_color, 1)

        # Spotify status indicator
        dot_color = C["green"] if spotify_ok else C["red"]
        cv2.circle(canvas, (W - 95, 26), 6, dot_color, -1, cv2.LINE_AA)
        status_label = "SPOTIFY ON" if spotify_ok else "SPOTIFY OFF"
        _text(canvas, status_label, (W - 84, 31), 0.40, C["white"], 1)

    # ── Camera Panel ─────────────────────────────────────────────────────────

    def _paste_camera(self, canvas, cam_frame: np.ndarray):
        T  = config.TOP_BAR_H
        CW = config.CAM_PANEL_W
        CH = config.CAMERA_HEIGHT - T

        # Resize cam_frame to fit panel
        target_h = CH
        target_w = CW

        cam_h, cam_w = cam_frame.shape[:2]
        scale = min(target_w / cam_w, target_h / cam_h)
        new_w = int(cam_w * scale)
        new_h = int(cam_h * scale)
        resized = cv2.resize(cam_frame, (new_w, new_h), interpolation=cv2.INTER_LINEAR)

        # Centre within panel
        off_x = (target_w - new_w) // 2
        off_y = T + (target_h - new_h) // 2
        canvas[off_y:off_y + new_h, off_x:off_x + new_w] = resized

        # Corner accents on camera panel
        corner_len = 20
        thickness  = 2
        corners = [
            ((off_x, off_y),         (1, 1)),
            ((off_x + new_w, off_y), (-1, 1)),
            ((off_x, off_y + new_h), (1, -1)),
            ((off_x + new_w, off_y + new_h), (-1, -1)),
        ]
        for (cx, cy), (dx, dy) in corners:
            cv2.line(canvas, (cx, cy), (cx + dx * corner_len, cy), C["gold"], thickness, cv2.LINE_AA)
            cv2.line(canvas, (cx, cy), (cx, cy + dy * corner_len), C["gold"], thickness, cv2.LINE_AA)

    # ── Side Panel ────────────────────────────────────────────────────────────

    def _draw_side_panel(self, canvas, track: TrackInfo,
                         gesture: GestureResult, spotify_ok: bool, error_msg: str):
        T   = config.TOP_BAR_H
        CW  = config.CAM_PANEL_W
        SW  = config.SIDE_PANEL_W
        H   = config.CAMERA_HEIGHT - T
        x0  = CW          # panel left edge
        W   = config.CAMERA_WIDTH

        # Panel background
        cv2.rectangle(canvas, (x0, T), (W, config.CAMERA_HEIGHT), C["panel"], -1)
        # Left border
        cv2.line(canvas, (x0, T), (x0, config.CAMERA_HEIGHT), C["gold"], 2, cv2.LINE_AA)

        y_cursor = T + 14

        # ── Now Playing ───────────────────────────────────────────────────────
        y_cursor = self._section_header(canvas, "NOW  PLAYING", x0 + 12, y_cursor)

        # Album art
        art_x = x0 + 12
        art_y = y_cursor
        art_s = 96
        if track.album_art is not None:
            try:
                art = track.album_art
                canvas[art_y:art_y + art_s, art_x:art_x + art_s] = art
                cv2.rectangle(canvas, (art_x, art_y),
                              (art_x + art_s, art_y + art_s), C["gold"], 1, cv2.LINE_AA)
            except Exception:
                self._placeholder_art(canvas, art_x, art_y, art_s)
        else:
            self._placeholder_art(canvas, art_x, art_y, art_s)

        # Track / Artist text
        tx = art_x + art_s + 10
        ty = art_y + 14
        max_chars = 22
        title  = truncate(track.title,  max_chars)
        artist = truncate(track.artist, max_chars)
        album  = truncate(track.album,  max_chars)

        _text(canvas, title,  (tx, ty),      0.56, C["white"],   2)
        _text(canvas, artist, (tx, ty + 22), 0.46, C["gray"],    1)
        _text(canvas, album,  (tx, ty + 40), 0.40, C["dark_gray"], 1)

        # Playback status tag
        if track.is_playing:
            status_label, status_color = "PLAYING", C["green"]
        else:
            status_label, status_color = "PAUSED",  C["gray"]
        cv2.rectangle(canvas, (tx, ty + 52), (tx + 72, ty + 68), status_color, -1)
        _text(canvas, status_label, (tx + 4, ty + 64), 0.38, C["bg"], 1)

        # Shuffle badge
        if track.is_shuffled:
            cv2.rectangle(canvas, (tx + 80, ty + 52), (tx + 152, ty + 68), C["gold"], -1)
            _text(canvas, "SHUFFLE", (tx + 84, ty + 64), 0.38, C["bg"], 1)

        y_cursor = art_y + art_s + 10

        # Progress bar
        pb_x = x0 + 12
        pb_w = SW - 24
        _bar(canvas, pb_x, y_cursor, pb_w, 6, track.progress_frac, C["green"])
        y_cursor += 12
        _text(canvas, track.progress_str(), (pb_x, y_cursor + 12),
              0.40, C["gray"], 1)

        # Volume bar label
        vol_label = f"VOL  {track.volume}%"
        _text(canvas, vol_label, (pb_x + pb_w - 70, y_cursor + 12), 0.40, C["gray"], 1)
        y_cursor += 20

        _hline(canvas, y_cursor, x0 + 8, W - 8, C["border"])
        y_cursor += 12

        # ── Detected Gesture ──────────────────────────────────────────────────
        y_cursor = self._section_header(canvas, "DETECTED  GESTURE", x0 + 12, y_cursor)

        g_meta  = config.GESTURES.get(gesture.gesture, config.GESTURES["NONE"])
        g_name  = g_meta["label"]
        g_hint  = g_meta["hint"]

        g_color = C["gold"] if gesture.gesture != "NONE" else C["gray"]
        _text(canvas, g_name, (x0 + 12, y_cursor + 4), 0.72, g_color, 2)
        y_cursor += 22
        _text(canvas, g_hint, (x0 + 14, y_cursor + 4), 0.44, C["gray"], 1)
        y_cursor += 18

        # Smooth confidence bar
        target_conf = gesture.confidence if gesture.gesture != "NONE" else 0.0
        self._conf_smooth += (target_conf - self._conf_smooth) * 0.25
        conf_color = C["green"] if self._conf_smooth >= 0.75 else C["gold"]
        _bar(canvas, x0 + 12, y_cursor, SW - 24, 10, self._conf_smooth, conf_color)
        conf_pct = f"{self._conf_smooth:.0%}"
        _text(canvas, conf_pct, (x0 + 12 + (SW - 24) + 4, y_cursor + 9), 0.42, C["white"], 1)
        y_cursor += 20

        # Flash label below confidence bar
        if self._flash.is_active:
            flash_alpha = self._flash.alpha
            _text(canvas, f">> {self._flash.label}",
                  (x0 + 12, y_cursor + 12), 0.52,
                  tuple(int(c * flash_alpha) for c in C["gold_bright"]), 1)
        y_cursor += 20

        _hline(canvas, y_cursor, x0 + 8, W - 8, C["border"])
        y_cursor += 12

        # ── Gesture Guide ─────────────────────────────────────────────────────
        y_cursor = self._section_header(canvas, "GESTURE  GUIDE", x0 + 12, y_cursor)

        remaining_height = config.CAMERA_HEIGHT - y_cursor - 10
        row_h = max(18, remaining_height // len(self._GUIDE))

        for i, (hand_shape, action) in enumerate(self._GUIDE):
            gy = y_cursor + i * row_h
            if gy + row_h > config.CAMERA_HEIGHT - 4:
                break
            _text(canvas, hand_shape, (x0 + 12, gy + row_h - 4), 0.40, C["gold"],  1)
            _text(canvas, "->",       (x0 + 130, gy + row_h - 4), 0.38, C["gray"],  1)
            _text(canvas, action,     (x0 + 152, gy + row_h - 4), 0.40, C["white"], 1)

        # Error message overlay
        if error_msg:
            err_lines = error_msg.split("\n")
            for i, line in enumerate(err_lines[:3]):
                _text(canvas, line, (x0 + 12, config.CAMERA_HEIGHT - 50 + i * 16),
                      0.38, C["red"], 1)

    # ── Flash Overlay ─────────────────────────────────────────────────────────

    def _draw_flash(self, canvas):
        if not self._flash.is_active:
            return
        alpha = self._flash.alpha * 0.25
        overlay = canvas.copy()
        cv2.rectangle(overlay, (0, 0),
                      (config.CAM_PANEL_W, config.CAMERA_HEIGHT),
                      C["flash_ok"], -1)
        cv2.addWeighted(overlay, alpha, canvas, 1 - alpha, 0, canvas)

        # Large command label centred on camera area
        label = self._flash.label
        font_scale = 1.4
        (tw, th), _ = cv2.getTextSize(label, FONT, font_scale, 2)
        cx = (config.CAM_PANEL_W - tw) // 2
        cy = config.CAMERA_HEIGHT // 2 + th // 2
        text_alpha = int(self._flash.alpha * 255)
        color = (0, text_alpha, text_alpha)
        cv2.putText(canvas, label, (cx, cy), FONT, font_scale, color, 3, cv2.LINE_AA)

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _section_header(self, canvas, title: str, x: int, y: int) -> int:
        """Draw a gold section header. Returns new y cursor."""
        _text(canvas, title, (x, y + 11), 0.44, C["gold"], 1)
        y += 16
        return y

    def _placeholder_art(self, canvas, x: int, y: int, size: int):
        """Draw a stylised placeholder when no album art is available."""
        cv2.rectangle(canvas, (x, y), (x + size, y + size), C["border"], -1)
        cv2.rectangle(canvas, (x, y), (x + size, y + size), C["gold"], 1, cv2.LINE_AA)
        cx, cy = x + size // 2, y + size // 2
        cv2.circle(canvas, (cx, cy), size // 3, C["dark_gray"], -1, cv2.LINE_AA)
        cv2.circle(canvas, (cx, cy), size // 5, C["gold"],      -1, cv2.LINE_AA)
