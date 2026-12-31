import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from factory.core import Factory

from server import app as server_module


class ServerSecurityTests(unittest.TestCase):
    def setUp(self):
        self.client = server_module.app.test_client()

    def test_dashboard_shell_loads_but_data_api_remains_protected(self):
        with patch.dict("os.environ", {
            "FACTORY_HOST": "0.0.0.0",
            "FACTORY_API_TOKEN": "c" * 48,
        }, clear=False):
            self.assertEqual(self.client.get("/").status_code, 200)
            self.assertEqual(self.client.get("/api/status", environ_base={"REMOTE_ADDR": "192.168.1.50"}).status_code, 401)

    def test_loopback_access_remains_available_in_lan_mode(self):
        with patch.dict("os.environ", {
            "FACTORY_HOST": "0.0.0.0",
            "FACTORY_API_TOKEN": "",
        }, clear=False):
            response = self.client.get("/api/status", environ_base={"REMOTE_ADDR": "127.0.0.1"})
            self.assertEqual(response.status_code, 200)

    def test_remote_api_rejects_missing_token(self):
        with patch.dict("os.environ", {
            "FACTORY_HOST": "0.0.0.0",
            "FACTORY_API_TOKEN": "a" * 48,
        }, clear=False):
            response = self.client.get("/api/status", environ_base={"REMOTE_ADDR": "192.168.1.50"})
            self.assertEqual(response.status_code, 401)

    def test_remote_api_accepts_correct_token(self):
        token = "b" * 48
        with patch.dict("os.environ", {
            "FACTORY_HOST": "0.0.0.0",
            "FACTORY_API_TOKEN": token,
        }, clear=False):
            response = self.client.get("/api/status", headers={"X-Factory-Token": token}, environ_base={"REMOTE_ADDR": "192.168.1.50"})
            self.assertEqual(response.status_code, 200)

    def test_remote_bind_refuses_missing_or_short_token(self):
        with patch.dict("os.environ", {
            "FACTORY_HOST": "0.0.0.0",
            "FACTORY_API_TOKEN": "too-short",
        }, clear=False):
            with self.assertRaises(RuntimeError):
                server_module.validate_server_security()

    def test_video_download_serves_only_files_inside_factory_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            factory = Factory(tmp)
            video = factory.output / "safe.mp4"
            video.write_bytes(b"fake-mp4")
            with factory.db() as con:
                cur = con.execute(
                    """INSERT INTO jobs(topic,title,video_path,status,created_at)
                       VALUES(?,?,?,?,?)""",
                    ("test", "test", str(video), "ready", "2026-12-31T12:00:00+00:00"),
                )
                job_id = cur.lastrowid
            with patch.object(server_module, "factory", factory):
                response = self.client.get(f"/api/videos/{job_id}")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data, b"fake-mp4")
                response.close()
                outside = Path(tmp) / "outside.mp4"
                outside.write_bytes(b"not allowed")
                with factory.db() as con:
                    cur = con.execute(
                        """INSERT INTO jobs(topic,title,video_path,status,created_at)
                           VALUES(?,?,?,?,?)""",
                        ("outside", "outside", str(outside), "ready", "2026-12-31T12:00:00+00:00"),
                    )
                    outside_id = cur.lastrowid
                denied = self.client.get(f"/api/videos/{outside_id}")
                self.assertEqual(denied.status_code, 404)

    def test_invalid_settings_return_bad_request(self):
        with patch.dict("os.environ", {"FACTORY_HOST": "127.0.0.1"}, clear=False):
            response = self.client.post("/api/config", json={"publish_times": ["99:99"]})
            self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
