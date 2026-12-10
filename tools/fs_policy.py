"""One filesystem policy for everything the agent can do.

Rules (see design.md, "Two trees"):

* **Read anywhere.** The agent may inspect the project, other experiments,
  references and app data.
* **Write only inside the active experiment.** That means the experiment's
  visible folder plus its own app-data directories (temp, cache, jobs, backups).
  Project-level files (world, assets, ``project.json``) are never written from
  an experiment; changing them is the job of the world workflows and an
  explicit, user-confirmed promotion.
* **Temp lives in app data.** ``temp/`` and ``scratch/`` always resolve to the
  experiment's app-data temp directory, never to the visible tree.

Containment is checked on the fully resolved path, so ``..`` segments and
symlinks that point outside are rejected. This is a path policy, not an OS
sandbox.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

TEMP_PREFIXES = ("temp", "scratch")

# What an agent may read beyond its project: the app's own libraries, kits and docs (read-only, so a Worker can open a
# kit's PLAYBOOK.md), never the app's secrets. Credentials live under ``<app>/.credentials``.
APP_DIR = Path(__file__).resolve().parent.parent
APP_READ_DIRS = ("kits", "workflows", "libs", "kernel", "shape", "shape_tools", "docs")
APP_READ_FILES = ("tools/CATALOG.md", "README.md", "design.md")
_SECRET_PARTS = {".credentials", "credentials", ".ssh", ".aws", ".gnupg"}
_SECRET_FILES = {"ai_config.json", "compute_config.json", "projects_registry.json", "credentials_data.json"}
from kernel.world_manifest import FORM_FILES as _FORMS

PROJECT_LEVEL_HINTS = ("project/", "assets/", *_FORMS.values(), "world.json", "project.json")


class PolicyError(PermissionError):
    """Raised when a path is outside what the agent may touch."""


def is_secret(path: Path) -> bool:
    """Credential stores and key files: never readable by an agent, wherever they are."""
    parts = {p.lower() for p in Path(path).parts}
    name = Path(path).name.lower()
    return (
        bool(parts & _SECRET_PARTS)
        or name in _SECRET_FILES
        or name.startswith(".env")
        or name.endswith((".pem", ".key", ".p12", ".pfx"))
    )


def app_read_roots() -> tuple[Path, ...]:
    return tuple((APP_DIR / d).resolve() for d in APP_READ_DIRS)


def in_app_readable(path: Path) -> bool:
    path = Path(path).resolve()
    if is_secret(path):
        return False
    if any(_inside(path, r) for r in app_read_roots()):
        return True
    return any(path == (APP_DIR / f).resolve() for f in APP_READ_FILES)


def _inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


@dataclass(frozen=True)
class FsPolicy:
    experiment_dir: Path
    temp_dir: Path
    project_dir: Path | None = None
    extra_write_roots: tuple[Path, ...] = ()

    @classmethod
    def for_experiment(cls, experiment: Any, project: Any = None) -> "FsPolicy":
        roots = tuple(
            Path(getattr(experiment, name)).resolve()
            for name in ("cache_dir", "jobs_dir", "backups_dir")
            if getattr(experiment, name, None) is not None
        )
        project_dir = getattr(project, "dir", None)
        return cls(
            experiment_dir=Path(experiment.dir).resolve(),
            temp_dir=Path(experiment.temp_dir).resolve(),
            project_dir=Path(project_dir).resolve() if project_dir else None,
            extra_write_roots=roots,
        )

    @property
    def write_roots(self) -> tuple[Path, ...]:
        return (self.experiment_dir, self.temp_dir, *self.extra_write_roots)

    # ------------------------------------------------------------------ writes
    def resolve_write(self, path: str | Path) -> Path:
        raw = str(path).replace("\\", "/").strip()
        if not raw:
            raise PolicyError("empty path")
        head = raw.split("/", 1)[0]
        if head in TEMP_PREFIXES:
            rest = raw.split("/", 1)[1] if "/" in raw else "."
            target = (self.temp_dir / rest).resolve()
            if not _inside(target, self.temp_dir):
                raise PolicyError(f"path escapes the experiment temp directory: {path}")
            return target

        clean = raw
        if clean.startswith(PROJECT_LEVEL_HINTS) or clean.rstrip("/") in PROJECT_LEVEL_HINTS:
            raise PolicyError(
                f"'{path}' is a project-level file. Experiments cannot modify it; "
                "write a copy inside the experiment (for example under overlays/) instead."
            )
        candidate = Path(clean)
        target = candidate.resolve() if candidate.is_absolute() else (self.experiment_dir / candidate).resolve()
        if not any(_inside(target, root) for root in self.write_roots):
            raise PolicyError(f"path is outside the active experiment: {path}")
        pinned = self.experiment_dir / "world"
        if _inside(target, pinned) or target == pinned:
            raise PolicyError(
                f"'{path}' is this experiment's pinned world (read-only, hash-locked). "
                "Describe what this experiment adds or changes under overlays/ instead."
            )
        return target

    # ------------------------------------------------------------------- reads
    def _readable_roots(self) -> tuple[Path, ...]:
        roots = [self.experiment_dir, self.temp_dir.parent]
        if self.project_dir is not None:
            roots.append(self.project_dir)
        return tuple(roots)

    def resolve_read(self, path: str | Path) -> Path:
        """Reads stay in the project, this experiment's app data and the app's own libraries, kits and docs.
        Relative paths try the experiment, its artifacts, the project, then the app. Secrets are never readable."""
        raw = str(path).replace("\\", "/").strip()
        head = raw.split("/", 1)[0]
        if head in TEMP_PREFIXES:
            rest = raw.split("/", 1)[1] if "/" in raw else "."
            target = (self.temp_dir / rest).resolve()
        else:
            candidate = Path(raw).expanduser()
            if candidate.is_absolute():
                target = candidate.resolve()
            else:
                target = None
                for base in (self.experiment_dir, self.experiment_dir / "artifacts", self.project_dir, APP_DIR):
                    if base is not None and (base / candidate).resolve().exists():
                        target = (base / candidate).resolve()
                        break
                if target is None:
                    target = (self.experiment_dir / candidate).resolve()
        if is_secret(target):
            raise PolicyError(f"'{path}' holds credentials or keys and cannot be read.")
        if not (any(_inside(target, r) for r in self._readable_roots()) or in_app_readable(target)):
            raise PolicyError(f"'{path}' is outside this project. Reads stay in the project, the experiment and the app's libraries, kits and docs.")
        return target


# ---------------------------------------------------------------- tool bodies
def write_text(policy: FsPolicy | None, path: str, content: str) -> str:
    if policy is None:
        return "Error: no active experiment. Start or open an experiment before writing files."
    try:
        target = policy.resolve_write(path)
    except PolicyError as exc:
        return f"Error: {exc}"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        lines = content.count("\n") + (1 if content else 0)
        return f"Successfully wrote {lines} lines to {target.name} ({target.stat().st_size} bytes)."
    except Exception as exc:
        return f"Error writing file {path}: {exc}"


def edit_text(policy: FsPolicy | None, path: str, target: str, replacement: str) -> str:
    if policy is None:
        return "Error: no active experiment. Start or open an experiment before editing files."
    try:
        fpath = policy.resolve_write(path)
    except PolicyError as exc:
        return f"Error: {exc}"
    if not fpath.is_file():
        return f"Error: File not found in the experiment: {path}"
    try:
        content = fpath.read_text(encoding="utf-8")
        if target not in content:
            return f"Error: Target text not found in {path}. Make sure whitespace and casing match exactly."
        count = content.count(target)
        if count > 1:
            return (f"Error: Target text appears {count} times in {path}; nothing was changed. "
                    "Include more surrounding text so it matches exactly once.")
        fpath.write_text(content.replace(target, replacement), encoding="utf-8")
        return f"Successfully replaced the target in {path}."
    except Exception as exc:
        return f"Error editing {path}: {exc}"


def read_text(policy: FsPolicy | None, path: str, offset: int = 0, limit: int = 2000) -> str:
    if policy is None:
        return "Error: no active project to read from."
    try:
        target = policy.resolve_read(path)
    except PolicyError as exc:
        return f"Error: {exc}"
    if not target.is_file():
        return f"Error: File not found: {path}"
    try:
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        total = len(lines)
        out = [f"--- File: {path} (Lines {offset + 1}-{min(offset + limit, total)} of {total}) ---"]
        for i, line in enumerate(lines[offset: offset + limit], start=offset + 1):
            out.append(f"{i:4d} | {line}")
        return "\n".join(out)
    except Exception as exc:
        return f"Error reading {path}: {exc}"


__all__ = ["FsPolicy", "PolicyError", "write_text", "edit_text", "read_text", "TEMP_PREFIXES"]
