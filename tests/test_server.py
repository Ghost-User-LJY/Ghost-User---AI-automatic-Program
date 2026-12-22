import io
import json
import os
import unittest
from email.message import Message
from unittest.mock import Mock, patch

from ghost_user.server import Handler, Session, SESSION


class HealthTests(unittest.TestCase):
    def test_health_exposes_packaged_build_id(self):
        handler = Mock()
        handler.path = "/api/health"
        with patch("ghost_user.server.BUILD_ID", "test-build"), patch("ghost_user.server.adb_path"):
            Handler.do_GET(handler)
        self.assertEqual(handler.json.call_args.args[0]["build_id"], "test-build")


class GeminiSetupTests(unittest.TestCase):
    def submit(self, key):
        payload = json.dumps({"key": key, "model": "gemini-3.5-flash-lite"}).encode()
        handler = Mock()
        handler.path = "/api/gemini"
        handler.headers = Message()
        handler.headers["Content-Type"] = "application/json"
        handler.headers["Content-Length"] = str(len(payload))
        handler.rfile = io.BytesIO(payload)
        Handler.do_POST(handler)
        return handler.json.call_args.args

    def test_new_authentication_key_format(self):
        fake_key = "AQ.example-test-credential.with-punctuation"
        with patch.dict(os.environ, {}, clear=True), patch("ghost_user.server.save_credentials") as save, \
                patch.object(SESSION, "credentials_persisted", False):
            response = self.submit(fake_key)
            self.assertEqual(response, ({"configured": True, "model": "gemini-3.5-flash-lite",
                                         "persisted": True, "storage_error": None},))
            save.assert_called_once_with(fake_key, "gemini-3.5-flash-lite")
            self.assertEqual(os.environ["GEMINI_API_KEY"], fake_key)

    def test_restart_restores_keychain_credential(self):
        with patch.dict(os.environ, {}, clear=True), patch("ghost_user.server.load_credentials",
                return_value=("fake-restart-key", "test-model")):
            session = Session()
            session.restore_credentials()
            self.assertEqual(session.credential_status(), {"configured": True, "model": "test-model",
                                                            "persisted": True, "storage_error": None})

    def test_key_with_newline_is_rejected(self):
        with patch.dict(os.environ, {}, clear=True):
            response = self.submit("AQ.invalid\ncredential")
            self.assertEqual(response[-1], 400)
            self.assertNotIn("GEMINI_API_KEY", os.environ)


if __name__ == "__main__":
    unittest.main()
