"""Runtime symbol & module introspection for Main Agent and Worker.

Works identically in source checkouts and compiled (.pyc, optimize=1) release
bundles because Python preserves docstrings and inspect.signature metadata.
"""
from __future__ import annotations

import importlib
import inspect
from typing import Any

import libs_path  # noqa: F401
from ai import ToolCollection

_MAX_OUTPUT_CHARS = 8000

_TOP_INDEX = (
    "Key importable modules (call inspect_api('<module_or_symbol>') for exact signatures & docstrings):\n"
    "- evolab: 2D agent evolution, World, World.from_project, World.from_image, Species, Brain, Body, Experiment, Study, templates\n"
    "- evolab.creatures: 6x5 soft-body creature Lab (run/back/jump/reach across terrains), gait_page (interactive Gait Lab HTML), race videos\n"
    "- evolab.village: multi-district puzzle village generator, village_experiment, village_study_data, build_diorama_html (3D Three.js), build_live_html (2D)\n"
    "- evolab.plots: plot_progress, plot_brain, plot_open, report, plot_portrait, plot_traits, plot_genotype, plot_gallery, plot_organs, plot_tradeoffs, plot_lineages\n"
    "- evolab.render: render_sim, render_sim_frames, record_mp4, record_gif, get_font\n"
    "- evolab.playground: export_replay (interactive HTML canvas replay builder)\n"
    "- evolab.theme: tokens, LIGHT, DARK, SPECIES, MATERIALS\n"
    "- agentforge: QLearningTrainer, RLTask, Simulation, GridNavigation, GridEvacuation, PointNavigation, BipedTerrain, CMAES, GeneticAlgorithm, MAPElites (+ lazy PPOTrainer, SACTrainer, SB3Trainer when PyTorch is installed)\n"
    "- agentforge.evolve.slime & agentforge.evolve.creatures: spring-mass slime evolution (native C + NumPy fallback) and articulated MuJoCo spine/leg race evolution + offline Three.js HTML pages\n"
    "- agentforge.envs.terrain_driving: 2D terrain heightfield car navigation, Scenario.from_world_2d/from_project_world, pretrained controller weights, export_replay_html\n"
    "- cityflow: City, Network, compare, assign, simulate, render_png, render_video, render_comparison_video, animate, build_report\n"
    "- cityflow.event & cityflow.stadium_page: stadium event wave egress simulation, Stadium Night Three.js 3D visual builder\n"
    "- o5_studio: build_toolkit, publish_results, Workspace, resolve, THEMES, fonts\n"
    "- o5_studio.fonts: path, pil, register_matplotlib, PAIRINGS\n"
    "- kernel.world_2d & kernel.world_electorate: 2D SVG/PNG world helpers including electorate maps & RCV simulations\n"
    "- kernel.lab: policy, creature, evolution, society, traffic, flood, epidemic, planets\n"
    "- kits.{impact.crush, robot.parkour, robot.parkour_scene, blender_physics.presets}: structural car crush FE/voxel pipeline, authored biped parkour IK & Blender procedural ruins/camper/classroom/orbital scene starters\n"
    "- shape.parts: MuJoCo procedural bodies (payload_container, shear_building, ground_shaker, domino_chain, hinged_bell, ramp, box, ball)"
)


def _short_doc(obj: Any, *, full: bool = False) -> str:
    doc = inspect.getdoc(obj) or ""
    if not doc:
        return ""
    if full:
        return doc
    first = doc.splitlines()[0].strip()
    return first[:160] + ("..." if len(first) > 160 else "")


def _safe_sig(obj: Any) -> str:
    try:
        return str(inspect.signature(obj))
    except (ValueError, TypeError):
        return "(...)"


def _resolve_target(target: str) -> tuple[Any, str] | tuple[None, str]:
    clean = str(target or "").strip().strip("`")
    parts = [p for p in clean.split(".") if p]
    if not parts:
        return None, "empty target"
    if any(p.startswith("__") for p in parts):
        return None, f"refusing private/dunder attribute lookup: {clean}"

    # Longest dotted prefix that imports cleanly as a module.
    mod = None
    split_at = 0
    for i in range(len(parts), 0, -1):
        mod_name = ".".join(parts[:i])
        try:
            mod = importlib.import_module(mod_name)
            split_at = i
            break
        except Exception:
            continue
    if mod is None:
        return None, f"could not import module for '{clean}'"

    cur: Any = mod
    for attr in parts[split_at:]:
        if attr.startswith("__"):
            return None, f"refusing private/dunder attribute '{attr}'"
        if not hasattr(cur, attr):
            return None, f"'{clean}' has no attribute '{attr}'"
        cur = getattr(cur, attr)
    return cur, clean


def _format_module(mod: Any, label: str) -> str:
    lines = [f"Module: {label}"]
    doc = _short_doc(mod, full=True)
    if doc:
        lines.append("\n" + "\n".join(doc.splitlines()[:10]))
    names = getattr(mod, "__all__", None)
    if not names:
        names = [n for n in sorted(vars(mod)) if not n.startswith("_")]
    funcs, classes, modules, other = [], [], [], []
    mod_prefix = getattr(mod, "__name__", "").split(".")[0]
    for n in names:
        try:
            v = getattr(mod, n)
        except Exception:
            continue
        if inspect.ismodule(v):
            modules.append(n)
        elif inspect.isclass(v):
            d = _short_doc(v)
            classes.append(f"  class {n}{_safe_sig(v)}" + (f"  # {d}" if d else ""))
        elif callable(v):
            if mod_prefix and not getattr(v, "__module__", mod_prefix).startswith(mod_prefix) and not getattr(mod, "__all__", None):
                continue
            d = _short_doc(v)
            funcs.append(f"  {n}{_safe_sig(v)}" + (f"  # {d}" if d else ""))
        else:
            other.append(n)
    if modules:
        lines.append("\nSubmodules: " + ", ".join(modules[:30]))
    if classes:
        lines.append("\nClasses:\n" + "\n".join(classes[:40]))
    if funcs:
        lines.append("\nFunctions:\n" + "\n".join(funcs[:60]))
    if other:
        lines.append("\nConstants: " + ", ".join(other[:30]))
    return "\n".join(lines)


def _format_class(cls: type, label: str) -> str:
    lines = [f"Class: {label}{_safe_sig(cls)}"]
    doc = _short_doc(cls, full=True)
    if doc:
        lines.append("\n" + doc)
    methods = []
    for name in sorted(dir(cls)):
        if name.startswith("_"):
            continue
        try:
            raw = inspect.getattr_static(cls, name)
            val = getattr(cls, name)
        except Exception:
            continue
        if isinstance(raw, property):
            d = _short_doc(raw.fget)
            methods.append(f"  @property {name}" + (f"  # {d}" if d else ""))
        elif callable(val):
            d = _short_doc(val)
            methods.append(f"  def {name}{_safe_sig(val)}" + (f"  # {d}" if d else ""))
    if methods:
        lines.append("\nMethods:\n" + "\n".join(methods[:60]))
    return "\n".join(lines)


def inspect_api(target: str = "") -> str:
    """Return exact Python signatures and docstrings for any o5 Shape module, class, method, or function.

    Works in both dev and compiled release bundles without reading raw source files.
    Pass '' for a curated index, or a dotted path such as 'evolab.plots',
    'evolab.plots.plot_progress', 'evolab.World', 'agentforge', 'cityflow', or 'o5_studio'.

    Args:
        target: Dotted module, class, method, or function path (e.g. 'evolab.plots' or 'evolab.World.from_project').
    """
    clean = str(target or "").strip()
    if not clean or clean in ("*", "index", "help"):
        return _TOP_INDEX

    obj, resolved_or_err = _resolve_target(clean)
    if obj is None:
        return f"Error: {resolved_or_err}.\n\n{_TOP_INDEX}"

    if inspect.ismodule(obj):
        out = _format_module(obj, resolved_or_err)
    elif inspect.isclass(obj):
        out = _format_class(obj, resolved_or_err)
    elif callable(obj):
        doc = _short_doc(obj, full=True)
        out = f"{resolved_or_err}{_safe_sig(obj)}" + (f"\n\n{doc}" if doc else "")
    else:
        out = f"{resolved_or_err} = {repr(obj)[:400]}"

    if len(out) > _MAX_OUTPUT_CHARS:
        out = out[:_MAX_OUTPUT_CHARS] + "\n... [truncated; inspect a more specific submodule or symbol]"
    return out


api_tools = ToolCollection()
api_tools(inspect_api)

__all__ = ["inspect_api", "api_tools"]
