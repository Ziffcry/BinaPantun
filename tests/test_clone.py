"""Checks for the public starter configuration, without model downloads."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend import ROOT, STATIC, load_corpus, load_env
from generation import Gemma, checks


class CloneTests(unittest.TestCase):
    def test_example_config_and_plain_defaults(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {}, clear=True):
            with patch("backend.ROOT", Path(d)):
                self.assertEqual(Gemma().model, "gemma3:4b")
                (Path(d) / ".env").write_bytes((ROOT / ".env.example").read_bytes())
                load_env()
                self.assertEqual(Gemma().backend, "ollama")
                self.assertEqual(Gemma().model, "gemma3:4b")
                self.assertFalse(os.getenv("BINA_PANTUN_GEMINI_API_KEY"))

    def test_local_key_setup(self):
        from gemini_key import active_key
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {}, clear=True):
            with patch("backend.ROOT", Path(d)), patch("gemini_key.stored_key", return_value=""):
                config = (ROOT / ".env.example").read_text(encoding="utf-8")
                key = "local-test-value"
                (Path(d) / ".env").write_text(config.replace(
                    "BINA_PANTUN_GEMINI_API_KEY=", "BINA_PANTUN_GEMINI_API_KEY=" + key), encoding="utf-8")
                load_env()
                self.assertEqual(active_key(), key)
                self.assertEqual(os.getenv("PORT"), "5175")

    def test_clean_clone_and_local_override(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "examples").mkdir()
            (root / "examples/pantun.json").write_bytes((ROOT / "examples/pantun.json").read_bytes())
            starter = load_corpus(root)
            self.assertTrue(starter.search("persahabatan"))
            self.assertEqual(len(starter.identities), len(starter.records))
            for record in starter.records:
                self.assertTrue(checks(record["lines"])["four_lines"])
                self.assertTrue(checks(record["lines"])["rhyme_hint"])
                self.assertTrue(record["sources"][0]["file"])
            (root / "data").mkdir()
            one = starter.records[:1]
            (root / "data/pantun.json").write_text(json.dumps(one), encoding="utf8")
            self.assertEqual(load_corpus(root).records, one)

    def test_public_assets(self):
        for url, file in STATIC.items():
            self.assertTrue(file.is_file(), url)
        self.assertNotIn("/.env", STATIC)
        self.assertNotIn("/data/pantun.json", STATIC)
