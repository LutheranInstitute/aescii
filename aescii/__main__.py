# SPDX-License-Identifier: MIT
"""python -m aescii {bytes-encode,bytes-decode,name-encode,name-decode,log-verify,text-check}

Exit status: 0 accepted, 1 rejected (the reason goes to stderr), 2 usage error.
"""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .braille import MAX_BYTES, decode_bytes, encode_bytes
from .errors import AesciiError
from .log import MAX_LOG_BYTES, verify
from .names import PROFILES, decode_name, encode_name
from .text import MAX_TEXT_BYTES, check_text, decode_utf8


def _read(path: str, limit: int) -> bytes:
    """Read at most limit + 1 bytes, so oversized input is rejected without loading all of it."""
    if path == "-":
        data = sys.stdin.buffer.read(limit + 1)
    else:
        with open(path, "rb") as f:
            data = f.read(limit + 1)
    if len(data) > limit:
        raise AesciiError("E_TOO_LARGE", f"input exceeds the {limit}-byte limit")
    return data


def _write_text(s: str) -> None:
    sys.stdout.buffer.write(s.encode("utf-8"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m aescii", description="«æscii» 0.1 reference CLI")
    ap.add_argument("--version", action="version", version=f"aescii {__version__} (spec 0.1)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("bytes-encode", help="bytes -> braille cells (Layer 1)")
    p.add_argument("file", nargs="?", default="-")
    p.add_argument("--wrap", type=int, default=None, help="put LF after every N cells")

    p = sub.add_parser("bytes-decode", help="braille cells -> bytes (Layer 1)")
    p.add_argument("file", nargs="?", default="-")
    p.add_argument("--wrapped", action="store_true", help="also accept LF and CR+LF line breaks")

    for name, hlp in (("name-encode", "æscii name -> ASCII slug (Layer 2)"),
                      ("name-decode", "ASCII slug -> æscii name (Layer 2)")):
        p = sub.add_parser(name, help=hlp)
        p.add_argument("name")
        p.add_argument("--profile", choices=sorted(PROFILES), default="github")

    p = sub.add_parser("log-verify", help="replay a log and recompute every RECEIPT (Layer 3)")
    p.add_argument("file", nargs="?", default="-")
    p.add_argument("--json", action="store_true", help="print the report as JSON")

    p = sub.add_parser("text-check", help="is this strict æscii text? (Layer 0)")
    p.add_argument("file", nargs="?", default="-")

    a = ap.parse_args(argv)
    try:
        if a.cmd == "bytes-encode":
            _write_text(encode_bytes(_read(a.file, MAX_BYTES), wrap=a.wrap) + ("\n" if a.wrap else ""))
        elif a.cmd == "bytes-decode":
            sys.stdout.buffer.write(decode_bytes(decode_utf8(_read(a.file, 4 * MAX_BYTES), max_bytes=4 * MAX_BYTES),
                                                 wrapped=a.wrapped))
        elif a.cmd == "name-encode":
            _write_text(encode_name(a.name, profile=a.profile) + "\n")
        elif a.cmd == "name-decode":
            _write_text(decode_name(a.name, profile=a.profile) + "\n")
        elif a.cmd == "log-verify":
            r = verify(_read(a.file, MAX_LOG_BYTES))
            if a.json:
                _write_text(json.dumps(r.__dict__, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
            else:
                _write_text(f"ok · {r.lines} lines · {r.intents} intents · {r.commits} commits · "
                            f"{r.holds} holds · {r.undos} undos · {r.pending} pending · receipt {r.receipt}\n")
        elif a.cmd == "text-check":
            check_text(decode_utf8(_read(a.file, MAX_TEXT_BYTES)))
            _write_text("ok\n")
    except AesciiError as e:
        print(f"aescii: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"aescii: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
