import unittest

from tech_report.telegram import latest_chat_id


class LatestChatIdTest(unittest.TestCase):
    def test_returns_none_without_updates(self):
        self.assertIsNone(latest_chat_id([]))

    def test_returns_chat_of_most_recent_message(self):
        updates = [
            {"update_id": 1, "message": {"chat": {"id": 111}}},
            {"update_id": 2, "message": {"chat": {"id": 222}}},
        ]
        self.assertEqual(latest_chat_id(updates), 222)

    def test_skips_updates_without_message(self):
        updates = [
            {"update_id": 1, "message": {"chat": {"id": 111}}},
            {"update_id": 2, "my_chat_member": {}},
        ]
        self.assertEqual(latest_chat_id(updates), 111)

    def test_reads_edited_messages(self):
        updates = [{"update_id": 1, "edited_message": {"chat": {"id": 333}}}]
        self.assertEqual(latest_chat_id(updates), 333)



class MultipartTest(unittest.TestCase):
    def test_builds_body_with_fields_and_file(self):
        import tempfile
        from pathlib import Path

        from tech_report.telegram import build_multipart

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "foto.png"
            path.write_bytes(b"\x89PNGdados")
            body, content_type = build_multipart({"chat_id": "1", "caption": "oi"}, "photo", path)
        boundary = content_type.split("boundary=")[1]
        self.assertTrue(content_type.startswith("multipart/form-data"))
        self.assertIn(b'name="chat_id"\r\n\r\n1\r\n', body)
        self.assertIn(b'name="photo"; filename="foto.png"', body)
        self.assertIn(b"Content-Type: image/png\r\n\r\n\x89PNGdados\r\n", body)
        self.assertTrue(body.endswith(f"--{boundary}--\r\n".encode()))


class RetryTest(unittest.TestCase):
    def setUp(self):
        import json
        import urllib.error
        from unittest import mock

        from tech_report import telegram

        self.telegram, self.error, self.mock, self.json = telegram, urllib.error, mock, json

    def _response(self):
        import io

        return io.BytesIO(self.json.dumps({"ok": True, "result": 1}).encode())

    def test_retries_network_errors_then_succeeds(self):
        calls = [self.error.URLError(OSError("falha")), self._response()]

        def fake(request, timeout):
            item = calls.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

        with self.mock.patch.object(self.telegram.urllib.request, "urlopen", fake), self.mock.patch.object(
            self.telegram.time, "sleep"
        ):
            self.assertEqual(self.telegram.call("TOKEN", "getMe"), 1)

    def test_gives_up_after_retries_without_leaking_token(self):
        with self.mock.patch.object(
            self.telegram.urllib.request, "urlopen", side_effect=self.error.URLError(OSError("x"))
        ) as opened, self.mock.patch.object(self.telegram.time, "sleep"):
            with self.assertRaises(self.telegram.TelegramError) as ctx:
                self.telegram.call("SEGREDO123", "sendMessage")
        self.assertEqual(opened.call_count, self.telegram.RETRIES + 1)
        self.assertNotIn("SEGREDO123", str(ctx.exception))
        self.assertIn("sem conexão", str(ctx.exception))

    def test_http_errors_are_not_retried(self):
        err = self.error.HTTPError("https://x", 401, "no", {}, None)
        with self.mock.patch.object(self.telegram.urllib.request, "urlopen", side_effect=err) as opened:
            with self.assertRaisesRegex(self.telegram.TelegramError, "HTTP 401"):
                self.telegram.call("T", "getMe")
        self.assertEqual(opened.call_count, 1)


if __name__ == "__main__":
    unittest.main()
