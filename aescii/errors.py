# SPDX-License-Identifier: MIT
"""One error type for every layer. Codes are stable and shared with js/aescii.mjs."""

from __future__ import annotations


class AesciiError(ValueError):
    """Raised when input is rejected. æscii never guesses.

    code      stable identifier such as "E_NAME_CHAR" (same in Python and JS)
    position  0-based code-point index, for bytes and names
    line/col  1-based line and code-point column, for text and logs
    """

    def __init__(self, code: str, message: str, *, position: int | None = None,
                 line: int | None = None, col: int | None = None):
        self.code = code
        self.position = position
        self.line = line
        self.col = col
        where = ""
        if line is not None:
            where = f"line {line}" + (f", col {col}" if col is not None else "") + ": "
        elif position is not None:
            where = f"position {position}: "
        self.message = message
        super().__init__(f"{where}{code}: {message}")


def cp(ch: str) -> str:
    """Format a character as U+XXXX (visible, never the raw character)."""
    return f"U+{ord(ch):04X}"
