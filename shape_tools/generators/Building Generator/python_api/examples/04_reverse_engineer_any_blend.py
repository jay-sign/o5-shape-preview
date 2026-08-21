"""
The general recipe, applied to any .blend -- nothing here knows about buildings.

    python examples/04_reverse_engineer_any_blend.py [path/to/file.blend]

Defaults to the buildings file.  Runs the whole loop:

    extract  ->  report  ->  codegen  ->  rebuild  ->  compare

and prints what matched.  This is the reusable part: point it at a different
file and it will tell you what is inside, hand you a script that rebuilds it,
and check the rebuild against the original.

Writes ``out/examples/<stem>.json``, ``build_<stem>.py`` and ``<stem>_rebuilt.blend``.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bpy

from blendkit import codegen, ir, rebuild, report

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "out", "examples")
DEFAULT = os.path.join(os.path.dirname(HERE), "buildings_generator", "assets",
                       "Buildings Generator.blend")


def measure():
    """Evaluated geometry of every mesh object, in world space."""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    out = {}
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg), depsgraph=dg)
        pts = [obj.matrix_world @ v.co for v in me.vertices]
        out[obj.name] = (
            len(me.vertices), len(me.polygons),
            tuple(round(min((p[i] for p in pts), default=0.0), 4) for i in range(3)),
            tuple(round(max((p[i] for p in pts), default=0.0), 4) for i in range(3)),
            tuple(m.name if m else None for m in me.materials),
        )
        bpy.data.meshes.remove(me)
    return out


def main(argv):
    blend = os.path.abspath(argv[0] if argv else DEFAULT)
    stem = os.path.splitext(os.path.basename(blend))[0].replace(" ", "_").lower()
    os.makedirs(OUT, exist_ok=True)

    # 1. Extract.  RNA introspection, so it does not need to know the node types.
    bpy.ops.wm.open_mainfile(filepath=blend)
    data = ir.extract_blend()
    ir_path = os.path.join(OUT, f"{stem}.json")
    ir.write_ir(data, ir_path)
    before = measure()
    print(f"extracted {ir_path}  ({os.path.getsize(ir_path) // 1024} KiB)")

    # 2. Report.  Read it before trusting anything downstream.
    print(report.format_ir_summary(data))
    trees = data.get("node_groups") or {}
    if trees:
        first = sorted(trees)[0]
        body = report.format_tree(trees[first]).splitlines()
        print(f"  first tree {first!r}, {len(body)} lines; head:")
        for line in body[:8]:
            print("   ", line)

    # 3. Codegen.  A standalone script with no dependency on the .blend or the IR.
    py_path = os.path.join(OUT, f"build_{stem}.py")
    codegen.write(data, py_path)
    print(f"generated {py_path}  ({os.path.getsize(py_path) // 1024} KiB)")

    # 4. Rebuild into an empty file, from the IR.
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rep = rebuild.rebuild_all(data, images=False)
    print(rep.summary())
    after = measure()

    # 5. Compare.  Counts and materials exactly; coordinates with a tolerance,
    #    because the IR stores them rounded.
    same = ok = 0
    for name in sorted(set(before) & set(after)):
        a, b = before[name], after[name]
        counts = a[:2] == b[:2] and a[4] == b[4]
        drift = max((abs(u - v) for i in (2, 3) for u, v in zip(a[i], b[i])),
                    default=0.0)
        ok += 1
        same += counts and drift < 1e-3
    missing = sorted(set(before) - set(after))
    print(f"compared {ok} mesh objects: {same} identical, "
          f"{ok - same} different, {len(missing)} missing {missing[:5]}")

    out_blend = os.path.join(OUT, f"{stem}_rebuilt.blend")
    bpy.ops.wm.save_as_mainfile(filepath=out_blend)
    print("saved", out_blend)
    return 0 if (same == ok and not missing) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
