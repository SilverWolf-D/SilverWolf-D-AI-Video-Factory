import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from factory.core import Factory
from factory.publishers import Publisher


class PublishingSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.factory = Factory(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_new_install_defaults_to_manual_private_test_mode(self):
        config = self.factory.public_config()
        self.assertFalse(config["auto_publish"])
        self.assertTrue(config["publishing_safety"]["test_mode"])
        self.assertFalse(config["publishing_safety"]["unattended_approved"])
        self.assertEqual(config["platforms"]["youtube"]["privacy"], "private")
        self.assertEqual(config["platforms"]["tiktok"]["privacy"], "SELF_ONLY")

    def test_legacy_config_is_migrated_out_of_public_automatic_mode(self):
        legacy_dir = Path(self.tmp.name) / "legacy"
        legacy_dir.mkdir()
        (legacy_dir / "config.json").write_text(json.dumps({
            "auto_publish": True,
            "platforms": {
                "youtube": {"enabled": True, "privacy": "public"},
                "tiktok": {"enabled": True, "privacy": "PUBLIC_TO_EVERYONE"}
            }
        }), encoding="utf-8")
        migrated = Factory(legacy_dir)
        config = migrated.public_config()
        self.assertFalse(config["auto_publish"])
        self.assertTrue(config["publishing_safety"]["test_mode"])
        self.assertEqual(config["platforms"]["youtube"]["privacy"], "private")
        self.assertEqual(config["platforms"]["tiktok"]["privacy"], "SELF_ONLY")

    def test_unattended_requires_reviewed_test_for_every_enabled_platform(self):
        self.factory.save_config({"platforms": {"youtube": {"enabled": True}}})
        with self.assertRaisesRegex(ValueError, "locked"):
            self.factory.save_config({"auto_publish": True})
        with self.assertRaisesRegex(ValueError, "verify"):
            self.factory.approve_unattended_publishing()
        self.factory.mark_platform_verified("youtube")
        approved = self.factory.approve_unattended_publishing()
        self.assertTrue(approved["auto_publish"])
        self.assertFalse(approved["publishing_safety"]["test_mode"])
        with self.assertRaisesRegex(ValueError, "verified"):
            self.factory.save_config({"platforms": {"tiktok": {"enabled": True}}})

    def test_public_privacy_is_locked_before_unattended_approval(self):
        with self.assertRaisesRegex(ValueError, "locked"):
            self.factory.save_config({"platforms": {"youtube": {"privacy": "public"}}})
        with self.assertRaisesRegex(ValueError, "locked"):
            self.factory.save_config({"platforms": {"tiktok": {"privacy": "PUBLIC_TO_EVERYONE"}}})

    def test_youtube_upload_forces_private_during_test_mode(self):
        video = Path(self.tmp.name) / "sample.mp4"
        video.write_bytes(b"test")
        publisher = Publisher(self.factory)
        service = Mock()
        service.videos.return_value.insert.return_value.execute.return_value = {
            "id": "youtube-test-id", "status": {"privacyStatus": "private"}
        }

        class MediaFileUpload:
            def __init__(self, *args, **kwargs):
                pass

        with patch.object(publisher, "youtube_service", return_value=(service, MediaFileUpload)):
            result = publisher.youtube_upload({
                "title": "Test upload", "description": "Test", "video_path": str(video)
            })
        body = service.videos.return_value.insert.call_args.kwargs["body"]
        self.assertEqual(body["status"]["privacyStatus"], "private")
        self.assertEqual(result["privacy_status"], "private")

    def test_uncertain_upload_attempt_is_not_retried_automatically(self):
        self.factory.save_config({"platforms": {"youtube": {"enabled": True}}})
        video = self.factory.output / "uncertain.mp4"
        video.write_bytes(b"test")
        with self.factory.db() as con:
            cur = con.execute(
                """INSERT INTO jobs(topic,title,description,video_path,status,created_at)
                   VALUES(?,?,?,?,?,?)""",
                ("topic", "title", "description", str(video), "publishing",
                 "2026-12-31T12:00:00+00:00"),
            )
            job_id = cur.lastrowid
        publisher = Publisher(self.factory)
        job = {"id": job_id, "published_json": "{}"}
        with patch.object(publisher, "youtube_upload", side_effect=TimeoutError("lost response")) as upload:
            first = publisher.publish_all(job)
            self.assertTrue(first["youtube"]["uncertain"])
            with self.factory.db() as con:
                persisted = con.execute(
                    "SELECT published_json FROM jobs WHERE id=?", (job_id,)
                ).fetchone()["published_json"]
            retry_job = {"id": job_id, "published_json": persisted}
            second = publisher.publish_all(retry_job)
            upload.assert_called_once()
        self.assertTrue(second["youtube"]["uncertain"])
        self.assertEqual(second["youtube"]["attempt_state"], "in_progress")


if __name__ == "__main__":
    unittest.main()
