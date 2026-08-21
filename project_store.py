"""
Everything that reads or writes a project folder.

One project = one directory under `<base_dir>/projects/<slug>/` containing:

    project.json    prompt, status, timestamps, the activity log
    *.glb           the exported scene (the real evidence a build worked)
    *.py            the bpy script the model wrote
    *.png           preview renders

server.py owns the protocol; this file owns the disk. Nothing here knows about
JSON-RPC, and nothing here imports shape.py.

The two facts worth knowing before editing:

    1. project.json is written by the build thread and read by the main thread,
       so every access goes through one re-entrant lock and every write is
       atomic (temp file + os.replace). A reader that caught a half-written file
       got None back and fell back to a slug-derived prompt — which is how
       sidebar titles used to vanish mid-build.

    2. The filesystem outranks project.json. A recorded status can be stale (a
       build killed mid-run stays "generating" forever) or plain wrong, so
       derive_status() reconciles it against whether a .glb actually exists.
"""

from pathlib import Path
from typing import Any
import json
import os
import shutil
import sys
import threading


def _default_on_error(message: str):
    try:
        sys.stderr.write(f"[store] {message}\n")
        sys.stderr.flush()
    except Exception:
        pass


def _sanitize_log_entry(entry: Any) -> Any:
    """Strip bulky binary/base64 data URLs from an activity log entry before persisting or loading."""
    if not isinstance(entry, dict):
        return entry
    clean = dict(entry)

    # Strip heavy data: URLs from images list
    if "images" in clean:
        images_val = clean["images"]
        if isinstance(images_val, (list, tuple)):
            clean_images = [img for img in images_val if isinstance(img, str) and not img.startswith("data:")]
            if clean_images:
                clean["images"] = clean_images
            else:
                clean.pop("images", None)
        elif isinstance(images_val, str) and images_val.startswith("data:"):
            clean.pop("images", None)

    # Strip data: URLs from preview field if any
    if "preview" in clean and isinstance(clean["preview"], str) and clean["preview"].startswith("data:"):
        clean.pop("preview", None)

    return clean


def _sanitize_data(data: dict | None) -> dict | None:
    """Ensure project.json data dictionary is lightweight and contains no base64 payloads."""
    if not isinstance(data, dict):
        return data
    clean = dict(data)
    if "log" in clean and isinstance(clean["log"], list):
        clean["log"] = [_sanitize_log_entry(e) for e in clean["log"]]
    return clean


class ProjectStore:
    """
    Reads and writes project folders under `base_dir/projects`.

    base_dir is reassignable: the server starts with the app root and switches to
    Electron's userData directory once `set_data_dir` arrives.
    """

    def __init__(self, base_dir: str | Path, on_error=None):
        self.base_dir = Path(base_dir)
        self._on_error = on_error or _default_on_error
        # Re-entrant so update() can read and write inside one acquisition.
        self._lock = threading.RLock()

    # ─────────────────────────────────────────────────────────────────────
    # Locations
    # ─────────────────────────────────────────────────────────────────────

    @property
    def projects_dir(self) -> Path:
        return self.base_dir / "projects"

    def dir_for(self, slug: str) -> Path:
        return self.projects_dir / slug

    def ensure_dirs(self):
        """Create base_dir/projects if missing. Called after set_data_dir."""
        self.projects_dir.mkdir(parents=True, exist_ok=True)

    def scene_for(self, project_dir: Path) -> Path | None:
        """The exported scene in a project folder, preferring .blend over .glb."""
        try:
            blends = sorted(project_dir.glob("*.blend"))
            if blends:
                return blends[0]
            glbs = sorted(project_dir.glob("*.glb"))
            if glbs:
                return glbs[0]
        except Exception as exc:
            self._on_error(f"Failed to scan for scene in {project_dir}: {exc}")
            return None
        return None

    def blend_for(self, project_dir: Path) -> Path | None:
        """The .blend file in a project folder, or None."""
        try:
            blends = sorted(project_dir.glob("*.blend"))
            return blends[0] if blends else None
        except Exception:
            return None

    def glb_for(self, project_dir: Path) -> Path | None:
        """The .glb file in a project folder, or None."""
        try:
            glbs = sorted(project_dir.glob("*.glb"))
            return glbs[0] if glbs else None
        except Exception:
            return None

    # ─────────────────────────────────────────────────────────────────────
    # project.json
    # ─────────────────────────────────────────────────────────────────────

    def read(self, project_dir: Path) -> dict | None:
        """Read project.json, or None if absent or unreadable."""
        path = project_dir / "project.json"
        with self._lock:
            if not path.exists():
                return None
            try:
                raw_text = path.read_text(encoding="utf-8")
                data = json.loads(raw_text)
                if isinstance(data, dict):
                    sanitized = _sanitize_data(data)
                    # If the file was bloated with base64 data, compact it on disk immediately
                    if len(raw_text) > 100_000 and len(raw_text) > len(json.dumps(sanitized)) * 2:
                        try:
                            path.write_text(json.dumps(sanitized, ensure_ascii=False, indent=2), encoding="utf-8")
                        except Exception:
                            pass
                    return sanitized
                return data
            except Exception:
                return None

    def write(self, project_dir: Path, data: dict):
        """
        Replace project.json atomically.

        Serialization happens before the lock so a bad payload can't hold it, and
        the temp file is removed on failure rather than left behind.
        """
        path = project_dir / "project.json"
        tmp = project_dir / "project.json.tmp"

        try:
            clean_data = _sanitize_data(data)
            payload = json.dumps(clean_data, default=str, ensure_ascii=False, indent=2)
        except Exception as exc:
            self._on_error(f"Failed to serialize project.json: {exc}")
            return

        with self._lock:
            try:
                tmp.write_text(payload, encoding="utf-8")
                os.replace(tmp, path)
            except Exception as exc:
                self._on_error(f"Failed to write {path}: {exc}")
                try:
                    tmp.unlink(missing_ok=True)
                except Exception:
                    pass

    def update(self, project_dir: Path, **fields) -> dict:
        """Read-modify-write project.json under a single lock acquisition."""
        with self._lock:
            data = self.read(project_dir) or {}
            data.update(fields)
            self.write(project_dir, data)
            return data

    # ─────────────────────────────────────────────────────────────────────
    # Status
    # ─────────────────────────────────────────────────────────────────────

    @staticmethod
    def derive_status(raw_status: str, has_scene: bool, is_active: bool) -> str:
        """
        Reconcile a recorded status against what is actually on disk.

        Same rule the build finalizer uses: if a scene exists, the build produced
        a usable result, whatever the record says.

        A live build is trusted as-is (its status is being written right now), and
        "cancelled" is trusted as a deliberate user action rather than a failure.
        """
        if is_active:
            return raw_status
        if raw_status == "cancelled":
            return raw_status
        if raw_status in ("generating", "error", "failed", "unknown"):
            return "complete" if has_scene else "failed"
        if raw_status == "complete" and not has_scene:
            return "failed"
        return raw_status

    # ─────────────────────────────────────────────────────────────────────
    # Records handed to the UI
    # ─────────────────────────────────────────────────────────────────────

    def _legacy_record(self, project_dir: Path, has_scene: bool) -> dict:
        """
        Synthesize a record for a folder with no project.json.

        Projects created before project.json existed (and any folder whose file
        got corrupted) still show up in the sidebar with a title recovered from
        the folder name. This is the single place that guess is made.
        """
        slug = project_dir.name
        return {
            "slug": slug,
            "prompt": slug.split("__")[0].replace("_", " "),
            "status": "complete" if has_scene else "failed",
            "created": project_dir.stat().st_mtime,
            "log": [],
        }

    def load(self, slug: str, *, active_slug: str | None = None) -> dict | None:
        """
        Full project record including the activity log — for opening a project.

        Returns None if the folder doesn't exist.
        """
        project_dir = self.dir_for(slug)
        if not project_dir.exists():
            return None

        scene = self.scene_for(project_dir)
        has_scene = scene is not None
        is_active = active_slug == slug

        data = self.read(project_dir)
        if not data:
            data = self._legacy_record(project_dir, has_scene)
        else:
            raw_status = data.get("status", "unknown")
            data["status"] = self.derive_status(raw_status, has_scene, is_active)

            if (raw_status in ("error", "failed") and data["status"] == "complete"
                    and data.get("error")):
                # A crash after a successful export. The scene is usable, so
                # demote the recorded error to a warning instead of showing the
                # whole project as failed.
                data.setdefault("warnings", []).append(
                    f"Build raised after producing output: {data.pop('error')}")

        # Scene location always comes from disk, never from the record — the
        # recorded path is wrong the moment the data dir moves.
        blend_file = self.blend_for(project_dir)
        glb_file = self.glb_for(project_dir)
        data["scene_path"] = str(scene) if has_scene else None
        data["blend_path"] = str(blend_file) if blend_file else None
        data["has_blend"] = blend_file is not None
        data["glb_path"] = str(glb_file) if glb_file else (str(scene) if has_scene and str(scene).endswith(".glb") else None)
        data["has_glb"] = glb_file is not None or (has_scene and str(scene).endswith(".glb"))
        data["path"] = str(project_dir)
        return data

    def summary(self, project_dir: Path, *, active_slug: str | None = None) -> dict:
        """One sidebar entry: the same facts as load(), minus the log body."""
        scene = self.scene_for(project_dir)
        has_scene = scene is not None
        is_active = active_slug == project_dir.name
        blend_file = self.blend_for(project_dir)
        glb_file = self.glb_for(project_dir)

        data = self.read(project_dir)
        if data:
            status = self.derive_status(
                data.get("status", "unknown"), has_scene, is_active)
            prompt = data.get("prompt", "")
            created = data.get("created", project_dir.stat().st_mtime)
            log_count = len(data.get("log", []))
        else:
            legacy = self._legacy_record(project_dir, has_scene)
            status = legacy["status"]
            prompt = legacy["prompt"]
            created = legacy["created"]
            log_count = 0

        return {
            "slug": project_dir.name,
            "path": str(project_dir),
            "prompt": prompt,
            "status": status,
            "created": created,
            "log_count": log_count,
            "has_scene": has_scene,
            "scene_path": str(scene) if has_scene else None,
            "has_blend": blend_file is not None,
            "blend_path": str(blend_file) if blend_file else None,
            "has_glb": glb_file is not None or (has_scene and str(scene).endswith(".glb")),
            "glb_path": str(glb_file) if glb_file else (str(scene) if has_scene and str(scene).endswith(".glb") else None),
        }

    def list_summaries(self, *, active_slug: str | None = None) -> list[dict]:
        """Every project, newest folder first. Empty if the directory is missing."""
        if not self.projects_dir.exists():
            return []

        folders = sorted(
            (p for p in self.projects_dir.iterdir()
             if p.is_dir() and not p.name.startswith(".")),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        return [self.summary(p, active_slug=active_slug) for p in folders]

    # ─────────────────────────────────────────────────────────────────────
    # Mutations
    # ─────────────────────────────────────────────────────────────────────

    def delete(self, slug: str) -> bool:
        """Remove a project folder. False if it wasn't there."""
        project_dir = self.dir_for(slug)
        if not (project_dir.exists() and project_dir.is_dir()):
            return False
        shutil.rmtree(project_dir, ignore_errors=True)
        return True

    def rename(self, slug: str, prompt: str) -> bool:
        """
        Change a project's title. False if the folder isn't there.

        Only the prompt in project.json changes — the folder name is a permanent
        id that other records (and the renderer's cache) point at.
        """
        project_dir = self.dir_for(slug)
        if not (project_dir.exists() and project_dir.is_dir()):
            return False

        with self._lock:
            data = self.read(project_dir)
            if not data:
                data = self._legacy_record(
                    project_dir, self.scene_for(project_dir) is not None)
            data["prompt"] = prompt
            self.write(project_dir, data)
        return True
