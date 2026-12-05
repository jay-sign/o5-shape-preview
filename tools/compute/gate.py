"""Workflow compute gate: policy resolution, Heavy Task prompt, and remote execution lifecycle."""
from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any
from uuid import uuid4

from atomic_io import write_text_atomic
from tools.scratch import scratch

from .config import load_config, make_backend, provider_summary
from .safe_zip import pack_job_bundle


def _base_dir_for(ctx: Any) -> Path | None:
    if ctx is not None:
        b = getattr(ctx, "compute_config_dir", None)
        if b:
            return Path(b)
    return None


def get_effective_policy(ctx: Any) -> str:
    """Resolve effective compute policy, always clamping to 'device' when unconfigured."""
    cfg = load_config(_base_dir_for(ctx))
    if cfg.get("active_provider") == "none":
        return "device"
    override = getattr(ctx, "compute_policy", None) if ctx is not None else None
    if override in ("device", "ask", "cloud"):
        return override
    return str(cfg.get("policy") or "device")


def decide_compute(ctx: Any, *, job_label: str, est_local_desc: str = "", requires_gpu: bool = False) -> str:
    """Decide whether a heavy step should run ``'cloud'`` or ``'local'``."""
    base_dir = _base_dir_for(ctx)
    cfg = load_config(base_dir)
    if cfg.get("active_provider") == "none":
        return "local"

    policy = get_effective_policy(ctx)
    if policy == "device":
        return "local"

    label = provider_summary(cfg)
    if policy == "cloud":
        return "cloud"

    # policy == "ask"
    ask = getattr(ctx, "ask_user", None) if ctx is not None else None
    if not callable(ask):
        return "local"

    prompt = f"Heavy task: {job_label}."
    if est_local_desc:
        prompt += f" {est_local_desc}"
    if requires_gpu:
        prompt += " Cloud GPU compute is recommended."

    options = [
        {"t": f"Send to cloud ({label})", "d": "Run on your configured remote compute.", "tag": "default", "ic": "cloud"},
        {"t": "Run on this device", "d": "Keep execution local on your CPU/GPU.", "ic": "term"},
    ]
    try:
        ans = ask(
            prompt,
            options=options,
            default=options[1]["t"],
            is_heavy=True,
            remember=True,
            msg_type="compute",
        )
    except TypeError:
        ans = ask(prompt, options=options, default=options[1]["t"])

    return "cloud" if "cloud" in str(ans or "").lower() else "local"


def _record_cloud_job(exp_dir: Path, entry: dict[str, Any]) -> None:
    path = exp_dir / "cloud_jobs.json"
    jobs: list[dict[str, Any]] = []
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                jobs = loaded
        except Exception:
            jobs = []
    idx = next((i for i, j in enumerate(jobs) if j.get("job_id") == entry.get("job_id")), None)
    if idx is None:
        jobs.append(entry)
    else:
        jobs[idx] = {**jobs[idx], **entry}
    write_text_atomic(path, json.dumps(jobs, indent=2) + "\n", encoding="utf-8")


def run_cloud_job(
    ctx: Any,
    *,
    exp_dir: Path,
    artifacts_dir: Path,
    job_type: str,
    manifest: dict[str, Any],
    input_files: dict[str, Path] | None = None,
    input_dirs: dict[str, Path] | None = None,
    step_label: str = "Cloud compute",
    timeout_s: float = 3600.0,
) -> dict[str, Any]:
    """Package inputs, submit to the configured cloud backend, stream progress, and extract outputs."""
    base_dir = _base_dir_for(ctx)
    cfg = load_config(base_dir)
    backend = make_backend(cfg)
    if backend is None:
        return {"ok": False, "error": "No cloud compute provider is configured."}

    reporter = getattr(ctx, "reporter", None) if ctx is not None else None
    job_id = f"o5_{uuid4().hex[:12]}"
    full_manifest = {**manifest, "job_id": job_id, "job_type": job_type}

    up_call_id = f"cloud_up_{uuid4().hex[:8]}"
    chk_call_id = f"cloud_chk_{uuid4().hex[:8]}"

    if reporter and hasattr(reporter, "tool_started"):
        reporter.tool_started(up_call_id, "submit_cloud_job", {"provider": backend.name, "job_type": job_type})

    with scratch("o5_cloud_") as tmpdir:
        try:
            job_zip = tmpdir / "job.zip"
            bytes_map = {"manifest.json": json.dumps(full_manifest, indent=2).encode("utf-8")}
            pack_job_bundle(
                job_zip,
                files=input_files,
                dirs=input_dirs,
                bytes_map=bytes_map,
            )
            remote_id = backend.submit(job_zip, full_manifest)
            if reporter and hasattr(reporter, "tool_finished"):
                reporter.tool_finished(up_call_id, "submit_cloud_job", result={"job_id": remote_id, "provider": backend.name})

            _record_cloud_job(exp_dir, {
                "job_id": remote_id,
                "local_id": job_id,
                "provider": backend.name,
                "job_type": job_type,
                "status": "running",
                "submitted_at": time.time(),
            })

            if reporter and hasattr(reporter, "tool_started"):
                reporter.tool_started(chk_call_id, "poll_cloud_job", {"job_id": remote_id, "task": step_label})

            started = time.time()
            last_status = {}
            polls = 0
            while True:
                if ctx is not None and hasattr(ctx, "is_cancelled") and ctx.is_cancelled():
                    backend.cancel(remote_id)
                    _record_cloud_job(exp_dir, {"job_id": remote_id, "status": "cancelled", "finished_at": time.time()})
                    if reporter and hasattr(reporter, "tool_finished"):
                        reporter.tool_finished(chk_call_id, "poll_cloud_job", error="Cancelled by user")
                    return {"ok": False, "cancelled": True, "error": "Cloud job cancelled by user."}

                if time.time() - started > timeout_s:
                    backend.cancel(remote_id)
                    _record_cloud_job(exp_dir, {"job_id": remote_id, "status": "timeout", "finished_at": time.time()})
                    if reporter and hasattr(reporter, "tool_finished"):
                        reporter.tool_finished(chk_call_id, "poll_cloud_job", error="Timed out")
                    return {"ok": False, "error": f"Cloud job timed out after {int(timeout_s)}s."}

                st = backend.poll(remote_id)
                last_status = st
                status = str(st.get("status") or "").lower()
                if reporter and hasattr(reporter, "step_progress"):
                    detail = st.get("detail") or f"{step_label} ({backend.name})"
                    try:
                        reporter.step_progress(
                            call_id=chk_call_id,
                            name="poll_cloud_job",
                            detail=detail,
                            progress=st.get("progress"),
                            eta_s=st.get("eta_s"),
                        )
                    except TypeError:
                        pass

                if status == "done":
                    break
                if status in ("failed", "cancelled", "error"):
                    err_msg = st.get("error") or f"Cloud worker status: {status}"
                    _record_cloud_job(exp_dir, {"job_id": remote_id, "status": status, "error": err_msg, "finished_at": time.time()})
                    if reporter and hasattr(reporter, "tool_finished"):
                        reporter.tool_finished(chk_call_id, "poll_cloud_job", error=err_msg)
                    return {"ok": False, "error": err_msg}

                polls += 1
                time.sleep(0.25 if polls <= 4 else 2.0)

            out_zip = tmpdir / "artifacts.zip"
            extracted = backend.download(remote_id, artifacts_dir, out_zip)
            result_payload = dict(last_status.get("result") or {})
            meta_file = Path(artifacts_dir) / "_cloud_result.json"
            if meta_file.is_file():
                try:
                    loaded_meta = json.loads(meta_file.read_text(encoding="utf-8"))
                    if isinstance(loaded_meta, dict) and not result_payload:
                        result_payload = loaded_meta
                except Exception:
                    pass
                try:
                    meta_file.unlink()
                except OSError:
                    pass
            _record_cloud_job(exp_dir, {
                "job_id": remote_id,
                "status": "done",
                "files": extracted,
                "finished_at": time.time(),
            })
            if reporter and hasattr(reporter, "tool_finished"):
                reporter.tool_finished(chk_call_id, "poll_cloud_job", result={"files": len(extracted)})
            return {
                "ok": True,
                "job_id": remote_id,
                "files": extracted,
                "result": result_payload,
            }
        except Exception as exc:
            if reporter and hasattr(reporter, "tool_finished"):
                reporter.tool_finished(chk_call_id, "poll_cloud_job", error=str(exc))
            return {"ok": False, "error": str(exc)}


__all__ = ["decide_compute", "get_effective_policy", "run_cloud_job"]
