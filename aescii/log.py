# SPDX-License-Identifier: MIT
"""Layer 3 · Agent controls. Strict parser and verifier for æscii logs.

    æscii-log 0.1
    INTENT human "título: scoræ"
    PROPOSE agent set title "scoræ"
    COMMIT host
    RECEIPT host <sha-256 of the canonical document>
    UNDO human
    RECEIPT host <sha-256 after the undo>

verify(text) replays the log from an empty document, checks every rule and
recomputes every RECEIPT. The log records claimed roles; it proves nothing about
who actually wrote a line (no signatures in 0.1).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

from .document import (LOG_HEADER, MAX_OPS_PER_COMMIT, apply_ops, canonical_bytes, check_key, check_role,
                       check_value, parse_literal, receipt, revert, role_kind)
from .errors import AesciiError
from .text import check_text, decode_utf8

MAX_LOG_BYTES = 16 * 1024 * 1024
MAX_LINE_BYTES = 256 * 1024
MAX_HASH_BYTES = 256 * 1024 * 1024  # total bytes hashed by one verify (DoS budget)

_HEX64 = re.compile(r"[0-9a-f]{64}\Z")

# verb -> roles allowed to write it
VERB_ROLES = {
    "INTENT": "human",
    "UNDO": "human",
    "PROPOSE": "agent",
    "HOLD": "host",
    "COMMIT": "host",
    "RECEIPT": "host",
}


@dataclass
class Report:
    lines: int = 0
    intents: int = 0
    proposals: int = 0
    commits: int = 0
    holds: int = 0
    undos: int = 0
    pending: int = 0
    receipt: str = ""
    state: dict = field(default_factory=dict)


def _err(e: AesciiError, line: int) -> AesciiError:
    return AesciiError(e.code, e.message, line=line)


def _end(s: str, j: int, what: str) -> None:
    if j != len(s):
        raise AesciiError("E_LOG_SYNTAX", f"unexpected text after {what}")


def parse_line(s: str):
    """Return (verb, role, args) for one non-blank, non-comment line."""
    if s != s.strip(" "):
        raise AesciiError("E_LOG_SPACE", "no leading or trailing spaces")
    verb, _, rest = s.partition(" ")
    if verb not in VERB_ROLES:
        raise AesciiError("E_LOG_VERB", "unknown verb; expected INTENT PROPOSE HOLD COMMIT RECEIPT UNDO")
    role, _, rest = rest.partition(" ")
    check_role(role)
    if role_kind(role) != VERB_ROLES[verb]:
        raise AesciiError("E_LOG_ROLE_VERB", f"{verb} may only come from the {VERB_ROLES[verb]} role")
    if verb in ("INTENT", "HOLD"):
        value, j = parse_literal(rest, 0)
        _end(rest, j, "the literal")
        if verb == "INTENT" and value == "":
            raise AesciiError("E_LOG_EMPTY_INTENT", "an INTENT must state a goal")
        return verb, role, (check_value(value),)
    if verb in ("COMMIT", "UNDO"):
        if rest or s.endswith(" "):
            raise AesciiError("E_LOG_SYNTAX", f"{verb} takes no arguments")
        return verb, role, ()
    if verb == "RECEIPT":
        if not _HEX64.match(rest):
            raise AesciiError("E_LOG_SYNTAX", "RECEIPT needs 64 lowercase hex digits")
        return verb, role, (rest,)
    # PROPOSE
    op, _, rest = rest.partition(" ")
    if op == "set":
        key, _, rest = rest.partition(" ")
        check_key(key)
        value, j = parse_literal(rest, 0)
        _end(rest, j, "the literal")
        return verb, role, ("set", key, check_value(value))
    if op == "clear":
        check_key(rest)
        return verb, role, ("clear", rest)
    raise AesciiError("E_LOG_SYNTAX", "PROPOSE needs 'set <key> \"value\"' or 'clear <key>'")


def verify(data: bytes | str) -> Report:
    """Replay and check a whole log. Raises AesciiError with a line number on the first problem."""
    if isinstance(data, (bytes, bytearray)):
        if len(data) > MAX_LOG_BYTES:
            raise AesciiError("E_TOO_LARGE", f"log exceeds {MAX_LOG_BYTES} bytes")
        text = decode_utf8(bytes(data), max_bytes=MAX_LOG_BYTES)
    elif isinstance(data, str):
        if len(data) > MAX_LOG_BYTES:
            raise AesciiError("E_TOO_LARGE", f"log exceeds {MAX_LOG_BYTES} characters")
        text = data
    else:
        raise AesciiError("E_TYPE", "log must be bytes or str")
    check_text(text)
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()  # a final LF ends the last line; it does not start a new one
    if not lines or lines[0] != LOG_HEADER:
        raise AesciiError("E_LOG_HEADER", f"first line must be exactly {LOG_HEADER!r}", line=1)

    rep = Report()
    state: dict[str, str] = {}
    undo_stack: list = []
    pending: list = []
    need_receipt: str | None = None  # "COMMIT" or "UNDO" when the next line must be RECEIPT
    expected = ""
    hashed = 0
    rep.receipt = receipt(state)

    for n, s in enumerate(lines[1:], 2):
        if len(s) > MAX_LINE_BYTES or len(s.encode("utf-8")) > MAX_LINE_BYTES:
            raise AesciiError("E_TOO_LARGE", f"line exceeds {MAX_LINE_BYTES} bytes", line=n)
        if need_receipt and (s == "" or s.startswith("#")):
            raise AesciiError("E_LOG_MISSING_RECEIPT", f"RECEIPT must directly follow {need_receipt}", line=n)
        if s == "" or s.startswith("#"):
            continue
        try:
            verb, role, args = parse_line(s)
        except AesciiError as e:
            raise _err(e, n) from None

        if need_receipt and verb != "RECEIPT":
            raise AesciiError("E_LOG_MISSING_RECEIPT", f"RECEIPT must directly follow {need_receipt}", line=n)

        if verb == "INTENT":
            if pending:
                raise AesciiError("E_LOG_STATE", "INTENT while proposals are pending", line=n)
            rep.intents += 1
        elif verb == "PROPOSE":
            if not rep.intents:
                raise AesciiError("E_LOG_NO_INTENT", "PROPOSE before any INTENT", line=n)
            if len(pending) >= MAX_OPS_PER_COMMIT:
                raise AesciiError("E_DOC_TOO_MANY_OPS", f"more than {MAX_OPS_PER_COMMIT} pending proposals", line=n)
            pending.append(args)
            rep.proposals += 1
        elif verb == "HOLD":
            pending = []
            rep.holds += 1
        elif verb == "COMMIT":
            try:
                state, undo = apply_ops(state, pending)
            except AesciiError as e:
                raise AesciiError(e.code, f"COMMIT of an invalid change (the host should HOLD): {e.message}",
                                  line=n) from None
            pending = []
            undo_stack.append(undo)
            rep.commits += 1
            need_receipt = "COMMIT"
        elif verb == "UNDO":
            if pending:
                raise AesciiError("E_LOG_STATE", "UNDO while proposals are pending", line=n)
            if not undo_stack:
                raise AesciiError("E_LOG_NOTHING_TO_UNDO", "UNDO with no commit to undo", line=n)
            state = revert(state, undo_stack.pop())
            rep.undos += 1
            need_receipt = "UNDO"
        elif verb == "RECEIPT":
            if not need_receipt:
                raise AesciiError("E_LOG_STATE", "RECEIPT must directly follow COMMIT or UNDO", line=n)
            canon = canonical_bytes(state)
            hashed += len(canon)
            if hashed > MAX_HASH_BYTES:
                raise AesciiError("E_TOO_LARGE", "log needs more hashing than the verify budget allows", line=n)
            expected = hashlib.sha256(canon).hexdigest()
            if args[0] != expected:
                raise AesciiError("E_LOG_RECEIPT_MISMATCH", f"RECEIPT {args[0]} does not match the document; "
                                  f"expected {expected}", line=n)
            rep.receipt = expected
            need_receipt = None

    if need_receipt:
        raise AesciiError("E_LOG_MISSING_RECEIPT", f"log ends after {need_receipt} without a RECEIPT",
                          line=len(lines) + 1)
    rep.lines = len(lines)
    rep.pending = len(pending)
    rep.state = state
    return rep
