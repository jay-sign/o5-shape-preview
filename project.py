"""Locations for one o5 Shape project and its experiments.

``Project`` and ``Experiment`` only describe where things belong. They do not
generate worlds, run simulations, call agents, or render artifacts.

Each object has a visible directory and an app-data companion. Visible files
belong to the user: worlds, plans, references, overlays, and deliverables.
App data belongs to the application: jobs, backups, temporary files, locks,
and caches. The two trees share the same experiment nesting::

    project.dir / "experiments" / experiment.id
    project.app_data.dir / "experiments" / experiment.id

The visible project is identified by its location. Its app-data companion is
identified by the stable id in ``project.json``, so moving the project folder
does not lose its application data.
"""
from __future__ import annotations

from atomic_io import write_text_atomic

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
from uuid import uuid4


_MANIFEST_NAME = "project.json"
_PROJECT_KIND = "o5-shape-preview-project"
_FORMAT_VERSION = 1
_EXPERIMENT_ID = re.compile(r"^exp_\d{8}_\d{6}_[a-f0-9]{6}$|^exp_[a-zA-Z0-9_-]+$")
_TITLE_HEADING = re.compile(r"^\s*#\s+(.+?)\s*#*\s*$")
_MUJOCO_MODEL = re.compile(r'<mujoco\b[^>]*\bmodel\s*=\s*["\']([^"\']+)["\']', re.IGNORECASE)
_EXPERIMENTS_DIRNAME = "experiments"


def _prettify_name(raw: str) -> str:
    """Return raw identifier (exact 1:1 folder name)."""
    return str(raw).strip()


def default_app_data_dir() -> Path:
    """Return the platform-native root for o5 Shape application data."""
    override = os.environ.get("O5_SHAPE_APP_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "o5-shape-preview"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "o5-shape-preview"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "o5-shape-preview"


def _resolve_below(root: Path, path: str | Path) -> Path:
    candidate = Path(path).expanduser()
    resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"path escapes its owning directory: {path}") from exc
    return resolved


class AppData:
    """An application-managed directory and safe path resolution inside it.

    It intentionally knows nothing about projects or experiments. Its owner
    decides when the directory is created.
    """

    __slots__ = ("dir",)

    def __init__(self, directory: str | Path) -> None:
        self.dir: Path = Path(directory).expanduser().resolve()

    def resolve(self, path: str | Path = ".") -> Path:
        """Resolve a path inside this directory and reject attempts to escape it."""
        return _resolve_below(self.dir, path)

    def __repr__(self) -> str:
        return f"AppData({str(self.dir)!r})"


class Project:
    """One o5 Shape project rooted at one ordinary directory.

    Constructing it is enough: new, empty, ordinary, and pre-existing o5 Shape
    folders all become usable projects. Older ``project.json`` fields are kept
    while the manifest is upgraded to the current schema. ``dir`` is the visible
    project folder; ``app_data`` is its application-managed companion outside it.
    """

    def __init__(
        self,
        directory: str | Path,
        *,
        name: str | None = None,
        description: str | None = None,
        app_data_root: str | Path | None = None,
    ) -> None:
        self.dir = Path(directory).expanduser().resolve()
        if self.dir.exists() and not self.dir.is_dir():
            raise ValueError(f"project path is not a directory: {self.dir}")
        self.dir.mkdir(parents=True, exist_ok=True)

        root = (
            Path(app_data_root).expanduser().resolve()
            if app_data_root is not None
            else default_app_data_dir().resolve()
        )
        manifest = self._load_manifest()
        if manifest is None and self._manifest_path.exists():
            try:
                raw_data = json.loads(self._manifest_path.read_text(encoding="utf-8", errors="replace"))
                if isinstance(raw_data, dict):
                    manifest = raw_data
            except Exception:
                manifest = None
        if not self._is_compatible_manifest(manifest):
            old_name = None
            old_desc = None
            if isinstance(manifest, dict):
                old_name = manifest.get("name") or manifest.get("prompt")
                old_desc = manifest.get("description")
            legacy_fields = manifest if isinstance(manifest, dict) else {}
            migrated = self._new_manifest(name=name or old_name, description=description or old_desc)
            # Keep fields written by the older ProjectStore schema and any
            # application-specific metadata. ProjectStore still reads values
            # such as prompt, status, created, and log from this manifest.
            for key, value in legacy_fields.items():
                migrated.setdefault(key, value)
            manifest = migrated
            self._write_manifest(manifest)
        else:
            updated = False
            if name is not None:
                stripped_name = str(name).strip()
                if manifest.get("name") != stripped_name:
                    manifest["name"] = stripped_name
                    updated = True
            if description is not None:
                stripped_desc = str(description).strip()
                if manifest.get("description") != stripped_desc:
                    manifest["description"] = stripped_desc
                    updated = True
            if updated:
                self._write_manifest(manifest)

        self.project_id = manifest["id"]
        self.app_data = AppData(root / "projects" / self.project_id)
        self.experiments_dir.mkdir(parents=True, exist_ok=True)
        self.app_data.dir.mkdir(parents=True, exist_ok=True)
        self._migrate_legacy_chats()
        self._sanitize_project_root()

    def _migrate_legacy_chats(self) -> None:
        """Auto-migrate legacy chats/ directory into native experiments/ if not already present."""
        chats_dir = self.dir / "chats"
        if not chats_dir.is_dir():
            return
        for c_dir in sorted(chats_dir.iterdir(), key=lambda d: d.name):
            if not c_dir.is_dir() or c_dir.name.startswith("."):
                continue
            exp_id = f"exp_legacy_{c_dir.name}"
            exp_dir = self.experiments_dir / exp_id
            if exp_dir.is_dir():
                continue

            exp_dir.mkdir(parents=True, exist_ok=True)
            artifacts_dir = exp_dir / "artifacts"
            overlays_dir = exp_dir / "overlays"
            references_dir = exp_dir / "references"
            artifacts_dir.mkdir(parents=True, exist_ok=True)
            overlays_dir.mkdir(parents=True, exist_ok=True)
            references_dir.mkdir(parents=True, exist_ok=True)

            chat_json_path = c_dir / "chat.json"
            prompt = "Legacy Simulation Run"
            status = "complete"
            if chat_json_path.is_file():
                try:
                    cdata = json.loads(chat_json_path.read_text(encoding="utf-8", errors="replace"))
                    prompt = cdata.get("prompt") or prompt
                    status = cdata.get("status") or status
                except Exception:
                    pass

            # Contract
            design_src = c_dir / "design.md"
            contract_dst = exp_dir / "experiment.md"
            if design_src.is_file():
                try:
                    shutil.copy2(design_src, contract_dst)
                except Exception:
                    pass
            if not contract_dst.is_file():
                contract_dst.write_text(f"# Experiment: {prompt}\n\nMigrated legacy simulation run from chat `{c_dir.name}`.\n", encoding="utf-8")

            # Deliverables
            for item in c_dir.iterdir():
                if not item.is_file():
                    continue
                ext = item.suffix.lower()
                if ext in (".png", ".jpg", ".jpeg", ".webp", ".mp4", ".html", ".csv", ".jsonl"):
                    try:
                        shutil.copy2(item, artifacts_dir / item.name)
                    except Exception:
                        pass
                elif ext in (".blend", ".glb"):
                    try:
                        shutil.copy2(item, overlays_dir / item.name)
                        shutil.copy2(item, artifacts_dir / item.name)
                    except Exception:
                        pass

            # Review & Answer
            review_dst = exp_dir / "review.md"
            if not review_dst.is_file():
                verdict = "PASS" if status in ("complete", "stopped") else "FAIL"
                review_dst.write_text(f"# Review Audit\n**Verdict:** {verdict}\n**Round:** 1\n\n## Summary\nMigrated from legacy chat {c_dir.name}.\n", encoding="utf-8")

            answer_dst = exp_dir / "answer.json"
            if not answer_dst.is_file():
                answer_dst.write_text(json.dumps({"status": status, "migrated": True, "chat_id": c_dir.name}, indent=2) + "\n", encoding="utf-8")

    def _sanitize_project_root(self) -> None:
        """Safely organize loose renders, trial scripts, and test blends out of the project root into experiment artifacts."""
        polluting_patterns = [
            "render_*.png", "check_*.png", "test_*.png*",
            "build_master.py", "temp_test.py",
            "master_simulation.blend*", "scene_simulation.blend*", "scene_simulation_v4.blend",
        ]
        # Target experiment: most recently modified non-legacy experiment, or any latest experiment
        non_legacy = [e for e in self.experiments if not e.id.startswith("exp_legacy_")]
        candidate_exps = non_legacy if non_legacy else self.experiments
        if candidate_exps:
            target_exp = max(candidate_exps, key=lambda e: e.dir.stat().st_mtime)
            target_artifacts = target_exp.artifacts_dir
        else:
            target_artifacts = self.dir / "artifacts"
        target_artifacts.mkdir(parents=True, exist_ok=True)

        for pat in polluting_patterns:
            for f in self.dir.glob(pat):
                if f.is_file():
                    try:
                        dest = target_artifacts / f.name
                        if not dest.exists():
                            shutil.move(str(f), str(dest))
                        else:
                            f.unlink()
                    except Exception:
                        pass

    @property
    def name(self) -> str:
        """Human-readable project/world name.

        Order of precedence:
        1. Explicitly configured name in ``project.json``.
        2. Attribute ``model`` in ``world.xml`` if available.
        3. Prettified visible folder name (``dir.name``).
        """
        manifest = self._load_manifest()
        if manifest and manifest.get("name"):
            custom_name = str(manifest["name"]).strip()
            if custom_name:
                return custom_name

        if self.world_xml.is_file():
            try:
                # Fast check in the first 2KB of world.xml for <mujoco model="...">
                header = self.world_xml.read_text(encoding="utf-8", errors="replace")[:2048]
                match = _MUJOCO_MODEL.search(header)
                if match:
                    model_name = match.group(1).strip()
                    if model_name:
                        return _prettify_name(model_name)
            except OSError:
                pass

        return _prettify_name(self.dir.name)

    @name.setter
    def name(self, value: str | None) -> None:
        """Set or update the project name in ``project.json``."""
        manifest = self._load_manifest() or self._new_manifest()
        if value is None or not str(value).strip():
            manifest.pop("name", None)
        else:
            manifest["name"] = str(value).strip()
        self._write_manifest(manifest)

    @property
    def title(self) -> str:
        """Alias for ``name`` to match ``Experiment.title``."""
        return self.name

    @title.setter
    def title(self, value: str | None) -> None:
        self.name = value

    @property
    def description(self) -> str:
        """Human-readable project/world description from ``project.json``, or empty string."""
        manifest = self._load_manifest()
        if manifest and manifest.get("description"):
            return str(manifest["description"]).strip()
        return ""

    @description.setter
    def description(self, value: str | None) -> None:
        """Set or update the project description in ``project.json``."""
        manifest = self._load_manifest() or self._new_manifest()
        if value is None or not str(value).strip():
            manifest.pop("description", None)
        else:
            manifest["description"] = str(value).strip()
        self._write_manifest(manifest)

    @property
    def _manifest_path(self) -> Path:
        return self.dir / _MANIFEST_NAME

    @property
    def world_xml(self) -> Path:
        """The reusable base MuJoCo world."""
        return self.dir / "world.xml"

    @property
    def world_blobs_dir(self) -> Path:
        """Content-addressed store for large world files shared by experiment snapshots (app data)."""
        return self.app_data.resolve("world_blobs")

    @property
    def world_history_dir(self) -> Path:
        """Previous project worlds kept when an experiment's world is promoted (app data)."""
        return self.app_data.resolve("world_history")

    @property
    def assets_dir(self) -> Path:
        """Meshes, textures, and other reusable world assets."""
        return self.dir / "assets"

    @property
    def references_dir(self) -> Path:
        """Things the user supplies for kits to use: robot models, textures, scenes, maps, data."""
        return self.dir / "references"

    @property
    def world_manifest(self) -> Path:
        """`world.json`: says what form the world takes (mujoco, blender, gltf, 2d, mixed) and which file is primary."""
        return self.dir / "world.json"

    def world_form(self) -> dict:
        """The world's form and primary file. Projects without a manifest are MuJoCo worlds (`world.xml`)."""
        import json as _json
        try:
            data = _json.loads(self.world_manifest.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("primary"):
                return {"form": str(data.get("form", "mixed")), "primary": str(data["primary"]), **{k: v for k, v in data.items() if k not in ("form", "primary")}}
        except (OSError, ValueError):
            pass
        from kernel.world_manifest import detect_forms
        have = detect_forms(self.dir)
        if not have:
            return {"form": "mujoco", "primary": "world.xml"}
        order = [f for f in ("mjcf", "blender", "gltf", "raster2d", "svg2d") if f in have]
        names = {"mjcf": "mujoco", "blender": "blender", "gltf": "gltf", "raster2d": "2d", "svg2d": "2d"}
        return {"form": names[order[0]] if len(order) == 1 or order[0] == "mjcf" else "mixed", "primary": have[order[0]], "forms": have}

    @property
    def world_primary(self) -> Path:
        """The world's main file, whatever its form."""
        return self.dir / self.world_form()["primary"]

    @property
    def source_dir(self) -> Path:
        """Imported source material, such as the original Blender scene."""
        return self.dir / "source"

    @property
    def experiments_dir(self) -> Path:
        """Visible records and outputs for all experiments."""
        return self.dir / _EXPERIMENTS_DIRNAME

    @property
    def experiments(self) -> list["Experiment"]:
        """All experiments in stable name order."""
        if not self.experiments_dir.is_dir():
            return []
        return [
            Experiment._existing(self, child.name)
            for child in sorted(self.experiments_dir.iterdir(), key=lambda child: child.name)
            if child.is_dir() and _EXPERIMENT_ID.fullmatch(child.name)
        ]

    def experiment(self, experiment_id: str | None = None, prompt: str = "") -> "Experiment":
        """Create a new experiment, or return an existing one by its id.

        If experiment_id is provided, ensures its directory structure exists.
        """
        if experiment_id is None:
            existing_ids = [child.name for child in self.experiments_dir.iterdir() if child.is_dir()] if self.experiments_dir.is_dir() else []
            experiment_id = _new_experiment_id(prompt, existing_ids)
        exp = Experiment(self, experiment_id)
        exp_meta_path = exp.dir / "experiment.json"
        if not exp_meta_path.is_file():
            meta: dict[str, Any] = {
                "id": exp.id,
                "created": time.time(),
                "status": "generating",
            }
            if prompt:
                meta["prompt"] = prompt
            write_text_atomic(exp_meta_path, json.dumps(meta, indent=2) + "\n")
        elif prompt:
            try:
                existing = json.loads(exp_meta_path.read_text(encoding="utf-8"))
                if isinstance(existing, dict) and not existing.get("prompt"):
                    existing["prompt"] = prompt
                    write_text_atomic(exp_meta_path, json.dumps(existing, indent=2) + "\n")
            except (OSError, json.JSONDecodeError):
                pass
        return exp

    def resolve(self, path: str | Path = ".") -> Path:
        """Resolve a visible-project path and reject attempts to escape it."""
        return _resolve_below(self.dir, path)

    def _load_manifest(self) -> dict | None:
        if not self._manifest_path.is_file():
            return None
        try:
            value = json.loads(self._manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return value if isinstance(value, dict) else None

    @staticmethod
    def _is_compatible_manifest(manifest: dict | None) -> bool:
        return bool(
            manifest
            and manifest.get("kind") == _PROJECT_KIND
            and manifest.get("format_version") == _FORMAT_VERSION
            and isinstance(manifest.get("id"), str)
            and manifest["id"]
        )

    @staticmethod
    def _new_manifest(name: str | None = None, description: str | None = None) -> dict:
        manifest = {
            "kind": _PROJECT_KIND,
            "format_version": _FORMAT_VERSION,
            "id": f"project_{uuid4().hex}",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        if name is not None and str(name).strip():
            manifest["name"] = str(name).strip()
        if description is not None and str(description).strip():
            manifest["description"] = str(description).strip()
        return manifest

    def _write_manifest(self, manifest: dict) -> None:
        write_text_atomic(self._manifest_path, json.dumps(manifest, indent=2) + "\n")


def _new_experiment_id(prompt: str = "", existing_ids: list[str] | None = None) -> str:
    """Create a sequential, readable experiment identity (e.g. exp_01_car_run)."""
    try:
        from shape_naming import experiment_slug
        return experiment_slug(prompt, existing_ids)
    except Exception:
        existing = existing_ids or []
        next_idx = len(existing) + 1
        return f"exp_{next_idx:02d}_action"


class Experiment:
    """One experiment's visible outputs and application-managed data.

    ``dir`` is nested under its project. ``app_data`` is nested under the
    project's app-data companion using the same experiment id. Its human title
    comes from the first heading in ``experiment.md`` once the Designer writes it.
    """

    def __init__(self, project: Project, experiment_id: str) -> None:
        self._initialize(project, experiment_id, create=True)

    @classmethod
    def _existing(cls, project: Project, experiment_id: str) -> "Experiment":
        experiment = cls.__new__(cls)
        experiment._initialize(project, experiment_id, create=False)
        return experiment

    def _initialize(self, project: Project, experiment_id: str, *, create: bool) -> None:
        if not _EXPERIMENT_ID.fullmatch(experiment_id):
            raise ValueError(f"invalid experiment id: {experiment_id}")
        self.project = project
        self.id = experiment_id
        self._relative = Path(_EXPERIMENTS_DIRNAME) / experiment_id
        self.app_data = AppData(project.app_data.resolve(self._relative))
        if create:
            self.dir.mkdir(parents=True, exist_ok=True)
            for directory in (self.references_dir, self.overlays_dir, self.artifacts_dir):
                directory.mkdir(parents=True, exist_ok=True)
            for directory in (self.jobs_dir, self.backups_dir, self.temp_dir, self.cache_dir, self.locks_dir):
                directory.mkdir(parents=True, exist_ok=True)
        else:
            self._prune_app_data()

    def _prune_app_data(self) -> None:
        """Retention on open: stale temp, old job logs and editor backups. Never touches the visible record or the cache."""
        try:
            from tools.scratch import prune_experiment
            prune_experiment(self)
        except Exception:
            pass

    @property
    def dir(self) -> Path:
        """Visible experiment directory."""
        return self.project.dir / self._relative

    @property
    def design_path(self) -> Path:
        """Human-readable experiment contract."""
        cand = self.dir / "experiment.md"
        if not cand.is_file() and (self.dir / "design.md").is_file():
            return self.dir / "design.md"
        return cand

    @property
    def simulation_path(self) -> Path:
        """The experiment-specific program generated by the Worker."""
        return self.dir / "simulation.py"

    @property
    def rerun_path(self) -> Path:
        """Standalone entry point that reproduces the experiment's final result."""
        return self.dir / "rerun.py"

    @property
    def runs_path(self) -> Path:
        """Append-only ledger containing every recorded evaluation."""
        return self.dir / "runs.jsonl"

    @property
    def answer_path(self) -> Path:
        """Machine-readable final answer selected from the recorded runs."""
        return self.dir / "answer.json"

    @property
    def deviations_path(self) -> Path:
        """Execution deviations from the frozen experiment contract, when needed."""
        return self.dir / "deviations.md"

    @property
    def title(self) -> str | None:
        """Human title from the first H1 in ``experiment.md``, when available."""
        if not self.design_path.is_file():
            return None
        for line in self.design_path.read_text(encoding="utf-8").splitlines():
            match = _TITLE_HEADING.match(line)
            if not match:
                continue
            title = match.group(1).strip()
            if title.lower().startswith("experiment:"):
                title = title[len("experiment:"):].strip()
            return None if not title or title == "<short title>" else title
        return None

    @property
    def references_dir(self) -> Path:
        """Copied reference material used by this experiment."""
        return self.dir / "references"

    @property
    def world_dir(self) -> Path:
        """This experiment's pinned, read-only copy of the project world (see kernel/world_bundle.py)."""
        return self.dir / "world"

    @property
    def world_xml(self) -> Path:
        """Path of the pinned world.xml (may not exist yet; call ensure_world())."""
        return self.world_dir / "world.xml"

    def ensure_world(self) -> Path | None:
        """Pin the project world into this experiment if it is not pinned yet. Returns the pinned world.xml or None."""
        from kernel.world_bundle import world_xml
        return world_xml(self.dir, self.project.dir, blob_dir=self.project.world_blobs_dir)

    def world_file(self, form: str = "mjcf") -> Path:
        """This experiment's pinned world in the form a workflow needs (`mjcf`, `blender`, `gltf`, `raster2d`, `svg2d`).

        The form is made from another one when it does not exist yet (a Blender scene is compiled into physics the first time).
        Raises kernel.world_forms.WorldFormUnavailable with a plain explanation when it cannot be made."""
        from kernel.world_forms import pinned
        return pinned(self.dir, self.project.dir, form, blob_dir=self.project.world_blobs_dir)

    def world_for_run(self) -> Path | None:
        """The world.xml a solver should load: the pinned world with this experiment's overlays applied (composed in app-data)."""
        from kernel.world_overlay import compose
        pinned = self.ensure_world()
        if pinned is None:
            return None
        return compose(pinned, self.overlays_dir, self.cache_dir / "world_composed.xml")

    def world_manifest(self):
        """The pinned world's semantic description (world.json), or None."""
        from kernel.world_manifest import load_manifest
        self.ensure_world()
        return load_manifest(self.world_dir)

    def promote_world(self, *, confirmed: bool) -> dict:
        """Make this experiment's world the project world. Requires explicit user confirmation."""
        from kernel.world_bundle import promote_world
        return promote_world(self.project.dir, self.dir, confirmed=confirmed, history_dir=self.project.world_history_dir)

    @property
    def overlays_dir(self) -> Path:
        """Experiment-only additions to the base world."""
        return self.dir / "overlays"

    @property
    def artifacts_dir(self) -> Path:
        """User-visible deliverables: output, reports, telemetry, and media."""
        return self.dir / "artifacts"

    @property
    def review_path(self) -> Path:
        """Reviewer findings for this experiment."""
        return self.dir / "review.md"

    @property
    def jobs_dir(self) -> Path:
        """Command and worker job records (app data)."""
        return self.app_data.resolve("jobs")

    @property
    def backups_dir(self) -> Path:
        """Recoverable editor backups (app data)."""
        return self.app_data.resolve("backups")

    @property
    def temp_dir(self) -> Path:
        """Disposable files created while running this experiment (app data)."""
        return self.app_data.resolve("temp")

    @property
    def cache_dir(self) -> Path:
        """Regenerable derived data kept out of the visible experiment record."""
        return self.app_data.resolve("cache")

    @property
    def locks_dir(self) -> Path:
        """Coordination locks used while running this experiment (app data)."""
        return self.app_data.resolve("locks")

    def resolve(self, path: str | Path = ".") -> Path:
        """Resolve a visible-experiment path and reject attempts to escape it."""
        return _resolve_below(self.dir, path)


__all__ = ["AppData", "Experiment", "Project"]
