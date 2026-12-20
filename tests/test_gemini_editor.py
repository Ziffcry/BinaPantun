import io
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from gemini_editor import refine
from generation import Corpus


class GeminiTests(unittest.TestCase):
    draft = "Anak rusa di tepi kali,\nBudi sahabat kekal di hati."
    lines = ["Daun selasih di tepi kali,", "Sahabat menemani sepenuh hati."]

    def setUp(self):
        local = patch("gemini_key.stored_key", return_value="")
        self.stored_key = local.start()
        self.addCleanup(local.stop)

    @patch.dict(os.environ, {"BINA_PANTUN_GEMINI_API_KEY": "old-test-key"})
    def test_switch_app_key_without_changing_environment(self):
        self.stored_key.return_value = "new-test-key"
        with patch("gemini_editor.request.urlopen", return_value=self.reply(self.lines)) as call:
            self.edit()
        self.assertEqual(call.call_args.args[0].get_header("X-goog-api-key"), "new-test-key")
        self.assertEqual(os.environ["BINA_PANTUN_GEMINI_API_KEY"], "old-test-key")

    def edit(self, keep=False):
        return refine("Persahabatan", self.draft, 2, "Gunakan bahasa mudah.", keep, Corpus([]))

    def reply(self, lines, second=None):
        text = json.dumps({"cadangan": [{"lines": lines}, {"lines": second or lines}]})
        return io.BytesIO(json.dumps({"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": text}]}}]}).encode())

    @patch.dict(os.environ, {"GEMINI_API_KEY": "unrelated-key"}, clear=True)
    def test_unrelated_system_key_is_ignored(self):
        from gemini_key import TARGET
        self.assertNotEqual(TARGET, "BinaPantun/Gemini")
        with patch("gemini_editor.request.urlopen") as call:
            with self.assertRaisesRegex(RuntimeError, "BINA_PANTUN_GEMINI_API_KEY"):
                self.edit()
            call.assert_not_called()

    def test_missing_key(self):
        with patch.dict(os.environ, {"BINA_PANTUN_GEMINI_API_KEY": ""}), patch("gemini_editor.request.urlopen") as call:
            with self.assertRaisesRegex(RuntimeError, "BINA_PANTUN_GEMINI_API_KEY"):
                self.edit()
            call.assert_not_called()

    @patch.dict(os.environ, {"BINA_PANTUN_GEMINI_API_KEY": "local-test-key", "GEMINI_MODEL": "test-model"})
    def test_polish_checks_request_and_result(self):
        with patch("gemini_editor.request.urlopen", return_value=self.reply(["Baris tunggal"], self.lines)) as call:
            result = self.edit()
        req = call.call_args.args[0]
        body = json.loads(req.data)
        self.assertNotIn("local-test-key", req.full_url)
        self.assertEqual(req.get_header("X-goog-api-key"), "local-test-key")
        self.assertIn("Gunakan bahasa mudah", body["contents"][0]["parts"][0]["text"])
        self.assertEqual(result["poem"], "\n".join(self.lines))
        self.assertTrue(result["checks"]["rhyme_hint"])

    @patch.dict(os.environ, {"BINA_PANTUN_GEMINI_API_KEY": "local-test-key"})
    def test_bad_form_and_protected_opening(self):
        for lines, keep in [(["Satu baris"], False), ([self.lines[0], "Kawan datang semalam."], False),
                            (self.lines, True), (self.draft.splitlines(), False)]:
            with self.subTest(lines=lines, keep=keep), patch("gemini_editor.request.urlopen", return_value=self.reply(lines)):
                with self.assertRaises(ValueError):
                    self.edit(keep)

    @patch.dict(os.environ, {"BINA_PANTUN_GEMINI_API_KEY": "local-test-key"})
    def test_quota(self):
        limited = HTTPError("https://example.invalid", 429, "rate limit", {}, None)
        with patch("gemini_editor.request.urlopen", side_effect=limited):
            with self.assertRaisesRegex(RuntimeError, "Kuota"):
                self.edit()
