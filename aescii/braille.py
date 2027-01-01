# SPDX-License-Identifier: MIT
"""Layer 1 · Visible bytes. Byte b <-> U+2800 + b. 256 braille cells, 8 dots = 8 bits.

encode_bytes(data, wrap=None)   bytes -> str; wrap=N puts LF after every N cells
decode_bytes(text, wrapped=False)
    strict:  every character must be U+2800..U+28FF
    wrapped: additionally removes LF, and CR only when it is directly followed by LF
"""

from __future__ import annotations

import re

from .errors import AesciiError, cp

MAX_BYTES = 16 * 1024 * 1024
_TRANS = {b: 0x2800 + b for b in range(256)}


def encode_bytes(data: bytes, *, wrap: int | None = None, max_bytes: int = MAX_BYTES) -> str:
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise AesciiError("E_TYPE", "data must be bytes")
    data = bytes(data)
    if len(data) > max_bytes:
        raise AesciiError("E_TOO_LARGE", f"{len(data)} bytes exceeds the {max_bytes}-byte limit")
    if wrap is not None and (not isinstance(wrap, int) or isinstance(wrap, bool) or wrap < 1):
        raise AesciiError("E_WRAP", "wrap must be a positive integer")
    cells = data.decode("latin-1").translate(_TRANS)
    if wrap is None:
        return cells
    return "\n".join(cells[i:i + wrap] for i in range(0, len(cells), wrap))


_BAD_STRICT = re.compile("[^\u2800-\u28FF]")
_BAD_WRAPPED = re.compile("[^\u2800-\u28FF\n\r]|\r(?!\n)")
_UNTRANS = {0x2800 + b: b for b in range(256)}


def decode_bytes(text: str, *, wrapped: bool = False, max_bytes: int = MAX_BYTES) -> bytes:
    if not isinstance(text, str):
        raise AesciiError("E_TYPE", "text must be a str")
    # Bound the work before scanning: a cell is one character, a line break at most two.
    if len(text) > max_bytes * (3 if wrapped else 1):
        raise AesciiError("E_TOO_LARGE", f"input longer than the {max_bytes}-byte limit allows")
    m = (_BAD_WRAPPED if wrapped else _BAD_STRICT).search(text)
    if m:
        extra = " (wrapped mode ignores only LF and CR+LF)" if wrapped else ""
        raise AesciiError("E_BYTES_CHAR", f"{cp(text[m.start()])} is outside U+2800–U+28FF{extra}",
                          position=m.start())
    if wrapped:
        text = text.replace("\r\n", "").replace("\n", "")
    if len(text) > max_bytes:
        raise AesciiError("E_TOO_LARGE", f"{len(text)} bytes exceeds the {max_bytes}-byte limit")
    return text.translate(_UNTRANS).encode("latin-1")
