"""
Bhoite – Web Server (app.py)
================================
Simplified client-side web server for Bhoite AI Gesture Spotify Controller.
"""
import os
import sys
from flask import Flask, render_template
from dotenv import load_dotenv

# Ensure we run from this directory
os.chdir(os.path.dirname(os.path.abspath(__file__)))
load_dotenv()

app = Flask(__name__, static_folder='static', template_folder='templates')

@app.route('/')
def index():
    client_id = os.getenv("SPOTIFY_CLIENT_ID", "")
    return render_template("index.html", client_id=client_id)

@app.after_request
def add_header(r):
    r.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    r.headers["Pragma"] = "no-cache"
    r.headers["Expires"] = "0"
    return r


if __name__ == '__main__':
    print("=" * 56)
    print("  B H O I T E  -  AI Gesture Spotify Controller (Client-Side)")
    print("=" * 56)
    print("\n[Bhoite] Local  -> http://localhost:5000")
    print("[Bhoite] Serving files...")
    app.run(host="0.0.0.0", port=5000, debug=False)
