from flask import Flask, jsonify, request, send_from_directory, send_file
from pathlib import Path
from datetime import datetime, timezone
from threading import Thread
import hmac
import ipaddress
import logging
import os
import re
import sys
from factory.core import Factory

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
factory = Factory()
app = Flask(__name__)
scheduler = None
logging.basicConfig(level=logging.INFO)


def _is_loopback_host(host: str) -> bool:
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def validate_server_security() -> None:
    host = os.getenv("FACTORY_HOST", "127.0.0.1").strip()
    if not _is_loopback_host(host):
        token = os.getenv("FACTORY_API_TOKEN", "").strip()
        if len(token) < 32:
            raise RuntimeError(
                "Refusing to expose the API on a network interface without a "
                "FACTORY_API_TOKEN of at least 32 characters. Set a random token first."
            )


@app.before_request
def protect_remote_api():
    host = os.getenv("FACTORY_HOST", "127.0.0.1").strip()
    # Serve only the static dashboard shell unauthenticated so the Android
    # companion can inject its token; all data and action routes stay protected.
    try:
        request_is_local = ipaddress.ip_address(request.remote_addr or "").is_loopback
    except ValueError:
        request_is_local = False
    if request.path in {"/", "/api/health"} or _is_loopback_host(host) or request_is_local:
        return None
    expected = os.getenv("FACTORY_API_TOKEN", "").strip()
    supplied = request.headers.get("X-Factory-Token", "")
    if not supplied:
        authorization = request.headers.get("Authorization", "")
        if authorization.lower().startswith("bearer "):
            supplied = authorization[7:].strip()
    if len(expected) < 32 or not hmac.compare_digest(supplied, expected):
        return jsonify({"error": "Unauthorized. Configure the factory API token in the companion app."}), 401
    return None


@app.get("/")
def index():
    return send_from_directory(ROOT / "web", "index.html")


@app.get("/api/health")
def health():
    return jsonify({"ok": True, "service": "AI Video Factory",
                    "time": datetime.now(timezone.utc).isoformat()})


@app.get("/api/status")
def status():
    return jsonify(factory.status())


@app.get("/api/jobs")
def jobs():
    return jsonify(factory.jobs())

@app.get("/api/videos/<int:job_id>")
def download_video(job_id):
    with factory.db() as con:
        row = con.execute(
            "SELECT video_path,title FROM jobs WHERE id=?", (job_id,)
        ).fetchone()
    if not row or not row["video_path"]:
        return jsonify({"error": "Video not found."}), 404
    video_path = Path(row["video_path"]).resolve()
    output_root = factory.output.resolve()
    if not video_path.is_relative_to(output_root) or not video_path.is_file():
        return jsonify({"error": "Video file is unavailable."}), 404
    return send_file(
        video_path, mimetype="video/mp4", as_attachment=True,
        download_name=video_path.name, conditional=True,
    )


@app.get("/api/trends")
def trends():
    return jsonify(factory.trends_cache)


@app.get("/api/metrics")
def metrics():
    return jsonify(factory.metrics())


@app.get("/api/config")
def config():
    return jsonify(factory.public_config())


@app.post("/api/config")
def save_config():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Expected a JSON settings object."}), 400
    try:
        result = factory.save_config(data)
        if "publish_times" in data or "timezone" in data:
            start_background_services()
        return jsonify(result)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.post("/api/research")
def research():
    Thread(target=factory.research, daemon=True).start()
    return jsonify({"accepted": True, "message": "Research started"}), 202


@app.post("/api/generate")
def generate():
    data = request.get_json(silent=True) or {}
    topic = data.get("topic")
    if topic is not None and not isinstance(topic, str):
        return jsonify({"error": "topic must be a string."}), 400
    topic = topic.strip() if topic else None
    if topic and len(topic) > 250:
        return jsonify({"error": "topic must be 250 characters or fewer."}), 400
    Thread(target=factory.create_video, args=(topic,), daemon=True).start()
    return jsonify({"accepted": True, "message": "Video generation started"}), 202


@app.post("/api/publish/<int:job_id>")
def publish(job_id):
    def run():
        try:
            factory.publish(job_id)
        except Exception:
            # Factory.publish owns the state transition. In particular, a
            # duplicate request must never overwrite another request's
            # in-progress 'publishing' state.
            logging.exception("Publish request failed for job %s", job_id)
    Thread(target=run, daemon=True).start()
    return jsonify({"accepted": True, "message": "Publishing started"}), 202


@app.post("/api/analytics/refresh")
def analytics():
    Thread(target=factory.collect_analytics, daemon=True).start()
    return jsonify({"accepted": True, "message": "Analytics refresh started"}), 202


def scheduled_cycle():
    try:
        if factory.status().get("created_today", 0) >= int(factory.config.get("daily_target", 3)):
            return
        factory.research()
        job = factory.create_video()
        enabled = any(p.get("enabled") for p in factory.config.get("platforms", {}).values())
        if job.get("status") == "ready" and factory.config.get("auto_publish") and enabled:
            factory.publish(job["id"])
    except Exception:
        logging.exception("Scheduled production cycle failed")


def start_background_services(instance=None):
    global factory, scheduler
    if instance is not None:
        factory = instance
    validate_server_security()
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from apscheduler.triggers.cron import CronTrigger
        zone = factory.config.get("timezone", "Europe/Berlin")
        if scheduler is None:
            scheduler = BackgroundScheduler(timezone=zone)
        elif scheduler.running:
            # CronTrigger receives the selected timezone directly. APScheduler
            # cannot be reconfigured while running, so replace jobs in place.
            scheduler.remove_all_jobs()
        for slot in factory.config.get("publish_times", ["09:00", "14:00", "19:00"]):
            if not isinstance(slot, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", slot):
                raise ValueError(f"Invalid publishing time in saved settings: {slot!r}")
            hour, minute = map(int, slot.split(":"))
            scheduler.add_job(scheduled_cycle, CronTrigger(hour=hour, minute=minute, timezone=zone),
                              id="daily-" + slot, replace_existing=True, max_instances=1,
                              coalesce=True, misfire_grace_time=300)
        scheduler.add_job(factory.collect_analytics, "interval", hours=12,
                          id="analytics", replace_existing=True, max_instances=1, coalesce=True)
        if not scheduler.running:
            scheduler.start()
    except Exception:
        logging.exception("Scheduler unavailable; check timezone and publishing-time settings.")


if __name__ == "__main__":
    validate_server_security()
    start_background_services()
    app.run(host=os.getenv("FACTORY_HOST", "127.0.0.1"),
            port=int(os.getenv("FACTORY_PORT", "8765")), debug=False)
