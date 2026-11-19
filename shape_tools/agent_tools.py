"""The design tools, as the coder agent sees them.

One tool per generator rather than one ``design(kind=...)`` tool, because the
kind decides what the description should even talk about - a rock has a seed and
a silhouette, a city has 153 parameters and a street grid - and a tool's
docstring is the only place to say so. The bodies are all one line into
:mod:`shape_tools.design`.

    from shape_tools import agent_tools

    agent_tools.bind(agent, project_dir=work_dir)
    agent.tools.include(agent_tools.shape_tools)

Each ``design_*`` call spends a sub-agent and a few Blender processes, and hands
back a verified ``st.make(...)`` snippet plus the render it was judged on. The
render is attached to the *result*, so the coder sees the object it is about to
paste into the scene.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from . import design, lighting, registry, surfaces

if str(registry.REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(registry.REPO_ROOT))

from ai import ToolCollection, ToolResponse  # noqa: E402

#: Include this in the agent's ToolKit. Bind first.
shape_tools = ToolCollection()

#: Re-exported so a caller needs one import, not two.
bind = design.bind


# ---------------------------------------------------------------------------
# Review convergence tracking
# ---------------------------------------------------------------------------

_review_history: list[dict[str, Any]] = []


def reset_review_state():
    """Reset review finding history. Called at the start of each build phase."""
    global _review_history
    _review_history = []


def _similar(a: str, b: str) -> bool:
    """Quick check: are two finding signatures about the same thing?
    If 50%+ of words overlap, they describe the same issue."""
    wa = set(a.split())
    wb = set(b.split())
    if not wa or not wb:
        return False
    overlap = len(wa & wb)
    return overlap / min(len(wa), len(wb)) >= 0.5


def _compute_convergence(current_findings: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare current findings against history to detect stale loops."""
    if not _review_history:
        return {"status": "first_review", "detail": "Initial review — no comparison available."}

    # Collect normalised signatures from all previous reviews
    prev_sigs: set[str] = set()
    for past in _review_history:
        for f in past.get("findings", []):
            sig = f.get("what", "").lower().strip()[:80]
            if sig:
                prev_sigs.add(sig)

    # Check how many current findings are repeats
    current_sigs = [f.get("what", "").lower().strip()[:80] for f in current_findings]
    repeated = sum(1 for w in current_sigs if any(_similar(w, p) for p in prev_sigs))
    total = len(current_findings)

    if total == 0:
        return {"status": "converged", "detail": "No findings — scene is clean."}

    ratio = repeated / total
    if ratio >= 0.7:
        return {
            "status": "stale",
            "repeated": repeated,
            "total": total,
            "detail": (
                f"{repeated}/{total} findings are issues already reported in previous reviews. "
                f"The scene is likely at the limit of what iterative fixes can achieve. "
                f"Consider accepting the current state and exporting."
            ),
        }
    elif ratio >= 0.4:
        return {
            "status": "diminishing",
            "repeated": repeated,
            "total": total,
            "detail": (
                f"{repeated}/{total} findings overlap with previous reviews. "
                f"Progress is slowing. Focus only on the genuinely new issues."
            ),
        }
    else:
        return {
            "status": "progressing",
            "repeated": repeated,
            "total": total,
            "detail": "Most findings are new — fixes are working.",
        }


def _respond(payload: dict[str, Any], *, every_frame: bool = False) -> ToolResponse:
    """Hand the payload back, attaching the render(s) so the caller sees them too."""
    preview = payload.pop("preview", "")
    frames = payload.pop("previews", None) or []
    if every_frame and frames:
        return ToolResponse(output=payload, files=list(frames))
    return ToolResponse(output=payload, files=[preview] if preview else [])


# ---------------------------------------------------------------------------
# reference information tools
# ---------------------------------------------------------------------------


@shape_tools
def list_generators(detail: bool = False) -> str:
    """List everything that can be built, grouped by what it is for.

    Args:
        detail: Also include each generator's parameters and quirks. Long -
            prefer generator_reference for the one you actually want.
    """
    return registry.catalogue(detail=detail)


@shape_tools
def generator_reference(kind: str) -> str:
    """Everything known about one generator: parameters, presets, quirks, cost.

    Args:
        kind: One of rock, tree_stylized, tree_albero, building, terrain, cloud, city.
    """
    try:
        return registry.describe(kind)
    except KeyError as exc:
        return str(exc)


@shape_tools
def list_surfaces() -> str:
    """List the named materials available to st.material() and design_material()."""
    return surfaces.describe_surfaces()


@shape_tools
def list_lighting() -> str:
    """List the named lighting setups available to st.light() and design_lighting()."""
    return lighting.describe_lighting()


# ---------------------------------------------------------------------------
# geometry designers
# ---------------------------------------------------------------------------


@shape_tools
def design_rock(description: str, variants: int = 1, iterations: int = 3) -> ToolResponse:
    """Get verified rock parameters from a description, with a render to prove it.

    A specialist builds the rock, looks at it, adjusts and repeats. Seed changes
    the shape entirely, so variants are free variety rather than a compromise.

    Args:
        description: What the rock should be - "flat river stone, worn smooth",
            "angular granite boulder about 3 m across".
        variants: How many differently-seeded rocks to build. The snippet comes
            back with the first one's parameters; step the seed for the rest.
        iterations: Build attempts the specialist may spend. 2-4 is right.
    """
    return _respond(design.design("rock", description, variants=variants, iterations=iterations))


@shape_tools
def design_tree(description: str, variants: int = 1, iterations: int = 3) -> ToolResponse:
    """Design a stylized/anime tree or bush (the fast, 12-preset generator).

    Use this for anything painterly, or when you need many trees - it is twice as
    fast as design_tree_realistic and its presets are strong starting points.

    Args:
        description: What the tree should be - "tall birch, sparse canopy",
            "low round bush for a garden edge".
        variants: How many differently-seeded trees to build.
        iterations: Build attempts the specialist may spend.
    """
    return _respond(
        design.design("tree_stylized", description, variants=variants, iterations=iterations)
    )


@shape_tools
def design_tree_realistic(description: str, variants: int = 1, iterations: int = 3) -> ToolResponse:
    """Design a realistic tree with fine trunk/branch/twig/leaf control (Albero).

    Slower - about 16 s per build, because it rebuilds its whole node closure
    every call. Worth it for a hero tree; use st.instance() to repeat it rather
    than calling the generator again.

    Args:
        description: What the tree should be - "old oak, heavy low branches",
            "young pine, conifer needles".
        variants: How many differently-seeded trees to build. Costs 16 s each.
        iterations: Build attempts the specialist may spend.
    """
    return _respond(
        design.design("tree_albero", description, variants=variants, iterations=iterations)
    )


@shape_tools
def design_building(description: str, variants: int = 1, iterations: int = 3) -> ToolResponse:
    """Design a single building from the 29 photographic presets or a custom box.

    One 'floor' unit is one panel, and each panel photo already depicts 15-20
    storeys of windows - so floors=3 reads as a mid-rise. The specialist knows;
    describe the building you want and let it pick.

    Args:
        description: What the building should be - "narrow brick apartment block,
            six storeys", "wide glass office tower".
        variants: Ignored - buildings have no seed. Use different presets instead.
        iterations: Build attempts the specialist may spend.
    """
    return _respond(
        design.design("building", description, variants=variants, iterations=iterations)
    )


@shape_tools
def design_terrain(description: str, variants: int = 1, iterations: int = 3) -> ToolResponse:
    """Design ground: a noise-displaced terrain with a slope-blended rock/grass shader.

    Note the default size is 4 x 4 Blender units - a tabletop patch. Say how big
    the ground should be and the specialist will set it.

    Args:
        description: What the ground should be - "rolling grass hills, 200 m
            across", "rocky desert plateau with a shallow crater".
        variants: How many differently-seeded terrains to build.
        iterations: Build attempts the specialist may spend.
    """
    return _respond(
        design.design("terrain", description, variants=variants, iterations=iterations)
    )


@shape_tools
def design_cloud(description: str, variants: int = 1, iterations: int = 3) -> ToolResponse:
    """Design a volumetric cloud.

    The cloud takes the silhouette of a host mesh, so the description should say
    the shape: a squashed sphere reads as a puff, a long subdivided box as
    stratus. Volumes have no vertices and do not export to glTF at all.

    Args:
        description: What the cloud should be - "small dense fair-weather puff",
            "long thin high stratus bank".
        variants: Ignored - the cloud has no seed socket.
        iterations: Build attempts the specialist may spend.
    """
    return _respond(design.design("cloud", description, variants=variants, iterations=iterations))


@shape_tools
def design_city(description: str, variants: int = 1, iterations: int = 2) -> ToolResponse:
    """Design a whole city block grid: streets, buildings, parks, lights, traffic.

    Expensive: the generator appends from a 565 MB .blend on first use and a
    build runs 20-70 s, so keep iterations low and never ask for variants. Output
    is instances plus traffic animation - bake before export.

    Args:
        description: What the city should be - "dense 4x4 downtown grid, tall
            towers, night lighting on".
        variants: Ignored - one city per call.
        iterations: Build attempts. 1-2; each one is a minute.
    """
    return _respond(design.design("city", description, variants=1, iterations=iterations))


# ---------------------------------------------------------------------------
# materials
# ---------------------------------------------------------------------------


@shape_tools
def design_material(description: str, base: str = "", iterations: int = 3) -> ToolResponse:
    """Design a material from a description, verified on a rendered swatch.

    A specialist starts from the closest named surface, tunes it, and looks at the
    result on a sphere and a flat tile. Returns the st.material() call plus the
    swatch. Use list_surfaces() first if you only need an existing surface as-is -
    this tool is for when none of them is right.

    Args:
        description: What the surface should be - "wet cobblestone at night",
            "pale sun-bleached timber", "dark anodised aluminium".
        base: Force a starting surface by name. Empty lets the specialist choose.
        iterations: Build attempts the specialist may spend. Swatches are cheap.
    """
    return _respond(
        design.design_material(description, base=base, iterations=iterations)
    )


# ---------------------------------------------------------------------------
# whole-scene tools
# ---------------------------------------------------------------------------


@shape_tools
def design_lighting(
    description: str, script: str = "", preset: str = "", iterations: int = 3
) -> ToolResponse:
    """Design a lighting setup from a description, verified on a render.

    A specialist tries a named setup, looks at the frame, adjusts the sun angle
    and the sky and repeats. Returns the st.light() call plus the render.

    Callable before there is a scene: with no script it lights a fixed stand-in
    composition - a ground, a pole, two blocks, a sphere and a lit window - chosen
    so shadow length, shadow softness, ambient fill and exposure are all legible.

    Lighting does not survive glTF export, so this is for the render only.

    Args:
        description: What the light should feel like - "late afternoon, long warm
            shadows", "flat overcast so the colours read true", "moonlit street".
        script: Path to a scene script to light instead of the stand-in. Use this
            once scene.py builds something, to light the real thing.
        preset: Force a starting setup by name. Empty lets the specialist choose.
        iterations: Build attempts the specialist may spend.
    """
    return _respond(
        design.design_lighting(
            description, script=script or None, preset=preset, iterations=iterations
        )
    )


@shape_tools
def review_scene(script: str, focus: str = "", looks: int = 3) -> ToolResponse:
    """Have a fresh reviewer build your scene, look at it, and say what is wrong.

    Runs the script in Blender, renders it, and returns an ordered list of
    findings - each one something visible in a frame, with a concrete fix. Use it
    when scene.py builds without error and you want to know whether it is any
    good, which is the question a traceback cannot answer.

    A script that raises is still worth reviewing: the reviewer sees however much
    got built, and reports the traceback alongside what it looks like.

    The result includes a ``convergence`` field:
    - ``first_review``: initial review, no comparison available.
    - ``progressing``: most findings are new — fixes are working.
    - ``diminishing``: some findings overlap with previous reviews.
    - ``stale``: most findings were already reported before — the scene is at
      the limit of what iterative fixes can achieve. Accept and export.
    - ``converged``: no findings — the scene is clean.

    Args:
        script: Path to the scene script to build and review.
        focus: What to pay attention to - "scale of the buildings against the
            trees", "whether anything is floating". Empty gives a general review.
        looks: Renders the reviewer may take. 2-3 is right.
    """
    review_number = len(_review_history) + 1

    result = design.review_scene(
        script, focus=focus, looks=looks,
        review_number=review_number,
        previous_findings=_review_history,
    )
    if not result.get("ok"):
        # A failed review says nothing about the scene: keep it out of the convergence history.
        return ToolResponse(output={k: v for k, v in result.items() if k not in ("preview", "previews")})

    # Compare against the PREVIOUS reviews first; appending first would make every finding match itself.
    if result.get("verdict") == "unknown":
        result["convergence"] = {"status": "inconclusive",
                                 "detail": "The reviewer gave no verdict, so nothing can be said about convergence."}
        return _respond(result)
    result["convergence"] = _compute_convergence(result.get("findings", []))
    _review_history.append({
        "review": review_number,
        "verdict": result.get("verdict", ""),
        "findings": result.get("findings", []),
        "reads_as": result.get("reads_as", ""),
    })
    return _respond(result)


@shape_tools
def inspect_scene(blend_file: str = "scene.blend") -> ToolResponse:
    """Inspect an existing Blender .blend scene file to see what objects and materials already exist.

    Returns object names, types, vertex counts, materials, collections, and world settings.
    Call this when continuing, refining, or troubleshooting an existing scene so you build on
    top of existing geometry without recreating it from scratch.

    Args:
        blend_file: Path to the .blend file (default: 'scene.blend').
    """
    code = f"""
import bpy
from pathlib import Path
from shape_tools.runner import emit

blend_path = Path({blend_file!r})
if not blend_path.is_file():
    emit({{"error": f"File not found: {{blend_path}}", "exists": False}})
else:
    try:
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        objects_info = []
        for obj in bpy.data.objects:
            mats = [m.name for m in obj.data.materials if m] if hasattr(obj.data, "materials") else []
            verts = len(obj.data.vertices) if hasattr(obj.data, "vertices") else 0
            objects_info.append({{"name": obj.name, "type": obj.type, "materials": mats, "verts": verts}})
        collections = [c.name for c in bpy.data.collections]
        materials = [m.name for m in bpy.data.materials]
        world_name = bpy.context.scene.world.name if bpy.context.scene.world else None
        emit({{
            "exists": True,
            "objects_count": len(objects_info),
            "objects": objects_info[:50],
            "objects_truncated": max(0, len(objects_info) - 50),
            "collections": collections,
            "materials": materials,
            "world": world_name,
        }})
    except Exception as exc:
        emit({{"error": str(exc), "exists": True}})
"""
    try:
        cwd = design.binding().project_dir
    except RuntimeError:                       # not bound (called outside a build): use the working directory
        cwd = Path.cwd()
    res = design.runner.run_bpy(code, cwd=cwd)
    output = res.get("data") or {"error": res.get("error", "Failed to inspect scene")}
    return ToolResponse(output=output)


__all__ = ["shape_tools", "bind", "reset_review_state", "inspect_scene"]


