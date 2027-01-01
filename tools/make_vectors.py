#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Write vectors/*.json. Expected values are written by hand here or computed from first
principles (chr(0x2800 + b), hashlib over hand-built canonical bytes), never by calling
the aescii package, so the vectors check the implementations instead of echoing them.

Byte-for-byte parity between Python and JS on random inputs is checked separately by
tests/test_parity.py, which drives js/aescii.mjs through node.
"""

import hashlib
import json
import pathlib
import random
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "vectors"
DOC = "\u00e6scii-doc 0.1\n"
HDR = "\u00e6scii-log 0.1"


def cells(bs: bytes) -> str:
    return "".join(chr(0x2800 + b) for b in bs)


def doc_receipt(lines: list[str]) -> str:
    return hashlib.sha256((DOC + "".join(l + "\n" for l in lines)).encode("utf-8")).hexdigest()


VISIBLE_ONLY = re.compile("[\u0000-\u0009\u000b-\u001f\u007f-\u009f\u061c\u180e\u200b-\u200f\u2028-\u202e"
                          "\u2060-\u2069\ufe00-\ufe0f\ufeff\ud800-\udfff\u0300-\u036f\u212a\u212b]")


def dump(name: str, obj) -> None:
    """Vector files are themselves visible text: anything invisible, combining or confusing is escaped."""
    s = json.dumps(obj, ensure_ascii=False, indent=1)
    s = VISIBLE_ONLY.sub(lambda m: "\\u%04x" % ord(m.group()), s)
    (OUT / name).write_text(s + "\n", encoding="utf-8")


# ------------------------------------------------------------------ Layer 0 · text
text = {
    "valid": [
        "", "hola\n", "scoræ · partitura\nsegunda línea\n", "⠁⠂⠃ braille is text",
        "familia 👨\u200d👩\u200d👧 (ZWJ is allowed in text)", "क्\u200dष", "مرحبا", "trailing spaces   \n",
        "Æ æ « » ¿ ¡ ñ", "\n\n\n",
    ],
    "invalid": [
        {"text": "\t", "error": "E_TEXT_CONTROL", "line": 1, "col": 1},
        {"text": "a\r\nb", "error": "E_TEXT_CONTROL", "line": 1, "col": 2},
        {"text": "x\u0000", "error": "E_TEXT_CONTROL", "line": 1, "col": 2},
        {"text": "del\u007f", "error": "E_TEXT_CONTROL", "line": 1, "col": 4},
        {"text": "nel\u0085", "error": "E_TEXT_CONTROL", "line": 1, "col": 4},
        {"text": "ok\n\u001b[31m", "error": "E_TEXT_CONTROL", "line": 2, "col": 1},
        {"text": "abc\u202edef", "error": "E_TEXT_BIDI", "line": 1, "col": 4},
        {"text": "\u2066x", "error": "E_TEXT_BIDI", "line": 1, "col": 1},
        {"text": "\u061c", "error": "E_TEXT_BIDI", "line": 1, "col": 1},
        {"text": "zero\u200bwidth", "error": "E_TEXT_INVISIBLE", "line": 1, "col": 5},
        {"text": "x\u2060", "error": "E_TEXT_INVISIBLE", "line": 1, "col": 2},
        {"text": "\ufeffhola", "error": "E_TEXT_BOM", "line": 1, "col": 1},
        {"text": "x\ufeff", "error": "E_TEXT_INVISIBLE", "line": 1, "col": 2},
        {"text": "a\u2028b", "error": "E_TEXT_SEPARATOR", "line": 1, "col": 2},
        {"text": "e\u0301", "error": "E_TEXT_NOT_NFC", "line": 1},
        {"text": "ok\na\u0306", "error": "E_TEXT_NOT_NFC", "line": 2},
        {"text": "x\ud800", "error": "E_TEXT_SURROGATE", "line": 1, "col": 2},
        {"text": "😀\t", "error": "E_TEXT_CONTROL", "line": 1, "col": 2},
    ],
    "canonicalize": [
        {"hex": "efbbbf686f6c610d0a", "out_hex": "686f6c610a"},
        {"hex": "65cc81", "out_hex": "c3a9"},
        {"hex": "610d0a620d0a", "out_hex": "610a620a"},
        {"hex": "", "out_hex": ""},
        {"hex": "610d62", "error": "E_TEXT_CONTROL", "line": 1, "col": 2},
        {"hex": "c328", "error": "E_TEXT_UTF8", "position": 0},
        {"hex": "c0af", "error": "E_TEXT_UTF8", "position": 0},
        {"hex": "eda080", "error": "E_TEXT_UTF8", "position": 0},
        {"hex": "61e282", "error": "E_TEXT_UTF8", "position": 1},
        {"hex": "61f5", "error": "E_TEXT_UTF8", "position": 1},
        {"hex": "f4908080", "error": "E_TEXT_UTF8", "position": 0},
        {"hex": "ff", "error": "E_TEXT_UTF8", "position": 0},
        {"hex": "0961", "error": "E_TEXT_CONTROL", "line": 1, "col": 1},
        {"hex": "efbbbfefbbbf61", "error": "E_TEXT_BOM", "line": 1, "col": 1},
    ],
}

# ------------------------------------------------------------------ Layer 1 · bytes
rnd = random.Random(1517)
rand_small = bytes(rnd.randrange(256) for _ in range(1024))
all256 = bytes(range(256))
byts = {
    "valid": [
        {"name": "empty", "hex": "", "text": ""},
        {"name": "hola", "hex": b"hola".hex(), "text": cells(b"hola")},
        {"name": "all 256 byte values", "hex": all256.hex(), "text": cells(all256)},
        {"name": "all 256 reversed", "hex": all256[::-1].hex(), "text": cells(all256[::-1])},
        {"name": "random 1024 (seed 1517)", "hex": rand_small.hex(), "text": cells(rand_small)},
        {"name": "wrap 4", "hex": bytes(range(10)).hex(), "wrap": 4,
         "text": cells(bytes(range(4))) + "\n" + cells(bytes(range(4, 8))) + "\n" + cells(bytes(range(8, 10)))},
        {"name": "wrap exact multiple has no trailing LF", "hex": bytes(range(8)).hex(), "wrap": 4,
         "text": cells(bytes(range(4))) + "\n" + cells(bytes(range(4, 8)))},
        {"name": "wrap 1", "hex": "0102", "wrap": 1, "text": "\u2801\n\u2802"},
        {"name": "wrap empty", "hex": "", "wrap": 3, "text": ""},
    ],
    "decode_valid": [
        {"name": "CRLF in wrapped mode", "text": "\u2801\u2802\r\n\u2803", "wrapped": True, "hex": "010203"},
        {"name": "trailing LF", "text": "\u2801\n", "wrapped": True, "hex": "01"},
        {"name": "leading and blank lines", "text": "\n\n\u2801\n\n\u2802\r\n", "wrapped": True, "hex": "0102"},
        {"name": "only line breaks", "text": "\n\r\n", "wrapped": True, "hex": ""},
    ],
    "invalid_decode": [
        {"name": "LF in strict mode", "text": "\u2801\n\u2802", "wrapped": False, "error": "E_BYTES_CHAR", "position": 1},
        {"name": "space", "text": "\u2801 \u2802", "wrapped": True, "error": "E_BYTES_CHAR", "position": 1},
        {"name": "ordinary space is not U+2800", "text": " ", "wrapped": False, "error": "E_BYTES_CHAR", "position": 0},
        {"name": "ASCII letter", "text": "A", "wrapped": False, "error": "E_BYTES_CHAR", "position": 0},
        {"name": "just above the block", "text": "\u28ff\u2900", "wrapped": False, "error": "E_BYTES_CHAR", "position": 1},
        {"name": "just below the block", "text": "\u27ff", "wrapped": False, "error": "E_BYTES_CHAR", "position": 0},
        {"name": "BOM", "text": "\ufeff\u2801", "wrapped": True, "error": "E_BYTES_CHAR", "position": 0},
        {"name": "lone CR", "text": "\u2801\r\u2802", "wrapped": True, "error": "E_BYTES_CHAR", "position": 1},
        {"name": "CR at end", "text": "\u2801\r", "wrapped": True, "error": "E_BYTES_CHAR", "position": 1},
        {"name": "LF CR", "text": "\u2801\n\r", "wrapped": True, "error": "E_BYTES_CHAR", "position": 2},
        {"name": "tab in wrapped mode", "text": "\u2801\t", "wrapped": True, "error": "E_BYTES_CHAR", "position": 1},
        {"name": "line separator", "text": "\u2028", "wrapped": True, "error": "E_BYTES_CHAR", "position": 0},
        {"name": "astral after two cells", "text": "\u2801\u2802😀", "wrapped": False, "error": "E_BYTES_CHAR", "position": 2},
        {"name": "position counts code points", "text": "😀", "wrapped": True, "error": "E_BYTES_CHAR", "position": 0},
        {"name": "combining mark", "text": "\u2801\u0301", "wrapped": False, "error": "E_BYTES_CHAR", "position": 1},
        {"name": "no-break space", "text": "\u00a0", "wrapped": False, "error": "E_BYTES_CHAR", "position": 0},
        {"name": "zero width joiner", "text": "\u2801\u200d\u2802", "wrapped": False, "error": "E_BYTES_CHAR", "position": 1},
        {"name": "bidi override", "text": "\u202e\u2801", "wrapped": False, "error": "E_BYTES_CHAR", "position": 0},
        {"name": "lone surrogate", "text": "\u2801\udc00", "wrapped": False, "error": "E_BYTES_CHAR", "position": 1},
        {"name": "16 MiB + 1 cells", "gen": {"repeat": "\u2800", "count": 16 * 1024 * 1024 + 1},
         "wrapped": False, "error": "E_TOO_LARGE"},
    ],
    "invalid_encode": [
        {"name": "wrap 0", "hex": "00", "wrap": 0, "error": "E_WRAP"},
        {"name": "negative wrap", "hex": "00", "wrap": -1, "error": "E_WRAP"},
        {"name": "16 MiB + 1 bytes", "gen": {"repeat_hex": "00", "count": 16 * 1024 * 1024 + 1}, "error": "E_TOO_LARGE"},
    ],
    "limits": {"max_bytes": 16 * 1024 * 1024},
}

# ------------------------------------------------------------------ Layer 2 · names
B, G, H = ["github", "hf"], ["github"], ["hf"]
names = {
    "valid": [
        {"name": "scoræ", "slug": "scorae", "profiles": B},
        {"name": "æscii", "slug": "aescii", "profiles": B},
        {"name": "aescii", "slug": "a.escii", "profiles": B},
        {"name": "aerial", "slug": "a.erial", "profiles": B},
        {"name": "Æther", "slug": "AEther", "profiles": B},
        {"name": "æ", "slug": "ae", "profiles": B},
        {"name": "Æ", "slug": "AE", "profiles": B},
        {"name": "ae", "slug": "a.e", "profiles": B},
        {"name": "AE", "slug": "A.E", "profiles": B},
        {"name": "Ae", "slug": "A.e", "profiles": B},
        {"name": "aE", "slug": "a.E", "profiles": B},
        {"name": "aeae", "slug": "a.ea.e", "profiles": B},
        {"name": "aæe", "slug": "aaee", "profiles": B},
        {"name": "æ.e", "slug": "ae.e", "profiles": B},
        {"name": "æe", "slug": "aee", "profiles": B},
        {"name": "aæ", "slug": "aae", "profiles": B},
        {"name": "ææ", "slug": "aeae", "profiles": B},
        {"name": "æÆ", "slug": "aeAE", "profiles": B},
        {"name": "a.æ", "slug": "a.ae", "profiles": B},
        {"name": "a.a", "slug": "a.a", "profiles": B},
        {"name": "molt-photos", "slug": "molt-photos", "profiles": B},
        {"name": "Orbit_Score_0.1", "slug": "Orbit_Score_0.1", "profiles": B},
        {"name": "_x_", "slug": "_x_", "profiles": B},
        {"name": "æ.", "slug": "ae.", "profiles": G},
        {"name": "-æ", "slug": "-ae", "profiles": G},
        {"name": "a..æ", "slug": "a..ae", "profiles": G},
        {"name": "x--y", "slug": "x--y", "profiles": G},
        {"name": "x" * 96, "slug": "x" * 96, "profiles": B},
        {"name": "x" * 100, "slug": "x" * 100, "profiles": G},
        {"name": "æ" * 48, "slug": "ae" * 48, "profiles": B},
        {"name": "æ" * 50, "slug": "ae" * 50, "profiles": G},
        {"name": "ae" * 32, "slug": "a.e" * 32, "profiles": B},
        {"name": "git", "slug": "git", "profiles": B},
        {"name": "x.gitx", "slug": "x.gitx", "profiles": B},
    ],
    "invalid_encode": [
        {"name": "", "profile": "github", "error": "E_NAME_EMPTY"},
        {"name": "a.e", "profile": "github", "error": "E_NAME_RESERVED_SEQ", "position": 0},
        {"name": "scora.e", "profile": "hf", "error": "E_NAME_RESERVED_SEQ", "position": 4},
        {"name": "xA.E", "profile": "github", "error": "E_NAME_RESERVED_SEQ", "position": 1},
        {"name": "a.E", "profile": None, "error": "E_NAME_RESERVED_SEQ", "position": 0},
        {"name": "A.e", "profile": None, "error": "E_NAME_RESERVED_SEQ", "position": 0},
        {"name": "æa.e", "profile": "github", "error": "E_NAME_RESERVED_SEQ", "position": 1},
        {"name": "scorа", "profile": "github", "error": "E_NAME_CHAR", "position": 4, "note": "Cyrillic а U+0430"},
        {"name": "ｓcoræ", "profile": "github", "error": "E_NAME_CHAR", "position": 0, "note": "fullwidth s"},
        {"name": "a\u0306", "profile": "github", "error": "E_NAME_CHAR", "position": 1, "note": "NFD; NFC is ă, not ASCII"},
        {"name": "æ\u0301", "profile": "github", "error": "E_NAME_CHAR", "position": 1, "note": "NFC is ǽ"},
        {"name": "\u01fd", "profile": "github", "error": "E_NAME_CHAR", "position": 0, "note": "ǽ precomposed"},
        {"name": "\u212a", "profile": "github", "error": "E_NAME_NOT_NFC", "position": 0, "note": "KELVIN SIGN, NFC is K"},
        {"name": "ok\u212a", "profile": "hf", "error": "E_NAME_NOT_NFC", "position": 2},
        {"name": "\u212b", "profile": "github", "error": "E_NAME_CHAR", "position": 0, "note": "ANGSTROM SIGN, NFC Å"},
        {"name": "sco\u200dræ", "profile": "github", "error": "E_NAME_CHAR", "position": 3, "note": "ZWJ"},
        {"name": "sco\u200cræ", "profile": "github", "error": "E_NAME_CHAR", "position": 3, "note": "ZWNJ"},
        {"name": "\u202escoræ", "profile": "github", "error": "E_NAME_CHAR", "position": 0, "note": "RLO"},
        {"name": "scor æ", "profile": "github", "error": "E_NAME_CHAR", "position": 4},
        {"name": "a/b", "profile": "github", "error": "E_NAME_CHAR", "position": 1},
        {"name": "\u0391ther", "profile": "github", "error": "E_NAME_CHAR", "position": 0, "note": "Greek Alpha"},
        {"name": "\u0131", "profile": "github", "error": "E_NAME_CHAR", "position": 0, "note": "dotless i"},
        {"name": "straße", "profile": "github", "error": "E_NAME_CHAR", "position": 4},
        {"name": "x😀", "profile": "github", "error": "E_NAME_CHAR", "position": 1},
        {"name": "😀\u202e", "profile": "github", "error": "E_NAME_CHAR", "position": 0},
        {"name": "x\ud800", "profile": "github", "error": "E_NAME_CHAR", "position": 1, "note": "lone surrogate"},
        {"name": "tab\t", "profile": "github", "error": "E_NAME_CHAR", "position": 3},
        {"name": "\u00e6\ufe0f", "profile": "github", "error": "E_NAME_CHAR", "position": 1, "note": "variation selector"},
        {"name": "æ.", "profile": "hf", "error": "E_PROFILE_EDGE", "position": 2},
        {"name": "-x", "profile": "hf", "error": "E_PROFILE_EDGE", "position": 0},
        {"name": ".x", "profile": "hf", "error": "E_PROFILE_EDGE", "position": 0},
        {"name": "a..æ", "profile": "hf", "error": "E_PROFILE_RUN", "position": 1},
        {"name": "x--y", "profile": "hf", "error": "E_PROFILE_RUN", "position": 1},
        {"name": ".", "profile": "github", "error": "E_PROFILE_RESERVED"},
        {"name": "..", "profile": "github", "error": "E_PROFILE_RESERVED"},
        {"name": ".", "profile": "hf", "error": "E_PROFILE_EDGE", "position": 0},
        {"name": "..", "profile": "hf", "error": "E_PROFILE_RUN", "position": 0},
        {"name": "scoræ.git", "profile": "github", "error": "E_PROFILE_GIT_SUFFIX", "position": 6},
        {"name": "x.GIT", "profile": "hf", "error": "E_PROFILE_GIT_SUFFIX", "position": 1},
        {"name": "x" * 101, "profile": "github", "error": "E_PROFILE_LENGTH"},
        {"name": "x" * 97, "profile": "hf", "error": "E_PROFILE_LENGTH"},
        {"name": "æ" * 51, "profile": "github", "error": "E_PROFILE_LENGTH", "note": "encoding doubles æ"},
        {"name": "ae" * 34, "profile": "github", "error": "E_PROFILE_LENGTH", "note": "68 chars become 102"},
        {"gen": {"repeat": "x", "count": 256}, "profile": "github", "error": "E_PROFILE_LENGTH"},
        {"gen": {"repeat": "x", "count": 257}, "profile": "github", "error": "E_NAME_TOO_LONG"},
        {"gen": {"repeat": "😀", "count": 300}, "profile": "github", "error": "E_NAME_TOO_LONG"},
        {"gen": {"repeat": "x", "count": 1000000}, "profile": None, "error": "E_NAME_TOO_LONG"},
        {"name": "x", "profile": "gitlab", "error": "E_PROFILE_UNKNOWN"},
    ],
    "invalid_decode": [
        {"slug": "", "profile": "github", "error": "E_NAME_EMPTY"},
        {"slug": "Ae", "profile": "github", "error": "E_NAME_MIXED_PAIR", "position": 0},
        {"slug": "saE", "profile": "hf", "error": "E_NAME_MIXED_PAIR", "position": 1},
        {"slug": "scoraé", "profile": "github", "error": "E_PROFILE_CHAR", "position": 5},
        {"slug": "scoræ", "profile": None, "error": "E_PROFILE_CHAR", "position": 4},
        {"slug": "a b", "profile": "github", "error": "E_PROFILE_CHAR", "position": 1},
        {"slug": "ae.", "profile": "hf", "error": "E_PROFILE_EDGE", "position": 2},
        {"slug": "a--b", "profile": "hf", "error": "E_PROFILE_RUN", "position": 1},
        {"slug": "x.git", "profile": "github", "error": "E_PROFILE_GIT_SUFFIX", "position": 1},
        {"slug": "x" * 101, "profile": "github", "error": "E_PROFILE_LENGTH"},
        {"gen": {"repeat": "x", "count": 300}, "profile": None, "error": "E_NAME_TOO_LONG", "note": "decoded name over 256"},
        {"gen": {"repeat": "x", "count": 769}, "profile": None, "error": "E_NAME_TOO_LONG"},
    ],
    "decode_valid": [
        {"slug": "ae.", "profile": "github", "name": "æ."},
        {"slug": "a.e.e", "profile": "github", "name": "ae.e"},
        {"slug": "a.a.e", "profile": "github", "name": "a.ae"},
        {"slug": "a..e", "profile": "github", "name": "a..e"},
        {"slug": "aa.e", "profile": "hf", "name": "aae"},
        {"slug": "AEAE", "profile": "hf", "name": "ÆÆ"},
    ],
    "limits": {"max_name_chars": 256, "github_max": 100, "hf_max": 96},
}

# ------------------------------------------------------------------ Layer 3 · logs
E = hashlib.sha256(DOC.encode()).hexdigest()
R1 = doc_receipt(['title "scoræ"'])
R2 = doc_receipt(['body "scoræ\\n· partitura"', 'title "scoræ"'])
Rq = doc_receipt(['q "dice \\"hola\\" \\\\ 👨\u200d👩\u200d👧\\nfin"'])
Rk = doc_receipt(['a "1"', 'b "2"'])
Ra1 = doc_receipt(['a "1"'])
Re = doc_receipt(['e ""'])  # no backslashes inside f-string braces: Python 3.10/3.11 reject them


def L(*lines, end="\n"):
    return "\n".join((HDR,) + lines) + end


logs = {
    "valid": [
        {"name": "header only", "log": L(), "report": {"commits": 0, "receipt": E, "pending": 0}},
        {"name": "scoræ with undo", "log": L('INTENT human "título: scoræ"', 'PROPOSE agent set title "scoræ"',
                                            "COMMIT host", f"RECEIPT host {R1}",
                                            'PROPOSE agent set body "scoræ\\n· partitura"', "COMMIT host",
                                            f"RECEIPT host {R2}", "UNDO human", f"RECEIPT host {R1}"),
         "report": {"commits": 2, "undos": 1, "receipt": R1, "pending": 0}},
        {"name": "comments, blank lines, role ids", "log": L("# a comment", "", 'INTENT human:yael "hola"',
                                                            'PROPOSE agent:codex-1 set title "scoræ"', "COMMIT host:osw",
                                                            f"RECEIPT host:osw {R1}", ""),
         "report": {"commits": 1, "receipt": R1}},
        {"name": "escapes and ZWJ emoji", "log": L('INTENT human "q"',
                                                  'PROPOSE agent set q "dice \\"hola\\" \\\\ 👨\u200d👩\u200d👧\\nfin"',
                                                  "COMMIT host", f"RECEIPT host {Rq}"),
         "report": {"commits": 1, "receipt": Rq}},
        {"name": "set then clear in one commit", "log": L('INTENT human "x"', 'PROPOSE agent set a "1"',
                                                         'PROPOSE agent set tmp "t"', 'PROPOSE agent set b "2"',
                                                         "PROPOSE agent clear tmp", "COMMIT host", f"RECEIPT host {Rk}"),
         "report": {"commits": 1, "receipt": Rk}},
        {"name": "hold then pending at end", "log": L('INTENT human "x"', 'PROPOSE agent set a "1"',
                                                     'HOLD host "tests failed"', 'PROPOSE agent set a "2"'),
         "report": {"commits": 0, "holds": 1, "pending": 1, "receipt": E}},
        {"name": "no final newline", "log": L('INTENT human "x"', end=""), "report": {"commits": 0, "receipt": E}},
        {"name": "undo back to empty", "log": L('INTENT human "x"', 'PROPOSE agent set title "scoræ"', "COMMIT host",
                                               f"RECEIPT host {R1}", 'INTENT human "more"',
                                               'PROPOSE agent set body "scoræ\\n· partitura"', "COMMIT host",
                                               f"RECEIPT host {R2}", "UNDO human", f"RECEIPT host {R1}",
                                               "UNDO human", f"RECEIPT host {E}"),
         "report": {"commits": 2, "undos": 2, "receipt": E}},
        {"name": "empty HOLD reason and empty value", "log": L('INTENT human "x"', 'HOLD host ""', 'PROPOSE agent set e ""',
                                                              "COMMIT host", f"RECEIPT host {Re}"),
         "report": {"commits": 1, "holds": 1}},
    ],
    "invalid": [
        {"name": "empty file", "log": "", "error": "E_LOG_HEADER", "line": 1},
        {"name": "wrong header", "log": "ascii-log 0.1\n", "error": "E_LOG_HEADER", "line": 1},
        {"name": "future version", "log": "æscii-log 0.2\n", "error": "E_LOG_HEADER", "line": 1},
        {"name": "BOM", "log": "\ufeff" + L(), "error": "E_TEXT_BOM", "line": 1},
        {"name": "CRLF", "log": HDR + "\r\n", "error": "E_TEXT_CONTROL", "line": 1},
        {"name": "tab", "log": L('INTENT\thuman "x"'), "error": "E_TEXT_CONTROL", "line": 2},
        {"name": "unknown verb", "log": L('APPLY host'), "error": "E_LOG_VERB", "line": 2},
        {"name": "lowercase verb", "log": L('intent human "x"'), "error": "E_LOG_VERB", "line": 2},
        {"name": "agent states intent", "log": L('INTENT agent "x"'), "error": "E_LOG_ROLE_VERB", "line": 2},
        {"name": "agent undoes", "log": L('INTENT human "x"', 'UNDO agent'), "error": "E_LOG_ROLE_VERB", "line": 3},
        {"name": "human proposes", "log": L('INTENT human "x"', 'PROPOSE human set a "1"'), "error": "E_LOG_ROLE_VERB", "line": 3},
        {"name": "agent commits", "log": L('INTENT human "x"', 'PROPOSE agent set a "1"', 'COMMIT agent'),
         "error": "E_LOG_ROLE_VERB", "line": 4},
        {"name": "agent writes receipt", "log": L('INTENT human "x"', 'PROPOSE agent set a "1"', 'COMMIT host',
                                                  f'RECEIPT agent {E}'), "error": "E_LOG_ROLE_VERB", "line": 5},
        {"name": "unknown role", "log": L('INTENT robot "x"'), "error": "E_LOG_ROLE", "line": 2},
        {"name": "empty role id", "log": L('INTENT human: "x"'), "error": "E_LOG_ROLE", "line": 2},
        {"name": "double space", "log": L('INTENT  human "x"'), "error": "E_LOG_ROLE", "line": 2},
        {"name": "trailing space", "log": L('COMMIT host '), "error": "E_LOG_SPACE", "line": 2},
        {"name": "empty intent", "log": L('INTENT human ""'), "error": "E_LOG_EMPTY_INTENT", "line": 2},
        {"name": "propose before intent", "log": L('PROPOSE agent set a "1"'), "error": "E_LOG_NO_INTENT", "line": 2},
        {"name": "empty commit", "log": L('INTENT human "x"', 'COMMIT host'), "error": "E_DOC_EMPTY_COMMIT", "line": 3},
        {"name": "commit clears missing key", "log": L('INTENT human "x"', 'PROPOSE agent clear a', 'COMMIT host'),
         "error": "E_DOC_CLEAR_MISSING", "line": 4},
        {"name": "missing receipt at end", "log": L('INTENT human "x"', 'PROPOSE agent set a "1"', 'COMMIT host'),
         "error": "E_LOG_MISSING_RECEIPT", "line": 5},
        {"name": "blank line before receipt", "log": L('INTENT human "x"', 'PROPOSE agent set a "1"', 'COMMIT host', '',
                                                       f'RECEIPT host {Ra1}'),
         "error": "E_LOG_MISSING_RECEIPT", "line": 5},
        {"name": "receipt mismatch", "log": L('INTENT human "x"', 'PROPOSE agent set a "1"', 'COMMIT host',
                                              f'RECEIPT host {E}'), "error": "E_LOG_RECEIPT_MISMATCH", "line": 5},
        {"name": "uppercase receipt", "log": L('INTENT human "x"', 'PROPOSE agent set a "1"', 'COMMIT host',
                                               f'RECEIPT host {Ra1.upper()}'),
         "error": "E_LOG_SYNTAX", "line": 5},
        {"name": "receipt without commit", "log": L(f'RECEIPT host {E}'), "error": "E_LOG_STATE", "line": 2},
        {"name": "nothing to undo", "log": L('INTENT human "x"', 'UNDO human'), "error": "E_LOG_NOTHING_TO_UNDO", "line": 3},
        {"name": "undo with pending", "log": L('INTENT human "x"', 'PROPOSE agent set a "1"', 'UNDO human'),
         "error": "E_LOG_STATE", "line": 4},
        {"name": "intent with pending", "log": L('INTENT human "x"', 'PROPOSE agent set a "1"', 'INTENT human "y"'),
         "error": "E_LOG_STATE", "line": 4},
        {"name": "tab escape", "log": L('INTENT human "a\\tb"'), "error": "E_LOG_ESCAPE", "line": 2},
        {"name": "unicode escape", "log": L('INTENT human "\\u0041"'), "error": "E_LOG_ESCAPE", "line": 2},
        {"name": "unterminated literal", "log": L('INTENT human "abc'), "error": "E_LOG_SYNTAX", "line": 2},
        {"name": "backslash at end", "log": L('INTENT human "abc\\'), "error": "E_LOG_SYNTAX", "line": 2},
        {"name": "text after literal", "log": L('INTENT human "a" b'), "error": "E_LOG_SYNTAX", "line": 2},
        {"name": "unquoted intent", "log": L('INTENT human hola'), "error": "E_LOG_SYNTAX", "line": 2},
        {"name": "commit with argument", "log": L('INTENT human "x"', 'COMMIT host now'), "error": "E_LOG_SYNTAX", "line": 3},
        {"name": "bad key", "log": L('INTENT human "x"', 'PROPOSE agent set Title "x"'), "error": "E_DOC_KEY", "line": 3},
        {"name": "key too long", "log": L('INTENT human "x"', 'PROPOSE agent set ' + "k" * 65 + ' "x"'), "error": "E_DOC_KEY", "line": 3},
        {"name": "unknown op", "log": L('INTENT human "x"', 'PROPOSE agent put a "x"'), "error": "E_LOG_SYNTAX", "line": 3},
        {"name": "not NFC inside literal", "log": L('INTENT human "e\u0301"'), "error": "E_TEXT_NOT_NFC", "line": 2},
        {"name": "bidi inside literal", "log": L('INTENT human "a\u202eb"'), "error": "E_TEXT_BIDI", "line": 2},
        {"name": "line separator", "log": L('INTENT human "a\u2028b"'), "error": "E_TEXT_SEPARATOR", "line": 2},
        {"name": "value too big", "gen": {"prefix": L('INTENT human "x"') + 'PROPOSE agent set a "', "repeat": "x",
                                          "count": 65537, "suffix": '"\n'}, "error": "E_DOC_VALUE_SIZE", "line": 3},
        {"name": "line too big", "gen": {"prefix": L() + "# ", "repeat": "x", "count": 256 * 1024, "suffix": "\n"},
         "error": "E_TOO_LARGE", "line": 2},
    ],
}

# ------------------------------------------------------------------ Layer 4 · document scenarios
A_log = L('INTENT human "título: scoræ"', 'PROPOSE agent set title "scoræ"', "COMMIT host", f"RECEIPT host {R1}",
          'HOLD host "E_TEXT_BIDI at proposal 1; 1 proposal(s) discarded"',
          "UNDO human", f"RECEIPT host {E}")
document = {
    "note": "Scenario A's log is hand-written. Every implementation must also verify() its own log for B-F.",
    "scenarios": [
        {"name": "A commit, hold, undo", "steps": [
            ["intent", "título: scoræ"], ["set", "title", "scoræ"], ["commit", {"status": "COMMIT", "receipt": R1}],
            ["set", "title", "x\u202e"], ["commit", {"status": "HOLD", "code": "E_TEXT_BIDI"}],
            ["read", "title", "scoræ"], ["undo", {"receipt": E}]],
         "log": A_log, "receipt": E},
        {"name": "B no intent", "steps": [["set", "a", "1"], ["commit", {"status": "HOLD", "code": "E_LOG_NO_INTENT"}]],
         "receipt": E},
        {"name": "C reads, clear missing, empty commit, undo", "steps": [
            ["intent", "x"], ["clear", "a"], ["commit", {"status": "HOLD", "code": "E_DOC_CLEAR_MISSING"}],
            ["commit", {"status": "HOLD", "code": "E_DOC_EMPTY_COMMIT"}],
            ["set", "k", "v"], ["set", "k", "w"], ["read", "k", "w"], ["read", "nope", None],
            ["commit", {"status": "COMMIT", "receipt": doc_receipt(['k "w"'])}],
            ["clear", "k"], ["read", "k", None], ["commit", {"status": "COMMIT", "receipt": E}],
            ["undo", {"receipt": doc_receipt(['k "w"'])}], ["undo", {"receipt": E}],
            ["undo", {"error": "E_LOG_NOTHING_TO_UNDO"}]],
         "receipt": E},
        {"name": "D too many proposals", "steps": [["intent", "x"], ["set_repeat", 1025],
                                                   ["commit", {"status": "HOLD", "code": "E_DOC_TOO_MANY_OPS"}]],
         "receipt": E},
        {"name": "E value too big", "steps": [["intent", "x"], ["set_big", "a", 65537],
                                              ["commit", {"status": "HOLD", "code": "E_DOC_VALUE_SIZE"}]],
         "receipt": E},
        {"name": "F bad key, then non-string value", "steps": [
            ["intent_error", "", "E_LOG_EMPTY_INTENT"], ["intent", "x"], ["set", "Título", "v"], ["commit", {"status": "HOLD", "code": "E_DOC_KEY"}],
            ["set_number", "a"], ["commit", {"status": "HOLD", "code": "E_TYPE"}]],
         "receipt": E},
    ],
}

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:  # optional output directory (used by tests/test_repo.py)
        OUT = pathlib.Path(sys.argv[1])
    OUT.mkdir(exist_ok=True)
    dump("text.json", text)
    dump("bytes.json", byts)
    dump("names.json", names)
    dump("log.json", logs)
    dump("document.json", document)
    print("wrote", sorted(p.name for p in OUT.glob("*.json")))
