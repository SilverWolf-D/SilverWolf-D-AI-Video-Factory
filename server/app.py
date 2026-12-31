from flask import Flask, jsonify, request, send_from_directory, send_file
from pathlib import Path
from datetime import datetime, timezone
from threading import Thread
import hmac
import json
import ipaddress
import logging
import os
import re
import sys
from factory.core import Factory
from factory.trends import PlatformTrendDiscovery, normalize_tiktok_import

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
    # Read the persisted feed so user-imported TikTok candidates survive later
    # RSS refreshes and application restarts.
    with factory.db() as con:
        rows = con.execute(
            """SELECT title,link,summary,source,niche,published,score
               FROM trends ORDER BY id DESC LIMIT 500"""
        ).fetchall()
    latest = {}
    for row in rows:
        item = dict(row)
        key = (item.get("link") or item.get("title") or "").casefold()
        if key and key not in latest:
            latest[key] = item
    return jsonify(sorted(latest.values(),
                          key=lambda x: x.get("score") or 0, reverse=True)[:100])


def _store_platform_trends(items):
    if not items:
        return
    stamp = datetime.now(timezone.utc).isoformat()
    with factory.db() as con:
        con.executemany(
            """INSERT INTO trends(title,link,summary,source,niche,published,score,seen_at)
               VALUES(?,?,?,?,?,?,?,?)""",
            [(x["title"], x["link"], x["summary"], x["source"], x["niche"],
              x["published"], x["score"], stamp) for x in items],
        )
    merged = {(x.get("link") or x.get("title") or "").casefold(): x
              for x in factory.trends_cache}
    for item in items:
        merged[(item.get("link") or item.get("title") or "").casefold()] = item
    factory.trends_cache = sorted(merged.values(),
                                  key=lambda x: x.get("score", 0), reverse=True)[:100]


def _discover_platform_trends(markets):
    api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
    if not api_key:
        return
    discovery = PlatformTrendDiscovery()
    niches = [str(x) for x in factory.config.get("niches", []) if str(x).strip()]
    if niches:
        # Rotate the three-query quota window daily so the first configured
        # niches do not permanently starve the rest of the niche list.
        offset = (datetime.now(timezone.utc).date().toordinal() * 3) % len(niches)
        niches = niches[offset:] + niches[:offset]
    for market in markets:
        try:
            items = discovery.youtube(api_key, market, niches)
            _store_platform_trends(items)
        except Exception:
            logging.exception("Platform trend discovery failed for %s", market)


@app.post("/api/trends/refresh")
def refresh_platform_trends():
    data = request.get_json(silent=True) or {}
    markets = data.get("markets", ["DE"])
    if (not isinstance(markets, list) or not markets or len(markets) > 5
            or any(not isinstance(x, str) or not re.fullmatch(r"[A-Za-z]{2}", x) for x in markets)):
        return jsonify({"error": "markets must contain 1-5 two-letter country codes."}), 400
    if not os.getenv("YOUTUBE_API_KEY", "").strip():
        return jsonify({"error": "Set YOUTUBE_API_KEY in the Windows user environment to enable YouTube discovery. RSS research remains available."}), 400
    Thread(target=_discover_platform_trends,
           args=([x.upper() for x in markets],), daemon=True).start()
    return jsonify({"accepted": True, "message": "YouTube trend discovery started",
                    "markets": [x.upper() for x in markets]}), 202


@app.post("/api/trends/import")
def import_tiktok_trends():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Expected a JSON object with market and items."}), 400
    try:
        items = normalize_tiktok_import(data.get("items"), data.get("market", "DE"))
        _store_platform_trends(items)
        return jsonify({"imported": len(items), "source": "TikTok Creative Center",
                        "market": str(data.get("market", "DE")).upper()})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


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


@app.post("/api/publishing/verify/<platform>")
def verify_publishing_test(platform):
    if platform not in {"youtube", "tiktok"}:
        return jsonify({"error": "Platform must be youtube or tiktok."}), 404
    data = request.get_json(silent=True) or {}
    if data.get("confirm_reviewed") is not True:
        return jsonify({"error": "Review the test post on the platform and send confirm_reviewed=true."}), 400
    with factory.db() as con:
        rows = con.execute("SELECT id,published_json FROM jobs WHERE status IN ('published','published_pending','published_partial') ORDER BY id DESC LIMIT 200").fetchall()
    safe_test_found = False
    for row in rows:
        try:
            result = json.loads(row["published_json"] or "{}").get(platform, {})
        except (TypeError, ValueError):
            continue
        if not result.get("ok"):
            continue
        if platform == "youtube" and result.get("privacy_status") in {"private", "unlisted"}:
            safe_test_found = True
            break
        if platform == "tiktok" and result.get("privacy_level") == "SELF_ONLY":
            safe_test_found = True
            break
    if not safe_test_found:
        return jsonify({"error": "No successful private/unlisted YouTube test or SELF_ONLY TikTok test was found. Publish a test first."}), 409
    return jsonify(factory.mark_platform_verified(platform))


@app.post("/api/publishing/enable-unattended")
def enable_unattended_publishing():
    data = request.get_json(silent=True) or {}
    if data.get("confirm") is not True:
        return jsonify({"error": "Explicit confirmation is required to enable unattended publishing."}), 400
    try:
        return jsonify(factory.approve_unattended_publishing())
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 409


@app.post("/api/publishing/resolve/<int:job_id>/<platform>")
def resolve_uncertain_publish(job_id, platform):
    if platform not in {"youtube", "tiktok"}:
        return jsonify({"error": "Platform must be youtube or tiktok."}), 404
    data = request.get_json(silent=True) or {}
    confirmed_not_posted = data.get("confirmed_not_posted") is True
    confirmed_posted = data.get("confirmed_posted") is True
    if confirmed_not_posted == confirmed_posted:
        return jsonify({"error": "Confirm exactly one outcome: confirmed_not_posted or confirmed_posted."}), 400
    with factory.db() as con:
        row = con.execute("SELECT published_json FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not row:
            return jsonify({"error": "Job not found."}), 404
        try:
            results = json.loads(row["published_json"] or "{}")
        except (TypeError, ValueError):
            results = {}
        prior = results.get(platform, {})
        if not prior.get("uncertain") and prior.get("attempt_state") != "in_progress":
            return jsonify({"error": "This platform has no unresolved upload attempt."}), 409
        if confirmed_not_posted:
            results.pop(platform, None)
        else:
            video_id = str(data.get("video_id") or "").strip()
            if not video_id:
                return jsonify({"error": "Provide the platform video_id after confirming the post exists."}), 400
            url = ("https://youtube.com/shorts/" + video_id) if platform == "youtube" else ("https://www.tiktok.com/video/" + video_id)
            results[platform] = {"ok": True, "video_id": video_id, "url": url,
                                 "manual_confirmation": True,
                                 "privacy_status": prior.get("privacy_status"),
                                 "privacy_level": prior.get("privacy_level")}
        con.execute("UPDATE jobs SET published_json=?,status='publish_failed',error='' WHERE id=?",
                    (json.dumps(results), job_id))
    return jsonify({"resolved": True, "platform": platform,
                    "next_step": "You can retry the job." if confirmed_not_posted else "The post is recorded; retry to continue any other enabled platform."})


@app.post("/api/analytics/refresh")
def analytics():
    Thread(target=factory.collect_analytics, daemon=True).start()
    return jsonify({"accepted": True, "message": "Analytics refresh started"}), 202


def scheduled_cycle():
    try:
        if factory.status().get("created_today", 0) >= int(factory.config.get("daily_target", 3)):
            return
        factory.research()
        # A low-quota daily YouTube niche scan supplements RSS when the user
        # has configured a key. TikTok data remains user-reviewed/imported.
        trend_markets = [x.strip().upper() for x in
                         os.getenv("FACTORY_TREND_MARKETS", "DE").split(",")
                         if re.fullmatch(r"[A-Za-z]{2}", x.strip())][:5]
        if trend_markets and os.getenv("YOUTUBE_API_KEY", "").strip():
            _discover_platform_trends(trend_markets)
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
