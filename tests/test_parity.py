# SPDX-License-Identifier: MIT
"""Python <-> JS parity on thousands of random inputs (skipped when node is not installed)."""

import json
import pathlib
import random
import shutil
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aescii import (AesciiError, Document, canonicalize, check_text, decode_bytes, decode_name,  # noqa: E402
                    encode_bytes, encode_name, verify)

NODE = shutil.which("node")


def py(c):
    op = c["op"]
    if op == "name-encode":
        return encode_name(c["input"], profile=c["profile"])
    if op == "name-decode":
        return decode_name(c["input"], profile=c["profile"])
    if op == "bytes-encode":
        return encode_bytes(bytes.fromhex(c["input"]), wrap=c.get("wrap"))
    if op == "bytes-decode":
        return decode_bytes(c["input"], wrapped=c["wrapped"]).hex()
    if op == "text-check":
        check_text(c["input"])
        return "ok"
    if op == "canonicalize":
        return canonicalize(bytes.fromhex(c["input"])).hex()
    if op == "log-verify":
        r = verify(c["input"])
        return f"{r.commits}/{r.holds}/{r.undos}/{r.pending}/{r.receipt}"
    if op == "session":
        d = Document()
        for s in c["input"]:
            try:
                getattr(d, s[0])(*s[1:])
            except AesciiError:
                pass
        return d.log_text()
    raise ValueError(op)


def run_py(c):
    try:
        return {"ok": py(c)}
    except AesciiError as e:
        return {"error": e.code, "position": e.position, "line": e.line, "col": e.col}


POOL = ["a", "e", "A", "E", ".", "-", "_", "x", "0", "æ", "Æ", " ", "\u0430", "\uff41", "\u0306", "\u0301",
        "\u200d", "\u202e", "\u212a", "😀", "\u2801", "\u28ff", "\n", "\r", "\t", "\u0000", "\u0085", "\ufeff",
        "\u2028", "é", "\\", '"', "#", "\ud800"]


def rstr(r, lo=0, hi=20, pool=POOL):
    return "".join(r.choice(pool) for _ in range(r.randint(lo, hi)))


def make_cases(seed=2027, n=4000):
    r = random.Random(seed)
    cases = []
    for _ in range(n):
        k = r.randrange(8)
        prof = r.choice(["github", "hf", None])
        if k == 0:
            cases.append({"op": "name-encode", "input": rstr(r, 0, 30), "profile": prof})
        elif k == 1:
            cases.append({"op": "name-decode", "input": rstr(r, 0, 30, ["a", "e", "A", "E", ".", "-", "x", "æ", "_"]),
                          "profile": prof})
        elif k == 2:
            cases.append({"op": "bytes-encode", "input": r.randbytes(r.randint(0, 64)).hex(),
                          "wrap": r.choice([None, 1, 5, 64])})
        elif k == 3:
            cells = "".join(chr(0x2800 + r.randrange(256)) for _ in range(r.randint(0, 20)))
            if r.random() < 0.5:
                i = r.randrange(len(cells) + 1)
                cells = cells[:i] + r.choice(POOL) + cells[i:]
            cases.append({"op": "bytes-decode", "input": cells, "wrapped": r.random() < 0.5})
        elif k == 4:
            cases.append({"op": "text-check", "input": rstr(r, 0, 20)})
        elif k == 5:
            s = rstr(r, 0, 20, [p for p in POOL if p != "\ud800"])
            raw = s.encode("utf-8")
            if r.random() < 0.3:
                raw += bytes([r.choice([0x80, 0xC0, 0xED, 0xF5, 0xFF, 0xE2])])
            cases.append({"op": "canonicalize", "input": raw.hex()})
        elif k == 6:
            steps = [["intent", "objetivo"]]
            for _ in range(r.randint(1, 12)):
                a = r.random()
                if a < 0.5:
                    steps.append(["set", r.choice(["title", "a", "B", "x-1"]), rstr(r, 0, 6)])
                elif a < 0.65:
                    steps.append(["clear", r.choice(["title", "a"])])
                elif a < 0.9:
                    steps.append(["commit"])
                else:
                    steps.append(["undo"])
            steps.append(["commit"])
            cases.append({"op": "session", "input": steps})
        else:
            d = Document()
            d.intent("x")
            d.set("title", "scoræ")
            d.commit()
            s = list(d.log_text())
            for _ in range(r.randint(0, 3)):
                i = r.randrange(len(s) + 1)
                s.insert(i, r.choice(POOL))
            cases.append({"op": "log-verify", "input": "".join(s)})
    return cases


@unittest.skipUnless(NODE, "node is not installed")
class Parity(unittest.TestCase):
    def test_random_parity(self):
        cases = make_cases()
        payload = json.dumps(cases)  # lone surrogates travel as \ud800 escapes
        proc = subprocess.run([NODE, str(ROOT / "tools" / "parity.mjs")], input=payload.encode("ascii"),
                              capture_output=True, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode())
        js = json.loads(proc.stdout)
        self.assertEqual(len(js), len(cases))
        mismatches = []
        for c, j in zip(cases, js):
            p = run_py(c)
            self.assertNotIn("crash", j, j.get("crash"))
            if p != j:
                mismatches.append((c, p, j))
        self.assertEqual(mismatches[:5], [], f"{len(mismatches)} mismatches")
        print(f"\n[parity] {len(cases)} random cases identical in Python and JS", file=sys.stderr)


if __name__ == "__main__":
    unittest.main()
