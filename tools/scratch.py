"""The one place temporary working files are created.

All disposable work (frame sequences, probe scripts, converter scratch) lives in
the app-data tree, never in the visible project and never in the system temp.

Resolution order for the base directory:
1. the active experiment's app-data ``temp`` directory (tool scope),
2. ``$O5_TEMP_DIR`` (set for child processes such as the Blender runner),
3. ``<app data root>/temp``.
"""
from __future__ import annotations

import os
import shutil
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path


def temp_base() -> Path:
    base: Path | None = None
    try:
        from .tool_scope import tool_scope
        base = tool_scope.temp_dir
    except Exception:
        base = None
    if base is None and os.environ.get("O5_TEMP_DIR"):
        base = Path(os.environ["O5_TEMP_DIR"]).expanduser()
    if base is None:
        from project import default_app_data_dir
        base = default_app_data_dir() / "temp"
    base.mkdir(parents=True, exist_ok=True)
    return base.resolve()


def make_scratch(prefix: str = "work_") -> Path:
    """Create a fresh directory under the app-data temp base."""
    return Path(tempfile.mkdtemp(prefix=prefix, dir=temp_base()))


@contextmanager
def scratch(prefix: str = "work_"):
    """A scratch directory that is removed afterwards, even on error."""
    path = make_scratch(prefix)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def prune(directory: str | Path, max_age_days: float = 7.0, *, keep: tuple[str, ...] = ()) -> int:
    """Delete top-level entries older than ``max_age_days``; returns how many were removed."""
    root = Path(directory)
    if not root.is_dir():
        return 0
    cutoff = time.time() - max_age_days * 86400
    removed = 0
    for entry in root.iterdir():
        if entry.name in keep:
            continue
        try:
            if entry.stat().st_mtime < cutoff:
                shutil.rmtree(entry, ignore_errors=True) if entry.is_dir() else entry.unlink()
                removed += 1
        except OSError:
            continue
    return removed


def prune_experiment(experiment, *, temp_days: float = 1.0, jobs_days: float = 30.0, backups_days: float = 30.0) -> dict[str, int]:
    """Retention for one experiment's disposable app-data. Cache is left alone (regenerable, size-managed elsewhere)."""
    return {
        "temp": prune(experiment.temp_dir, temp_days),
        "jobs": prune(experiment.jobs_dir, jobs_days),
        "backups": prune(experiment.backups_dir, backups_days),
    }
