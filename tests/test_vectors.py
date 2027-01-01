# SPDX-License-Identifier: MIT
"""Run the shared conformance vectors (vectors/*.json) against the Python reference."""

import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aescii import (AesciiError, Document, canonicalize, check_text, decode_bytes, decode_name,  # noqa: E402
                    encode_bytes, encode_name, verify)

V = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "vectors").glob("*.json")}
COUNT = {"cases": 0}


def gen_str(case, key="text"):
    g = case.get("gen")
    if g is None:
        return case[key]
    return g.get("prefix", "") + g["repeat"] * g["count"] + g.get("suffix", "")


def gen_bytes(case):
    g = case.get("gen")
    if g is None:
        return bytes.fromhex(case["hex"])
    return bytes.fromhex(g["repeat_hex"]) * g["count"]


class VectorCase(unittest.TestCase):
    def rejects(self, fn, case, *args, **kw):
        COUNT["cases"] += 1
        with self.assertRaises(AesciiError) as cm:
            fn(*args, **kw)
        e = cm.exception
        self.assertEqual(e.code, case["error"], str(e))
        for k in ("position", "line", "col"):
            if k in case:
                self.assertEqual(getattr(e, k), case[k], f"{k}: {e}")
        self.assertNotIn("\u202e", str(e))
        return e

    # Layer 0
    def test_text(self):
        for s in V["text"]["valid"]:
            with self.subTest(s=s):
                COUNT["cases"] += 1
                check_text(s)
        for c in V["text"]["invalid"]:
            with self.subTest(c=c):
                self.rejects(check_text, c, c["text"])
        for c in V["text"]["canonicalize"]:
            with self.subTest(c=c):
                if "error" in c:
                    self.rejects(canonicalize, c, bytes.fromhex(c["hex"]))
                else:
                    COUNT["cases"] += 1
                    self.assertEqual(canonicalize(bytes.fromhex(c["hex"])).hex(), c["out_hex"])

    # Layer 1
    def test_bytes(self):
        b = V["bytes"]
        for c in b["valid"]:
            with self.subTest(c=c["name"]):
                COUNT["cases"] += 1
                data = bytes.fromhex(c["hex"])
                wrap = c.get("wrap")
                self.assertEqual(encode_bytes(data, wrap=wrap), c["text"])
                self.assertEqual(decode_bytes(c["text"], wrapped=wrap is not None), data)
                if wrap is None:
                    self.assertEqual(decode_bytes(c["text"], wrapped=True), data)
        for c in b["decode_valid"]:
            with self.subTest(c=c["name"]):
                COUNT["cases"] += 1
                self.assertEqual(decode_bytes(c["text"], wrapped=c["wrapped"]).hex(), c["hex"])
        for c in b["invalid_decode"]:
            with self.subTest(c=c["name"]):
                self.rejects(decode_bytes, c, gen_str(c), wrapped=c["wrapped"])
        for c in b["invalid_encode"]:
            with self.subTest(c=c["name"]):
                self.rejects(encode_bytes, c, gen_bytes(c), wrap=c.get("wrap"))

    # Layer 2
    def test_names(self):
        n = V["names"]
        for c in n["valid"]:
            for prof in ("github", "hf", None):
                with self.subTest(name=c["name"], profile=prof):
                    COUNT["cases"] += 1
                    if prof is None or prof in c["profiles"]:
                        self.assertEqual(encode_name(c["name"], profile=prof), c["slug"])
                        self.assertEqual(decode_name(c["slug"], profile=prof), c["name"])
                    else:
                        with self.assertRaises(AesciiError):
                            encode_name(c["name"], profile=prof)
                        with self.assertRaises(AesciiError):
                            decode_name(c["slug"], profile=prof)
        for c in n["invalid_encode"]:
            with self.subTest(c=c.get("name", c.get("gen"))):
                self.rejects(encode_name, c, gen_str(c, "name"), profile=c["profile"])
        for c in n["invalid_decode"]:
            with self.subTest(c=c.get("slug", c.get("gen"))):
                self.rejects(decode_name, c, gen_str(c, "slug"), profile=c["profile"])
        for c in n["decode_valid"]:
            with self.subTest(c=c):
                COUNT["cases"] += 1
                self.assertEqual(decode_name(c["slug"], profile=c["profile"]), c["name"])
                self.assertEqual(encode_name(c["name"], profile=c["profile"]), c["slug"])

    # Layer 3
    def test_logs(self):
        for c in V["log"]["valid"]:
            with self.subTest(c=c["name"]):
                COUNT["cases"] += 1
                r = verify(c["log"])
                r2 = verify(c["log"].encode("utf-8"))
                self.assertEqual(r, r2)
                for k, v in c["report"].items():
                    self.assertEqual(getattr(r, k), v, k)
        for c in V["log"]["invalid"]:
            with self.subTest(c=c["name"]):
                self.rejects(verify, c, gen_str(c, "log"))

    # Layer 4
    def test_document(self):
        for sc in V["document"]["scenarios"]:
            with self.subTest(sc=sc["name"]):
                COUNT["cases"] += 1
                d = Document()
                for step in sc["steps"]:
                    op = step[0]
                    if op == "intent":
                        d.intent(step[1])
                    elif op == "intent_error":
                        with self.assertRaises(AesciiError) as cm:
                            d.intent(step[1])
                        self.assertEqual(cm.exception.code, step[2])
                    elif op == "set":
                        d.set(step[1], step[2])
                    elif op == "set_repeat":
                        for i in range(step[1]):
                            d.set(f"k{i}", "v")
                    elif op == "set_big":
                        d.set(step[1], "x" * step[2])
                    elif op == "set_number":
                        d.set(step[1], 42)
                    elif op == "clear":
                        d.clear(step[1])
                    elif op == "read":
                        self.assertEqual(d.read(step[1]), step[2])
                    elif op == "commit":
                        r = d.commit()
                        self.assertEqual(r.status, step[1]["status"])
                        if "code" in step[1]:
                            self.assertEqual(r.code, step[1]["code"])
                        if "receipt" in step[1]:
                            self.assertEqual(r.receipt, step[1]["receipt"])
                    elif op == "undo":
                        if "error" in step[1]:
                            with self.assertRaises(AesciiError) as cm:
                                d.undo()
                            self.assertEqual(cm.exception.code, step[1]["error"])
                        else:
                            self.assertEqual(d.undo(), step[1]["receipt"])
                    else:
                        self.fail(op)
                self.assertEqual(d.receipt(), sc["receipt"])
                if "log" in sc:
                    self.assertEqual(d.log_text(), sc["log"])
                rep = verify(d.log_text())
                self.assertEqual(rep.receipt, d.receipt())
                self.assertEqual(rep.state, d.state)

    @classmethod
    def tearDownClass(cls):
        print(f"\n[vectors] python ran {COUNT['cases']} vector cases", file=sys.stderr)


if __name__ == "__main__":
    unittest.main()
