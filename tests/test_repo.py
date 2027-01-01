# SPDX-License-Identifier: MIT
"""Repository hygiene: the playground ships the tested module, vectors match their generator,
and every text file in the repo is itself strict æscii text (dogfooding Layer 0)."""

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aescii import AesciiError, check_text  # noqa: E402
from aescii.text import decode_utf8  # noqa: E402

TEXT_SUFFIXES = {".py", ".mjs", ".js", ".json", ".md", ".html", ".css", ".yml", ".toml", ".txt", ".cff"}
TEXT_NAMES = {"LICENSE", "NOTICE", ".gitignore", ".nojekyll"}


class Repo(unittest.TestCase):
    def test_playground_uses_the_tested_module(self):
        self.assertEqual((ROOT / "docs" / "aescii.js").read_bytes(), (ROOT / "js" / "aescii.mjs").read_bytes(),
                         "run: cp js/aescii.mjs docs/aescii.js")

    def test_vectors_match_generator(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = subprocess.run([sys.executable, str(ROOT / "tools" / "make_vectors.py"), tmp], capture_output=True)
            self.assertEqual(p.returncode, 0, p.stderr.decode()[-2000:])
            for p in sorted((ROOT / "vectors").glob("*.json")):
                self.assertEqual((pathlib.Path(tmp) / p.name).read_bytes(), p.read_bytes(),
                                 f"{p.name} is stale: run python tools/make_vectors.py")
                json.loads(p.read_text(encoding="utf-8"))

    def test_every_text_file_is_aescii(self):
        checked = 0
        for p in sorted(ROOT.rglob("*")):
            rel = p.relative_to(ROOT).as_posix()
            if not p.is_file() or rel.startswith(".git/") or "__pycache__" in rel or "node_modules" in rel:
                continue
            if p.suffix not in TEXT_SUFFIXES and p.name not in TEXT_NAMES:
                continue
            with self.subTest(file=rel):
                try:
                    check_text(decode_utf8(p.read_bytes()))
                except AesciiError as e:
                    self.fail(f"{rel}: {e}")
                checked += 1
        self.assertGreater(checked, 20)


if __name__ == "__main__":
    unittest.main()
