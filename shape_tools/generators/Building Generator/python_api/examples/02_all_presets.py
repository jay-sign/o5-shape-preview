"""
All 29 presets, laid out in a grid -- the whole original file, regenerated.

    python examples/02_all_presets.py

Writes ``out/examples/all_presets.blend``.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bpy

from buildings import build_all_presets, presets

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "out", "examples")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    objs = build_all_presets(floors=4, spacing=3.0, per_row=6)
    print(f"built {len(objs)} buildings from {len(presets.PRESETS)} presets")

    # Each preset knows its own structure; print a few rows of the table.
    print(f"{'preset':<14} {'panel':<5} {'walls':>5} {'orphan':>6} {'slab':>6}")
    for name in presets.PRESET_ORDER[:6]:
        p = presets.PRESETS[name]
        slab = "per-floor" if p.slab and p.slab.points is None else (
            str(p.slab.points) if p.slab else "-")
        print(f"{p.name:<14} {p.panel:<5} {len(p.walls):5d} "
              f"{len(p.orphan_walls):6d} {slab:>9}")
    print("  ...")

    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "all_presets.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    print("saved", path)


if __name__ == "__main__":
    main()
