"""The parts of Blender's API the explorer needs, and nothing else.

Vendored from ``shape_tools.scene`` rather than imported, so that ``explorer/``
is a folder you can copy elsewhere and point at any ``.blend``. Only four
helpers were ever used and three of them are under a dozen lines; depending on a
whole scene-generation package to reach them was the wrong trade.

These are kept deliberately close to their originals. A bug found in either copy
is almost certainly in both.
"""

from __future__ import annotations

import math

import bpy
from mathutils import Vector

#: Object types that contribute geometry to a render. Lights, cameras and empties
#: have no extent worth measuring, and including them would drag the bounds out
#: to wherever someone parked a sun lamp.
GEOMETRY_TYPES = {"MESH", "CURVE", "SURFACE", "META", "FONT", "VOLUME", "POINTCLOUD"}


def refresh() -> bpy.types.Depsgraph:
    """Force a dependency-graph update and return it.

    Anything that reads evaluated geometry - bounds, a raycast against Geometry
    Nodes output - needs this first, or it reads the state before the last edit.
    """
    graph = bpy.context.evaluated_depsgraph_get()
    graph.update()
    return graph


def _renders(inst: bpy.types.DepsgraphObjectInstance) -> bool:
    """Will this depsgraph instance appear in a render?

    ``hide_render`` does not remove an object from the viewport depsgraph - it
    only drops out at render time - so without this check the bounds cover
    objects the camera will then not see. That is not academic: the standard way
    to use an instancing generator is to build one prototype, park it out of shot
    and instance it, and a prototype parked at ``z = -100`` quietly triples the
    bounding sphere and shrinks the whole scene to a speck.
    """
    obj = inst.object
    if inst.is_instance and inst.parent is not None:
        return not inst.parent.original.hide_render
    return not obj.original.hide_render


def world_bounds() -> tuple[Vector, Vector] | None:
    """World-space bounding box over the *evaluated, instanced* scene.

    Walks ``depsgraph.object_instances`` rather than each object's ``bound_box``
    so that instance-emitting generators are measured where their instances
    actually are, instead of collapsing to a point at the emitter's origin.

    Returns ``None`` for a scene with no renderable geometry - an empty file, or
    one holding nothing but lights - which callers must treat as "no idea how big
    this is" rather than as a zero-size box.
    """
    graph = refresh()
    low = Vector((math.inf,) * 3)
    high = Vector((-math.inf,) * 3)
    found = False

    for inst in graph.object_instances:
        obj = inst.object
        if obj is None or obj.type not in GEOMETRY_TYPES or not _renders(inst):
            continue
        matrix = inst.matrix_world
        for corner in obj.bound_box:
            point = matrix @ Vector(corner)
            low = Vector((min(low[i], point[i]) for i in range(3)))
            high = Vector((max(high[i], point[i]) for i in range(3)))
            found = True

    return (low, high) if found else None


def apply_engine(
    engine: str,
    samples: int,
    *,
    time_limit: float = 0.0,
    device: str = "CPU",
) -> None:
    """Point the scene at ``engine`` and configure it for ``samples``.

    ``time_limit`` is Cycles-only, in seconds, 0 meaning unlimited. It is what
    makes a high sample target usable on a CPU: the frame comes back converged as
    far as it got rather than not coming back at all.
    """
    scene = bpy.context.scene
    # Guarded, not assigned blindly: writing the engine it already has still tags
    # a depsgraph update, and for EEVEE that can cost a shader recompile - about
    # 6.7 s against 0.55 s for a warm frame. An invalid name still differs from
    # the current one, so the caller's chain resolution keeps working by exception.
    if scene.render.engine != engine:
        scene.render.engine = engine

    if engine == "CYCLES":
        scene.cycles.samples = samples
        scene.cycles.use_denoising = True
        scene.cycles.device = device
        if hasattr(scene.cycles, "time_limit"):
            scene.cycles.time_limit = time_limit
    elif engine.startswith("BLENDER_EEVEE"):
        for attr in ("taa_render_samples", "samples"):
            if hasattr(scene.eevee, attr):
                setattr(scene.eevee, attr, samples)
        # Without this, anything transmissive - water, window glass - renders as a
        # near-invisible ghost: EEVEE Next needs ray tracing on for refraction and
        # legacy EEVEE needs screen-space refraction. Both names are set because
        # only one of them exists on any given build.
        for attr in ("use_raytracing", "use_ssr", "use_ssr_refraction"):
            if hasattr(scene.eevee, attr):
                setattr(scene.eevee, attr, True)
    elif engine == "BLENDER_WORKBENCH":
        shading = scene.display.shading
        shading.light = "STUDIO"
        shading.color_type = "MATERIAL"
        shading.show_shadows = False
        shading.show_cavity = False


def look_at(camera: bpy.types.Object, location: Vector, target: Vector) -> None:
    """Place ``camera`` at ``location`` pointing at ``target``."""
    camera.location = location
    direction = target - location
    if direction.length < 1e-6:
        # Degenerate: the caller asked the camera to look at its own position.
        # Any direction is as good as any other; this one at least has a horizon.
        direction = Vector((0.0, 1.0, -1.0))
    # Blender cameras look down local -Z with +Y up, which is what "-Z", "Y" means.
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


__all__ = ["GEOMETRY_TYPES", "apply_engine", "look_at", "refresh", "world_bounds"]
