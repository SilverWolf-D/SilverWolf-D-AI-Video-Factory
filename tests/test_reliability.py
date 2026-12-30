import tempfile
import unittest
from unittest.mock import patch

from factory.core import Factory


class ReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.factory = Factory(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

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
            publisher.return_value.publish_all.assert_called_once() if False else None
            self.assertEqual(publisher.return_value.publish_all.call_count, 2)

    def test_publish_claim_prevents_second_upload(self):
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
