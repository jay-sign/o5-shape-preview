"""Run, supervise, search, and cancel commands inside one project.

Design goals, in order: results an agent can act on without wasting context,
no way to lose output, no way to hang the agent, and no surprises.

* Argument vectors (``run_command``) are the reliable default; shell scripts
  have their own tools (``run_shell``) so the choice is explicit, never a flag.
* Output is read in chunks, stored in a bounded in-memory window and in a full
  on-disk NDJSON log, and returned as cleaned, head-and-tail clipped text.
* Long jobs hand back a ``job_id`` instead of blocking; ``wait_command`` is the
  long-poll that replaces polling loops. Interactive jobs accept stdin.
* Children get a scrubbed environment (no API keys) and unbuffered, colour-free,
  non-interactive defaults, so streaming works and nothing waits for a prompt.
* Search and listing stream from ripgrep (with a pure-Python fallback), stop
  early, return project-relative paths, context lines and useful errors.

Workspace containment applies to working directories and engine-created files.
It is not an OS security sandbox: use a container or OS sandbox for untrusted
commands.
"""
from __future__ import annotations

import atexit
import codecs
import fnmatch
import functools
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from shutil import which
from typing import Any, Literal
from uuid import uuid4

from ai import ToolCollection
from .tool_scope import tool_scope


# --------------------------------------------------------------------------------------------------------------------------------------------------
# configuration and small helpers
# --------------------------------------------------------------------------------------------------------------------------------------------------
@dataclass
class ShellConfig:
    """Limits and defaults. Large caps protect the host; the tools return far smaller views by default."""

    default_timeout_s: int = 120            # kill the command after this long (per call can be raised up to max_timeout_s)
    max_timeout_s: int = 3600
    default_wait_s: float = 60.0            # how long run_command / wait_command block before handing back a job_id
    max_wait_s: float = 600.0
    grace_s: float = 3.0                    # SIGTERM -> SIGKILL grace on timeout and cancel
    drain_s: float = 1.5                    # after the process exits, how long to keep reading pipes a background child might hold open
    max_memory_bytes: int = 4_000_000       # per job, recent output kept in memory
    max_log_bytes: int = 64_000_000         # per job, full on-disk log; later output is dropped from the log with a marker
    max_chunk_bytes: int = 65_536
    default_max_chars: int = 12_000         # per stream, in one tool result
    max_chars_limit: int = 100_000
    max_running_jobs: int = 8
    keep_finished_jobs: int = 100
    jobs_dir_name: str = ".command-jobs"
    env_mode: Literal["scrub", "inherit"] = "scrub"   # scrub removes variables whose names look like secrets
    env_allow: tuple[str, ...] = ()                   # names that are never scrubbed, e.g. ("HF_HOME",)
    env_defaults: dict[str, str] = field(default_factory=lambda: {
        "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", "NO_COLOR": "1", "TERM": "dumb", "PAGER": "cat",
        "GIT_PAGER": "cat", "GIT_TERMINAL_PROMPT": "0", "DEBIAN_FRONTEND": "noninteractive", "CLICOLOR": "0"})


_SECRET = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|PRIVATE|AUTH|COOKIE|SESSION)", re.I)
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]")
_IGNORED_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache"}
_TERMINAL = ("succeeded", "failed", "timed_out", "cancelled")


def clean_text(text: str, strip_ansi: bool = True) -> str:
    """Remove colour codes and collapse carriage-return progress bars to their final state."""
    if strip_ansi:
        text = _ANSI.sub("", text)
    text = text.replace("\r\n", "\n")
    if "\r" in text:
        text = "\n".join(line.rsplit("\r", 1)[-1] if "\r" in line else line for line in text.split("\n"))
    return text


class _Clip:
    """Keeps the first part and the most recent part of a stream, counting what was left out. Failures show at the end, so the tail gets more."""

    def __init__(self, max_chars: int):
        self.head_cap = max(0, int(max_chars * 0.3)); self.tail_cap = max(1, max_chars - self.head_cap)
        self.head, self.tail, self.omitted = "", "", 0

    def add(self, text: str) -> None:
        if len(self.head) < self.head_cap:
            take = self.head_cap - len(self.head); self.head += text[:take]; text = text[take:]
        if text:
            self.tail += text
            if len(self.tail) > self.tail_cap:
                cut = len(self.tail) - self.tail_cap; self.omitted += cut; self.tail = self.tail[cut:]

    def text(self, strip_ansi: bool, log_hint: str = "") -> str:
        body = self.head + (f"\n[... {self.omitted:,} characters omitted{log_hint} ...]\n" if self.omitted else "") + self.tail
        return clean_text(body, strip_ansi)


def _display(command: list[str] | str, shell: bool) -> str:
    if shell:
        return str(command)
    return subprocess.list2cmdline(command) if os.name == "nt" else shlex.join(command)


# --------------------------------------------------------------------------------------------------------------------------------------------------
# jobs and the engine
# --------------------------------------------------------------------------------------------------------------------------------------------------
@dataclass
class CommandJob:
    """Internal record for one supervised command."""
    id: str
    command: str
    process: subprocess.Popen
    cwd: Path
    project_root: Path
    started_at: float
    started_wall: float
    timeout_s: int
    log_path: Path
    interactive: bool = False
    state: Literal["running", "succeeded", "failed", "timed_out", "cancelled"] = "running"
    exit_code: int | None = None
    signal_name: str | None = None
    finished_at: float | None = None
    timed_out: bool = False
    cancelled: bool = False
    output_complete: bool = True
    stdout_bytes: int = 0
    stderr_bytes: int = 0
    cursor: int = 0
    mem_bytes: int = 0
    log_bytes: int = 0
    log_truncated: bool = False
    events: deque = field(default_factory=deque)
    readers: list = field(default_factory=list)
    log: Any = None
    cond: threading.Condition = field(default_factory=lambda: threading.Condition(threading.RLock()), repr=False)
    stdin_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)


class ShellEngine:
    """Run and supervise commands with project-scoped working directories."""

    def __init__(self, config: ShellConfig | None = None):
        self.config = config or ShellConfig()
        self._jobs: dict[str, CommandJob] = {}
        self._lock = threading.RLock()
        atexit.register(self.shutdown)

    # ---- scope -----------------------------------------------------------------------------------------------------------------------------
    @property
    def project_root(self) -> Path:
        return tool_scope.root

    def _resolve(self, path: str | Path | None, *, want: str = "dir") -> Path:
        resolved = tool_scope.resolve("." if path in (None, "", ".") else path, write=True)   # commands run inside the experiment
        if want == "dir" and not resolved.is_dir():
            raise ValueError(f"not an existing directory: {path}")
        if want == "any" and not resolved.exists():
            raise ValueError(f"path does not exist: {path}")
        return resolved

    def _rel(self, p: Path) -> str:
        try:
            return str(Path(p).resolve().relative_to(self.project_root)) or "."
        except ValueError:
            return str(p)

    def _jobs_dir(self) -> Path:
        path = tool_scope.jobs_dir or (self.project_root / self.config.jobs_dir_name)
        path.mkdir(parents=True, exist_ok=True)
        ignore = path / ".gitignore"
        if not ignore.exists():
            try:
                ignore.write_text("*\n", encoding="utf-8")        # job logs never get committed
            except OSError:
                pass
        return path

    # ---- environment -----------------------------------------------------------------------------------------------------------------------
    def _environment(self, extra: dict[str, str] | None) -> dict[str, str]:
        cfg = self.config
        if cfg.env_mode == "inherit":
            env = dict(os.environ)
        else:
            env = {k: v for k, v in os.environ.items() if k in cfg.env_allow or not _SECRET.search(k)}
        env.update(cfg.env_defaults)
        root_str = str(self.project_root)
        existing_pp = env.get("PYTHONPATH", "")
        if root_str not in existing_pp:
            env["PYTHONPATH"] = f"{root_str}{os.pathsep}{existing_pp}" if existing_pp else root_str
        # Ensure active virtual environment directory is prepended to PATH
        py_dir = str(Path(sys.executable).parent)
        curr_path = env.get("PATH", "")
        if py_dir not in curr_path:
            env["PATH"] = f"{py_dir}{os.pathsep}{curr_path}" if curr_path else py_dir
        if extra:
            env.update(extra)                                      # explicit values from the caller always win, secrets included
        return env

    # ---- output plumbing -------------------------------------------------------------------------------------------------------------------
    def _append(self, job: CommandJob, stream: str, text: str) -> None:
        if not text:
            return
        n = len(text.encode("utf-8", errors="replace"))
        with job.cond:
            job.cursor += 1
            event = {"cursor": job.cursor, "time": round(time.time(), 3), "stream": stream, "text": text, "bytes": n}
            job.events.append(event); job.mem_bytes += n
            while job.mem_bytes > self.config.max_memory_bytes and len(job.events) > 1:
                job.mem_bytes -= job.events.popleft()["bytes"]
            if stream == "stdout":
                job.stdout_bytes += n
            elif stream == "stderr":
                job.stderr_bytes += n
            if job.log is not None and not job.log_truncated:
                line = json.dumps({k: event[k] for k in ("cursor", "time", "stream", "text")}, ensure_ascii=False) + "\n"
                if job.log_bytes + len(line) > self.config.max_log_bytes:
                    job.log_truncated = True
                    job.log.write(json.dumps({"cursor": job.cursor, "stream": "system", "text": "[log size limit reached; later output is not stored on disk]\n"}) + "\n")
                else:
                    job.log_bytes += len(line); job.log.write(line)
                job.log.flush()
            job.cond.notify_all()

    def _read_stream(self, job: CommandJob, stream: str, pipe: Any) -> None:
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace"); fd = pipe.fileno()
        try:
            while True:
                chunk = os.read(fd, self.config.max_chunk_bytes)
                if not chunk:
                    break
                self._append(job, stream, decoder.decode(chunk))
            self._append(job, stream, decoder.decode(b"", final=True))
        except (OSError, ValueError):
            pass
        finally:
            try:
                pipe.close()
            except OSError:
                pass

    # ---- process control -------------------------------------------------------------------------------------------------------------------
    def _terminate_tree(self, job: CommandJob, *, force: bool) -> None:
        if job.process.poll() is not None:
            return
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(job.process.pid), "/T", "/F"], capture_output=True, text=True, check=False)
            if job.process.poll() is None:
                try:
                    job.process.kill()
                except OSError:
                    pass
            return
        try:
            os.killpg(job.process.pid, signal.SIGKILL if force else signal.SIGTERM)    # start_new_session makes pgid == pid
        except (ProcessLookupError, PermissionError):
            pass

    def _stop(self, job: CommandJob, grace_s: float) -> None:
        self._terminate_tree(job, force=False)
        try:
            job.process.wait(timeout=max(0.1, grace_s))
        except subprocess.TimeoutExpired:
            self._append(job, "system", "[grace period elapsed; forcing process-tree termination]\n")
            self._terminate_tree(job, force=True)

    def _watch_timeout(self, job: CommandJob) -> None:
        try:
            job.process.wait(timeout=job.timeout_s)
        except subprocess.TimeoutExpired:
            with job.cond:
                if job.process.poll() is not None:
                    return
                job.timed_out = True
            self._append(job, "system", f"[timeout after {job.timeout_s}s; stopping process tree]\n")
            self._stop(job, self.config.grace_s)

    def _finish(self, job: CommandJob) -> None:
        code = job.process.wait()
        deadline = time.monotonic() + self.config.drain_s
        for reader in job.readers:                                  # let the pipes drain so no output is lost
            reader.join(timeout=max(0.0, deadline - time.monotonic()))
        complete = not any(reader.is_alive() for reader in job.readers)
        with job.cond:
            job.exit_code = code
            if os.name != "nt" and code < 0:
                try:
                    job.signal_name = signal.Signals(-code).name
                except ValueError:
                    job.signal_name = f"signal {-code}"
            job.output_complete = complete
            if job.timed_out and code != 0:
                state = "timed_out"
            elif job.cancelled and code != 0:
                state = "cancelled"
            else:
                state = "succeeded" if code == 0 else "failed"
        note = f"[process finished: state={state}, exit_code={code}" + (f", {job.signal_name}" if job.signal_name else "") + "]\n"
        if not complete:
            note += "[a background child still holds the output pipes; later output from it is not captured]\n"
        self._append(job, "system", note)
        with job.cond:
            job.state = state; job.finished_at = time.monotonic()
            if job.log is not None:
                try:
                    job.log.close()
                except OSError:
                    pass
                job.log = None
            job.cond.notify_all()
        self._evict()

    def _evict(self) -> None:
        with self._lock:
            done = [j for j in self._jobs.values() if j.state in _TERMINAL]
            for job in sorted(done, key=lambda j: j.finished_at or 0)[: max(0, len(done) - self.config.keep_finished_jobs)]:
                self._jobs.pop(job.id, None)

    def shutdown(self) -> None:
        """Stop every running job. Registered with atexit so children never outlive the host."""
        with self._lock:
            jobs = list(self._jobs.values())
        for job in jobs:
            if job.process.poll() is None:
                self._terminate_tree(job, force=True)

    # ---- starting --------------------------------------------------------------------------------------------------------------------------
    @staticmethod
    def _shell_argv(script: str) -> tuple[list[str] | str, bool]:
        """POSIX: bash with pipefail when present (a failing stage in a pipe is not hidden), else sh. Windows: the default shell."""
        if os.name == "nt":
            return script, True
        bash = which("bash")
        return ([bash, "-o", "pipefail", "-c", script], False) if bash else (["/bin/sh", "-c", script], False)

    def start(self, command: list[str] | str, *, shell: bool = False, cwd: str | Path | None = None, timeout_s: int | None = None,
              env: dict[str, str] | None = None, stdin: str | None = None, interactive: bool = False) -> dict[str, Any]:
        cfg = self.config
        if shell:
            if not isinstance(command, str) or not command.strip():
                raise ValueError("a shell script must be a non-empty string")
            args, use_shell = self._shell_argv(command)
        else:
            if not isinstance(command, list) or not command or not all(isinstance(p, str) and p for p in command):
                raise ValueError("command must be a non-empty list of non-empty strings, e.g. [\"python\", \"run.py\", \"--steps\", \"100\"]; there is no shell, so for pipes or redirects write a small Python script")
            args, use_shell = command, False
        workdir = self._resolve(cwd)
        timeout = cfg.default_timeout_s if timeout_s is None else int(timeout_s)
        if not 1 <= timeout <= cfg.max_timeout_s:
            raise ValueError(f"timeout_s must be between 1 and {cfg.max_timeout_s}")
        if env is not None:
            if isinstance(env, str):
                s = env.strip()
                if not s or s in ("{}", "null", "None"):
                    env = None
                else:
                    try:
                        parsed = json.loads(s)
                        env = parsed if isinstance(parsed, dict) else None
                    except Exception:
                        env = None
            elif isinstance(env, dict):
                env = {str(k): str(v) for k, v in env.items()}
            else:
                env = None
        if isinstance(stdin, str) and not stdin:
            stdin = None
        with self._lock:
            running = sum(1 for j in self._jobs.values() if j.state == "running")
        if running >= cfg.max_running_jobs:
            return {"success": False, "error_type": "too_many_jobs", "error": f"{running} jobs are already running (limit {cfg.max_running_jobs}); wait for or cancel one", "running": self.list_jobs("running")["jobs"]}

        kwargs: dict[str, Any] = dict(cwd=str(workdir), shell=use_shell, stdin=subprocess.PIPE if (stdin is not None or interactive) else subprocess.DEVNULL,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0, env=self._environment(env))
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kwargs["start_new_session"] = True
        try:
            process = subprocess.Popen(args, **kwargs)
        except (OSError, ValueError) as exc:
            hint = " (is the program installed and on PATH?)" if isinstance(exc, FileNotFoundError) else ""
            return {"success": False, "error_type": "spawn_failed", "error": f"{exc}{hint}", "command": _display(command, shell)}

        job_id = f"cmd_{uuid4().hex[:10]}"; log_path = self._jobs_dir() / f"{job_id}.ndjson"
        job = CommandJob(job_id, _display(command, shell), process, workdir, self.project_root, time.monotonic(), time.time(), timeout, log_path, interactive)
        job.log = log_path.open("a", encoding="utf-8", newline="\n")
        with self._lock:
            self._jobs[job_id] = job
        self._append(job, "system", f"[process started: pid={process.pid}]\n")
        for stream, pipe in (("stdout", process.stdout), ("stderr", process.stderr)):          # readers first, so a large stdin can never deadlock
            t = threading.Thread(target=self._read_stream, args=(job, stream, pipe), daemon=True); t.start(); job.readers.append(t)
        if stdin is not None:
            threading.Thread(target=self._write_initial_stdin, args=(job, stdin, not interactive), daemon=True).start()
        threading.Thread(target=self._finish, args=(job,), daemon=True).start()
        threading.Thread(target=self._watch_timeout, args=(job,), daemon=True).start()
        return {"success": True, **self.status(job_id)}

    def _write_initial_stdin(self, job: CommandJob, text: str, close: bool) -> None:
        try:
            with job.stdin_lock:
                job.process.stdin.write(text.encode("utf-8", errors="replace"))
                if close:
                    job.process.stdin.close()
        except (BrokenPipeError, OSError, ValueError):
            pass

    def write_input(self, job_id: str, text: str, close: bool = False) -> dict[str, Any]:
        job = self._job(job_id)
        if job.state != "running":
            return {"success": False, "error_type": "not_running", "error": f"job is {job.state}", **self.status(job_id)}
        if not job.interactive or job.process.stdin is None or job.process.stdin.closed:
            return {"success": False, "error_type": "not_interactive", "error": "this job has no open stdin; start it with interactive=True"}
        try:
            with job.stdin_lock:
                if text:
                    job.process.stdin.write(text.encode("utf-8", errors="replace"))
                if close:
                    job.process.stdin.close()
        except (BrokenPipeError, OSError, ValueError) as exc:
            return {"success": False, "error_type": "stdin_closed", "error": str(exc)}
        return {"success": True, "job_id": job_id, "wrote_chars": len(text), "stdin_closed": bool(close)}

    # ---- observing -------------------------------------------------------------------------------------------------------------------------
    def _job(self, job_id: str) -> CommandJob:
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            raise ValueError(f"Unknown command job: {job_id} (finished jobs are forgotten after {self.config.keep_finished_jobs} newer ones; check list_commands)")
        try:
            job.cwd.relative_to(self.project_root)
        except ValueError:
            if tool_scope.temp_dir:
                try:
                    job.cwd.relative_to(tool_scope.temp_dir)
                except ValueError as exc:
                    raise ValueError(f"Unknown command job: {job_id}") from exc
            else:
                raise ValueError(f"Unknown command job: {job_id}")
        return job

    def status(self, job_id: str) -> dict[str, Any]:
        job = self._job(job_id)
        with job.cond:
            end = job.finished_at or time.monotonic(); dur = round(end - job.started_at, 2)
            out = {"job_id": job.id, "state": job.state, "command": job.command, "cwd": self._rel(job.cwd), "pid": job.process.pid, "exit_code": job.exit_code,
                   "duration_s": dur, "timeout_s": job.timeout_s, "stdout_bytes": job.stdout_bytes, "stderr_bytes": job.stderr_bytes,
                   "log_path": self._rel(job.log_path), "next_cursor": job.cursor, "output_complete": job.output_complete, "interactive": job.interactive}
            if job.signal_name:
                out["signal"] = job.signal_name
            if job.log_truncated:
                out["log_truncated"] = True
            out["summary"] = (f"running for {dur}s" if job.state == "running" else
                              f"{job.state.replace('_', ' ')}: exit {job.exit_code}{' (' + job.signal_name + ')' if job.signal_name else ''} after {dur}s")
            return out

    def _events_after(self, job: CommandJob, cursor: int):
        """Yield events with cursor > cursor, from memory when still held, otherwise from the on-disk log, so a slow reader never loses output."""
        with job.cond:
            earliest = job.events[0]["cursor"] if job.events else job.cursor + 1
            if cursor + 1 >= earliest:
                snapshot = [e for e in job.events if e["cursor"] > cursor]
                yield from snapshot
                return
            upto = earliest - 1; log = job.log_path
        try:
            with log.open("r", encoding="utf-8") as fh:
                for line in fh:
                    try:
                        e = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if cursor < e["cursor"] <= upto:
                        yield e
        except OSError:
            pass
        with job.cond:
            yield from [e for e in job.events if e["cursor"] > upto]

    def output(self, job_id: str, cursor: int = 0, max_chars: int | None = None, strip_ansi: bool = True) -> dict[str, Any]:
        cfg = self.config; max_chars = cfg.default_max_chars if max_chars is None else int(max_chars)
        if cursor < 0 or not 200 <= max_chars <= cfg.max_chars_limit:
            raise ValueError(f"cursor must be >= 0 and max_chars between 200 and {cfg.max_chars_limit}")
        job = self._job(job_id); clips = {"stdout": _Clip(max_chars), "stderr": _Clip(max_chars)}; notes: list[str] = []; last = cursor
        for e in self._events_after(job, cursor):
            last = e["cursor"]
            if e["stream"] in clips:
                clips[e["stream"]].add(e["text"])
            elif e["stream"] == "system" and not e["text"].startswith("[process started"):
                notes.append(e["text"].strip())
        hint = f"; full output in {self._rel(job.log_path)}"
        out = {"job_id": job.id, "state": job.state, "stdout": clips["stdout"].text(strip_ansi, hint), "stderr": clips["stderr"].text(strip_ansi, hint),
               "next_cursor": last, "truncated": bool(clips["stdout"].omitted or clips["stderr"].omitted)}
        if notes:
            out["notes"] = notes
        if job.log_truncated and cursor + 1 < (job.events[0]["cursor"] if job.events else 1):
            out["lost_output"] = True
        return out

    def wait(self, job_id: str, wait_s: float | None = None, cursor: int = 0, return_on_output: bool = False, max_chars: int | None = None) -> dict[str, Any]:
        cfg = self.config; wait_s = cfg.default_wait_s if wait_s is None else float(wait_s)
        if not 0 <= wait_s <= cfg.max_wait_s:
            raise ValueError(f"wait_s must be between 0 and {cfg.max_wait_s}")
        job = self._job(job_id); deadline = time.monotonic() + wait_s
        with job.cond:
            while job.state == "running":
                if return_on_output and job.cursor > cursor:
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                job.cond.wait(min(remaining, 1.0))
        res = {"success": job.state == "succeeded", **self.status(job_id), **{k: v for k, v in self.output(job_id, cursor, max_chars).items() if k not in ("job_id", "state")}}
        if job.state == "running":
            res["success"] = None
            res["hint"] = ("still running. Call wait_command again (return_on_output=True to wake on new output), get_command_output with next_cursor to read more, or cancel_command to stop it.")
        return res

    def run(self, command: list[str] | str, *, shell: bool = False, wait_s: float | None = None, max_chars: int | None = None, **kwargs: Any) -> dict[str, Any]:
        started = self.start(command, shell=shell, **kwargs)
        if not started["success"]:
            return started
        return self.wait(started["job_id"], wait_s, 0, False, max_chars)

    def cancel(self, job_id: str, grace_s: float | None = None) -> dict[str, Any]:
        job = self._job(job_id)
        with job.cond:
            if job.process.poll() is not None or job.state != "running":
                return {"success": False, "error_type": "already_finished", **self.status(job_id)}
            job.cancelled = True
        self._append(job, "system", "[cancellation requested]\n")
        self._stop(job, self.config.grace_s if grace_s is None else float(grace_s))
        with job.cond:
            deadline = time.monotonic() + 5
            while job.state == "running" and time.monotonic() < deadline:
                job.cond.wait(0.1)
        return {"success": True, **self.status(job_id)}

    def list_jobs(self, state: str | None = None) -> dict[str, Any]:
        if state and state not in ("running", *_TERMINAL):
            raise ValueError("state must be one of running, succeeded, failed, timed_out, cancelled")
        with self._lock:
            ids = list(self._jobs)
        jobs = []
        for job_id in ids:
            try:
                jobs.append(self.status(job_id))
            except ValueError:
                continue                                   # a job from another bound project stays invisible
        if state:
            jobs = [j for j in jobs if j["state"] == state]
        for j in jobs:
            j.pop("pid", None)
        return {"success": True, "project_root": str(self.project_root), "jobs": jobs, "count": len(jobs)}

    # ---- search ----------------------------------------------------------------------------------------------------------------------------
    def _ripgrep(self) -> str | None:
        local = Path(__file__).with_name("thirdparty") / ("rg.exe" if os.name == "nt" else "rg")
        return str(local) if local.is_file() else (which("rg") or which("rg.exe"))

    def _rg_scope_args(self, root: Path, include_hidden: bool) -> list[str]:
        """Ignore rules for ripgrep: honour .gitignore even outside a git repository, skip dependency and cache folders, never the job logs or .git."""
        args = ["--no-require-git", "--no-ignore-parent", "--glob", f"!{self.config.jobs_dir_name}"]
        try:
            inside = any(part in _IGNORED_DIRS for part in root.relative_to(self.project_root).parts)
        except ValueError:
            inside = False
        if not inside:
            args += [a for d in sorted(_IGNORED_DIRS) for a in ("--glob", f"!{d}")]
        if include_hidden:
            args += ["--hidden", "--glob", "!.git"]
        return args

    def _walk(self, root: Path, include_hidden: bool, globs: list[str] | None, max_depth: int | None):
        """Fallback file walk used when ripgrep is unavailable: skips VCS and dependency folders, hidden files, and applies include/exclude globs."""
        if root.is_file():
            yield root
            return
        inc = [g for g in (globs or []) if not g.startswith("!")]; exc = [g[1:] for g in (globs or []) if g.startswith("!")]
        base_depth = len(root.parts); ignore: list[str] = []
        for gi in {root / ".gitignore", self.project_root / ".gitignore"}:                 # basic .gitignore support: names, globs, trailing-slash folders
            try:
                ignore += [l.strip() for l in gi.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith(("#", "!"))]
            except OSError:
                pass
        def ignored(rel: str, name: str, is_dir: bool) -> bool:
            for pat in ignore:
                p = pat.rstrip("/").lstrip("/")
                if pat.endswith("/") and not is_dir:
                    continue
                if fnmatch.fnmatch(name, p) or fnmatch.fnmatch(rel, p):
                    return True
            return False
        for dirpath, dirnames, filenames in os.walk(root):
            depth = len(Path(dirpath).parts) - base_depth
            here = Path(dirpath).relative_to(root)
            dirnames[:] = sorted(d for d in dirnames if d not in _IGNORED_DIRS and d != self.config.jobs_dir_name and (include_hidden or not d.startswith(".")) and (max_depth is None or depth + 1 < max_depth)
                                 and not ignored(str(here / d).replace(os.sep, "/"), d, True))
            for name in sorted(filenames):
                if not include_hidden and name.startswith("."):
                    continue
                rel = str((Path(dirpath) / name).relative_to(root)).replace(os.sep, "/")
                if ignored(rel, name, False):
                    continue
                if inc and not any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(name, g) for g in inc):
                    continue
                if any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(name, g) for g in exc):
                    continue
                yield Path(dirpath) / name

    def search_files(self, query: str, *, path: str = ".", regex: bool = False, case_sensitive: bool | None = None, whole_word: bool = False, globs: list[str] | None = None,
                     mode: str = "matches", max_results: int = 50, max_per_file: int = 10, context_lines: int = 1, include_hidden: bool = False, timeout_s: int = 30) -> dict[str, Any]:
        if not isinstance(query, str) or not query:
            raise ValueError("query must not be empty")
        if mode not in ("matches", "files"):
            raise ValueError("mode is 'matches' or 'files'")
        if isinstance(case_sensitive, str):
            c_str = case_sensitive.strip().lower()
            case_sensitive = True if c_str in ("true", "1") else (False if c_str in ("false", "0") else None)
        if isinstance(globs, str):
            globs = [globs] if globs.strip() and globs.strip() != "*" else None
        elif isinstance(globs, list):
            globs = [g for g in globs if g != "*"] or None
        try: max_results = int(max_results)
        except (ValueError, TypeError): max_results = 50
        try: max_per_file = int(max_per_file)
        except (ValueError, TypeError): max_per_file = 10
        try: context_lines = int(context_lines)
        except (ValueError, TypeError): context_lines = 1
        try: timeout_s = int(timeout_s)
        except (ValueError, TypeError): timeout_s = 30
        if not 1 <= max_results <= 1000 or not 1 <= max_per_file <= 1000 or not 0 <= context_lines <= 10 or not 1 <= timeout_s <= 120:
            raise ValueError("max_results 1..1000, max_per_file 1..1000, context_lines 0..10, timeout_s 1..120")
        root = self._resolve(path, want="any"); rg = self._ripgrep()
        if regex:
            try:
                re.compile(query)
            except re.error as exc:
                return {"success": False, "error_type": "invalid_regex", "error": f"{exc} (set regex=False to search for the text literally)"}
        if rg is None:
            return self._py_search(root, query, regex, case_sensitive, whole_word, globs, mode, max_results, max_per_file, context_lines, include_hidden)
        args = [rg, "--sort", "path", "--color=never"]
        args += ["--files-with-matches"] if mode == "files" else ["--json", "--max-count", str(max_per_file)] + (["-C", str(context_lines)] if context_lines else [])
        args += ["--case-sensitive"] if case_sensitive is True else ["--ignore-case"] if case_sensitive is False else ["--smart-case"]
        if not regex:
            args.append("--fixed-strings")
        if whole_word:
            args.append("--word-regexp")
        args += self._rg_scope_args(root, include_hidden)
        for g in globs or []:
            args += ["--glob", g]
        args += ["-e", query, "--", str(root)]                  # -e and -- mean a query such as "-v" or "--files" is never read as an option
        proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
        err_buf: list[str] = []
        err_thread = threading.Thread(target=lambda: err_buf.append(proc.stderr.read(4000)), daemon=True); err_thread.start()
        timer = threading.Timer(timeout_s, proc.kill); timer.start(); timed_out = False
        matches: list[dict[str, Any]] = []; files: list[str] = []; truncated = False; cur_file = ""; last_match = None; before: deque = deque(maxlen=max(1, context_lines)); files_seen: set[str] = set()
        def trim(s: str) -> str:
            s = s.rstrip("\r\n"); return s if len(s) <= 300 else s[:300] + f"… [{len(s) - 300} more characters]"
        try:
            for line in proc.stdout:
                if mode == "files":
                    files.append(self._rel(Path(line.strip())))
                    if len(files) >= max_results:
                        truncated = True; break
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    continue
                kind, data = ev.get("type"), ev.get("data", {})
                if kind == "begin":
                    cur_file = self._rel(Path(data["path"]["text"])) if "text" in data.get("path", {}) else ""; last_match = None; before.clear()
                elif kind == "context" and context_lines:
                    text, num = trim(data.get("lines", {}).get("text", "")), data.get("line_number")
                    if last_match is not None and num is not None and num - last_match["line"] <= context_lines and len(last_match.get("after", [])) < context_lines:
                        last_match.setdefault("after", []).append(text)
                    else:
                        before.append(text)
                elif kind == "match":
                    if len(matches) >= max_results:
                        truncated = True; break
                    m = {"file": cur_file, "line": data.get("line_number"), "text": trim(data.get("lines", {}).get("text", ""))}
                    if context_lines and before:
                        m["before"] = list(before)[-context_lines:]
                    before.clear(); matches.append(m); last_match = m; files_seen.add(cur_file)
                elif kind == "end":
                    last_match = None
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()
            timed_out = proc.wait() in (-9, -signal.SIGKILL if os.name != "nt" else -9) and not truncated
        err_thread.join(timeout=1)
        if proc.returncode not in (0, 1, -9, None) and not matches and not files and not truncated:
            msg = (err_buf[0] if err_buf else "").strip() or f"ripgrep exited with code {proc.returncode}"
            return {"success": False, "error_type": "search_failed", "error": msg[:500]}
        res = {"success": True, "path": self._rel(root), "engine": "ripgrep", "truncated": truncated or timed_out}
        if timed_out:
            res["note"] = f"search stopped after {timeout_s}s; narrow path or globs"
        if mode == "files":
            res.update(files=files, count=len(files))
        else:
            res.update(matches=matches, count=len(matches), files_matched=len(files_seen))
        return res

    def _py_search(self, root, query, regex, case_sensitive, whole_word, globs, mode, max_results, max_per_file, context_lines, include_hidden) -> dict[str, Any]:
        flags = 0 if case_sensitive is True or (case_sensitive is None and any(c.isupper() for c in query)) else re.IGNORECASE
        pattern = re.compile((query if regex else re.escape(query)) if not whole_word else rf"\b(?:{query if regex else re.escape(query)})\b", flags)
        matches: list[dict[str, Any]] = []; files: list[str] = []; truncated = False; deadline = time.monotonic() + 30
        for f in self._walk(root, include_hidden, globs, None):
            if time.monotonic() > deadline or len(matches) >= max_results or len(files) >= max_results:
                truncated = True; break
            try:
                if f.stat().st_size > 2_000_000:
                    continue
                raw = f.read_bytes()
            except OSError:
                continue
            if b"\0" in raw[:8192]:
                continue
            lines = raw.decode("utf-8", errors="replace").splitlines(); hits = 0
            for i, line in enumerate(lines):
                if not pattern.search(line):
                    continue
                if mode == "files":
                    files.append(self._rel(f)); break
                if hits >= max_per_file or len(matches) >= max_results:
                    truncated = truncated or len(matches) >= max_results; break
                hits += 1; m = {"file": self._rel(f), "line": i + 1, "text": line[:300]}
                if context_lines:
                    m["before"] = [s[:300] for s in lines[max(0, i - context_lines):i]]; m["after"] = [s[:300] for s in lines[i + 1:i + 1 + context_lines]]
                matches.append({k: v for k, v in m.items() if v != []})
        res = {"success": True, "path": self._rel(root), "engine": "python", "truncated": truncated}
        res.update(files=files, count=len(files)) if mode == "files" else res.update(matches=matches, count=len(matches), files_matched=len({m["file"] for m in matches}))
        return res

    def list_files(self, *, path: str = ".", globs: list[str] | None = None, include_hidden: bool = False, max_depth: int | None = None, max_results: int = 500) -> dict[str, Any]:
        if max_results is not None:
            try: max_results = int(max_results)
            except (ValueError, TypeError): max_results = 500
        else:
            max_results = 500

        if max_depth is not None:
            try: max_depth = int(max_depth)
            except (ValueError, TypeError): max_depth = None

        if isinstance(globs, str):
            globs = [globs] if globs.strip() and globs.strip() != "*" else None
        elif isinstance(globs, list):
            globs = [g for g in globs if g != "*"] or None

        if not 1 <= max_results <= 10000 or (max_depth is not None and not 1 <= max_depth <= 50):
            raise ValueError("max_results 1..10000 and max_depth 1..50")
        root = self._resolve(path); rg = self._ripgrep(); files: list[str] = []; truncated = False
        if rg is None:
            for f in self._walk(root, include_hidden, globs, max_depth):
                if len(files) >= max_results:
                    truncated = True; break
                files.append(str(f.relative_to(root)).replace(os.sep, "/"))
            return {"success": True, "path": self._rel(root), "files": files, "count": len(files), "truncated": truncated, "engine": "python"}
        args = [rg, "--files", "--sort", "path", "--color=never"] + self._rg_scope_args(root, include_hidden)
        if max_depth:
            args += ["--max-depth", str(max_depth)]
        for g in globs or []:
            args += ["--glob", g]
        args.append(".")
        proc = subprocess.Popen(args, cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
        timer = threading.Timer(30, proc.kill); timer.start()
        try:
            for line in proc.stdout:
                if len(files) >= max_results:
                    truncated = True; break
                clean_line = line.strip().replace("\\", "/").removeprefix("./")
                files.append(clean_line)
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()
            proc.wait()
        return {"success": True, "path": self._rel(root), "files": files, "count": len(files), "truncated": truncated, "engine": "ripgrep"}


# --------------------------------------------------------------------------------------------------------------------------------------------------
# tools
# --------------------------------------------------------------------------------------------------------------------------------------------------
_engine = ShellEngine()
command_tools = ToolCollection()


def _checked(command: list[str], env: dict[str, str] | None):
    """Apply path/command policy for active experiment or project context."""
    from .tool_scope import tool_scope
    experiment = tool_scope.experiment
    if experiment is None:
        if tool_scope.project is None or not command:
            return command, env
        from .fs_policy import FsPolicy, PolicyError, is_secret
        from .script_runner import _PY_NAMES, _SHELLS, guard_command
        program = Path(command[0]).name.lower()
        if program in _SHELLS:
            raise ValueError("shells are not available. Run the program directly with run_command, or write a Python script and run it.")
        is_python = program in _PY_NAMES or program.startswith("python3.") or Path(command[0]).resolve() == Path(sys.executable).resolve()
        if is_python:
            rest = command[1:]
            if rest and rest[0] == "-m" and len(rest) > 1 and rest[1] in ("pytest", "unittest"):
                return command, env
            if not rest or rest[0].startswith("-"):
                raise ValueError("inline Python (-c, -m, stdin) is not available. Write the code to a .py file inside the project and run it with run_command(['python', 'file.py']).")
            try:
                script = tool_scope.resolve(rest[0], must_exist=True, write=True)
            except ValueError as exc:
                raise ValueError(str(exc)) from exc
            if is_secret(script) or script.suffix != ".py" or not script.is_file():
                raise ValueError(f"'{rest[0]}' is not an allowed .py file inside the project.")
        return command, env
    from .fs_policy import FsPolicy, PolicyError
    from .script_runner import guard_command
    try:
        argv, extra = guard_command(FsPolicy.for_experiment(experiment, tool_scope.project), command)
    except PolicyError as exc:
        raise ValueError(str(exc)) from exc
    return argv, ({**(env or {}), **extra} if extra else env)


def _check_shell_allowed() -> None:
    from .tool_scope import tool_scope
    if tool_scope.experiment is not None or tool_scope.project is not None:
        raise ValueError("shells are not available inside a project or experiment. Use run_command with an argument list.")


def _guard(fn):
    """Turn bad input into a structured error the agent can read and fix, never an exception."""
    def wrapper(*a, **k):
        try:
            return fn(*a, **k)
        except ValueError as exc:
            text = str(exc)
            return {"success": False, "error_type": "not_found" if text.startswith("Unknown command job") else "invalid_request", "error": text}
    return functools.update_wrapper(wrapper, fn)


@command_tools
@_guard
def run_command(command: list[str], cwd: str = ".", timeout_s: int = 120, wait_s: float = 60.0, env: dict[str, str] | None = None, stdin: str | None = None, max_chars: int = 12000, temp: bool = False) -> dict:
    """Run a program with an argument list and return its output.

    Preferred for tests, scripts, git, builds, conversions and single simulation steps. No shell is involved, so
    quoting and injection problems cannot happen. If the command is still running after wait_s seconds you get its
    job_id back with state "running" and keep going with wait_command; the command is NOT stopped (timeout_s stops it).

    Args:
        command: Program and arguments, for example ["python", "train.py", "--steps", "100"]. There is no shell: for pipes, redirects, globs or && chains, write a small Python script and run that.
        cwd: Working directory inside the project.
        timeout_s: Kill the command (process tree) after this many seconds, 1 to 3600.
        wait_s: Seconds to wait here before handing back a running job_id, 0 to 600.
        env: Extra environment variables, e.g. {"MUJOCO_GL": "egl"}. Values given here are passed even if they look like secrets.
        stdin: Text to feed to the program's standard input, then close it. Without it, stdin is empty so nothing waits for input.
        max_chars: Maximum characters returned per stream (head and tail are kept, the middle is omitted and the full log is on disk).
        temp: If True, executes inside the experiment's temporary AppData directory (keeps project root clean).

    Returns:
        success is True only for exit code 0 (None while still running). Also state, exit_code, summary, stdout, stderr, log_path, job_id.
    """
    target_cwd = "temp" if temp and cwd == "." else cwd
    command, env = _checked(command, env)
    return _engine.run(command, shell=False, cwd=target_cwd, timeout_s=timeout_s, wait_s=wait_s, env=env, stdin=stdin, max_chars=max_chars)


@command_tools
@_guard
def run_shell(script: str, cwd: str = ".", timeout_s: int = 120, wait_s: float = 60.0, env: dict[str, str] | None = None, max_chars: int = 12000, temp: bool = False) -> dict:
    """Run a shell script (bash with pipefail when available) and return its output.

    Use this only when you need shell syntax: pipes, redirects, globs, variables, && or ||. For a single program use run_command.
    With pipefail a failing stage in a pipeline fails the whole script. Same waiting and job_id behaviour as run_command.

    Args:
        script: The shell text, for example "pytest -q 2>&1 | tail -20".
        cwd: Working directory inside the project.
        timeout_s: Kill the script (process tree) after this many seconds, 1 to 3600.
        wait_s: Seconds to wait here before handing back a running job_id, 0 to 600.
        env: Extra environment variables.
        max_chars: Maximum characters returned per stream.
        temp: If True, executes inside the experiment's temporary AppData directory (keeps project root clean).
    """
    target_cwd = "temp" if temp and cwd == "." else cwd
    _check_shell_allowed()
    return _engine.run(script, shell=True, cwd=target_cwd, timeout_s=timeout_s, wait_s=wait_s, env=env, max_chars=max_chars)


@command_tools
@_guard
def start_command(command: list[str], cwd: str = ".", timeout_s: int = 600, env: dict[str, str] | None = None, stdin: str | None = None, interactive: bool = False, temp: bool = False) -> dict:
    """Start a program in the background and return immediately with a job_id.

    Use for simulations, rendering, training, servers, watchers, or anything slow. Then use wait_command to block until it
    finishes or prints something, get_command_output to read more, write_command_input for interactive programs, and
    cancel_command to stop it. Up to 8 jobs can run at once.

    Args:
        command: Program and arguments as a list.
        cwd: Working directory inside the project.
        timeout_s: Kill after this many seconds, 1 to 3600.
        env: Extra environment variables.
        stdin: Text to send at start. Closed afterwards unless interactive is True.
        interactive: Keep stdin open so write_command_input can talk to it (REPLs, prompts).
        temp: If True, executes inside the experiment's temporary AppData directory (keeps project root clean).
    """
    target_cwd = "temp" if temp and cwd == "." else cwd
    command, env = _checked(command, env)
    return _engine.start(command, shell=False, cwd=target_cwd, timeout_s=timeout_s, env=env, stdin=stdin, interactive=interactive)


@command_tools
@_guard
def start_shell(script: str, cwd: str = ".", timeout_s: int = 600, env: dict[str, str] | None = None, interactive: bool = False, temp: bool = False) -> dict:
    """Start a shell script in the background and return immediately with a job_id (see start_command).

    Args:
        script: Shell text, for example "npm run dev" or "python sim.py | tee out.log".
        cwd: Working directory inside the project.
        timeout_s: Kill after this many seconds, 1 to 3600.
        env: Extra environment variables.
        interactive: Keep stdin open for write_command_input.
        temp: If True, executes inside the experiment's temporary AppData directory (keeps project root clean).
    """
    target_cwd = "temp" if temp and cwd == "." else cwd
    _check_shell_allowed()
    return _engine.start(script, shell=True, cwd=target_cwd, timeout_s=timeout_s, env=env, interactive=interactive)


@command_tools
@_guard
def wait_command(job_id: str, wait_s: float = 60.0, cursor: int = 0, return_on_output: bool = False, max_chars: int = 12000) -> dict:
    """Wait for a background job to finish (or print something) and return what is new.

    This replaces polling loops: one call blocks up to wait_s seconds. Pass the next_cursor from the previous result as
    cursor so you only receive output you have not seen yet.

    Args:
        job_id: Id from start_command, start_shell or a run_command that returned state "running".
        wait_s: Maximum seconds to block, 0 to 600.
        cursor: Return output after this position (0 returns everything).
        return_on_output: Return as soon as any new output arrives instead of waiting for the job to end.
        max_chars: Maximum characters returned per stream.
    """
    return _engine.wait(job_id, wait_s, cursor, return_on_output, max_chars)


@command_tools
@_guard
def get_command_output(job_id: str, cursor: int = 0, max_chars: int = 12000, strip_ansi: bool = True) -> dict:
    """Read a job's output without waiting, starting after cursor.

    Output is never lost: even when the in-memory window has moved on, older output is read back from the job log.
    Colour codes are removed and carriage-return progress bars are collapsed to their final line.

    Args:
        job_id: The job to read.
        cursor: Position from a previous result's next_cursor; 0 starts at the beginning.
        max_chars: Maximum characters returned per stream (head and tail kept).
        strip_ansi: Remove terminal colour and control codes.
    """
    return _engine.output(job_id, cursor, max_chars, strip_ansi)


@command_tools
@_guard
def get_command_status(job_id: str) -> dict:
    """Get a job's state, exit code, duration, sizes and log path, without any output text.

    Args:
        job_id: The job to inspect.
    """
    return {"success": True, **_engine.status(job_id)}


@command_tools
@_guard
def write_command_input(job_id: str, text: str, close_stdin: bool = False) -> dict:
    """Send text to a running interactive job's standard input.

    Include the newline yourself ("yes\\n"). Only jobs started with interactive=True accept input.

    Args:
        job_id: A running interactive job.
        text: Text to write.
        close_stdin: Close stdin after writing (signals end of input, like Ctrl-D).
    """
    return _engine.write_input(job_id, text, close_stdin)


@command_tools
@_guard
def cancel_command(job_id: str, grace_s: float = 3.0) -> dict:
    """Stop a running job and its whole process tree: polite termination first, then force after grace_s.

    Args:
        job_id: The job to stop.
        grace_s: Seconds to wait after the polite request before forcing, 0.1 to 60.
    """
    return _engine.cancel(job_id, min(max(grace_s, 0.1), 60))


@command_tools
@_guard
def list_commands(state: str | None = None) -> dict:
    """List this project's command jobs (newest state per job), to recover a job_id or find what is running.

    Args:
        state: Optional filter: running, succeeded, failed, timed_out or cancelled.
    """
    return _engine.list_jobs(state)


@command_tools
@_guard
def search_files(query: str, path: str = ".", regex: bool = False, case_sensitive: bool | None = None, whole_word: bool = False, globs: list[str] | None = None,
                 mode: str = "matches", max_results: int = 50, max_per_file: int = 10, context_lines: int = 1, include_hidden: bool = False) -> dict:
    """Search file contents fast (ripgrep, with a built-in fallback) and get structured, project-relative results.

    Literal text by default, so symbols like "(" or "-v" are safe. Results are sorted by path. Ignore files (.gitignore) and
    hidden files are respected. Use mode="files" to only list which files contain the text.

    Args:
        query: Text to find (or a regular expression when regex is True).
        path: Directory or single file inside the project.
        regex: Treat query as a regular expression; invalid patterns return an error that says why.
        case_sensitive: True, False, or None for smart case (case-insensitive unless the query has capitals).
        whole_word: Match whole words only.
        globs: Include patterns like ["*.py"]; prefix with ! to exclude, like ["!tests/*"].
        mode: "matches" returns file, line, text and nearby lines; "files" returns only file paths.
        max_results: Stop after this many matches (or files), 1 to 1000.
        max_per_file: At most this many matches from any one file, so one noisy file cannot hide the rest.
        context_lines: Lines of context before and after each match, 0 to 10.
        include_hidden: Also search hidden files and folders (never .git).

    Returns:
        matches: [{file, line, text, before?, after?}], count, files_matched, truncated, engine.
    """
    return _engine.search_files(query, path=path, regex=regex, case_sensitive=case_sensitive, whole_word=whole_word, globs=globs, mode=mode, max_results=max_results,
                                max_per_file=max_per_file, context_lines=context_lines, include_hidden=include_hidden)


@command_tools
@_guard
def list_files(path: str = ".", globs: list[str] | None = None, include_hidden: bool = False, max_depth: int | None = None, max_results: int = 500) -> dict:
    """List project files quickly, sorted, as paths relative to the directory you asked about.

    Use it to orient yourself or find inputs before reading or running them. Ignore files are respected; hidden files are excluded unless asked for.

    Args:
        path: Directory inside the project.
        globs: Include patterns like ["*.xml"]; prefix with ! to exclude.
        include_hidden: Include hidden files and folders (never .git).
        max_depth: Only go this many levels deep (1 means just this directory).
        max_results: Cap on returned paths, 1 to 10000.
    """
    return _engine.list_files(path=path, globs=globs, include_hidden=include_hidden, max_depth=max_depth, max_results=max_results)


def kill_all_jobs() -> None:
    """Terminate all running shell command processes immediately."""
    _engine.shutdown()


shell_tools = command_tools
# What the Worker gets: no free-form shell text (run_shell / start_shell); everything else is the same.
worker_command_tools = command_tools - "run_shell" - "start_shell"

__all__ = ["ShellConfig", "ShellEngine", "command_tools", "shell_tools", "worker_command_tools", "clean_text", "kill_all_jobs"]
