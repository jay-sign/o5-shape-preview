"""Project-level world creation: the one audited place where a project's world is written.

Workflows never import each other. The ``generate_world`` workflow and the experiment pipeline
(which creates a world when the project has none) both call this library instead.
Creating a world never touches existing experiments: each keeps its own pinned copy (kernel/world_bundle.py).
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from .base import WorkflowContext

DEFAULT_WORLD_XML = (
    '<mujoco model="world">\n'
    '  <compiler angle="radian" coordinate="local" autolimits="true"/>\n'
    '  <option integrator="RK4" timestep="0.002" gravity="0 0 -9.81"/>\n'
    '  <visual>\n'
    '    <headlight ambient="0.4 0.4 0.4" diffuse="0.8 0.8 0.8" specular="0.1 0.1 0.1"/>\n'
    '    <rgba fog="0.1 0.1 0.2 1"/>\n'
    '  </visual>\n'
    '  <asset>\n'
    '    <texture type="skybox" builtin="gradient" rgb1="0.3 0.5 0.7" rgb2="0 0 0" width="512" height="512"/>\n'
    '    <texture name="grid_tex" type="2d" builtin="checker" rgb1="0.25 0.25 0.28" rgb2="0.15 0.15 0.18" width="512" height="512" mark="cross" markrgb="0.8 0.8 0.8"/>\n'
    '    <material name="grid_mat" texture="grid_tex" texrepeat="10 10" reflectance="0.1"/>\n'
    '  </asset>\n'
    '  <worldbody>\n'
    '    <light pos="0 0 10" dir="0 0 -1" directional="true"/>\n'
    '    <geom name="floor" type="plane" size="50 50 0.1" material="grid_mat"/>\n'
    '  </worldbody>\n'
    '</mujoco>\n'
)


def create_default_world_xml(project) -> None:
    project.assets_dir.mkdir(parents=True, exist_ok=True)
    project.world_xml.write_text(DEFAULT_WORLD_XML, encoding="utf-8")


def backup_world(project) -> Path | None:
    """Keep the world that is about to be replaced, so regenerating is never a one-way door."""
    import time
    from kernel.world_bundle import _bundle_files
    files = _bundle_files(project.dir)
    if not files:
        return None
    dest = Path(project.world_history_dir) / f"before-{time.strftime('%Y%m%d-%H%M%S')}"
    for src in files:
        target = dest / src.relative_to(project.dir)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
    return dest


def restore_world(project, backup: Path) -> None:
    """Put a backed-up world bundle back (used when regeneration fails after it started overwriting files)."""
    for src in sorted(p for p in Path(backup).rglob("*") if p.is_file()):
        target = project.dir / src.relative_to(backup)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)


HISTORY_KEEP = 8                    # backups of replaced worlds kept per project


def prune_world_history(project, keep: int = HISTORY_KEEP) -> None:
    """Drop the oldest world backups so repeated regeneration cannot grow the project without bound."""
    try:
        root = Path(project.world_history_dir)
        if not root.is_dir():
            return
        dirs = sorted((d for d in root.iterdir() if d.is_dir() and d.name.startswith("before-")),
                      key=lambda d: d.name)
        for old in dirs[:-keep] if keep > 0 else dirs:
            shutil.rmtree(old, ignore_errors=True)
    except OSError:
        pass


def _warn(reporter, message: str) -> None:
    """Surface a warning through whichever warning hook the reporter has (never raises)."""
    if reporter is None:
        return
    for name in ("warning", "warn", "log_warning"):
        fn = getattr(reporter, name, None)
        if callable(fn):
            try:
                fn(message)
            except Exception:
                pass
            return


def _file_hash(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _failure_marker(project) -> Path:
    return Path(project.source_dir) / "blend-to-mujoco" / "conversion_failed.json"


def previous_conversion_failure(project, blend_path: Path) -> dict | None:
    """The recorded failure for exactly this .blend content, if any (so an unchanged file is not retried forever)."""
    import json
    try:
        data = json.loads(_failure_marker(project).read_text(encoding="utf-8"))
        from shape.utils.blend_to_mujoco import __version__
        # a newer converter may succeed where the old one failed, so the marker is per file content AND version
        if data.get("hash") == _file_hash(Path(blend_path)) and data.get("version") == __version__:
            return data
    except (OSError, ValueError):
        pass
    return None


def _record_failure(project, blend_path: Path, summary: str, stage: str, log_tail: str) -> None:
    import json
    try:
        marker = _failure_marker(project)
        marker.parent.mkdir(parents=True, exist_ok=True)
        from shape.utils.blend_to_mujoco import __version__
        marker.write_text(json.dumps({"hash": _file_hash(Path(blend_path)), "version": __version__, "summary": summary, "stage": stage,
                                      "log_tail": log_tail[-4000:]}, indent=2), encoding="utf-8")
    except OSError:
        pass


def _clear_failure(project) -> None:
    try:
        _failure_marker(project).unlink()
    except OSError:
        pass


def import_blend(project, reporter, source_blend, *, quality: str | None = None,
                 validate: bool = True) -> dict[str, Any]:
    """Convert a .blend into the project's world. Never leaves the project half-written.

    A failed conversion restores the previous world, records the failure (so the same file is not retried on
    every open), warns through the reporter and returns ``success: False`` with a short reason.
    """
    from shape.utils.blend_to_mujoco import BlendToMuJoCo, DEFAULT_QUALITY
    blend_path = Path(source_blend).resolve()
    if not blend_path.exists():
        raise FileNotFoundError(f"Blend file not found: {blend_path}")
    if reporter and hasattr(reporter, "phase_started"):
        reporter.phase_started("World Setup", f"Compiling {blend_path.name} into physical simulation assets...")

    previous_world = backup_world(project)
    project.source_dir.mkdir(parents=True, exist_ok=True)
    imported_blend = project.source_dir / "world.blend"
    if not (imported_blend.exists() and blend_path.samefile(imported_blend)):
        shutil.copy2(blend_path, imported_blend)
    try:
        result = BlendToMuJoCo(imported_blend, project.dir, quality=quality or DEFAULT_QUALITY,
                               validate=validate, xml_name=project.world_xml.name,
                               metadata_dir=project.source_dir / "blend-to-mujoco", reporter=reporter).convert()
    except Exception as exc:
        summary = getattr(exc, "summary", None) or f"{type(exc).__name__}: {exc}"
        cancelled = "cancelled" in str(exc).lower()
        if previous_world is not None:
            try:
                restore_world(project, previous_world)
            except OSError:
                pass
        if not cancelled:
            _record_failure(project, imported_blend, summary, getattr(exc, "stage", ""), getattr(exc, "log_tail", ""))
            _warn(reporter, f"Could not compile {blend_path.name} into physical assets: {summary}")
        prune_world_history(project)
        return {"success": False, "error": summary, "cancelled": cancelled,
                "world_xml": str(project.world_xml) if project.world_xml.is_file() else None,
                "previous_world": str(previous_world) if previous_world else None,
                "summary": (f"Importing {blend_path.name} failed: {summary}. "
                            + ("The previous world was kept." if previous_world else "No world was created."))}
    _clear_failure(project)
    _refresh_manifest(project)
    prune_world_history(project)
    report_warnings = list((getattr(result, "report", None) or {}).get("warnings", []))
    for w in report_warnings[:10]:
        _warn(reporter, f"{blend_path.name}: {w}")
    if reporter and hasattr(reporter, "phase_started"):
        reporter.phase_started("World Ready", "3D physics environment compiled successfully.")
    return {"success": True, "world_xml": str(project.world_xml), "blend_path": str(imported_blend),
            "warnings": report_warnings,
            "summary": f"Imported 3D scene from {blend_path.name} into MuJoCo world."
                       + (f" {len(report_warnings)} conversion warning(s); see source/blend-to-mujoco/report.md."
                          if report_warnings else "")}


def create_world(ctx: WorkflowContext, prompt: str | None = None, references: list[str] | None = None,
                 source_blend: str | Path | None = None) -> dict[str, Any]:
    """Create or replace the project's world from a .blend import or a visual description."""
    project, reporter = ctx.project, ctx.reporter

    if source_blend:
        return import_blend(project, reporter, source_blend)

    previous_world = backup_world(project)
    effective_prompt = prompt or "A physics simulation environment with flat ground and open space."
    from shape.environment import Environment

    used_fallback = False
    failure: str | None = None
    try:
        env = Environment(
            project,
            reporter=reporter,
            files=references,
            model=getattr(ctx, "model", None),
            client_type=getattr(ctx, "client_type", None),
            ai_config_dir=getattr(ctx, "ai_config_dir", None) or getattr(ctx, "compute_config_dir", None),
            codex_reasoning_effort=getattr(ctx, "codex_reasoning_effort", None),
            guidance_drainer=getattr(ctx, "drain_guidance", None),
            guidance_peek=getattr(ctx, "has_guidance", None),
        )
        if hasattr(ctx, "extra") and ctx.extra.get("world"):
            ctx.extra["world"]._active_env = env
        env.generate(effective_prompt)
        used_fallback = bool(getattr(env, "used_fallback", False))
    except NotImplementedError:
        if not project.world_xml.is_file():
            create_default_world_xml(project)
    except Exception as exc:
        failure = f"{type(exc).__name__}: {exc}"
        if previous_world is not None:
            try:
                restore_world(project, previous_world)     # keep the user's last good world rather than a half-written one
            except OSError:
                pass
        _warn(reporter, f"World generation encountered an error: {exc}")
        if not project.world_xml.is_file():
            create_default_world_xml(project)
            used_fallback = True

    blend_path, glb_path = project.dir / "scene.blend", project.dir / "scene.glb"
    _refresh_manifest(project)
    prune_world_history(project)
    ok = project.world_xml.is_file() and failure is None
    result = {
        "success": ok,
        "world_xml": str(project.world_xml),
        "blend_path": str(blend_path) if blend_path.is_file() else None,
        "glb_path": str(glb_path) if glb_path.is_file() else None,
        "used_fallback": used_fallback,
        "previous_world": str(previous_world) if previous_world else None,
        "summary": (f"3D World generation completed for prompt: '{effective_prompt}'." if ok else
                    f"World generation failed ({failure}). "
                    + ("A plain default world was created instead." if used_fallback else "The previous world was kept." if previous_world else "No world was created.")),
    }
    if failure:
        result["error"] = failure
    return result


def _refresh_manifest(project) -> None:
    """Keep world.json in step with the world that was just (re)created."""
    try:
        from kernel.world_manifest import derive_from_mjcf, write_manifest, ensure_manifest
        if project.world_xml.is_file():
            write_manifest(derive_from_mjcf(project.world_xml), project.dir)
        else:
            ensure_manifest(project.dir)
    except Exception as exc:       # not fatal, but never silent: a stale manifest breaks experiment pinning later
        print(f"Warning: could not refresh world.json: {type(exc).__name__}: {exc}", flush=True)


def ensure_project_world(ctx: WorkflowContext, prompt: str) -> bool:
    """Create a world only if the project has none (never replaces one). Returns True if one was created."""
    from kernel.world_bundle import has_world_in_any_form
    if has_world_in_any_form(ctx.project.dir):
        return False          # a world in any form counts: a Blender-only project must not be regenerated over
    create_world(ctx, prompt=f"Environment for experiment: {prompt}")
    return has_world_in_any_form(ctx.project.dir)
