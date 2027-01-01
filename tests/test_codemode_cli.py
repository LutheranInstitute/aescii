# SPDX-License-Identifier: MIT
"""Code-mode runner and CLI tests."""

import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aescii import Document, verify  # noqa: E402
from aescii.codemode import run_program  # noqa: E402


def fresh():
    d = Document()
    d.intent("pon el título")
    return d


class CodeMode(unittest.TestCase):
    def test_commit_and_undo(self):
        d = fresh()
        r = run_program('doc.set("title", "scoræ")\ndoc.commit()', d)
        self.assertEqual(r.status, "COMMIT")
        self.assertEqual(d.state, {"title": "scoræ"})
        r2 = run_program('doc.set("body", doc.read("title") + " · partitura")\ndoc.commit()', d)
        self.assertEqual(r2.status, "COMMIT")
        self.assertEqual(d.read("body"), "scoræ · partitura")
        d.undo()
        self.assertEqual(d.state, {"title": "scoræ"})
        self.assertEqual(verify(d.log_text()).receipt, d.receipt())

    def test_no_commit_applies_nothing(self):
        d = fresh()
        r = run_program('doc.set("title", "x")', d)
        self.assertEqual(r.status, "HOLD")
        self.assertEqual(d.state, {})

    def test_invalid_value_holds(self):
        d = fresh()
        r = run_program('doc.set("title", "a\\u202eb")\ndoc.commit()', d)
        self.assertEqual((r.status, r.code), ("HOLD", "E_TEXT_BIDI"))
        self.assertEqual(d.state, {})

    def test_exception_holds(self):
        d = fresh()
        r = run_program('doc.set("title", "x")\nraise ValueError("boom \\u202e")', d)
        self.assertEqual(r.status, "HOLD")
        self.assertIn("U+202E", r.reason)
        self.assertEqual(d.state, {})
        verify(d.log_text())

    def test_double_commit_holds(self):
        d = fresh()
        r = run_program('doc.set("a", "1")\ndoc.commit()\ndoc.set("b", "2")\ndoc.commit()', d)
        self.assertEqual(r.status, "HOLD")
        self.assertEqual(d.state, {})

    def test_timeout_holds(self):
        d = fresh()
        r = run_program("while True:\n    pass", d, timeout=1)
        self.assertEqual(r.status, "HOLD")
        self.assertIn("time limit", r.reason)

    def test_output_flood_holds(self):
        d = fresh()
        r = run_program('import sys\nsys.__stdout__.write("x" * 5_000_000)\ndoc.set("a", "1")\ndoc.commit()', d)
        self.assertEqual(r.status, "HOLD")
        self.assertEqual(d.state, {})

    def test_print_does_not_break_results(self):
        d = fresh()
        r = run_program('print("debug", doc.read("a"))\ndoc.set("a", "1")\ndoc.commit()', d)
        self.assertEqual(r.status, "COMMIT")

    def test_non_string_values_are_rejected_not_reprd(self):
        for prog in ('doc.set("a", b"x")\ndoc.commit()', 'doc.set("a", 42)\ndoc.commit()',
                     'doc.set(1, "x")\ndoc.commit()', 'doc.set("a", None)\ndoc.commit()'):
            d = fresh()
            r = run_program(prog, d)
            self.assertEqual(r.status, "HOLD", prog)
            self.assertIn(r.code, ("E_TYPE", "E_DOC_KEY"), prog)
            self.assertEqual(d.state, {})

    def test_grandchild_is_killed_on_timeout(self):
        d = fresh()
        with tempfile.TemporaryDirectory() as tmp:
            mark = os.path.join(tmp, "alive")
            prog = ("import subprocess, sys\n"
                    f"subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(3); open({mark!r}, \"w\").write(\"x\")'])\n"
                    "while True:\n    pass\n")
            r = run_program(prog, d, timeout=1)
            self.assertEqual(r.status, "HOLD")
            import time
            time.sleep(3.5)
            if os.name == "posix":
                self.assertFalse(os.path.exists(mark), "grandchild survived the timeout")

    def test_no_intent_holds(self):
        d = Document()
        r = run_program('doc.set("a", "1")\ndoc.commit()', d)
        self.assertEqual((r.status, r.code), ("HOLD", "E_LOG_NO_INTENT"))


class CLI(unittest.TestCase):
    def run_cli(self, *args, stdin=b""):
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        return subprocess.run([sys.executable, "-m", "aescii", *args], input=stdin, capture_output=True, env=env)

    def test_names(self):
        p = self.run_cli("name-encode", "scoræ", "--profile", "hf")
        self.assertEqual((p.returncode, p.stdout), (0, b"scorae\n"))
        p = self.run_cli("name-decode", "a.erial", "--profile", "github")
        self.assertEqual((p.returncode, p.stdout), (0, b"aerial\n"))
        p = self.run_cli("name-encode", "a.e")
        self.assertEqual(p.returncode, 1)
        self.assertIn(b"E_NAME_RESERVED_SEQ", p.stderr)

    def test_bytes_roundtrip(self):
        data = bytes(range(256)) * 3
        enc = self.run_cli("bytes-encode", "--wrap", "64", stdin=data)
        self.assertEqual(enc.returncode, 0)
        dec = self.run_cli("bytes-decode", "--wrapped", stdin=enc.stdout)
        self.assertEqual(dec.stdout, data)
        bad = self.run_cli("bytes-decode", stdin=enc.stdout)
        self.assertEqual(bad.returncode, 1)

    def test_log_verify(self):
        d = fresh()
        d.set("title", "scoræ")
        d.commit()
        with tempfile.NamedTemporaryFile("wb", suffix=".log", delete=False) as f:
            f.write(d.log_text().encode("utf-8"))
        try:
            p = self.run_cli("log-verify", f.name)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn(d.receipt().encode(), p.stdout)
            p = self.run_cli("log-verify", "--json", f.name)
            self.assertIn(b'"commits": 1', p.stdout)
        finally:
            os.unlink(f.name)
        p = self.run_cli("log-verify", stdin=b"not a log\n")
        self.assertEqual(p.returncode, 1)
        self.assertIn(b"line 1", p.stderr)

    def test_text_check(self):
        self.assertEqual(self.run_cli("text-check", stdin="hola æ\n".encode()).returncode, 0)
        p = self.run_cli("text-check", stdin=b"a\tb")
        self.assertEqual(p.returncode, 1)
        self.assertIn(b"line 1, col 2", p.stderr)

    def test_usage(self):
        self.assertEqual(self.run_cli().returncode, 2)
        self.assertEqual(self.run_cli("log-verify", "/nonexistent/file").returncode, 2)


if __name__ == "__main__":
    unittest.main()
