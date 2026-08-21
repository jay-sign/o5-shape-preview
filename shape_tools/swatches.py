"""Render every named surface onto a sphere so you can look at them.

    cd "experiments/Shape Exp -speedrun"
    ../../.venv/Scripts/python.exe -m shape_tools.swatches
    ../../.venv/Scripts/python.exe -m shape_tools.swatches --glb-safe

Materials are the one part of this library that cannot be gated by assertion: a
shader with the right node count and no exceptions can still be flat grey. So
the check is a contact sheet plus a per-surface report of what the graph
actually contains, and the failure mode it catches is 'built fine, looks wrong'.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import registry
from .runner import clean_log, run_bpy

OUT_DIR = registry.EXP_ROOT / "out" / "swatches"

_SCRIPT = r"""
import math
import bpy
from shape_tools import materials, scene

out_dir = {out_dir!r}
glb_safe = {glb_safe!r}
names = {names!r} or list(materials.SURFACES)

scene.reset()

# One shared UV-sphere mesh, so what differs between swatches is only the shader.
# Sphere rather than a plane: it shows roughness falloff and any transmission.
# Sharing the mesh means the materials must be OBJECT-linked - a DATA-linked
# assignment writes to the mesh, and all 22 spheres would show the last one.
base = bpy.data.meshes.new("Swatch")
import bmesh
bm = bmesh.new()
bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=1.0)
bm.to_mesh(base)
bm.free()

columns = 6
spacing = 2.6
report = []
spheres = []

for index, key in enumerate(names):
    row, col = divmod(index, columns)
    obj = bpy.data.objects.new(key, base)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = (col * spacing, -row * spacing, 1.0)
    spheres.append(obj)

    mat = materials.material(key, glb_safe=glb_safe)
    materials.apply_material(obj, mat, link="OBJECT")

    tree = mat.node_tree
    kinds = sorted({{n.bl_idname.replace("ShaderNode", "") for n in tree.nodes}})
    images = [n.image.name for n in tree.nodes
              if n.bl_idname == "ShaderNodeTexImage" and n.image]
    bsdf = next((n for n in tree.nodes
                 if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
    # Compare by name, not identity: bpy hands out a fresh Python wrapper on
    # every RNA access, so `l.to_node is bsdf` is always False.
    linked = sorted(l.to_socket.name for l in tree.links
                    if bsdf is not None and l.to_node.name == bsdf.name)
    report.append({{
        "surface": key,
        "material": mat.name,
        "row": row,
        "column": col,
        "nodes": len(tree.nodes),
        "node_types": kinds,
        "images": images,
        "driven_sockets": linked,
        "base_color": [round(c, 4) for c in bsdf.inputs["Base Color"].default_value] if bsdf else None,
        "roughness": bsdf.inputs["Roughness"].default_value if bsdf else None,
        "metallic": bsdf.inputs["Metallic"].default_value if bsdf else None,
        "assigned": obj.material_slots[0].material.name if obj.material_slots else None,
    }})

# A mid-grey backdrop sized to the grid, not to the world: a 60 m plane makes the
# framing solve for the plane and renders the spheres 20 px wide.
rows = math.ceil(len(names) / columns)
width = (columns - 1) * spacing + 4.0
depth = (rows - 1) * spacing + 4.0
backdrop = bpy.data.meshes.new("Backdrop")
bmb = bmesh.new()
bmesh.ops.create_grid(bmb, x_segments=1, y_segments=1, size=1.0)
bmb.to_mesh(backdrop)
bmb.free()
plane = bpy.data.objects.new("Backdrop", backdrop)
bpy.context.scene.collection.objects.link(plane)
plane.location = ((columns - 1) * spacing / 2, -(rows - 1) * spacing / 2, -0.02)
plane.scale = (width / 2.0, depth / 2.0, 1.0)
materials.apply_material(plane, materials.material("concrete", glb_safe=True))

previews = scene.preview(
    spheres + [plane], out_dir,
    prefix="swatches" + ("_glb" if glb_safe else ""),
    views=("perspective", "topdown"),
    shading="material", resolution=1280, samples=32,
    isolate=True, ground_plane=False,
)

emit({{"report": report, "previews": previews,
      "materials": len(bpy.data.materials), "images": len(bpy.data.images)}})
"""


def run(*, out_dir: Path, glb_safe: bool, names: list[str] | None,
        timeout: float = 900.0) -> dict:
    """Build every surface in one Blender process and render the contact sheet."""
    source = _SCRIPT.format(out_dir=str(out_dir), glb_safe=glb_safe, names=names)
    return run_bpy(
        source, kinds=("building", "terrain", "cloud", "rock"),
        artifact_dir=out_dir, timeout=timeout,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(OUT_DIR))
    parser.add_argument("--only", help="comma-separated surface names")
    parser.add_argument(
        "--glb-safe", action="store_true",
        help="build with glb_safe=True (no procedural variation), i.e. what an "
             "exported .glb would actually show",
    )
    parser.add_argument("--timeout", type=float, default=900.0)
    args = parser.parse_args(argv)

    # Deliberately not importing .materials here: it needs bpy, and this half of
    # the module has to stay importable from the agent process. The child script
    # falls back to the full table when names is None.
    names = ([n.strip() for n in args.only.split(",") if n.strip()]
             if args.only else None)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"shape_tools swatches -> {out_dir}")
    print(f"surfaces: {len(names) if names else 'all'}   glb_safe: {args.glb_safe}\n")

    result = run(out_dir=out_dir, glb_safe=args.glb_safe, names=names,
                 timeout=args.timeout)
    if not result["ok"]:
        print(f"FAILED: {result['error']}")
        print(clean_log(result["stderr"] or result["stdout"], limit=3000))
        return 1

    data = result["data"] or {}
    rows = data.get("report", [])
    print(f"{'surface':16s} {'grid':>5s} {'nodes':>5s}  {'rough':>5s} {'metal':>5s}  "
          f"{'base colour':<22s} {'images':<26s} driven sockets")
    for row in rows:
        images = ",".join(Path(i).stem[:11] for i in row["images"]) or "-"
        colour = ("(" + ", ".join(f"{c:.2f}" for c in row["base_color"][:3]) + ")"
                  if row["base_color"] else "-")
        print(
            f"{row['surface']:16s} r{row['row']}c{row['column']:<3d} "
            f"{row['nodes']:5d}  {row['roughness']:5.2f} {row['metallic']:5.2f}  "
            f"{colour:<22s} {images:<26.26s} {','.join(row['driven_sockets']) or '-'}"
        )

    unassigned = [r["surface"] for r in rows if r["assigned"] != r["material"]]
    if unassigned:
        print(f"\nslot 0 does not hold the built material: {', '.join(unassigned)}")

    expected = len(names) if names else len(rows)
    print(f"\n{len(rows)}/{expected} surfaces built   "
          f"{data.get('materials')} materials, {data.get('images')} images")
    for path in data.get("previews", []):
        print(f"preview: {path}")

    report = out_dir / "swatches.json"
    report.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"report: {report}")
    return 0 if rows and len(rows) == expected and not unassigned else 1


if __name__ == "__main__":
    sys.exit(main())
