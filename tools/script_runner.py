"""Run a Python script that lives inside the experiment, and keep a record of it.

Replaces inline ``run_python(code)``: code must be written to a file first, so
every run is reproducible and the path policy can check where it lives.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .fs_policy import FsPolicy, PolicyError
from .tool_scope import tool_scope

LEDGER_NAME = "script_runs.jsonl"


def resolve_runtime_module_path(path: Path) -> Path:
    """Return ``path`` (.py) when present, falling back to sibling ``.pyc`` in compiled builds."""
    return path if path.is_file() else path.with_suffix(".pyc")


GUARD = resolve_runtime_module_path(Path(__file__).with_name("script_guard.py"))
_ENV_DROP = ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "COOKIE")
_ACTIVE_LOCK = threading.Lock()
_ACTIVE_SCRIPTS: set[subprocess.Popen] = set()
_CANCELLED_SCRIPTS: set[int] = set()


def _emit_step_progress(tool_name: str, detail: str, call_id: str | None = None) -> None:
    """Best-effort live progress heartbeat to the active reporter."""
    reporter = tool_scope.active_reporter
    if reporter is None or not hasattr(reporter, "step_progress"):
        return
    try:
        reporter.step_progress(
            call_id=call_id if call_id is not None else tool_scope.active_call_id,
            name=tool_name,
            detail=detail[:160],
        )
    except Exception:
        pass


def communicate_with_progress(
    proc: subprocess.Popen,
    timeout_s: float,
    *,
    tool_name: str,
    label: str = "",
    cancel_check: Callable[[], bool] | None = None,
) -> tuple[str, str]:
    """Drain stdout/stderr while emitting throttled live status heartbeats to the UI.

    Raises ``subprocess.TimeoutExpired`` when ``timeout_s`` elapses before exit, matching
    ``subprocess.Popen.communicate(timeout=...)`` semantics for callers.
    """
    stdout_chunks: list[str] = []
    stderr_chunks: list[str] = []
    state_lock = threading.Lock()
    state = {"last_line": ""}

    def _read_stream(pipe, sink: list[str], track_lines: bool) -> None:
        if pipe is None:
            return
        try:
            for line in iter(pipe.readline, ""):
                sink.append(line)
                if track_lines:
                    clean = " ".join(line.strip().split())
                    if clean:
                        with state_lock:
                            state["last_line"] = clean[:140]
        except Exception:
            pass
        finally:
            try:
                pipe.close()
            except Exception:
                pass

    t_out = threading.Thread(target=_read_stream, args=(proc.stdout, stdout_chunks, True), daemon=True)
    t_err = threading.Thread(target=_read_stream, args=(proc.stderr, stderr_chunks, False), daemon=True)
    t_out.start()
    t_err.start()

    started = time.monotonic()
    last_emit_at = started - 0.5
    last_emitted_line = ""
    short_label = label or tool_name
    call_id = tool_scope.active_call_id

    while proc.poll() is None:
        now = time.monotonic()
        elapsed = now - started
        if cancel_check and cancel_check():
            proc.kill()
            break
        if elapsed >= timeout_s:
            raise subprocess.TimeoutExpired(proc.args, timeout_s)

        with state_lock:
            latest = state["last_line"]

        if latest and latest != last_emitted_line and (now - last_emit_at) >= 0.8:
            last_emitted_line = latest
            last_emit_at = now
            _emit_step_progress(tool_name, f"{short_label}: {latest}", call_id=call_id)
        elif (now - last_emit_at) >= 3.0:
            last_emit_at = now
            tail = f" — {latest}" if latest else ""
            _emit_step_progress(tool_name, f"Running {short_label} ({int(elapsed)}s){tail}", call_id=call_id)

        try:
            proc.wait(timeout=min(0.4, max(0.05, timeout_s - elapsed)))
        except subprocess.TimeoutExpired:
            pass

    t_out.join(timeout=2.0)
    t_err.join(timeout=2.0)
    return "".join(stdout_chunks), "".join(stderr_chunks)


def kill_active_scripts() -> int:
    """Terminate any running script subprocesses spawned by ``run_script``."""
    with _ACTIVE_LOCK:
        procs = list(_ACTIVE_SCRIPTS)
        for p in procs:
            _CANCELLED_SCRIPTS.add(p.pid)
    killed = 0
    for proc in procs:
        try:
            if proc.poll() is None:
                proc.kill()
                killed += 1
        except OSError:
            pass
    return killed


def _clean_env(policy: FsPolicy) -> dict[str, str]:
    import os
    env = {k: v for k, v in os.environ.items() if not any(w in k.upper() for w in _ENV_DROP)}
    if not sys.platform.startswith("linux") and env.get("MUJOCO_GL", "").strip().lower() == "egl":
        env.pop("MUJOCO_GL", None)
    policy.temp_dir.mkdir(parents=True, exist_ok=True)
    env.update({
        "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "MPLBACKEND": "Agg",
        "PYTHONDONTWRITEBYTECODE": "1",
        "TMPDIR": str(policy.temp_dir), "TEMP": str(policy.temp_dir), "TMP": str(policy.temp_dir),
        "MPLCONFIGDIR": str(policy.temp_dir / "mpl"), "XDG_CACHE_HOME": str(policy.temp_dir / "cache"),
        "O5_EXPERIMENT_DIR": str(policy.experiment_dir),
        "O5_TEMP_DIR": str(policy.temp_dir),
        "O5_WRITE_ROOTS": os.pathsep.join(str(r) for r in policy.write_roots),
        "O5_DENY_ROOTS": str(policy.experiment_dir / "world"),
    })
    try:
        import imageio_ffmpeg
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        if ffmpeg_exe:
            env["IMAGEIO_FFMPEG_EXE"] = ffmpeg_exe
            env["O5_FFMPEG_EXE"] = ffmpeg_exe
    except Exception:
        pass
    # scripts import kernel, kits, shape_tools and the libraries wherever the app was started from
    import libs_path
    root = str(Path(__file__).resolve().parent.parent)
    env["PYTHONPATH"] = os.pathsep.join(dict.fromkeys([root, *libs_path.lib_paths(), *[x for x in env.get("PYTHONPATH", "").split(os.pathsep) if x]]))
    return env


_SHELLS = {"sh", "bash", "zsh", "dash", "fish", "ksh", "csh", "tcsh", "cmd", "cmd.exe", "powershell", "powershell.exe", "pwsh"}
_PY_NAMES = {"python", "python3", "py"}


def guard_command(policy: FsPolicy, command: list[str]) -> tuple[list[str], dict[str, str]]:
    """Make a worker's argv safe to run inside an experiment. Returns (argv, extra_env); raises ValueError with advice.

    * shells are refused (they would run anything unchecked);
    * ``python <script.py>`` is run through the write guard (processes such as ffmpeg may still be started);
    * ``python -c`` and other inline forms are refused: write the script to a file first;
    * every other program runs as given (git, ffmpeg, blender, pytest ...).
    """
    program = Path(command[0]).name.lower()
    if program in _SHELLS:
        raise ValueError("shells are not available. Run the program directly with run_command, or write a Python script and run it.")
    is_python = program in _PY_NAMES or program.startswith("python3.") or Path(command[0]).resolve() == Path(sys.executable).resolve()
    if not is_python:
        return command, {}
    rest = command[1:]
    if rest and rest[0] == "-m" and len(rest) > 1 and rest[1] in ("pytest", "unittest"):
        return command, {}
    if not rest or rest[0].startswith("-"):
        raise ValueError("inline Python (-c, -m, stdin) is not available. Write the code to a .py file in the experiment with write_file, then run it with run_command(['python', 'file.py']).")
    script = policy.resolve_write(rest[0])        # PolicyError (a PermissionError) if outside the experiment
    if script.suffix != ".py" or not script.is_file():
        raise ValueError(f"'{rest[0]}' is not an existing .py file inside the experiment.")
    keep = ("O5_WRITE_ROOTS", "O5_DENY_ROOTS", "O5_TEMP_DIR", "TMPDIR", "TEMP", "TMP",
            "MPLBACKEND", "MPLCONFIGDIR", "PYTHONIOENCODING", "PYTHONUTF8",
            "IMAGEIO_FFMPEG_EXE", "O5_FFMPEG_EXE", "PYTHONPATH")
    env = {k: v for k, v in _clean_env(policy).items() if k in keep}
    env["O5_ALLOW_SPAWN"] = "1"
    return [sys.executable, str(GUARD), str(script), *rest[1:]], env


def _clip(text: str, limit: int = 12_000) -> str:
    return text if len(text) <= limit else text[: limit // 2] + "\n…[clipped]…\n" + text[-limit // 2:]


def run_script(policy: FsPolicy | None, path: str, args: list[str] | None = None, timeout_s: int = 120) -> str:
    if policy is None:
        return "Error: no active experiment. Start or open an experiment before running scripts."
    try:
        script = policy.resolve_write(path)  # must be inside the experiment or its app-data
    except PolicyError as exc:
        return f"Error: {exc}"
    if script.suffix != ".py" or not script.is_file():
        return f"Error: '{path}' is not an existing .py file inside the experiment. Write the script first with write_file."
    timeout_s = max(1, min(int(timeout_s), 1800))
    in_temp = policy.temp_dir in script.parents
    cwd = policy.temp_dir if in_temp else policy.experiment_dir
    cwd.mkdir(parents=True, exist_ok=True)
    started = time.time()
    status, code, out, err = "succeeded", 0, "", ""
    proc: subprocess.Popen | None = None
    try:
        proc = subprocess.Popen(
            [sys.executable, str(GUARD), str(script), *[str(a) for a in (args or [])]],
            cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            stdin=subprocess.DEVNULL, env=_clean_env(policy),
        )
        with _ACTIVE_LOCK:
            _ACTIVE_SCRIPTS.add(proc)
        _emit_step_progress("run_script", f"Running {script.name}...")
        out, err = communicate_with_progress(
            proc,
            timeout_s,
            tool_name="run_script",
            label=script.name,
        )
        code = proc.returncode
        with _ACTIVE_LOCK:
            was_cancelled = proc.pid in _CANCELLED_SCRIPTS
            _CANCELLED_SCRIPTS.discard(proc.pid)
        if was_cancelled:
            status = "cancelled"
            if not err.strip():
                err = "Cancelled by user."
        else:
            status = "succeeded" if code == 0 else "failed"
    except subprocess.TimeoutExpired:
        if proc is not None:
            proc.kill()
            out, err = proc.communicate()
        status, code = "timed_out", -1
        err = f"Timed out after {timeout_s}s."
    finally:
        if proc is not None:
            with _ACTIVE_LOCK:
                _ACTIVE_SCRIPTS.discard(proc)
                _CANCELLED_SCRIPTS.discard(proc.pid)
    record = {
        "script": str(script.relative_to(policy.experiment_dir)) if not in_temp else f"temp/{script.relative_to(policy.temp_dir)}",
        "sha256": hashlib.sha256(script.read_bytes()).hexdigest(),
        "args": [str(a) for a in (args or [])],
        "status": status, "exit_code": code,
        "started_at": datetime.fromtimestamp(started, timezone.utc).isoformat(),
        "duration_s": round(time.time() - started, 3),
    }
    try:
        with (policy.experiment_dir / LEDGER_NAME).open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(record, sort_keys=True) + "\n")
    except OSError:
        pass
    parts = [f"[{status}, exit {code}, {record['duration_s']}s]"]
    if out.strip():
        parts.append(_clip(out.strip()))
    if err.strip():
        parts.append("Stderr:\n" + _clip(err.strip()))
    return "\n".join(parts)
