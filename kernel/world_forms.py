"""A world is one thing kept in several forms; a workflow asks for the form it needs and gets it.

    forms:   mjcf (world.xml)   physics          blender (scene.blend)   final renders
             gltf (scene.glb)   viewing/sharing  raster2d / svg2d        maps and agents on a plane

``provide(project_dir, "mjcf")`` returns the project's world in that form, making it from another form when it
does not exist yet (a Blender scene is compiled into a physics model the first time a simulation needs one).
``pinned(experiment_dir, project_dir, form)`` does the same for an experiment's pinned copy.
When a form cannot be made from what exists, ``WorldFormUnavailable`` says what exists and what to do.

Only paths are used so kernels and child processes can import this module.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from .world_manifest import FORM_FILES, detect_forms

FORM_LABEL = {"mjcf": "MuJoCo physics model", "blender": "Blender scene", "gltf": "glTF model", "raster2d": "2D image world", "svg2d": "2D vector world"}
ALIASES = {"mujoco": "mjcf", "xml": "mjcf", "physics": "mjcf", "blend": "blender", "glb": "gltf", "2d": "raster2d", "png": "raster2d", "svg": "svg2d"}
# form -> forms it can be made from, tried in order
MAKEABLE_FROM = {"mjcf": ("blender",), "gltf": ("blender", "mjcf")}


class WorldFormUnavailable(RuntimeError):
    """The requested form does not exist and cannot be made from the forms that do."""


def normalise(form: str) -> str:
    f = ALIASES.get(form.lower(), form.lower())
    if f not in FORM_FILES:
        raise ValueError(f"unknown world form {form!r}; use one of {', '.join(FORM_FILES)}")
    return f


def available(project_dir: str | Path) -> dict[str, str]:
    """Forms that exist now: {form: file name}."""
    return detect_forms(project_dir)


def can_provide(project_dir: str | Path, form: str) -> bool:
    form = normalise(form)
    have = available(project_dir)
    return form in have or any(src in have for src in MAKEABLE_FROM.get(form, ()))


def explain(project_dir: str | Path, form: str) -> str:
    have = available(project_dir)
    form = normalise(form)
    if not have:
        return f"This project has no world yet. Generate or import one first (a {FORM_LABEL[form]} is needed here)."
    have_s = ", ".join(f"{FORM_LABEL[f]} ({n})" for f, n in have.items())
    makeable = [FORM_LABEL[s] for s in MAKEABLE_FROM.get(form, ())]
    how = f"A {FORM_LABEL[form]} can be made from a {' or '.join(makeable)}." if makeable else f"A {FORM_LABEL[form]} cannot be made from the other forms automatically."
    return f"The world exists as {have_s}, not as a {FORM_LABEL[form]}. {how} Import or generate that form, or use the open experiment to build one."


def _compile_mjcf(project_dir: Path, reporter) -> None:
    from shape.utils.blend_to_mujoco import BlendToMuJoCo, DEFAULT_QUALITY
    BlendToMuJoCo(blend_path=project_dir / "scene.blend", out_dir=project_dir, quality=DEFAULT_QUALITY, validate=False, cache=True, verbose=False,
                  xml_name="world.xml", metadata_dir=project_dir / "source" / "blend-to-mujoco", reporter=reporter,
                  progress_phase="Compile Physics").convert()


def _export_gltf(project_dir: Path, reporter) -> None:
    if (project_dir / FORM_FILES["blender"]).is_file():
        from shape_tools.export import export_glb
        export_glb(project_dir / "scene.blend", project_dir / "scene.glb")
    else:                                                          # a physics-only world: export its geoms directly
        from .mjcf_to_gltf import export
        export(project_dir / FORM_FILES["mjcf"], project_dir / "scene.glb")


_MAKERS: dict[str, Callable] = {"mjcf": _compile_mjcf, "gltf": _export_gltf}


def provide(project_dir: str | Path, form: str, *, reporter=None) -> Path:
    """The project's world in `form`, made from another form when needed. Raises WorldFormUnavailable."""
    project_dir, form = Path(project_dir), normalise(form)
    target = project_dir / FORM_FILES[form]
    if target.is_file():
        return target
    if not can_provide(project_dir, form):
        raise WorldFormUnavailable(explain(project_dir, form))
    have = available(project_dir)
    source = next(src for src in MAKEABLE_FROM[form] if src in have)
    if reporter is not None and hasattr(reporter, "phase_started"):
        reporter.phase_started("Preparing the world", f"making the {FORM_LABEL[form]} from the {FORM_LABEL[source]}")
    try:
        _MAKERS[form](project_dir, reporter)
    except WorldFormUnavailable:
        raise
    except Exception as exc:                                      # converter failures surface with the reason, not a traceback
        reason = getattr(exc, "summary", None) or f"{type(exc).__name__}: {exc}"
        raise WorldFormUnavailable(f"The {FORM_LABEL[form]} could not be made from the {FORM_LABEL[source]}: {reason}") from exc
    if not target.is_file():
        raise WorldFormUnavailable(f"The {FORM_LABEL[form]} was not produced from the {FORM_LABEL[source]}.")
    return target


def pinned(experiment_dir: str | Path, project_dir: str | Path, form: str, *, blob_dir=None, reporter=None) -> Path:
    """The experiment's pinned copy of the world in `form` (pins it from the project first, making the form if needed)."""
    from . import world_bundle as wb
    form = normalise(form)
    fname = FORM_FILES[form]
    exp, proj = Path(experiment_dir), Path(project_dir)
    lock = wb.read_lock(exp)
    if lock is None or fname not in lock.get("files", {}):
        provide(proj, form, reporter=reporter)
        wb.snapshot_world(proj, exp, blob_dir=blob_dir, refresh=lock is not None, require=fname)
    problems = wb.verify_world(exp)
    if problems:
        raise wb.WorldError(f"pinned world of {exp.name} no longer matches world.lock: {problems[:3]}")
    p = wb.world_dir(exp) / fname
    if not p.is_file():
        raise WorldFormUnavailable(explain(proj, form))
    return p
