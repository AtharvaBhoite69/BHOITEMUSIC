"""
Chanakya – Spotify Controller
===============================
Thread-safe Spotify playback controller with background state polling.
Uses spotipy (Authorization Code Flow) to connect to the Spotify Web API.

On first launch the user's browser will open for OAuth login.
The token is cached in .spotify_cache so subsequent runs need no re-login.
"""

import os
import io
import threading
import time
import traceback
from typing import Optional

import numpy as np
import requests
from PIL import Image
import spotipy
from spotipy.oauth2 import SpotifyOAuth
from dotenv import load_dotenv

import config
from utils import fmt_ms, clamp

load_dotenv()


# ─── Track Info ───────────────────────────────────────────────────────────────

class TrackInfo:
    """Snapshot of the current Spotify playback state."""

    def __init__(self):
        self.title:        str                  = "Not Connected"
        self.artist:       str                  = "---"
        self.album:        str                  = ""
        self.album_art:    Optional[np.ndarray] = None   # OpenCV BGR 96×96
        self.duration_ms:  int                  = 0
        self.progress_ms:  int                  = 0
        self.is_playing:   bool                 = False
        self.is_shuffled:  bool                 = False
        self.volume:       int                  = 50
        self.is_liked:     bool                 = False
        self.device_name:  str                  = ""
        self.track_id:     str                  = ""
        self._art_url_cache: str                = ""
        self.album_art_url: str                 = ""
        self.queue:        list                 = []

    @property
    def progress_frac(self) -> float:
        if self.duration_ms <= 0:
            return 0.0
        return clamp(self.progress_ms / self.duration_ms, 0.0, 1.0)

    def progress_str(self) -> str:
        return f"{fmt_ms(self.progress_ms)} / {fmt_ms(self.duration_ms)}"


# ─── Controller ───────────────────────────────────────────────────────────────

class SpotifyController:
    """
    All Spotify interactions happen here.
    Background thread polls /currently-playing every SPOTIFY_POLL_INTERVAL seconds.
    All public methods are safe to call from the main loop.
    """

    def __init__(self):
        self._sp:         Optional[spotipy.Spotify] = None
        self._track       = TrackInfo()
        self._lock        = threading.Lock()
        self._poll_thread: Optional[threading.Thread] = None
        self._running     = False
        self._connected   = False
        self.last_error   = ""
        self._art_cache: dict = {}    # url → np.ndarray

    # ── Connection ────────────────────────────────────────────────────────────

    def connect(self) -> bool:
        """
        Initialise OAuth and verify connection.
        If it fails, start the background poller thread anyway to retry.
        """
        client_id     = os.getenv("SPOTIFY_CLIENT_ID", "").strip()
        client_secret = os.getenv("SPOTIFY_CLIENT_SECRET", "").strip()

        if not client_id or client_id == "your_client_id_here":
            self.last_error = (
                "Missing credentials!\n"
                "Edit Chanakya/.env and add your Spotify CLIENT_ID and CLIENT_SECRET.\n"
                "See .env.example for instructions."
            )
            return False

        try:
            auth = SpotifyOAuth(
                client_id=client_id,
                client_secret=client_secret,
                redirect_uri=config.SPOTIFY_REDIRECT_URI,
                scope=config.SPOTIFY_SCOPE,
                cache_path=".spotify_cache",
                open_browser=True,
            )
            self._sp = spotipy.Spotify(
                auth_manager=auth,
                requests_timeout=8,
                retries=0,
                status_retries=0
            )
        except Exception as exc:
            self.last_error = f"Spotify init error: {exc}"
            return False

        # Start the background thread
        self._running = True
        if not self._poll_thread or not self._poll_thread.is_alive():
            self._poll_thread = threading.Thread(
                target=self._poll_loop, daemon=True, name="SpotifyPoller"
            )
            self._poll_thread.start()

        # Try initial validation
        try:
            user = self._sp.current_user()
            print(f"[Bhoite] OK Spotify connected - {user['display_name']}")
            self._connected = True
            self.last_error = ""
            return True
        except spotipy.exceptions.SpotifyException as exc:
            self._connected = False
            if exc.http_status == 429:
                self.last_error = "Spotify rate limit hit (429). Retrying in background..."
                print(f"[Bhoite] Spotify 429 Rate Limit hit. Retrying in background.")
            else:
                self.last_error = f"Spotify connect error: {exc}"
                print(f"[Bhoite] Spotify connection exception: {exc}")
            return False
        except Exception as exc:
            self._connected = False
            self.last_error = f"Spotify connect error: {exc}"
            print(f"[Bhoite] Spotify connection exception: {exc}")
            return False

    def disconnect(self):
        self._running = False

    @property
    def is_connected(self) -> bool:
        return self._connected

    # ── Track State (thread-safe read) ────────────────────────────────────────

    @property
    def track(self) -> TrackInfo:
        with self._lock:
            return self._track

    # ── Playback Commands ─────────────────────────────────────────────────────

    def play_pause(self):
        self._safe_call(self._do_play_pause)

    def play(self):
        self._safe_call(lambda: self._sp.start_playback())
        with self._lock:
            self._track.is_playing = True

    def pause(self):
        self._safe_call(lambda: self._sp.pause_playback())
        with self._lock:
            self._track.is_playing = False

    def next_track(self):
        self._safe_call(lambda: self._sp.next_track())

    def prev_track(self):
        self._safe_call(lambda: self._sp.previous_track())

    def volume_up(self):
        self._safe_call(self._do_volume_up)

    def volume_down(self):
        self._safe_call(self._do_volume_down)

    def set_volume(self, level: int):
        """Set volume to a specific value (0-100)."""
        def _set_vol():
            self._sp.volume(level)
            with self._lock:
                self._track.volume = level
        self._safe_call(_set_vol)

    def toggle_shuffle(self):
        self._safe_call(self._do_shuffle)

    def like_song(self):
        self._safe_call(self._do_like)

    def unlike_song(self):
        self._safe_call(self._do_unlike)

    # ── Internal command helpers ──────────────────────────────────────────────

    def _do_play_pause(self):
        with self._lock:
            playing = self._track.is_playing
        if playing:
            self._sp.pause_playback()
        else:
            self._sp.start_playback()

    def _do_volume_up(self):
        with self._lock:
            vol = self._track.volume
        new_vol = clamp(vol + config.VOLUME_STEP, 0, 100)
        self._sp.volume(new_vol)
        with self._lock:
            self._track.volume = new_vol

    def _do_volume_down(self):
        with self._lock:
            vol = self._track.volume
        new_vol = clamp(vol - config.VOLUME_STEP, 0, 100)
        self._sp.volume(new_vol)
        with self._lock:
            self._track.volume = new_vol

    def _do_shuffle(self):
        with self._lock:
            current = self._track.is_shuffled
        self._sp.shuffle(not current)
        with self._lock:
            self._track.is_shuffled = not current

    def _do_like(self):
        with self._lock:
            tid = self._track.track_id
        if tid:
            self._sp.current_user_saved_tracks_add([tid])
            with self._lock:
                self._track.is_liked = True

    def _do_unlike(self):
        with self._lock:
            tid = self._track.track_id
        if tid:
            self._sp.current_user_saved_tracks_delete([tid])
            with self._lock:
                self._track.is_liked = False

    def _safe_call(self, fn):
        """Execute a Spotify call; swallow and log any exception."""
        if not self._sp:
            return
        try:
            fn()
            # Force immediate poll refresh
            threading.Thread(target=self._fetch_state, daemon=True).start()
        except spotipy.SpotifyException as exc:
            self.last_error = str(exc)
            print(f"[Chanakya] Spotify error: {exc}")
        except Exception as exc:
            self.last_error = str(exc)
            print(f"[Chanakya] Unexpected error: {exc}")

    # ── Background Polling ────────────────────────────────────────────────────

    def _poll_loop(self):
        while self._running:
            if not self._connected:
                self._try_reconnect()
                if not self._connected:
                    time.sleep(15)
                    continue
            self._fetch_state()
            time.sleep(config.SPOTIFY_POLL_INTERVAL)

    def _try_reconnect(self):
        if not self._sp:
            return
        try:
            user = self._sp.current_user()
            print(f"[Bhoite] OK Spotify reconnected in background - {user['display_name']}")
            self._connected = True
            self.last_error = ""
        except spotipy.exceptions.SpotifyException as exc:
            self._connected = False
            if exc.http_status == 429:
                self.last_error = "Spotify rate limit hit (429). Retrying in background..."
            else:
                self.last_error = f"Spotify reconnect error: {exc.msg if hasattr(exc, 'msg') else str(exc)}"
        except Exception as exc:
            self._connected = False
            self.last_error = f"Spotify reconnect error: {exc}"

    def _fetch_state(self):
        """Fetch current playback state and update TrackInfo."""
        if not self._sp:
            return
        try:
            pb = self._sp.current_playback()
            if not pb or not pb.get("item"):
                with self._lock:
                    self._track.title      = "Nothing Playing"
                    self._track.artist     = "Open Spotify and play a song"
                    self._track.is_playing = False
                    self._track.album_art_url = ""
                    self._track.queue      = []
                return

            item    = pb["item"]
            tid     = item["id"]
            art_url = ""
            if item.get("album", {}).get("images"):
                art_url = item["album"]["images"][-1]["url"]  # smallest image

            # Fetch album art (cached)
            art_img = self._fetch_art(art_url, tid)

            # Check liked status
            liked = False
            try:
                result = self._sp.current_user_saved_tracks_contains([tid])
                liked = result[0] if result else False
            except Exception:
                pass

            device_name = pb.get("device", {}).get("name", "")

            # Fetch queue
            queue_data = []
            try:
                q = self._sp.queue()
                if q and "queue" in q:
                    for track in q["queue"][:5]:
                        q_title = track.get("name", "")
                        q_artist = ", ".join(a["name"] for a in track.get("artists", []))
                        q_art = ""
                        if track.get("album", {}).get("images"):
                            q_art = track["album"]["images"][-1]["url"]
                        queue_data.append({
                            "title": q_title,
                            "artist": q_artist,
                            "album_art": q_art
                        })
            except Exception:
                # Fallback to direct GET call if queue() is not defined
                try:
                    q = self._sp._get("me/player/queue")
                    if q and "queue" in q:
                        for track in q["queue"][:5]:
                            q_title = track.get("name", "")
                            q_artist = ", ".join(a["name"] for a in track.get("artists", []))
                            q_art = ""
                            if track.get("album", {}).get("images"):
                                q_art = track["album"]["images"][-1]["url"]
                            queue_data.append({
                                "title": q_title,
                                "artist": q_artist,
                                "album_art": q_art
                            })
                except Exception:
                    pass

            art_url_large = ""
            if item.get("album", {}).get("images"):
                art_url_large = item["album"]["images"][0]["url"]

            with self._lock:
                self._track.title        = item["name"]
                self._track.artist       = ", ".join(a["name"] for a in item["artists"])
                self._track.album        = item.get("album", {}).get("name", "")
                self._track.album_art    = art_img
                self._track.album_art_url = art_url_large
                self._track.duration_ms  = item["duration_ms"]
                self._track.progress_ms  = pb.get("progress_ms", 0)
                self._track.is_playing   = pb.get("is_playing", False)
                self._track.is_shuffled  = pb.get("shuffle_state", False)
                self._track.volume       = pb.get("device", {}).get("volume_percent", 50) or 50
                self._track.is_liked     = liked
                self._track.track_id     = tid
                self._track.device_name  = device_name
                self._track.queue        = queue_data

        except spotipy.exceptions.SpotifyException as exc:
            if exc.http_status == 429:
                self.last_error = "Spotify rate limit hit (429). Retrying in 30s..."
                print(f"[Bhoite] Spotify 429 Rate Limit hit. Poller backing off for 30s.")
                time.sleep(30)
            elif exc.http_status in (401, 403):
                self._connected = False
                self.last_error = "Auth session expired. Reconnecting..."
                print(f"[Bhoite] Spotify Auth Error {exc.http_status}. Reconnecting.")
            else:
                self.last_error = str(exc)
                print(f"[Bhoite] Spotify Poll Exception: {exc}")
        except Exception as exc:
            self.last_error = str(exc)
            print(f"[Bhoite] Poll error: {exc}")

    def _fetch_art(self, url: str, track_id: str) -> Optional[np.ndarray]:
        """Download and cache album art as 96×96 BGR ndarray."""
        if not url:
            return None
        if track_id in self._art_cache:
            return self._art_cache[track_id]
        try:
            resp = requests.get(url, timeout=4)
            img  = Image.open(io.BytesIO(resp.content)).convert("RGB")
            img  = img.resize((96, 96), Image.LANCZOS)
            bgr  = np.array(img)[:, :, ::-1]   # RGB → BGR
            self._art_cache[track_id] = bgr
            return bgr
        except Exception:
            return None
