from flask import Flask, jsonify, request, send_from_directory
from pathlib import Path
import threading, logging, os
from datetime import datetime, timezone
from engine import FactoryEngine

ROOT = Path(__file__).resolve().parents[1]
app = Flask(__name__, static_folder=str(ROOT / "web"))
engine = FactoryEngine(ROOT)
logging.basicConfig(level=logging.INFO)

@app.get("/")
def index():
    return send_from_directory(ROOT / "web", "index.html")

@app.get("/api/health")
def health():
    return jsonify({"ok": True, "service": "AI Video Factory", "time": datetime.now(timezone.utc).isoformat()})

@app.get("/api/status")
def status():
    return jsonify(engine.status())

@app.get("/api/jobs")
def jobs():
    return jsonify(engine.jobs())

@app.get("/api/trends")
def trends():
    return jsonify(engine.trends_cache)

@app.post("/api/research")
def research():
    threading.Thread(target=engine.research, daemon=True).start()
    return jsonify({"accepted": True, "message": "Trend research started"}), 202

@app.post("/api/generate")
def generate():
    data = request.get_json(silent=True) or {}
    topic = (data.get("topic") or "").strip() or None
    threading.Thread(target=engine.generate_video, args=(topic,), daemon=True).start()
    return jsonify({"accepted": True, "message": "Video generation queued"}), 202

@app.post("/api/publish/<int:job_id>")
def publish(job_id):
    return jsonify({"ok": False, "error": "Publishing is not configured. Complete platform OAuth and API approval first."}), 409

if __name__ == "__main__":
    app.run(host=os.getenv("FACTORY_HOST", "0.0.0.0"), port=int(os.getenv("FACTORY_PORT", "8765")))
