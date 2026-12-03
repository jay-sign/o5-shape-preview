"""The world is a project-level asset; every experiment works on its own pinned copy.

Project (canonical)                Experiment (pinned snapshot)
  world.xml, world.json,    ──►      experiments/<id>/world/   (read-only, with world.lock)
  scene.blend, scene.glb,            experiments/<id>/overlays/ (what this experiment adds or changes)
  assets/

* ``snapshot_world`` copies the project's world bundle into the experiment once and
  records every file's SHA-256 in ``world.lock``. Large files (default 8 MB) go into a
  content-addressed blob store (app data) and are linked in, so ten experiments on a
  300 MB scene do not cost 3 GB.
* Solvers and renderers load ``experiment/world/…``, never the project file, so later
  project changes cannot silently change an old experiment.
* ``verify_world`` re-hashes the snapshot; a mismatch means the pinned world was tampered with.
* ``promote_world`` is the only path that writes the project's world from an experiment.
  It needs explicit confirmation and keeps the previous project world in a history folder.

Only paths are used here (no Project/Experiment objects) so kernels and children can import it.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import time
from pathlib import Path
from typing import Any

WORLD_DIRNAME = "world"
LOCK_NAME = "world.lock"
BUNDLE_FILES = ("world.xml", "world.json", "scene.blend", "scene.glb", "world.png", "world.svg")
BUNDLE_DIRS = ("assets",)
LARGE_BYTES = 8 * 1024 * 1024


class WorldError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _bundle_files(project_dir: Path) -> list[Path]:
    files: list[Path] = [project_dir / n for n in BUNDLE_FILES if (project_dir / n).is_file()]
    for d in BUNDLE_DIRS:
        root = project_dir / d
        if root.is_dir():
            files.extend(sorted(p for p in root.rglob("*") if p.is_file() and not p.is_symlink()))
    return files


def has_world_in_any_form(project_dir: str | Path) -> bool:
    """The project has a world in at least one form (world.xml, scene.blend, scene.glb, a 2D file)."""
    from .world_forms import available
    return bool(available(project_dir))


def has_project_world(project_dir: str | Path) -> bool:
    """A simulation-ready world exists: world.xml is what every solver loads (a lone scene.blend is not enough)."""
    return (Path(project_dir) / "world.xml").is_file()


def world_dir(experiment_dir: str | Path) -> Path:
    return Path(experiment_dir) / WORLD_DIRNAME


def lock_path(experiment_dir: str | Path) -> Path:
    return world_dir(experiment_dir) / LOCK_NAME


def read_lock(experiment_dir: str | Path) -> dict[str, Any] | None:
    path = lock_path(experiment_dir)
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _readonly(path: Path) -> None:
    try:
        path.chmod(stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    except OSError:
        pass


def _writable(path: Path) -> None:
    try:
        path.chmod(stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
    except OSError:
        pass


def _unlock_tree(root: Path) -> None:
    for p in [root, *root.rglob("*")]:
        if p.is_symlink():
            continue
        try:
            p.chmod(0o755 if p.is_dir() else 0o644)
        except OSError:
            pass


def _lock_dirs(root: Path) -> None:
    """Read-only directories too, so new files cannot be slipped into the pinned world (defence in depth; the agent policy blocks it first)."""
    for d in sorted([root, *[p for p in root.rglob("*") if p.is_dir()]], key=lambda x: -len(x.parts)):
        try:
            d.chmod(0o555)
        except OSError:
            pass


def _write_lock(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def snapshot_world(project_dir: str | Path, experiment_dir: str | Path, *, blob_dir: str | Path | None = None,
                   refresh: bool = False, large_bytes: int = LARGE_BYTES, require: str = "world.xml") -> Path | None:
    """Pin the project's world into the experiment. Returns the snapshot dir, or None if the project has no world.

    An existing snapshot is kept (that is the point); pass ``refresh=True`` for an explicit,
    user-requested re-pin.
    """
    project_dir, experiment_dir = Path(project_dir), Path(experiment_dir)
    target = world_dir(experiment_dir)
    if lock_path(experiment_dir).is_file() and not refresh:
        return target
    sources = _bundle_files(project_dir)
    if not sources or not (project_dir / require).is_file():
        # Nothing simulatable yet (for example a scene.blend whose conversion failed). Do not pin a world-less
        # snapshot: the lock would keep it that way even after the project gets a real world.
        return None
    if target.exists():
        _unlock_tree(target)
        shutil.rmtree(target)
    target.mkdir(parents=True)
    files: dict[str, dict[str, Any]] = {}
    blobs = Path(blob_dir) if blob_dir is not None else None
    for src in sources:
        rel = src.relative_to(project_dir).as_posix()
        digest, size = _sha256(src), src.stat().st_size
        dst = target / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        mode = "copy"
        if blobs is not None and size >= large_bytes:
            blobs.mkdir(parents=True, exist_ok=True)
            blob = blobs / digest
            if not blob.exists():
                tmp = blobs / f".{digest}.part"
                shutil.copyfile(src, tmp)
                os.replace(tmp, blob)
                _readonly(blob)
            try:
                os.symlink(blob, dst)
                mode = "blob"
            except OSError:
                shutil.copyfile(src, dst)
        else:
            shutil.copyfile(src, dst)
        if mode == "copy":
            _readonly(dst)
        files[rel] = {"sha256": digest, "size": size, "mode": mode}
    lock = {"version": 1, "pinned_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "files": files,
            "bundle_sha256": hashlib.sha256(json.dumps({k: v["sha256"] for k, v in sorted(files.items())}).encode()).hexdigest()}
    _write_lock(target / LOCK_NAME, json.dumps(lock, indent=2, sort_keys=True))
    _lock_dirs(target)
    return target


def verify_world(experiment_dir: str | Path) -> list[str]:
    """Return a list of problems (empty if the pinned world is intact)."""
    lock = read_lock(experiment_dir)
    if lock is None:
        return ["no world.lock"]
    root = world_dir(experiment_dir)
    problems = []
    for rel, meta in lock["files"].items():
        p = root / rel
        if not p.is_file():
            problems.append(f"missing: {rel}")
        elif _sha256(p) != meta["sha256"]:
            problems.append(f"modified: {rel}")
    return problems


def world_xml(experiment_dir: str | Path, project_dir: str | Path | None = None, *, blob_dir: str | Path | None = None) -> Path | None:
    """The experiment's pinned world.xml, pinning it lazily from the project if needed. Verified on use."""
    exp = Path(experiment_dir)
    lock = read_lock(exp)
    if lock is not None and "world.xml" not in lock.get("files", {}) and project_dir is not None \
            and (Path(project_dir) / "world.xml").is_file():
        # Pinned before the project had a world.xml (nothing could have run on it): pin the real world now.
        snapshot_world(project_dir, exp, blob_dir=blob_dir, refresh=True)
        lock = read_lock(exp)
    if lock is None:
        if project_dir is None:
            return None
        if snapshot_world(project_dir, exp, blob_dir=blob_dir) is None:
            # no world.xml yet: if the world exists in another form (a Blender scene), make the physics model from it now
            from . import world_forms as wf
            if not wf.available(project_dir):
                return None
            try:
                return wf.pinned(exp, project_dir, "mjcf", blob_dir=blob_dir)
            except wf.WorldFormUnavailable:
                return None            # callers that need the reason ask world_file("mjcf"), which raises with it
    problems = verify_world(exp)
    if problems:
        raise WorldError(f"pinned world of {exp.name} no longer matches world.lock: {problems[:3]}")
    p = world_dir(exp) / "world.xml"
    return p if p.is_file() else None


def bundle_sha256(experiment_dir: str | Path) -> str | None:
    lock = read_lock(experiment_dir)
    return lock["bundle_sha256"] if lock else None


def promote_world(project_dir: str | Path, experiment_dir: str | Path, *, confirmed: bool, history_dir: str | Path) -> dict[str, Any]:
    """Write an experiment's world back to the project. Needs ``confirmed=True``; keeps the old world in ``history_dir``."""
    if confirmed is not True:
        raise WorldError("promotion changes the project's world for every experiment; it needs explicit user confirmation")
    problems = verify_world(experiment_dir)
    if problems:
        raise WorldError(f"cannot promote a world that fails verification: {problems[:3]}")
    project_dir, exp_world = Path(project_dir), world_dir(experiment_dir)
    lock = read_lock(experiment_dir)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = Path(history_dir) / stamp
    backup.mkdir(parents=True, exist_ok=True)
    changed, added = [], []
    for rel in lock["files"]:
        dst = project_dir / rel
        new_hash = lock["files"][rel]["sha256"]
        if dst.is_file():
            if _sha256(dst) == new_hash:
                continue
            (backup / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, backup / rel)
            changed.append(rel)
        else:
            added.append(rel)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(exp_world / rel, dst)
        _writable(dst)
    return {"changed": changed, "added": added, "previous_world": str(backup)}
