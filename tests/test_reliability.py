import tempfile
import unittest
from unittest.mock import patch

from factory.core import Factory
from factory.publishers import Publisher
import json
from datetime import datetime, timezone


class ReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.factory = Factory(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_recent_trends_are_restored_after_restart(self):
        with self.factory.db() as con:
            con.execute(
                """INSERT INTO trends(title,link,summary,source,niche,published,score,seen_at)
                   VALUES(?,?,?,?,?,?,?,?)""",
                ("Persistent trend", "https://example.test/story", "summary",
                 "https://example.test/rss", "technology", "", 2.5,
                 "2026-12-31T12:00:00+00:00"),
            )
        restarted = Factory(self.tmp.name)
        self.assertEqual(restarted.trends_cache[0]["title"], "Persistent trend")

    def test_rss_fetch_uses_a_bounded_timeout_and_survives_source_failure(self):
        with patch("factory.core.requests.get", side_effect=TimeoutError("feed timeout")) as get:
            result = self.factory.research()
        self.assertEqual(result, [])
        self.assertGreater(get.call_count, 0)
        self.assertEqual(get.call_args.kwargs["timeout"], (5, 15))

    def test_failed_render_does_not_consume_daily_video_target(self):
        with self.factory.db() as con:
            con.execute(
                """INSERT INTO jobs(topic,status,created_at,video_path)
                   VALUES(?,?,?,?)""",
                ("failed topic", "failed", datetime.now(timezone.utc).isoformat(), ""),
            )
        self.assertEqual(self.factory.status()["created_today"], 0)

    def test_script_prompt_uses_research_notes_and_source(self):
        class Response:
            def raise_for_status(self): pass
            def json(self):
                return {"response": "A concise evidence-led narration with a careful caveat. It explains the reported result, identifies the limits of the available evidence, and avoids adding unsupported technical claims."}
        with patch("factory.core.requests.post", return_value=Response()) as post:
            result = self.factory._script(
                "New battery chemistry", "explainer",
                evidence="A university lab reported a prototype cell with a measured result.",
                source="https://example.test/research",
            )
        prompt = post.call_args.kwargs["json"]["prompt"]
        self.assertIn("A university lab reported a prototype cell", prompt)
        self.assertIn("https://example.test/research", prompt)
        self.assertIn("Do not invent dates", prompt)
        self.assertIn("careful caveat", result)

    def test_invalid_schedule_is_rejected_without_mutating_config(self):
        before = list(self.factory.config["publish_times"])
        with self.assertRaises(ValueError):
            self.factory.save_config({"publish_times": ["25:90"]})
        self.assertEqual(self.factory.config["publish_times"], before)

    def test_valid_schedule_and_timezone_are_saved(self):
        result = self.factory.save_config({
            "publish_times": ["08:30", "13:15", "19:45"],
            "timezone": "Europe/Berlin",
            "daily_target": 4,
        })
        self.assertEqual(result["publish_times"], ["08:30", "13:15", "19:45"])
        self.assertEqual(result["daily_target"], 4)

    def test_duplicate_schedule_times_are_rejected(self):
        with self.assertRaises(ValueError):
            self.factory.save_config({"publish_times": ["09:00", "09:00"]})

    def test_daily_target_is_bounded(self):
        with self.assertRaises(ValueError):
            self.factory.save_config({"daily_target": 0})
        with self.assertRaises(ValueError):
            self.factory.save_config({"daily_target": 11})

    def test_render_uses_isolated_frames_and_exact_duration(self):
        dest = self.factory.output / "test-render.mp4"
        script = "First sentence. Second sentence. Third sentence. Fourth sentence."
        with patch("factory.core.imageio_ffmpeg.get_ffmpeg_exe", return_value="ffmpeg"):
            with patch("factory.core.subprocess.run") as run:
                self.factory._render("Test topic", script, "explainer", dest)
        command = run.call_args.args[0]
        self.assertEqual(command[command.index("-framerate") + 1], "6/45")
        self.assertFalse(any(self.factory.frames.iterdir()))

    def test_partial_publish_retry_preserves_success_and_retries_only_failure(self):
        video = self.factory.output / "partial.mp4"
        video.write_bytes(b"test-video")
        self.factory.save_config({"platforms": {
            "youtube": {"enabled": True},
            "tiktok": {"enabled": True},
        }})
        with self.factory.db() as con:
            cur = con.execute(
                """INSERT INTO jobs(topic,title,description,video_path,status,created_at)
                   VALUES(?,?,?,?,?,?)""",
                ("test", "test", "test", str(video), "ready",
                 "2026-12-30T12:00:00+00:00"),
            )
            job_id = cur.lastrowid
        first = {
            "youtube": {"ok": True, "video_id": "youtube-id"},
            "tiktok": {"ok": False, "error": "temporary TikTok error"},
        }
        second = {"tiktok": {"ok": True, "video_id": "tiktok-id", "status": "PUBLISH_COMPLETE"}}
        with patch("factory.publishers.Publisher") as publisher:
            publisher.return_value.publish_all.side_effect = [first, second]
            self.factory.publish(job_id)
            self.assertEqual(self.factory.jobs()[0]["status"], "published_partial")
            self.factory.publish(job_id)
            self.assertEqual(self.factory.jobs()[0]["status"], "published")
            self.assertEqual(publisher.return_value.publish_all.call_count, 2)

    def test_publisher_skips_platform_already_successful(self):
        self.factory.save_config({"platforms": {
            "youtube": {"enabled": True},
            "tiktok": {"enabled": True},
        }})
        publisher = Publisher(self.factory)
        job = {"published_json": json.dumps({
            "youtube": {"ok": True, "video_id": "already-posted"}
        })}
        with patch.object(publisher, "youtube_upload") as youtube, \
             patch.object(publisher, "tiktok_upload", return_value={"ok": True, "video_id": "new"}) as tiktok:
            result = publisher.publish_all(job)
        youtube.assert_not_called()
        tiktok.assert_called_once_with(job)
        self.assertEqual(result["youtube"]["video_id"], "already-posted")

    def test_publish_claim_prevents_second_upload(self):
        self.factory.save_config({"platforms": {"youtube": {"enabled": True}}})
        video = self.factory.output / "ready.mp4"
        video.write_bytes(b"test-video")
        with self.factory.db() as con:
            cur = con.execute(
                """INSERT INTO jobs(topic,title,description,video_path,status,created_at)
                   VALUES(?,?,?,?,?,?)""",
                ("test", "test", "test", str(video), "ready",
                 "2026-12-30T12:00:00+00:00"),
            )
            job_id = cur.lastrowid
        with patch("factory.publishers.Publisher") as publisher:
            publisher.return_value.publish_all.return_value = {
                "youtube": {"ok": True, "video_id": "test-id"}
            }
            self.factory.publish(job_id)
            with self.assertRaises(ValueError):
                self.factory.publish(job_id)
            publisher.return_value.publish_all.assert_called_once()


if __name__ == "__main__":
    unittest.main()
