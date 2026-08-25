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
        """Create base_dir/projects if missing and migrate all projects to modern schema."""
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self.migrate_all()

    def normalize_log(self, log: list) -> list:
        """Merge legacy tool_call/tool_result pairs into clean single tool entries."""
        if not isinstance(log, list):
            return []
        out = []
        call_map = {}
        for entry in log:
            if not isinstance(entry, dict):
                continue
            etype = entry.get('type')
            if etype == 'deliberation':
                continue
            if etype == 'tool_result':
                call_id = entry.get('call_id') or entry.get('callId')
                if call_id and call_id in call_map:
                    target = call_map[call_id]
                    target['elapsed'] = entry.get('elapsed', target.get('elapsed', 0.0))
                    if entry.get('error'):
                        target['error'] = entry['error']
                        target['status'] = 'failed'
                    elif entry.get('result'):
                        target['result'] = entry['result']
                        target['status'] = 'done'
                    if entry.get('images'):
                        target['images'] = entry['images']
                    if entry.get('preview'):
                        target['preview'] = entry['preview']
                    continue
            if etype == 'tool_call':
                normalized = {
                    'type': 'tool',
                    'call_id': entry.get('call_id') or entry.get('callId') or f"c_{len(out)}",
                    'name': entry.get('name', 'tool'),
                    'args': entry.get('args', {}),
                    'time': entry.get('time'),
                    'elapsed': entry.get('elapsed', 0.0),
                    'status': entry.get('status', 'done')
                }
                call_map[normalized['call_id']] = normalized
                out.append(normalized)
                continue
            if etype == 'tool':
                call_id = entry.get('call_id') or entry.get('callId') or f"c_{len(out)}"
                entry['call_id'] = call_id
                call_map[call_id] = entry
                out.append(entry)
                continue
            out.append(entry)
        return out

    def migrate_project(self, project_dir: Path) -> dict:
        """Ensure a project folder has a valid, modern project.json with active duration."""
        slug = project_dir.name
        data = self.read(project_dir) or {}
        blends = list(project_dir.glob('*.blend'))
        glbs = list(project_dir.glob('*.glb'))
        has_scene = bool(blends or glbs)
        blend_path = str(blends[0]) if blends else None
        glb_path = str(glbs[0]) if glbs else None

        prompt = data.get('prompt') or slug.split('__')[0].replace('_', ' ')
        created = data.get('created')
        if not created or not isinstance(created, (int, float)):
            try:
                created = project_dir.stat().st_ctime
            except Exception:
                created = project_dir.stat().st_mtime

        raw_status = data.get('status', 'complete' if has_scene else 'interrupted')
        if raw_status == 'generating':
            status = 'interrupted'
        elif raw_status in ('cancelled', 'stopped'):
            status = 'stopped'
        elif raw_status in ('error', 'failed'):
            status = 'failed'
        elif raw_status == 'complete':
            status = 'complete' if has_scene else 'failed'
        else:
            status = raw_status

        raw_log = data.get('log') or []
        norm_log = self.normalize_log(raw_log)

        # Stamp cumulative duration on continuation turns and calculate active generation duration
        cum_dur = 0.0
        current_sess = []
        for e in norm_log:
            if isinstance(e, dict):
                if e.get('type') == 'continuation':
                    if current_sess:
                        stimes = [float(x['time']) for x in current_sess if isinstance(x, dict) and x.get('time') is not None]
                        selaps = [float(x['elapsed']) for x in current_sess if isinstance(x, dict) and x.get('elapsed') is not None and x.get('elapsed') > 0]
                        sdur = (max(stimes) - min(stimes)) if len(stimes) >= 2 and (0 < max(stimes) - min(stimes) < 7200) else (sum(selaps) if selaps else 0.0)
                        cum_dur += sdur
                        current_sess = []
                    if ('duration' not in e or not e.get('duration')) and cum_dur > 0:
                        e['duration'] = round(cum_dur, 2)
                else:
                    current_sess.append(e)

        if current_sess:
            stimes = [float(x['time']) for x in current_sess if isinstance(x, dict) and x.get('time') is not None]
            selaps = [float(x['elapsed']) for x in current_sess if isinstance(x, dict) and x.get('elapsed') is not None and x.get('elapsed') > 0]
            sdur = (max(stimes) - min(stimes)) if len(stimes) >= 2 and (0 < max(stimes) - min(stimes) < 7200) else (sum(selaps) if selaps else 0.0)
            cum_dur += sdur

        duration = data.get('duration')
        if not isinstance(duration, (int, float)) or duration <= 0 or duration > 14400 or (cum_dur > 0 and abs(duration - cum_dur) > 300):
            duration = round(float(cum_dur or 0.0), 2)
        else:
            duration = round(float(duration or 0.0), 2)

        completed = data.get('completed')
        if not completed or not isinstance(completed, (int, float)):
            if status in ('complete', 'stopped'):
                completed = created + duration

        migrated_data = {
            'prompt': prompt,
            'slug': slug,
            'status': status,
            'created': created,
            'completed': completed,
            'duration': duration,
            'files': data.get('files') or [],
            'has_blend': bool(blend_path),
            'blend_path': blend_path,
            'has_glb': bool(glb_path),
            'glb_path': glb_path,
            'log': norm_log,
            'warnings': data.get('warnings') or []
        }
        if data.get('error'):
            migrated_data['error'] = data['error']

        self.write(project_dir, migrated_data)
        return migrated_data

    def migrate_all(self, active_slug: str | None = None):
        """Scan all project folders on disk and migrate them into the modern schema."""
        if not self.projects_dir.exists():
            return
        for p in self.projects_dir.iterdir():
            if p.is_dir() and not p.name.startswith('.'):
                if active_slug and p.name == active_slug:
                    continue
                try:
                    data = self.read(p)
                    if not data or 'duration' not in data:
                        self.migrate_project(p)
                    elif data.get('status') == 'generating':
                        data['status'] = 'interrupted'
                        self.write(p, data)
                except Exception:
                    pass

    def reconcile_stale_generations(self, active_slug: str | None = None):
        """Clean up any leftover 'generating' status from crashes / restarts on disk."""
        self.migrate_all(active_slug=active_slug)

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
                return json.loads(path.read_text(encoding="utf-8"))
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
            payload = json.dumps(data, default=str, ensure_ascii=False, indent=2)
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
        """
        if is_active:
            return raw_status
        if raw_status == "generating":
            return "interrupted"
        if raw_status in ("cancelled", "stopped"):
            return "stopped"
        if raw_status in ("error", "failed"):
            return "failed"
        if raw_status == "complete":
            return "complete" if has_scene else "failed"
        return raw_status

    # ─────────────────────────────────────────────────────────────────────
    # Records handed to the UI
    # ─────────────────────────────────────────────────────────────────────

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
            data = self.migrate_project(project_dir)

        raw_status = data.get("status", "unknown")
        data["status"] = self.derive_status(raw_status, has_scene, is_active)
        if raw_status == "generating" and not is_active:
            self.update(project_dir, status="interrupted")

        if (raw_status in ("error", "failed") and data["status"] == "complete"
                and data.get("error")):
            data.setdefault("warnings", []).append(
                f"Build raised after producing output: {data.pop('error')}")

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
        if not data:
            data = self.migrate_project(project_dir)

        raw_status = data.get("status", "unknown")
        status = self.derive_status(raw_status, has_scene, is_active)
        prompt = data.get("prompt", "")
        created = data.get("created") or 0.0
        log_count = len(data.get("log", []))
        duration = data.get("duration", 0.0)

        return {
            "slug": project_dir.name,
            "path": str(project_dir),
            "prompt": prompt,
            "status": status,
            "created": float(created),
            "duration": float(duration or 0.0),
            "log_count": log_count,
            "has_scene": has_scene,
            "scene_path": str(scene) if has_scene else None,
            "has_blend": blend_file is not None,
            "blend_path": str(blend_file) if blend_file else None,
            "has_glb": glb_file is not None or (has_scene and str(scene).endswith(".glb")),
            "glb_path": str(glb_file) if glb_file else (str(scene) if has_scene and str(scene).endswith(".glb") else None),
        }

    def list_summaries(self, *, active_slug: str | None = None) -> list[dict]:
        """Every project, newest first (active generating project pinned at top)."""
        if not self.projects_dir.exists():
            return []

        summaries = []
        for p in self.projects_dir.iterdir():
            if p.is_dir() and not p.name.startswith("."):
                try:
                    summaries.append(self.summary(p, active_slug=active_slug))
                except Exception as exc:
                    self._on_error(f"Failed to summarize {p}: {exc}")

        # Active generating project first, then newest created to oldest
        def sort_key(item: dict):
            is_active = bool(active_slug and item.get("slug") == active_slug and item.get("status") == "generating")
            created = float(item.get("created") or 0.0)
            return (1 if is_active else 0, created)

        summaries.sort(key=sort_key, reverse=True)
        return summaries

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
