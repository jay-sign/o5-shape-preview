"""Which input difference causes the Rock_GN divergence? Test each in isolation.

Two candidates fell out of diag_rock_input.py:
  A. the object transform (the .blend's Rock_GN sits at z=-0.431, the rebuild at 0)
  B. edge direction — from_pydata emits [0,2] where the source stored [2,0];
     the edge *order* is identical, only each pair's winding is flipped.

Both are cheap to toggle, so rather than reason about whether Catmull-Clark
cares about edge winding, just try it.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "python_api")))

import bpy  # noqa: E402

TARGET = "3db76ddcc9dc5158"      # what the .blend produces

# The source object's edge list, in order, with its original winding.
SRC_EDGES = [(2, 0), (0, 1), (1, 3), (3, 2), (6, 2), (3, 7),
             (7, 6), (4, 6), (7, 5), (5, 4), (0, 4), (5, 1)]
SRC_LOC = (0.0, 0.0, -0.4311329126358032)


def run(label, flip_edges=False, set_loc=False):
    from rock_generator import api
    bpy.ops.wm.read_homefile(use_empty=True)
    api.ensure_library()
    ob = api.create_rock()

    if set_loc:
        ob.location = SRC_LOC
    if flip_edges:
        flat = [i for pair in SRC_EDGES for i in pair]
        ob.data.edges.foreach_set("vertices", flat)
        ob.data.update()
        got = [tuple(e.vertices) for e in ob.data.edges]
        assert got == SRC_EDGES, got

    st = api.evaluate(ob)
    mark = "  <== MATCH" if st["pos_sha256"] == TARGET else ""
    print(f"  {label:<28} {st['vertices']:>7} verts  {st['pos_sha256']}{mark}")
    return st["pos_sha256"]


def main():
    print(f"target (.blend)              {'':>7}         {TARGET}")
    run("baseline")
    run("transform restored", set_loc=True)
    run("edge winding restored", flip_edges=True)
    run("both", flip_edges=True, set_loc=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
