"""
Render every preset from the original file and from the rebuild, and diff the images.

:mod:`validate_against_source` proves the *geometry* matches, down to every vertex
of every preset.  It says nothing about how any of it looks: materials, image
textures, UVs, the alpha cutout that turns a quad into a leaf, and the three baked
normal attributes the leaf shaders read instead of the real normals.  A render
exercises all of that, so this is the other half of the proof.

Both sides are rendered in a scene this script builds from nothing -- same camera
placement, same sun, same Cycles settings, denoising off and a fixed seed -- so the
only variable left is the asset.  The camera is framed on the *source* geometry and
those exact numbers are reused for the rebuild rather than recomputed, so a framing
difference can never flatter the comparison.

Each object is rendered alone, with the other generators' modifiers switched off,
matching how the numeric validation evaluates them.

Outputs, under ``out/proof/``:

    source_<name>.png, rebuilt_<name>.png      the raw renders
    contact_sheet.png                          source | rebuilt | 10x difference

Usage::

    python render_proof.py [path/to/source.blend] [--res 320] [--samples 24]
                           [--only Birch]
"""
from __future__ import annotations

import argparse
import os
import sys

import bpy
import mathutils
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from validate_against_source import (DEFAULT_BLEND, GENERATOR_TREES,  # noqa: E402
                                     make_visible)

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", "proof")

#: Camera direction and distance, in units of the object's bounding sphere.
VIEW_DIR = mathutils.Vector((0.72, -1.0, 0.30))
VIEW_DIST = 2.6


# --------------------------------------------------------------------------------------
# scene
# --------------------------------------------------------------------------------------

def setup_scene(res: int, samples: int):
    """
    A deliberately plain scene, built the same way on both sides.

    Cycles on the CPU rather than EEVEE: EEVEE needs a GPU context that the ``bpy``
    module does not have when it runs headless.  Denoising is off and the seed is
    fixed because a denoiser is free to be non-reproducible, and this comparison is
    only worth running if the renderer itself is repeatable.
    """
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.cycles.seed = 0
    scene.cycles.use_animated_seed = False
    scene.render.resolution_x = res
    scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.view_settings.view_transform = "Standard"      # no filmic surprises

    world = bpy.data.worlds.new("proof")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.16, 0.18, 0.22, 1.0)
    bg.inputs[1].default_value = 1.0

    light = bpy.data.lights.new("proof_sun", "SUN")
    light.energy = 4.0
    light.angle = 0.15
    sun = bpy.data.objects.new("proof_sun", light)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (0.95, 0.15, -0.85)

    cam = bpy.data.objects.new("proof_cam", bpy.data.cameras.new("proof_cam"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    return cam, {sun.name, cam.name}


def bounds(obj) -> tuple[mathutils.Vector, float]:
    """Centre and bounding-sphere radius of an object's *evaluated* geometry."""
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg), depsgraph=dg)
    try:
        n = len(me.vertices)
        if not n:
            return obj.matrix_world.translation.copy(), 1.0
        co = np.empty(n * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3) @ np.array(obj.matrix_world.to_3x3()).T
        co += np.array(obj.matrix_world.translation)
        lo, hi = co.min(axis=0), co.max(axis=0)
    finally:
        bpy.data.meshes.remove(me)
    centre = mathutils.Vector((lo + hi) / 2.0)
    radius = float(np.linalg.norm(hi - lo)) / 2.0
    return centre, max(radius, 1e-3)


def aim(cam, centre: mathutils.Vector, radius: float) -> None:
    cam.location = centre + VIEW_DIR.normalized() * (radius * VIEW_DIST)
    cam.rotation_euler = (centre - cam.location).to_track_quat("-Z", "Y").to_euler()


def allow_rendering() -> None:
    """
    Clear collection-level render disables.

    ``make_visible`` gets an object into the *view layer*, which is all the
    depsgraph needs; rendering has a second gate. The source file keeps its presets
    in ``STG_Assets``, which has ``hide_render = True`` -- the camera icon in the
    outliner -- so every object in it renders as empty background no matter what
    ``Object.hide_render`` says. Nothing to do with the rebuild; it just has to be
    switched off before the original can be photographed.
    """
    for coll in bpy.data.collections:
        coll.hide_render = False
        coll.hide_viewport = False


def solo(obj, targets, extra_keep: set[str]) -> None:
    """
    Render *obj* and nothing else.

    Other generator objects get their modifiers switched off, not just
    ``hide_render``: an object hidden from the camera is still evaluated, and
    evaluating the others alongside this one is exactly what shifts one preset by
    a ULP (quirks 'evaluation_order').  Switching the modifier off keeps it out of
    the depsgraph work altogether.
    """
    for other in targets:
        if other is obj:
            continue
        for mod in other.modifiers:
            mod.show_viewport = False
            mod.show_render = False
    for o in bpy.data.objects:
        o.hide_render = not (o is obj or o.name in extra_keep)
    for mod in obj.modifiers:
        mod.show_viewport = True
        mod.show_render = True
    bpy.context.view_layer.update()


def render_to(path: str) -> None:
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


# --------------------------------------------------------------------------------------
# passes
# --------------------------------------------------------------------------------------

def render_source(path: str, res: int, samples: int, only: str | None):
    """Render each preset from the original file; return the camera used for each."""
    bpy.ops.wm.open_mainfile(filepath=path)
    cam, keep = setup_scene(res, samples)
    targets = [o for o in bpy.data.objects
               if any(getattr(m, "node_group", None) is not None
                      and m.node_group.name in GENERATOR_TREES
                      for m in o.modifiers)]
    if only:
        targets = [o for o in targets if only.lower() in o.name.lower()]
    for obj in targets:
        make_visible(obj)
    allow_rendering()
    bpy.context.view_layer.update()

    cameras: dict[str, tuple] = {}
    for obj in targets:
        solo(obj, targets, keep)
        centre, radius = bounds(obj)
        aim(cam, centre, radius)
        cameras[obj.name] = (tuple(cam.location), tuple(cam.rotation_euler))
        render_to(os.path.join(OUT_DIR, f"source_{obj.name}.png"))
        print(f"  rendered source  {obj.name}")
    return cameras


def render_rebuilt(cameras: dict[str, tuple], res: int, samples: int):
    """Render the same presets from the rebuild, reusing the source's cameras."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import stgtree
    from stgtree import nodegroups, presets

    nodegroups.ensure_library()
    cam, keep = setup_scene(res, samples)
    by_object = {p.object_name: p for p in
                 (presets.PRESETS[k] for k in presets.PRESET_ORDER)}

    built = []
    for name in cameras:
        p = by_object.get(name)
        if p is None:
            continue
        gen = stgtree.Generator.from_preset(p.label)
        gen.build(rebuild=False)
        built.append((name, gen.object))
    objs = [o for _, o in built]
    bpy.context.view_layer.update()

    for name, obj in built:
        solo(obj, objs, keep)
        loc, rot = cameras[name]
        cam.location = loc
        cam.rotation_euler = rot
        render_to(os.path.join(OUT_DIR, f"rebuilt_{name}.png"))
        print(f"  rendered rebuilt {name}")
    return [n for n, _ in built]


# --------------------------------------------------------------------------------------
# image comparison
# --------------------------------------------------------------------------------------

def pixels(path: str) -> np.ndarray:
    """An RGB float array, rows bottom-up, as Blender stores them."""
    img = bpy.data.images.load(path)
    try:
        buf = np.empty(len(img.pixels), dtype=np.float32)
        img.pixels.foreach_get(buf)
        return buf.reshape(img.size[1], img.size[0], 4)[:, :, :3].copy()
    finally:
        bpy.data.images.remove(img)


def contact_sheet(names: list[str], out_path: str, gain: float = 10.0) -> list[tuple]:
    """
    One row per preset: source, rebuilt, and their difference amplified *gain* times.

    Returns per-preset (name, max channel difference, mean channel difference) so
    the numbers can be printed next to the picture.
    """
    rows, stats = [], []
    for name in names:
        a = pixels(os.path.join(OUT_DIR, f"source_{name}.png"))
        b = pixels(os.path.join(OUT_DIR, f"rebuilt_{name}.png"))
        if a.shape != b.shape:
            print(f"  ! {name}: {a.shape} vs {b.shape}, skipped")
            continue
        d = np.abs(a - b)
        stats.append((name, float(d.max()), float(d.mean())))
        rows.append(np.concatenate([a, b, np.clip(d * gain, 0.0, 1.0)], axis=1))

    if not rows:
        return stats
    sheet = np.concatenate(rows[::-1], axis=0)          # first preset on top
    h, w = sheet.shape[:2]
    img = bpy.data.images.new("contact_sheet", width=w, height=h, alpha=False)
    flat = np.concatenate([sheet, np.ones((h, w, 1), dtype=np.float32)], axis=2)
    img.pixels.foreach_set(flat.ravel())
    img.filepath_raw = out_path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)
    return stats


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("blend", nargs="?", default=DEFAULT_BLEND)
    ap.add_argument("--res", type=int, default=320)
    ap.add_argument("--samples", type=int, default=24)
    ap.add_argument("--only", default=None, help="substring filter on object name")
    args = ap.parse_args([a for a in sys.argv[1:] if not a.startswith("-b")])

    if not os.path.isfile(args.blend):
        print(f"source .blend not found: {args.blend}")
        return 2
    os.makedirs(OUT_DIR, exist_ok=True)

    print(f"Blender {bpy.app.version_string}   Cycles CPU, {args.samples} samples, "
          f"{args.res}x{args.res}\n")
    print("rendering the original ...")
    cameras = render_source(args.blend, args.res, args.samples, args.only)
    print("\nrendering the rebuild ...")
    names = render_rebuilt(cameras, args.res, args.samples)

    print("\nimage comparison")
    print("-" * 78)
    sheet = os.path.join(OUT_DIR, "contact_sheet.png")
    stats = contact_sheet(names, sheet)
    worst = 0.0
    for name, mx, mean in stats:
        worst = max(worst, mx)
        verdict = "identical" if mx == 0.0 else f"max {mx:.4f}  mean {mean:.6f}"
        print(f"  {name:<34} {verdict}")
    print("-" * 78)
    exact = sum(1 for _, mx, _ in stats if mx == 0.0)
    print(f"{exact}/{len(stats)} renders are pixel-identical; worst channel "
          f"difference {worst:.4f}")
    print(f"contact sheet: {sheet}")
    return 0 if exact == len(stats) else 1


if __name__ == "__main__":
    sys.exit(main())
