from pathlib import Path
import sqlite3, json, re, subprocess, logging, textwrap, requests, feedparser, shutil
from datetime import datetime, timezone
from PIL import Image, ImageDraw, ImageFont

class FactoryEngine:
    def __init__(self, root):
        self.root = Path(root)
        self.cfg = json.loads((self.root / "config.json").read_text(encoding="utf-8"))
        self.db = self.root / "factory.sqlite3"
        self.out = self.root / "output" / "videos"
        self.out.mkdir(parents=True, exist_ok=True)
        self.trends_cache = []
        self._init_db()

    def connect(self):
        c = sqlite3.connect(self.db)
        c.row_factory = sqlite3.Row
        return c

    def _init_db(self):
        with self.connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS jobs(
                id INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT, niche TEXT, title TEXT,
                script TEXT, video_path TEXT, status TEXT, created_at TEXT, error TEXT)""")
            c.execute("""CREATE TABLE IF NOT EXISTS metrics(
                id INTEGER PRIMARY KEY AUTOINCREMENT, job_id INTEGER, platform TEXT,
                views INTEGER DEFAULT 0, likes INTEGER DEFAULT 0, comments INTEGER DEFAULT 0,
                collected_at TEXT)""")

    def status(self):
        with self.connect() as c:
            total = c.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
            ready = c.execute("SELECT COUNT(*) FROM jobs WHERE status='ready'").fetchone()[0]
        return {"service": "running", "total_jobs": total, "ready_to_publish": ready,
                "daily_target": self.cfg["daily_target"], "auto_publish": self.cfg["auto_publish"]}

    def jobs(self):
        with self.connect() as c:
            rows = c.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT 50").fetchall()
        return [dict(r) for r in rows]

    def research(self):
        found, seen = [], set()
        for url in self.cfg["rss_feeds"]:
            try:
                feed = feedparser.parse(url)
                for item in feed.entries[:20]:
                    title = (getattr(item, "title", "") or "").strip()
                    link = getattr(item, "link", "")
                    summary = re.sub("<[^>]+>", " ", getattr(item, "summary", "") or "")
                    key = title.lower()
                    if title and key not in seen:
                        seen.add(key)
                        found.append({"title": title, "link": link, "summary": summary[:600],
                                      "source": url, "published": getattr(item, "published", "")})
            except Exception as exc:
                logging.warning("RSS source failed %s: %s", url, exc)
        self.trends_cache = found[:60]
        logging.info("Research found %d candidate topics", len(self.trends_cache))
        return self.trends_cache

    def _write_script(self, topic):
        prompt = (
            "Write an original, accurate, engaging vertical short-video script under 100 words. "
            "Start with a strong but truthful hook. Explain one useful idea. End with a question. "
            "Avoid unsupported claims, fabricated statistics, financial/medical advice, and clickbait. "
            f"Topic: {topic}. Return narration only."
        )
        try:
            r = requests.post(self.cfg["ollama_url"], json={
                "model": self.cfg["ollama_model"], "prompt": prompt, "stream": False
            }, timeout=90)
            r.raise_for_status()
            script = r.json().get("response", "").strip()
            if len(script) > 40:
                return script
        except Exception as exc:
            logging.warning("Local Ollama unavailable; using fallback script: %s", exc)
        return f"Here's something fascinating about {topic}. It is worth looking beyond the headline and understanding what makes this topic important. The details matter, and the next discovery may change how you see it. What do you think?"

    def _font(self, size, bold=False):
        candidates = [
            "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
        ]
        for p in candidates:
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
        return ImageFont.load_default()

    def _render_card_video(self, title, script, out_path):
        if not shutil.which("ffmpeg"):
            raise RuntimeError("FFmpeg not found. Install FFmpeg and add it to PATH.")
        w, h = self.cfg["render"]["width"], self.cfg["render"]["height"]
        frames = self.root / "output" / "frames"
        frames.mkdir(parents=True, exist_ok=True)
        lines = textwrap.wrap(script, width=28)
        title_lines = textwrap.wrap(title, width=24)
        for i in range(3):
            im = Image.new("RGB", (w, h), (10 + i*4, 17 + i*5, 35 + i*7))
            d = ImageDraw.Draw(im)
            d.rounded_rectangle((55, 190, w-55, h-190), radius=42, outline=(100, 180, 255), width=5)
            d.text((100, 270), f"QUICK DISCOVERY  •  {i+1}/3", font=self._font(34, True), fill=(120, 195, 255))
            if i == 0:
                content = title_lines
            else:
                start = max(0, (len(lines) * (i-1)) // 2)
                content = lines[start:start + max(3, len(lines)//2)]
            y = 650 if i == 0 else 520
            for line in content[:8]:
                d.text((100, y), line, font=self._font(54, True), fill=(255,255,255))
                y += 86
            d.text((100, h-350), "Follow for more useful discoveries", font=self._font(30), fill=(170,190,220))
            im.save(frames / f"frame_{i:02d}.png")
        subprocess.run([ "ffmpeg", "-y", "-loop", "1", "-framerate", "1/11",
            "-i", str(frames / "frame_%02d.png"), "-t", "33",
            "-vf", f"scale={w}:{h},fps={self.cfg['render']['fps']},format=yuv420p",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out_path)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    def generate_video(self, topic=None):
        topic = topic or (self.trends_cache[0]["title"] if self.trends_cache else "A surprising science discovery")
        niche = next((n for n in self.cfg["niches"] if n.lower() in topic.lower()), "curious facts")
        title = topic[:100]
        script = self._write_script(topic)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = self.out / f"short-{stamp}.mp4"
        try:
            self._render_card_video(title, script, path)
            status, error = "ready", ""
        except Exception as exc:
            status, error = "failed", str(exc)
            path = ""
        with self.connect() as c:
            c.execute("INSERT INTO jobs(topic,niche,title,script,video_path,status,created_at,error) VALUES(?,?,?,?,?,?,?,?)",
                      (topic, niche, title, script, str(path), status, datetime.now(timezone.utc).isoformat(), error))
        logging.info("Video job %s: %s", status, topic)
        return status
