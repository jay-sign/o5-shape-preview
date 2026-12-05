"""Zero-dependency HTTP/JSON worker server for o5 Shape Remote Compute.

Exposes:
  GET  /health               Hardware capabilities probe
  POST /jobs                 Upload multipart (bundle=job.zip, manifest=json)
  GET  /jobs/<id>            Job status, progress %, ETA, phase, detail
  GET  /jobs/<id>/artifacts  Stream zipped output artifacts
  POST /jobs/<id>/cancel     Terminate running job
"""
from __future__ import annotations

from email.parser import BytesParser
from email.policy import default as email_policy
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any
from uuid import uuid4

from tools.compute.safe_zip import pack_job_bundle, unpack_zip_safe


def _pkg_version(dist_name: str, mod_name: str | None = None) -> str:
    import importlib.metadata
    import importlib.util

    try:
        return str(importlib.metadata.version(dist_name))
    except Exception:
        pass
    if mod_name and importlib.util.find_spec(mod_name) is not None:
        return "installed"
    return ""


def detect_capabilities() -> dict[str, Any]:
    """Probe local GPU, CPU, Blender, PyTorch, and MuJoCo availability without slow imports."""
    gpu = ""
    vram_gb = None
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=4,
        )
        if r.returncode == 0 and r.stdout.strip():
            first = r.stdout.strip().splitlines()[0]
            parts = [p.strip() for p in first.split(",")]
            gpu = parts[0]
            if len(parts) > 1 and parts[1].replace(".", "", 1).isdigit():
                vram_gb = round(float(parts[1]) / 1024.0, 1)
    except Exception:
        pass

    torch_ver = _pkg_version("torch", "torch")
    blender_ver = _pkg_version("bpy", "bpy")
    if not blender_ver:
        bexe = shutil.which("blender")
        if bexe:
            try:
                br = subprocess.run([bexe, "--version"], capture_output=True, text=True, timeout=4)
                if br.returncode == 0:
                    blender_ver = br.stdout.strip().splitlines()[0]
            except Exception:
                pass
    mujoco_ver = _pkg_version("mujoco", "mujoco")

    return {
        "gpu": gpu or "CPU only",
        "vram_gb": vram_gb,
        "cpu_cores": os.cpu_count() or 1,
        "blender": blender_ver,
        "torch": torch_ver,
        "mujoco": mujoco_ver,
    }


def _parse_multipart(content_type: str, body: bytes) -> dict[str, tuple[bytes, dict[str, str]]]:
    """Parse multipart/form-data cleanly using stdlib email parser."""
    header_bytes = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("latin-1")
    msg = BytesParser(policy=email_policy).parsebytes(header_bytes + body)
    if not msg.is_multipart():
        raise ValueError("Expected multipart/form-data payload")
    out: dict[str, tuple[bytes, dict[str, str]]] = {}
    for part in msg.iter_parts():
        cd = part.get("Content-Disposition", "")
        name = None
        for seg in cd.split(";"):
            seg = seg.strip()
            if seg.startswith("name="):
                name = seg[5:].strip('"')
        if name:
            raw = part.get_payload(decode=True) or b""
            out[name] = (raw, {"content_type": part.get_content_type()})
    return out


_VALID_JOB_ID = re.compile(r"^wjob_[0-9a-f]{1,32}$")
DEFAULT_MAX_UPLOAD_BYTES = int(os.environ.get("O5_CLOUD_MAX_UPLOAD_MB", "512")) * 1024 * 1024
DEFAULT_JOB_TTL_S = int(os.environ.get("O5_CLOUD_JOB_TTL_S", "3600"))


def _kill_process_tree(proc: subprocess.Popen) -> None:
    """Terminate a worker subprocess and any children it spawned."""
    if proc.poll() is not None:
        return
    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=3)
        elif hasattr(os, "killpg"):
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        else:
            proc.kill()
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


class JobManager:
    """Executes uploaded jobs sequentially/isolated in child Python subprocesses."""

    def __init__(self, work_root: Path | None = None, *, max_concurrent_jobs: int = 1, job_ttl_s: int = DEFAULT_JOB_TTL_S) -> None:
        self.work_root = (work_root or Path(tempfile.gettempdir()) / "o5_cloud_worker").resolve()
        self.work_root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._procs: dict[str, subprocess.Popen] = {}
        self._exec_sem = threading.Semaphore(max(1, int(max_concurrent_jobs)))
        self._job_ttl_s = max(0, int(job_ttl_s))
        self.capabilities = detect_capabilities()

    def _cleanup_expired_jobs(self) -> None:
        if self._job_ttl_s <= 0:
            return
        now = time.time()
        expired: list[tuple[str, Path]] = []
        with self._lock:
            for jid, rec in list(self._jobs.items()):
                finished_at = rec.get("finished_at")
                if rec.get("status") in ("done", "failed", "cancelled") and finished_at and (now - finished_at) > self._job_ttl_s:
                    expired.append((jid, Path(rec["job_root"])))
                    self._jobs.pop(jid, None)
        for _jid, root in expired:
            shutil.rmtree(root, ignore_errors=True)

    def submit(self, bundle_bytes: bytes, manifest: dict[str, Any]) -> str:
        self._cleanup_expired_jobs()
        job_id = f"wjob_{uuid4().hex[:12]}"
        job_root = self.work_root / job_id
        in_dir = job_root / "in"
        out_dir = job_root / "out"
        in_dir.mkdir(parents=True, exist_ok=True)
        out_dir.mkdir(parents=True, exist_ok=True)

        bundle_path = job_root / "bundle.zip"
        bundle_path.write_bytes(bundle_bytes)
        unpack_zip_safe(bundle_path, in_dir)
        (in_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        prog_file = job_root / "progress.json"

        with self._lock:
            self._jobs[job_id] = {
                "job_id": job_id,
                "status": "queued",
                "progress": 0,
                "eta_s": None,
                "phase": "Queued",
                "detail": "Preparing job workspace",
                "error": "",
                "result": {},
                "job_root": str(job_root),
                "in_dir": str(in_dir),
                "out_dir": str(out_dir),
                "progress_file": str(prog_file),
                "artifacts_zip": "",
                "cancelled": False,
            }

        t = threading.Thread(target=self._run_job, args=(job_id,), daemon=True)
        t.start()
        return job_id

    def _run_job(self, job_id: str) -> None:
        with self._exec_sem:
            with self._lock:
                rec = self._jobs.get(job_id)
                if rec and rec.get("cancelled"):
                    rec["status"] = "cancelled"
                    rec["error"] = "Cancelled by client"
                    rec["finished_at"] = time.time()
                    return
            try:
                self._run_job_inner(job_id)
            except Exception as exc:
                with self._lock:
                    self._procs.pop(job_id, None)
                    rec = self._jobs.get(job_id)
                    if rec is not None:
                        rec["status"] = "failed"
                        rec["error"] = f"{type(exc).__name__}: {exc}"
                        rec["finished_at"] = time.time()

    def _run_job_inner(self, job_id: str) -> None:
        with self._lock:
            rec = self._jobs[job_id]
            in_dir = Path(rec["in_dir"])
            out_dir = Path(rec["out_dir"])
            job_root = Path(rec["job_root"])
            prog_file = Path(rec["progress_file"])
            rec["status"] = "running"
            rec["phase"] = "Running"
            rec["detail"] = "Executing on remote worker"

        repo_root = Path(__file__).resolve().parent.parent
        env = dict(os.environ)
        py_paths = [str(in_dir), str(repo_root)]
        for lib_sub in ("agentforge", "cityflow", "evolab", "o5_studio"):
            lp = repo_root / "libs" / lib_sub
            if lp.is_dir():
                py_paths.append(str(lp))
        env["PYTHONPATH"] = os.pathsep.join(py_paths + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
        env.setdefault("PYTHONUTF8", "1")
        env.setdefault("MPLBACKEND", "Agg")
        if sys.platform.startswith("linux"):
            env.setdefault("MUJOCO_GL", "egl")

        runner_script = repo_root / "tools" / "compute" / "runner_entry.py"
        if not runner_script.is_file():
            runner_script = in_dir / "tools" / "compute" / "runner_entry.py"
        cmd = [sys.executable, str(runner_script), str(in_dir), str(out_dir), str(prog_file)]
        popen_kwargs: dict[str, Any] = {
            "cwd": str(in_dir),
            "env": env,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "text": True,
        }
        if sys.platform != "win32":
            popen_kwargs["start_new_session"] = True
        proc = subprocess.Popen(cmd, **popen_kwargs)
        with self._lock:
            self._procs[job_id] = proc
            if self._jobs[job_id].get("cancelled"):
                _kill_process_tree(proc)

        stdout, stderr = proc.communicate()
        with self._lock:
            self._procs.pop(job_id, None)
            rec = self._jobs[job_id]
            if rec.get("cancelled"):
                rec["status"] = "cancelled"
                rec["error"] = "Cancelled by client"
                rec["finished_at"] = time.time()
                return
            if proc.returncode != 0:
                rec["status"] = "failed"
                rec["error"] = (stderr or stdout or f"Worker exited with code {proc.returncode}")[-800:]
                rec["finished_at"] = time.time()
                return
            parsed = {}
            for line in reversed((stdout or "").splitlines()):
                line = line.strip()
                if line.startswith("{"):
                    try:
                        parsed = json.loads(line)
                        break
                    except Exception:
                        pass
            if parsed and parsed.get("ok") is False:
                rec["status"] = "failed"
                rec["error"] = str(parsed.get("error") or "Job reported failure")
                rec["finished_at"] = time.time()
                return

            art_zip = job_root / "artifacts.zip"
            pack_job_bundle(art_zip, dirs={"": out_dir})
            rec["artifacts_zip"] = str(art_zip)
            rec["result"] = parsed
            rec["progress"] = 100
            rec["phase"] = "Completed"
            rec["detail"] = "Ready for download"
            rec["status"] = "done"
            rec["finished_at"] = time.time()

    def status(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            rec = self._jobs.get(job_id)
            if not rec:
                return None
            out = {
                "job_id": job_id,
                "status": rec["status"],
                "progress": rec["progress"],
                "eta_s": rec["eta_s"],
                "phase": rec["phase"],
                "detail": rec["detail"],
                "error": rec["error"],
                "result": rec["result"],
            }
            pf = Path(rec["progress_file"])
            if rec["status"] == "running" and pf.is_file():
                try:
                    p = json.loads(pf.read_text(encoding="utf-8"))
                    for k in ("progress", "eta_s", "phase", "detail"):
                        if k in p and p[k] is not None:
                            out[k] = p[k]
                except Exception:
                    pass
            return out

    def artifacts_zip(self, job_id: str) -> Path | None:
        with self._lock:
            rec = self._jobs.get(job_id)
            if not rec or not rec.get("artifacts_zip"):
                return None
            p = Path(rec["artifacts_zip"])
            return p if p.is_file() else None

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            rec = self._jobs.get(job_id)
            if not rec:
                return False
            rec["cancelled"] = True
            proc = self._procs.get(job_id)
            if proc and proc.poll() is None:
                _kill_process_tree(proc)
            return True


def create_app_server(
    host: str = "0.0.0.0",
    port: int = 8420,
    token: str = "",
    label: str = "",
    work_root: Path | None = None,
    max_upload_bytes: int = DEFAULT_MAX_UPLOAD_BYTES,
) -> tuple[ThreadingHTTPServer, JobManager]:
    """Create the configured worker HTTP server and JobManager."""
    mgr = JobManager(work_root=work_root)
    server_label = label or (mgr.capabilities.get("gpu") or "Remote GPU")

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        close_connection = True

        def log_message(self, format, *args):
            # Keep worker console clean; only errors/startup banner print
            pass

        def _authorized(self) -> bool:
            if not token:
                return True
            auth = self.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                return False
            supplied = auth[7:].strip()
            return hmac.compare_digest(supplied, token)

        def _send_json(self, status: int, data: dict[str, Any]) -> None:
            raw = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if not self._authorized():
                return self._send_json(401, {"error": "Unauthorized"})
            path = self.path.split("?", 1)[0]
            if path == "/health":
                caps = mgr.capabilities
                return self._send_json(200, {
                    "ok": True,
                    "label": server_label,
                    **caps,
                })
            if path.startswith("/jobs/") and path.endswith("/artifacts"):
                job_id = path[len("/jobs/"):-len("/artifacts")].strip("/")
                if not _VALID_JOB_ID.match(job_id):
                    return self._send_json(400, {"error": "Invalid job ID"})
                zpath = mgr.artifacts_zip(job_id)
                if not zpath:
                    return self._send_json(404, {"error": "Artifacts not ready"})
                size = zpath.stat().st_size
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(size))
                self.end_headers()
                with zpath.open("rb") as fh:
                    shutil.copyfileobj(fh, self.wfile, length=65536)
                return
            if path.startswith("/jobs/"):
                job_id = path[len("/jobs/"):].strip("/")
                if not _VALID_JOB_ID.match(job_id):
                    return self._send_json(400, {"error": "Invalid job ID"})
                st = mgr.status(job_id)
                if not st:
                    return self._send_json(404, {"error": "Job not found"})
                return self._send_json(200, st)
            return self._send_json(404, {"error": "Not found"})

        def do_POST(self):
            if not self._authorized():
                return self._send_json(401, {"error": "Unauthorized"})
            path = self.path.split("?", 1)[0]
            if path == "/jobs":
                try:
                    length = int(self.headers.get("Content-Length", "0") or 0)
                except ValueError:
                    return self._send_json(400, {"error": "Invalid Content-Length"})
                if length <= 0:
                    return self._send_json(400, {"error": "Empty request body"})
                if length > max_upload_bytes:
                    return self._send_json(413, {"error": f"Payload exceeds max upload limit ({max_upload_bytes} bytes)"})
                body = self.rfile.read(length)
                ctype = self.headers.get("Content-Type", "")
                try:
                    parts = _parse_multipart(ctype, body)
                    if "bundle" not in parts or "manifest" not in parts:
                        return self._send_json(400, {"error": "Missing bundle or manifest part"})
                    manifest = json.loads(parts["manifest"][0].decode("utf-8"))
                    job_id = mgr.submit(parts["bundle"][0], manifest)
                    return self._send_json(202, {"job_id": job_id, "status": "queued"})
                except Exception as exc:
                    return self._send_json(400, {"error": str(exc)})
            if path.startswith("/jobs/") and path.endswith("/cancel"):
                job_id = path[len("/jobs/"):-len("/cancel")].strip("/")
                if not _VALID_JOB_ID.match(job_id):
                    return self._send_json(400, {"error": "Invalid job ID"})
                ok = mgr.cancel(job_id)
                return self._send_json(200 if ok else 404, {"ok": ok})
            return self._send_json(404, {"error": "Not found"})

    srv = ThreadingHTTPServer((host, port), Handler)
    srv.daemon_threads = True
    return srv, mgr
