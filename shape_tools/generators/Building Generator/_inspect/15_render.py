"""
Render the recreated buildings -- the actual proof that this produces an asset.

Needs the textures on disk first:
    python -m blendkit unpack "<blend>" -o python_api/out/textures
"""

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "python_api"))

import bpy
import mathutils

from buildings import BuildingGenerator

ROOT = os.path.join(os.path.dirname(HERE), "python_api", "out")
TEX = os.path.join(ROOT, "textures")


def look_at(obj, target):
    d = mathutils.Vector(target) - obj.location
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    # Note on scale: one "floor" unit is one *panel*, and the panel textures are
    # photographs that already depict ~15-20 storeys of windows each.  So 3 units
    # reads as a mid-rise, not a 3-storey walk-up.
    built = []
    specs = [("Building 1", 3), ("Building 5", 4), ("Building 12", 3),
             ("Building 20", 5), ("Building 29", 4)]
    x = 0.0
    for name, floors in specs:
        gen = BuildingGenerator.from_preset(name, floors=floors, texture_dir=TEX)
        obj = gen.build(name=name, realize=True)
        obj.location.x = x
        built.append(obj)
        x += 3.4

    for w, d, f, mat in ((3, 2, 4, "w6"), (2, 2, 6, "w19")):
        gen = BuildingGenerator.box(w, d, floors=f, material=mat, texture_dir=TEX)
        obj = gen.build(name=f"box {w}x{d}", realize=True)
        obj.location = (x, -1.2, 0.0)
        built.append(obj)
        x += w + 2.2

    # Ground plane
    bpy.ops.mesh.primitive_plane_add(size=200)
    ground = bpy.context.active_object
    gmat = bpy.data.materials.new("ground")
    if gmat.node_tree is None and hasattr(gmat, "use_nodes"):
        gmat.use_nodes = True
    gmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = \
        (0.22, 0.22, 0.24, 1.0)
    gmat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    ground.data.materials.append(gmat)

    # Sky + sun so the facades read
    world = bpy.data.worlds.new("World")
    scene.world = world
    wt = world.node_tree
    bg = wt.nodes.get("Background") or wt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.19, 0.28, 0.44, 1.0)
    bg.inputs["Strength"].default_value = 1.1

    sun_data = bpy.data.lights.new("Sun", type="SUN")
    sun_data.energy = 4.0
    sun_data.angle = math.radians(3.0)
    sun = bpy.data.objects.new("Sun", sun_data)
    scene.collection.objects.link(sun)
    sun.location = (14, -18, 26)

    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = 50
    cam = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    # Frame everything: measure the built geometry, then back the camera off far
    # enough that the whole bounding sphere fits the narrower field of view.
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for obj in built:
        me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg), depsgraph=dg)
        pts += [obj.matrix_world @ v.co for v in me.vertices]
        bpy.data.meshes.remove(me)
    lo = mathutils.Vector(tuple(min(p[i] for p in pts) for i in range(3)))
    hi = mathutils.Vector(tuple(max(p[i] for p in pts) for i in range(3)))
    centre = (lo + hi) / 2.0
    span = hi - lo

    aspect = scene.render.resolution_x / scene.render.resolution_y
    fov_x = 2.0 * math.atan(cam_data.sensor_width / (2.0 * cam_data.lens))
    fov_y = 2.0 * math.atan(math.tan(fov_x / 2.0) / aspect)
    # Fit width and height independently and take the binding one.  Fitting the
    # bounding sphere instead would waste most of the frame on a wide, low row.
    dist = max(span.x / 2.0 / math.tan(fov_x / 2.0),
               span.z / 2.0 / math.tan(fov_y / 2.0)) * 1.15
    print(f"scene bounds {tuple(round(v, 2) for v in lo)} .. "
          f"{tuple(round(v, 2) for v in hi)}  span {tuple(round(v, 2) for v in span)}"
          f"  cam {dist:.1f}")

    direction = mathutils.Vector((0.18, -1.0, 0.24)).normalized()
    cam.location = centre + direction * dist
    look_at(cam, centre)
    look_at(sun, centre)

    # EEVEE under whatever id this Blender uses for it
    engines = bpy.types.Scene.bl_rna.properties["render"].fixed_type \
        .properties["engine"].enum_items.keys()
    for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        if eng in engines:
            scene.render.engine = eng
            break
    print("engine:", scene.render.engine, "| available:", list(engines))

    scene.render.resolution_x = 1600
    scene.render.resolution_y = 800
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    out = os.path.join(ROOT, "examples", "render.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    scene.render.filepath = out

    print("rendering", out)
    bpy.ops.render.render(write_still=True)
    print("wrote", out, os.path.getsize(out) // 1024, "KiB")


if __name__ == "__main__":
    main()
