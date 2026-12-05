"""HTTP client driver for the standalone o5 Shape Remote Worker (own server or live tunnel)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

from .safe_zip import unpack_zip_safe


class RemoteWorkerBackend:
    """Talks to any ``cloud_worker`` HTTP/HTTPS endpoint with Bearer token auth."""

    name = "remote"

    def __init__(self, url: str, token: str = "", label: str = "", timeout_s: float = 30.0) -> None:
        self.url = str(url or "").strip().rstrip("/")
        self.token = str(token or "").strip()
        self.label = label or urlparse(self.url).netloc or "Remote Worker"
        self.timeout_s = timeout_s

    def _headers(self) -> dict[str, str]:
        h = {"Accept": "application/json"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        return h

    def _session(self) -> requests.Session:
        sess = requests.Session()
        host = (urlparse(self.url).hostname or "").lower()
        if host in ("127.0.0.1", "localhost", "::1"):
            sess.trust_env = False
        sess.headers.update(self._headers())
        return sess

    def health(self) -> dict[str, Any]:
        if not self.url:
            return {"ok": False, "error": "Server URL is empty."}
        try:
            with self._session() as sess:
                r = sess.get(f"{self.url}/health", timeout=8.0)
            if r.status_code == 401:
                return {"ok": False, "error": "Authentication failed: access token was rejected (401)."}
            if r.status_code >= 400:
                return {"ok": False, "error": f"Server returned HTTP {r.status_code}."}
            data = r.json()
            if not isinstance(data, dict) or not data.get("ok"):
                return {"ok": False, "error": data.get("error") or "Worker reported unhealthy."}
            caps = {
                "gpu": data.get("gpu") or "",
                "vram_gb": data.get("vram_gb"),
                "cpu_cores": data.get("cpu_cores"),
                "blender": data.get("blender") or "",
                "torch": data.get("torch") or "",
                "mujoco": data.get("mujoco") or "",
            }
            return {
                "ok": True,
                "provider": "remote",
                "label": data.get("label") or self.label,
                "capabilities": caps,
            }
        except requests.exceptions.SSLError as exc:
            return {"ok": False, "error": f"TLS/SSL error connecting to server: {exc}"}
        except requests.exceptions.ConnectionError:
            return {"ok": False, "error": "Could not reach the server. Check that the worker is running and the URL is accessible."}
        except requests.exceptions.Timeout:
            return {"ok": False, "error": "Connection timed out waiting for server /health."}
        except Exception as exc:
            return {"ok": False, "error": f"Connection failed: {exc}"}

    def submit(self, job_zip: Path, manifest: dict[str, Any]) -> str:
        with Path(job_zip).open("rb") as fh, self._session() as sess:
            files = {
                "bundle": ("job.zip", fh, "application/zip"),
                "manifest": (None, json.dumps(manifest), "application/json"),
            }
            r = sess.post(
                f"{self.url}/jobs",
                files=files,
                timeout=max(self.timeout_s, 120.0),
            )
        if r.status_code == 401:
            raise PermissionError("Remote worker rejected token (401).")
        if r.status_code >= 400:
            raise RuntimeError(f"Remote worker rejected job ({r.status_code}): {r.text[:300]}")
        data = r.json()
        job_id = str(data.get("job_id") or "").strip()
        if not job_id:
            raise RuntimeError("Remote worker did not return a job_id.")
        return job_id

    def poll(self, job_id: str) -> dict[str, Any]:
        with self._session() as sess:
            r = sess.get(f"{self.url}/jobs/{job_id}", timeout=15.0)
        if r.status_code >= 400:
            return {"status": "failed", "error": f"Poll failed (HTTP {r.status_code}): {r.text[:200]}"}
        data = r.json()
        return {
            "status": data.get("status", "running"),
            "progress": data.get("progress"),
            "eta_s": data.get("eta_s"),
            "phase": data.get("phase") or "",
            "detail": data.get("detail") or "",
            "error": data.get("error") or "",
            "result": data.get("result") or {},
        }

    def download(self, job_id: str, dest_dir: Path, tmp_zip: Path) -> list[str]:
        tmp_zip = Path(tmp_zip)
        tmp_zip.parent.mkdir(parents=True, exist_ok=True)
        with self._session() as sess, sess.get(
            f"{self.url}/jobs/{job_id}/artifacts",
            stream=True,
            timeout=max(self.timeout_s, 180.0),
        ) as r:
            if r.status_code >= 400:
                raise RuntimeError(f"Could not download remote artifacts (HTTP {r.status_code}).")
            with tmp_zip.open("wb") as out:
                for chunk in r.iter_content(chunk_size=65536):
                    if chunk:
                        out.write(chunk)
        return unpack_zip_safe(tmp_zip, Path(dest_dir))

    def cancel(self, job_id: str) -> bool:
        try:
            with self._session() as sess:
                r = sess.post(f"{self.url}/jobs/{job_id}/cancel", timeout=8.0)
                return r.status_code < 400
        except Exception:
            return False


__all__ = ["RemoteWorkerBackend"]
