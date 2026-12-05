"""Headless Kaggle Kernels/Datasets API v1 driver (uses ``kaggle.json`` username + key)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import time
from typing import Any

import requests

from .safe_zip import DEFAULT_EXCLUDES, pack_job_bundle, unpack_zip_safe

KAGGLE_API = "https://www.kaggle.com/api/v1"
INPUT_DATASET_SLUG = "o5-shape-job-input"
RUNNER_KERNEL_SLUG = "o5-shape-compute-runner"

_KAGGLE_PUSH_LOCK = __import__("threading").Lock()

_KERNEL_BOOTSTRAP_TEMPLATE = r'''
import json, os, pathlib, shutil, socket, subprocess, sys, tempfile, zipfile

IN_ROOT = pathlib.Path("/kaggle/input")
WORK = pathlib.Path("/kaggle/working")
JOB_DIR = pathlib.Path(tempfile.mkdtemp(prefix="o5_job_"))
OUT_DIR = pathlib.Path(tempfile.mkdtemp(prefix="o5_out_"))

bundle_candidates = list(IN_ROOT.rglob("*.o5bundle")) + list(IN_ROOT.rglob("job*.zip"))
if bundle_candidates:
    root_real = os.path.realpath(JOB_DIR)
    with zipfile.ZipFile(bundle_candidates[0], "r") as zf:
        for info in zf.infolist():
            dest_real = os.path.realpath(os.path.join(root_real, info.filename))
            if dest_real != root_real and not dest_real.startswith(root_real + os.sep):
                raise RuntimeError(f"Unsafe zip member path: {info.filename!r}")
        zf.extractall(JOB_DIR)
else:
    manifests = list(IN_ROOT.rglob("manifest.json"))
    if not manifests:
        raise FileNotFoundError("job bundle or manifest.json was not attached in /kaggle/input")
    shutil.copytree(manifests[0].parent, JOB_DIR, dirs_exist_ok=True)

manifest = json.loads((JOB_DIR / "manifest.json").read_text(encoding="utf-8"))
job_type = manifest.get("job_type", "")

def _net_available():
    try:
        with socket.create_connection(("pypi.org", 443), timeout=2.5):
            return True
    except OSError:
        return False

def _has_mod(pkg):
    try:
        __import__(pkg.split("[")[0].replace("-", "_"))
        return True
    except ImportError:
        return False

def _ensure(pkg, required=True):
    if _has_mod(pkg):
        return True
    if not _net_available():
        if required:
            raise RuntimeError(
                f"Package '{pkg}' is not installed on Kaggle and notebook internet access is disabled "
                "(enable Internet / verify phone in Kaggle account settings, or use a Remote GPU server/Colab tunnel)."
            )
        return False
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", pkg])
    return True

if job_type in ("bpy_render_replay", "bpy_render_blend"):
    _ensure("bpy", required=True)
    _ensure("imageio", required=True)
    _ensure("imageio-ffmpeg", required=True)
elif job_type == "rl_train":
    _ensure("mujoco", required=False)
    _ensure("imageio", required=False)
    _ensure("imageio-ffmpeg", required=False)
elif job_type == "experiment_exec":
    _ensure("mujoco", required=False)

env = dict(os.environ)
py_paths = [str(JOB_DIR)]
repo_libs = JOB_DIR / "libs"
if repo_libs.is_dir():
    for d in repo_libs.iterdir():
        if d.is_dir():
            py_paths.append(str(d))
env["PYTHONPATH"] = os.pathsep.join(py_paths + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
env.setdefault("PYTHONUTF8", "1")
env.setdefault("MPLBACKEND", "Agg")

runner_script = JOB_DIR / "tools" / "compute" / "runner_entry.py"
proc = subprocess.run(
    [sys.executable, str(runner_script), str(JOB_DIR), str(OUT_DIR)],
    cwd=str(JOB_DIR),
    env=env,
    capture_output=True,
    text=True,
)
if proc.stderr:
    print(proc.stderr, file=sys.stderr, end="")
if proc.returncode != 0:
    msg = (proc.stderr or proc.stdout or f"runner_entry failed with exit code {proc.returncode}").strip()
    if "No module named" in msg and not _net_available():
        raise RuntimeError(
            f"Missing package on Kaggle while notebook internet is disabled "
            "(verify Kaggle phone / enable Internet, or use Own Server/Colab tunnel): " + msg.splitlines()[-1]
        )
    raise RuntimeError(msg[-1500:])

res = {}
for ln in reversed((proc.stdout or "").splitlines()):
    ln = ln.strip()
    if ln.startswith("{"):
        try:
            res = json.loads(ln)
            break
        except Exception:
            pass
if not res or res.get("ok") is False:
    raise RuntimeError(str((res or {}).get("error") or proc.stdout or "Kaggle job returned failure"))
(WORK / "result.json").write_text(json.dumps(res, default=str), encoding="utf-8")

art_zip = WORK / "artifacts.zip"
with zipfile.ZipFile(art_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    for item in sorted(OUT_DIR.rglob("*")):
        if item.is_file():
            zf.write(item, item.relative_to(OUT_DIR).as_posix())
print("o5-shape kaggle job finished:", res.get("ok"))
'''


class KaggleBackend:
    """Headless Kaggle GPU execution using Kaggle's REST API v1."""

    name = "kaggle"

    def __init__(self, username: str, key: str, accelerator: str = "NvidiaTeslaT4") -> None:
        self.username = str(username or "").strip()
        self.key = str(key or "").strip()
        self.accelerator = accelerator or "NvidiaTeslaT4"
        self.label = f"Kaggle (@{self.username})"
        self._kernel_ref = f"{self.username}/{RUNNER_KERNEL_SLUG}"
        self._dataset_ref = f"{self.username}/{INPUT_DATASET_SLUG}"

    def _req_auth_kwargs(self) -> dict[str, Any]:
        if self.key.startswith("KGAT_"):
            return {"headers": {"Authorization": f"Bearer {self.key}"}}
        return {"auth": (self.username, self.key)}

    def health(self) -> dict[str, Any]:
        if not (self.username and self.key):
            return {"ok": False, "error": "Enter both Kaggle username and API key."}
        try:
            r = requests.get(
                f"{KAGGLE_API}/competitions/list",
                params={"page": 1},
                timeout=10.0,
                **self._req_auth_kwargs(),
            )
            if r.status_code in (401, 403):
                return {"ok": False, "error": "Kaggle rejected the username or API key (401)."}
            if r.status_code >= 400:
                return {"ok": False, "error": f"Kaggle API returned HTTP {r.status_code}."}
            gpu_label = "P100 GPU" if self.accelerator == "NvidiaTeslaP100" else "T4 x2 GPU"
            return {
                "ok": True,
                "provider": "kaggle",
                "label": f"Kaggle (@{self.username})",
                "capabilities": {
                    "gpu": gpu_label,
                    "mode": "Headless batch (~30h/wk free quota)",
                },
            }
        except requests.exceptions.RequestException as exc:
            return {"ok": False, "error": f"Could not reach Kaggle API: {exc}"}

    def _upload_file_blob(self, file_path: Path) -> str:
        size = file_path.stat().st_size
        mtime = int(file_path.stat().st_mtime)
        r = requests.post(
            f"{KAGGLE_API}/blobs/upload",
            json={
                "type": "DATASET",
                "name": file_path.name,
                "contentLength": size,
                "lastModifiedEpochSeconds": mtime,
            },
            timeout=30.0,
            **self._req_auth_kwargs(),
        )
        if r.status_code >= 400:
            raise RuntimeError(f"Kaggle upload init failed ({r.status_code}): {r.text[:200]}")
        meta = r.json()
        create_url = meta.get("createUrl")
        token = meta.get("token")
        if not create_url or not token:
            raise RuntimeError("Kaggle upload init did not return upload URL/token.")
        with file_path.open("rb") as fh:
            put_r = requests.put(create_url, data=fh, headers={"Content-Type": "application/octet-stream"}, timeout=300.0)
        if put_r.status_code >= 400:
            raise RuntimeError(f"Kaggle blob upload failed ({put_r.status_code}).")
        return str(token)

    def _push_input_dataset(self, job_zip: Path, job_id: str) -> None:
        token = self._upload_file_blob(job_zip)
        # Check if dataset exists so we choose version vs create
        view_r = requests.get(
            f"{KAGGLE_API}/datasets/view/{self._dataset_ref}",
            timeout=15.0,
            **self._req_auth_kwargs(),
        )
        file_entry = [{"token": token, "description": f"o5 Shape compute job {job_id}"}]
        if view_r.status_code == 200:
            payload = {
                "versionNotes": f"Job {job_id}",
                "files": file_entry,
                "deleteOldVersions": True,
            }
            r = requests.post(
                f"{KAGGLE_API}/datasets/create/version/{self._dataset_ref}",
                json=payload,
                timeout=30.0,
                **self._req_auth_kwargs(),
            )
        else:
            payload = {
                "ownerSlug": self.username,
                "slug": INPUT_DATASET_SLUG,
                "title": "o5 Shape Compute Job Input",
                "isPrivate": True,
                "licenseName": "CC0-1.0",
                "files": file_entry,
            }
            r = requests.post(
                f"{KAGGLE_API}/datasets/create/new",
                json=payload,
                timeout=30.0,
                **self._req_auth_kwargs(),
            )
            if r.status_code == 200 and "already in use" in str(r.json().get("error") or "").lower():
                r = requests.post(
                    f"{KAGGLE_API}/datasets/create/version/{self._dataset_ref}",
                    json={"versionNotes": f"Job {job_id}", "files": file_entry, "deleteOldVersions": True},
                    timeout=30.0,
                    **self._req_auth_kwargs(),
                )
        if r.status_code >= 400:
            raise RuntimeError(f"Kaggle dataset push failed ({r.status_code}): {r.text[:300]}")
        ds_data = r.json()
        if isinstance(ds_data, dict) and (ds_data.get("error") or str(ds_data.get("status") or "").lower() == "error"):
            raise RuntimeError(f"Kaggle dataset error: {ds_data.get('error') or ds_data}")

    def _package_with_runtime(self, job_zip: Path, out_zip: Path) -> Path:
        """Attach minimal pure-Python runtime modules into job bundle so Kaggle executes without git clone."""
        repo_root = Path(__file__).resolve().parents[2]
        extract_tmp = out_zip.parent / "_kg_stage"
        runtime_zip = Path(__file__).resolve().with_name("remote_runtime.zip")
        has_dev_sources = (repo_root / "tools" / "script_guard.py").is_file() and (repo_root / "atomic_io.py").is_file()
        if not has_dev_sources and runtime_zip.is_file():
            # Packaged builds compile/strip .py files; restore clean .py sources from embedded archive.
            unpack_zip_safe(runtime_zip, extract_tmp)
            unpack_zip_safe(Path(job_zip), extract_tmp)
            return pack_job_bundle(
                out_zip,
                dirs={"": extract_tmp},
                excludes=(*DEFAULT_EXCLUDES, "remote_runtime.zip"),
            )

        unpack_zip_safe(Path(job_zip), extract_tmp)
        dirs = {}
        for sub in ("tools/compute", "shape_tools", "kernel", "kits"):
            p = repo_root / sub
            if p.is_dir():
                dirs[sub] = p
        for lib in ("agentforge", "cityflow", "evolab", "o5_studio"):
            p = repo_root / "libs" / lib / lib
            if p.is_dir():
                dirs[f"libs/{lib}/{lib}"] = p
        files = {}
        for f in ("tools/script_guard.py", "tools/tool_scope.py", "tools/fs_policy.py", "atomic_io.py", "libs_path.py"):
            fp = repo_root / f
            if fp.is_file():
                files[f] = fp
        return pack_job_bundle(
            out_zip,
            dirs={**dirs, "": extract_tmp},
            files=files,
            excludes=(*DEFAULT_EXCLUDES, "generators", "remote_runtime.zip"),
        )

    def submit(self, job_zip: Path, manifest: dict[str, Any]) -> str:
        job_id = str(manifest.get("job_id") or f"kaggle_{int(time.time())}")
        staged_zip = Path(job_zip).with_name("job_kaggle.o5bundle")
        self._package_with_runtime(Path(job_zip), staged_zip)
        with _KAGGLE_PUSH_LOCK:
            self._push_input_dataset(staged_zip, job_id)
            # Brief settle window for private dataset version indexing before kernel push
            time.sleep(2.0)

        payload = {
            "slug": self._kernel_ref,
            "newTitle": "o5 Shape Compute Runner",
            "text": _KERNEL_BOOTSTRAP_TEMPLATE.strip(),
            "language": "python",
            "kernelType": "script",
            "isPrivate": True,
            "enableGpu": True,
            "enableInternet": True,
            "datasetDataSources": [self._dataset_ref],
            "competitionDataSources": [],
            "kernelDataSources": [],
            "modelDataSources": [],
            "machineShape": self.accelerator,
        }
        r = requests.post(
            f"{KAGGLE_API}/kernels/push",
            json=payload,
            timeout=30.0,
            **self._req_auth_kwargs(),
        )
        if r.status_code >= 400:
            raise RuntimeError(f"Kaggle kernel push failed ({r.status_code}): {r.text[:300]}")
        data = r.json()
        if data.get("error"):
            raise RuntimeError(f"Kaggle kernel push error: {data['error']}")
        if isinstance(data, dict) and data.get("ref"):
            self._kernel_ref = str(data["ref"]).strip("/")
        return job_id

    def poll(self, job_id: str) -> dict[str, Any]:
        del job_id
        kernel_slug = self._kernel_ref.split("/")[-1]
        r = requests.get(
            f"{KAGGLE_API}/kernels/status",
            params={"userName": self.username, "kernelSlug": kernel_slug},
            timeout=15.0,
            **self._req_auth_kwargs(),
        )
        if r.status_code >= 400:
            return {"status": "failed", "error": f"Kaggle status check failed (HTTP {r.status_code})."}
        data = r.json()
        raw_status = str(data.get("status") or "").rsplit(".", 1)[-1].lower()
        msg = str(data.get("failureMessage") or "")
        if raw_status == "complete":
            return {"status": "done", "progress": 100, "phase": "Kaggle complete", "detail": "Downloading outputs"}
        if raw_status in ("error", "cancelacknowledged"):
            if raw_status == "error" and not msg:
                msg = self._tail_error_from_output(kernel_slug)
            return {"status": "failed" if raw_status == "error" else "cancelled", "error": msg or f"Kaggle status: {raw_status}"}
        if raw_status == "queued":
            return {"status": "queued", "progress": None, "phase": "Kaggle queue", "detail": "Waiting for Kaggle GPU allocation"}
        return {"status": "running", "progress": None, "phase": "Kaggle GPU", "detail": f"Running on {self.label}"}

    def _tail_error_from_output(self, kernel_slug: str) -> str:
        try:
            time.sleep(1.5)
            r = requests.get(
                f"{KAGGLE_API}/kernels/output",
                params={"userName": self.username, "kernelSlug": kernel_slug},
                timeout=15.0,
                **self._req_auth_kwargs(),
            )
            if not r.ok or "json" not in (r.headers.get("Content-Type") or "").lower():
                return ""
            raw = str(r.json().get("logNullable") or "")
            chunks: list[str] = []
            for line in raw.splitlines():
                try:
                    ev = json.loads(line.rstrip(","))
                    txt = str(ev.get("data") or "")
                    if txt:
                        chunks.append(txt)
                except Exception:
                    pass
            joined = "".join(chunks).strip()
            for marker in ("RuntimeError:", "PermissionError:", "FileNotFoundError:", "ModuleNotFoundError:", "Exception:", "Error:"):
                pos = joined.rfind(marker)
                if pos != -1:
                    return joined[pos:].splitlines()[0][:350]
            lines = [ln.strip() for ln in joined.splitlines() if ln.strip()]
            return lines[-1][:300] if lines else ""
        except Exception:
            return ""

    def download(self, job_id: str, dest_dir: Path, tmp_zip: Path) -> list[str]:
        del job_id
        kernel_slug = self._kernel_ref.split("/")[-1]
        tmp_zip = Path(tmp_zip)
        tmp_zip.parent.mkdir(parents=True, exist_ok=True)
        r = requests.get(
            f"{KAGGLE_API}/kernels/output",
            params={"userName": self.username, "kernelSlug": kernel_slug},
            timeout=60.0,
            **self._req_auth_kwargs(),
        )
        if r.status_code >= 400:
            raise RuntimeError(f"Kaggle output fetch failed ({r.status_code}).")
        files_list = []
        content_type = (r.headers.get("Content-Type") or "").lower()
        if "json" in content_type:
            meta = r.json()
            for item in meta.get("files", []):
                fname = str(item.get("fileName") or "")
                furl = item.get("url")
                if not furl:
                    continue
                dl_kw = self._req_auth_kwargs() if furl.startswith("https://www.kaggle.com") else {}
                if fname == "artifacts.zip":
                    with requests.get(furl, stream=True, timeout=180.0, **dl_kw) as dr:
                        dr.raise_for_status()
                        with tmp_zip.open("wb") as out:
                            for chunk in dr.iter_content(chunk_size=65536):
                                if chunk:
                                    out.write(chunk)
                    files_list = unpack_zip_safe(tmp_zip, Path(dest_dir))
                elif fname == "result.json":
                    res_r = requests.get(furl, timeout=30.0, **dl_kw)
                    if res_r.ok:
                        (Path(dest_dir) / "_cloud_result.json").write_bytes(res_r.content)
        else:
            with tmp_zip.open("wb") as out:
                out.write(r.content)
            files_list = unpack_zip_safe(tmp_zip, Path(dest_dir))
            nested_art = Path(dest_dir) / "artifacts.zip"
            if nested_art.is_file():
                inner = unpack_zip_safe(nested_art, Path(dest_dir))
                try:
                    nested_art.unlink()
                except OSError:
                    pass
                return inner
        return files_list

    def cancel(self, job_id: str) -> bool:
        # Kaggle REST API v1 does not guarantee immediate remote abort once dispatched; record best effort
        del job_id
        return False


__all__ = ["KaggleBackend"]
