# Chanakya – AI Hand Gesture Spotify Controller

> *"Knowledge is the supreme power. Wisdom, strategy, and intelligence – these are the true weapons of the master."* — Chanakya

**Chanakya** is a Python desktop application that controls Spotify entirely through **hand gestures** captured by your webcam. No mouse, no keyboard — just pure intelligence meeting art.

Built with **Computer Vision** (OpenCV), **AI hand tracking** (MediaPipe), and the **Spotify Web API** (spotipy), Chanakya delivers real-time gesture recognition at 30+ FPS with a futuristic dark HUD.

---

## Features

| Feature | Details |
|---|---|
| ✌ Play / Pause | Peace sign (V gesture) |
| ✋ Volume Up | Open palm – all 5 fingers extended |
| ✊ Volume Down | Closed fist |
| 👍 Like Song | Thumbs up |
| 👎 Unlike Song | Thumbs down |
| 🤙 Toggle Shuffle | Shaka / Call Me |
| ➡ Next Track | Swipe right (index finger pointing) |
| ⬅ Previous Track | Swipe left (index finger pointing) |
| 🎨 Futuristic HUD | Dark theme, gold accents, live album art |
| 📊 Confidence Score | Real-time gesture confidence bar |
| ⏱ Cooldown System | Prevents accidental double-triggers |

---

## Setup

### 1 · Prerequisites

- Python 3.9 – 3.12
- A webcam
- Spotify Premium account (required for playback control via API)
- Spotify open on any device (desktop, web, or mobile)

### 2 · Install dependencies

```bash
cd Chanakya
pip install -r requirements.txt
```

### 3 · Create a Spotify Developer App

1. Go to **https://developer.spotify.com/dashboard**
2. Log in → **Create app**
3. App name: `Chanakya` (or anything)
4. In **Redirect URIs**, add: `http://127.0.0.1:8888/callback`
5. Save → copy **Client ID** and **Client Secret**

### 4 · Configure credentials

Copy `.env.example` → `.env` and fill in your values:

```env
SPOTIFY_CLIENT_ID=paste_your_client_id_here
SPOTIFY_CLIENT_SECRET=paste_your_client_secret_here
```

### 5 · Run

```bash
python main.py
```

On first run, your browser will open for Spotify login. Authorise the app → the token is cached locally (`.spotify_cache`) so you won't be asked again.

---

## Gesture Reference

| Hand Shape | Gesture | Command |
|---|---|---|
| ✌ Index + middle up, rest down | Peace Sign | **Play / Pause** |
| ✋ All 5 fingers extended | Open Palm | **Volume Up** |
| ✊ All fingers curled | Closed Fist | **Volume Down** |
| 👍 Thumb up, rest curled | Thumbs Up | **Like Song** |
| 👎 Thumb down, rest curled | Thumbs Down | **Unlike Song** |
| 🤙 Thumb + pinky up, rest down | Shaka | **Toggle Shuffle** |
| ☝ Index pointing + wrist moves right | Swipe Right | **Next Track** |
| ☝ Index pointing + wrist moves left | Swipe Left | **Previous Track** |

**Tips for best recognition:**
- Keep your hand **30–60 cm** from the camera
- Ensure **good lighting** (front-lit, avoid backlight)
- Hold each gesture **steady for ~0.5 seconds** before it triggers
- One hand at a time

---

## Hotkeys

| Key | Action |
|---|---|
| `Q` / `ESC` | Quit Chanakya |
| `R` | Re-authenticate Spotify (re-opens browser) |
| `S` | Force Spotify state refresh |

---

## Architecture

```
Chanakya/
├── main.py              ← Entry point & main loop
├── gesture_engine.py    ← MediaPipe hand detection + gesture classification
├── spotify_controller.py← Spotify API wrapper with background polling
├── ui_renderer.py       ← OpenCV HUD drawing engine
├── config.py            ← All constants, colors, gesture definitions
├── utils.py             ← CooldownTimer, FPSCounter, SwipeDetector, etc.
├── requirements.txt     ← Python dependencies
├── .env.example         ← Credentials template
└── .env                 ← Your credentials (DO NOT commit to git)
```

---

## Tech Stack

| Technology | Role |
|---|---|
| Python 3.10+ | Core language |
| OpenCV 4.9 | Camera capture, UI rendering |
| MediaPipe 0.10 | Real-time 21-landmark hand detection |
| spotipy 2.23 | Spotify Web API client |
| python-dotenv | Secure credential loading |
| NumPy | Landmark mathematics |
| Pillow | Album art decoding |
| requests | Album art HTTP fetch |

---

## Troubleshooting

**"SPOTIFY OFF" in the HUD**
→ Check your `.env` has the correct `CLIENT_ID` and `CLIENT_SECRET`.
→ Make sure `http://127.0.0.1:8888/callback` is added in your Spotify Dashboard app settings.

**"No active device"**
→ Open Spotify on your computer or phone and start playing something first.

**Camera not opening**
→ Change `CAMERA_INDEX = 0` to `1` in `config.py` if you have multiple cameras.

**Gestures not detecting well**
→ Improve lighting. Keep hand clearly visible. Lower `GESTURE_CONFIDENCE_THRESHOLD` in `config.py` from `0.75` to `0.65` if needed.

---

## License

MIT License — free to use, modify, and distribute.

---

*"A man is born alone and dies alone; and he experiences the good and bad consequences of his karma alone; and he goes alone to hell or the Supreme abode."*
— Chanakya
