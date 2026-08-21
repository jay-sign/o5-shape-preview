"""
Past the presets: footprints and panels the original file cannot make.

The source file has 29 hard-coded footprints, all 1x1 or 2x1 bays, each with its
own node graph.  Once the workflow is Python, the footprint is an argument.

    python examples/03_beyond_the_presets.py

Writes ``out/examples/beyond_the_presets.blend``.
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bpy

from buildings import (BuildingGenerator, SlabPlacement, WallPlacement,
                       facades)

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "out", "examples")


def l_shaped_tower(floors=8, material="w13"):
    """
    A hand-authored footprint: an L, built from wall placements directly.

    A panel stands in the YZ plane facing -X, so a wall's Z rotation is 0 facing
    west, pi east, pi/2 south and -pi/2 north.  Each entry is one bay.
    """
    panel = facades.quad(width=1.0, height=1.0, material=material)
    # Footprint outline, counter-clockwise: 3 wide, 3 deep, with the NE bay cut.
    cells = [(0, 0), (1, 0), (2, 0), (0, 1), (1, 1), (0, 2), (1, 2)]
    occupied = set(cells)
    walls = []
    for (i, j) in cells:
        # A face is exterior only where there is no neighbouring bay.
        if (i - 1, j) not in occupied:
            walls.append(WallPlacement(i, j + 0.5, 0.0, 0.0))
        if (i + 1, j) not in occupied:
            walls.append(WallPlacement(i + 1, j + 0.5, math.pi, 0.0))
        if (i, j - 1) not in occupied:
            walls.append(WallPlacement(i + 0.5, j, math.pi / 2, 0.0))
        if (i, j + 1) not in occupied:
            walls.append(WallPlacement(i + 0.5, j + 1, -math.pi / 2, 0.0))
    walls = [WallPlacement(w.x, w.y, w.rotation_z, w.z, k)
             for k, w in enumerate(walls)]
    slab = SlabPlacement(size=(3.0, 3.0, 0.1), translation=(1.5, 1.5, 0.0),
                         scale=(1.0, 1.0, 1.0), points=None, material=material,
                         order=len(walls))
    return BuildingGenerator(walls=walls, slab=slab, panel=panel, floors=floors,
                             base_z=0.0)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    x = 0.0
    for label, gen in [
        ("1x1 x 2",   BuildingGenerator.box(1, 1, floors=2)),
        ("4x3 x 12",  BuildingGenerator.box(4, 3, floors=12, material="w6")),
        ("6x6 x 3",   BuildingGenerator.box(6, 6, floors=3, material="w19")),
        # Bay size is free too: a 2-unit-wide panel makes 2-unit bays.
        ("2x2 wide",  BuildingGenerator.box(2, 2, floors=5, bay=2.0,
                                            material="w9")),
        ("L-shaped",  l_shaped_tower(floors=8)),
    ]:
        obj = gen.build(name=label)
        obj.location.x = x
        nv, nf = gen.predicted_counts()
        print(f"{label:<10} {nv:6d} verts  {nf:5d} faces  "
              f"{len(gen.effective_walls)} walls")
        x += 9.0

    # A custom panel: a 5-vertex gable, still authored lying flat in XY.
    gable = facades.Panel(
        name="gable",
        verts=((0.0, -0.5, 0.0), (0.0, 0.5, 0.0),
               (1.0, -0.5, 0.0), (1.0, 0.5, 0.0), (1.4, 0.0, 0.0)),
        faces=((0, 2, 3, 1), (2, 4, 3)),
        uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),
             (0.0, 0.0), (0.5, 1.0), (1.0, 0.0)),
        material="w20",
    )
    gen = BuildingGenerator.box(2, 2, floors=4, panel=gable)
    obj = gen.build(name="gable tower")
    obj.location.x = x
    print(f"{'gable':<10} {len(gen.active_panel.verts)}-vertex panel, "
          f"height {gen.active_panel.storey_height:.3f}")

    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "beyond_the_presets.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    print("saved", path)


if __name__ == "__main__":
    main()
