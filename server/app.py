from flask import Flask, jsonify, request, send_from_directory
from pathlib import Path
from datetime import datetime, timezone
from threading import Thread
import logging, os
from factory.core import Factory

import sys
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
factory = Factory()
app = Flask(__name__)
scheduler = None
logging.basicConfig(level=logging.INFO)

@app.get("/")
def index(): return send_from_directory(ROOT / "web","index.html")
@app.get("/api/health")
def health(): return jsonify({"ok":True,"service":"AI Video Factory","time":datetime.now(timezone.utc).isoformat()})
@app.get("/api/status")
def status(): return jsonify(factory.status())
@app.get("/api/jobs")
def jobs(): return jsonify(factory.jobs())
@app.get("/api/trends")
def trends(): return jsonify(factory.trends_cache)
@app.get("/api/metrics")
def metrics(): return jsonify(factory.metrics())
@app.get("/api/config")
def config(): return jsonify(factory.public_config())
@app.post("/api/config")
def save_config():
    data=request.get_json(silent=True) or {}
    return jsonify(factory.save_config(data))
@app.post("/api/research")
def research():
    Thread(target=factory.research,daemon=True).start()
    return jsonify({"accepted":True,"message":"Research started"}),202
@app.post("/api/generate")
def generate():
    data=request.get_json(silent=True) or {}
    topic=(data.get("topic") or "").strip() or None
    Thread(target=factory.create_video,args=(topic,),daemon=True).start()
    return jsonify({"accepted":True,"message":"Video generation started"}),202
@app.post("/api/publish/<int:job_id>")
def publish(job_id):
    def run():
        try: factory.publish(job_id)
        except Exception as exc: logging.exception("Publish failed"); factory.update_job(job_id,"publish_failed",{},str(exc))
    Thread(target=run,daemon=True).start()
    return jsonify({"accepted":True,"message":"Publishing started"}),202
@app.post("/api/analytics/refresh")
def analytics():
    Thread(target=factory.collect_analytics,daemon=True).start()
    return jsonify({"accepted":True,"message":"Analytics refresh started"}),202

def scheduled_cycle():
    try:
        if factory.status().get("created_today",0) >= int(factory.config.get("daily_target",3)):
            return
        factory.research()
        job=factory.create_video()
        enabled = any(p.get("enabled") for p in factory.config.get("platforms",{}).values())
        if job.get("status")=="ready" and factory.config.get("auto_publish") and enabled:
            factory.publish(job["id"])
    except Exception: logging.exception("Scheduled production cycle failed")

def start_background_services(instance=None):
    global factory, scheduler
    if instance is not None: factory=instance
    if scheduler is not None: return
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from apscheduler.triggers.cron import CronTrigger
        scheduler=BackgroundScheduler(timezone=factory.config.get("timezone","Europe/Berlin"))
        for slot in factory.config.get("publish_times",["09:00","14:00","19:00"]):
            hour,minute=slot.split(":")
            scheduler.add_job(scheduled_cycle,CronTrigger(hour=int(hour),minute=int(minute)),id="daily-"+slot,replace_existing=True, max_instances=1)
        scheduler.add_job(factory.collect_analytics,"interval",hours=12,id="analytics",replace_existing=True,max_instances=1)
        scheduler.start()
    except Exception: logging.exception("Scheduler unavailable; use dashboard controls.")

if __name__=="__main__":
    start_background_services()
    app.run(host=os.getenv("FACTORY_HOST","127.0.0.1"),port=int(os.getenv("FACTORY_PORT","8765")),debug=False)
