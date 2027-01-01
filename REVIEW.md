# REVIEW · «æscii» 0.1.0

A full code review of this repository's first implementation, written as if reviewing a stranger's pull request:
correctness, spec ambiguities, denial of service, Unicode pitfalls, error messages, API ergonomics, and parity
between Python and JavaScript. Every finding is listed with its severity and its fix, or why it was deferred.

Reviewed 1 January 2027, before the first push; every fix below is in 0.1.0. Severities: **High** (wrong results or
escapes a stated guarantee), **Medium** (resource exhaustion, broken ergonomics), **Low**, **Info**, and **Spec**
(the draft allowed more than one reading; a decision was made and written into SPEC.md).

## Summary

| Severity | Found | Fixed | Decided in spec | Deferred / by design |
| --- | --- | --- | --- | --- |
| High | 3 | 3 | | |
| Medium | 6 | 6 | | |
| Low | 8 | 4 | | 4 |
| Info | 4 | | | 4 |
| Spec | 7 | | 7 | |

How the findings were found: the Python↔JS parity test (R-01), reading the runner as an attacker (R-02–R-05),
measuring worst cases (R-06, R-07, R-09), an exhaustive search over Unicode (R-10), and the first CI run
(R-28).

## Findings

### R-01 · High · Fixed — logs were not byte-identical across implementations
HOLD reasons embedded each implementation's own error message (`clear of 'a'` in Python, `clear of "a"` in JS),
so the same session produced different log bytes. The parity test caught it: 171 of 4 000 random cases differed.
**Fix:** a HOLD reason is built only from the error code and the proposal number
(`E_DOC_CLEAR_MISSING at proposal 1; 2 proposal(s) discarded`); SPEC §7.2 makes this normative. The parity
test now passes on 4 000 cases in CI and passed on 50 000 cases (10 seeds) during the review.

### R-02 · High · Fixed — timeout left grandchildren running
`subprocess.run(timeout=…)` kills only the direct child; a program that started a subprocess and then looped
forever left the subprocess alive after the HOLD. **Fix:** the child runs in its own session/process group and the
whole group is killed on timeout and after exit. Test: `test_grandchild_is_killed_on_timeout`.

### R-03 · High · Fixed — non-string values were turned into text (a guess)
The child serialised results with `json.dumps(..., default=repr)`, so `doc.set("a", b"x")` committed the text
`b'x'`. That violates "reject, never guess". **Fix:** only `str` crosses the channel; anything else is sent as a
typed marker and rejected by the host with `E_TYPE` / `E_DOC_KEY`. Test:
`test_non_string_values_are_rejected_not_reprd`.

### R-04 · Medium · Fixed — unbounded output buffering
`capture_output=True` buffered everything the child wrote, so a program could exhaust the host's memory within
its time limit. **Fix:** stdout goes to a temporary file capped by `RLIMIT_FSIZE` (POSIX) and is read with a
bounded `read`; stderr is discarded. Test: `test_output_flood_holds`.

### R-05 · Medium · Fixed — `print()` in an agent program broke the result channel
Results shared stdout with the program, so any debugging `print` made the host report a crash. **Fix:** the child
points `sys.stdout` at stderr before running the program and writes the result to the original stdout. Test:
`test_print_does_not_break_results`.

### R-06 · Medium · Fixed — `verify` work grew with commits × document size
Each RECEIPT re-serialises and hashes the whole document. A 16 MiB log could ask for tens of gigabytes of hashing.
**Fix:** a total hashing budget (256 MiB of canonical bytes per verify, `E_TOO_LARGE`). Because every COMMIT and
UNDO must be followed by a RECEIPT, serialisation work is bounded by twice the budget. Test: `test_verify_budget`.

### R-07 · Medium · Fixed — CLI read unbounded input, and capped wrapped decoding too low
The CLI read all of stdin before any size check, and `bytes-decode` capped its UTF-8 input at 16 MiB, which is
only about 5.3 MiB of decoded bytes (each braille cell is 3 UTF-8 bytes). **Fix:** every command reads at most
`limit + 1` bytes; `bytes-decode` accepts up to 64 MiB of UTF-8 so the full 16 MiB of bytes round-trips.

### R-08 · Medium · Fixed — undo memory
Storing a document snapshot per commit would cost O(document × commits). **Fix:** the undo stack stores inverse
operations (key, previous value), so memory is O(size of each change).

### R-09 · Medium · Fixed — Layer 0 check was a Python loop per character
`check_text` took 2.2 s on 15 MB. **Fix:** one compiled-regex scan (0.09 s); line and column are computed only for
the first hit. `test_fast_scan_matches_classify_on_every_code_point` checks that the regex and `classify()` agree
on all 1 114 112 code points.

### R-10 · Spec — "NFC first" would have broken the round trip
Normalising names before checking them would silently accept U+212A KELVIN SIGN as `K`, so
`decode(encode("\u212a")) == "K"`. An exhaustive search over all code points found KELVIN SIGN to be the only
character whose NFC falls into the name alphabet (Unicode 15). **Decision:** names are checked as given; such
input is rejected with `E_NAME_NOT_NFC`, and the message names the NFC form without using it (SPEC §5.1).

### R-11 · Spec — "every ASCII file is an æscii file" contradicted the control-character rule
ASCII has TAB and CR; the rules forbid every C0 control except LF. **Decision:** an ASCII file whose only control
character is LF is æscii; `canonicalize()` is the single allowed repair (one leading BOM removed, CR LF → LF,
NFC), and a lone CR, a TAB or a second BOM is still rejected (SPEC §2, §3.4).

### R-12 · Spec — "only INTENT and UNDO may come from the human role" had two readings
Human-only verbs, or the only verbs a human may write. **Decision:** both hold, through a verb → role table with
a third role, `host`, for HOLD, COMMIT and RECEIPT (SPEC §6, §6.1).

### R-13 · Spec — "RECEIPT = SHA-256 of the result" did not say of what, or when
**Decision:** SHA-256 of the canonical document bytes (SPEC §6.4), required on the line directly after every
COMMIT and UNDO and forbidden anywhere else.

### R-14 · Spec — "the human reverts any commit"
**Decision:** UNDO reverts the most recent commit not yet undone; repeated UNDOs reach any earlier commit.
Selective revert is open for 0.2. INTENT and UNDO are rejected while proposals are pending, so nothing is
discarded silently.

### R-15 · Spec — empty INTENT
An empty goal is not a goal. **Decision:** `E_LOG_EMPTY_INTENT`.

### R-16 · Spec — literal escapes
JSON-style strings allow many spellings of one value (`\u0061`, `\t`) and can smuggle control characters into an
otherwise visible line. **Decision:** exactly three escapes, `\\`, `\"` and `\n`; every value has one spelling.

### R-17 · Low · Fixed (verified by tests) — UTF-16 positions in JavaScript
JS string indices count UTF-16 units; Python counts code points. All reported positions and columns are code
points in both implementations. Vectors put astral characters (😀) before errors, and the parity test compares
positions.

### R-18 · Low · Fixed — `TextDecoder` hides a BOM by default
The WHATWG decoder strips a leading BOM unless `ignoreBOM: true`. The JS reference sets it, and uses its own
UTF-8 validator so `E_TEXT_UTF8` reports the same byte offset as Python.

### R-19 · Low · Fixed — vector files contained invisible characters
Writing vectors with `ensure_ascii=False` put raw U+202E, combining marks and KELVIN SIGN into the JSON. **Fix:**
the generator escapes invisible, combining and confusable characters, and `tests/test_repo.py` checks that every
text file in the repository is strict æscii text.

### R-28 · Low · Fixed — vector generator needed Python 3.12
The first CI run failed on Python 3.10 and 3.11: `tools/make_vectors.py` put a backslash inside an f-string
expression, which only Python 3.12+ (PEP 701) accepts. The package itself was fine. **Fix:** the receipts are
computed outside the f-strings; the full suite was then run locally on 3.10, 3.11, 3.12 and 3.13 before pushing.

### R-20 · Low · Deferred — Unicode version skew
NFC checks use the runtime's Unicode data (Python 3.10: 13.0; Node 22.24: 17.0). Code points unassigned in one
runtime can normalise differently. Documented in SPEC §10; vectors use Unicode ≤ 13 characters. Pinning a version
is open for 0.2.

### R-21 · Low · Deferred — U+2800 is drawn blank
Byte 0x00 maps to BRAILLE PATTERN BLANK, which many fonts draw empty: a tension with "visible over invisible".
Kept because it is the natural mapping and Orbit Score uses it as the rest; SPEC §4.5 asks viewers to draw dot
grids.

### R-22 · Low · Deferred — string size caps count differently
For `str` input, Python caps count code points and JS caps count UTF-16 units, so an input near 16 Mi characters
can be accepted by one and rejected by the other. Byte input (files, CLI) is exact in both. Documented.

### R-23 · Low · Deferred — leading `-` in GitHub slugs
The `github` profile allows a leading `-` because GitHub does; such a slug can be read as a command-line option.
Callers should pass `--` before it.

### R-24 · Info · Deferred — sources for some GitHub rules
GitHub's documentation states the 100-character limit and the charset. The `.` / `..` reservation and the `.git`
suffix rule come from community testing and are enforced conservatively. Hugging Face checks `.git`
case-sensitively; æscii rejects any case.

### R-25 · Info · Deferred — runner portability
The runner uses `preexec_fn` (not safe in multithreaded hosts) and `env={}` (can break Python on Windows). It is
POSIX-first by intent; production hosts bring their own isolation.

### R-26 · Info · By design — the runner is not a sandbox
A program can read and write files and open connections; the tests demonstrate a file write. SPEC §7.4 and
SECURITY.md say so plainly.

### R-27 · Info · By design — logs do not prove identity
Roles are claims and receipts are unkeyed hashes. Signatures are open for 0.2.

## Checked and found correct

- Layer 2 round trip and injectivity: all strings up to length 6 over `a A e E . æ Æ x` (299 592 strings, over
  100 000 accepted), all slugs up to length 7 over `a A e E . x`, and 9 000 random names per implementation per
  profile. `E_NAME_NONCANONICAL` never fires.
- Layer 1: all 256 byte values, 3 000 random buffers per implementation, CR LF variants, every foreign code point
  sampled, 16 MiB round trip in linear time.
- Literal escaping round-trips on 3 000 random values; `canonicalize` is idempotent on 3 000 random inputs.
- 300 random agent sessions per implementation: every log verifies, and flipping one hex digit of any RECEIPT is
  reported at the right line. 3 000 mutated logs per implementation never raise anything but `AesciiError`.
- Pure-JS SHA-256 matches `node:crypto` on 500 random inputs.
- Error messages never contain raw forbidden characters (asserted for every vector).
