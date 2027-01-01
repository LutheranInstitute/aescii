# «æscii» 0.1 · Specification

ASCII for the agentic code-mode era · people read it, agents write it, machines run it.

Status: draft 0.1 · 1 January 2027 · Yæl Méndez · Lutheran Institute · #opensourceware
Text licence: CC BY 4.0 (see NOTICE). Reference code: MIT (see LICENSE).

The key words **MUST**, **MUST NOT**, **SHOULD**, **SHOULD NOT** and **MAY** are to be interpreted as described in
BCP 14 ([RFC 2119], [RFC 8174]) when, and only when, they appear in all capitals.

---

## 1. Purpose and rules

æscii is a small set of layers on top of plain text, so that a person, an agent and a machine can all work on the
same file without anything hidden in it.

| Layer | Name | What it adds |
| --- | --- | --- |
| 0 | Plain | the text itself: UTF-8, NFC, LF, nothing invisible |
| 1 | Visible bytes | any binary as scannable braille text, losslessly |
| 2 | Names | æ-names ↔ ASCII-only slugs for GitHub and Hugging Face |
| 3 | Agent controls | visible words INTENT PROPOSE HOLD COMMIT RECEIPT UNDO, in a verifiable log |
| 4 | Code mode | an agent writes one short program against a tiny document API; nothing applies until commit validates |

Four rules run through every layer:

1. **Visible over invisible.** Nothing that changes meaning may be invisible: no hidden control characters, no
   bidirectional overrides, no zero-width tricks.
2. **Reject, never guess.** Input that is not exactly valid is rejected with a stable error code and a position.
   Nothing is transliterated, repaired or "probably meant".
3. **Evidence ≠ Authority.** Logs, receipts and validation are evidence. They inform; the human decides. Only a
   human states an INTENT or orders an UNDO.
4. **Works on any OSW system.** Plain files, offline, no CDN, no vendor API, no network. The reference code uses
   only the Python standard library and dependency-free JavaScript.

## 2. Lineage

æscii does not replace ASCII; it keeps ASCII's bargain (a small, fixed, visible table that every machine agrees
on) and applies it to agents.

- Work on ASCII began in May 1961 when Bob Bemer submitted a proposal to the ASA X3.2 subcommittee; the first
  edition was published in 1963 (ASA X3.4-1963), with a major revision in 1967 and further revisions until
  1986 ([Wikipedia: ASCII]).
- ASCII encodes each character as a value from 0 to 127, a seven-bit integer: 128 code points, of which 33 are
  control characters and 95 are printable, in the standard as revised. (The 1963 edition still left 28 positions
  unassigned.) ([Wikipedia: ASCII])
- The first 128 code points of Unicode are the same as ASCII: the Unicode block "C0 Controls and Basic Latin"
  covers U+0000–U+007F ([Unicode chart U0000]), and UTF-8 maps U+0000–U+007F to the single octets 00–7F
  ([RFC 3629] §1).
- UTF-8 was devised in September 1992 by Ken Thompson, guided by design criteria specified by Rob Pike, for the
  Plan 9 operating system, and standardised through X/Open ([RFC 3629] §1; Pike's own account in
  [UTF-8 history]).
- Unicode's Braille Patterns block, U+2800–U+28FF, holds all 256 combinations of 8 dots; each character is named
  by its raised dots (BRAILLE PATTERN DOTS-1 is U+2801, … DOTS-12345678 is U+28FF) ([Unicode chart U2800]).

Consequence used throughout: **an ASCII file whose only control character is LF is already a valid æscii file.**
ASCII files that contain TAB, CR or other controls are ASCII, but they are not æscii text (§3.2); §3.4 defines
the single repair that is allowed.

## 3. Layer 0 · Plain

### 3.1 Encoding

æscii text **MUST** be well-formed UTF-8 ([RFC 3629]). Ill-formed input (overlong forms, surrogates, code points
above U+10FFFF, truncated sequences, stray continuation bytes) **MUST** be rejected with `E_TEXT_UTF8` and the
byte offset of the first byte of the first ill-formed sequence.

### 3.2 Forbidden code points

æscii text **MUST NOT** contain any of the following. The line and column (1-based; columns count code points)
of the first one **MUST** be reported.

| Code | Code points |
| --- | --- |
| `E_TEXT_CONTROL` | every C0 control U+0000–U+001F **except U+000A LINE FEED**, DELETE U+007F, every C1 control U+0080–U+009F (so TAB, CR, ESC, NEL are all forbidden) |
| `E_TEXT_BIDI` | U+061C, U+200E, U+200F, U+202A–U+202E, U+2066–U+2069 |
| `E_TEXT_INVISIBLE` | U+180E, U+200B, U+2060–U+2064, U+FEFF (not at the start) |
| `E_TEXT_BOM` | U+FEFF as the very first character |
| `E_TEXT_SEPARATOR` | U+2028, U+2029 (only LF ends a line) |
| `E_TEXT_SURROGATE` | a lone surrogate U+D800–U+DFFF (possible in in-memory strings, never in valid UTF-8) |

ZERO WIDTH JOINER and NON-JOINER (U+200D, U+200C), variation selectors and tag characters are **allowed in
text**, because emoji sequences and several scripts need them. They are not allowed in names (§5).

### 3.3 Normalization

æscii text **MUST** be in Unicode Normalization Form C ([UAX #15]). Text that is not NFC **MUST** be rejected
with `E_TEXT_NOT_NFC` and the first line that is not NFC. Validators **MUST NOT** normalize silently; the only
place normalization is applied is §3.4.

### 3.4 Canonicalization (the one allowed repair)

`canonicalize(bytes)` is defined as, in order:

1. decode strictly as UTF-8 (§3.1);
2. remove **one** leading U+FEFF, if present;
3. replace every CR LF pair by LF;
4. if any CR remains, reject with `E_TEXT_CONTROL` at its line and column;
5. normalize to NFC;
6. check the result against §3.2 and §3.3;
7. encode as UTF-8.

The result is the **canonical bytes** of the text: UTF-8, LF line ends, no BOM, NFC. `canonicalize` is
idempotent. A second BOM, a lone CR, a TAB or any other forbidden code point is still rejected: repairs beyond
these are guesses.

## 4. Layer 1 · Visible bytes

### 4.1 Mapping

Byte value `b` (0–255) is the character **U+2800 + b**. Bit `k` of the byte (value 2^k) is braille dot `k + 1`,
exactly as the Unicode character names state. Bytes are written in order; one byte is one character.

    68 6f 6c 61  ("hola")  ↔  ⡨⡯⡬⡡

### 4.2 Strict decoding

A strict decoder **MUST** accept only characters U+2800–U+28FF and **MUST** reject anything else, including
ordinary spaces, LF, U+2800-lookalikes and BOMs, with `E_BYTES_CHAR` and the position (0-based, counted in code
points) of the first offending character. The empty string decodes to zero bytes.

### 4.3 Wrapped mode

Wrapped mode exists so long binaries fit in editors and diffs. It is opt-in on both sides.

- A **wrapped encoder** with width `W ≥ 1` writes the cells in lines of exactly `W` cells, separated by a single
  LF; the last line holds the remainder. It writes no LF before the first line or after the last one.
  (The reference CLI adds one final LF on output; decoders accept it.)
- A **wrapped decoder** removes every LF and every CR that is **immediately followed by** LF, then decodes
  strictly. Any other character, including a lone CR, a CR at the end of the input, a space or a TAB, **MUST**
  be rejected with `E_BYTES_CHAR` at its position in the original input. Line lengths are not checked; empty
  lines are allowed.

CR LF is accepted because text files are often checked out with CR LF line ends; nothing else is, because
nothing else is unambiguous.

### 4.4 Limits

Implementations **MUST** bound their work: the reference rejects more than 16 MiB of decoded bytes with
`E_TOO_LARGE`, and checks the input length before scanning (at most 16 Mi characters in strict mode, 48 Mi in
wrapped mode). Encoding and decoding **MUST** be linear in the input size.

### 4.5 Rendering

U+2800 BRAILLE PATTERN BLANK (byte 0x00) is drawn as a blank cell in many fonts, although it does not act as a
space ([Unicode chart U2800]). This is a known tension with rule 1. Viewers **SHOULD** render cells as dot grids
(or outline empty cells) when showing æscii bytes. The mapping is kept because it is the natural one and because
Orbit Score uses U+2800 as its rest.

### 4.6 First application: Orbit Score

Orbit Score 0.1 (Yæl Méndez, 1 January 2027) is a plain-text rhythm notation in which one braille cell is one
16th note and each bit is one voice. It is the first application of Layer 1: an Orbit cell is exactly an æscii
byte. Orbit Score is specified separately and is not restated here. The film «scoræ · partitura hecha de
código» was scored with it: https://lutheraninstitute.github.io/molt-photos/films/scorae-es/

## 5. Layer 2 · Names

GitHub and Hugging Face repository names are ASCII-only. Layer 2 lets a name keep its æ and still become a valid
slug, losslessly and without guessing.

### 5.1 Alphabet

A name **MUST** consist only of `A–Z a–z 0–9 . _ -` and `æ` (U+00E6) and `Æ` (U+00C6). Every such string is
already NFC.

If the name contains any other code point, the encoder **MUST** reject it at the position of the first one:

- with `E_NAME_NOT_NFC` if the NFC form of the whole name would consist only of allowed characters (in Unicode
  15 the only such code point is U+212A KELVIN SIGN, whose NFC is `K`); the error names the NFC form, but the
  encoder **MUST NOT** use it;
- otherwise with `E_NAME_CHAR`. This covers Cyrillic `а` (U+0430), fullwidth letters, combining marks
  (NFD `a` + U+0306), `ǽ`, spaces, `/`, emoji, ZWJ/ZWNJ, variation selectors and bidi controls. Nothing is
  transliterated.

This sharpens the draft rule "NFC first": normalizing first would silently turn KELVIN SIGN into `K`, and then
`decode(encode(x)) ≠ x`.

### 5.2 Mapping

Encoding scans left to right:

| Name | Slug |
| --- | --- |
| `æ` | `ae` |
| `Æ` | `AE` |
| a literal pair `[aA][eE]` (`ae`, `AE`, `Ae`, `aE`) | the same two letters with `.` between them (`a.e`, `A.E`, `A.e`, `a.E`) |
| any other allowed character | itself |

A name that contains `[aA].[eE]` (a literal `a.e` in any case) **MUST** be rejected with `E_NAME_RESERVED_SEQ`,
because that sequence is how a literal pair is written.

    scoræ  → scorae  → scoræ        aerial → a.erial → aerial
    Æther  → AEther                 æscii  → aescii          aescii → a.escii
    aæe    → aaee                   æ.e    → ae.e            aeae   → a.ea.e

### 5.3 Decoding

Decoding scans left to right. At each position:

1. `[aA].[eE]` → the two letters (a literal pair); advance 3;
2. `ae` → `æ`, `AE` → `Æ`; advance 2;
3. `Ae` or `aE` → reject with `E_NAME_MIXED_PAIR` (the encoder never produces them);
4. any other character → itself; advance 1.

The decoder **MUST** accept only `A–Z a–z 0–9 . _ -` (`E_PROFILE_CHAR`) and **MUST** check that re-encoding the
result gives back the input exactly (`E_NAME_NONCANONICAL`; unreachable in a correct implementation, kept as
defence in depth).

### 5.4 Why this is lossless

- *Decoding inverts encoding.* An escape dot is always between a letter `a/A` and a letter `e/E`. In a slug, a
  `.` preceded by `a/A` and followed by `e/E` can only be an escape, because the corresponding literal sequence
  is forbidden in names. An undotted `ae`/`AE` can only come from `æ`/`Æ`, because literal pairs are always
  dotted. So the three decoding cases are disjoint and each undoes exactly one encoding case.
- *Encoding is injective* because it has a left inverse (decoding).
- *Every accepted slug is canonical*: a decoded name never contains `[aA].[eE]`, and re-encoding it reproduces the
  slug.
- The reference tests check all of this mechanically: every string up to length 6 over `a A e E . æ Æ x`
  (nearly 300 000 strings, of which more than 100 000 are accepted names) round-trips with no collision, and every slug up to length 7 over `a A e E . x` either
  decodes canonically or is rejected with `E_NAME_MIXED_PAIR`.

Encoding never creates `..`, `--`, or a leading or trailing `.` or `-`: an escape dot always sits between two
letters. It **can** lengthen a name (`æ` and literal pairs grow by one character), which is why profiles are
checked after encoding.

### 5.5 Target profiles

After encoding, the slug **MUST** satisfy the chosen profile, checked in this order:

| Check | `github` | `hf` | Code |
| --- | --- | --- | --- |
| non-empty | yes | yes | `E_NAME_EMPTY` |
| charset `[A-Za-z0-9._-]` | yes | yes | `E_PROFILE_CHAR` |
| maximum length | 100 | 96 | `E_PROFILE_LENGTH` |
| reserved names | `.` `..` | — | `E_PROFILE_RESERVED` |
| forbidden runs | — | `--` `..` | `E_PROFILE_RUN` |
| cannot start or end with | — | `-` `.` | `E_PROFILE_EDGE` |
| cannot end with `.git` (any case) | yes | yes | `E_PROFILE_GIT_SUFFIX` |

Sources, checked 1 January 2027:

- GitHub: "The repository name must not exceed 100 characters, and can only contain ASCII letters, digits, and
  the characters `.`, `-`, and `_`." ([GitHub Docs: Creating a new repository]). GitHub's documentation does not
  state the `.` / `..` reservation or the `.git` suffix rule; those come from community testing
  ([github-limits], [github/docs#44518]) and are enforced here because rejecting is safer than a silent rename
  by GitHub.
- Hugging Face: `huggingface_hub` `validate_repo_id` — 1 to 96 characters, ASCII `[A-Za-z0-9._-]` (the regex is
  compiled with `re.ASCII`), cannot start or end with `-` or `.`, no `--` or `..`, cannot end with `.git`
  ([huggingface_hub _validators.py]). The library checks `.git` case-sensitively; æscii rejects any case.

Profiles apply to the repository **name** only, never to `owner/name`.

### 5.6 Order of checks and limits

Encoder: type → more than 256 code points (`E_NAME_TOO_LONG`, checked before any other work) → empty → first
character outside the alphabet (§5.1) → reserved sequence → encode → profile (§5.5). Decoder: type → longer than
768 characters (`E_NAME_TOO_LONG`) → empty → profile (or the bare charset when no profile is given) → scan
(§5.3) → decoded name longer than 256 (`E_NAME_TOO_LONG`) → canonical check.

## 6. Layer 3 · Agent controls

ASCII's C0 block gave teleprinters words such as ACK, NAK and CAN. Layer 3 gives agents six visible words.

| Verb | Written by | Meaning |
| --- | --- | --- |
| `INTENT` | human | a person states the goal; the origin of authority. Its text **MUST NOT** be empty. |
| `PROPOSE` | agent | an agent offers one change: `set <key> "<value>"` or `clear <key>` |
| `HOLD` | host | validation failed (or the host stopped the change); pending proposals are discarded; nothing applies |
| `COMMIT` | host | the pending proposals validated and were applied, atomically, at this line (the boundary) |
| `RECEIPT` | host | SHA-256 of the canonical document right after a COMMIT or UNDO |
| `UNDO` | human | the person reverts the most recent commit that has not been undone |

### 6.1 Roles

A role is `human`, `agent` or `host`, optionally followed by `:` and an id of 1–64 characters from
`[A-Za-z0-9._-]` (`human:yael`, `agent:codex-1`, `host:osw`). Each verb **MUST** come from the role in the table
(`E_LOG_ROLE_VERB`). Only the human role may write INTENT and UNDO, and the human role may write nothing else.

**The log records claimed roles. It proves nothing about who actually wrote a line.** Anyone who can edit the
file can write `INTENT human`. Receipts are unkeyed hashes: they prove that a replay of the log yields the
recorded documents, not who produced them. Identity, signatures and keys are out of scope for 0.1 (§11).

### 6.2 Grammar

A log is æscii text (§3) — so UTF-8, NFC, LF-only, no TAB, no bidi controls — structured as lines:

```abnf
log      = header LF *( line LF ) [ line ]        ; a final LF is optional
header   = %xC3.A6 "scii-log 0.1"                 ; "æscii-log 0.1", exactly
line     = blank / comment / entry
blank    = ""
comment  = "#" *char
entry    = intent / propose / hold / commit / receipt / undo
intent   = "INTENT"  SP role SP literal
propose  = "PROPOSE" SP role SP ( "set" SP key SP literal / "clear" SP key )
hold     = "HOLD"    SP role SP literal
commit   = "COMMIT"  SP role
receipt  = "RECEIPT" SP role SP 64hexlower
undo     = "UNDO"    SP role
role     = ( "human" / "agent" / "host" ) [ ":" 1*64idchar ]
idchar   = ALPHA / DIGIT / "." / "_" / "-"
key      = ( %x61-7A / DIGIT ) *63( %x61-7A / DIGIT / "." / "_" / "-" )   ; lowercase
literal  = DQUOTE *( lchar / "\\" ( "\" / DQUOTE / "n" ) ) DQUOTE
lchar    = any character allowed by §3 except DQUOTE, "\" and LF
hexlower = DIGIT / %x61-66
```

- Tokens are separated by exactly one space; leading or trailing spaces are rejected (`E_LOG_SPACE`).
- A literal has exactly three escapes: `\\`, `\"` and `\n`. Every other escape is rejected (`E_LOG_ESCAPE`),
  including `\t` and `\u0041`. So each value has exactly one spelling.
- Every value (INTENT text, HOLD reason, PROPOSE value) **MUST** itself be æscii text after unescaping: NFC, no
  forbidden code points (§3), at most 64 KiB of UTF-8 (`E_DOC_VALUE_SIZE`).
- Blank lines and `#` comments carry no meaning and no authority.

### 6.3 Replay rules

A verifier replays the log from the **empty document** and **MUST** reject the whole log, with the line number,
at the first violation:

1. The first line is the header (`E_LOG_HEADER`).
2. A PROPOSE before any INTENT is rejected (`E_LOG_NO_INTENT`). At most 1024 proposals may be pending.
3. INTENT and UNDO are rejected while proposals are pending (`E_LOG_STATE`).
4. HOLD discards all pending proposals (it may also appear with none pending).
5. COMMIT applies all pending proposals in order, as one atomic change, with the validation of §7.3. A COMMIT
   whose change does not validate is rejected with that validation's code: the host should have written HOLD.
6. UNDO restores the document exactly as it was before the most recent commit not yet undone
   (`E_LOG_NOTHING_TO_UNDO` if none). Repeated UNDOs walk further back.
7. The line directly after every COMMIT and every UNDO **MUST** be a RECEIPT — no blank line or comment between
   (`E_LOG_MISSING_RECEIPT`) — and a RECEIPT anywhere else is rejected (`E_LOG_STATE`).
8. Each RECEIPT **MUST** equal the SHA-256 ([FIPS 180-4]) of the canonical document bytes (§6.4), in lowercase
   hex (`E_LOG_RECEIPT_MISMATCH`, which reports the expected value).
9. Proposals still pending at the end are allowed (an in-flight log) and reported.

### 6.4 Canonical document bytes

The document is a map from keys to values. Its canonical bytes are the UTF-8 encoding of

    "æscii-doc 0.1" LF
    then, for each key in ascending order of its (ASCII) bytes:  key SP literal(value) LF

where `literal` is the escaping of §6.2. The empty document's receipt is
`f3216fe9b02acc41973ff07990a18520bd85294db2024f19ca67323af92d8e54`. Values are already canonical text
(validated on entry), so no normalization happens at hashing time.

### 6.5 Example

```
æscii-log 0.1
INTENT human "título: scoræ"
PROPOSE agent set title "scoræ"
COMMIT host
RECEIPT host 3d25efd610d6ff5eaad04bf0b0f3e831c68a3cd28c3737bc3b00951e45002be8
HOLD host "E_TEXT_BIDI at proposal 1; 1 proposal(s) discarded"
UNDO human
RECEIPT host f3216fe9b02acc41973ff07990a18520bd85294db2024f19ca67323af92d8e54
```

## 7. Layer 4 · Code mode

### 7.1 The document API

An agent does not edit files directly. It writes **one short program** against four calls:

| Call | Meaning |
| --- | --- |
| `read(key)` | the committed value with this change's pending proposals applied, or null |
| `set(key, value)` | propose a value (a string) |
| `clear(key)` | propose removing a key |
| `commit()` | ask the host to validate and apply the change; at most once per program |

The human side has `intent(text)` and `undo()`.

### 7.2 Semantics

- Nothing applies until `commit()` **and** validation succeeds. Then the host writes the PROPOSE lines, COMMIT and
  RECEIPT. If validation fails, the host writes **one** HOLD line and no PROPOSE lines; the document is unchanged.
- A HOLD reason written by the reference hosts is built only from the error code and the proposal number
  (`E_DOC_CLEAR_MISSING at proposal 2; 3 proposal(s) discarded`), so every conforming implementation writes the
  same bytes.
- A program that ends without `commit()`, raises, exceeds its time limit, or calls `commit()` twice gets a HOLD.
- A host **MUST NOT** convert non-string keys or values into strings (no `repr`, no `toString`): they are rejected
  (`E_TYPE`, `E_DOC_KEY`).
- The human can `undo()` any commit, most recent first.

### 7.3 Validation of a change

In order, for each proposal, then for the whole result:

| Rule | Code |
| --- | --- |
| an INTENT exists | `E_LOG_NO_INTENT` |
| the change is not empty | `E_DOC_EMPTY_COMMIT` |
| at most 1024 proposals | `E_DOC_TOO_MANY_OPS` |
| key matches `[a-z0-9][a-z0-9._-]{0,63}` | `E_DOC_KEY` |
| value is a string | `E_TYPE` |
| value is æscii text (§3), at most 64 KiB UTF-8 | `E_TEXT_*`, `E_DOC_VALUE_SIZE` |
| `clear` names a key that exists at that point of the change | `E_DOC_CLEAR_MISSING` |
| at most 1024 keys after the change | `E_DOC_TOO_MANY_KEYS` |
| canonical document at most 1 MiB | `E_DOC_TOO_LARGE` |

### 7.4 Isolation is the host's job

**The reference implementation is not a security sandbox.** `aescii.codemode.run_program` runs the program in a
separate Python process with an empty environment, a wall-clock limit, its own process group (killed on
timeout), and, on POSIX, CPU, memory and file-size limits. That bounds accidents; it does not contain an
adversary: the program can still read and write files, open network connections and start processes. A host that
runs untrusted agent code **MUST** provide real isolation (a container or VM without network, seccomp, a WASM
runtime, a browser Worker with a strict CSP, …). The JavaScript reference provides the `Document` model only; the
host chooses how to run agent code. See SECURITY.md.

## 8. Error codes

| Code | Layer | Meaning |
| --- | --- | --- |
| `E_TYPE` | all | wrong input type |
| `E_TOO_LARGE` | all | a size limit (§9) |
| `E_TEXT_UTF8` `E_TEXT_CONTROL` `E_TEXT_BIDI` `E_TEXT_INVISIBLE` `E_TEXT_BOM` `E_TEXT_SEPARATOR` `E_TEXT_SURROGATE` `E_TEXT_NOT_NFC` | 0 | §3 |
| `E_BYTES_CHAR` `E_WRAP` | 1 | §4 |
| `E_NAME_EMPTY` `E_NAME_TOO_LONG` `E_NAME_CHAR` `E_NAME_NOT_NFC` `E_NAME_RESERVED_SEQ` `E_NAME_MIXED_PAIR` `E_NAME_NONCANONICAL` | 2 | §5 |
| `E_PROFILE_UNKNOWN` `E_PROFILE_CHAR` `E_PROFILE_LENGTH` `E_PROFILE_RESERVED` `E_PROFILE_RUN` `E_PROFILE_EDGE` `E_PROFILE_GIT_SUFFIX` | 2 | §5.5 |
| `E_LOG_HEADER` `E_LOG_VERB` `E_LOG_ROLE` `E_LOG_ROLE_VERB` `E_LOG_SPACE` `E_LOG_SYNTAX` `E_LOG_ESCAPE` `E_LOG_EMPTY_INTENT` `E_LOG_NO_INTENT` `E_LOG_STATE` `E_LOG_MISSING_RECEIPT` `E_LOG_RECEIPT_MISMATCH` `E_LOG_NOTHING_TO_UNDO` | 3 | §6 |
| `E_DOC_KEY` `E_DOC_VALUE_SIZE` `E_DOC_CLEAR_MISSING` `E_DOC_EMPTY_COMMIT` `E_DOC_TOO_MANY_OPS` `E_DOC_TOO_MANY_KEYS` `E_DOC_TOO_LARGE` `E_DOC_OP` | 4 | §7 |

Codes and positions are normative and identical across implementations. Human-readable messages are not; they
**MUST NOT** echo raw forbidden characters (the reference writes `U+202E`).

## 9. Limits (reference values)

| Limit | Value |
| --- | --- |
| Layer 0 input | 16 MiB |
| Layer 1 decoded bytes | 16 MiB (CLI input up to 64 MiB of UTF-8 in wrapped mode) |
| name, before encoding | 256 code points |
| log | 16 MiB, lines at most 256 KiB of UTF-8 |
| hashing per verify | 256 MiB of canonical bytes in total |
| value | 64 KiB UTF-8 · keys 1024 · document 1 MiB · proposals per change 1024 |
| code-mode program | 64 Ki characters, 2 s default, 512 MiB memory (POSIX), 4 MiB output |

Implementations **MAY** choose other limits but **MUST** have limits, and **MUST** check input size before
doing non-linear work.

## 10. Conformance

`vectors/*.json` holds the shared conformance vectors: valid cases with their outputs and invalid cases with the
expected error code and position or line. Every implementation **MUST** pass all of them. The two reference
implementations (Python `aescii/`, JavaScript `js/aescii.mjs`) run them in CI, and a parity test compares both on
thousands of random inputs byte for byte.

Unicode version: NFC checks depend on the Unicode data of the runtime (Python 3.10 ships Unicode 13.0, Python 3.12 ships 15.0,
Node 22.24 ships 17.0). Results can differ for code points unassigned in one of them. The vectors use only characters assigned in
Unicode 13.

## 11. Open for 0.2

- Signatures for log lines and receipts (who, not just what); key distribution.
- Selective revert of an older commit without undoing the newer ones.
- A `BASE` line so a log can start from an existing document.
- More name profiles (npm, PyPI, DNS labels) and a canonical wrapped width.
- Pinning a Unicode version for NFC.
- A streaming Layer 1 decoder.

## 12. References

- [RFC 2119] Bradner, "Key words for use in RFCs to Indicate Requirement Levels", https://www.rfc-editor.org/rfc/rfc2119
- [RFC 8174] Leiba, "Ambiguity of Uppercase vs Lowercase in RFC 2119 Key Words", https://www.rfc-editor.org/rfc/rfc8174
- [RFC 3629] Yergeau, "UTF-8, a transformation format of ISO 10646", https://www.rfc-editor.org/rfc/rfc3629
- [UTF-8 history] Pike, mail of 30 April 2003, https://www.cl.cam.ac.uk/~mgk25/ucs/utf-8-history.txt
- [Wikipedia: ASCII] https://en.wikipedia.org/wiki/ASCII
- [Unicode chart U0000] C0 Controls and Basic Latin, https://www.unicode.org/charts/PDF/U0000.pdf
- [Unicode chart U2800] Braille Patterns, https://www.unicode.org/charts/PDF/U2800.pdf
- [UAX #15] Unicode Normalization Forms, https://www.unicode.org/reports/tr15/
- [FIPS 180-4] Secure Hash Standard, https://csrc.nist.gov/pubs/fips/180-4/upd1/final
- [GitHub Docs: Creating a new repository] https://docs.github.com/en/repositories/creating-and-managing-repositories/creating-a-new-repository
- [github-limits] https://github.com/dead-claudia/github-limits
- [github/docs#44518] https://github.com/github/docs/issues/44518
- [huggingface_hub _validators.py] https://github.com/huggingface/huggingface_hub/blob/main/src/huggingface_hub/utils/_validators.py
- Orbit Score 0.1, Yæl Méndez, 1 January 2027 (separate specification).
