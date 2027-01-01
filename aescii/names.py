# SPDX-License-Identifier: MIT
"""Layer 2 · Names. æscii names -> ASCII-only slugs and back, losslessly.

    æ -> ae      Æ -> AE
    a literal pair [aA][eE] -> the same two letters with a '.' between them
    ("ae" -> "a.e", "AE" -> "A.E", "Ae" -> "A.e", "aE" -> "a.E")

    scoræ -> scorae -> scoræ        aerial -> a.erial -> aerial

A name MUST use only A–Z a–z 0–9 . _ - æ Æ, MUST NOT contain [aA].[eE], and after
encoding MUST satisfy the target profile (github, hf). Nothing is transliterated.
"""

from __future__ import annotations

import re
import unicodedata

from .errors import AesciiError, cp

MAX_NAME_CHARS = 256  # checked before any other work (SPEC.md §5.6)

_ASCII_OK = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")
_NAME_OK = _ASCII_OK | {"\u00e6", "\u00c6"}
_RESERVED = re.compile(r"[aA]\.[eE]")

PROFILES = {
    # https://docs.github.com/en/repositories/creating-and-managing-repositories/creating-a-new-repository
    "github": {"max": 100, "edge": "", "no_runs": (), "reserved": (".", "..")},
    # huggingface_hub utils/_validators.py validate_repo_id (repo_name part)
    "hf": {"max": 96, "edge": "-.", "no_runs": ("--", ".."), "reserved": ()},
}


def _profile(name: str | None) -> dict | None:
    if name is None:
        return None
    if name not in PROFILES:
        raise AesciiError("E_PROFILE_UNKNOWN", f"unknown profile {name!r}; use one of {sorted(PROFILES)}")
    return PROFILES[name]


def check_profile(slug: str, profile: str) -> None:
    """Raise unless the ASCII slug is a valid repository name for the profile."""
    p = _profile(profile)
    if not slug:
        raise AesciiError("E_NAME_EMPTY", "name is empty")
    for i, ch in enumerate(slug):
        if ch not in _ASCII_OK:
            raise AesciiError("E_PROFILE_CHAR", f"{cp(ch)} is not allowed in a {profile} name", position=i)
    if len(slug) > p["max"]:
        raise AesciiError("E_PROFILE_LENGTH", f"{len(slug)} characters; {profile} allows at most {p['max']}")
    if slug in p["reserved"]:
        raise AesciiError("E_PROFILE_RESERVED", f"{slug!r} is reserved on {profile}")
    for run in p["no_runs"]:
        i = slug.find(run)
        if i >= 0:
            raise AesciiError("E_PROFILE_RUN", f"{run!r} is not allowed on {profile}", position=i)
    if slug[0] in p["edge"]:
        raise AesciiError("E_PROFILE_EDGE", f"{profile} names cannot start with {slug[0]!r}", position=0)
    if slug[-1] in p["edge"]:
        raise AesciiError("E_PROFILE_EDGE", f"{profile} names cannot end with {slug[-1]!r}",
                          position=len(slug) - 1)
    if slug.lower().endswith(".git"):
        raise AesciiError("E_PROFILE_GIT_SUFFIX", f"{profile} names cannot end with .git",
                          position=len(slug) - 4)


def _check_name(name: str) -> None:
    if not isinstance(name, str):
        raise AesciiError("E_TYPE", "name must be a str")
    if len(name) > MAX_NAME_CHARS:
        raise AesciiError("E_NAME_TOO_LONG", f"{len(name)} characters; names are capped at {MAX_NAME_CHARS}")
    if not name:
        raise AesciiError("E_NAME_EMPTY", "name is empty")
    for i, ch in enumerate(name):
        if ch in _NAME_OK:
            continue
        nfc = unicodedata.normalize("NFC", name)
        if all(c in _NAME_OK for c in nfc):
            raise AesciiError("E_NAME_NOT_NFC",
                              f"{cp(ch)} is only canonically equivalent to an allowed character; "
                              f"write the NFC form {nfc!r}", position=i)
        raise AesciiError("E_NAME_CHAR", f"{cp(ch)} is not allowed (only A–Z a–z 0–9 . _ - æ Æ; "
                          "nothing is transliterated)", position=i)
    m = _RESERVED.search(name)
    if m:
        raise AesciiError("E_NAME_RESERVED_SEQ", f"{m.group()!r} is reserved: it is how a literal "
                          f"{m.group()[0] + m.group()[2]!r} is written", position=m.start())


def encode_name(name: str, *, profile: str | None = "github") -> str:
    _check_name(name)
    _profile(profile)
    out = []
    i, n = 0, len(name)
    while i < n:
        ch = name[i]
        if ch == "\u00e6":
            out.append("ae")
        elif ch == "\u00c6":
            out.append("AE")
        elif ch in "aA" and i + 1 < n and name[i + 1] in "eE":
            out.append(ch + "." + name[i + 1])
            i += 1
        else:
            out.append(ch)
        i += 1
    slug = "".join(out)
    if profile is not None:
        check_profile(slug, profile)
    return slug


def decode_name(slug: str, *, profile: str | None = "github") -> str:
    if not isinstance(slug, str):
        raise AesciiError("E_TYPE", "slug must be a str")
    if len(slug) > 3 * MAX_NAME_CHARS:
        raise AesciiError("E_NAME_TOO_LONG", f"{len(slug)} characters is longer than any encoded name")
    if not slug:
        raise AesciiError("E_NAME_EMPTY", "name is empty")
    if profile is not None:
        check_profile(slug, profile)
    else:
        for i, ch in enumerate(slug):
            if ch not in _ASCII_OK:
                raise AesciiError("E_PROFILE_CHAR", f"{cp(ch)} cannot appear in an encoded name", position=i)
    out = []
    i, n = 0, len(slug)
    while i < n:
        ch = slug[i]
        if ch in "aA" and i + 2 < n and slug[i + 1] == "." and slug[i + 2] in "eE":
            out.append(ch + slug[i + 2])
            i += 3
            continue
        if ch in "aA" and i + 1 < n and slug[i + 1] in "eE":
            pair = ch + slug[i + 1]
            if pair == "ae":
                out.append("\u00e6")
            elif pair == "AE":
                out.append("\u00c6")
            else:
                raise AesciiError("E_NAME_MIXED_PAIR", f"{pair!r} is never produced by the encoder; "
                                  f"write {pair[0] + '.' + pair[1]!r} for the letters or "
                                  "'ae'/'AE' for æ/Æ", position=i)
            i += 2
            continue
        out.append(ch)
        i += 1
    name = "".join(out)
    if len(name) > MAX_NAME_CHARS:
        raise AesciiError("E_NAME_TOO_LONG", f"decoded name has {len(name)} characters")
    # Defence in depth: the decoder is only correct if it inverts the encoder exactly.
    if encode_name(name, profile=None) != slug:
        raise AesciiError("E_NAME_NONCANONICAL", "slug is not the encoding of any name")
    return name
