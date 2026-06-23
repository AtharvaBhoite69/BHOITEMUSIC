import { FilesetResolver, HandLandmarker } from "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.8/vision_bundle.mjs";

// ─── PKCE Auth Helper Functions ───────────────────────────────────────────────

function generateRandomString(length) {
  const possible = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';
  const values = crypto.getRandomValues(new Uint8Array(length));
  return Array.from(values, x => possible[x % possible.length]).join('');
}

async function sha256(plain) {
  const encoder = new TextEncoder();
  const data = encoder.encode(plain);
  return window.crypto.subtle.digest('SHA-256', data);
}

function base64urlencode(buffer) {
  return btoa(String.fromCharCode.apply(null, new Uint8Array(buffer)))
    .replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

async function generateCodeChallenge(codeVerifier) {
  const hashed = await sha256(codeVerifier);
  return base64urlencode(hashed);
}


// ─── Spotify PKCE Authenticator ──────────────────────────────────────────────

const SPOTIFY_CLIENT_ID = "651c3fc1ce6242a394e729d5d8eff216";

class SpotifyAuth {
  constructor(clientId) {
    this.clientId = clientId;
    this.redirectUri = window.location.origin + window.location.pathname;
    this.scopes = [
      'user-read-playback-state',
      'user-modify-playback-state',
      'user-read-currently-playing',
      'user-library-modify',
      'user-library-read'
    ].join(' ');
  }

  async login() {
    const verifier = generateRandomString(64);
    const challenge = await generateCodeChallenge(verifier);
    localStorage.setItem('spotify_verifier', verifier);
    const params = new URLSearchParams({
      response_type: 'code',
      client_id: this.clientId,
      scope: this.scopes,
      redirect_uri: this.redirectUri,
      code_challenge_method: 'S256',
      code_challenge: challenge
    });
    window.location.href = 'https://accounts.spotify.com/authorize?' + params.toString();
  }

  async handleCallback() {
    const urlParams = new URLSearchParams(window.location.search);
    const code = urlParams.get('code');
    if (!code) return false;
    const verifier = localStorage.getItem('spotify_verifier');
    const body = new URLSearchParams({
      client_id: this.clientId,
      grant_type: 'authorization_code',
      code: code,
      redirect_uri: this.redirectUri,
      code_verifier: verifier
    });
    try {
      const response = await fetch('https://accounts.spotify.com/api/token', {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: body
      });
      if (!response.ok) throw new Error('Token exchange failed');
      const data = await response.json();
      this.saveTokens(data);
      window.history.pushState({}, document.title, window.location.pathname);
      return true;
    } catch (err) {
      console.error('[Bhoite] Error exchanging auth code:', err);
      return false;
    }
  }

  saveTokens(data) {
    localStorage.setItem('spotify_access_token', data.access_token);
    if (data.refresh_token) localStorage.setItem('spotify_refresh_token', data.refresh_token);
    localStorage.setItem('spotify_token_expiry', (Date.now() + data.expires_in * 1000).toString());
  }

  get accessToken() { return localStorage.getItem('spotify_access_token'); }
  get refreshToken() { return localStorage.getItem('spotify_refresh_token'); }
  get isTokenExpired() {
    const expiry = localStorage.getItem('spotify_token_expiry');
    return !expiry || Date.now() > parseInt(expiry);
  }

  async getValidToken() {
    if (!this.accessToken) return null;
    if (this.isTokenExpired) {
      const refreshed = await this.refreshAccessToken();
      if (!refreshed) {
        localStorage.removeItem('spotify_access_token');
        localStorage.removeItem('spotify_refresh_token');
        localStorage.removeItem('spotify_token_expiry');
        return null;
      }
    }
    return this.accessToken;
  }

  async refreshAccessToken() {
    const rToken = this.refreshToken;
    if (!rToken) return false;
    const body = new URLSearchParams({
      grant_type: 'refresh_token',
      refresh_token: rToken,
      client_id: this.clientId
    });
    try {
      const response = await fetch('https://accounts.spotify.com/api/token', {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: body
      });
      if (!response.ok) throw new Error('Refresh failed');
      const data = await response.json();
      this.saveTokens(data);
      return true;
    } catch (err) {
      console.error('[Bhoite] Failed to refresh token:', err);
      return false;
    }
  }

  logout() {
    localStorage.removeItem('spotify_access_token');
    localStorage.removeItem('spotify_refresh_token');
    localStorage.removeItem('spotify_token_expiry');
    window.location.reload();
  }
}


// ─── Gesture Classifier Engine ───────────────────────────────────────────────
// Landmark indices (MediaPipe 21-point hand model)
const WRIST = 0;
const THUMB_CMC = 1, THUMB_MCP = 2, THUMB_IP = 3, THUMB_TIP = 4;
const INDEX_MCP = 5, INDEX_PIP = 6, INDEX_DIP = 7, INDEX_TIP = 8;
const MIDDLE_MCP = 9, MIDDLE_PIP = 10, MIDDLE_DIP = 11, MIDDLE_TIP = 12;
const RING_MCP = 13, RING_PIP = 14, RING_DIP = 15, RING_TIP = 16;
const PINKY_MCP = 17, PINKY_PIP = 18, PINKY_DIP = 19, PINKY_TIP = 20;

const GESTURE_METADATA = {
  "PLAY_PAUSE":    { label: "Play / Pause",   hint: "Peace Sign ✌",          cooldown: 1500 },
  "NEXT_TRACK":    { label: "Next Track",     hint: "Point Right →",          cooldown: 2000 },
  "PREV_TRACK":    { label: "Prev Track",     hint: "Point Left ←",           cooldown: 2000 },
  "VOLUME_UP":     { label: "Volume Up",      hint: "Open Hand 🖐",           cooldown: 800  },
  "VOLUME_DOWN":   { label: "Volume Down",    hint: "Pinch 🤏",               cooldown: 800  },
  "TOGGLE_SHUFFLE":{ label: "Shuffle",        hint: "Shaka 🤙",               cooldown: 2000 },
  "LIKE_SONG":     { label: "Like Song",      hint: "Thumbs Up 👍",           cooldown: 2000 },
  "UNLIKE_SONG":   { label: "Unlike Song",    hint: "Thumbs Down 👎",         cooldown: 2000 },
  "NONE":          { label: "No Gesture",     hint: "---",                    cooldown: 0    }
};

class GestureClassifier {

  // Handedness-independent finger detection using only Y-axis and distances.
  // This works regardless of which hand or camera mirroring state.
  getFingers(lm) {
    // Fingers: tip is "up" when tip Y is above (smaller than) the PIP joint Y
    const index  = lm[INDEX_TIP].y  < lm[INDEX_PIP].y;
    const middle = lm[MIDDLE_TIP].y < lm[MIDDLE_PIP].y;
    const ring   = lm[RING_TIP].y   < lm[RING_PIP].y;
    const pinky  = lm[PINKY_TIP].y  < lm[PINKY_PIP].y;

    // Thumb: "extended" when tip is far from INDEX_MCP (palm center)
    // This is handedness-independent and works for both hands
    const tdx = lm[THUMB_TIP].x - lm[INDEX_MCP].x;
    const tdy = lm[THUMB_TIP].y - lm[INDEX_MCP].y;
    const thumbDist = Math.sqrt(tdx*tdx + tdy*tdy);
    const thumb = thumbDist > 0.15;

    return { thumb, index, middle, ring, pinky, thumbDist };
  }

  classify(lm) {
    const f = this.getFingers(lm);
    const candidates = [];

    // --- Pinch: thumb+index tips very close → Volume Down (check FIRST, highest priority)
    {
      const dx = lm[THUMB_TIP].x - lm[INDEX_TIP].x;
      const dy = lm[THUMB_TIP].y - lm[INDEX_TIP].y;
      const dist = Math.sqrt(dx*dx + dy*dy);
      if (dist < 0.07) {
        const s = dist < 0.03 ? 0.95 : dist < 0.05 ? 0.87 : 0.77;
        candidates.push({ gesture: "VOLUME_DOWN", score: s });
      }
    }

    // --- Open hand (all 4 fingers up) → Volume Up
    {
      let s = 0;
      if (f.index)  s += 0.25;
      if (f.middle) s += 0.25;
      if (f.ring)   s += 0.25;
      if (f.pinky)  s += 0.25;
      if (s >= 0.75) candidates.push({ gesture: "VOLUME_UP", score: s });
    }

    // --- Peace sign: index+middle up, ring+pinky down → Play/Pause
    {
      let s = 0;
      if (f.index)   s += 0.35;
      if (f.middle)  s += 0.35;
      if (!f.ring)   s += 0.15;
      if (!f.pinky)  s += 0.15;
      if (s >= 0.65) candidates.push({ gesture: "PLAY_PAUSE", score: s });
    }

    // --- Thumbs Up: thumb tip well above wrist, all 4 fingers curled
    {
      const thumbAboveWrist = lm[WRIST].y - lm[THUMB_TIP].y; // positive = above
      let s = 0;
      if (thumbAboveWrist > 0.05) s += 0.40;
      if (!f.index)  s += 0.15;
      if (!f.middle) s += 0.15;
      if (!f.ring)   s += 0.15;
      if (!f.pinky)  s += 0.15;
      if (s >= 0.65) candidates.push({ gesture: "LIKE_SONG", score: s });
    }

    // --- Thumbs Down: thumb tip well below wrist, all 4 fingers curled
    {
      const thumbBelowWrist = lm[THUMB_TIP].y - lm[WRIST].y; // positive = below
      let s = 0;
      if (thumbBelowWrist > 0.05) s += 0.40;
      if (!f.index)  s += 0.15;
      if (!f.middle) s += 0.15;
      if (!f.ring)   s += 0.15;
      if (!f.pinky)  s += 0.15;
      if (s >= 0.65) candidates.push({ gesture: "UNLIKE_SONG", score: s });
    }

    // --- Shaka: only index+middle+ring curled, thumb+pinky extended
    {
      let s = 0;
      if (f.thumb)   s += 0.35;
      if (f.pinky)   s += 0.35;
      if (!f.index)  s += 0.10;
      if (!f.middle) s += 0.10;
      if (!f.ring)   s += 0.10;
      if (s >= 0.65) candidates.push({ gesture: "TOGGLE_SHUFFLE", score: s });
    }

    // --- Point Right: only index up, tip X > MCP X by significant amount
    {
      if (f.index && !f.middle && !f.ring && !f.pinky) {
        const dx = lm[INDEX_TIP].x - lm[INDEX_MCP].x;
        if (dx > 0.09)      candidates.push({ gesture: "NEXT_TRACK", score: 0.85 });
        else if (dx > 0.06) candidates.push({ gesture: "NEXT_TRACK", score: 0.75 });
      }
    }

    // --- Point Left: only index up, tip X < MCP X by significant amount
    {
      if (f.index && !f.middle && !f.ring && !f.pinky) {
        const dx = lm[INDEX_MCP].x - lm[INDEX_TIP].x;
        if (dx > 0.09)      candidates.push({ gesture: "PREV_TRACK", score: 0.85 });
        else if (dx > 0.06) candidates.push({ gesture: "PREV_TRACK", score: 0.75 });
      }
    }

    if (candidates.length === 0) return { gesture: "NONE", confidence: 0, fingers: f };
    candidates.sort((a, b) => b.score - a.score);
    return { gesture: candidates[0].gesture, confidence: candidates[0].score, fingers: f };
  }
}


// ─── Main Controller Core ────────────────────────────────────────────────────

class Controller {
  constructor() {
    this.auth = new SpotifyAuth(SPOTIFY_CLIENT_ID);
    this.classifier = new GestureClassifier();

    this.webcam    = document.getElementById('webcam');
    this.canvas    = document.getElementById('cam-canvas');
    this.ctx       = this.canvas.getContext('2d');
    this.errBanner = document.getElementById('err');

    // Gesture stabilization: 2 frames minimum for fast response
    this.requiredStableFrames = 2;
    this.gestureHistory = [];
    this.cooldowns = {};

    // State
    this.handLandmarker    = null;
    this.currentTrack      = null;
    this.isPlaying         = false;
    this.isLiked           = false;
    this.currentVolume     = 50;
    this.lastFrameTime     = performance.now();
    this.fpsHistory        = [];
    this.smoothedConfidence = 0;
    this.isShuffled        = false;

    // Flash overlay state
    this.flashActive  = false;
    this.flashLabel   = "";
    this.flashEndTime = 0;

    // Debug: last gesture seen (for display even without stability)
    this.lastRawGesture = "NONE";
    this.lastRawConf    = 0;

    this.bindEvents();
  }

  async init() {
    console.log("[Bhoite] Initializing...");
    const hasCallback = await this.auth.handleCallback();
    const token = await this.auth.getValidToken();
    this.updateSpotifyChip(token);

    await this.initHandTracker();
    await this.initWebcam();

    if (token) {
      this.pollSpotify();
      setInterval(() => this.pollSpotify(), 4000);
    } else {
      this.showConnectionOverlay();
    }
  }

  updateSpotifyChip(token) {
    const sd = document.getElementById('sp-dot');
    const sl = document.getElementById('sp-lbl');
    if (token) {
      sd.className = 'dot dg';
      sl.textContent = 'Spotify ON';
      this.errBanner.classList.remove('on');
    } else {
      sd.className = 'dot dr';
      sl.textContent = 'Setup Spotify';
      sd.parentElement.style.cursor = 'pointer';
      sd.parentElement.onclick = () => this.auth.login();
    }
  }

  showConnectionOverlay() {
    const title  = document.getElementById('player-title');
    const artist = document.getElementById('player-artist');
    title.textContent = 'Spotify Not Connected';
    artist.innerHTML = '<a href="#" id="auth-link" style="color:var(--accent);text-decoration:underline;">Click here to connect Spotify</a>';
    const authLink = document.getElementById('auth-link');
    if (authLink) authLink.addEventListener('click', e => { e.preventDefault(); this.auth.login(); });
  }

  // ─── Hand Landmarker Setup ─────────────────────────────────────────────────

  async initHandTracker() {
    try {
      console.log("[Bhoite] Loading MediaPipe...");
      const vision = await FilesetResolver.forVisionTasks(
        "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.8/wasm"
      );
      try {
        console.log("[Bhoite] Trying Google CDN for hand landmarker model...");
        this.handLandmarker = await HandLandmarker.createFromOptions(vision, {
          baseOptions: {
            modelAssetPath: "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
          },
          runningMode: "VIDEO",
          numHands: 1,
          minHandDetectionConfidence: 0.3,
          minHandPresenceConfidence: 0.3,
          minTrackingConfidence: 0.3
        });
      } catch (cdnErr) {
        console.warn("[Bhoite] CDN model load failed, trying local fallback:", cdnErr);
        this.handLandmarker = await HandLandmarker.createFromOptions(vision, {
          baseOptions: {
            modelAssetPath: "static/hand_landmarker.task"
          },
          runningMode: "VIDEO",
          numHands: 1,
          minHandDetectionConfidence: 0.3,
          minHandPresenceConfidence: 0.3,
          minTrackingConfidence: 0.3
        });
      }
      console.log("[Bhoite] ✓ MediaPipe Hand Landmarker loaded successfully.");
      // Show green indicator once model is loaded
      document.getElementById('fps-v').textContent = 'OK';

    } catch (err) {
      console.error("[Bhoite] MediaPipe load failed entirely:", err);
      this.showError("Gesture engine failed to load: " + err.message);
    }
  }

  // ─── Webcam Setup ──────────────────────────────────────────────────────────

  async initWebcam() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: 640, height: 480, facingMode: "user" },
        audio: false
      });
      this.webcam.srcObject = stream;
      await new Promise(resolve => {
        this.webcam.onloadeddata = resolve;
      });
      this.canvas.width  = this.webcam.videoWidth  || 640;
      this.canvas.height = this.webcam.videoHeight || 480;
      console.log(`[Bhoite] ✓ Camera started ${this.canvas.width}x${this.canvas.height}`);
      // Use rAF timestamp directly
      requestAnimationFrame((t) => this.videoProcessingLoop(t));

    } catch (err) {
      console.error("[Bhoite] Camera error:", err);
      this.showError("Camera blocked. Allow camera permissions and reload.");
    }
  }

  // ─── Main Video Loop ───────────────────────────────────────────────────────

  videoProcessingLoop(rafTimestamp) {
    // Use rAF timestamp (avoids duplicate timestamp issue with MediaPipe VIDEO mode)
    const now = rafTimestamp || performance.now();

    if (!this.webcam || this.webcam.readyState < 2 || this.webcam.paused) {
      requestAnimationFrame((t) => this.videoProcessingLoop(t));
      return;
    }

    let gestureResult = { gesture: "NONE", rawGesture: "NONE", confidence: 0 };

    if (this.handLandmarker) {
      try {
        // Clear canvas, draw mirrored camera feed first
        this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
        this.ctx.save();
        this.ctx.translate(this.canvas.width, 0);
        this.ctx.scale(-1, 1);
        this.ctx.drawImage(this.webcam, 0, 0, this.canvas.width, this.canvas.height);
        this.ctx.restore();

        // Run detection on the raw video feed (NOT the canvas — canvas has transforms applied)
        const results = this.handLandmarker.detectForVideo(this.webcam, now);

        const handDetected = results && results.handLandmarks && results.handLandmarks.length > 0;

        // Draw hand status indicator (top-left corner of canvas)
        this.drawHandStatus(handDetected);

        if (handDetected) {
          const landmarks = results.handLandmarks[0];

          // Classify: no handedness needed, purely y-axis + distance based
          const rawResult = this.classifier.classify(landmarks);
          this.lastRawGesture = rawResult.gesture;
          this.lastRawConf    = rawResult.confidence;
          this.lastFingers    = rawResult.fingers;

          // Update gesture history for stability (2 frames)
          this.gestureHistory.push(rawResult.gesture);
          if (this.gestureHistory.length > this.requiredStableFrames) this.gestureHistory.shift();

          let stableGesture = "NONE";
          if (this.gestureHistory.length === this.requiredStableFrames) {
            const first = this.gestureHistory[0];
            if (this.gestureHistory.every(g => g === first)) stableGesture = first;
          }

          if (stableGesture !== "NONE") this.dispatchGesture(stableGesture);

          // Smooth confidence
          const targetConf = rawResult.gesture !== "NONE" ? rawResult.confidence : 0;
          this.smoothedConfidence += (targetConf - this.smoothedConfidence) * 0.25;

          gestureResult = {
            gesture: stableGesture,
            rawGesture: rawResult.gesture,
            confidence: this.smoothedConfidence
          };

          // Mirror landmarks before drawing — canvas is already flipped, so x must be inverted
          const mirroredLandmarks = landmarks.map(l => ({ x: 1 - l.x, y: l.y, z: l.z }));
          this.drawSkeleton(mirroredLandmarks);
          this.drawBoundingBox(mirroredLandmarks);

          // Debug overlay: show finger states + raw gesture on canvas
          this.drawDebugOverlay(rawResult);
        } else {
          // No hand detected
          this.gestureHistory = [];
          this.smoothedConfidence *= 0.85;
          gestureResult.confidence = this.smoothedConfidence;
        }
      } catch (err) {
        console.error("[Bhoite] Detection error:", err);
        // Show error on canvas
        this.ctx.fillStyle = 'rgba(200,0,0,0.7)';
        this.ctx.font = '14px monospace';
        this.ctx.textAlign = 'left';
        this.ctx.fillText('ERR: ' + err.message, 10, 30);
      }
    }

    // FPS tracking
    const frameTime = performance.now();
    const fps = Math.min(999, Math.round(1000 / Math.max(1, frameTime - this.lastFrameTime)));
    this.lastFrameTime = frameTime;
    this.fpsHistory.push(fps);
    if (this.fpsHistory.length > 20) this.fpsHistory.shift();
    const avgFps = Math.round(this.fpsHistory.reduce((a, b) => a + b, 0) / this.fpsHistory.length);

    this.renderHUD(gestureResult, avgFps);
    requestAnimationFrame((t) => this.videoProcessingLoop(t));
  }

  // ─── Hand Status Indicator ─────────────────────────────────────────────────

  drawHandStatus(detected) {
    const ctx = this.ctx;
    ctx.save();
    ctx.fillStyle = detected ? 'rgba(29,185,84,0.85)' : 'rgba(180,0,0,0.7)';
    ctx.beginPath();
    ctx.roundRect(8, 8, detected ? 130 : 120, 26, 6);
    ctx.fill();
    ctx.fillStyle = '#fff';
    ctx.font = 'bold 12px monospace';
    ctx.textAlign = 'left';
    ctx.fillText(detected ? '✋ HAND DETECTED' : '✋ NO HAND — MOVE CLOSER', 14, 26);
    ctx.restore();
  }

  // ─── Debug Overlay ─────────────────────────────────────────────────────────

  drawDebugOverlay(rawResult) {
    const f = rawResult.fingers;
    if (!f) return;
    const ctx = this.ctx;
    const pad = 10, bh = 20, bw = 40;
    const startX = pad;
    const startY = this.canvas.height - pad - bh;

    // Background pill
    ctx.save();
    ctx.fillStyle = 'rgba(0,0,0,0.55)';
    ctx.beginPath();
    ctx.roundRect(pad - 4, startY - 4, 360, bh + 8, 6);
    ctx.fill();

    // Finger indicators
    const fingers = [
      { label: 'T', val: f.thumb },
      { label: 'I', val: f.index },
      { label: 'M', val: f.middle },
      { label: 'R', val: f.ring },
      { label: 'P', val: f.pinky }
    ];
    fingers.forEach((fg, i) => {
      const x = startX + i * (bw + 4);
      ctx.fillStyle = fg.val ? '#1db954' : '#555';
      ctx.fillRect(x, startY, bw, bh);
      ctx.fillStyle = '#fff';
      ctx.font = 'bold 12px monospace';
      ctx.textAlign = 'center';
      ctx.fillText(fg.label, x + bw/2, startY + 14);
    });

    // Raw gesture label
    ctx.fillStyle = rawResult.gesture !== 'NONE' ? '#d4af37' : '#888';
    ctx.font = 'bold 13px monospace';
    ctx.textAlign = 'left';
    ctx.fillText(`→ ${rawResult.gesture} (${Math.round(rawResult.confidence*100)}%)`, startX + 5*(bw+4) + 8, startY + 14);
    ctx.restore();
  }

  // ─── Skeleton Drawing ──────────────────────────────────────────────────────

  drawSkeleton(landmarks) {
    const connections = [
      [0,1],[1,2],[2,3],[3,4],
      [0,5],[5,6],[6,7],[7,8],
      [5,9],[9,10],[10,11],[11,12],
      [9,13],[13,14],[14,15],[15,16],
      [13,17],[17,18],[18,19],[19,20],
      [0,17]
    ];
    const w = this.canvas.width, h = this.canvas.height;
    this.ctx.strokeStyle = "rgba(212,175,55,0.5)";
    this.ctx.lineWidth = 2.5;
    for (const [s, e] of connections) {
      this.ctx.beginPath();
      this.ctx.moveTo(landmarks[s].x * w, landmarks[s].y * h);
      this.ctx.lineTo(landmarks[e].x * w, landmarks[e].y * h);
      this.ctx.stroke();
    }
    const tips = new Set([4,8,12,16,20]);
    for (let i = 0; i < landmarks.length; i++) {
      const x = landmarks[i].x * w, y = landmarks[i].y * h;
      const r = tips.has(i) ? 7 : 4;
      this.ctx.beginPath();
      this.ctx.arc(x, y, r, 0, Math.PI * 2);
      this.ctx.fillStyle = "rgba(212,175,55,1)";
      this.ctx.fill();
      this.ctx.strokeStyle = "rgba(255,255,255,0.8)";
      this.ctx.lineWidth = 1;
      this.ctx.stroke();
    }
  }

  drawBoundingBox(landmarks) {
    const w = this.canvas.width, h = this.canvas.height;
    const xs = landmarks.map(l => l.x * w);
    const ys = landmarks.map(l => l.y * h);
    const minX = Math.max(0, Math.min(...xs) - 20);
    const maxX = Math.min(w, Math.max(...xs) + 20);
    const minY = Math.max(0, Math.min(...ys) - 20);
    const maxY = Math.min(h, Math.max(...ys) + 20);
    this.ctx.strokeStyle = "rgba(212,175,55,0.7)";
    this.ctx.lineWidth = 2;
    this.ctx.strokeRect(minX, minY, maxX - minX, maxY - minY);
  }

  // ─── HUD Rendering ─────────────────────────────────────────────────────────

  renderHUD(res, fps) {
    document.getElementById('fps-v').textContent  = fps;
    document.getElementById('conf-v').textContent = Math.round(res.confidence * 100) + '%';

    const labelEl   = document.getElementById('gn');
    const hintEl    = document.getElementById('gh');
    const confFill  = document.getElementById('cof');
    // Show raw gesture even before stability so user gets instant feedback
    const displayGesture = res.rawGesture !== 'NONE' ? res.rawGesture : res.gesture;
    const meta      = GESTURE_METADATA[displayGesture] || GESTURE_METADATA["NONE"];
    labelEl.textContent     = meta.label;
    hintEl.textContent      = meta.hint;
    confFill.style.width    = Math.round(res.confidence * 100) + '%';

    document.querySelectorAll('.codex-item').forEach(el => {
      el.classList.toggle('active', el.dataset.g === res.gesture);
    });

    // Flash overlay on canvas
    if (this.flashActive) {
      if (Date.now() > this.flashEndTime) {
        this.flashActive = false;
      } else {
        const elapsed = this.flashEndTime - Date.now();
        const alpha = Math.max(0, (elapsed / 1200) * 0.22);
        this.ctx.save();
        this.ctx.fillStyle = `rgba(30,120,30,${alpha})`;
        this.ctx.fillRect(0, 0, this.canvas.width, this.canvas.height);
        const fontAlpha = Math.max(0, elapsed / 1200);
        this.ctx.fillStyle = `rgba(160,240,160,${fontAlpha})`;
        this.ctx.font = "bold 28px Outfit, sans-serif";
        this.ctx.textAlign = "center";
        this.ctx.fillText(this.flashLabel, this.canvas.width / 2, this.canvas.height / 2);
        this.ctx.restore();
      }
    }
  }

  // ─── Gesture Dispatch ──────────────────────────────────────────────────────

  dispatchGesture(gesture) {
    const now  = Date.now();
    const meta = GESTURE_METADATA[gesture];
    if (!meta) return;
    const lastTrigger = this.cooldowns[gesture] || 0;
    if (now - lastTrigger < meta.cooldown) return;
    this.cooldowns[gesture] = now;
    this.flashActive  = true;
    this.flashLabel   = meta.label;
    this.flashEndTime = now + 1200;
    console.log(`[Bhoite] 🎵 Gesture triggered: ${meta.label}`);
    this.executeSpotifyAction(gesture);
  }

  // ─── Spotify API Actions ───────────────────────────────────────────────────

  async executeSpotifyAction(gesture) {
    const token = await this.auth.getValidToken();
    if (!token) return;
    let url = "", method = "POST";
    switch (gesture) {
      case "PLAY_PAUSE":
        url    = this.isPlaying ? "https://api.spotify.com/v1/me/player/pause" : "https://api.spotify.com/v1/me/player/play";
        method = "PUT"; break;
      case "NEXT_TRACK":  url = "https://api.spotify.com/v1/me/player/next"; break;
      case "PREV_TRACK":  url = "https://api.spotify.com/v1/me/player/previous"; break;
      case "VOLUME_UP":
        this.currentVolume = Math.min(100, this.currentVolume + 10);
        url = `https://api.spotify.com/v1/me/player/volume?volume_percent=${this.currentVolume}`;
        method = "PUT"; this.updateVolumeUI(this.currentVolume); break;
      case "VOLUME_DOWN":
        this.currentVolume = Math.max(0, this.currentVolume - 10);
        url = `https://api.spotify.com/v1/me/player/volume?volume_percent=${this.currentVolume}`;
        method = "PUT"; this.updateVolumeUI(this.currentVolume); break;
      case "TOGGLE_SHUFFLE":
        this.isShuffled = !this.isShuffled;
        url = `https://api.spotify.com/v1/me/player/shuffle?state=${this.isShuffled}`;
        method = "PUT"; break;
      case "LIKE_SONG":
        if (this.currentTrack?.id) { url = `https://api.spotify.com/v1/me/tracks?ids=${this.currentTrack.id}`; method = "PUT"; } break;
      case "UNLIKE_SONG":
        if (this.currentTrack?.id) { url = `https://api.spotify.com/v1/me/tracks?ids=${this.currentTrack.id}`; method = "DELETE"; } break;
    }
    if (!url) return;
    try {
      await fetch(url, { method, headers: { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' } });
      setTimeout(() => this.pollSpotify(), 500);
    } catch (err) {
      console.error("[Bhoite] Spotify action failed:", err);
    }
  }

  // ─── Spotify Polling ───────────────────────────────────────────────────────

  async pollSpotify() {
    const token = await this.auth.getValidToken();
    if (!token) return;
    try {
      const res = await fetch("https://api.spotify.com/v1/me/player", {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.status === 204 || !res.ok) return;
      const data = await res.json();
      if (!data?.item) return;

      this.isPlaying  = data.is_playing;
      this.isShuffled = data.shuffle_state;
      this.currentVolume = data.device?.volume_percent ?? this.currentVolume;
      this.currentTrack = {
        id:     data.item.id,
        name:   data.item.name,
        artist: data.item.artists.map(a => a.name).join(", "),
        album:  data.item.album?.name || "",
        art:    data.item.album?.images?.[0]?.url || "",
        duration: data.item.duration_ms,
        progress: data.progress_ms,
        device: data.device?.name || ""
      };

      this.updatePlayerUI();
      this.updateVolumeUI(this.currentVolume);

      // Progress bar
      const pgf = document.getElementById('pgf');
      const pts = document.getElementById('pts');
      const ptotal = document.getElementById('p-total');
      if (pgf && this.currentTrack.duration) {
        pgf.style.width = (this.currentTrack.progress / this.currentTrack.duration * 100) + '%';
      }
      const fmt = ms => { const s = Math.floor(ms/1000); return `${Math.floor(s/60)}:${String(s%60).padStart(2,'0')}`; };
      if (pts)    pts.textContent    = fmt(this.currentTrack.progress);
      if (ptotal) ptotal.textContent = fmt(this.currentTrack.duration);

      // Device name
      const devEl = document.getElementById('player-device');
      if (devEl) devEl.textContent = this.currentTrack.device ? `▶ ${this.currentTrack.device}` : '';

      // Shuffle button state
      const shuffleBtn = document.getElementById('btn-shuffle');
      if (shuffleBtn) shuffleBtn.classList.toggle('active', this.isShuffled);

    } catch (err) {
      console.error("[Bhoite] Polling error:", err);
    }
  }

  updatePlayerUI() {
    if (!this.currentTrack) return;
    const t = this.currentTrack;
    const titleEl  = document.getElementById('player-title');
    const artistEl = document.getElementById('player-artist');
    const artEl    = document.getElementById('player-art');
    const ppPath   = document.getElementById('playpause-path');
    if (titleEl)  titleEl.textContent  = t.name;
    if (artistEl) artistEl.textContent = t.artist;
    if (artEl && t.art) { artEl.src = t.art; }
    // Update play/pause button icon path
    if (ppPath) ppPath.setAttribute('d', this.isPlaying
      ? 'M6 19h4V5H6v14zm8-14v14h4V5h-4z'   // pause icon
      : 'M8 5v14l11-7z');                      // play icon
    if (t.art) {
      const bg = document.getElementById('backdrop-img');
      if (bg) {
        bg.style.backgroundImage = `url(${t.art})`;
        bg.classList.add('fade-in');
      }
    }
  }

  updateVolumeUI(vol) {
    const sl  = document.getElementById('volume-slider');
    const lbl = document.getElementById('volume-lbl');
    if (sl)  sl.value        = vol;
    if (lbl) lbl.textContent = vol + '%';
  }

  // ─── Event Bindings ────────────────────────────────────────────────────────

  bindEvents() {
    // Wire up player control buttons
    const bind = (id, gesture) => {
      const el = document.getElementById(id);
      if (el) el.addEventListener('click', () => this.dispatchGesture(gesture));
    };
    bind('btn-play-pause', 'PLAY_PAUSE');
    bind('btn-next',       'NEXT_TRACK');
    bind('btn-prev',       'PREV_TRACK');
    bind('btn-shuffle',    'TOGGLE_SHUFFLE');
    bind('btn-like',       'LIKE_SONG');

    // Volume slider
    const volSlider = document.getElementById('volume-slider');
    const volLabel  = document.getElementById('volume-lbl');
    let volTimeout  = null;
    if (volSlider) {
      volSlider.addEventListener('input', e => {
        const val = parseInt(e.target.value);
        if (volLabel) volLabel.textContent = val + '%';
        clearTimeout(volTimeout);
        volTimeout = setTimeout(async () => {
          this.currentVolume = val;
          const token = await this.auth.getValidToken();
          if (token) {
            fetch(`https://api.spotify.com/v1/me/player/volume?volume_percent=${val}`, {
              method: "PUT", headers: { 'Authorization': `Bearer ${token}` }
            });
          }
        }, 300);
      });
    }
  }

  showError(msg) { this.errBanner.textContent = "⚠ " + msg; this.errBanner.classList.add('on'); }
  clearError()   { this.errBanner.classList.remove('on'); }
}


// ─── Bootstrap ────────────────────────────────────────────────────────────────

window.addEventListener('DOMContentLoaded', () => {
  const c = new Controller();
  c.init();
});