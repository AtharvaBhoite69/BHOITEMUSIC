"""
Chanakya – Main Entry Point
=============================
Orchestrates the gesture engine, Spotify controller, UI renderer,
and main capture loop.

Usage:
    python main.py

Hotkeys (in the Chanakya window):
    Q  – Quit
    R  – Force re-authenticate Spotify (reopens browser)
    S  – Force Spotify state refresh
"""

import sys
import os
import time
import cv2

# ── Make sure we run from the Chanakya directory ────────────────────────────
_HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(_HERE)

import config
from gesture_engine    import GestureEngine, GestureResult
from spotify_controller import SpotifyController
from ui_renderer        import UIRenderer
from utils              import FPSCounter, CooldownTimer, GestureStabilizer, CommandFlash


# ─── Dispatcher ───────────────────────────────────────────────────────────────

def dispatch_gesture(gesture_name: str,
                     spotify: SpotifyController,
                     cooldown: CooldownTimer,
                     renderer: UIRenderer) -> bool:
    """
    Attempt to execute the Spotify command for gesture_name.
    Respects per-gesture cooldowns.
    Returns True if the command was executed.
    """
    if gesture_name == "NONE":
        return False

    meta     = config.GESTURES.get(gesture_name, {})
    cooldown_secs = meta.get("cooldown", 1.5)
    label    = meta.get("label", gesture_name)

    if not cooldown.can_trigger(gesture_name, cooldown_secs):
        return False

    command_map = {
        "PLAY_PAUSE":     spotify.play_pause,
        "NEXT_TRACK":     spotify.next_track,
        "PREV_TRACK":     spotify.prev_track,
        "VOLUME_UP":      spotify.volume_up,
        "VOLUME_DOWN":    spotify.volume_down,
        "TOGGLE_SHUFFLE": spotify.toggle_shuffle,
        "LIKE_SONG":      spotify.like_song,
        "UNLIKE_SONG":    spotify.unlike_song,
    }

    fn = command_map.get(gesture_name)
    if fn is None:
        return False

    fn()
    cooldown.trigger(gesture_name)
    renderer.trigger_flash(label)
    print(f"[Chanakya] Command → {label}")
    return True


# ─── Main Loop ────────────────────────────────────────────────────────────────

def main():
    print("=" * 55)
    print("  C H A N A K Y A  –  AI Gesture Spotify Controller")
    print("=" * 55)

    # ── Initialise modules ────────────────────────────────────────────────────
    gesture_engine = GestureEngine()
    spotify        = SpotifyController()
    renderer       = UIRenderer()
    fps_counter    = FPSCounter(window=30)
    cooldown       = CooldownTimer()
    stabilizer     = GestureStabilizer(required_frames=config.GESTURE_STABILITY_FRAMES)

    # ── Connect to Spotify ────────────────────────────────────────────────────
    print("\n[Chanakya] Connecting to Spotify…")
    spotify_ok = spotify.connect()
    if not spotify_ok:
        print(f"[Chanakya] ⚠  {spotify.last_error}")
        print("[Chanakya] Running in demo mode (gestures detected but no Spotify control).\n")

    # ── Open webcam ───────────────────────────────────────────────────────────
    print(f"[Chanakya] Opening camera (index {config.CAMERA_INDEX})…")
    cap = cv2.VideoCapture(config.CAMERA_INDEX, cv2.CAP_DSHOW)
    if not cap.isOpened():
        # Try without CAP_DSHOW flag (Linux / macOS)
        cap = cv2.VideoCapture(config.CAMERA_INDEX)
    if not cap.isOpened():
        print("[Chanakya] ✗ Could not open camera. Check CAMERA_INDEX in config.py.")
        gesture_engine.release()
        sys.exit(1)

    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  config.CAMERA_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.CAMERA_HEIGHT)
    cap.set(cv2.CAP_PROP_FPS,          config.TARGET_FPS)

    print("[Chanakya] ✓ Camera opened.")
    print("[Chanakya] Press Q to quit, R to re-auth Spotify.\n")

    # ── Main capture loop ─────────────────────────────────────────────────────
    current_gesture = GestureResult()

    while True:
        ret, frame = cap.read()
        if not ret:
            print("[Chanakya] Frame capture failed. Retrying…")
            time.sleep(0.05)
            continue

        # Mirror the frame for natural interaction
        frame = cv2.flip(frame, 1)

        # ── Gesture detection ─────────────────────────────────────────────────
        detected, annotated = gesture_engine.process(frame)
        current_gesture     = detected

        # ── Stabilise and dispatch ────────────────────────────────────────────
        stable = stabilizer.update(detected.gesture)
        if stable and spotify_ok:
            dispatch_gesture(stable, spotify, cooldown, renderer)

        # ── Compose UI ────────────────────────────────────────────────────────
        fps     = fps_counter.tick()
        track   = spotify.track
        err_msg = "" if spotify_ok else spotify.last_error

        ui_frame = renderer.draw(
            cam_frame  = annotated,
            gesture    = current_gesture,
            track      = track,
            fps        = fps,
            spotify_ok = spotify_ok,
            error_msg  = err_msg,
        )

        # ── Display ───────────────────────────────────────────────────────────
        cv2.imshow("Chanakya – AI Gesture Spotify Controller", ui_frame)

        # ── Keyboard input ────────────────────────────────────────────────────
        key = cv2.waitKey(1) & 0xFF

        if key == ord("q") or key == 27:   # Q or Escape → quit
            print("[Chanakya] Shutting down…")
            break

        elif key == ord("r"):              # R → re-authenticate
            print("[Chanakya] Re-authenticating Spotify…")
            spotify.disconnect()
            if os.path.exists(".spotify_cache"):
                os.remove(".spotify_cache")
            spotify = SpotifyController()
            spotify_ok = spotify.connect()

        elif key == ord("s"):              # S → force state refresh
            import threading
            threading.Thread(target=spotify._fetch_state, daemon=True).start()

    # ── Cleanup ───────────────────────────────────────────────────────────────
    cap.release()
    cv2.destroyAllWindows()
    gesture_engine.release()
    spotify.disconnect()
    print("[Chanakya] Goodbye.")


if __name__ == "__main__":
    main()
