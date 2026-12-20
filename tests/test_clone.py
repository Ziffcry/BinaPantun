"""Checks for the public starter configuration, without model downloads."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend import ROOT, STATIC, load_corpus, load_env
from generation import Corpus, Gemma, checks, generate_pantun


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

    def test_starter_retry_uses_available_rhymes(self):
        corpus = Corpus(json.loads((ROOT / "examples/pantun.json").read_text(encoding="utf-8")))
        meaning = ["Sahabat sejati penawar hati", "Saat jatuh kau hulur tangan",
                   "Langkah berat kita tempuh bersama", "Budi dikenang sepanjang waktu"]
        for half in range(1, 5):
            with self.subTest(half=half), patch.object(Gemma, "generate") as generate:
                generate.side_effect = ["{}", json.dumps({"lines": meaning[:half]})]
                result = generate_pantun(corpus, Gemma(), "persahabatan", "tema", kerat=half*2)
                self.assertIn("Kata akhir baris 1", generate.call_args.args[0])
                self.assertTrue(result["checks"]["rhyme_hint"])
                self.assertTrue(result["opening_reference_ids"])
                self.assertEqual(result["poem"].splitlines()[half:], meaning[:half])

    def test_public_assets(self):
        for url, file in STATIC.items():
            self.assertTrue(file.is_file(), url)
        self.assertNotIn("/.env", STATIC)
        self.assertNotIn("/data/pantun.json", STATIC)
