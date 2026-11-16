"""Run a Blender/``bpy`` script in a fresh subprocess and collect its results.

``bpy`` is a process-global singleton: one scene, one ``bpy.data``, one set of
node groups, and no way to unload it. A bad parameter can crash the interpreter
or leave a scene that quietly poisons the next build. Sub-agents iterate on
parameters by definition, so every attempt gets its own process.

The child talks back through a sentinel-delimited JSON block on stdout, so a
generator's own chatter (and Blender's) can flow through untouched::

    # in the child
    from shape_tools.runner import emit
    emit({"verts": 24578})

    # in the parent
    result = run_bpy(source, cwd=project_dir)
    result["data"]["verts"]
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path
from typing import Any

from .registry import EXP_ROOT, VENV_PYTHON

# Chosen to be improbable in Blender's own output and safe inside a JSON string.
_BEGIN = "<<<SHAPE_RESULT"
_END = "SHAPE_RESULT>>>"

DEFAULT_TIMEOUT = 600.0

#: Harmless noise every headless bpy run produces; hidden unless something failed.
_NOISE = (
    "CUEW initialization failed",
    "Cycles: device",
    "Color management: using fallback mode",
    "Warning: Could not find a valid",
)


# ---------------------------------------------------------------------------
# child side
# ---------------------------------------------------------------------------


def emit(payload: Any) -> None:
    """Send a structured result back to :func:`run_bpy`. Call from the child."""
    sys.stdout.flush()
    sys.stdout.write(f"\n{_BEGIN}{json.dumps(payload, default=str)}{_END}\n")
    sys.stdout.flush()


# ---------------------------------------------------------------------------
# parent side
# ---------------------------------------------------------------------------


def _parse_emitted(stdout: str) -> tuple[Any, str]:
    """Split ``stdout`` into (last emitted payload, output with blocks removed)."""
    payload = None
    clean: list[str] = []
    rest = stdout
    while True:
        start = rest.find(_BEGIN)
        if start < 0:
            clean.append(rest)
            break
        end = rest.find(_END, start)
        if end < 0:
            clean.append(rest)
            break
        blob = rest[start + len(_BEGIN):end]
        try:
            payload = json.loads(blob)
        except json.JSONDecodeError:
            pass  # truncated or interleaved; the text stays available in stdout
        clean.append(rest[:start])
        rest = rest[end + len(_END):]
    return payload, "".join(clean)


def clean_log(text: str, *, limit: int = 4000) -> str:
    """Drop known-harmless bpy noise and clip to something a model can read."""
    lines = [
        line for line in text.splitlines()
        if line.strip() and not any(n in line for n in _NOISE)
    ]
    out = "\n".join(lines)
    if len(out) > limit:
        head, tail = out[: limit // 2], out[-limit // 2:]
        out = f"{head}\n... [{len(out) - limit} chars trimmed] ...\n{tail}"
    return out


import threading
import time

_ACTIVE_PROCS: set[subprocess.Popen] = set()
_PROCS_LOCK = threading.Lock()
_CANCEL_EVENT = threading.Event()


def set_cancelled() -> None:
    """Flag global cancellation for all active runner loops."""
    _CANCEL_EVENT.set()


def reset_cancelled() -> None:
    """Reset cancellation state for a new build."""
    _CANCEL_EVENT.clear()


def is_cancelled() -> bool:
    """Check if cancellation has been requested."""
    return _CANCEL_EVENT.is_set()


def kill_active_processes() -> int:
    """Immediately terminate any active Blender/bpy subprocesses and flag cancellation."""
    set_cancelled()
    killed = 0
    with _PROCS_LOCK:
        for proc in list(_ACTIVE_PROCS):
            try:
                if sys.platform == "win32":
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                                   capture_output=True, timeout=2)
                else:
                    proc.kill()
                killed += 1
            except Exception:
                try:
                    proc.kill()
                    killed += 1
                except Exception:
                    pass
        _ACTIVE_PROCS.clear()
    return killed


def register_active_process(proc: subprocess.Popen) -> None:
    """Register an active subprocess so it can be terminated on cancellation."""
    with _PROCS_LOCK:
        _ACTIVE_PROCS.add(proc)


def unregister_active_process(proc: subprocess.Popen) -> None:
    """Unregister an active subprocess after clean termination."""
    with _PROCS_LOCK:
        _ACTIVE_PROCS.discard(proc)


def preamble(*kinds: str) -> str:
    """Source lines that make ``shape_tools`` and the generators importable."""
    return textwrap.dedent(f"""\
        import sys
        sys.path.insert(0, {str(EXP_ROOT)!r})
        from shape_tools import registry
        registry.ensure_importable({", ".join(repr(k) for k in kinds)})
        from shape_tools.runner import emit
        """)


def run_bpy(
    source: str,
    *,
    cwd: str | Path | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    python: str | Path = VENV_PYTHON,
    kinds: tuple[str, ...] = (),
    artifact_dir: str | Path | None = None,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Execute ``source`` in a fresh interpreter that has ``bpy`` available.

    Args:
        source: Python source. It is prefixed with :func:`preamble` so
            ``shape_tools``, the requested generators, and ``emit`` are ready.
        cwd: Working directory for the child. Passed explicitly rather than
            inherited, because the parent's CWD is shared mutable state.
        timeout: Seconds before the child is killed. ``city`` needs > 60.
        python: Interpreter to use; defaults to the repo ``.venv``, which is
            where ``bpy`` is installed.
        kinds: Generator keys to put on the child's ``sys.path``.
        artifact_dir: Directory scanned for produced files afterwards.

    Returns:
        ``{ok, returncode, data, stdout, stderr, artifacts, error}`` where
        ``data`` is whatever the child last passed to :func:`emit`, and
        ``artifacts`` lists files that appeared in ``artifact_dir``.
    """
    if is_cancelled():
        return {
            "ok": False,
            "returncode": -1,
            "data": None,
            "stdout": "",
            "stderr": "Build was stopped by user",
            "artifacts": [],
            "error": "Build was stopped by user",
        }

    python = Path(python)
    if not python.exists():
        return {
            "ok": False,
            "returncode": -1,
            "data": None,
            "stdout": "",
            "stderr": "",
            "artifacts": [],
            "error": (
                f"Interpreter not found: {python}. bpy lives in the repo .venv; "
                f"create it or pass python=."
            ),
        }

    cwd = Path(cwd) if cwd else EXP_ROOT
    cwd.mkdir(parents=True, exist_ok=True)

    child_env = dict(os.environ)
    child_env["PYTHONDONTWRITEBYTECODE"] = "1"
    child_env["PYTHONUNBUFFERED"] = "1"
    child_env["PYTHONIOENCODING"] = "utf-8"
    child_env["PYTHONUTF8"] = "1"
    existing = child_env.get("PYTHONPATH", "")
    pp_parts = [str(EXP_ROOT), str(cwd)]
    if existing:
        pp_parts.append(existing)
    child_env["PYTHONPATH"] = os.pathsep.join(pp_parts)
    if "O5_TEMP_DIR" not in child_env:
        try:
            from tools.scratch import temp_base
            child_env["O5_TEMP_DIR"] = str(temp_base())     # children write scratch to app data only
        except Exception:
            pass
    if env:
        child_env.update(env)

    before: set[Path] = set()
    if artifact_dir:
        artifact_dir = Path(artifact_dir)
        artifact_dir.mkdir(parents=True, exist_ok=True)
        before = set(artifact_dir.rglob("*"))

    script = preamble(*kinds) + "\n" + textwrap.dedent(source)

    proc = None
    try:
        proc = subprocess.Popen(
            [str(python), "-B", "-c", script],
            stdin=subprocess.DEVNULL,
            cwd=str(cwd),
            env=child_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        with _PROCS_LOCK:
            _ACTIVE_PROCS.add(proc)

        # Responsive polling loop: check cancellation every 200ms
        deadline = time.time() + timeout
        poll_interval = 0.2
        stdout, stderr = "", ""
        while True:
            if is_cancelled():
                try:
                    if sys.platform == "win32":
                        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                                       capture_output=True, timeout=1)
                    proc.kill()
                except Exception:
                    pass
                return {
                    "ok": False,
                    "returncode": -1,
                    "data": None,
                    "stdout": "",
                    "stderr": "Build was stopped by user",
                    "artifacts": [],
                    "error": "Build was stopped by user",
                }

            try:
                stdout, stderr = proc.communicate(timeout=poll_interval)
                break
            except subprocess.TimeoutExpired:
                if time.time() > deadline:
                    try:
                        proc.kill()
                        stdout, stderr = proc.communicate(timeout=2)
                    except Exception:
                        stdout, stderr = "", ""
                    return {
                        "ok": False,
                        "returncode": -9,
                        "data": None,
                        "stdout": stdout,
                        "stderr": "Execution timed out",
                        "artifacts": [],
                        "error": f"Execution timed out after {timeout}s",
                    }

        code = proc.returncode
        timed_out = False
    except Exception as exc:
        if proc:
            try:
                proc.kill()
            except Exception:
                pass
        return {
            "ok": False,
            "returncode": -1,
            "data": None,
            "stdout": "",
            "stderr": str(exc),
            "artifacts": [],
            "error": f"Execution error: {exc}",
        }
    finally:
        if proc:
            with _PROCS_LOCK:
                _ACTIVE_PROCS.discard(proc)

    data, stdout = _parse_emitted(stdout)

    artifacts: list[str] = []
    if artifact_dir:
        artifacts = sorted(
            str(p) for p in set(artifact_dir.rglob("*")) - before if p.is_file()
        )

    error = ""
    if timed_out:
        error = f"Timed out after {timeout:.0f}s and was killed."
    elif code != 0:
        tail = clean_log(stderr, limit=1500) or clean_log(stdout, limit=1500)
        error = f"Exited with code {code}.\n{tail}".strip()

    return {
        "ok": code == 0 and not timed_out,
        "returncode": code,
        "data": data,
        "stdout": stdout,
        "stderr": stderr,
        "artifacts": artifacts,
        "error": error,
    }


__all__ = ["run_bpy", "emit", "preamble", "clean_log", "DEFAULT_TIMEOUT"]
