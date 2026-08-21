"""
The shortest path to a building.

Run with the interpreter that has bpy:

    python examples/01_quick_start.py

Writes ``out/examples/quick_start.blend``.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bpy

import buildings

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "out", "examples")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    # One line: a preset from the original file, as a Geometry Nodes object.
    # realize=True appends a Realize Instances node.  The graph's own output is
    # instances, which look right in the viewport but come back empty from
    # new_from_object() -- that only returns the mesh component.  Realize if you
    # intend to measure or export; leave it off to keep the instancing cheap.
    obj = buildings.build("Building 5", floors=6, realize=True)
    print(f"{obj.name}: modifier {obj.modifiers[0].node_group.name}")

    # Floors is a real modifier input, so it is animatable and re-evaluable.
    for n in (1, 3, 12):
        buildings.BuildingGenerator.set_floors(obj, n)
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg), depsgraph=dg)
        print(f"  {n:2d} floors -> {len(me.vertices):4d} verts, "
              f"{len(me.polygons):3d} faces")
        bpy.data.meshes.remove(me)
    buildings.BuildingGenerator.set_floors(obj, 6)

    # The same preset with no Geometry Nodes at all -- plain mesh, same numbers.
    plain = buildings.BuildingGenerator.from_preset("Building 5", floors=6).build_mesh(
        name="Building 5 (direct)")
    plain.location.x = 4.0
    print(f"{plain.name}: {len(plain.data.vertices)} verts, "
          f"{len(plain.data.polygons)} faces, "
          f"materials {[m.name if m else None for m in plain.data.materials]}")

    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "quick_start.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    print("saved", path)


if __name__ == "__main__":
    main()
