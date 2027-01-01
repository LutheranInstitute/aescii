# Contributing to «æscii»

Gracias · thank you. This project works in public: #opensourceware.

## Ground rules

1. **Spec first.** A behaviour change starts as a change to `SPEC.md`, then vectors, then both implementations.
2. **Vectors are the contract.** Add a case to `tools/make_vectors.py` (expected values written by hand or from
   first principles, never by calling the package), run `python tools/make_vectors.py`, and commit the JSON.
   `tests/test_repo.py` fails if the JSON is stale.
3. **Python and JS move together.** Same error codes, same positions, same log bytes. `tests/test_parity.py`
   compares them on thousands of random inputs; keep it green.
4. **Reject, never guess.** No transliteration, no silent repair, no "probably meant".
5. **No dependencies.** Python standard library only; JavaScript with zero packages. No network in tests.
6. **Every text file in the repo is æscii text** (UTF-8, NFC, LF, no TAB, no invisible characters).
   `tests/test_repo.py` checks it.
7. If you touch `js/aescii.mjs`, copy it to `docs/aescii.js` (the playground ships the tested module).

## Running the checks

```sh
python -m unittest discover -s tests -v
node --test js/test.mjs
```

## Licences

Code contributions are MIT (LICENSE). Contributions to `SPEC.md` and other specification text are CC BY 4.0
(NOTICE). By opening a pull request you agree to license your contribution under those terms.
