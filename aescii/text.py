# SPDX-License-Identifier: MIT
"""Layer 0 · Plain. æscii text is UTF-8, NFC, LF-only, with nothing invisible in it.

check_text(s)        raise AesciiError unless s is strict æscii text
decode_utf8(b)       strict UTF-8 -> str (no BOM removal, no replacement)
canonicalize(b)      the one allowed repair: drop one leading BOM, CRLF -> LF, NFC,
                     then check_text. Lone CR and everything else are rejected.
"""

from __future__ import annotations

import re
import unicodedata

from .errors import AesciiError, cp

MAX_TEXT_BYTES = 16 * 1024 * 1024

# Characters that are not Cc but still hide or reorder text (SPEC.md §3.2).
BIDI = frozenset([0x061C, 0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A)])
INVISIBLE = frozenset([0x180E, 0x200B, *range(0x2060, 0x2065), 0xFEFF])
SEPARATORS = frozenset([0x2028, 0x2029])


def classify(o: int) -> str | None:
    """Return an error code for a forbidden code point, or None if it is allowed."""
    if o == 0x0A:
        return None
    if o < 0x20 or 0x7F <= o <= 0x9F:
        return "E_TEXT_CONTROL"
    if o < 0x2028:
        if o in BIDI:
            return "E_TEXT_BIDI"
        if o in INVISIBLE:
            return "E_TEXT_INVISIBLE"
        return None
    if o in SEPARATORS:
        return "E_TEXT_SEPARATOR"
    if o in BIDI:
        return "E_TEXT_BIDI"
    if o in INVISIBLE:
        return "E_TEXT_INVISIBLE"
    if 0xD800 <= o <= 0xDFFF:
        return "E_TEXT_SURROGATE"
    return None


_NAMES = {
    "E_TEXT_CONTROL": "control character",
    "E_TEXT_BIDI": "bidirectional control",
    "E_TEXT_INVISIBLE": "invisible character",
    "E_TEXT_SEPARATOR": "line/paragraph separator (only LF ends a line)",
    "E_TEXT_SURROGATE": "lone surrogate",
}


# One pass in C instead of a Python loop per character (REVIEW.md R-09); classify() names the code.
_FORBIDDEN = re.compile("[\x00-\x09\x0b-\x1f\x7f-\x9f\u061c\u180e\u200b\u200e\u200f\u2028-\u202e"
                        "\u2060-\u2064\u2066-\u2069\ufeff\ud800-\udfff]")


def check_text(s: str) -> None:
    if not isinstance(s, str):
        raise AesciiError("E_TYPE", "text must be a str")
    m = _FORBIDDEN.search(s)
    if m:
        i = m.start()
        o = ord(s[i])
        line = s.count("\n", 0, i) + 1
        col = i - (s.rfind("\n", 0, i) + 1) + 1
        code = classify(o)
        if o == 0xFEFF and i == 0:
            raise AesciiError("E_TEXT_BOM", "U+FEFF byte order mark is not allowed", line=1, col=1)
        raise AesciiError(code, f"{cp(s[i])} is a {_NAMES[code]}", line=line, col=col)
    if not unicodedata.is_normalized("NFC", s):
        for n, ln in enumerate(s.split("\n"), 1):
            if not unicodedata.is_normalized("NFC", ln):
                raise AesciiError("E_TEXT_NOT_NFC", "text is not in Unicode NFC", line=n)


def decode_utf8(b: bytes, *, max_bytes: int = MAX_TEXT_BYTES) -> str:
    if len(b) > max_bytes:
        raise AesciiError("E_TOO_LARGE", f"{len(b)} bytes exceeds the {max_bytes}-byte limit")
    try:
        return bytes(b).decode("utf-8", "strict")
    except UnicodeDecodeError as e:
        raise AesciiError("E_TEXT_UTF8", f"invalid UTF-8 at byte {e.start}", position=e.start) from None


def canonicalize(b: bytes, *, max_bytes: int = MAX_TEXT_BYTES) -> bytes:
    s = decode_utf8(b, max_bytes=max_bytes)
    if s.startswith("\ufeff"):
        s = s[1:]
    s = s.replace("\r\n", "\n")
    if "\r" in s:
        i = s.index("\r")
        line = s.count("\n", 0, i) + 1
        raise AesciiError("E_TEXT_CONTROL", "lone CR (U+000D) without LF", line=line,
                          col=i - (s.rfind("\n", 0, i) + 1) + 1)
    s = unicodedata.normalize("NFC", s)
    check_text(s)
    return s.encode("utf-8")
