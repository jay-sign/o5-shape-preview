"""The two scripts that run *inside* Blender on behalf of a design sub-agent.

They live in their own module because they are source text, not code that runs
here: one attempt = one fresh ``bpy`` process (see :mod:`shape_tools.runner`),
and these are what that process executes. Keeping them out of
:mod:`shape_tools.design` also keeps the brace-doubling confined to one file.

Both end with an ``emit({...})`` whose keys are the sub-agent's whole view of
what it just built, so they are deliberately over-informative: vertex counts,
world size and material names are what let a model say "that is 40 m tall, I
asked for 9" without another tool call.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# geometry
# ---------------------------------------------------------------------------

GEOMETRY = '''
import json, time
import bpy
import mathutils
from shape_tools import generators, materials, scene

kind = {kind!r}
params = json.loads({params!r})
variants = max(1, int({variants!r}))
seed_key = {seed_key!r}
surface = {surface!r}
out_dir = {out_dir!r}
prefix = {prefix!r}
shading = {shading!r}
resolution = int({resolution!r})
views = {views!r}

scene.reset()

started = time.time()
objects = []
base_seed = params.get(seed_key, 1) if seed_key else None
for index in range(variants):
    call = dict(params)
    if seed_key and variants > 1:
        call[seed_key] = int(base_seed) + index
        call["name"] = "{name}_%d" % (index + 1)
    objects.append(generators.make(kind, **call))
build_seconds = time.time() - started

# Lay variants out along +X, each one clear of the last by its own footprint.
if len(objects) > 1:
    cursor = 0.0
    for obj in objects:
        bounds = scene.world_bounds([obj])
        if bounds is None:
            cursor += 2.0
            continue
        lo, hi = bounds
        width = max(hi.x - lo.x, 0.5)
        obj.location.x = cursor - lo.x
        cursor += width * 1.25

surface_note = ""
if surface:
    for obj in objects:
        materials.apply_material(obj, materials.material(surface, glb_safe=False))

info = scene.measure(objects[0])

# measure() reports an OBJECT-space bbox taken from real vertex positions, so the
# world size is those eight corners through matrix_world. Deliberately not
# scene.world_bounds() here: that reads the evaluated object's bound_box, which
# comes back collapsed to a point often enough after a to_mesh()/to_mesh_clear()
# pass to have already reported a 0 x 0 x 0 rock once.
obj = objects[0]
box_lo = info.get("bbox_min")
box_hi = info.get("bbox_max")
if box_lo and box_hi:
    corners = [
        obj.matrix_world @ mathutils.Vector((x, y, z))
        for x in (box_lo[0], box_hi[0])
        for y in (box_lo[1], box_hi[1])
        for z in (box_lo[2], box_hi[2])
    ]
    lo = [round(min(c[i] for c in corners), 3) for i in range(3)]
    hi = [round(max(c[i] for c in corners), 3) for i in range(3)]
else:
    # No mesh at all - a volume, or a graph that emitted nothing. Fall back to
    # the instance walk, which is the only thing that can see instanced output.
    bounds = scene.world_bounds([obj])
    lo = [round(v, 3) for v in bounds[0]] if bounds else [0.0, 0.0, 0.0]
    hi = [round(v, 3) for v in bounds[1]] if bounds else [0.0, 0.0, 0.0]

previews = scene.preview(
    objects, out_dir, prefix=prefix, views=views, shading=shading,
    resolution=resolution, samples=24, isolate=True, ground_plane=True,
)

emit({{
    "params": params,
    "variants": variants,
    "objects": [o.name for o in objects],
    "build_seconds": round(build_seconds, 2),
    "vertices": info.get("vertices", 0),
    "polygons": info.get("polygons", 0),
    "size": [round(h - l, 3) for l, h in zip(lo, hi)],
    "world_min": lo,
    "world_max": hi,
    "sits_at_z": round(lo[2], 3),
    "materials": info.get("materials", []),
    "attributes": info.get("attributes", []),
    "surface": surface or None,
    "measure_error": info.get("error"),
    "previews": previews,
}})
'''


# ---------------------------------------------------------------------------
# material
# ---------------------------------------------------------------------------

MATERIAL = '''
import json
# `import bpy` first, always: with the standalone bpy wheel its submodules are only
# registered in sys.modules once bpy itself has initialised, so `import bmesh` on
# the line above this one raises ModuleNotFoundError even though bmesh is present.
import bpy
import bmesh
from shape_tools import materials, scene

base = {base!r}
overrides = json.loads({overrides!r})
glb_safe = bool({glb_safe!r})
out_dir = {out_dir!r}
prefix = {prefix!r}
resolution = int({resolution!r})
tiling = float({tiling!r})

scene.reset()

# A sphere shows roughness falloff and transmission; a flat tile beside it shows
# how the texture repeats, which is the failure a sphere hides.
#
# bm.loops.layers.uv.new() BEFORE the create op, in both cases: calc_uvs=True only
# fills a UV layer that already exists, it does not make one. Without this the
# swatch has no UVs at all, every texel lookup lands on the same coordinate, and
# both textures render as one flat grey - which is exactly what shipped until a
# probe put a with-UVs and a without-UVs sphere side by side.
sphere_mesh = bpy.data.meshes.new("Swatch")
bm = bmesh.new()
bm.loops.layers.uv.new("UVMap")
bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=1.0, calc_uvs=True)
bm.to_mesh(sphere_mesh)
bm.free()
# Smooth, or the quad facets read as surface detail - which is actively misleading
# on a scalar surface, where any texture the specialist thinks it sees is imaginary.
for face in sphere_mesh.polygons:
    face.use_smooth = True
sphere = bpy.data.objects.new("Swatch", sphere_mesh)
bpy.context.scene.collection.objects.link(sphere)
sphere.location = (-1.4, 0.0, 1.0)

tile_mesh = bpy.data.meshes.new("Tile")
bmt = bmesh.new()
bmt.loops.layers.uv.new("UVMap")
bmesh.ops.create_grid(bmt, x_segments=1, y_segments=1, size=1.0, calc_uvs=True)
bmt.to_mesh(tile_mesh)
bmt.free()
tile = bpy.data.objects.new("Tile", tile_mesh)
bpy.context.scene.collection.objects.link(tile)
tile.location = (1.6, 0.0, 1.0)
tile.scale = (tiling, tiling, 1.0)
tile.rotation_euler = (1.5707963, 0.0, 0.0)

mat = materials.material(base, glb_safe=glb_safe, reuse=False, **overrides)
for obj in (sphere, tile):
    materials.apply_material(obj, mat, link="OBJECT")

tree = mat.node_tree
bsdf = next((n for n in tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
# Compare node names, never identity: bpy re-wraps RNA structs on every access,
# so `link.to_node is bsdf` is False even when it is the same node.
drivers = {{l.to_socket.name: l.from_node.name for l in tree.links
           if bsdf is not None and l.to_node.name == bsdf.name}}
driven = sorted(drivers)
images = [n.image.name for n in tree.nodes
          if n.bl_idname == "ShaderNodeTexImage" and n.image]

previews = scene.preview(
    [sphere, tile], out_dir, prefix=prefix, views=("perspective",),
    shading="material", resolution=resolution, samples=48,
    isolate=True, ground_plane=False,
)

# The nodes shape_tools.materials inserts to make an override real on a
# photographic surface. Any other node driving a socket means the literal is dead.
OVERRIDE_NODES = {{
    "roughness_override": "your number, as the average of the roughness map",
    "base_color_override": "your colour, multiplied over the photo as a tint",
}}

def contributed(source):
    """What the inserted override node is really contributing.

    Not the BSDF socket: a tint lives on the mix node's second colour input, and
    the BSDF's own Base Color literal still holds the stock 0.8 grey that nothing
    reads. Asking the node that does the work is the only honest number.
    """
    node = tree.nodes.get(source)
    if node is None:
        return None
    if source == "roughness_override":
        lo = node.inputs["To Min"].default_value
        hi = node.inputs["To Max"].default_value
        return round((lo + hi) / 2.0, 4)
    for socket in node.inputs:
        if socket.name == "B" and socket.type == "RGBA":
            return [round(float(c), 4) for c in socket.default_value]
    return None


def value_of(socket):
    """The socket's literal, and what the renderer is really doing with it.

    A linked socket ignores its default_value, so returning the number alone
    reports a roughness of 0.08 for a surface whose roughness comes from a
    photograph. But two of those links are nodes shape_tools inserts precisely so
    that an override does take effect, and there the literal is live - reporting
    it as ignored would be the same lie in the other direction.
    """
    try:
        raw = bsdf.inputs[socket].default_value
    except (KeyError, AttributeError, TypeError):
        return None
    try:
        value = [round(float(c), 4) for c in raw]
    except TypeError:
        value = round(float(raw), 4)
    source = drivers.get(socket)
    if source is None:
        return value
    if source in OVERRIDE_NODES:
        return {{"value": contributed(source), "applied_as": OVERRIDE_NODES[source]}}
    return {{"driven_by_texture": True, "ignored_literal": value}}


inert = materials.inert_overrides(base, overrides, glb_safe=glb_safe)

emit({{
    "material": mat.name,
    "base": base,
    "overrides": overrides,
    "inert_overrides": inert,
    "glb_safe": glb_safe,
    "nodes": len(tree.nodes),
    "node_types": sorted({{n.bl_idname.replace("ShaderNode", "") for n in tree.nodes}}),
    "images": images,
    "driven_sockets": driven,
    "uv_layers": {{o.name: [l.name for l in o.data.uv_layers] for o in (sphere, tile)}},
    "base_color": value_of("Base Color"),
    "roughness": value_of("Roughness"),
    "metallic": value_of("Metallic"),
    "previews": previews,
}})
'''


# ---------------------------------------------------------------------------
# whole scene: lighting, and reviewing what the coder built
# ---------------------------------------------------------------------------

SCENE = '''
import json, runpy, time, traceback
import bpy
from shape_tools import scene

script = {script!r}
preset = {preset!r}
overrides = json.loads({overrides!r})
out_dir = {out_dir!r}
prefix = {prefix!r}
resolution = int({resolution!r})
samples = int({samples!r})
views = {views!r}

scene.reset()

# What is being lit: either the coder's own scene.py - where a traceback is a
# finding to report rather than a reason to abort, since a half-built scene still
# shows what got that far - or the fixed stand-in composition.
built = {{}}
script_error = ""
started = time.time()
if script:
    try:
        runpy.run_path(script, run_name="__main__")
    except BaseException:
        script_error = traceback.format_exc(limit=8)
    built["script"] = script
else:
    built = scene.stand_in()
built["build_seconds"] = round(time.time() - started, 2)

# Light before summarising, so the summary reports the lights that will be in the
# render rather than the ones the script happened to leave behind.
applied = None
if preset:
    applied = scene.light(preset, **overrides)

info = scene.summary()

# relight=False throughout: what the scene's own lighting looks like is the whole
# question here. preview()'s default would overwrite the world colour and strength
# with its neutral grey and render a frame that answers nothing.
previews = scene.preview(
    None, out_dir, prefix=prefix, views=views, shading="material",
    resolution=resolution, samples=samples, isolate=False,
    ground_plane=False, relight=False,
)

emit({{
    "built": built,
    "script_error": script_error,
    "lighting": applied,
    "scene": info,
    "previews": previews,
}})
'''


def geometry(
    *,
    kind: str,
    params: dict[str, Any],
    out_dir: str | Path,
    prefix: str,
    variants: int = 1,
    seed_key: str | None = None,
    surface: str | None = None,
    shading: str = "material",
    resolution: int = 640,
    views: tuple[str, ...] = ("perspective", "ground"),
    name: str = "Variant",
) -> str:
    """Fill in :data:`GEOMETRY` for one attempt."""
    return GEOMETRY.format(
        kind=kind,
        params=json.dumps(params),
        variants=variants,
        seed_key=seed_key,
        surface=surface,
        out_dir=str(out_dir),
        prefix=prefix,
        shading=shading,
        resolution=resolution,
        views=views,
        name=name,
    )


def material(
    *,
    base: str,
    overrides: dict[str, Any],
    out_dir: str | Path,
    prefix: str,
    glb_safe: bool = True,
    resolution: int = 640,
    tiling: float = 1.6,
) -> str:
    """Fill in :data:`MATERIAL` for one attempt."""
    return MATERIAL.format(
        base=base,
        overrides=json.dumps(overrides),
        glb_safe=glb_safe,
        out_dir=str(out_dir),
        prefix=prefix,
        resolution=resolution,
        tiling=tiling,
    )


def scene(
    *,
    out_dir: str | Path,
    prefix: str,
    script: str | None = None,
    preset: str | None = None,
    overrides: dict[str, Any] | None = None,
    resolution: int = 768,
    samples: int = 32,
    views: tuple[str, ...] = ("perspective", "ground"),
) -> str:
    """Fill in :data:`SCENE` for one attempt.

    Args:
        script: Path to a scene script to run first. ``None`` builds the fixed
            stand-in composition instead, which is what makes lighting designable
            before there is a scene to light.
        preset: Lighting preset to apply. ``None`` renders whatever the script set
            up, which is the review case.
    """
    return SCENE.format(
        script=str(script) if script else "",
        preset=preset or "",
        overrides=json.dumps(overrides or {}),
        out_dir=str(out_dir),
        prefix=prefix,
        resolution=resolution,
        samples=samples,
        views=views,
    )


__all__ = [
    "GEOMETRY", "MATERIAL", "SCENE", "geometry", "material", "scene",
]
