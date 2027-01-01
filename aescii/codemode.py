# SPDX-License-Identifier: MIT
"""Layer 4 · Code mode reference runner.

An agent writes one short Python program against `doc` (read, set, clear, commit).
run_program() executes it in a separate Python process with a time limit, an empty
environment and (on POSIX) CPU and memory limits, collects the operations it asked
for, and replays them on the host Document. Nothing applies unless commit validates.

THIS IS NOT A SECURITY SANDBOX. The child process can still open files, use the
network and call anything Python offers. Isolation (containers, seccomp, WASM,
a VM, no network) is the host's job. See SECURITY.md.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile

from .document import Document, Result, visible

MAX_PROGRAM_CHARS = 64 * 1024
MAX_OUTPUT_BYTES = 4 * 1024 * 1024

_CHILD = r'''
import json, sys
result_out = sys.stdout
sys.stdout = sys.stderr  # print() in the agent program must not corrupt the result channel
req = json.loads(sys.stdin.read())
view = dict(req["snapshot"])
ops = []
state = {"committed": False}

def wire(x):
    # Only str travels as-is. Anything else is marked so the host rejects it (E_TYPE): never repr, never guess.
    return x if isinstance(x, str) else {"non_str": type(x).__name__}

class Doc:
    def read(self, key):
        return view.get(key)
    def set(self, key, value):
        if state["committed"]:
            raise RuntimeError("commit() already called; one change per program")
        ops.append(["set", wire(key), wire(value)])
        if isinstance(key, str):
            view[key] = value
    def clear(self, key):
        if state["committed"]:
            raise RuntimeError("commit() already called; one change per program")
        ops.append(["clear", wire(key)])
        if isinstance(key, str):
            view.pop(key, None)
    def commit(self):
        if state["committed"]:
            raise RuntimeError("commit() already called; one change per program")
        state["committed"] = True

out = {"ops": ops}
try:
    exec(compile(req["source"], "<agent program>", "exec"), {"doc": Doc(), "__name__": "__agent__"})
except BaseException as e:
    out["error"] = type(e).__name__ + ": " + str(e)[:200]
out["committed"] = state["committed"]
result_out.write(json.dumps(out))
result_out.flush()
'''


def _limits(cpu_seconds: int, memory_bytes: int, file_bytes: int):  # pragma: no cover - runs in the child
    def apply():
        try:
            import resource
            for lim, val in ((resource.RLIMIT_CPU, cpu_seconds), (resource.RLIMIT_AS, memory_bytes),
                             (resource.RLIMIT_FSIZE, file_bytes)):
                resource.setrlimit(lim, (val, val))
        except (ImportError, ValueError, OSError):
            pass
    return apply


def _kill_group(proc: subprocess.Popen) -> None:
    try:
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGKILL)
        else:  # pragma: no cover
            proc.kill()
    except (ProcessLookupError, PermissionError):
        pass
    proc.wait()


def run_program(source: str, doc: Document, *, timeout: float = 2.0, agent: str = "agent",
                memory_bytes: int = 512 * 1024 * 1024) -> Result:
    """Run an agent program and return the COMMIT or HOLD result. The human can doc.undo() afterwards."""
    if doc.pending:
        return doc.hold("host had pending proposals before the program ran")
    if not isinstance(source, str) or len(source) > MAX_PROGRAM_CHARS:
        return doc.hold(f"program missing or longer than {MAX_PROGRAM_CHARS} characters")
    req = json.dumps({"source": source, "snapshot": doc.state}).encode("utf-8")
    kwargs = {}
    if os.name == "posix":
        # Own process group so a timeout kills grandchildren too; output goes to a file capped by RLIMIT_FSIZE.
        kwargs["start_new_session"] = True
        kwargs["preexec_fn"] = _limits(max(1, int(timeout) + 1), memory_bytes, MAX_OUTPUT_BYTES + 1)
    with tempfile.TemporaryFile() as out_f:
        proc = subprocess.Popen([sys.executable, "-I", "-S", "-c", _CHILD], stdin=subprocess.PIPE,
                                stdout=out_f, stderr=subprocess.DEVNULL, env={}, **kwargs)
        try:
            proc.communicate(req, timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_group(proc)
            return doc.hold(f"program exceeded the {timeout:g} s time limit")
        except BaseException:
            _kill_group(proc)
            raise
        if os.name == "posix":
            _kill_group(proc)  # reap anything the program left running in its group
        out_f.seek(0)
        raw = out_f.read(MAX_OUTPUT_BYTES + 1)
    if len(raw) > MAX_OUTPUT_BYTES:
        return doc.hold("program output exceeded the host limit")
    try:
        out = json.loads(raw.decode("utf-8"))
        ops = out["ops"]
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        return doc.hold(f"program crashed (exit status {proc.returncode})")
    if out.get("error"):
        return doc.hold("program raised " + visible(out["error"], 120))
    if not out.get("committed"):
        return doc.hold("program ended without commit()")
    for op in ops:
        if not isinstance(op, list) or not op:
            return doc.hold("malformed operation from program")
        if op[0] == "set" and len(op) == 3:
            doc.set(op[1], op[2])
        elif op[0] == "clear" and len(op) == 2:
            doc.clear(op[1])
        else:
            return doc.hold("malformed operation from program")
    return doc.commit(who=agent)
