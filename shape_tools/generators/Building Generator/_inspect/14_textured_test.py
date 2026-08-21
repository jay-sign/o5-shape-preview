"""
Are the rebuilt materials actually textured?

Unpacks nothing itself -- run `python -m blendkit unpack <blend> -o out/textures`
first.  Then builds all 29 materials pointed at that folder and checks every
Image Texture node resolved to real pixels rather than a placeholder.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "python_api"))

import bpy

from buildings import BuildingGenerator, materials
from buildings.material_specs import MATERIAL_SPECS

TEX = os.path.join(os.path.dirname(HERE), "python_api", "out", "textures")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    print("texture dir:", TEX, "exists" if os.path.isdir(TEX) else "MISSING")
    print(f"  {len(os.listdir(TEX))} files\n" if os.path.isdir(TEX) else "")

    # ---- every texture slot in every material, with and without the folder
    for label, tdir in (("no texture_dir", None), ("with texture_dir", TEX)):
        real = placeholder = 0
        missing = []
        for name in MATERIAL_SPECS:
            mat = materials.ensure(name, texture_dir=tdir)
            for node in mat.node_tree.nodes:
                if node.bl_idname != "ShaderNodeTexImage":
                    continue
                img = node.image
                # Blender decodes image data lazily, so `has_data` is False on a
                # perfectly good file until something touches the pixels.  Test
                # what actually matters: is it backed by a file that exists?
                path = bpy.path.abspath(img.filepath) if img else ""
                resolved = bool(img and img.source == "FILE"
                                and path and os.path.isfile(path))
                if resolved:
                    real += 1
                else:
                    placeholder += 1
                    missing.append(f"{name}/{node.label}:{img.name if img else None}")
        print(f"{label:<18} real textures {real:3d}   placeholders {placeholder:3d}")
        if placeholder and tdir:
            for m in missing[:10]:
                print("    unresolved:", m)
        # wipe materials so the next pass rebuilds from scratch
        for m in list(bpy.data.materials):
            bpy.data.materials.remove(m)
        for i in list(bpy.data.images):
            bpy.data.images.remove(i)

    # ---- a real textured build, saved so it can be opened and looked at
    print()
    objs = []
    for i, name in enumerate(["Building 1", "Building 5", "Building 12",
                              "Building 20", "Building 29"]):
        gen = BuildingGenerator.from_preset(name, floors=5, texture_dir=TEX)
        obj = gen.build(name=name, realize=True)
        obj.location.x = i * 4.0
        objs.append(obj)

    dg = bpy.context.evaluated_depsgraph_get()
    for obj in objs:
        me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg), depsgraph=dg)
        slots = [m.name if m else None for m in me.materials]
        imgs = set()
        for m in me.materials:
            if not m or not m.node_tree:
                continue
            for n in m.node_tree.nodes:
                if n.bl_idname == "ShaderNodeTexImage" and n.image:
                    imgs.add((n.image.name, tuple(n.image.size)))
        print(f"{obj.name:<12} {len(me.vertices):4d}v {len(me.polygons):3d}f  "
              f"slots {slots}")
        for nm, sz in sorted(imgs):
            print(f"                 {nm:<44} {sz[0]}x{sz[1]}")
        bpy.data.meshes.remove(me)

    out = os.path.join(os.path.dirname(HERE), "python_api", "out", "examples")
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "textured.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    print("\nsaved", path)


if __name__ == "__main__":
    main()
