"""Shared ``bpy`` helpers that sit under every generator: measure, bake, preview, place.

Everything here runs *inside* Blender (i.e. inside a :func:`shape_tools.runner.run_bpy`
child, or in a process where ``import bpy`` already worked).

Two of these did not exist anywhere in the tree and are the reason the whole
thing works:

* :func:`preview` renders three fixed views, so an agent can actually look at
  what it just built. The filenames match what ``ai.tools.vision_tools.view_image``
  already advertises.
* :func:`place_on` raycasts against the *evaluated* ground, replacing the
  hand-written ``get_terrain_z()`` that ``prompts/coder.txt`` currently asks the
  coder to invent per scene.

:func:`measure` and :func:`bake` deliberately delegate to the Rock Generator's
``rockgen``/``rock_generator.api``, which are generic despite the name and
already handle the instance-emitting graphs (``building``, ``city``, ``cloud``)
that read as empty under a naive ``to_mesh()``.
"""

from __future__ import annotations

import math
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Sequence

import bpy
from mathutils import Vector

from . import lighting, materials, registry

VIEWS = ("perspective", "topdown", "ground")

_GEOMETRY_TYPES = {"MESH", "CURVE", "SURFACE", "META", "FONT", "VOLUME", "POINTCLOUD"}


# ---------------------------------------------------------------------------
# scene housekeeping
# ---------------------------------------------------------------------------


def reset(*, keep_worlds: bool = False) -> None:
    """Empty the scene. Use at the top of a fresh build to avoid inherited state."""
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for collection in list(bpy.data.collections):
        bpy.data.collections.remove(collection)
    if not keep_worlds:
        for world in list(bpy.data.worlds):
            bpy.data.worlds.remove(world)
    # Orphaned meshes/node groups otherwise accumulate across repeated builds.
    for group in (bpy.data.meshes, bpy.data.curves, bpy.data.node_groups):
        for block in list(group):
            if block.users == 0:
                group.remove(block)
    # Removing every collection leaves bpy.context.collection None, and several
    # generators use it as their default link target. Point it at the master.
    view_layer = bpy.context.view_layer
    view_layer.active_layer_collection = view_layer.layer_collection


def ensure_collection(name: str, parent: bpy.types.Collection | None = None) -> bpy.types.Collection:
    """Get or create a collection, linked under ``parent`` (default: the scene)."""
    collection = bpy.data.collections.get(name)
    if collection is None:
        collection = bpy.data.collections.new(name)
    host = parent or bpy.context.scene.collection
    if collection.name not in host.children:
        try:
            host.children.link(collection)
        except RuntimeError:
            pass  # already linked somewhere in the tree
    return collection


def move_to(obj: bpy.types.Object, collection: bpy.types.Collection) -> bpy.types.Object:
    """Unlink ``obj`` from wherever it is and link it into ``collection`` only."""
    for existing in list(obj.users_collection):
        existing.objects.unlink(obj)
    collection.objects.link(obj)
    return obj


def refresh() -> bpy.types.Depsgraph:
    """Force a dependency-graph update and return it. Needed after node edits."""
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    return dg


# ---------------------------------------------------------------------------
# measuring
# ---------------------------------------------------------------------------


#: Above this vertex count, :func:`measure` skips the position checksums.
#: ``rockgen`` computes them in pure Python - a list of tuples, two hash loops and
#: a ``sorted()`` - which is right for a 25k rock and pathological beyond that.
#: Measured on a 2x2 ``city`` (25.8 M verts): numpy summary 1.7 s, the checksum
#: path 232 s. There is nothing wrong with the checksums; they are just priced
#: per vertex, and a city has a thousand rocks' worth.
CHECKSUM_LIMIT = 2_000_000


@contextmanager
def _realized(obj: bpy.types.Object, realize: bool):
    """Temporarily add a Realize Instances pass, as ``rock_generator.api`` does."""
    temp = None
    if realize:
        temp = obj.modifiers.new("__realize", "NODES")
        temp.node_group = registry.load("rock")._api._realize_tree()
    try:
        yield
    finally:
        if temp is not None:
            obj.modifiers.remove(temp)


def _measure_fast(obj: bpy.types.Object, *, realize: bool) -> dict[str, Any]:
    """Counts, bounds and centroid via ``foreach_get`` - no per-vertex Python."""
    import numpy as np

    with _realized(obj, realize):
        dg = refresh()
        evaluated = obj.evaluated_get(dg)
        mesh = evaluated.to_mesh()
        if mesh is None:
            return {"error": "no mesh"}
        try:
            count = len(mesh.vertices)
            out: dict[str, Any] = {
                "vertices": count,
                "edges": len(mesh.edges),
                "polygons": len(mesh.polygons),
                "materials": [m.name if m else None for m in mesh.materials],
                "attributes": sorted(
                    a.name for a in mesh.attributes if not a.name.startswith(".")
                ),
            }
            if count:
                buffer = np.empty(count * 3, dtype=np.float32)
                mesh.vertices.foreach_get("co", buffer)
                co = buffer.reshape(-1, 3)
                out["bbox_min"] = [round(float(v), 6) for v in co.min(axis=0)]
                out["bbox_max"] = [round(float(v), 6) for v in co.max(axis=0)]
                out["centroid"] = [round(float(v), 6) for v in co.mean(axis=0)]
            return out
        finally:
            evaluated.to_mesh_clear()


def measure(
    obj: bpy.types.Object | Iterable[bpy.types.Object],
    *,
    realize: bool | None = None,
    checksums: bool | None = None,
) -> dict[str, Any]:
    """Evaluate ``obj`` and summarise the resulting geometry.

    Returns vertex/edge/face counts, an object-space bbox, centroid, the named
    attributes, and - when affordable - two position checksums.

    Args:
        realize: Defaults to auto-detect: graphs that emit instances get a
            temporary Realize Instances pass first, without which ``building``,
            ``city`` and ``cloud`` all report zero vertices.
        checksums: ``pos_sha256`` / ``pos_sorted_sha256`` from ``rockgen``, which
            are what let you prove two builds produced identical geometry.
            Defaults to auto: computed under :data:`CHECKSUM_LIMIT` vertices,
            skipped above it (with ``checksums_skipped`` in the result saying so).
            Pass ``True`` to insist and pay for it.

    Passing a list forwards to :func:`measure_all`. Every other function here
    that looks at geometry - ``preview``, ``bake``, ``world_bounds`` - takes a
    list, so ``measure([a, b])`` is the obvious thing to try; without this it
    fails eight frames deep inside ``rockgen`` on ``'list' object has no
    attribute 'modifiers'``, which says nothing about what went wrong.
    """
    if not isinstance(obj, bpy.types.Object):
        return measure_all(obj)

    rockgen = registry.load("rock")
    if realize is None:
        realize = rockgen._makes_instances(obj)

    result = _measure_fast(obj, realize=realize)
    count = result.get("vertices", 0)
    wanted = checksums if checksums is not None else count <= CHECKSUM_LIMIT

    if wanted and count:
        # One implementation of the checksums, and it lives in rockgen - two
        # subtly different hashes of the same mesh would be worse than none.
        result.update(rockgen.measure(obj, realize=realize))
    elif count:
        result["checksums_skipped"] = (
            f"{count:,} vertices is over CHECKSUM_LIMIT ({CHECKSUM_LIMIT:,}); "
            f"pass checksums=True to compute them anyway (~9 s per million verts)."
        )

    if result.get("error") == "no mesh":
        result["hint"] = (
            f"{obj.name!r} evaluates to no mesh. If this is a cloud/volume that is "
            f"expected - volumes have no vertices and do not export to glTF."
        )
    result.setdefault("name", obj.name)
    result.setdefault("type", obj.type)
    return result


def measure_all(objects: Iterable[bpy.types.Object]) -> dict[str, Any]:
    """Measure several objects and total them up."""
    per = {}
    totals = {"vertices": 0, "polygons": 0}
    for obj in objects:
        info = measure(obj)
        per[obj.name] = info
        totals["vertices"] += info.get("vertices", 0)
        totals["polygons"] += info.get("polygons", 0)
    return {"objects": per, "totals": totals}


def _renders(inst) -> bool:
    """Will this depsgraph instance appear in a render?

    ``hide_render`` does not remove an object from the viewport depsgraph - it
    only drops out at render time - so without this check the bounds cover
    objects the camera will then not see. That is not academic: the standard way
    to use :func:`~shape_tools.generators.instance` is to build one prototype,
    park it out of shot and instance it, and a prototype parked at ``z = -100``
    quietly triples the bounding sphere and shrinks the whole scene to a speck.
    Framing has to agree with what gets rendered.
    """
    ob = inst.object
    if inst.is_instance and inst.parent is not None:
        return not inst.parent.original.hide_render
    return not ob.original.hide_render


def world_bounds(
    objects: Sequence[bpy.types.Object] | None = None,
) -> tuple[Vector, Vector] | None:
    """World-space bounding box over the *evaluated, instanced* scene.

    Walks ``depsgraph.object_instances`` rather than ``obj.bound_box`` so that
    instance-emitting generators are framed correctly instead of collapsing to
    a point at the emitter's origin. Objects hidden from rendering are skipped -
    see :func:`_renders`.
    """
    dg = refresh()
    wanted = {obj.name for obj in objects} if objects is not None else None
    lo = Vector((math.inf,) * 3)
    hi = Vector((-math.inf,) * 3)
    found = False

    for inst in dg.object_instances:
        ob = inst.object
        if ob is None or ob.type not in _GEOMETRY_TYPES or not _renders(inst):
            continue
        if wanted is not None:
            origin = ob.original.name
            if inst.is_instance and inst.parent is not None:
                origin = inst.parent.original.name
            if origin not in wanted and ob.original.name not in wanted:
                continue
        matrix = inst.matrix_world
        for corner in ob.bound_box:
            point = matrix @ Vector(corner)
            lo = Vector((min(lo[i], point[i]) for i in range(3)))
            hi = Vector((max(hi[i], point[i]) for i in range(3)))
            found = True

    return (lo, hi) if found else None


def summary() -> dict[str, Any]:
    """Everything measurable about the whole scene, in one depsgraph walk.

    Written as one walk rather than ``measure()`` per object because the callers
    are whole-scene: a city is thousands of instances, and calling
    :func:`world_bounds` once per object would re-walk the graph once per object.

    ``lowest_z`` is per *original* object, so an instanced generator reports where
    its instances really sit rather than where its emitter's origin is. There is
    deliberately no floating/buried verdict here - "min z above zero" means
    floating on a flat scene and means nothing at all on terrain, and a check
    that is wrong half the time is worse than the ground-view render.
    """
    dg = refresh()
    context_scene = bpy.context.scene

    by_type: dict[str, int] = {}
    for obj in context_scene.objects:
        by_type[obj.type] = by_type.get(obj.type, 0) + 1

    lo = Vector((math.inf,) * 3)
    hi = Vector((-math.inf,) * 3)
    lowest: dict[str, float] = {}
    vertices = polygons = instances = 0
    found = False

    for inst in dg.object_instances:
        ob = inst.object
        if ob is None or ob.type not in _GEOMETRY_TYPES:
            continue
        instances += 1
        data = ob.data
        if data is not None and hasattr(data, "vertices"):
            vertices += len(data.vertices)
            polygons += len(data.polygons)

        origin = ob.original.name
        if inst.is_instance and inst.parent is not None:
            origin = inst.parent.original.name

        # Counts are a census of what exists and ships - glTF exports hidden
        # objects too. Bounds are what the camera would frame, so they follow
        # the render instead; see _renders.
        if not _renders(inst):
            continue

        matrix = inst.matrix_world
        for corner in ob.bound_box:
            point = matrix @ Vector(corner)
            lo = Vector((min(lo[i], point[i]) for i in range(3)))
            hi = Vector((max(hi[i], point[i]) for i in range(3)))
            found = True
            if origin not in lowest or point.z < lowest[origin]:
                lowest[origin] = point.z

    hidden = sorted(
        o.name for o in context_scene.objects
        if o.type in _GEOMETRY_TYPES and o.hide_render
    )

    out: dict[str, Any] = {
        "objects": len(context_scene.objects),
        "by_type": by_type,
        "geometry_instances": instances,
        "vertices": vertices,
        "polygons": polygons,
        "materials": len(bpy.data.materials),
        "lights": sorted(
            f"{o.name} ({o.data.type} {o.data.energy:g})"
            for o in context_scene.objects if o.type == "LIGHT"
        ),
        "world": None if context_scene.world is None else context_scene.world.name,
        "exposure": round(context_scene.view_settings.exposure, 3),
        "view_transform": context_scene.view_settings.view_transform,
        "lowest_z": {k: round(v, 3) for k, v in sorted(lowest.items())},
    }
    if hidden:
        # Named, because "the render is missing a building" and "there are four
        # prototypes parked below the floor" are the two things this explains.
        out["hidden_from_render"] = hidden
    if found:
        out["bounds_min"] = [round(v, 3) for v in lo]
        out["bounds_max"] = [round(v, 3) for v in hi]
        out["size"] = [round(hi[i] - lo[i], 3) for i in range(3)]
    return out


# ---------------------------------------------------------------------------
# baking / realizing
# ---------------------------------------------------------------------------


def bake(
    obj: bpy.types.Object,
    *,
    kind: str | None = None,
    name: str | None = None,
    realize: bool = True,
) -> bpy.types.Object:
    """Freeze ``obj``'s evaluated geometry into a plain mesh object.

    The escape hatch out of the procedural system, and mandatory before glTF
    export for anything instanced. ``kind='city'`` routes through the city
    generator's own bake, which knows about its collections; everything else
    uses the generic realize pass.
    """
    if kind == "city":
        city_api = registry.load("city")
        wrapper = city_api.City.wrap(obj)
        return wrapper.bake_to_mesh(name or f"{obj.name}_baked", realize=realize)
    rockgen = registry.load("rock")
    return rockgen.bake(obj, name=name)


# ---------------------------------------------------------------------------
# grounding
# ---------------------------------------------------------------------------


def _bvh(ground: bpy.types.Object):
    from mathutils.bvhtree import BVHTree

    return BVHTree.FromObject(ground, refresh())


def height_at(
    ground: bpy.types.Object,
    x: float,
    y: float,
    *,
    from_height: float | None = None,
    bvh=None,
) -> float | None:
    """World Z of ``ground``'s surface under ``(x, y)``, or None if there is none.

    Casts straight down against the *evaluated* mesh, so displacement and
    Geometry Nodes are included. Reuse the tree via ``bvh=`` when placing many
    props: building it is the expensive part.
    """
    tree = bvh if bvh is not None else _bvh(ground)
    inverse = ground.matrix_world.inverted()

    if from_height is None:
        bounds = world_bounds([ground])
        from_height = (bounds[1].z + 1.0) if bounds else 1000.0

    origin = inverse @ Vector((x, y, from_height))
    direction = (inverse.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
    hit, _normal, _index, _dist = tree.ray_cast(origin, direction)
    if hit is None:
        return None
    return (ground.matrix_world @ hit).z


def place_on(
    obj: bpy.types.Object,
    ground: bpy.types.Object,
    x: float,
    y: float,
    *,
    sink: float = 0.0,
    offset: float = 0.0,
    align_to_normal: bool = False,
    bvh=None,
) -> bool:
    """Drop ``obj`` onto ``ground`` at ``(x, y)`` so its lowest point touches.

    Args:
        sink: metres to bury below the surface - use 0.05-0.3 for boulders and
            1.0-1.5 for building foundations on a slope, so nothing floats.
        offset: metres to raise above the surface.
        align_to_normal: rotate to match the slope. Right for a flat stone,
            wrong for a tree or a building.

    Returns True when the ray hit; False leaves ``obj`` where it was.
    """
    tree = bvh if bvh is not None else _bvh(ground)
    inverse = ground.matrix_world.inverted()
    bounds = world_bounds([ground])
    from_height = (bounds[1].z + 1.0) if bounds else 1000.0

    origin = inverse @ Vector((x, y, from_height))
    direction = (inverse.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
    hit, normal, _index, _dist = tree.ray_cast(origin, direction)
    if hit is None:
        return False

    surface = ground.matrix_world @ hit

    # Distance from the object's origin down to its lowest evaluated vertex, so
    # the geometry rests on the surface instead of the pivot doing so.
    obj.location = (x, y, surface.z)
    own = world_bounds([obj])
    drop = (obj.location.z - own[0].z) if own else 0.0

    obj.location = (x, y, surface.z + drop - sink + offset)

    if align_to_normal:
        world_normal = (ground.matrix_world.to_3x3() @ normal).normalized()
        obj.rotation_euler = world_normal.to_track_quat("Z", "Y").to_euler()
    return True


# ---------------------------------------------------------------------------
# lighting
# ---------------------------------------------------------------------------

#: The two light objects :func:`light` owns. Named, not tracked, so calling
#: ``light()`` twice replaces the setup instead of stacking two suns - and so a
#: generator's own lights (city street lamps, a night preset's windows) survive,
#: which they would not if this removed every LIGHT in the scene.
SUN_NAME = "ShapeSun"
FILL_NAME = "ShapeFill"
WORLD_NAME = "ShapeWorld"


def _background_node(world: bpy.types.World):
    """The world's Background node, by name then by type."""
    world.use_nodes = True
    node = world.node_tree.nodes.get("Background")
    if node is not None:
        return node
    return next(
        (n for n in world.node_tree.nodes if n.bl_idname == "ShaderNodeBackground"),
        None,
    )


def _sun(name: str) -> bpy.types.Object:
    """Get or create a SUN object called ``name``, linked to the scene."""
    obj = bpy.data.objects.get(name)
    if obj is not None and obj.type == "LIGHT" and obj.data.type == "SUN":
        if obj.name not in bpy.context.scene.collection.objects:
            for existing in obj.users_collection:
                existing.objects.unlink(obj)
            bpy.context.scene.collection.objects.link(obj)
        return obj
    data = bpy.data.lights.new(name, "SUN")
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _aim(sun: bpy.types.Object, elevation: float, azimuth: float) -> None:
    """Point a SUN's -Z axis down from ``elevation`` degrees above the horizon.

    ``elevation=90`` is straight down (rotation zero, which is a SUN's rest
    orientation); ``elevation=0`` is horizontal. Azimuth is a plain spin about Z,
    so the two compose without any matrix work.
    """
    sun.rotation_euler = (
        math.radians(90.0 - elevation),
        0.0,
        math.radians(azimuth),
    )


def light(preset: str = "noon", **overrides: Any) -> dict[str, Any]:
    """Light the scene from a named setup in :mod:`shape_tools.lighting`.

    Sets one sun, the world background, an optional fill, and the view-transform
    exposure - which together are the whole lighting model here, there being no
    HDRI in this tree.

    Args:
        preset: A name from ``lighting.presets()``: noon, golden_hour, night, ...
        **overrides: Any field in ``lighting.TUNABLE``, e.g.
            ``light("night", exposure=1.2, sky_color=(0.02, 0.03, 0.08))``.

    Returns:
        What was actually set, plus ``other_lights``: any light in the scene this
        call does not own. A city's street lamps show up there, and they are the
        usual reason a "night" render comes back brighter than the numbers say.
    """
    spec = lighting.resolve(preset, **overrides)
    context_scene = bpy.context.scene

    world = context_scene.world
    if world is None:
        world = bpy.data.worlds.get(WORLD_NAME) or bpy.data.worlds.new(WORLD_NAME)
        context_scene.world = world
    background = _background_node(world)
    if background is not None:
        background.inputs[0].default_value = (*spec.sky_color, 1.0)
        background.inputs[1].default_value = spec.sky_strength

    sun = _sun(SUN_NAME)
    sun.data.energy = spec.sun_energy
    sun.data.color = spec.sun_color
    sun.data.angle = math.radians(spec.sun_angle)
    _aim(sun, spec.elevation, spec.azimuth)

    fill_obj = bpy.data.objects.get(FILL_NAME)
    if spec.fill_energy > 0.0:
        fill_obj = _sun(FILL_NAME)
        fill_obj.data.energy = spec.fill_energy
        fill_obj.data.color = spec.fill_color
        # Wide enough that the fill casts no readable second shadow, and from
        # behind-and-opposite the key so it opens the shadow side rather than
        # flattening the lit one.
        fill_obj.data.angle = math.radians(40.0)
        _aim(fill_obj, 25.0, spec.azimuth + 150.0)
    elif fill_obj is not None:
        bpy.data.objects.remove(fill_obj, do_unlink=True)
        fill_obj = None

    context_scene.view_settings.exposure = spec.exposure

    owned = {SUN_NAME, FILL_NAME}
    return {
        "preset": spec.key,
        "sun": {
            "energy": spec.sun_energy,
            "color": list(spec.sun_color),
            "angle_deg": spec.sun_angle,
            "elevation_deg": spec.elevation,
            "azimuth_deg": spec.azimuth,
        },
        "world": {
            "color": list(spec.sky_color),
            "strength": spec.sky_strength,
        },
        "fill": None if fill_obj is None else {
            "energy": spec.fill_energy,
            "color": list(spec.fill_color),
        },
        "exposure": spec.exposure,
        "view_transform": context_scene.view_settings.view_transform,
        "other_lights": sorted(
            o.name for o in context_scene.objects
            if o.type == "LIGHT" and o.name not in owned
        ),
    }


def stand_in() -> dict[str, Any]:
    """Build the fixed test composition that lighting is judged on.

    Deliberately not a pretty scene: it is five shapes chosen so that each thing
    that can be wrong with a lighting setup is visible in one frame.

    * a large ground plane - shows shadow *length*, which is how sun elevation
      reads, and nothing else does
    * a tall thin pole - shows shadow *direction* and edge softness cleanly, where
      a bulky object's own shading muddles it
    * two blocks of different height - one occludes the other, so ambient
      occlusion and the sky's contribution to the shadow side are visible
    * a sphere - the only shape that shows a specular falloff and where the key
      light actually is
    * an emissive panel on the near block - otherwise every night preset renders
      as an equally black frame and cannot be judged at all

    The ground is kept only a little larger than the props on purpose.
    :func:`preview` frames a bounding *sphere*, so a 60 m ground around a 17 m
    block puts the camera 120 m out and every shadow in the frame is a few pixels
    long - which is the one thing this composition exists to show.

    Two placement facts, both learned by rendering it wrong first:

    * The preview camera looks from +X/-Y and every preset's sun points somewhere
      in +X/+Y, so **shadows always fall away from the camera**. The pole and ball
      sit in the -X/-Y corner, where their shadows cross the open ground toward
      the viewer instead of hiding behind the blocks.
    * The ground is ``concrete``, not grass. A shadow is a *ratio*, and on a
      surface as dark as grass (value 0.15) the lit-to-shadowed difference is a
      couple of AgX-compressed code values - visible in the numbers, invisible in
      the frame.
    """
    ground = _block("StandIn_Ground", (24.0, 24.0, 0.0), (0.0, 0.0, 0.0), "concrete")
    pole = _block("StandIn_Pole", (0.45, 0.45, 4.5), (-8.0, -8.0, 0.0), "wood")
    near = _block("StandIn_Block", (5.0, 7.0, 11.0), (0.0, 0.0, 0.0), "plaster")
    far = _block("StandIn_Tower", (3.5, 3.5, 17.0), (7.0, 6.0, 0.0), "brick")
    ball = _sphere("StandIn_Ball", 1.6, (-3.5, -6.0, 1.6), "stone")
    panel = _block("StandIn_Window", (2.0, 0.06, 2.6), (-1.0, -3.56, 3.2), "window_lit")
    return {
        "objects": [o.name for o in (ground, pole, near, far, ball, panel)],
        "ground": ground.name,
        "note": (
            "fixed stand-in composition: 24 m concrete ground, a 4.5 m pole, an "
            "11 m and a 17 m block, a 1.6 m sphere and a lit window panel"
        ),
    }


def _block(
    name: str,
    size: tuple[float, float, float],
    at: tuple[float, float, float],
    surface: str,
) -> bpy.types.Object:
    """An axis-aligned box (or a plane, when one extent is zero) sitting on ``at``."""
    sx, sy, sz = (s * 0.5 for s in size)
    x, y, z = at
    if size[2] == 0.0:
        verts = [(-sx, -sy, 0.0), (sx, -sy, 0.0), (sx, sy, 0.0), (-sx, sy, 0.0)]
        faces = [(0, 1, 2, 3)]
    else:
        verts = [
            (-sx, -sy, 0.0), (sx, -sy, 0.0), (sx, sy, 0.0), (-sx, sy, 0.0),
            (-sx, -sy, size[2]), (sx, -sy, size[2]),
            (sx, sy, size[2]), (-sx, sy, size[2]),
        ]
        faces = [
            (0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1),
            (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0),
        ]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = (x, y, z)
    materials.apply_material(obj, materials.material(surface, glb_safe=False))
    return obj


def _sphere(
    name: str, radius: float, at: tuple[float, float, float], surface: str
) -> bpy.types.Object:
    """A smooth-shaded UV sphere with UVs, for judging a specular falloff."""
    import bmesh

    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    # Before the create op: calc_uvs only fills a UV layer that already exists.
    bm.loops.layers.uv.new("UVMap")
    bmesh.ops.create_uvsphere(
        bm, u_segments=48, v_segments=24, radius=radius, calc_uvs=True
    )
    bm.to_mesh(mesh)
    bm.free()
    for face in mesh.polygons:
        face.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = at
    materials.apply_material(obj, materials.material(surface, glb_safe=False))
    return obj


# ---------------------------------------------------------------------------
# preview rendering
# ---------------------------------------------------------------------------

# Engine identifiers moved between Blender versions (EEVEE Next was folded back
# into BLENDER_EEVEE in 5.x), and the RNA enum only advertises the static default,
# so the chain is tried by assignment and unknown names simply fall through.
_ENGINE_CHAINS = {
    "material": ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "CYCLES", "BLENDER_WORKBENCH"),
    "solid": ("BLENDER_WORKBENCH", "BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "CYCLES"),
}


def _apply_engine(engine: str, samples: int) -> None:
    scene = bpy.context.scene
    scene.render.engine = engine
    if engine == "CYCLES":
        scene.cycles.samples = samples
        scene.cycles.use_denoising = True
        scene.cycles.device = "CPU"
    elif engine.startswith("BLENDER_EEVEE"):
        for attr in ("taa_render_samples", "samples"):
            if hasattr(scene.eevee, attr):
                setattr(scene.eevee, attr, samples)
        # Without this, anything transmissive (water, window glass) renders as a
        # near-invisible ghost: EEVEE Next needs ray tracing on for refraction,
        # and legacy EEVEE needs screen-space refraction. Both names are set
        # defensively because only one of them exists on any given build.
        for attr in ("use_raytracing", "use_ssr", "use_ssr_refraction"):
            if hasattr(scene.eevee, attr):
                setattr(scene.eevee, attr, True)
    elif engine == "BLENDER_WORKBENCH":
        shading = scene.display.shading
        shading.light = "STUDIO"
        shading.color_type = "MATERIAL"
        shading.show_shadows = True
        shading.show_cavity = True


def _ensure_world(strength: float) -> None:
    scene = bpy.context.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new("PreviewWorld")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes.get("Background")
    if background:
        background.inputs[0].default_value = (0.55, 0.62, 0.72, 1.0)
        background.inputs[1].default_value = strength


def _ensure_sun() -> bpy.types.Object | None:
    if any(o.type == "LIGHT" for o in bpy.context.scene.objects):
        return None
    data = bpy.data.lights.new("PreviewSun", "SUN")
    data.energy = 4.0
    data.angle = math.radians(2.0)
    sun = bpy.data.objects.new("PreviewSun", data)
    sun.rotation_euler = (math.radians(52), math.radians(14), math.radians(-40))
    bpy.context.scene.collection.objects.link(sun)
    return sun


def _look_at(camera: bpy.types.Object, location: Vector, target: Vector) -> None:
    camera.location = location
    direction = target - location
    if direction.length < 1e-6:
        direction = Vector((0.0, 1.0, -1.0))
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


@contextmanager
def _isolated(objects: Sequence[bpy.types.Object] | None):
    """Hide everything except ``objects`` (and lights) for the duration."""
    if not objects:
        yield
        return
    keep = {obj.name for obj in objects}
    changed = []
    for obj in bpy.context.scene.objects:
        if obj.type == "LIGHT" or obj.name in keep:
            continue
        if obj.parent is not None and obj.parent.name in keep:
            continue
        if not obj.hide_render:
            obj.hide_render = True
            changed.append(obj)
    try:
        yield
    finally:
        for obj in changed:
            obj.hide_render = False


@contextmanager
def _temp_objects():
    created: list[bpy.types.Object] = []
    try:
        yield created
    finally:
        for obj in created:
            if obj is not None and obj.name in bpy.data.objects:
                bpy.data.objects.remove(obj, do_unlink=True)


def preview(
    objects: Sequence[bpy.types.Object] | None = None,
    out_dir: str | Path = ".",
    *,
    views: Sequence[str] = VIEWS,
    prefix: str = "preview",
    resolution: int = 768,
    samples: int = 24,
    shading: str = "material",
    isolate: bool = True,
    ground_plane: bool = False,
    engine: str | None = None,
    relight: bool = True,
) -> list[str]:
    """Render fixed views of ``objects`` (or the whole scene) and return the paths.

    Writes ``preview_perspective.png``, ``preview_topdown.png`` and
    ``preview_ground.png`` into ``out_dir`` - the names
    ``ai.tools.vision_tools.view_image`` already documents.

    The three views answer three different questions: perspective = does it read
    as the thing I asked for; topdown = is the layout and footprint right;
    ground = is it sitting on the ground or floating.

    Args:
        shading: ``'material'`` (EEVEE, shows shaders) or ``'solid'``
            (Workbench, fast, best for judging silhouette and scale).
        isolate: hide everything else, for previewing one commissioned asset.
        ground_plane: add a temporary plane at Z=0. Turn on for single-asset
            previews where "is it floating" is the question; leave off when the
            scene already has terrain to avoid a plane slicing through it.
        engine: force a specific render engine instead of picking by ``shading``.
        relight: overwrite the world and add a sun, so an asset renders under a
            known neutral light. Pass ``False`` when the *lighting itself* is what
            is being looked at - reviewing a finished scene, or judging a
            :func:`light` setup - because otherwise this flattens it to the
            preview default and the render answers a question nobody asked.
    """
    # Absolute, always: Blender resolves a relative render path against the .blend
    # file's directory, and with no .blend open that silently becomes the drive root.
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    scene = bpy.context.scene
    targets = list(objects) if objects else None

    saved = {
        "engine": scene.render.engine,
        "camera": scene.camera,
        "x": scene.render.resolution_x,
        "y": scene.render.resolution_y,
        "percent": scene.render.resolution_percentage,
        "format": scene.render.image_settings.file_format,
        "filepath": scene.render.filepath,
        "film_transparent": scene.render.film_transparent,
    }

    written: list[str] = []
    try:
        chain = (engine,) if engine else _ENGINE_CHAINS.get(shading, _ENGINE_CHAINS["material"])

        scene.render.resolution_x = resolution
        scene.render.resolution_y = resolution
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.film_transparent = False
        if relight:
            _ensure_world(1.0)

        with _isolated(targets if isolate else None), _temp_objects() as temps:
            if relight:
                temps.append(_ensure_sun())

            bounds = world_bounds(targets)
            if bounds is None:
                bounds = (Vector((-1, -1, 0)), Vector((1, 1, 2)))
            lo, hi = bounds
            if ground_plane:
                # Frame world Z=0 too, so a floating asset shows its gap.
                lo = Vector((lo.x, lo.y, min(lo.z, 0.0)))
                hi = Vector((hi.x, hi.y, max(hi.z, 0.0)))
            center = (lo + hi) * 0.5
            size = max((hi - lo).length, 0.2)
            radius = size * 0.5

            if ground_plane:
                # At world Z=0, NOT at the object's base: the point of this plane
                # is to reveal an asset that does not touch the ground.
                mesh = bpy.data.meshes.new("__preview_ground")
                plane = bpy.data.objects.new("__preview_ground", mesh)
                bpy.context.scene.collection.objects.link(plane)
                temps.append(plane)
                extent = radius * 4.0
                mesh.from_pydata(
                    [(center.x - extent, center.y - extent, 0.0),
                     (center.x + extent, center.y - extent, 0.0),
                     (center.x + extent, center.y + extent, 0.0),
                     (center.x - extent, center.y + extent, 0.0)],
                    [], [(0, 1, 2, 3)],
                )
                mesh.update()

            camera_data = bpy.data.cameras.new("__preview_cam")
            camera = bpy.data.objects.new("__preview_cam", camera_data)
            bpy.context.scene.collection.objects.link(camera)
            temps.append(camera)
            scene.camera = camera
            camera_data.clip_start = max(size * 1e-4, 0.001)
            camera_data.clip_end = max(size * 20.0, 1000.0)

            # distance that fits `radius` in a 39.6 deg-ish frame, with margin
            fit = radius / math.sin(camera_data.angle * 0.5) * 1.25

            for view in views:
                if view not in VIEWS:
                    continue
                if view == "perspective":
                    camera_data.type = "PERSP"
                    direction = Vector((0.78, -0.78, 0.42)).normalized()
                    _look_at(camera, center + direction * fit, center)
                elif view == "topdown":
                    camera_data.type = "ORTHO"
                    camera_data.ortho_scale = max((hi - lo).x, (hi - lo).y, 0.2) * 1.15
                    _look_at(camera, Vector((center.x, center.y, hi.z + fit)),
                             Vector((center.x, center.y, lo.z)))
                else:  # ground: eye level, checks anchoring
                    camera_data.type = "PERSP"
                    eye = Vector((
                        center.x + radius * 2.1,
                        center.y - radius * 2.1,
                        lo.z + max(size * 0.035, 0.05),
                    ))
                    _look_at(camera, eye, Vector((center.x, center.y, lo.z + size * 0.22)))

                path = out_dir / f"{prefix}_{view}.png"
                scene.render.filepath = str(path)
                problems = []
                for candidate in chain:
                    try:
                        _apply_engine(candidate, samples)
                        bpy.ops.render.render(write_still=True)
                    except Exception as exc:  # noqa: BLE001 - try the next engine
                        problems.append(f"{candidate}: {type(exc).__name__} {exc}")
                        continue
                    if path.exists():
                        break
                    problems.append(f"{candidate}: reported success but wrote no file")
                if path.exists():
                    written.append(str(path))
                else:
                    print(f"[shape_tools.preview] {view} failed: " + " | ".join(problems))
    finally:
        scene.render.engine = saved["engine"]
        scene.camera = saved["camera"]
        scene.render.resolution_x = saved["x"]
        scene.render.resolution_y = saved["y"]
        scene.render.resolution_percentage = saved["percent"]
        scene.render.image_settings.file_format = saved["format"]
        scene.render.filepath = saved["filepath"]
        scene.render.film_transparent = saved["film_transparent"]

    return written


from .export import export_blend, save_blend, export_glb


__all__ = [
    "VIEWS", "reset", "ensure_collection", "move_to", "refresh",
    "measure", "measure_all", "world_bounds", "summary", "bake",
    "height_at", "place_on", "light", "stand_in", "preview",
    "export_blend", "save_blend", "export_glb",
    "SUN_NAME", "FILL_NAME",
]
