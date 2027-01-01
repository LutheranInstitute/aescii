# Changelog

## 0.1.0 · 2027-01-01

First public draft.

- `SPEC.md` 0.1: Layer 0 (plain text), Layer 1 (visible bytes, strict and wrapped), Layer 2 (names with
  `github` and `hf` profiles), Layer 3 (INTENT · PROPOSE · HOLD · COMMIT · RECEIPT · UNDO logs with `verify`),
  Layer 4 (code-mode document API), error codes, limits, lineage with sources.
- Python reference package `aescii/` (standard library only) and CLI `python -m aescii`.
- JavaScript reference `js/aescii.mjs` (no dependencies, browsers and Node), with a built-in SHA-256.
- Shared conformance vectors `vectors/*.json`, run by both implementations; seeded property and fuzz tests;
  exhaustive Layer 2 round-trip and injectivity checks; Python↔JS parity test.
- Reference code-mode runner with time, memory, output and process-group limits (not a security sandbox).
- Static playground in `docs/` (CSP `default-src 'none'`, no network).
- Self code review in `REVIEW.md`; `SECURITY.md`, `CONTRIBUTING.md`, MIT licence for code, CC BY 4.0 for the spec.
