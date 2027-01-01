# SPDX-License-Identifier: MIT
"""«æscii» · ASCII for the agentic code-mode era. Reference implementation (stdlib only).

Layer 0  text      check_text, canonicalize
Layer 1  braille   encode_bytes, decode_bytes
Layer 2  names     encode_name, decode_name, check_profile
Layer 3  log       verify
Layer 4  document  Document (read, set, clear, commit, undo); codemode.run_program
"""

from .braille import decode_bytes, encode_bytes
from .document import Document, Result, canonical_bytes, receipt
from .errors import AesciiError
from .log import verify
from .names import PROFILES, check_profile, decode_name, encode_name
from .text import canonicalize, check_text

__version__ = "0.1.0"
SPEC_VERSION = "0.1"

__all__ = [
    "AesciiError", "Document", "PROFILES", "Result", "canonical_bytes", "canonicalize", "check_profile",
    "check_text", "decode_bytes", "decode_name", "encode_bytes", "encode_name", "receipt", "verify",
    "__version__", "SPEC_VERSION",
]
