# SPDX-License-Identifier: MIT
"""Property and fuzz tests with fixed seeds (stdlib random only, no network)."""

import itertools
import pathlib
import random
import sys
import time
import unicodedata
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aescii import (AesciiError, Document, canonicalize, check_text, decode_bytes, decode_name,  # noqa: E402
                    encode_bytes, encode_name, verify)
from aescii.document import literal, parse_literal  # noqa: E402

N = 3000  # random cases per property


def rand_name(r: random.Random, alphabet: str, lo=1, hi=24) -> str:
    return "".join(r.choice(alphabet) for _ in range(r.randint(lo, hi)))


class Layer1(unittest.TestCase):
    def test_roundtrip_random(self):
        r = random.Random(1963)
        for _ in range(N):
            data = r.randbytes(r.randint(0, 300))
            wrap = r.choice([None, 1, 7, 64, 80])
            t = encode_bytes(data, wrap=wrap)
            self.assertEqual(decode_bytes(t, wrapped=wrap is not None), data)
            self.assertEqual(len(t.replace("\n", "")), len(data))
            if wrap:
                crlf = t.replace("\n", "\r\n")
                self.assertEqual(decode_bytes(crlf, wrapped=True), data)

    def test_every_foreign_char_rejected(self):
        r = random.Random(1992)
        for _ in range(N):
            o = r.randrange(0x110000)
            if 0x2800 <= o <= 0x28FF:
                continue
            with self.assertRaises(AesciiError) as cm:
                decode_bytes("\u2801" + chr(o))
            self.assertEqual((cm.exception.code, cm.exception.position), ("E_BYTES_CHAR", 1))

    def test_large_is_linear(self):
        data = random.Random(7).randbytes(4 * 1024 * 1024)
        t0 = time.perf_counter()
        self.assertEqual(decode_bytes(encode_bytes(data)), data)
        self.assertLess(time.perf_counter() - t0, 10)


class Layer2(unittest.TestCase):
    TRICKY = "aAeE.æÆx"

    def test_exhaustive_small_alphabet(self):
        """Every string up to length 6 over the tricky alphabet: round-trip and injectivity."""
        seen = {}
        accepted = 0
        for n in range(1, 7):
            for t in itertools.product(self.TRICKY, repeat=n):
                name = "".join(t)
                try:
                    slug = encode_name(name, profile=None)
                except AesciiError as e:
                    self.assertEqual(e.code, "E_NAME_RESERVED_SEQ", name)
                    continue
                accepted += 1
                self.assertEqual(decode_name(slug, profile=None), name)
                self.assertNotIn(slug, seen, f"collision {name!r} {seen.get(slug)!r}")
                seen[slug] = name
        self.assertGreater(accepted, 100000)

    def test_every_decodable_slug_is_canonical(self):
        """Every ASCII slug up to length 7 over 'aAeE.x' either decodes to a name that re-encodes to it
        or is rejected with a named reason (never E_NAME_NONCANONICAL)."""
        for n in range(1, 8):
            for t in itertools.product("aAeE.x", repeat=n):
                slug = "".join(t)
                try:
                    name = decode_name(slug, profile=None)
                except AesciiError as e:
                    self.assertEqual(e.code, "E_NAME_MIXED_PAIR", slug)
                    continue
                self.assertEqual(encode_name(name, profile=None), slug)

    def test_random_roundtrip_profiles(self):
        r = random.Random(2027)
        alpha = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-æÆaeAE"
        ok = 0
        for _ in range(N * 3):
            name = rand_name(r, alpha, 1, 60)
            for prof in ("github", "hf", None):
                try:
                    slug = encode_name(name, profile=prof)
                except AesciiError:
                    continue
                ok += 1
                self.assertEqual(decode_name(slug, profile=prof), name)
                self.assertTrue(slug.isascii())
        self.assertGreater(ok, N)

    def test_random_unicode_never_transliterated(self):
        r = random.Random(1517)
        allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-æÆ")
        for _ in range(N):
            o = r.randrange(0x80, 0x110000)
            ch = chr(o)
            if ch in allowed:
                continue
            with self.assertRaises(AesciiError) as cm:
                encode_name("x" + ch, profile=None)
            want = "E_NAME_NOT_NFC" if all(c in allowed for c in unicodedata.normalize("NFC", ch)) else "E_NAME_CHAR"
            self.assertEqual((cm.exception.code, cm.exception.position), (want, 1))


class Layer0And3(unittest.TestCase):
    def test_fast_scan_matches_classify_on_every_code_point(self):
        from aescii.text import _FORBIDDEN, classify
        bad = [o for o in range(0x110000) if (classify(o) is not None) != bool(_FORBIDDEN.match(chr(o)))]
        self.assertEqual(bad, [])

    def test_literal_roundtrip(self):
        r = random.Random(33)
        pool = 'ab "\\\n\u00e6\u2801😀\u200d'
        for _ in range(N):
            v = rand_name(r, pool, 0, 40)
            lit = literal(v)
            self.assertNotIn("\n", lit)
            self.assertEqual(parse_literal(lit, 0), (v, len(lit)))

    def test_canonicalize_idempotent(self):
        r = random.Random(95)
        pool = ["a", "é", "e\u0301", "\r\n", "\n", "æ", " ", "⠁", "A\u030a"]
        for _ in range(N):
            s = "".join(r.choice(pool) for _ in range(r.randint(0, 30)))
            out = canonicalize(s.encode("utf-8"))
            self.assertEqual(canonicalize(out), out)
            check_text(out.decode("utf-8"))

    def test_random_sessions_verify(self):
        """Random agent sessions: every log the Document writes verifies, and tampering is caught."""
        r = random.Random(128)
        keys = ["title", "body", "a", "b.c", "x-1"]
        values = ["scoræ", "", "línea\nnueva", 'comillas "y" \\', "⠁⠂", "bad\u202e", "e\u0301"]
        for _ in range(300):
            d = Document()
            d.intent("objetivo")
            for _ in range(r.randint(1, 25)):
                act = r.random()
                if act < 0.5:
                    d.set(r.choice(keys), r.choice(values))
                elif act < 0.65:
                    d.clear(r.choice(keys))
                elif act < 0.9:
                    d.commit()
                else:
                    try:
                        d.undo()
                    except AesciiError as e:
                        self.assertIn(e.code, ("E_LOG_NOTHING_TO_UNDO", "E_LOG_STATE"))
            d.commit()
            log = d.log_text()
            rep = verify(log)
            self.assertEqual(rep.receipt, d.receipt())
            self.assertEqual(rep.state, d.state)
            lines = log.split("\n")
            idx = [i for i, l in enumerate(lines) if l.startswith("RECEIPT ")]
            if idx:
                i = r.choice(idx)
                bad = lines[:]
                last = "0" if bad[i][-1] != "0" else "1"
                bad[i] = bad[i][:-1] + last
                with self.assertRaises(AesciiError) as cm:
                    verify("\n".join(bad))
                self.assertEqual((cm.exception.code, cm.exception.line), ("E_LOG_RECEIPT_MISMATCH", i + 1))

    def test_log_fuzz_never_crashes(self):
        """Mutated logs either verify or raise AesciiError, never anything else."""
        r = random.Random(1024)
        d = Document()
        d.intent("x")
        d.set("title", "scoræ")
        d.commit()
        d.undo()
        base = d.log_text()
        alphabet = ['"', "\\", " ", "\n", "#", "a", "\u202e", "\r", "\t", "RECEIPT", "COMMIT host", "æ"]
        for _ in range(N):
            s = list(base)
            for _ in range(r.randint(1, 4)):
                i = r.randrange(len(s) + 1)
                if r.random() < 0.5 and s:
                    del s[min(i, len(s) - 1)]
                else:
                    s.insert(i, r.choice(alphabet))
            try:
                verify("".join(s))
            except AesciiError:
                pass

    def test_verify_budget(self):
        """Many commits of a large document hit the hashing budget instead of running for minutes."""
        from aescii import log as logmod
        big = "x" * 60000
        d = Document()
        d.intent("x")
        for i in range(16):
            d.set(f"k{i}", big)
        d.commit()
        old = logmod.MAX_HASH_BYTES
        try:
            logmod.MAX_HASH_BYTES = 500_000
            with self.assertRaises(AesciiError) as cm:
                verify(d.log_text())
            self.assertEqual(cm.exception.code, "E_TOO_LARGE")
        finally:
            logmod.MAX_HASH_BYTES = old
        self.assertEqual(verify(d.log_text()).commits, 1)


if __name__ == "__main__":
    unittest.main()
