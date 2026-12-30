import unittest
from unittest.mock import patch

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
            response = self.client.get("/api/health", environ_base={"REMOTE_ADDR": "192.168.1.50"})
            self.assertEqual(response.status_code, 401)

    def test_remote_api_accepts_correct_token(self):
        token = "b" * 48
        with patch.dict("os.environ", {
            "FACTORY_HOST": "0.0.0.0",
            "FACTORY_API_TOKEN": token,
        }, clear=False):
            response = self.client.get("/api/health", headers={"X-Factory-Token": token}, environ_base={"REMOTE_ADDR": "192.168.1.50"})
            self.assertEqual(response.status_code, 200)

    def test_remote_bind_refuses_missing_or_short_token(self):
        with patch.dict("os.environ", {
            "FACTORY_HOST": "0.0.0.0",
            "FACTORY_API_TOKEN": "too-short",
        }, clear=False):
            with self.assertRaises(RuntimeError):
                server_module.validate_server_security()

    def test_invalid_settings_return_bad_request(self):
        with patch.dict("os.environ", {"FACTORY_HOST": "127.0.0.1"}, clear=False):
            response = self.client.post("/api/config", json={"publish_times": ["99:99"]})
            self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
