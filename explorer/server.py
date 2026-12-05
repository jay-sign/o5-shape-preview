"""Flask front end for one warm :mod:`explorer.worker`.

Thin on purpose. It owns the worker subprocess, serialises access to it, and
throws away camera poses that the user has already flown past. It does not decide
anything about quality - the browser drives the ladder, because the browser is the
only party that knows whether the user is still moving.

    ../../.venv/Scripts/python.exe -m explorer projects/<slug>

Two things here are load-bearing rather than defensive:

* **Draining stderr.** Blender writes a great deal to stderr, and a pipe nobody
  reads fills up and blocks the writer. That would hang the worker mid-render with
  no error anywhere - so a daemon thread empties it into a ring buffer, which
  doubles as the log shown when something does break.
* **Latest-wins coalescing.** ``bpy.ops.render.render()`` cannot be interrupted, so
  a request that arrives while another is rendering has to wait. If a *newer* one
  arrives in the meantime, the middle one is already stale and is dropped with 409
  rather than rendered for nobody.
"""

from __future__ import annotations

import hmac
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import threading
from collections import deque
from pathlib import Path
from typing import Any

from flask import Flask, Response, jsonify, request, send_from_directory

from . import camera as cam
from . import protocol as proto

EXP_ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = Path(__file__).resolve().parent / "web"

#: Seconds to wait for the worker's "ready" line. Importing bpy takes ~3 s.
BOOT_TIMEOUT = 120.0
#: Seconds for a build of scene.py. A city takes minutes.
BUILD_TIMEOUT = 1800.0


class WorkerDied(RuntimeError):
    """The worker process is gone. The session will start a new one."""


class Timings:
    """Rolling per-setting render costs, so the UI can quote real numbers.

    Hard-coding measured milliseconds would be a lie on anyone else's machine, and
    the ladder's whole premise is that the user can see what a setting costs before
    committing to it.
    """

    def __init__(self, keep: int = 12) -> None:
        self._samples: dict[str, deque[int]] = {}
        self._keep = keep
        self._lock = threading.Lock()

    @staticmethod
    def key(engine: str, samples: int, scale: int) -> str:
        return f"{engine}:{samples}:{scale}"

    def record(self, engine: str, samples: int, scale: int, ms: int) -> None:
        with self._lock:
            bucket = self._samples.setdefault(
                self.key(engine, samples, scale), deque(maxlen=self._keep)
            )
            bucket.append(ms)

    def report(self) -> dict[str, dict[str, int]]:
        with self._lock:
            return {
                key: {"median_ms": int(statistics.median(vals)),
                      "last_ms": vals[-1], "n": len(vals)}
                for key, vals in self._samples.items() if vals
            }


_PHASE_RE = re.compile(r"PHASE:([a-z_]+)(?::([0-9.]+))?(?::([0-9.]+))?(?::([0-9.]+))?")


class Session:
    """One project directory, one worker, one render at a time."""

    def __init__(self, project: Path, blend: Path | None = None) -> None:
        self.project = project.resolve()
        # Defaults to the Shape convention, but the name is not fixed: the
        # explorer is just as useful against a .blend no scene.py ever produced,
        # and insisting on one filename would be an arbitrary reason to refuse.
        self.blend = Path(blend).resolve() if blend else self.project / "scene.blend"
        self.script = self.project / "scene.py"
        self.frame_dir = self.project / ".explorer" / "frames"
        self.proc: subprocess.Popen | None = None
        self.opened: dict[str, Any] = {}
        self.timings = Timings()
        self.log: deque[str] = deque(maxlen=400)
        self.restarts = 0
        self.dropped = 0
        self.progress: dict[str, Any] = {
            "active": False, "percent": 0, "sample": 0, "total": 0, "status": "", "remaining": ""
        }
        self._call_lock = threading.Lock()   # one command in the worker at a time
        self._seq_lock = threading.Lock()
        self._arrived = 0
        self._next_id = 0
        self._spawn_lock = threading.Lock()

    # -- process ----------------------------------------------------------

    def _drain(self, proc: subprocess.Popen) -> None:
        import time as _time
        while True:
            line = proc.stderr.readline()
            if not line:
                if proc.poll() is not None:
                    break
                _time.sleep(0.01)
                continue
            line = line.rstrip()
            if line:
                self.log.append(line)
                phase_m = _PHASE_RE.search(line)
                if phase_m:
                    phase = phase_m.group(1)
                    el_s = float(phase_m.group(2) or 0.0)
                    tot_s = int(float(phase_m.group(3) or 0.0))
                    t_lim = float(phase_m.group(4) or 0.0)

                    curr_tok = self.progress.get("token", "")
                    if phase == "init":
                        self.progress = {
                            "active": True,
                            "token": curr_tok,
                            "phase": "init",
                            "percent": 5,
                            "status": "Preparing scene & assets…",
                            "sample": 0,
                            "total": tot_s,
                            "remaining": "",
                        }
                    elif phase in ("sampling", "stat"):
                        expected_time = t_lim if t_lim > 0 else max(5.0, tot_s * 1.1)
                        pct = min(88, max(5, round((el_s / max(0.1, expected_time)) * 88)))
                        cur_s = max(1, min(tot_s, round((pct / 88) * tot_s)))
                        rem_s = max(0.5, expected_time - el_s)
                        rem_str = f"{int(rem_s)}s remaining" if rem_s < 60 else f"{int(rem_s // 60)}m {int(rem_s % 60):02d}s remaining"
                        self.progress = {
                            "active": True,
                            "token": curr_tok,
                            "phase": "sampling",
                            "percent": pct,
                            "status": f"Sampling {cur_s}/{tot_s} · {rem_str}",
                            "sample": cur_s,
                            "total": tot_s,
                            "remaining": rem_str,
                        }
                    elif phase == "denoising":
                        self.progress = {
                            "active": True,
                            "token": curr_tok,
                            "phase": "denoising",
                            "percent": 90,
                            "status": "Denoising master shot (OIDN)…",
                            "sample": tot_s,
                            "total": tot_s,
                            "remaining": "",
                        }
                    elif phase == "saving":
                        self.progress = {
                            "active": True,
                            "token": curr_tok,
                            "phase": "saving",
                            "percent": 96,
                            "status": "Encoding lossless PNG…",
                            "sample": tot_s,
                            "total": tot_s,
                            "remaining": "",
                        }
                    elif phase == "done":
                        self.progress = {
                            "active": False,
                            "token": curr_tok,
                            "phase": "done",
                            "percent": 100,
                            "status": "Render complete",
                            "sample": tot_s,
                            "total": tot_s,
                            "remaining": "",
                        }
                    continue

    def _spawn(self) -> None:
        env = dict(os.environ)
        extra_paths = [str(EXP_ROOT)]
        for sp in [
            EXP_ROOT / "python" / "Lib" / "site-packages",
            EXP_ROOT / "python" / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages",
            EXP_ROOT / "python" / "lib" / "site-packages",
        ]:
            if sp.exists():
                extra_paths.append(str(sp))
        existing_pypath = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = os.pathsep.join(extra_paths + ([existing_pypath] if existing_pypath else []))

        proc = subprocess.Popen(
            [sys.executable, "-u", "-m", "explorer.worker"],
            cwd=str(EXP_ROOT),
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        threading.Thread(target=self._drain, args=(proc,), daemon=True).start()

        # The ready line, on a timer: if bpy fails to import there is nothing to
        # wait for, and hanging here would look like a hung browser.
        box: list[dict | None] = [None]

        def wait_ready() -> None:
            line = proc.stdout.readline()
            box[0] = json.loads(line) if line.strip() else None

        waiter = threading.Thread(target=wait_ready, daemon=True)
        waiter.start()
        waiter.join(BOOT_TIMEOUT)
        if box[0] is None:
            proc.kill()
            raise WorkerDied(
                "worker never became ready. last output:\n"
                + "\n".join(list(self.log)[-25:])
            )

        self.proc = proc
        self.opened = {}

    def ensure(self) -> None:
        """Make sure a worker is alive with the ``.blend`` open."""
        with self._spawn_lock:
            if self.proc is not None and self.proc.poll() is None and self.opened:
                return
            if self.proc is not None and self.proc.poll() is not None:
                self.restarts += 1
                self.log.append(f"--- worker exited rc={self.proc.returncode}, restarting")
                self.proc = None
            if self.proc is None:
                self._spawn()
            if not self.blend.exists():
                raise FileNotFoundError(
                    f"{self.blend} does not exist. Build it from scene.py first."
                )
            reply = self._exchange("open", {
                "path": str(self.blend), "frame_dir": str(self.frame_dir),
            })
            self.opened = reply

    def _exchange(self, cmd: str, payload: dict[str, Any]) -> dict[str, Any]:
        """One request, one reply. Caller holds whatever lock is appropriate."""
        proc = self.proc
        if proc is None or proc.poll() is not None:
            raise WorkerDied("worker is not running")
        with self._seq_lock:
            self._next_id += 1
            request_id = self._next_id
        try:
            proc.stdin.write(proto.encode({"id": request_id, "cmd": cmd, **payload}))
            proc.stdin.flush()
            line = proc.stdout.readline()
        except (BrokenPipeError, OSError) as exc:
            raise WorkerDied(f"pipe to worker broke: {exc}") from exc
        if not line.strip():
            raise WorkerDied(
                f"worker closed stdout during {cmd!r}. last output:\n"
                + "\n".join(list(self.log)[-25:])
            )
        reply = proto.decode(line)
        if not reply.get("ok"):
            raise RuntimeError(reply.get("error") or f"{cmd} failed")
        return reply

    def command(self, cmd: str, payload: dict[str, Any]) -> dict[str, Any]:
        self.ensure()
        with self._call_lock:
            return self._exchange(cmd, payload)

    def cancel(self) -> None:
        """Cancel the current in-flight worker operation by terminating the process."""
        with self._spawn_lock:
            if self.proc is not None:
                try:
                    self.proc.kill()
                except OSError:
                    pass
                self.proc = None
                self.restarts += 1
                self.progress = {
                    "active": False,
                    "token": "",
                    "percent": 0,
                    "sample": 0,
                    "total": 0,
                    "phase": "cancelled",
                    "status": "Cancelled",
                    "remaining": "",
                }

    # -- rendering --------------------------------------------------------

    def render(self, payload: dict[str, Any]) -> tuple[bytes, dict[str, Any]] | None:
        """Render one frame, or ``None`` if a newer request made this one stale."""
        # Validated here, at the edge, so a typo in the browser is a 400 instead of
        # a round trip to the worker and a generic 500. The *raw* payload is what
        # gets forwarded, though: the worker normalises authoritatively, and
        # normalising twice would convert the FOV from degrees to radians twice.
        proto.normalize_render(payload)

        self.ensure()
        with self._seq_lock:
            self._arrived += 1
            mine = self._arrived

        with self._call_lock:
            # Checked *after* the wait, not before: the point is to notice requests
            # that arrived while the worker was busy with the previous frame.
            with self._seq_lock:
                if mine < self._arrived:
                    self.dropped += 1
                    return None
            token = payload.get("token", "")
            self.progress = {
                "active": True,
                "token": token,
                "percent": 0,
                "sample": 0,
                "total": payload.get("samples", 0),
                "phase": "init",
                "status": "Preparing scene & assets…",
                "remaining": "",
            }
            try:
                reply = self._exchange("render", payload)
            finally:
                self.progress = {
                    "active": False,
                    "token": token,
                    "percent": 100,
                    "sample": 0,
                    "total": 0,
                    "phase": "done",
                    "status": "Finished",
                    "remaining": "",
                }

        frame = Path(reply["path"])
        try:
            data = frame.read_bytes()
        except OSError as exc:
            raise RuntimeError(f"worker wrote {frame} but it could not be read: {exc}")
        finally:
            # The bytes are in the response now; leaving them on disk would fill it
            # up at a frame a second.
            frame.unlink(missing_ok=True)

        self.timings.record(reply["engine"], reply["samples"], reply["scale"], reply["ms"])
        return data, reply

    @property
    def label(self) -> str:
        """What to call this scene in the UI.

        The directory name is the right answer for a Shape project, where the file
        is always ``scene.blend`` and the directory carries the prompt slug. For a
        loose ``.blend`` opened from anywhere else the filename is the only
        meaningful name - nobody wants a header that reads "Downloads".
        """
        stem = self.blend.stem
        return self.project.name if stem == "scene" else stem

    def describe(self) -> dict[str, Any]:
        bounds = self.opened.get("bounds")
        return {
            "project": str(self.project),
            "name": self.label,
            "blend": str(self.blend),
            "has_blend": self.blend.exists(),
            "has_script": self.script.exists(),
            "bounds": bounds,
            "spawn": self.opened.get("spawn") or cam.spawn(bounds),
            "spawn_source": self.opened.get("spawn_source"),
            "fly_speed": self.opened.get("fly_speed") or cam.fly_speed(bounds),
            "counts": self.opened.get("counts", {}),
            "gpu": self.opened.get("gpu", {}),
            "view_transform": self.opened.get("view_transform"),
            "open_ms": self.opened.get("open_ms"),
            "engines": proto.describe_engines(),
            "defaults": {
                "engine": proto.DEFAULT_ENGINE,
                "level": proto.DEFAULT_LEVEL,
                "motion_engine": proto.MOTION_ENGINE,
                "time_limit": proto.DEFAULT_TIME_LIMIT,
            },
            "tuning": {
                "scale_rungs": list(proto.SCALE_RUNGS),
                "rung_delay_ms": list(proto.RUNG_DELAY_MS),
                "sample_delay_ms": proto.SAMPLE_DELAY_MS,
                "eye_height": proto.EYE_HEIGHT,
                "max_width": proto.MAX_WIDTH,
                "max_height": proto.MAX_HEIGHT,
                "max_time_limit": proto.MAX_TIME_LIMIT,
            },
            "timings": self.timings.report(),
            "stats": {
                "restarts": self.restarts,
                "dropped_frames": self.dropped,
                "requests": self._next_id,
            },
        }

    def build(self) -> dict[str, Any]:
        """Run the project's ``scene.py`` to (re)produce the ``.blend``.

        ``scene.py`` is the real source of truth for a Shape project - it is what
        the coder agent wrote and what the reviewer read - so this is also the
        migration path for projects saved before the ``.blend`` became the
        deliverable.

        This is the one route that needs the generation package. Rendering never
        does, which is why the import is here and not at module scope: a copy of
        ``explorer/`` on its own stays fully usable against an existing file.
        """
        if not self.script.exists():
            raise FileNotFoundError(f"no scene.py in {self.project}")

        try:
            from shape_tools import registry, runner  # noqa: PLC0415
        except ImportError as exc:
            raise RuntimeError(
                f"building {self.script.name} needs the shape_tools package, which "
                f"is not importable here ({exc}). Rendering an existing .blend "
                "does not need it - pass one directly instead."
            ) from exc

        source = (
            f"path = {str(self.script)!r}\n"
            f"code = compile(open(path, encoding='utf-8').read(), path, 'exec')\n"
            f"exec(code, {{'__name__': '__main__', '__file__': path}})\n"
        )
        result = runner.run_bpy(
            source,
            cwd=self.project,
            kinds=tuple(registry.KINDS),
            timeout=BUILD_TIMEOUT,
            artifact_dir=self.project,
        )
        # The worker is holding the previous file; drop it so the next request
        # opens what was just written.
        self.shutdown()
        return {
            "ok": bool(result["ok"] and self.blend.exists()),
            "built": self.blend.exists(),
            "bytes": self.blend.stat().st_size if self.blend.exists() else 0,
            "error": result["error"],
            "log": runner.clean_log(result["stdout"] + "\n" + result["stderr"], limit=6000),
            "artifacts": [Path(p).name for p in result["artifacts"]][:40],
        }

    def shutdown(self) -> None:
        proc, self.proc, self.opened = self.proc, None, {}
        try:
            if proc is not None and proc.poll() is None:
                try:
                    proc.stdin.write(proto.encode({"id": 0, "cmd": "quit"}))
                    proc.stdin.flush()
                    proc.wait(timeout=2)
                except Exception:
                    proc.kill()
        finally:
            if self.frame_dir.is_dir():
                shutil.rmtree(self.frame_dir, ignore_errors=True)


# ---------------------------------------------------------------------------
# app
# ---------------------------------------------------------------------------


_LOCAL_ORIGIN_RE = re.compile(r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$", re.IGNORECASE)


def _apply_cors_headers(response: Response) -> Response:
    """Restrict CORS strictly to loopback origins and omit Private-Network exposure."""
    origin = request.headers.get("Origin", "")
    if origin and _LOCAL_ORIGIN_RE.match(origin):
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-Explorer-Token"
    return response


def create_app(project: Path, blend: Path | None = None, *, auth_token: str | None = None) -> Flask:
    app = Flask(__name__, static_folder=None)
    session = Session(Path(project), blend)
    app.config["SESSION"] = session
    app.config["AUTH_TOKEN"] = auth_token

    def fail(exc: Exception, status: int = 500) -> Response:
        response = jsonify({
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "log": list(session.log)[-30:],
        })
        response.status_code = status
        return response

    @app.before_request
    def check_token() -> Response | None:
        if not auth_token or request.method == "OPTIONS":
            return None
        # Static JS/CSS assets under /web/ have no side effects and load inside index.html.
        if request.endpoint == "asset":
            return None
        supplied = request.headers.get("X-Explorer-Token", "")
        if not supplied:
            auth = request.headers.get("Authorization", "")
            if auth.startswith("Bearer "):
                supplied = auth[7:].strip()
        if not supplied:
            supplied = request.args.get("token", "")
        if not supplied or not hmac.compare_digest(supplied, auth_token):
            resp = jsonify({"ok": False, "error": "Unauthorized"})
            resp.status_code = 401
            return resp
        return None

    @app.after_request
    def add_cors_headers(response: Response) -> Response:
        return _apply_cors_headers(response)

    @app.route("/", defaults={"path": ""}, methods=["OPTIONS"])
    @app.route("/<path:path>", methods=["OPTIONS"])
    def options_preflight(path=""):
        return _apply_cors_headers(Response("", status=204))

    @app.get("/")
    def index() -> Response:
        return send_from_directory(WEB_DIR, "index.html")

    @app.get("/web/<path:name>")
    def asset(name: str) -> Response:
        return send_from_directory(WEB_DIR, name)

    @app.get("/scene")
    def scene() -> Response:
        # Deliberately does not raise when the file is missing: the browser needs a
        # reply it can render a "build it?" prompt from.
        if session.blend.exists():
            try:
                session.ensure()
            except Exception as exc:  # noqa: BLE001
                return fail(exc)
        return jsonify({"ok": True, **session.describe()})

    @app.get("/progress")
    def progress() -> Response:
        token = request.args.get("token", "")
        p = session.progress
        if token and p.get("token") and p.get("token") != token:
            return jsonify({"ok": True, "progress": {"active": False, "token": p.get("token")}})
        return jsonify({"ok": True, "progress": p})

    @app.post("/cancel")
    def cancel() -> Response:
        session.cancel()
        return jsonify({"ok": True})

    @app.post("/render")
    def render() -> Response:
        payload = request.get_json(silent=True) or {}
        try:
            outcome = session.render(payload)
        except proto.BadRequest as exc:
            return fail(exc, 400)
        except FileNotFoundError as exc:
            return fail(exc, 404)
        except (WorkerDied, RuntimeError) as exc:
            return fail(exc)

        if outcome is None:
            # Not an error: the user moved on, and telling them so is cheaper than
            # a frame they will never see.
            return Response(b"", status=409, headers={"X-Frame-Superseded": "1"})

        data, meta = outcome
        headers = {
            "Content-Type": "image/png" if meta["format"] == "PNG" else "image/jpeg",
            "Cache-Control": "no-store",
            "X-Frame-Ms": str(meta["ms"]),
            "X-Frame-Engine": meta["engine"],
            "X-Frame-Engine-Id": meta["engine_id"],
            "X-Frame-Level": meta["level"],
            "X-Frame-Samples": str(meta["samples"]),
            "X-Frame-Scale": str(meta["scale"]),
            "X-Frame-Width": str(meta["width"]),
            "X-Frame-Height": str(meta["height"]),
            "X-Frame-Full-Width": str(meta["frame_width"]),
            "X-Frame-Full-Height": str(meta["frame_height"]),
            "X-Frame-Index": str(meta["render_index"]),
            "X-Frame-Token": meta["token"],
        }
        if meta["border"]:
            headers["X-Frame-Border"] = json.dumps(meta["border"])
        return Response(data, status=200, headers=headers)

    @app.post("/probe")
    def probe() -> Response:
        payload = request.get_json(silent=True) or {}
        try:
            reply = session.command("probe", {
                "points": payload.get("points"),
                "from_height": payload.get("from_height"),
            })
        except (WorkerDied, RuntimeError, FileNotFoundError) as exc:
            return fail(exc)
        return jsonify({"ok": True, "points": reply["points"]})

    @app.post("/build")
    def build() -> Response:
        try:
            return jsonify(session.build())
        except Exception as exc:  # noqa: BLE001
            return fail(exc)

    @app.get("/health")
    def health() -> Response:
        proc = session.proc
        return jsonify({
            "ok": True,
            "worker_alive": bool(proc and proc.poll() is None),
            "opened": bool(session.opened),
            "restarts": session.restarts,
            "dropped_frames": session.dropped,
            "log": list(session.log)[-15:],
        })

    return app


def serve(
    project: Path,
    host: str = "127.0.0.1",
    port: int = 8765,
    blend: Path | None = None,
    auth_token: str | None = None,
) -> None:
    app = create_app(project, blend, auth_token=auth_token)
    # threaded so a probe or a /scene poll is not stuck behind a Cycles frame at
    # the HTTP layer; the worker itself is still strictly one at a time.
    app.run(host=host, port=port, threaded=True, debug=False, use_reloader=False)


__all__ = ["Session", "Timings", "WorkerDied", "create_app", "serve"]
