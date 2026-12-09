"""Internal project and experiment binding for agent-facing tools.

Tools resolve paths against the active project and route application data
(jobs, backups) into companion AppData trees.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import os
from pathlib import Path
import threading
from typing import Any


from kernel.world_manifest import FORM_FILES as _FORMS
_WORLD_FORM_FILES = tuple(_FORMS.values())

class ToolScope:
    """Resolve one tool invocation's visible and app-data locations."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        env_exp = os.environ.get("O5_EXPERIMENT_DIR")
        env_temp = os.environ.get("O5_TEMP_DIR")
        self._default_root: Path = Path(env_exp).resolve() if env_exp else Path.cwd().resolve()
        self._default_jobs_dir: Path | None = None
        self._default_backups_dir: Path | None = None
        self._default_temp_dir: Path | None = Path(env_temp).resolve() if env_temp else None
        self._default_plan_path: Path | None = None
        self._default_project: Any = None
        self._default_experiment: Any = None
        self._default_world: Any = None
        self._default_compute_ctx: Any = None

        self._bound_root: ContextVar[Path | None] = ContextVar("bound_tool_root", default=None)
        self._bound_jobs_dir: ContextVar[Path | None] = ContextVar("bound_tool_jobs_dir", default=None)
        self._bound_backups_dir: ContextVar[Path | None] = ContextVar("bound_tool_backups_dir", default=None)
        self._bound_temp_dir: ContextVar[Path | None] = ContextVar("bound_tool_temp_dir", default=None)
        self._bound_plan_path: ContextVar[Path | None] = ContextVar("bound_tool_plan_path", default=None)
        self._bound_project: ContextVar[Any] = ContextVar("bound_tool_project", default=None)
        self._bound_experiment: ContextVar[Any] = ContextVar("bound_tool_experiment", default=None)
        self._bound_world: ContextVar[Any] = ContextVar("bound_tool_world", default=None)
        self._bound_compute_ctx: ContextVar[Any] = ContextVar("bound_tool_compute_ctx", default=None)
        self._bound_call_id: ContextVar[str | None] = ContextVar("bound_tool_call_id", default=None)

    @property
    def root(self) -> Path:
        bound_root = self._bound_root.get()
        if bound_root is not None:
            return bound_root
        with self._lock:
            return self._default_root

    @property
    def experiment(self) -> Any:
        """The active experiment object, if one is bound."""
        bound = self._bound_experiment.get()
        if bound is not None:
            return bound
        with self._lock:
            return self._default_experiment

    @property
    def project(self) -> Any:
        bound = self._bound_project.get()
        if bound is not None:
            return bound
        with self._lock:
            return self._default_project

    @property
    def jobs_dir(self) -> Path | None:
        """The active experiment's command-job directory, when bound."""
        bound = self._bound_jobs_dir.get()
        if bound is not None:
            return bound
        with self._lock:
            return self._default_jobs_dir

    @property
    def backups_dir(self) -> Path | None:
        """The active experiment's editor-backup directory, when bound."""
        bound = self._bound_backups_dir.get()
        if bound is not None:
            return bound
        with self._lock:
            return self._default_backups_dir

    @property
    def temp_dir(self) -> Path | None:
        """The active experiment's disposable temp directory in AppData, when bound."""
        bound = self._bound_temp_dir.get()
        if bound is not None:
            return bound
        with self._lock:
            return self._default_temp_dir

    @property
    def active_plan_path(self) -> Path:
        """The active experiment's plan path (experiment.md)."""
        bound = self._bound_plan_path.get()
        if bound is not None:
            return bound
        with self._lock:
            if self._default_plan_path is not None:
                return self._default_plan_path
            return self.root / "experiment.md"

    @property
    def active_project(self) -> Any:
        return self.project

    @property
    def active_experiment(self) -> Any:
        return self.experiment

    @property
    def active_world(self) -> Any:
        bound = self._bound_world.get()
        if bound is not None:
            return bound
        with self._lock:
            return self._default_world

    @property
    def active_compute_ctx(self) -> Any:
        bound = self._bound_compute_ctx.get()
        if bound is not None:
            return bound
        with self._lock:
            return self._default_compute_ctx

    @property
    def active_call_id(self) -> str | None:
        return self._bound_call_id.get()

    @property
    def active_reporter(self) -> Any:
        world = self.active_world
        if world is not None:
            rep = getattr(world, "reporter", None)
            if rep is not None:
                return rep
        ctx = self.active_compute_ctx
        return getattr(ctx, "reporter", None) if ctx is not None else None

    @contextmanager
    def bind_call(self, call_id: str | None):
        """Temporarily bind the active tool call id for subprocess progress reporting."""
        token = self._bound_call_id.set(call_id)
        try:
            yield
        finally:
            self._bound_call_id.reset(token)

    def get_context(self) -> dict[str, Any]:
        """Return the current context dictionary."""
        return {
            "project": self.active_project,
            "experiment": self.active_experiment,
            "world": self.active_world,
            "root": self.root,
        }

    def set_context(
        self,
        project: Any = None,
        experiment: Any = None,
        world: Any = None,
        *,
        compute_ctx: Any = None,
        root: str | Path | None = None,
        jobs_dir: str | Path | None = None,
        backups_dir: str | Path | None = None,
        temp_dir: str | Path | None = None,
        plan_path: str | Path | None = None,
        **kwargs: Any,
    ) -> None:
        """Set the active project and experiment context across all tools."""
        with self._lock:
            if world is not None:
                self._default_world = world
            if compute_ctx is not None:
                self._default_compute_ctx = compute_ctx
            if project is not None:
                self._default_project = project
                if hasattr(project, "dir"):
                    self._default_root = Path(project.dir).resolve()
                elif isinstance(project, (str, Path)):
                    self._default_root = Path(project).resolve()

                if hasattr(project, "app_data") and hasattr(project.app_data, "resolve"):
                    self._default_jobs_dir = project.app_data.resolve("jobs")
                    self._default_backups_dir = project.app_data.resolve("backups")

            if experiment is not None:
                self._default_experiment = experiment
                if hasattr(experiment, "dir"):
                    self._default_root = Path(experiment.dir).resolve()
                elif isinstance(experiment, (str, Path)):
                    self._default_root = Path(experiment).resolve()
                if hasattr(experiment, "jobs_dir"):
                    self._default_jobs_dir = Path(experiment.jobs_dir).resolve()
                if hasattr(experiment, "backups_dir"):
                    self._default_backups_dir = Path(experiment.backups_dir).resolve()
                if hasattr(experiment, "temp_dir"):
                    self._default_temp_dir = Path(experiment.temp_dir).resolve()
                if hasattr(experiment, "design_path"):
                    self._default_plan_path = Path(experiment.design_path).resolve()

            if root is not None:
                self._default_root = Path(root).resolve()
            if jobs_dir is not None:
                self._default_jobs_dir = Path(jobs_dir).resolve()
            if backups_dir is not None:
                self._default_backups_dir = Path(backups_dir).resolve()
            if temp_dir is not None:
                self._default_temp_dir = Path(temp_dir).resolve()
            if plan_path is not None:
                self._default_plan_path = Path(plan_path).resolve()

            # Also update ContextVars for current thread
            self._bound_root.set(self._default_root)
            self._bound_jobs_dir.set(self._default_jobs_dir)
            self._bound_backups_dir.set(self._default_backups_dir)
            self._bound_temp_dir.set(self._default_temp_dir)
            self._bound_plan_path.set(self._default_plan_path)
            self._bound_project.set(self._default_project)
            self._bound_experiment.set(self._default_experiment)
            self._bound_world.set(self._default_world)
            self._bound_compute_ctx.set(self._default_compute_ctx)

    def resolve(self, path: str | Path = ".", *, must_exist: bool = False, temp: bool = False, write: bool = False) -> Path:
        """Resolve a visible-project or disposable temp path without allowing escape.

        If temp=True or the path starts with 'temp/' or 'scratch/', it resolves inside
        the active experiment's AppData temp directory.
        """
        p_str = str(path).replace("\\", "/")
        is_temp_target = temp or p_str in ("temp", "scratch") or p_str.startswith(("temp/", "scratch/"))

        if is_temp_target:
            base = self.temp_dir
            if base is None:
                from .scratch import temp_base
                base = temp_base()
            base.mkdir(parents=True, exist_ok=True)
            rel = (
                p_str[p_str.index("/") + 1:]
                if "/" in p_str
                else ("." if p_str in ("temp", "scratch") else p_str)
            )
            candidate = Path(rel).expanduser()
            resolved = candidate.resolve() if candidate.is_absolute() else (base / candidate).resolve()
            try:
                resolved.relative_to(base)
            except ValueError as exc:
                raise ValueError(f"path escapes the temp directory: {path}") from exc
            if must_exist and not resolved.exists():
                raise ValueError(f"temp path does not exist: {path}")
            return resolved

        root = self.root
        candidate = Path(path).expanduser()
        resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
        try:
            resolved.relative_to(root)
        except ValueError as exc:
            # Reads may reach the rest of the project and this experiment's app data; writes never leave the experiment.
            if write or not self._in_read_roots(resolved):
                raise ValueError(f"path escapes the experiment: {path}") from exc
            if must_exist and not resolved.exists():
                raise ValueError(f"path does not exist: {path}")
            return resolved
        if write:
            self._check_write_target(resolved, path)

        # Seamless inspection fallback: bare deliverable names may live under artifacts/, temp/, or APP_DIR.
        if must_exist and not resolved.exists() and not write and not candidate.is_absolute():
            clean = candidate.as_posix().lstrip("./")
            if clean and not clean.startswith(("artifacts/", "temp/", "scratch/")):
                art_candidate = (root / "artifacts" / clean).resolve()
                if art_candidate.exists():
                    try:
                        art_candidate.relative_to(root)
                        return art_candidate
                    except ValueError:
                        pass
        if must_exist and not resolved.exists() and self.temp_dir:
            temp_candidate = (self.temp_dir / candidate).resolve()
            if temp_candidate.exists():
                return temp_candidate

        if must_exist and not resolved.exists() and not write and not candidate.is_absolute():
            from .fs_policy import APP_DIR, in_app_readable
            app_candidate = (APP_DIR / candidate).resolve()
            if app_candidate.exists() and in_app_readable(app_candidate):     # kits/<name>/PLAYBOOK.md, libs/..., docs/...
                return app_candidate

        if must_exist and not resolved.exists():
            raise ValueError(f"path does not exist: {path}")
        return resolved

    def _in_read_roots(self, resolved: Path) -> bool:
        roots = []
        project = self.active_project
        if project is not None and hasattr(project, "dir"):
            roots.append(Path(project.dir).resolve())
        if self.temp_dir is not None:
            roots.append(self.temp_dir.parent)
        from .fs_policy import in_app_readable, is_secret
        if is_secret(resolved):
            return False
        for r in roots:
            try:
                resolved.relative_to(r)
                return True
            except ValueError:
                continue
        return in_app_readable(resolved)

    def _check_write_target(self, resolved: Path, original: str | Path) -> None:
        """Writes may not touch the pinned world or, when no experiment is bound, project-level files."""
        root = self.root
        pinned = root / "world"
        if resolved == pinned or pinned in resolved.parents:
            raise ValueError(f"'{original}' is this experiment's pinned world (read-only). Put changes under overlays/ instead.")
        project = self.active_project
        if project is not None and hasattr(project, "dir") and root == Path(project.dir).resolve():
            rel = resolved.relative_to(root).as_posix()
            if rel in (*_WORLD_FORM_FILES, "world.json", "project.json") or rel.startswith(("assets/", "project/")):
                raise ValueError(f"'{original}' is a project-level file; experiments cannot modify it.")

    @contextmanager
    def bind(
        self,
        root: str | Path,
        *,
        jobs_dir: str | Path | None = None,
        backups_dir: str | Path | None = None,
        temp_dir: str | Path | None = None,
        plan_path: str | Path | None = None,
        project: Any = None,
        experiment: Any = None,
        world: Any = None,
    ):
        """Temporarily bind one tool call to a project and experiment paths."""
        resolved_root = Path(root).expanduser().resolve()
        if not resolved_root.is_dir():
            raise ValueError(f"project root must be an existing directory: {resolved_root}")
        root_token = self._bound_root.set(resolved_root)
        jobs_token = self._bound_jobs_dir.set(
            Path(jobs_dir).expanduser().resolve() if jobs_dir is not None else None
        )
        backups_token = self._bound_backups_dir.set(
            Path(backups_dir).expanduser().resolve() if backups_dir is not None else None
        )
        temp_token = self._bound_temp_dir.set(
            Path(temp_dir).expanduser().resolve() if temp_dir is not None else None
        )
        plan_token = self._bound_plan_path.set(
            Path(plan_path).expanduser().resolve() if plan_path is not None else None
        )
        project_token = self._bound_project.set(project) if project is not None else None
        exp_token = self._bound_experiment.set(experiment) if experiment is not None else None
        world_token = self._bound_world.set(world) if world is not None else None
        try:
            yield
        finally:
            if world_token is not None:
                self._bound_world.reset(world_token)
            if exp_token is not None:
                self._bound_experiment.reset(exp_token)
            if project_token is not None:
                self._bound_project.reset(project_token)
            self._bound_plan_path.reset(plan_token)
            self._bound_temp_dir.reset(temp_token)
            self._bound_backups_dir.reset(backups_token)
            self._bound_jobs_dir.reset(jobs_token)
            self._bound_root.reset(root_token)


tool_scope = ToolScope()
