# SPDX-License-Identifier: MIT
"""Layer 4 · Code mode: the tiny document API (read, set, clear, commit) and undo stack.

The document is a map from keys to æscii text values. An agent proposes changes;
nothing applies until commit() validates the whole change. A human can undo any
commit (most recent first). Every step is written to an æscii log (Layer 3) that
log.verify() can replay.

This module is NOT a security sandbox. See SECURITY.md.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass

from .errors import AesciiError, cp
from .text import check_text, classify

DOC_HEADER = "\u00e6scii-doc 0.1\n"
LOG_HEADER = "\u00e6scii-log 0.1"

MAX_KEYS = 1024
MAX_VALUE_BYTES = 64 * 1024
MAX_DOC_BYTES = 1024 * 1024
MAX_OPS_PER_COMMIT = 1024
MAX_REASON_CHARS = 200

_KEY = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}\Z")
_ROLE = re.compile(r"(human|agent|host)(?::([A-Za-z0-9._-]{1,64}))?\Z")
_EMPTY_RECEIPT = hashlib.sha256(DOC_HEADER.encode("utf-8")).hexdigest()


def check_key(key: object) -> str:
    if not isinstance(key, str) or not _KEY.match(key):
        raise AesciiError("E_DOC_KEY", "key must match [a-z0-9][a-z0-9._-]{0,63}")
    return key


def check_value(value: object) -> str:
    if not isinstance(value, str):
        raise AesciiError("E_TYPE", "value must be a str")
    if len(value) > MAX_VALUE_BYTES or len(value.encode("utf-8", "surrogatepass")) > MAX_VALUE_BYTES:
        raise AesciiError("E_DOC_VALUE_SIZE", f"value exceeds {MAX_VALUE_BYTES} UTF-8 bytes")
    check_text(value)
    return value


def check_role(role: object) -> str:
    if not isinstance(role, str) or not _ROLE.match(role):
        raise AesciiError("E_LOG_ROLE", "role must be human, agent or host, optionally :id ([A-Za-z0-9._-]{1,64})")
    return role


def role_kind(role: str) -> str:
    return role.split(":", 1)[0]


def literal(value: str) -> str:
    """The one way to write a value in a log or canonical document."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def parse_literal(s: str, i: int) -> tuple[str, int]:
    """Parse a literal starting at s[i]; return (value, index after the closing quote)."""
    if i >= len(s) or s[i] != '"':
        raise AesciiError("E_LOG_SYNTAX", 'expected a literal starting with "')
    out = []
    j = i + 1
    n = len(s)
    while j < n:
        k = j
        while k < n and s[k] != '"' and s[k] != "\\":
            k += 1
        out.append(s[j:k])
        if k >= n:
            break
        if s[k] == '"':
            return "".join(out), k + 1
        if k + 1 >= n:
            break
        esc = s[k + 1]
        if esc == "\\":
            out.append("\\")
        elif esc == '"':
            out.append('"')
        elif esc == "n":
            out.append("\n")
        else:
            raise AesciiError("E_LOG_ESCAPE", f"unknown escape \\{cp(esc)}; only \\\\ \\\" \\n exist")
        j = k + 2
    raise AesciiError("E_LOG_SYNTAX", "unterminated literal")


def visible(s: str, limit: int = MAX_REASON_CHARS) -> str:
    """Make arbitrary text safe for a HOLD reason: forbidden characters become U+XXXX."""
    out = []
    for ch in str(s):
        if ch == "\n" or classify(ord(ch)):
            out.append(cp(ch))
        else:
            out.append(ch)
    r = "".join(out)
    if len(r) > limit:
        r = r[: limit - 1] + "\u2026"
    return unicodedata.normalize("NFC", r)


def canonical_bytes(state: dict[str, str]) -> bytes:
    parts = [DOC_HEADER]
    for k in sorted(state):
        parts.append(k + " " + literal(state[k]) + "\n")
    return "".join(parts).encode("utf-8")


def receipt(state: dict[str, str]) -> str:
    return hashlib.sha256(canonical_bytes(state)).hexdigest()


def apply_ops(state: dict[str, str], ops: list) -> tuple[dict[str, str], list]:
    """Validate a whole change and return (new_state, undo_record). Raises AesciiError; state is untouched."""
    if not ops:
        raise AesciiError("E_DOC_EMPTY_COMMIT", "nothing to commit")
    if len(ops) > MAX_OPS_PER_COMMIT:
        raise AesciiError("E_DOC_TOO_MANY_OPS", f"more than {MAX_OPS_PER_COMMIT} proposals in one commit")
    new = dict(state)
    undo: list[tuple[str, str | None]] = []
    for n, op in enumerate(ops, 1):
        try:
            kind, key = op[0], check_key(op[1])
            if kind == "set":
                value = check_value(op[2])
                undo.append((key, new.get(key)))
                new[key] = value
            elif kind == "clear":
                if key not in new:
                    raise AesciiError("E_DOC_CLEAR_MISSING", f"clear of {key!r}, which does not exist")
                undo.append((key, new[key]))
                del new[key]
            else:
                raise AesciiError("E_DOC_OP", "unknown operation")
        except AesciiError as e:
            err = AesciiError(e.code, f"proposal {n}: {e.message}")
            err.proposal = n
            raise err from None
    if len(new) > MAX_KEYS:
        raise AesciiError("E_DOC_TOO_MANY_KEYS", f"more than {MAX_KEYS} keys")
    size = len(canonical_bytes(new))
    if size > MAX_DOC_BYTES:
        raise AesciiError("E_DOC_TOO_LARGE", f"canonical document would be {size} bytes (limit {MAX_DOC_BYTES})")
    undo.reverse()
    return new, undo


def revert(state: dict[str, str], undo: list) -> dict[str, str]:
    new = dict(state)
    for key, old in undo:
        if old is None:
            new.pop(key, None)
        else:
            new[key] = old
    return new


@dataclass(frozen=True)
class Result:
    status: str  # "COMMIT" or "HOLD"
    receipt: str | None = None
    reason: str | None = None
    code: str | None = None


class Document:
    """Reference host-side document. Agents get read/set/clear/commit; humans get intent/undo."""

    def __init__(self, *, host: str = "host"):
        self._state: dict[str, str] = {}
        self._staged: list = []
        self._overflow = False
        self._undo: list[list] = []
        self._has_intent = False
        self._host = check_role(host)
        if role_kind(self._host) != "host":
            raise AesciiError("E_LOG_ROLE", "host role must be host[:id]")
        self._log = [LOG_HEADER]

    # ---- views -------------------------------------------------------------------
    @property
    def state(self) -> dict[str, str]:
        return dict(self._state)

    @property
    def pending(self) -> int:
        return len(self._staged)

    def receipt(self) -> str:
        return receipt(self._state)

    def log_text(self) -> str:
        return "\n".join(self._log) + "\n"

    # ---- human -------------------------------------------------------------------
    def intent(self, text: str, *, who: str = "human") -> None:
        who = check_role(who)
        if role_kind(who) != "human":
            raise AesciiError("E_LOG_ROLE_VERB", "only the human role may state an INTENT")
        if self._staged:
            raise AesciiError("E_LOG_STATE", "INTENT while proposals are pending; commit or hold first")
        check_value(text)
        if text == "":
            raise AesciiError("E_LOG_EMPTY_INTENT", "an INTENT must state a goal")
        self._has_intent = True
        self._log.append(f"INTENT {who} {literal(text)}")

    def undo(self, *, who: str = "human") -> str:
        who = check_role(who)
        if role_kind(who) != "human":
            raise AesciiError("E_LOG_ROLE_VERB", "only the human role may UNDO")
        if self._staged:
            raise AesciiError("E_LOG_STATE", "UNDO while proposals are pending; commit or hold first")
        if not self._undo:
            raise AesciiError("E_LOG_NOTHING_TO_UNDO", "there is no commit to undo")
        self._state = revert(self._state, self._undo.pop())
        r = receipt(self._state)
        self._log += [f"UNDO {who}", f"RECEIPT {self._host} {r}"]
        return r

    # ---- agent API (what a code-mode program sees) -------------------------------
    def read(self, key: str) -> str | None:
        """Committed state with this change's pending proposals applied, in order."""
        view = self._state.get(key)
        for op in self._staged:
            if op[1] == key:
                view = op[2] if op[0] == "set" else None
        return view

    def set(self, key: str, value: str) -> None:
        self._stage(("set", key, value))

    def clear(self, key: str) -> None:
        self._stage(("clear", key))

    def _stage(self, op: tuple) -> None:
        if len(self._staged) >= MAX_OPS_PER_COMMIT:
            self._overflow = True  # bounded memory: remember only that there were too many
            return
        self._staged.append(op)

    def commit(self, *, who: str = "agent") -> Result:
        who = check_role(who)
        if role_kind(who) != "agent":
            raise AesciiError("E_LOG_ROLE_VERB", "only the agent role may PROPOSE")
        ops, overflow = self._staged, self._overflow
        self._staged, self._overflow = [], False
        try:
            if not self._has_intent:
                raise AesciiError("E_LOG_NO_INTENT", "no INTENT yet: a human states the goal first")
            if overflow:
                raise AesciiError("E_DOC_TOO_MANY_OPS", f"more than {MAX_OPS_PER_COMMIT} proposals in one commit")
            new, undo = apply_ops(self._state, ops)
        except AesciiError as e:
            # Built only from the code and the proposal number, so every implementation writes the same bytes.
            at = f" at proposal {e.proposal}" if getattr(e, "proposal", None) else ""
            reason = f"{e.code}{at}; {len(ops)} proposal(s) discarded"
            self._log.append(f"HOLD {self._host} {literal(reason)}")
            return Result("HOLD", reason=reason, code=e.code)
        for op in ops:
            if op[0] == "set":
                self._log.append(f"PROPOSE {who} set {op[1]} {literal(op[2])}")
            else:
                self._log.append(f"PROPOSE {who} clear {op[1]}")
        self._state = new
        self._undo.append(undo)
        r = receipt(new)
        self._log += [f"COMMIT {self._host}", f"RECEIPT {self._host} {r}"]
        return Result("COMMIT", receipt=r)

    def hold(self, reason: str) -> Result:
        """Host-side HOLD (for example a timeout): discard pending proposals, apply nothing."""
        n = len(self._staged)
        self._staged, self._overflow = [], False
        reason = visible(f"{reason}; {n} proposal(s) discarded")
        self._log.append(f"HOLD {self._host} {literal(reason)}")
        return Result("HOLD", reason=reason, code="E_HOLD")
