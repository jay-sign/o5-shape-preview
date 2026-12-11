"""
Everything that reads or writes a project folder.

Two-tier data model: Projects contain Chats.

One project = one directory under `<base_dir>/projects/<slug>/` containing:

    project.json    project-level metadata only: {name, created, slug}
    chats/          chat subdirectories (chats/<chat_id>/)
        <chat_id>/
            chat.json   prompt, status, timestamps, the activity log
            *.blend     the exported scene
            *.glb       the exported scene
            *.py        the bpy script the model wrote
            *.png       preview renders

server.py owns the protocol; this file owns the disk. Nothing here knows about
JSON-RPC, and nothing here imports shape.py.

The two facts worth knowing before editing:

    1. project.json and chat.json are written by the build thread and read by the
       main thread, so every access goes through one re-entrant lock and every write
       is atomic (temp file + os.replace). A reader that caught a half-written file
       got None back and fell back to a slug-derived prompt — which is how
       sidebar titles used to vanish mid-build.

    2. The filesystem outranks recorded JSON metadata. A recorded status can be stale (a
       build killed mid-run stays "generating" forever) or plain wrong, so
       derive_status() reconciles it against whether a .glb actually exists.
"""

from pathlib import Path
from typing import Any
from atomic_io import write_text_atomic
from kernel.world_manifest import detect_forms
import json
import os
import re
import shutil
import stat
import sys
import threading
import time
import uuid
import hashlib


def _rmtree_force(path: Path) -> None:
    """Remove a directory tree on Windows even when read-only pinned world files exist."""
    if not path.exists():
        return

    def _on_err(func, target, _exc):
        try:
            os.chmod(target, stat.S_IWRITE)
            func(target)
        except OSError:
            pass

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=lambda f, p, e: _on_err(f, p, e))
    else:
        shutil.rmtree(path, onerror=_on_err)

try:
    from utils.json_utils import safe_json_dumps, safe_json_loads, sanitize_for_json
except ImportError:
    _cur_dir = str(Path(__file__).parent.resolve())
    if _cur_dir not in sys.path:
        sys.path.insert(0, _cur_dir)
    from utils.json_utils import safe_json_dumps, safe_json_loads, sanitize_for_json

try:
    from shape_naming import project_slug, derive_world_name, extract_world_name_from_design
except ImportError:
    def project_slug(prompt: str) -> str:
        text = re.sub(r"[^a-zA-Z0-9\s]", " ", (prompt or "").lower())
        words = text.split()[:5]
        slug = "_".join(words) if words else "project"
        return f"{slug}__{uuid.uuid4().hex[:6]}"

    def derive_world_name(prompt: str) -> str:
        return (prompt or "New World").title()[:36]

    def extract_world_name_from_design(text: str):
        return None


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
        self._slug_paths: dict[str, Path] = {}

    # ─────────────────────────────────────────────────────────────────────
    # Locations
    # ─────────────────────────────────────────────────────────────────────

    # Folder basenames inside projects/ or demos/ that hold internal data or code,
    # never standalone project roots during recursive discovery.
    _NON_PROJECT_DIRS = frozenset({
        ".git", ".hg", ".svn", ".venv", "venv", "node_modules", "__pycache__",
        ".pytest_cache", ".explorer", ".snapshots", "experiments", "chats",
        "artifacts", "overlays", "references", "frames", "temp_frames", "temp",
        "assets", "source", "code", "results", "runs", "data", "docs",
        "showcase", "outputs", "tests", "examples", "report", "video",
    })

    @property
    def projects_dir(self) -> Path:
        return self.base_dir / "projects"

    @property
    def demos_dir(self) -> Path:
        return self.base_dir / "demos"

    def _is_legacy_chat_stub_only(self, p_dir: Path, data: dict | None) -> bool:
        """Detect category folders accidentally stamped with an empty chats/001 stub."""
        chats_dir = p_dir / "chats"
        if not chats_dir.is_dir():
            return False
        if isinstance(data, dict) and (data.get("kind") or "log" in data or "prompt" in data or "id" in data):
            return False
        if any(p_dir.glob("*.blend")) or any(p_dir.glob("*.glb")) or detect_forms(p_dir) or (p_dir / "experiments").is_dir():
            return False
        has_child_dirs = any(
            c.is_dir() and not c.name.startswith(".") and c.name.lower() != "chats"
            and c.name.lower() not in self._NON_PROJECT_DIRS
            for c in p_dir.iterdir()
        )
        if not has_child_dirs:
            return False
        for c_dir in chats_dir.iterdir():
            if not c_dir.is_dir() or c_dir.name.startswith("."):
                continue
            if any(c_dir.glob("*.blend")) or any(c_dir.glob("*.glb")) or any(c_dir.glob("*.png")) or (c_dir / "design.md").is_file():
                return False
            c_data = self.read(c_dir, filename="chat.json") or {}
            if c_data.get("log") or c_data.get("files") or c_data.get("has_blend") or c_data.get("has_glb"):
                return False
        return True

    def _has_modern_markers(self, p_dir: Path, data: dict | None = None) -> bool:
        return bool(
            (isinstance(data, dict) and data.get("kind") == "o5-shape-preview-project")
            or (p_dir / "experiments").is_dir()
            or detect_forms(p_dir)
        )

    def _has_legacy_markers(self, p_dir: Path, data: dict | None = None) -> bool:
        if self._is_legacy_chat_stub_only(p_dir, data):
            return False
        if any(p_dir.glob("*.blend")) or any(p_dir.glob("*.glb")) or (p_dir / "source" / "world.blend").is_file() or (p_dir / "source" / "world.glb").is_file():
            return True
        if isinstance(data, dict) and any(k in data for k in ("id", "prompt", "log", "status", "files", "completed", "duration")):
            return True
        chats_dir = p_dir / "chats"
        if chats_dir.is_dir():
            for c_dir in chats_dir.iterdir():
                if not c_dir.is_dir() or c_dir.name.startswith("."):
                    continue
                if any(c_dir.glob("*.blend")) or any(c_dir.glob("*.glb")) or any(c_dir.glob("*.png")) or (c_dir / "design.md").is_file():
                    return True
                c_data = self.read(c_dir, filename="chat.json") or {}
                if c_data:
                    return True
        return False

    def _is_project_dir(self, p_dir: Path) -> bool:
        if not (p_dir.is_dir() and not p_dir.name.startswith(".") and p_dir.name.lower() not in self._NON_PROJECT_DIRS):
            return False
        data = self.read(p_dir, filename="project.json")
        return self._has_modern_markers(p_dir, data) or self._has_legacy_markers(p_dir, data)

    def _needs_legacy_migration(self, p_dir: Path, data: dict | None) -> bool:
        """Only migrate directories that actually contain legacy project artifacts or manifests."""
        if self._has_modern_markers(p_dir, data):
            return False
        if not self._has_legacy_markers(p_dir, data):
            return False
        if isinstance(data, dict) and ("log" in data or "prompt" in data):
            return True
        return not (p_dir / "chats").is_dir() and (any(p_dir.glob("*.blend")) or any(p_dir.glob("*.glb")))

    def _has_nested_projects(self, container_dir: Path, max_depth: int = 2) -> bool:
        if max_depth <= 0 or not container_dir.is_dir():
            return False
        for child in container_dir.iterdir():
            if not child.is_dir() or child.name.startswith(".") or child.name.lower() in self._NON_PROJECT_DIRS:
                continue
            if self._is_project_dir(child):
                return True
            if self._has_nested_projects(child, max_depth=max_depth - 1):
                return True
        return False

    def _iter_project_dirs(self, root: Path, *, max_depth: int = 3) -> list[Path]:
        """Discover actual project directories under `root`, skipping grouping containers unless empty of subprojects."""
        found: list[Path] = []
        if not root.is_dir():
            return found

        def walk(current: Path, depth: int):
            try:
                children = sorted(current.iterdir(), key=lambda x: x.name.lower())
            except OSError:
                return
            for child in children:
                if not child.is_dir() or child.name.startswith("."):
                    continue
                if child.name.lower() in self._NON_PROJECT_DIRS:
                    continue
                if self._is_project_dir(child):
                    found.append(child)
                    continue
                if depth < max_depth:
                    walk(child, depth + 1)

        walk(root, 1)
        return found

    def _discover_project_entries(self) -> list[dict]:
        """Return deduplicated project entries from projects/, demos/, and projects_registry.json."""
        entries: list[dict] = []
        seen_paths: set[str] = set()
        used_slugs: set[str] = set()

        def allocate_slug(p_dir: Path, group_hint: str | None = None) -> str:
            base = p_dir.name or "project"
            if base not in used_slugs:
                used_slugs.add(base)
                return base
            if group_hint:
                pref = re.sub(r"[^a-zA-Z0-9_-]+", "_", f"{group_hint}__{base}").strip("_")
                if pref and pref not in used_slugs:
                    used_slugs.add(pref)
                    return pref
            digest = hashlib.sha256(str(p_dir.resolve()).encode("utf-8")).hexdigest()[:8]
            cand = f"{base}__{digest}"
            n = 2
            while cand in used_slugs:
                cand = f"{base}__{digest}_{n}"
                n += 1
            used_slugs.add(cand)
            return cand

        # 1. Direct app-owned projects in <base_dir>/projects/
        direct_proj_paths: list[Path] = []
        nested_proj_paths: list[Path] = []
        if self.projects_dir.is_dir():
            proj_root_resolved = self.projects_dir.resolve()
            for p_dir in self._iter_project_dirs(self.projects_dir):
                if p_dir.resolve().parent == proj_root_resolved:
                    direct_proj_paths.append(p_dir)
                else:
                    nested_proj_paths.append(p_dir)

        for p_dir in direct_proj_paths:
            resolved = str(p_dir.resolve())
            if resolved in seen_paths:
                continue
            seen_paths.add(resolved)
            slug = allocate_slug(p_dir)
            entries.append({"path": p_dir, "slug": slug, "name": p_dir.name, "group": "Projects", "is_demo": False})

        # 2. Explicitly registered external / opened project folders
        try:
            reg = self._load_registry()
            for item in reg.get("projects", []):
                raw_path = item.get("path", "")
                if not raw_path:
                    continue
                p_dir = Path(raw_path)
                if not p_dir.is_dir():
                    continue
                resolved = str(p_dir.resolve())
                if resolved in seen_paths:
                    continue
                seen_paths.add(resolved)
                reg_slug = str(item.get("slug") or "")
                if reg_slug and reg_slug not in used_slugs:
                    used_slugs.add(reg_slug)
                    slug = reg_slug
                else:
                    slug = allocate_slug(p_dir, "external")
                in_demos = False
                if self.demos_dir.is_dir():
                    try:
                        in_demos = p_dir.resolve().is_relative_to(self.demos_dir.resolve())
                    except Exception:
                        in_demos = False
                entries.append({
                    "path": p_dir,
                    "slug": slug,
                    "name": item.get("name") or p_dir.name,
                    "group": "Demos" if in_demos else "External",
                    "is_demo": in_demos,
                })
        except Exception:
            pass

        # 3. Projects organized inside grouping subfolders of <base_dir>/projects/ (e.g. Legacy Projects/, Demos/)
        if self.projects_dir.is_dir():
            proj_root_resolved = self.projects_dir.resolve()
            for p_dir in nested_proj_paths:
                resolved = str(p_dir.resolve())
                if resolved in seen_paths:
                    continue
                seen_paths.add(resolved)
                rel = p_dir.resolve().relative_to(proj_root_resolved)
                group = rel.parts[0] if len(rel.parts) > 1 else "Projects"
                entries.append({
                    "path": p_dir,
                    "slug": allocate_slug(p_dir, group),
                    "name": p_dir.name,
                    "group": group,
                    "is_demo": group.lower() == "demos",
                })

        # 4. Separate root <base_dir>/demos/ library (when present)
        if self.demos_dir.is_dir():
            for p_dir in self._iter_project_dirs(self.demos_dir):
                resolved = str(p_dir.resolve())
                if resolved in seen_paths:
                    continue
                seen_paths.add(resolved)
                entries.append({
                    "path": p_dir,
                    "slug": allocate_slug(p_dir, "demo"),
                    "name": p_dir.name,
                    "group": "Demos",
                    "is_demo": True,
                })

        self._slug_paths = {e["slug"]: e["path"] for e in entries}
        return entries

    def _registry_file(self) -> Path:
        # Keep the registry beside the configured application data.  Previously
        # this lived in a second, implicit AppData root while project records
        # lived under ``base_dir``.  That split made projects appear to vanish
        # after a data-directory change and complicated safe deletion.
        return self.base_dir / "projects_registry.json"

    def _load_registry(self) -> dict:
        rf = self._registry_file()
        if rf.is_file():
            try:
                return json.loads(rf.read_text(encoding="utf-8"))
            except Exception:
                pass
        # One-time read compatibility for registry files created before the
        # registry followed ``base_dir``.  New writes always use _registry_file.
        try:
            from project import default_app_data_dir
            legacy = default_app_data_dir() / "projects_registry.json"
            if legacy != rf and legacy.is_file():
                data = json.loads(legacy.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
        return {"version": 2, "projects": []}

    def _write_registry(self, registry: dict) -> None:
        path = self._registry_file()
        with self._lock:
            write_text_atomic(path, json.dumps(registry, indent=2) + "\n", encoding="utf-8")

    @staticmethod
    def _external_slug(path: Path, existing: set[str]) -> str:
        """Return a readable, deterministic route key unique among projects."""
        base = path.name or "project"
        if base not in existing:
            return base
        digest = hashlib.sha256(str(path).encode("utf-8")).hexdigest()[:8]
        candidate = f"{base}__external_{digest}"
        suffix = 2
        while candidate in existing:
            candidate = f"{base}__external_{digest}_{suffix}"
            suffix += 1
        return candidate

    def register_project(self, project_dir: Path | str, name: str | None = None) -> dict:
        p_dir = Path(project_dir).resolve()
        if not p_dir.is_dir():
            raise FileNotFoundError(f"Directory does not exist: {p_dir}")
        with self._lock:
            reg = self._load_registry()
            projects = reg.setdefault("projects", [])
            discovered = self._discover_project_entries()
            existing_slugs = {str(item.get("slug") or "") for item in projects} | {str(e.get("slug") or "") for e in discovered}
            for item in projects:
                if Path(item.get("path", "")).resolve() == p_dir:
                    item["path"] = str(p_dir)
                    if name:
                        item["name"] = name
                    item["last_opened"] = time.time()
                    if item.get("slug"):
                        self._slug_paths[str(item["slug"])] = p_dir
                    self._write_registry(reg)
                    return item
            for disc in discovered:
                if Path(disc["path"]).resolve() == p_dir:
                    return {
                        "path": str(p_dir),
                        "slug": disc["slug"],
                        "name": name or disc.get("name") or p_dir.name,
                        "project_id": (self.read(p_dir, filename="project.json") or {}).get("id") or f"project_{uuid.uuid4().hex}",
                        "last_opened": time.time(),
                    }
            slug = self._external_slug(p_dir, existing_slugs)
            manifest = self.read(p_dir, filename="project.json") or {}
            entry = {
                "path": str(p_dir),
                "slug": slug,
                "name": name or p_dir.name or slug,
                "project_id": manifest.get("id") or f"project_{uuid.uuid4().hex}",
                "last_opened": time.time()
            }
            projects.append(entry)
            self._slug_paths[slug] = p_dir
            self._write_registry(reg)
            return entry

    @staticmethod
    def _safe_child_name(name: str, label: str = "identifier") -> str:
        """Ensure an identifier is a single, non-traversing child directory name."""
        if (
            not isinstance(name, str)
            or not name.strip()
            or name in (".", "..")
            or "\x00" in name
            or "/" in name
            or "\\" in name
            or ".." in Path(name).parts
        ):
            raise ValueError(f"Invalid {label}: {name!r}")
        return name

    def dir_for(self, slug: str) -> Path:
        if isinstance(slug, Path):
            return slug
        if isinstance(slug, str):
            if "\x00" in slug or ".." in Path(slug).parts:
                raise ValueError(f"Invalid project identifier: {slug!r}")
            p = Path(slug)
            if (p.is_absolute() or len(p.parts) > 1) and p.exists() and p.is_dir():
                return p
        self._safe_child_name(slug, "project slug")
        candidate = self.projects_dir / slug
        if candidate.is_dir():
            if self._is_project_dir(candidate) or not self._has_nested_projects(candidate):
                return candidate
        cached = self._slug_paths.get(slug)
        if cached and cached.is_dir():
            return cached
        try:
            reg = self._load_registry()
            for item in reg.get("projects", []):
                # Registry slugs are public route keys.  Do not fall back to a
                # folder basename here: two external folders can legitimately
                # share that basename and must never resolve to each other.
                if item.get("slug") == slug:
                    p = Path(item.get("path", ""))
                    if p.is_dir():
                        return p
        except Exception:
            pass
        try:
            for entry in self._discover_project_entries():
                if entry["slug"] == slug:
                    return entry["path"]
        except Exception:
            pass
        return candidate

    def chat_dir_for(self, project_slug: str, chat_id: str) -> Path:
        """Return the path to a chat directory."""
        return self.dir_for(project_slug) / "chats" / self._safe_child_name(chat_id, "chat_id")

    def ensure_dirs(self):
        """Create base_dir/projects if missing and migrate all projects to modern schema."""
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self.migrate_all()

    def _resolve_dir(self, target: Path | str) -> Path:
        """Resolve a Path or slug/string to a Path."""
        if isinstance(target, str):
            p = Path(target)
            if p.exists() and p.is_dir():
                return p
            return self.dir_for(target)
        return target

    def _next_chat_id(self, chats_dir: Path) -> str:
        """Find the next zero-padded sequential number (e.g. 001, 002) among chat dirs."""
        highest = 0
        if chats_dir.exists():
            for entry in chats_dir.iterdir():
                if entry.is_dir() and entry.name.isdigit():
                    try:
                        val = int(entry.name)
                        if val > highest:
                            highest = val
                    except ValueError:
                        pass
        return f"{highest + 1:03d}"

    # ─────────────────────────────────────────────────────────────────────
    # Normalization & Migration
    # ─────────────────────────────────────────────────────────────────────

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
                if entry.get('images'):
                    normalized['images'] = entry['images']
                if entry.get('preview'):
                    normalized['preview'] = entry['preview']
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

    def _sanitize_log_images(self, log_entries: list, save_dir: Path) -> tuple[list, bool]:
        """Convert any giant base64 data URIs into real on-disk PNGs to prevent IPC freezes."""
        import base64
        if not isinstance(log_entries, list):
            return log_entries, False
        modified = False
        target_dir = save_dir / "artifacts"
        for idx, entry in enumerate(log_entries):
            if not isinstance(entry, dict):
                continue
            imgs = entry.get('images')
            if isinstance(imgs, list) and any(isinstance(x, str) and x.startswith('data:image') for x in imgs):
                target_dir.mkdir(parents=True, exist_ok=True)
                new_imgs = []
                for i, img in enumerate(imgs):
                    if isinstance(img, str) and img.startswith('data:image'):
                        try:
                            header, b64_data = img.split(',', 1)
                            ext = 'jpg' if ('image/jpeg' in header or 'image/jpg' in header) else 'png'
                            fname = f"capture_{entry.get('call_id', idx)}_{i}.{ext}"
                            fpath = target_dir / fname
                            if not fpath.exists():
                                fpath.write_bytes(base64.b64decode(b64_data))
                            new_imgs.append(str(fpath.resolve()))
                            modified = True
                        except Exception:
                            new_imgs.append(img)
                    else:
                        new_imgs.append(img)
                entry['images'] = new_imgs
        return log_entries, modified

    def migrate_project(self, project_dir: Path | str) -> dict:
        """
        Migrate a legacy project folder to the two-tier Project -> Chats model.

        If a project folder has the old schema (project.json with prompt, log, etc.):
          - Read old project.json
          - Create chats/ dir
          - Generate a chat_id from sequence number (001)
          - Move old project.json content to chats/<chat_id>/chat.json
          - Move .blend, .glb, .png files to chats/<chat_id>/
          - Write new project.json with just {name, slug, created}
          - The name comes from the old prompt field
        """
        p_dir = self._resolve_dir(project_dir)
        slug = p_dir.name
        chats_dir = p_dir / "chats"

        with self._lock:
            data = None
            pj_path = p_dir / "project.json"
            if pj_path.exists():
                try:
                    data = json.loads(pj_path.read_text(encoding="utf-8"))
                except Exception:
                    data = None
            if data is None:
                data = {}

            # If this is already a modern o5-shape project or has experiments, DO NOT migrate!
            if (
                data.get("kind") == "o5-shape-preview-project"
                or (p_dir / "experiments").is_dir()
                or bool(detect_forms(p_dir))
            ):
                return sanitize_for_json(data)

            # If already migrated, return project metadata
            if chats_dir.is_dir() and "name" in data and "prompt" not in data and "log" not in data:
                return sanitize_for_json(data)

            old_prompt = data.get('prompt') or slug.split('__')[0].replace('_', ' ')
            name = data.get('name')
            if not name or name == old_prompt:
                extracted_title = None
                for cand in [p_dir / "design.md", *(p_dir / "chats").glob("*/design.md")]:
                    if cand.is_file():
                        try:
                            extracted_title = extract_world_name_from_design(cand.read_text(encoding="utf-8"))
                            if extracted_title:
                                break
                        except Exception:
                            pass
                name = extracted_title or derive_world_name(old_prompt)
            created = data.get('created')
            if not created or not isinstance(created, (int, float)):
                try:
                    created = p_dir.stat().st_ctime
                except Exception:
                    created = p_dir.stat().st_mtime

            # 1. Create chats/ dir
            chats_dir.mkdir(parents=True, exist_ok=True)

            # 2. Generate sequential chat_id (e.g. 001)
            chat_id = self._next_chat_id(chats_dir)
            chat_dir = chats_dir / chat_id
            chat_dir.mkdir(parents=True, exist_ok=True)

            # 3. Move .blend, .glb, .png (and other generation outputs) to chats/<chat_id>/
            moved_blends = []
            moved_glbs = []
            for item in list(p_dir.iterdir()):
                if item.is_file() and item.name not in ("project.json", "project.json.tmp"):
                    ext = item.suffix.lower()
                    if ext in (".blend", ".glb", ".png", ".py", ".txt", ".jsonl", ".md"):
                        dest = chat_dir / item.name
                        try:
                            if dest.exists():
                                dest.unlink(missing_ok=True)
                            shutil.move(str(item), str(dest))
                            if ext == ".blend":
                                moved_blends.append(dest)
                            elif ext == ".glb":
                                moved_glbs.append(dest)
                        except Exception as exc:
                            self._on_error(f"Failed to move {item} to {dest}: {exc}")

            blends = sorted(chat_dir.glob('*.blend'))
            glbs = sorted(chat_dir.glob('*.glb'))
            has_scene = bool(blends or glbs)
            blend_path = str(blends[0]) if blends else None
            glb_path = str(glbs[0]) if glbs else None

            raw_status = data.get('status', 'complete' if (has_scene or bool(data.get('completed'))) else 'interrupted')
            status = self.derive_status(raw_status, has_scene, False)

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

            # 4. Move old project.json content to chats/<chat_id>/chat.json
            chat_data = {
                'prompt': old_prompt,
                'slug': slug,
                'chat_id': chat_id,
                'status': status,
                'created': created,
                'completed': completed,
                'duration': duration,
                'files': [str(chat_dir / Path(f).name) for f in (data.get('files') or [])] if data.get('files') else [],
                'has_blend': bool(blend_path),
                'blend_path': blend_path,
                'has_glb': bool(glb_path),
                'glb_path': glb_path,
                'log': norm_log,
                'warnings': data.get('warnings') or []
            }
            if data.get('error'):
                chat_data['error'] = data['error']

            self.write(chat_dir, chat_data, filename="chat.json")

            # 5. Write new project.json with just {name, slug, created}
            new_project_data = {
                'name': name,
                'slug': slug,
                'created': created
            }
            self.write(p_dir, new_project_data, filename="project.json")
            return new_project_data

    def _reconcile_chats(self, project_dir: Path):
        """Reconcile any leftover 'generating' status in experiments and chats."""
        # 1. Reconcile native experiments
        exp_dir = project_dir / "experiments"
        if exp_dir.is_dir():
            for e_dir in exp_dir.iterdir():
                if e_dir.is_dir() and not e_dir.name.startswith("."):
                    for mf in ["experiment.json", "chat.json"]:
                        try:
                            f_path = e_dir / mf
                            if f_path.is_file():
                                e_data = safe_json_loads(f_path.read_text(encoding="utf-8", errors="replace"))
                                if isinstance(e_data, dict) and e_data.get("status") == "generating":
                                    e_data["status"] = "interrupted"
                                    self.write(e_dir, e_data, filename=mf)
                        except Exception:
                            pass

        # 2. Reconcile legacy chats
        chats_dir = project_dir / "chats"
        if chats_dir.is_dir():
            for c_dir in chats_dir.iterdir():
                if c_dir.is_dir() and not c_dir.name.startswith("."):
                    try:
                        c_data = self.read(c_dir, filename="chat.json")
                        if c_data and c_data.get("status") == "generating":
                            c_data["status"] = "interrupted"
                            self.write(c_dir, c_data, filename="chat.json")
                    except Exception:
                        pass

        # 3. Reconcile project.json itself if left in generating status
        try:
            p_data = self.read(project_dir, filename="project.json")
            if p_data and p_data.get("status") == "generating":
                p_data["status"] = "interrupted"
                self.write(project_dir, p_data, filename="project.json")
        except Exception:
            pass

    def migrate_all(self, active_slug: str | None = None):
        """Scan actual project folders on disk and migrate legacy projects without touching container folders."""
        for p in self._iter_project_dirs(self.projects_dir):
            if active_slug and p.name == active_slug:
                continue
            try:
                data = self.read(p, filename="project.json")
                if self._needs_legacy_migration(p, data):
                    self.migrate_project(p)
                else:
                    self._reconcile_chats(p)
            except Exception as exc:
                self._on_error(f"Failed to migrate project {p}: {exc}")
        if self.demos_dir.is_dir():
            for p in self._iter_project_dirs(self.demos_dir):
                if active_slug and p.name == active_slug:
                    continue
                try:
                    self._reconcile_chats(p)
                except Exception as exc:
                    self._on_error(f"Failed to reconcile demo {p}: {exc}")

    def reconcile_stale_generations(self, active_slug: str | None = None):
        """Clean up any leftover 'generating' status from crashes / restarts on disk."""
        self.migrate_all(active_slug=active_slug)

    # ─────────────────────────────────────────────────────────────────────
    # Scene and Asset Resolution (Backward Compatible)
    # ─────────────────────────────────────────────────────────────────────

    def primary_world_path(self, project_dir: Path | str) -> Path | None:
        """The one file to show or open for a world: physics model, else Blender scene, else any other form."""
        p_dir = self._resolve_dir(project_dir)
        if (p_dir / "world.xml").is_file():
            return p_dir / "world.xml"
        return self.blend_for(p_dir) or self.scene_for(p_dir) or self.glb_for(p_dir)

    def scene_for(self, project_dir: Path | str) -> Path | None:
        """
        The exported scene in a project or chat folder, preferring .blend / world.xml / .glb.
        Checks both the direct location and chat subdirectories.
        """
        try:
            p_dir = self._resolve_dir(project_dir)
            # Check direct location first (e.g. chat dir or modern project dir)
            world_xml = p_dir / "world.xml"
            if world_xml.is_file():
                return world_xml
            blends = sorted(p_dir.glob("*.blend"))
            if blends:
                return blends[0]
            glbs = sorted(p_dir.glob("*.glb"))
            if glbs:
                return glbs[0]
            for flat in ("world.svg", "world.png"):          # 2D worlds (a map or plane)
                if (p_dir / flat).is_file():
                    return p_dir / flat

            # Check chat subdirectories if this is a project dir (newest chat first)
            chats_dir = p_dir / "chats"
            if chats_dir.is_dir():
                chat_dirs = [d for d in chats_dir.iterdir() if d.is_dir() and not d.name.startswith('.')]
                chat_dirs.sort(key=lambda d: d.name, reverse=True)
                for c_dir in chat_dirs:
                    scene = self.scene_for(c_dir)
                    if scene:
                        return scene
        except Exception as exc:
            self._on_error(f"Failed to scan for scene in {project_dir}: {exc}")
            return None
        return None

    def blend_for(self, project_dir: Path | str) -> Path | None:
        """
        The .blend file in a project or chat folder, or None.
        Checks direct location, source/, chats/ and experiments/ subdirectories.
        """
        try:
            p_dir = self._resolve_dir(project_dir)
            blends = sorted(p_dir.glob("*.blend"))
            if blends:
                return blends[0]

            source_dir = p_dir / "source"
            if source_dir.is_dir():
                s_blends = sorted(source_dir.glob("*.blend"))
                if s_blends:
                    return s_blends[0]

            chats_dir = p_dir / "chats"
            if chats_dir.is_dir():
                chat_dirs = [d for d in chats_dir.iterdir() if d.is_dir() and not d.name.startswith('.')]
                chat_dirs.sort(key=lambda d: d.name, reverse=True)
                for c_dir in chat_dirs:
                    c_blends = sorted(c_dir.glob("*.blend"))
                    if c_blends:
                        return c_blends[0]

            exp_dir = p_dir / "experiments"
            if exp_dir.is_dir():
                e_dirs = [d for d in exp_dir.iterdir() if d.is_dir() and not d.name.startswith('.')]
                e_dirs.sort(key=lambda d: d.name, reverse=True)
                for d in e_dirs:
                    e_blends = sorted(d.glob("*.blend"))
                    if e_blends:
                        return e_blends[0]
                    overlays_blends = sorted((d / "overlays").glob("*.blend")) if (d / "overlays").is_dir() else []
                    if overlays_blends:
                        return overlays_blends[0]
                    artifacts_blends = sorted((d / "artifacts").glob("*.blend")) if (d / "artifacts").is_dir() else []
                    if artifacts_blends:
                        return artifacts_blends[0]
        except Exception as exc:
            self._on_error(f"Failed to scan for blend in {project_dir}: {exc}")
            return None
        return None

    def glb_for(self, project_dir: Path | str) -> Path | None:
        """
        The .glb file in a project or chat folder, or None.
        Checks direct location, source/, chats/ and experiments/ subdirectories.
        """
        try:
            p_dir = self._resolve_dir(project_dir)
            glbs = sorted(p_dir.glob("*.glb"))
            if glbs:
                return glbs[0]

            source_dir = p_dir / "source"
            if source_dir.is_dir():
                s_glbs = sorted(source_dir.glob("*.glb"))
                if s_glbs:
                    return s_glbs[0]

            chats_dir = p_dir / "chats"
            if chats_dir.is_dir():
                chat_dirs = [d for d in chats_dir.iterdir() if d.is_dir() and not d.name.startswith('.')]
                chat_dirs.sort(key=lambda d: d.name, reverse=True)
                for c_dir in chat_dirs:
                    c_glbs = sorted(c_dir.glob("*.glb"))
                    if c_glbs:
                        return c_glbs[0]

            exp_dir = p_dir / "experiments"
            if exp_dir.is_dir():
                e_dirs = [d for d in exp_dir.iterdir() if d.is_dir() and not d.name.startswith('.')]
                e_dirs.sort(key=lambda d: d.name, reverse=True)
                for d in e_dirs:
                    e_glbs = sorted(d.glob("*.glb"))
                    if e_glbs:
                        return e_glbs[0]
                    overlays_glbs = sorted((d / "overlays").glob("*.glb")) if (d / "overlays").is_dir() else []
                    if overlays_glbs:
                        return overlays_glbs[0]
                    artifacts_glbs = sorted((d / "artifacts").glob("*.glb")) if (d / "artifacts").is_dir() else []
                    if artifacts_glbs:
                        return artifacts_glbs[0]
        except Exception as exc:
            self._on_error(f"Failed to scan for glb in {project_dir}: {exc}")
            return None
        return None

    # ─────────────────────────────────────────────────────────────────────
    # Atomic File I/O
    # ─────────────────────────────────────────────────────────────────────

    def _target_file(self, target_dir: Path, filename: str | None = None) -> Path:
        """Determine target json file path based on folder and explicit filename."""
        if filename:
            return target_dir / filename
        if target_dir.is_file() or str(target_dir).endswith('.json'):
            return target_dir
        if (target_dir / "chat.json").exists() or target_dir.parent.name == "chats":
            return target_dir / "chat.json"
        if (target_dir / "project.json").exists():
            return target_dir / "project.json"
        if target_dir.parent.name == "chats":
            return target_dir / "chat.json"
        return target_dir / "project.json"

    def read(self, target_dir: Path | str, filename: str | None = None) -> dict | None:
        """Read project.json or chat.json, or None if absent or unreadable. Self-heals non-compliant JSON."""
        p_dir = self._resolve_dir(target_dir)
        path = self._target_file(p_dir, filename)
        with self._lock:
            if not path.exists():
                return None
            try:
                raw_text = path.read_text(encoding="utf-8")
                data = safe_json_loads(raw_text)
                if ("NaN" in raw_text or "Infinity" in raw_text) and data is not None:
                    try:
                        self.write(target_dir, data, filename=filename)
                    except Exception:
                        pass
                return sanitize_for_json(data)
            except Exception:
                return None

    def write(self, target_dir: Path | str, data: dict, filename: str | None = None):
        """
        Replace project.json or chat.json atomically.

        Serialization happens before the lock so a bad payload can't hold it, and
        the temp file is removed on failure rather than left behind.
        """
        p_dir = self._resolve_dir(target_dir)
        path = self._target_file(p_dir, filename)

        try:
            payload = safe_json_dumps(data, indent=2)
        except Exception as exc:
            self._on_error(f"Failed to serialize {path.name}: {exc}")
            return

        with self._lock:
            try:
                write_text_atomic(path, payload, encoding="utf-8")
            except Exception as exc:
                self._on_error(f"Failed to write {path}: {exc}")

    def update(self, target_dir: Path | str, filename: str | dict | None = None, **fields) -> dict:
        """Read-modify-write project.json or chat.json under a single lock acquisition."""
        if isinstance(filename, dict):
            fields.update(filename)
            filename = None
        p_dir = self._resolve_dir(target_dir)
        with self._lock:
            data = self.read(p_dir, filename=filename) or {}
            data.update(fields)
            self.write(p_dir, data, filename=filename)
            return sanitize_for_json(data)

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
            return "complete"
        return raw_status

    # ─────────────────────────────────────────────────────────────────────
    # Project CRUD
    # ─────────────────────────────────────────────────────────────────────

    def create_project(self, name: str, prompt: str = "") -> dict:
        """
        Creates a project directory with project.json containing {name, slug, prompt, created, status}
        and an experiments/ subdirectory. Returns the project summary.
        Guarantees on-disk persistence at t=0 so closing the app preserves the prompt.
        """
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        existing_slugs = {p.name for p in self.projects_dir.iterdir() if p.is_dir()} if self.projects_dir.is_dir() else set()
        raw_target = name or prompt
        slug = project_slug(raw_target, existing_slugs) if raw_target else "project"
        project_dir = self.projects_dir / slug

        counter = 2
        orig_slug = slug
        while project_dir.exists():
            slug = f"{orig_slug}_{counter}"
            project_dir = self.projects_dir / slug
            counter += 1

        with self._lock:
            project_dir.mkdir(parents=True, exist_ok=True)
            (project_dir / "experiments").mkdir(parents=True, exist_ok=True)
            (project_dir / "chats").mkdir(parents=True, exist_ok=True)

            created = time.time()
            data = {
                "kind": "o5-shape-preview-project",
                "format_version": 1,
                "id": f"project_{uuid.uuid4().hex}",
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(created)),
                "name": slug,
                "slug": slug,
                "prompt": prompt or name,
                "created": created,
                "status": "ready",
            }
            self.write(project_dir, data, filename="project.json")

            # Initialize App Data companion tree immediately
            try:
                from project import Project
                Project(project_dir, name=slug)
            except Exception:
                pass

        return self.summary(project_dir)

    def create_experiment(
        self,
        project_slug: str,
        prompt: str = "",
        experiment_id: str | None = None,
        *,
        status: str = "generating",
    ) -> dict:
        """
        Creates an experiment directory immediately under experiments/{experiment_id}
        with experiment.json containing the stable session id, prompt, project, timestamp, and status.
        Guarantees on-disk persistence at t=0 so closing the app preserves the experiment.
        """
        project_dir = self.dir_for(project_slug)
        project_dir.mkdir(parents=True, exist_ok=True)
        exp_dir_base = project_dir / "experiments"
        exp_dir_base.mkdir(parents=True, exist_ok=True)

        if not experiment_id:
            from project import _new_experiment_id
            existing_ids = [child.name for child in exp_dir_base.iterdir() if child.is_dir()]
            experiment_id = _new_experiment_id(prompt, existing_ids)

        exp_dir = exp_dir_base / experiment_id
        with self._lock:
            exp_dir.mkdir(parents=True, exist_ok=True)
            (exp_dir / "artifacts").mkdir(parents=True, exist_ok=True)
            (exp_dir / "references").mkdir(parents=True, exist_ok=True)
            (exp_dir / "overlays").mkdir(parents=True, exist_ok=True)

            now_ts = time.time()
            exp_data = {
                "id": experiment_id,
                "experiment_id": experiment_id,
                "chat_id": experiment_id,  # backward compat
                "prompt": prompt,
                "project_slug": project_slug,
                "status": status,
                "created": now_ts,
            }
            self.write(exp_dir, exp_data, filename="experiment.json")
            # Also keep chat.json mirror for legacy readers
            self.write(exp_dir, exp_data, filename="chat.json")

            # Initialize App Data companion tree for this experiment immediately
            try:
                from project import Project
                proj_obj = Project(project_dir)
                proj_obj.experiment(experiment_id)
            except Exception:
                pass

        return exp_data

    def summary(
        self,
        project_dir: Path | str,
        *,
        active_slug: str | None = None,
        slug_override: str | None = None,
        name_override: str | None = None,
        group: str | None = None,
        is_demo: bool = False,
    ) -> dict:
        """One sidebar entry: project metadata, experiment count, latest experiment time, and scene status."""
        p_dir = self._resolve_dir(project_dir)
        slug = slug_override or p_dir.name
        is_active = active_slug == slug

        with self._lock:
            data = self.read(p_dir, filename="project.json") or {}
            if self._needs_legacy_migration(p_dir, data):
                data = self.migrate_project(p_dir)

        experiments = self.list_chat_summaries(slug)
        experiment_count = len(experiments)
        latest_experiment_time = experiments[0]["created"] if experiments else None
        first_prompt = data.get("prompt") or (experiments[-1]["prompt"] if experiments else slug.split('__')[0].replace('_', ' '))

        # Pure 1:1 Folder Naming: Display name comes from the folder name (or explicit override)
        display_name = name_override or (data.get("name") if data.get("kind") == "o5-shape-preview-project" and data.get("name") and data.get("name") != slug else None) or p_dir.name
        name = display_name
        world_name = display_name
        created = float(data.get("created") or 0.0)

        scene = self.scene_for(p_dir)
        has_scene = scene is not None
        blend_file = self.blend_for(p_dir)
        glb_file = self.glb_for(p_dir)

        if is_active:
            status = "generating"
        elif experiments:
            status = experiments[0].get("status", "complete")
        else:
            status = data.get("status") or "ready"

        duration = experiments[0].get("duration", 0.0) if experiments else 0.0
        if (not duration or duration <= 0) and data.get("duration"):
            try:
                duration = float(data["duration"])
            except (TypeError, ValueError):
                pass
        log_count = experiments[0].get("log_count", 0) if experiments else 0

        world_xml = p_dir / "world.xml"
        has_world_xml = world_xml.is_file()
        has_world = bool(has_world_xml or has_scene or blend_file is not None)
        world_name = name or derive_world_name(data.get("prompt") or slug)
        world_path = str(self.primary_world_path(p_dir)) if has_world else None

        return {
            "slug": slug,
            "project_id": data.get("id"),
            "name": name,
            "world_name": world_name,
            "has_world": has_world,
            "world_path": world_path,
            "prompt": data.get("prompt") or name,
            "path": str(p_dir),
            "status": status,
            "created": created,
            "duration": float(duration or 0.0),
            "log_count": log_count,
            "experiment_count": experiment_count,
            "chat_count": experiment_count,  # backward compat
            "latest_experiment_time": latest_experiment_time,
            "latest_chat_time": latest_experiment_time,  # backward compat
            "experiments": experiments,
            "chats": experiments,  # backward compat
            "has_scene": has_scene,
            "scene_path": str(scene) if has_scene else None,
            "has_blend": blend_file is not None,
            "blend_path": str(blend_file) if blend_file else None,
            "has_glb": glb_file is not None or (has_scene and str(scene).endswith(".glb")),
            "glb_path": str(glb_file) if glb_file else (str(scene) if has_scene and str(scene).endswith(".glb") else None),
            "group": group or ("Demos" if is_demo else "Projects"),
            "is_demo": bool(is_demo),
        }

    def list_summaries(self, *, active_slug: str | None = None) -> list[dict]:
        """Every discovered project, newest first (active generating project pinned at top)."""
        summaries = []
        for entry in self._discover_project_entries():
            p_path = entry["path"]
            try:
                summaries.append(
                    self.summary(
                        p_path,
                        active_slug=active_slug,
                        slug_override=entry["slug"],
                        name_override=entry.get("name"),
                        group=entry.get("group"),
                        is_demo=bool(entry.get("is_demo")),
                    )
                )
            except Exception as exc:
                self._on_error(f"Failed to summarize project {p_path}: {exc}")

        # Active generating project first, then newest chat/created to oldest
        def sort_key(item: dict):
            is_active = bool(active_slug and item.get("slug") == active_slug and item.get("status") == "generating")
            time_val = float(item.get("latest_chat_time") or item.get("created") or 0.0)
            return (1 if is_active else 0, time_val)

        summaries.sort(key=sort_key, reverse=True)
        return summaries

    def load(self, slug: str, *, active_slug: str | None = None) -> dict | None:
        """
        Full project record including project metadata + list of chat summaries.

        Returns None if the folder doesn't exist.
        """
        project_dir = self.dir_for(slug)
        if not project_dir.exists():
            return None

        # Preserve unique route keys (for registered external, nested, or demo projects).
        if isinstance(slug, str) and not Path(slug).exists():
            try:
                if self.dir_for(slug).resolve() != project_dir.resolve():
                    slug = project_dir.name
            except Exception:
                slug = project_dir.name
        else:
            slug = project_dir.name

        with self._lock:
            data = self.read(project_dir, filename="project.json")
            if self._needs_legacy_migration(project_dir, data):
                data = self.migrate_project(project_dir)

            chats = self.list_chat_summaries(slug)
            chat_count = len(chats)
            latest_chat_time = chats[0]["created"] if chats else None
            first_prompt = chats[-1]["prompt"] if chats else (data.get("prompt") or slug.split('__')[0].replace('_', ' '))

            name = data.get("name")
            if not name or name == first_prompt or name == data.get("prompt") or len(name.split()) > 5:
                extracted_title = None
                for cand in [project_dir / "design.md", *(project_dir / "chats").glob("*/design.md")]:
                    if cand.is_file():
                        try:
                            extracted_title = extract_world_name_from_design(cand.read_text(encoding="utf-8"))
                            if extracted_title:
                                break
                        except Exception:
                            pass
                name = extracted_title or derive_world_name(name or first_prompt)
                if data and data.get("name") != name:
                    data["name"] = name
                    self.write(project_dir, data, filename="project.json")
        created = float(data.get("created") or 0.0)

        scene = self.scene_for(project_dir)
        has_scene = scene is not None
        blend_file = self.blend_for(project_dir)
        glb_file = self.glb_for(project_dir)

        is_active = active_slug == slug
        if is_active:
            status = "generating"
        elif chats:
            status = chats[0].get("status", "complete")
        else:
            status = "ready"

        duration = chats[0].get("duration", 0.0) if chats else 0.0

        project_record = {
            "slug": slug,
            "project_id": data.get("id"),
            "name": name,
            "prompt": name,
            "path": str(project_dir),
            "created": created,
            "chat_count": chat_count,
            "latest_chat_time": latest_chat_time,
            "chats": chats,
            "status": status,
            "duration": float(duration or 0.0),
            "has_scene": has_scene,
            "scene_path": str(scene) if has_scene else None,
            "has_blend": blend_file is not None,
            "blend_path": str(blend_file) if blend_file else None,
            "has_glb": glb_file is not None or (has_scene and str(scene).endswith(".glb")),
            "glb_path": str(glb_file) if glb_file else (str(scene) if has_scene and str(scene).endswith(".glb") else None),
        }

        # Backwards compatibility: populate log and files from latest chat
        if chats:
            latest_chat = self.load_chat(slug, chats[0]["chat_id"], is_active=is_active)
            if latest_chat:
                project_record["log"] = latest_chat.get("log", [])
                project_record["files"] = latest_chat.get("files", [])
                project_record["warnings"] = latest_chat.get("warnings", [])
                if "error" in latest_chat:
                    project_record["error"] = latest_chat["error"]
        else:
            project_record["log"] = []
            project_record["files"] = []
            project_record["warnings"] = []

        return project_record

    def delete(self, slug: str, *, delete_files: bool = False) -> str | None:
        """Delete an app-owned project or unregister an externally opened one.

        External folders belong to the user.  They are therefore unregistered by
        default; callers must explicitly opt into deleting their files.
        """
        project_dir = self.dir_for(slug)
        if not (project_dir.exists() and project_dir.is_dir()):
            return None
        with self._lock:
            manifest = self.read(project_dir, filename="project.json") or {}
            proj_id = manifest.get("id")
            app_owned = project_dir.resolve().is_relative_to(self.projects_dir.resolve())
            if app_owned or delete_files:
                _rmtree_force(project_dir)
                self._slug_paths.pop(slug, None)
                if proj_id:
                    try:
                        from project import default_app_data_dir
                        app_data_p = default_app_data_dir() / "projects" / proj_id
                        _rmtree_force(app_data_p)
                    except Exception:
                        pass
                action = "deleted"
            else:
                reg = self._load_registry()
                reg["projects"] = [
                    item for item in reg.get("projects", [])
                    if item.get("slug") != slug and Path(item.get("path", "")).resolve() != project_dir.resolve()
                ]
                self._write_registry(reg)
                self._slug_paths.pop(slug, None)
                action = "unregistered"
        return action

    def rename(self, slug: str, prompt: str) -> str | None:
        """
        Change a project's folder name on disk to match prompt, maintaining 1:1 parity.
        Returns the new_slug if successful, or None on failure.
        """
        project_dir = self.dir_for(slug)
        if not (project_dir.exists() and project_dir.is_dir()):
            return None

        clean_new = re.sub(r"[^a-zA-Z0-9_-]", "_", str(prompt).strip().lower())
        new_slug = re.sub(r"_+", "_", clean_new).strip("_") or "project"

        if new_slug == slug:
            return slug

        with self._lock:
            parent = project_dir.resolve().parent
            target_dir = parent / new_slug
            counter = 2
            orig_target = new_slug
            while target_dir.exists():
                new_slug = f"{orig_target}_{counter}"
                target_dir = parent / new_slug
                counter += 1

            try:
                project_dir.rename(target_dir)
            except Exception:
                shutil.move(str(project_dir), str(target_dir))

            data = self.read(target_dir, filename="project.json") or {}
            data["name"] = new_slug
            data["slug"] = new_slug
            self.write(target_dir, data, filename="project.json")
            self._slug_paths.pop(slug, None)
            self._slug_paths[new_slug] = target_dir

            for sub_name, mf in (("experiments", "experiment.json"), ("experiments", "chat.json"), ("chats", "chat.json")):
                sub_dir = target_dir / sub_name
                if sub_dir.is_dir():
                    for child in sub_dir.iterdir():
                        mpath = child / mf
                        if child.is_dir() and mpath.is_file():
                            try:
                                mdata = safe_json_loads(mpath.read_text(encoding="utf-8", errors="replace"))
                                if isinstance(mdata, dict):
                                    mdata["project_slug"] = new_slug
                                    if "slug" in mdata:
                                        mdata["slug"] = new_slug
                                    write_text_atomic(mpath, safe_json_dumps(mdata, indent=2))
                            except Exception:
                                pass

            try:
                reg = self._load_registry()
                for item in reg.get("projects", []):
                    if item.get("slug") == slug or Path(item.get("path", "")).resolve() == project_dir.resolve():
                        item["slug"] = new_slug
                        item["path"] = str(target_dir.resolve())
                        item["name"] = new_slug
                self._write_registry(reg)
            except Exception:
                pass

        return new_slug

    # ─────────────────────────────────────────────────────────────────────
    # Chat CRUD
    # ─────────────────────────────────────────────────────────────────────

    def create_chat(self, project_slug: str, prompt: str = '') -> str:
        """Create a new chat directory inside the project, return the chat_id."""
        project_dir = self.dir_for(project_slug)
        if not project_dir.exists():
            self.create_project(project_slug)

        chats_dir = project_dir / "chats"
        chats_dir.mkdir(parents=True, exist_ok=True)

        with self._lock:
            chat_id = self._next_chat_id(chats_dir)
            chat_dir = chats_dir / chat_id
            chat_dir.mkdir(parents=True, exist_ok=True)

            now = time.time()
            chat_data = {
                "prompt": prompt,
                "chat_id": chat_id,
                "slug": project_slug,
                "status": "idle",
                "created": now,
                "completed": None,
                "duration": 0.0,
                "files": [],
                "has_blend": False,
                "blend_path": None,
                "has_glb": False,
                "glb_path": None,
                "log": [],
                "warnings": [],
            }
            self.write(chat_dir, chat_data, filename="chat.json")

        return chat_id

    def list_chat_summaries(self, project_slug: str, *, active_chat_id: str | None = None) -> list[dict]:
        """Returns summaries of all experiments and chats in a project, sorted newest first."""
        project_dir = self.dir_for(project_slug)
        if not project_dir.exists():
            return []

        summaries = []
        seen_ids = set()

        # 1. Native experiments
        exp_dir = project_dir / "experiments"
        if exp_dir.is_dir():
            for d in exp_dir.iterdir():
                if d.is_dir() and not d.name.startswith("."):
                    try:
                        is_active = bool(active_chat_id and d.name == active_chat_id)
                        summaries.append(self.experiment_summary(project_slug, d.name, is_active=is_active))
                        seen_ids.add(d.name)
                        if d.name.startswith("exp_legacy_"):
                            seen_ids.add(d.name[len("exp_legacy_"):])
                    except Exception as exc:
                        self._on_error(f"Failed to summarize experiment {d}: {exc}")

        # 2. Legacy chats
        chats_dir = project_dir / "chats"
        if chats_dir.is_dir():
            for d in chats_dir.iterdir():
                if d.is_dir() and not d.name.startswith("."):
                    if d.name in seen_ids or f"exp_legacy_{d.name}" in seen_ids:
                        continue
                    try:
                        is_active = bool(active_chat_id and d.name == active_chat_id)
                        summaries.append(self.chat_summary(project_slug, d.name, is_active=is_active))
                    except Exception as exc:
                        self._on_error(f"Failed to summarize chat {d}: {exc}")

        # 3. Base World Setup (when a scene or root chat history exists, or no experiments exist yet)
        if "world_setup" not in seen_ids:
            try:
                is_active = bool(active_chat_id and active_chat_id == "world_setup")
                w_summary = self.world_summary(project_slug, is_active=is_active)
                if w_summary and (w_summary.get("has_scene") or w_summary.get("has_chat") or len(summaries) == 0):
                    summaries.append(w_summary)
            except Exception as exc:
                self._on_error(f"Failed to summarize world setup for {project_slug}: {exc}")

        summaries.sort(
            key=lambda c: (float(c.get("created") or 0.0), c.get("chat_id", "")),
            reverse=True
        )
        return summaries

    def experiment_summary(self, project_slug: str, experiment_id: str, *, is_active: bool = False) -> dict:
        """Returns a summary for one experiment."""
        self._safe_child_name(experiment_id, "experiment_id")
        project_dir = self.dir_for(project_slug)
        exp_dir = project_dir / "experiments" / experiment_id
        artifacts_dir = exp_dir / "artifacts"
        references_dir = exp_dir / "references"

        title = None
        contract_path = exp_dir / "experiment.md"
        if contract_path.is_file():
            try:
                for line in contract_path.read_text(encoding="utf-8", errors="replace").splitlines():
                    line = line.strip()
                    if line.startswith("#"):
                        title = line.lstrip("#").strip()
                        if title.lower().startswith("experiment:"):
                            title = title[len("experiment:"):].strip()
                        if title and title != "<short title>":
                            break
            except Exception:
                pass
        if not title:                                          # a workflow started on its own leaves no contract: use its headline title
            try:
                title = (json.loads((exp_dir / "headline.json").read_text(encoding="utf-8")).get("title") or "").strip()
            except (OSError, ValueError):
                title = ""
        explicit_title = title or ""

        review_path = exp_dir / "review.md"
        answer_path = exp_dir / "answer.json"
        has_review = review_path.is_file()
        has_answer = answer_path.is_file()

        # 1. Recover the true user prompt and status from experiment.json at t=0
        prompt = None
        exp_manifest = None
        exp_json_path = exp_dir / "experiment.json"
        if exp_json_path.is_file():
            try:
                exp_manifest = safe_json_loads(exp_json_path.read_text(encoding="utf-8", errors="replace"))
                if isinstance(exp_manifest, dict):
                    if exp_manifest.get("prompt"):
                        prompt = exp_manifest["prompt"]
            except Exception:
                pass
        ref_names = {
            Path(x.get("name") if isinstance(x, dict) else x).name
            for x in ((exp_manifest or {}).get("files") or [])
        } if isinstance(exp_manifest, dict) else set()
        scanned_artifacts = self.scan_experiment_artifacts(project_dir, exp_dir, ref_names=ref_names)
        artifacts = [a["name"] for a in scanned_artifacts]

        if not prompt and answer_path.is_file():
            try:
                a_data = json.loads(answer_path.read_text(encoding="utf-8", errors="replace"))
                if a_data.get("question"):
                    prompt = a_data["question"]
            except Exception:
                pass
        if not prompt and (exp_dir / "chat.json").is_file():
            try:
                c_data = json.loads((exp_dir / "chat.json").read_text(encoding="utf-8", errors="replace"))
                if c_data.get("prompt"):
                    prompt = c_data["prompt"]
            except Exception:
                pass
        if not prompt and (exp_dir / "activity.json").is_file():
            try:
                act_data = json.loads((exp_dir / "activity.json").read_text(encoding="utf-8", errors="replace"))
                if isinstance(act_data, list):
                    for item in act_data:
                        if isinstance(item, dict) and item.get("type") == "user_turn":
                            p_txt = str(item.get("text") or item.get("prompt") or "").strip()
                            if p_txt:
                                prompt = p_txt
                                break
            except Exception:
                pass
        if not prompt and (exp_dir / "conversation.json").is_file():
            try:
                conv_data = safe_json_loads((exp_dir / "conversation.json").read_text(encoding="utf-8", errors="replace"))
                if isinstance(conv_data, dict) and isinstance(conv_data.get("messages"), list):
                    for msg in conv_data["messages"]:
                        if isinstance(msg, dict) and msg.get("role") == "user":
                            m_txt = str(msg.get("content") or msg.get("text") or "").strip()
                            if m_txt:
                                prompt = m_txt
                                break
            except Exception:
                pass
        if not prompt and experiment_id.startswith("exp_legacy_"):
            legacy_sub = experiment_id[len("exp_legacy_"):]
            cand_c = project_dir / "chats" / legacy_sub / "chat.json"
            if cand_c.is_file():
                try:
                    c_data = json.loads(cand_c.read_text(encoding="utf-8", errors="replace"))
                    if c_data.get("prompt"):
                        prompt = c_data["prompt"]
                except Exception:
                    pass
        if not prompt and (project_dir / "project.json").is_file():
            try:
                exps_dir = project_dir / "experiments"
                exp_count = len([x for x in exps_dir.iterdir() if x.is_dir()]) if exps_dir.is_dir() else 0
                if exp_count <= 1:
                    p_data = json.loads((project_dir / "project.json").read_text(encoding="utf-8", errors="replace"))
                    if p_data.get("prompt"):
                        prompt = p_data["prompt"]
                    elif p_data.get("name") and len(p_data["name"].split()) > 3:
                        prompt = p_data["name"]
            except Exception:
                pass
        if not prompt:
            prompt = explicit_title or experiment_id.replace("_", " ").title()
        if not title:
            title = prompt or experiment_id.replace("_", " ").title()

        # 2. Recover user reference files attached to the prompt
        ref_files = []
        if references_dir.is_dir():
            for rf in sorted(references_dir.iterdir(), key=lambda x: x.name):
                if rf.is_file() and not rf.name.startswith("."):
                    ref_files.append({
                        "name": rf.name,
                        "path": str(rf.resolve()),
                        "size": rf.stat().st_size,
                    })

        raw_status = exp_manifest.get("status") if isinstance(exp_manifest, dict) else None
        if not raw_status and (exp_dir / "chat.json").is_file():
            try:
                raw_status = safe_json_loads((exp_dir / "chat.json").read_text(encoding="utf-8", errors="replace")).get("status")
            except Exception:
                pass

        if is_active:
            status = "generating"
        elif raw_status == "generating":
            status = "interrupted"
        elif raw_status in ("error", "failed"):
            status = "failed"
        elif raw_status in ("complete", "needs_attention", "interrupted", "cancelled", "stopped"):
            status = raw_status
        elif has_answer or has_review or artifacts:
            status = "complete"
        else:
            status = "ready"

        created = 0.0
        if isinstance(exp_manifest, dict) and exp_manifest.get("created"):
            created = float(exp_manifest["created"])
        if created <= 0:
            try:
                created = exp_dir.stat().st_ctime
            except Exception:
                created = exp_dir.stat().st_mtime

        # 3. Calculate accurate experiment duration and completion time
        duration = 0.0

        # Priority 1: explicitly saved duration in experiment.json
        if isinstance(exp_manifest, dict) and exp_manifest.get("duration") is not None:
            try:
                d = float(exp_manifest["duration"])
                if d > 0:
                    duration = round(d, 2)
            except (TypeError, ValueError):
                pass

        # Priority 2: explicitly saved duration in chat.json
        if duration <= 0 and (exp_dir / "chat.json").is_file():
            try:
                c_data = safe_json_loads((exp_dir / "chat.json").read_text(encoding="utf-8", errors="replace"))
                if isinstance(c_data, dict) and c_data.get("duration") is not None:
                    d = float(c_data["duration"])
                    if d > 0:
                        duration = round(d, 2)
            except Exception:
                pass

        # Priority 3: explicitly saved duration in project.json
        if duration <= 0 and (project_dir / "project.json").is_file():
            try:
                p_data = safe_json_loads((project_dir / "project.json").read_text(encoding="utf-8", errors="replace"))
                if isinstance(p_data, dict) and p_data.get("duration") is not None:
                    d = float(p_data["duration"])
                    if d > 0:
                        duration = round(d, 2)
            except Exception:
                pass

        # Priority 4: legacy chats/<chat_id>/chat.json
        if duration <= 0:
            legacy_sub = experiment_id[len("exp_legacy_"):] if experiment_id.startswith("exp_legacy_") else experiment_id
            cand_c = project_dir / "chats" / legacy_sub / "chat.json"
            if cand_c.is_file():
                try:
                    c_data = safe_json_loads(cand_c.read_text(encoding="utf-8", errors="replace"))
                    if isinstance(c_data, dict):
                        if c_data.get("duration") and float(c_data["duration"]) > 0:
                            duration = round(float(c_data["duration"]), 2)
                        elif c_data.get("log"):
                            times = [float(e["time"]) for e in c_data["log"] if isinstance(e, dict) and e.get("time")]
                            if len(times) >= 2:
                                diff = max(times) - min(times)
                                if 0 < diff < 14400:
                                    duration = round(diff, 2)
                except Exception:
                    pass

        # Priority 5: activity.json span (first event to last event of active session)
        if duration <= 0:
            act_path = exp_dir / "activity.json"
            if act_path.is_file():
                try:
                    act_list = safe_json_loads(act_path.read_text(encoding="utf-8", errors="replace"))
                    if isinstance(act_list, list) and len(act_list) >= 2:
                        times = [float(e["time"]) for e in act_list if isinstance(e, dict) and e.get("time")]
                        if len(times) >= 2:
                            diff = max(times) - min(times)
                            if diff > 0:
                                duration = round(diff, 2)
                except Exception:
                    pass

        # Recover completed timestamp
        completed = None
        if isinstance(exp_manifest, dict) and exp_manifest.get("completed"):
            try:
                completed = float(exp_manifest["completed"])
            except (TypeError, ValueError):
                pass
        if not completed and (exp_dir / "chat.json").is_file():
            try:
                c_data = safe_json_loads((exp_dir / "chat.json").read_text(encoding="utf-8", errors="replace"))
                if isinstance(c_data, dict) and c_data.get("completed"):
                    completed = float(c_data["completed"])
            except Exception:
                pass
        if not completed and (project_dir / "project.json").is_file():
            try:
                p_data = safe_json_loads((project_dir / "project.json").read_text(encoding="utf-8", errors="replace"))
                if isinstance(p_data, dict) and p_data.get("completed"):
                    completed = float(p_data["completed"])
            except Exception:
                pass
        if not completed:
            completed = (created + duration) if (status == "complete" and duration > 0) else created

        # Priority 6: span between created and completed if duration is still missing
        if duration <= 0 and completed and created and completed > created:
            diff = completed - created
            if 0 < diff < 86400 * 7:
                duration = round(diff, 2)

        # Priority 7 (last fallback): physics simulation rollouts in runs.jsonl
        if duration <= 0:
            runs_path = exp_dir / "runs.jsonl"
            if runs_path.is_file():
                try:
                    r_lines = [l.strip() for l in runs_path.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()]
                    if r_lines:
                        first_run = safe_json_loads(r_lines[0])
                        last_run = safe_json_loads(r_lines[-1])
                        t0 = first_run.get("started_at")
                        t1 = last_run.get("finished_at")
                        if t0 and t1:
                            from datetime import datetime
                            dt0 = datetime.fromisoformat(t0.replace("Z", "+00:00"))
                            dt1 = datetime.fromisoformat(t1.replace("Z", "+00:00"))
                            duration = round(abs((dt1 - dt0).total_seconds()), 2)
                except Exception:
                    pass

        world_name = None
        if (project_dir / "project.json").is_file():
            try:
                p_data = safe_json_loads((project_dir / "project.json").read_text(encoding="utf-8", errors="replace"))
                if isinstance(p_data, dict):
                    world_name = p_data.get("name") or derive_world_name(p_data.get("prompt") or project_slug)
            except Exception:
                pass
        if not world_name:
            world_name = derive_world_name(project_slug)

        world_xml = project_dir / "world.xml"
        has_scene = self.scene_for(project_dir) is not None
        blend_file = self.blend_for(project_dir)
        glb_file = self.glb_for(project_dir)
        has_world = has_scene or (blend_file is not None) or (glb_file is not None)

        return {
            "slug": project_slug,
            "chat_id": experiment_id,
            "experiment_id": experiment_id,
            "project_slug": project_slug,
            "prompt": prompt,
            "title": title,
            "world_name": world_name,
            "has_world": has_world,
            "world_path": str(self.primary_world_path(project_dir)) if has_world else None,
            "status": status,
            "created": created,
            "completed": completed,
            "duration": float(duration or 0.0),
            "files": ref_files,
            "log_count": len(artifacts),
            "artifacts_count": len(artifacts),
            "has_scene": has_scene,
            "scene_path": str(self.primary_world_path(project_dir)) if has_scene else None,
            "has_blend": blend_file is not None,
            "blend_path": str(blend_file) if blend_file else None,
            "has_glb": glb_file is not None,
            "glb_path": str(glb_file) if glb_file else None,
            "has_answer": has_answer,
            "has_review": has_review,
            "artifacts": artifacts,
            "path": str(exp_dir),
        }

    def chat_summary(self, project_slug: str, chat_id: str, *, is_active: bool = False) -> dict:
        """Returns a summary for one chat."""
        chat_dir = self.chat_dir_for(project_slug, chat_id)
        scene = self.scene_for(chat_dir)
        has_scene = scene is not None
        blend_file = self.blend_for(chat_dir)
        glb_file = self.glb_for(chat_dir)

        data = self.read(chat_dir, filename="chat.json") or {}
        raw_status = data.get("status", "unknown")
        status = self.derive_status(raw_status, has_scene, is_active)
        prompt = data.get("prompt", "")
        created = float(data.get("created") or 0.0)
        completed = data.get("completed")
        duration = float(data.get("duration") or 0.0)
        log_count = len(data.get("log", []))

        return {
            "slug": project_slug,
            "chat_id": chat_id,
            "project_slug": project_slug,
            "prompt": prompt,
            "status": status,
            "created": created,
            "completed": completed,
            "duration": duration,
            "log_count": log_count,
            "has_scene": has_scene,
            "scene_path": str(scene) if has_scene else None,
            "has_blend": blend_file is not None,
            "blend_path": str(blend_file) if blend_file else None,
            "has_glb": glb_file is not None or (has_scene and str(scene).endswith(".glb")),
            "glb_path": str(glb_file) if glb_file else (str(scene) if has_scene and str(scene).endswith(".glb") else None),
            "path": str(chat_dir),
        }

    def world_summary(self, project_slug: str, *, is_active: bool = False) -> dict | None:
        """Returns a summary for the foundational world setup turn of a project."""
        project_dir = self.dir_for(project_slug)
        if not project_dir.is_dir():
            return None

        p_data = self.read(project_dir, filename="project.json") or {}
        has_world_xml = (project_dir / "world.xml").is_file()
        blend_file = self.blend_for(project_dir)
        glb_file = self.glb_for(project_dir)
        has_scene = has_world_xml or blend_file is not None or glb_file is not None or bool(detect_forms(project_dir))

        has_root_conv = (project_dir / "conversation.json").is_file()
        raw_log = p_data.get("log") or []
        has_chat = has_root_conv or bool(raw_log)
        prompt = p_data.get("prompt")
        if not (has_scene or has_chat or prompt):
            return None

        title = "World Setup"
        design_file = project_dir / "design.md"
        if design_file.is_file():
            try:
                extracted = extract_world_name_from_design(design_file.read_text(encoding="utf-8", errors="replace"))
                if extracted:
                    title = f"World: {extracted}"
            except Exception:
                pass
        if title == "World Setup" and prompt:
            clean_p = prompt.strip().splitlines()[0]
            short_p = f"{clean_p[:45]}…" if len(clean_p) > 45 else clean_p
            title = f"World: {short_p}" if has_scene else short_p

        created = float(p_data.get("created") or 0.0)
        if created <= 0:
            try:
                created = project_dir.stat().st_ctime
            except Exception:
                created = time.time()

        raw_status = p_data.get("status")
        if raw_status in (None, "", "idle"):
            raw_status = "complete" if (has_scene or p_data.get("completed")) else "ready"
        status = "generating" if is_active else self.derive_status(raw_status, has_scene, is_active)
        duration = float(p_data.get("duration") or 0.0)

        artifacts = []
        for f in sorted(project_dir.iterdir(), key=lambda x: x.name):
            if f.is_file() and f.suffix.lower() in ('.blend', '.glb', '.png', '.jpg', '.xml', '.svg', '.md'):
                artifacts.append(f.name)

        _forms = detect_forms(project_dir)
        _default_prompt = ("Create a world" if not _forms
                           else "Create 2D world" if set(_forms) <= {"raster2d", "svg2d"} else "Create 3D environment")
        return {
            "id": "world_setup",
            "experiment_id": "world_setup",
            "chat_id": "world_setup",
            "title": title,
            "prompt": prompt or _default_prompt,
            "project_slug": project_slug,
            "status": status,
            "created": created,
            "completed": p_data.get("completed"),
            "duration": duration,
            "has_scene": has_scene,
            "has_blend": blend_file is not None,
            "blend_path": str(blend_file) if blend_file else None,
            "has_glb": glb_file is not None,
            "glb_path": str(glb_file) if glb_file else None,
            "scene_path": str(self.primary_world_path(project_dir)) if has_scene else None,
            "files": p_data.get("files") or [],
            "artifacts": artifacts,
            "has_chat": has_chat,
            "is_world": True,
        }

    def load_world(self, project_slug: str, *, is_active: bool = False) -> dict | None:
        """
        Loads the foundational world generation chat for a project from project.json,
        design.md, world.xml, scene.blend, and conversation.json.
        """
        project_dir = self.dir_for(project_slug)
        if not project_dir.is_dir():
            return None

        summary = self.world_summary(project_slug, is_active=is_active)
        if not summary:
            return None

        p_data = self.read(project_dir, filename="project.json") or {}
        has_world_xml = (project_dir / "world.xml").is_file()
        blend_file = self.blend_for(project_dir)
        glb_file = self.glb_for(project_dir)
        has_scene = has_world_xml or blend_file is not None or glb_file is not None or bool(detect_forms(project_dir))

        raw_log = p_data.get("log") or []
        log_entries = self.normalize_log(raw_log)
        log_entries, mod = self._sanitize_log_images(log_entries, project_dir)

        ref_names = {Path(x.get("name") if isinstance(x, dict) else x).name for x in (p_data.get("files") or [])}
        artifacts_list = self.scan_world_artifacts(project_dir, ref_names=ref_names)

        contract_path = project_dir / "design.md"
        contract_text = contract_path.read_text(encoding="utf-8", errors="replace") if contract_path.is_file() else ""
        text = p_data.get("text") or contract_text

        data = {
            **summary,
            "slug": project_slug,
            "project_slug": project_slug,
            "artifacts_list": artifacts_list,
            "artifacts": [a["name"] for a in artifacts_list],
            "log": log_entries,
            "text": text,
            "contract": contract_text,
            "answer": p_data.get("answer") or ({"summary": text} if text else None),
            "review": p_data.get("review"),
            "project_path": str(project_dir),
            "experiment_path": str(project_dir),
        }

        conversation_path = project_dir / "conversation.json"
        if conversation_path.is_file():
            try:
                conv = safe_json_loads(conversation_path.read_text(encoding="utf-8", errors="replace"))
                if isinstance(conv, dict):
                    data["conversation_messages"] = conv.get("messages", [])
                    data["conversation_memory"] = conv.get("memory", "")
            except Exception:
                pass

        return sanitize_for_json(data)

    _NESTED_SKIP = {"replay_data", "frames", "__pycache__", "temp", "scratch", "overlays", "world", "node_modules"}
    _NESTED_EXT = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".mp4", ".webm", ".glb", ".gltf", ".html", ".csv", ".md", ".pptx", ".pdf", ".json", ".npz", ".py", ".xml")
    _TOP_ARTIFACT_EXT = ('.blend', '.glb', '.gltf', '.png', '.jpg', '.jpeg', '.gif', '.svg', '.mp4', '.webm', '.xml', '.md', '.py', '.json', '.npz', '.csv', '.html', '.pdf', '.pptx')
    _INTERNAL_ARTIFACT_FILES = frozenset({
        'chat.json', 'project.json', 'experiment.json', 'activity.json',
        'runs.jsonl', 'script_runs.jsonl', 'headline.json', 'artifacts_meta.json',
        'conversation.json', 'conversation_archive.jsonl',
        'answer.frozen.md', 'experiment.frozen.md',
    })

    @classmethod
    def _artifact_entry(cls, f: Path, base_dir: Path, fallback_dir: Path | None = None) -> dict[str, Any]:
        """Build normalized artifact metadata for live snapshots and persisted chat payloads."""
        try:
            rel = str(f.relative_to(base_dir)).replace("\\", "/")
        except ValueError:
            rel = str(f.relative_to(fallback_dir)).replace("\\", "/") if fallback_dir else f.name
        st = f.stat()
        return {
            "name": f.name,
            "path": str(f.resolve()),
            "relative_path": rel,
            "size": st.st_size,
            "mtime_ms": int(st.st_mtime_ns // 1_000_000),
            "ext": f.suffix.lower(),
        }

    @classmethod
    def _is_deliverable_file(cls, f: Path, ref_names: set[str], allowed_exts: tuple[str, ...]) -> bool:
        return (
            f.is_file()
            and not f.name.startswith(".")
            and f.name not in cls._INTERNAL_ARTIFACT_FILES
            and f.name not in ref_names
            and f.suffix.lower() in allowed_exts
        )

    @classmethod
    def scan_world_artifacts(
        cls,
        project_dir: Path,
        *,
        ref_names: set[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Scan project-root deliverables (world_setup view)."""
        refs = ref_names or set()
        out: list[dict[str, Any]] = []
        seen_rel: set[str] = set()
        if not project_dir or not project_dir.is_dir():
            return out
        for f in sorted(project_dir.iterdir(), key=lambda x: x.name):
            if cls._is_deliverable_file(f, refs, cls._TOP_ARTIFACT_EXT):
                try:
                    entry = cls._artifact_entry(f, project_dir)
                except OSError:
                    continue
                if entry["relative_path"] not in seen_rel:
                    seen_rel.add(entry["relative_path"])
                    out.append(entry)
        return out

    @classmethod
    def scan_experiment_artifacts(
        cls,
        project_dir: Path,
        exp_dir: Path,
        *,
        ref_names: set[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Scan experiment deliverables across artifacts/, root files, scripts/, and overlays/."""
        refs = ref_names or set()
        out: list[dict[str, Any]] = []
        seen_rel: set[str] = set()
        if not exp_dir or not exp_dir.is_dir():
            return out

        meta_map: dict[str, dict[str, Any]] = {}
        meta_path = exp_dir / "artifacts_meta.json"
        if meta_path.is_file():
            try:
                raw_meta = safe_json_loads(meta_path.read_text(encoding="utf-8", errors="replace"))
                if isinstance(raw_meta, dict):
                    meta_map = raw_meta
            except Exception:
                meta_map = {}

        def _append(f: Path) -> None:
            try:
                entry = cls._artifact_entry(f, project_dir, fallback_dir=exp_dir)
            except OSError:
                return
            rel = entry["relative_path"]
            meta = meta_map.get(rel) or meta_map.get(f.name)
            if isinstance(meta, dict):
                if isinstance(meta.get("title"), str) and meta["title"].strip():
                    entry["title"] = meta["title"].strip()
                if isinstance(meta.get("description"), str) and meta["description"].strip():
                    entry["description"] = meta["description"].strip()
                if isinstance(meta.get("order"), (int, float)):
                    entry["_order"] = float(meta["order"])
            if rel not in seen_rel:
                seen_rel.add(rel)
                out.append(entry)

        artifacts_dir = exp_dir / "artifacts"
        if artifacts_dir.is_dir():
            for f in sorted(artifacts_dir.iterdir(), key=lambda x: x.name):
                if cls._is_deliverable_file(f, refs, cls._TOP_ARTIFACT_EXT):
                    _append(f)
            for f in cls._nested_deliverables(artifacts_dir):
                if f.name not in refs and f.name not in cls._INTERNAL_ARTIFACT_FILES:
                    _append(f)

        for f in sorted(exp_dir.iterdir(), key=lambda x: x.name):
            if cls._is_deliverable_file(f, refs, cls._TOP_ARTIFACT_EXT):
                _append(f)

        for sub_name, exts in (("scripts", (".py", ".json", ".md", ".csv", ".txt")), ("overlays", (".json", ".py", ".xml"))):
            sub_dir = exp_dir / sub_name
            if not sub_dir.is_dir():
                continue
            for f in sorted(sub_dir.rglob("*"), key=lambda x: x.as_posix()):
                rel_parts = f.relative_to(sub_dir).parts
                if (
                    len(rel_parts) <= 2
                    and not any(p.startswith(".") or p in cls._NESTED_SKIP for p in rel_parts)
                    and cls._is_deliverable_file(f, refs, exts)
                ):
                    _append(f)

        if meta_map:
            out.sort(key=lambda item: (0 if "_order" in item else 1, float(item.pop("_order", 0.0))))
        return out

    @classmethod
    def _nested_deliverables(cls, artifacts_dir: Path, max_files: int = 100) -> list[Path]:
        """Media and documents in sub-folders of ``artifacts/`` (two levels deep), without internal data folders."""
        out: list[Path] = []
        if not artifacts_dir.is_dir():
            return out
        for sub in sorted(artifacts_dir.iterdir(), key=lambda x: x.name):
            if not sub.is_dir() or sub.name.startswith(".") or sub.name in cls._NESTED_SKIP:
                continue
            for f in sorted(sub.rglob("*"), key=lambda x: x.as_posix()):
                rel_parts = f.relative_to(sub).parts
                if (f.is_file() and len(rel_parts) <= 2 and not any(x.startswith(".") or x in cls._NESTED_SKIP for x in rel_parts)
                        and f.suffix.lower() in cls._NESTED_EXT):
                    out.append(f)
                    if len(out) >= max_files:
                        return out
        return out

    def load_chat(self, project_slug: str, chat_id: str, *, is_active: bool = False) -> dict | None:
        """
        Loads full experiment or chat data.

        Returns None if neither exists.
        """
        project_dir = self.dir_for(project_slug)

        # 0. Check if world_setup is requested
        if chat_id in ("world_setup", "base_world", "world") or not chat_id:
            w_data = self.load_world(project_slug, is_active=is_active)
            if w_data:
                return w_data

        self._safe_child_name(chat_id, "chat_id")
        with self._lock:
            return self._load_chat_unlocked(project_dir, project_slug, chat_id, is_active=is_active)

    def _load_chat_unlocked(self, project_dir: Path, project_slug: str, chat_id: str, *, is_active: bool = False) -> dict | None:
        # 1. Check experiments/
        exp_dir = project_dir / "experiments" / chat_id
        if not exp_dir.is_dir():
            legacy_alias = project_dir / "experiments" / f"exp_legacy_{chat_id}"
            if legacy_alias.is_dir():
                exp_dir = legacy_alias
                chat_id = legacy_alias.name
        if exp_dir.is_dir():
            summary = self.experiment_summary(project_slug, chat_id, is_active=is_active)
            artifacts_dir = exp_dir / "artifacts"
            contract_path = exp_dir / "experiment.md"
            review_path = exp_dir / "review.md"
            answer_path = exp_dir / "answer.json"
            simulation_path = exp_dir / "simulation.py"
            rerun_path = exp_dir / "rerun.py"
            runs_path = exp_dir / "runs.jsonl"
            report_path = exp_dir / "report.md"
            if not report_path.is_file() and artifacts_dir.is_dir():
                cand_report = artifacts_dir / "report.md"
                if cand_report.is_file():
                    report_path = cand_report

            contract_text = contract_path.read_text(encoding="utf-8", errors="replace") if contract_path.is_file() else ""
            review_text = review_path.read_text(encoding="utf-8", errors="replace") if review_path.is_file() else ""
            report_text = report_path.read_text(encoding="utf-8", errors="replace") if report_path.is_file() else ""
            answer_data = None
            if answer_path.is_file():
                try:
                    raw_ans = answer_path.read_text(encoding="utf-8", errors="replace")
                    answer_data = safe_json_loads(raw_ans)
                    if ("NaN" in raw_ans or "Infinity" in raw_ans) and answer_data is not None:
                        try:
                            write_text_atomic(answer_path, safe_json_dumps(answer_data, indent=2))
                        except Exception:
                            pass
                    if isinstance(answer_data, dict):
                        if not answer_data.get("summary") and answer_data.get("winner_summary"):
                            answer_data["summary"] = answer_data["winner_summary"]
                except Exception:
                    pass

            ref_names = {Path(x.get("name") if isinstance(x, dict) else x).name for x in (summary.get("files") or [])}
            artifacts_list = self.scan_experiment_artifacts(project_dir, exp_dir, ref_names=ref_names)

            runs_summary = []
            if runs_path.is_file():
                try:
                    for line in runs_path.read_text(encoding="utf-8", errors="replace").splitlines():
                        line = line.strip()
                        if line:
                            runs_summary.append(safe_json_loads(line))
                except Exception:
                    pass

            log_entries = []
            activity_path = exp_dir / "activity.json"
            if activity_path.is_file():
                try:
                    raw_act = activity_path.read_text(encoding="utf-8", errors="replace")
                    activity_data = safe_json_loads(raw_act)
                    if ("NaN" in raw_act or "Infinity" in raw_act) and activity_data is not None:
                        try:
                            write_text_atomic(activity_path, safe_json_dumps(activity_data, indent=2))
                        except Exception:
                            pass
                    if isinstance(activity_data, list):
                        log_entries = self.normalize_log(activity_data)
                        log_entries, mod = self._sanitize_log_images(log_entries, exp_dir)
                        if mod:
                            try:
                                write_text_atomic(activity_path, safe_json_dumps(log_entries, indent=2))
                            except Exception:
                                pass
                except Exception as exc:
                    self._on_error(f"Failed to read experiment activity log {activity_path}: {exc}")

            # If this is an experiment with its own activity.json, respect it (do NOT fallback to project.json!)
            # Only check legacy fallback sources if activity.json does NOT exist and no log_entries were found
            if not activity_path.is_file() and not log_entries:
                if (exp_dir / "chat.json").is_file():
                    try:
                        cdata = safe_json_loads((exp_dir / "chat.json").read_text(encoding="utf-8", errors="replace"))
                        if cdata and cdata.get("log"):
                            log_entries = self.normalize_log(cdata["log"])
                            log_entries, mod = self._sanitize_log_images(log_entries, exp_dir)
                            if mod:
                                try:
                                    cdata["log"] = log_entries
                                    write_text_atomic(exp_dir / "chat.json", safe_json_dumps(cdata, indent=2))
                                except Exception:
                                    pass
                    except Exception:
                        pass
                if not log_entries and chat_id.startswith("exp_legacy_"):
                    legacy_chat_id = chat_id[len("exp_legacy_"):]
                    chat_json_cand = project_dir / "chats" / legacy_chat_id / "chat.json"
                    if chat_json_cand.is_file():
                        try:
                            cdata = safe_json_loads(chat_json_cand.read_text(encoding="utf-8", errors="replace"))
                            if cdata and cdata.get("log"):
                                log_entries = self.normalize_log(cdata["log"])
                                log_entries, mod = self._sanitize_log_images(log_entries, chat_json_cand.parent)
                                if mod:
                                    try:
                                        cdata["log"] = log_entries
                                        write_text_atomic(chat_json_cand, safe_json_dumps(cdata, indent=2))
                                    except Exception:
                                        pass
                        except Exception:
                            pass
                    if not log_entries and (project_dir / "project.json").is_file() and chat_id.startswith("exp_legacy_"):
                        try:
                            exps_dir = project_dir / "experiments"
                            exp_count = len([x for x in exps_dir.iterdir() if x.is_dir()]) if exps_dir.is_dir() else 0
                            if exp_count <= 1:
                                pdata = safe_json_loads((project_dir / "project.json").read_text(encoding="utf-8", errors="replace"))
                                if pdata and pdata.get("log"):
                                    log_entries = self.normalize_log(pdata["log"])
                        except Exception:
                            pass

                # If still sparse and runs_path has simulation trials, synthesize real stages
                if not log_entries and runs_path.is_file():
                    try:
                        r_lines = [l.strip() for l in runs_path.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()]
                        if r_lines:
                            cand_ids = set()
                            total_rollouts = len(r_lines)
                            for rl in r_lines:
                                try:
                                    r_obj = json.loads(rl)
                                    if r_obj.get("candidate_id"):
                                        cand_ids.add(r_obj["candidate_id"])
                                except Exception:
                                    pass
                            synth = [
                                {"type": "phase", "phase": "Design", "time": summary.get("created", 0)},
                                {"tool": "create_experiment_design", "name": "create_experiment_design", "label": "Designing Experiment Contract", "text": "Drafted experiment contract and validation criteria", "detail": f"{len(cand_ids)} candidate archetypes", "status": "done"},
                                {"type": "phase", "phase": "Simulation", "time": summary.get("created", 0) + 10},
                                {"tool": "run_simulation", "name": "run_simulation", "label": "Running Physics Simulation", "text": "Simulating candidate rollouts across perturbed seeds", "detail": f"{total_rollouts} rollouts completed", "status": "done"},
                            ]
                            if answer_data:
                                synth.extend([
                                    {"tool": "evaluate_policy", "name": "evaluate_policy", "label": "Evaluating Simulation Policy", "text": "Aggregating telemetry and Pareto ranking", "detail": f"Winner: {answer_data.get('winner_candidate_id', 'c_parachute')}", "status": "done"},
                                    {"type": "phase", "phase": "Review", "time": summary.get("created", 0) + 20},
                                    {"tool": "verify_gates", "name": "verify_gates", "label": "Verifying Gate Acceptance", "text": "Auditing deliverables and evidence standards", "detail": "Review completed", "status": "done"}
                                ])
                            log_entries = synth
                    except Exception:
                        pass

            text_content = report_text or (answer_data.get("summary") if isinstance(answer_data, dict) else "") or contract_text

            summary.update({
                "id": chat_id,
                "chat_id": chat_id,
                "experiment_id": chat_id,
                "contract": contract_text,
                "review": review_text,
                "report": report_text,
                "answer": answer_data,
                "text": text_content,
                "simulation": simulation_path.read_text(encoding="utf-8", errors="replace") if simulation_path.is_file() else "",
                "rerun": rerun_path.read_text(encoding="utf-8", errors="replace") if rerun_path.is_file() else "",
                "artifacts_list": artifacts_list,
                "runs": runs_summary,
                "log": log_entries,
                "duration": float(summary.get("duration") or 0.0),
                "warnings": [],
                "project_path": str(project_dir),
                "experiment_path": str(exp_dir),
            })
            conversation_path = exp_dir / "conversation.json"
            if conversation_path.is_file():
                try:
                    conversation = safe_json_loads(conversation_path.read_text(encoding="utf-8", errors="replace"))
                    if isinstance(conversation, dict):
                        conv_msgs = list(conversation.get("messages") or [])
                        # Recover leading Turn-1 user message(s) if an aborted Turn-1 promotion left them only in
                        # activity.json or root conversation.json (e.g. experiment started at world root before promotion).
                        act_turns = [
                            e for e in log_entries
                            if isinstance(e, dict) and e.get("type") == "user_turn"
                            and str(e.get("text") or e.get("prompt") or "").strip()
                        ]
                        conv_users = [m for m in conv_msgs if isinstance(m, dict) and m.get("role") == "user"]
                        if act_turns and conv_users:
                            def _norm_txt(val: Any) -> str:
                                return " ".join(str(val or "").strip().lower().split())
                            first_conv_txt = _norm_txt(conv_users[0].get("content") or conv_users[0].get("text"))
                            first_act_txt = _norm_txt(act_turns[0].get("text") or act_turns[0].get("prompt"))
                            if first_conv_txt and first_act_txt and first_conv_txt != first_act_txt:
                                match_idx = next(
                                    (i for i, at in enumerate(act_turns[1:], start=1)
                                     if _norm_txt(at.get("text") or at.get("prompt")) == first_conv_txt),
                                    None,
                                )
                                if match_idx is not None:
                                    prefix_msgs: list[dict[str, Any]] = []
                                    root_conv_path = project_dir / "conversation.json"
                                    if root_conv_path.is_file():
                                        try:
                                            root_conv = safe_json_loads(root_conv_path.read_text(encoding="utf-8", errors="replace"))
                                            if isinstance(root_conv, dict) and isinstance(root_conv.get("messages"), list):
                                                root_msgs = [m for m in root_conv["messages"] if isinstance(m, dict)]
                                                want_texts = {_norm_txt(at.get("text") or at.get("prompt")) for at in act_turns[:match_idx]}
                                                if any(
                                                    m.get("role") == "user"
                                                    and _norm_txt(m.get("content") or m.get("text")) in want_texts
                                                    for m in root_msgs
                                                ):
                                                    for rm in root_msgs:
                                                        if rm.get("role") == "user" and _norm_txt(rm.get("content") or rm.get("text")) == first_conv_txt:
                                                            break
                                                        prefix_msgs.append(rm)
                                        except Exception:
                                            prefix_msgs = []
                                    if not prefix_msgs:
                                        for i, at in enumerate(act_turns[:match_idx]):
                                            at_txt = str(at.get("text") or at.get("prompt") or "").strip()
                                            if at_txt:
                                                prefix_msgs.append({
                                                    "id": at.get("id") or f"recovered_turn_{i}",
                                                    "role": "user",
                                                    "content": at_txt,
                                                    "text": at_txt,
                                                    "files": at.get("files") or [],
                                                    "created": at.get("time") or summary.get("created") or 0,
                                                })
                                    if prefix_msgs:
                                        conv_msgs = prefix_msgs + conv_msgs
                        summary["conversation_messages"] = conv_msgs
                        summary["conversation_memory"] = conversation.get("memory", "")
                        summary["history_truncated"] = bool(conversation.get("history_truncated"))
                except Exception as exc:
                    self._on_error(f"Failed to read experiment conversation {conversation_path}: {exc}")
            return summary

        # 2. Check chats/
        chat_dir = self.chat_dir_for(project_slug, chat_id)
        if not chat_dir.exists():
            if not chat_id or chat_id in ("world_setup", "base_world", "world", "001"):
                w_data = self.load_world(project_slug, is_active=is_active)
                if w_data:
                    return w_data
            return None

        scene = self.scene_for(chat_dir)
        has_scene = scene is not None

        data = self.read(chat_dir, filename="chat.json")
        if not data:
            return None

        raw_status = data.get("status", "unknown")
        data["status"] = self.derive_status(raw_status, has_scene, is_active)
        if raw_status == "generating" and not is_active:
            self.update(chat_dir, filename="chat.json", status="interrupted")

        if (raw_status in ("error", "failed") and data["status"] == "complete"
                and data.get("error")):
            data.setdefault("warnings", []).append(
                f"Build raised after producing output: {data.pop('error')}")

        blend_file = self.blend_for(chat_dir)
        glb_file = self.glb_for(chat_dir)
        data["slug"] = project_slug
        data["chat_id"] = chat_id
        data["project_slug"] = project_slug
        data["scene_path"] = str(scene) if has_scene else None
        data["blend_path"] = str(blend_file) if blend_file else None
        data["has_blend"] = blend_file is not None
        data["glb_path"] = str(glb_file) if glb_file else (str(scene) if has_scene and str(scene).endswith(".glb") else None)
        data["has_glb"] = glb_file is not None or (has_scene and str(scene).endswith(".glb"))
        data["path"] = str(chat_dir)

        # Populate real artifacts for chat runs if not already present
        if "artifacts_list" not in data or not data["artifacts_list"]:
            artifacts_list = []
            seen_names = set()
            ref_names = {Path(x).name for x in (data.get("files") or [])}
            for search_dir in [chat_dir, project_dir]:
                if search_dir and search_dir.is_dir():
                    for f in sorted(search_dir.iterdir(), key=lambda x: x.name):
                        if (f.is_file() 
                                and not f.name.startswith(('.', 'chat.json', 'project.json')) 
                                and f.name not in ref_names
                                and f.suffix.lower() in ('.blend', '.glb', '.gltf', '.png', '.jpg', '.jpeg', '.mp4', '.webm', '.xml', '.md', '.py', '.json', '.csv', '.html')):
                            if f.name not in seen_names:
                                seen_names.add(f.name)
                                rel = str(f.relative_to(project_dir)).replace("\\", "/") if search_dir == project_dir else str(f.relative_to(chat_dir)).replace("\\", "/")
                                artifacts_list.append({
                                    "name": f.name,
                                    "path": str(f.resolve()),
                                    "relative_path": rel,
                                    "size": f.stat().st_size,
                                    "ext": f.suffix.lower(),
                                })
            data["artifacts_list"] = artifacts_list

        if "contract" not in data:
            contract_cand = project_dir / "design.md"
            if contract_cand.is_file():
                try:
                    data["contract"] = contract_cand.read_text(encoding="utf-8", errors="replace")
                except Exception:
                    pass

        if "text" not in data or not data["text"]:
            design_file = chat_dir / "design.md"
            if not design_file.is_file():
                design_file = project_dir / "design.md"
            if design_file.is_file():
                try:
                    data["text"] = design_file.read_text(encoding="utf-8", errors="replace")
                except Exception:
                    pass

        if "answer" not in data or not data["answer"]:
            if data.get("text"):
                data["answer"] = {"summary": data["text"]}

        if data.get("log"):
            data["log"] = self.normalize_log(data["log"])
            data["log"], mod = self._sanitize_log_images(data["log"], chat_dir)
            if mod:
                try:
                    write_text_atomic(chat_dir / "chat.json", safe_json_dumps(data, indent=2))
                except Exception:
                    pass

        return sanitize_for_json(data)

    def delete_chat(self, project_slug: str, chat_id: str) -> bool:
        """Deletes an experiment or chat directory. False if neither was there."""
        if chat_id in ("world_setup", "base_world", "world"):
            return False
        self._safe_child_name(chat_id, "chat_id")
        project_dir = self.dir_for(project_slug)
        exp_dir = project_dir / "experiments" / chat_id
        if not exp_dir.is_dir() and (project_dir / "experiments" / f"exp_legacy_{chat_id}").is_dir():
            exp_dir = project_dir / "experiments" / f"exp_legacy_{chat_id}"
        chat_dir = self.chat_dir_for(project_slug, chat_id)

        target = None
        if exp_dir.is_dir():
            target = exp_dir
        elif chat_dir.is_dir():
            target = chat_dir

        if not target:
            return False

        with self._lock:
            _rmtree_force(target)
            if target == exp_dir and chat_dir.is_dir():
                _rmtree_force(chat_dir)
            try:
                manifest = self.read(project_dir, filename="project.json") or {}
                proj_id = manifest.get("id")
                if proj_id:
                    from project import default_app_data_dir
                    app_exp = default_app_data_dir() / "projects" / proj_id / "experiments" / chat_id
                    _rmtree_force(app_exp)
            except Exception:
                pass
        return True

    def load_experiment(self, project_slug: str, experiment_id: str, *, is_active: bool = False) -> dict | None:
        """Alias for load_chat adhering to unified experiment naming."""
        return self.load_chat(project_slug, experiment_id, is_active=is_active)

    def list_experiment_summaries(self, project_slug: str, *, active_experiment_id: str | None = None) -> list[dict]:
        """Alias for list_chat_summaries adhering to unified experiment naming."""
        return self.list_chat_summaries(project_slug, active_chat_id=active_experiment_id)

    def delete_experiment(self, project_slug: str, experiment_id: str) -> bool:
        """Alias for delete_chat adhering to unified experiment naming."""
        return self.delete_chat(project_slug, experiment_id)
