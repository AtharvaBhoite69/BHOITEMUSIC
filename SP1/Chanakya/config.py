"""
Chanakya – Configuration Module
================================
Central hub for all constants, gesture definitions, thresholds, and UI settings.
Inspired by the strategic precision of Chanakya – every parameter is deliberate.
"""

# ─── Camera Settings ──────────────────────────────────────────────────────────
CAMERA_INDEX   = 0
CAMERA_WIDTH   = 1280
CAMERA_HEIGHT  = 720
TARGET_FPS     = 30

# ─── MediaPipe Hand Detection ─────────────────────────────────────────────────
MP_MAX_NUM_HANDS            = 1
MP_MIN_DETECTION_CONFIDENCE = 0.70
MP_MIN_TRACKING_CONFIDENCE  = 0.60

# ─── Gesture Classification ───────────────────────────────────────────────────
GESTURE_CONFIDENCE_THRESHOLD = 0.75   # Min score to consider gesture valid
GESTURE_STABILITY_FRAMES     = 6      # Frames gesture must hold before dispatch
SWIPE_BUFFER_SIZE            = 22     # Rolling wrist-position window (frames)
SWIPE_THRESHOLD              = 0.09   # Normalised ΔX to trigger a swipe

# ─── Cooldowns (seconds) ──────────────────────────────────────────────────────
COOLDOWNS = {
    "PLAY_PAUSE":    1.5,
    "NEXT_TRACK":    2.0,
    "PREV_TRACK":    2.0,
    "VOLUME_UP":     0.4,
    "VOLUME_DOWN":   0.4,
    "TOGGLE_SHUFFLE":2.0,
    "LIKE_SONG":     2.0,
    "UNLIKE_SONG":   2.0,
}

# ─── Spotify ──────────────────────────────────────────────────────────────────
SPOTIFY_REDIRECT_URI  = "http://127.0.0.1:8888/callback"
SPOTIFY_SCOPE         = (
    "user-read-playback-state "
    "user-modify-playback-state "
    "user-read-currently-playing "
    "user-library-modify "
    "user-library-read"
)
SPOTIFY_POLL_INTERVAL = 4.0   # Seconds between track-info API calls
VOLUME_STEP           = 10    # Percentage per volume gesture

# ─── UI Color Palette (BGR for OpenCV) ───────────────────────────────────────
C = {
    "bg":           ( 10,   8,   8),   # Near-black canvas
    "panel":        ( 22,  18,  16),   # Side panel fill
    "border":       ( 45,  35,  25),   # Panel border
    "gold":         (130, 180, 215),   # Cinematic gold
    "gold_bright":  (160, 210, 245),   # Highlighted cinematic gold
    "green":        ( 83, 185,  29),   # Spotify green
    "green_dim":    ( 50, 110,  18),   # Muted Spotify green
    "white":        (235, 235, 235),   # Primary text
    "gray":         (140, 140, 140),   # Secondary text
    "dark_gray":    ( 55,  55,  55),   # Bar backgrounds
    "red":          ( 60,  60, 210),   # Error / unlike
    "flash_ok":     ( 30, 120,  30),   # Success flash
    "skeleton":     (140, 180, 210),   # Hand skeleton lines (subtle gold)
    "bbox":         (130, 180, 215),   # Bounding box (subtle gold)
}

# ─── Layout Dimensions ────────────────────────────────────────────────────────
CAM_PANEL_W   = 800    # Width of live camera panel
SIDE_PANEL_W  = 480    # Info panel width (total = 1280)
TOP_BAR_H     = 52     # Top status bar height

# ─── Font Scales ──────────────────────────────────────────────────────────────
FS_LG = 0.85
FS_MD = 0.62
FS_SM = 0.46
FT_B  = 2    # Bold thickness
FT_N  = 1    # Normal thickness

# ─── Gesture Catalogue ────────────────────────────────────────────────────────
GESTURES = {
    "PLAY_PAUSE":    {"label": "Play / Pause",    "hint": "Peace Sign (V)",         "cooldown": COOLDOWNS["PLAY_PAUSE"]},
    "NEXT_TRACK":    {"label": "Next Track",      "hint": "Point Index RIGHT >>",   "cooldown": COOLDOWNS["NEXT_TRACK"]},
    "PREV_TRACK":    {"label": "Prev Track",      "hint": "Point Index LEFT <<",    "cooldown": COOLDOWNS["PREV_TRACK"]},
    "VOLUME_UP":     {"label": "Volume Up",       "hint": "Pinch OUT / Spread",     "cooldown": COOLDOWNS["VOLUME_UP"]},
    "VOLUME_DOWN":   {"label": "Volume Down",     "hint": "Pinch IN (thumb+index)", "cooldown": COOLDOWNS["VOLUME_DOWN"]},
    "TOGGLE_SHUFFLE":{"label": "Toggle Shuffle",  "hint": "Shaka / Call Me",        "cooldown": COOLDOWNS["TOGGLE_SHUFFLE"]},
    "LIKE_SONG":     {"label": "Like Song",       "hint": "Thumbs Up",              "cooldown": COOLDOWNS["LIKE_SONG"]},
    "UNLIKE_SONG":   {"label": "Unlike Song",     "hint": "Thumbs Down",            "cooldown": COOLDOWNS["UNLIKE_SONG"]},
    "NONE":          {"label": "No Gesture",      "hint": "---",                    "cooldown": 0},
}
