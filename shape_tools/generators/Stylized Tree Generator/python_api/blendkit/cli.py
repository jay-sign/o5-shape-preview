"""
blendkit.cli -- run the whole reverse-engineering loop from a shell.

    python -m blendkit extract  thing.blend -o thing.json
    python -m blendkit report   thing.json [--tree NAME]
    python -m blendkit codegen  thing.json -o build_thing.py [--tree NAME ...]
    python -m blendkit rebuild  thing.json [--save out.blend]
    python -m blendkit verify   thing.blend [--floors 1,2,3]

Works either under the ``bpy`` pip module (plain ``python -m blendkit ...``) or
inside Blender (``blender --background --python-expr "import blendkit.cli;
blendkit.cli.main(['extract', ...])"``).
"""

from __future__ import annotations

import argparse
import json
import os
import sys


def _bpy():
    import bpy
    return bpy


def _open(path: str):
    bpy = _bpy()
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(path))
    return bpy


def _names(value: str | None) -> list[str] | None:
    """'a,b,c' -> ['a', 'b', 'c']; None/'' -> None, meaning everything."""
    if not value:
        return None
    return [x.strip() for x in value.split(",") if x.strip()]


def _fmt_bbox(bbox) -> str:
    return "[" + ", ".join(f"{lo:.5f}..{hi:.5f}" for lo, hi in bbox) + "]"


# ------------------------------------------------------------------- unpack
#: Extensions Blender writes for each image file_format we might encounter.
_IMG_EXT = {
    "PNG": ".png", "JPEG": ".jpg", "JPEG2000": ".jp2", "TARGA": ".tga",
    "TARGA_RAW": ".tga", "BMP": ".bmp", "TIFF": ".tif", "OPEN_EXR": ".exr",
    "OPEN_EXR_MULTILAYER": ".exr", "HDR": ".hdr", "WEBP": ".webp",
    "CINEON": ".cin", "DPX": ".dpx", "IRIS": ".rgb",
}


def unpack_images(dest: str, *, quiet: bool = False) -> dict:
    """
    Write every packed image in the open file out to *dest*.

    Packed images carry their original bytes inside the .blend, so this recovers
    the actual source pixels rather than a re-encode -- which turns "the textures
    cannot be reproduced" into "run this once".  Nothing about the open file is
    saved; only new files under *dest* are written.

    Files are named after the **image datablock name**, not the recorded
    filepath.  Datablock names are unique, so nothing collides, and they are what
    node trees reference -- so a rebuild pointed at *dest* finds every texture by
    name.  (That means duplicates like ``foo.png.001`` keep their suffix; Blender
    detects image format from content, not extension, so they still load.)

    Returns a summary dict with counts, bytes written, and any failures.
    """
    bpy = _bpy()
    dest = os.path.abspath(dest)
    os.makedirs(dest, exist_ok=True)
    written, skipped, failed, total = [], [], [], 0

    for im in bpy.data.images:
        pf = getattr(im, "packed_file", None)
        if im.type != "IMAGE" or pf is None:
            skipped.append(im.name)
            continue
        name = im.name.replace("/", "_").replace("\\", "_")
        if not os.path.splitext(name)[1]:
            name += _IMG_EXT.get(im.file_format, ".png")
        path = os.path.join(dest, name)

        try:
            # Write PackedFile.data verbatim rather than Image.save().  save()
            # re-encodes from the in-memory float buffer, which is lossy for the
            # JPEGs and recompresses the PNGs; these are the original bytes.
            data = pf.data
            with open(path, "wb") as fh:
                fh.write(data)
            total += len(data)
            written.append((name, len(data)))
        except Exception as exc:                       # noqa: BLE001
            failed.append((im.name, str(exc)))

    if not quiet:
        print(f"unpacked {len(written)} images -> {dest}  "
              f"({total / 1024 / 1024:.1f} MB)")
        if skipped:
            print(f"  skipped {len(skipped)} (not packed): {skipped[:4]}")
        for name, err in failed[:8]:
            print(f"  FAILED {name}: {err}")
        if len(failed) > 8:
            print(f"  ... and {len(failed) - 8} more failures")
    return {"written": written, "skipped": skipped, "failed": failed,
            "bytes": total}


def cmd_unpack(args) -> int:
    _open(args.blend)
    res = unpack_images(args.out)
    return 0 if not res["failed"] else 1


# ------------------------------------------------------------------- extract
def cmd_extract(args) -> int:
    from . import ir as bkir

    _open(args.blend)
    data = bkir.extract_blend(
        objects=_names(args.objects),
        node_groups=_names(args.trees),
        materials=_names(args.materials),
        include_geometry=not args.no_geometry,
        include_images=not args.no_images,
    )
    out = args.out or os.path.splitext(args.blend)[0] + ".json"
    bkir.write_ir(data, out)
    kb = os.path.getsize(out) // 1024
    print(f"{out}  ({kb} KiB)")
    for key in ("node_groups", "materials", "objects", "collections", "images"):
        print(f"  {key:14s} {len(data.get(key) or {})}")
    if args.unpack_images:
        unpack_images(args.unpack_images)
    return 0


# -------------------------------------------------------------------- report
def cmd_report(args) -> int:
    from . import ir as bkir
    from . import report as bkreport

    data = bkir.read_ir(args.ir)
    if args.tree:
        for name in _names(args.tree) or []:
            spec = (data.get("node_groups") or {}).get(name) \
                or ((data.get("materials") or {}).get(name) or {}).get("node_tree")
            if spec is None:
                print(f"no node tree named {name!r}", file=sys.stderr)
                return 1
            print(bkreport.format_tree(spec, show_locations=args.locations))
    else:
        print(bkreport.format_ir_summary(data))
    return 0


# ------------------------------------------------------------------- codegen
def cmd_codegen(args) -> int:
    from . import codegen as bkcodegen
    from . import ir as bkir

    data = bkir.read_ir(args.ir)
    out = args.out or os.path.splitext(args.ir)[0] + "_build.py"
    bkcodegen.write(
        data, out,
        node_groups=_names(args.trees),
        materials=_names(args.materials),
        objects=_names(args.objects),
        collections=not args.no_collections,
    )
    print(f"{out}  ({os.path.getsize(out) // 1024} KiB)")
    return 0


# ------------------------------------------------------------------- rebuild
def cmd_rebuild(args) -> int:
    from . import ir as bkir
    from . import rebuild as bkrebuild

    bpy = _bpy()
    data = bkir.read_ir(args.ir)
    if not args.into_current:
        bpy.ops.wm.read_factory_settings(use_empty=True)
    rep = bkrebuild.rebuild_all(
        data,
        images=not args.no_images,
        image_search_dirs=_names(args.texture_dirs),
        link_source_collections=args.link_sources,
    )
    print(rep.summary())
    if args.warnings:
        for w in rep.warnings:
            print("  warn:", w)
    if args.save:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.save))
        print(f"saved {args.save}")
    return 0


# -------------------------------------------------------------------- verify
def cmd_verify(args) -> int:
    """
    Round-trip check: extract -> rebuild into an empty file -> compare geometry.

    This is the test that tells you whether an extraction is trustworthy, without
    needing to know anything about the workflow inside the file.
    """
    from . import ir as bkir
    from . import rebuild as bkrebuild

    bpy = _open(args.blend)
    data = bkir.extract_blend()

    def measure_all():
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        out = {}
        for obj in bpy.data.objects:
            if obj.type != "MESH":
                continue
            me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg), depsgraph=dg)
            pts = [obj.matrix_world @ v.co for v in me.vertices]
            out[obj.name] = {
                "verts": len(me.vertices),
                "edges": len(me.edges),
                "polys": len(me.polygons),
                "bbox": [[min((p[i] for p in pts), default=0.0),
                          max((p[i] for p in pts), default=0.0)]
                         for i in range(3)],
                "materials": [m.name if m else None for m in me.materials],
            }
            bpy.data.meshes.remove(me)
        return out

    before = measure_all()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rep = bkrebuild.rebuild_all(data, images=False)
    after = measure_all()

    missing = sorted(set(before) - set(after))
    extra = sorted(set(after) - set(before))
    diffs = []
    worst = 0.0
    for name in sorted(set(before) & set(after)):
        a, b = before[name], after[name]
        for key in ("verts", "edges", "polys", "materials"):
            if a[key] != b[key]:
                diffs.append(f"{name}.{key}: {a[key]} -> {b[key]}")
        # Coordinates are compared with a tolerance, not for equality: the IR
        # stores them rounded, so an exact replay still moves the last digit.
        delta = max((abs(x - y) for pa, pb in zip(a["bbox"], b["bbox"])
                     for x, y in zip(pa, pb)), default=0.0)
        worst = max(worst, delta)
        if delta > args.tolerance:
            diffs.append(f"{name}.bbox: off by {delta:.3g} "
                         f"{_fmt_bbox(a['bbox'])} -> {_fmt_bbox(b['bbox'])}")

    print(rep.summary())
    print(f"worst coord drift: {worst:.3g}  (tolerance {args.tolerance:g})")
    print(f"objects compared : {len(set(before) & set(after))}")
    print(f"missing after    : {len(missing)}  {missing[:8]}")
    print(f"unexpected extra : {len(extra)}  {extra[:8]}")
    print(f"differences      : {len(diffs)}")
    for d in diffs[:30]:
        print("   ", d)
    if len(diffs) > 30:
        print(f"    ... and {len(diffs) - 30} more")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump({"before": before, "after": after, "diffs": diffs}, fh, indent=1)
        print(f"wrote {args.out}")
    ok = not (missing or extra or diffs)
    print("ROUND TRIP OK" if ok else "ROUND TRIP MISMATCH")
    return 0 if ok else 2


# ---------------------------------------------------------------------- main
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="blendkit",
        description="Reverse-engineer a .blend into portable Python.")
    sub = p.add_subparsers(dest="command", required=True)

    e = sub.add_parser("extract", help=".blend -> JSON IR")
    e.add_argument("blend")
    e.add_argument("-o", "--out")
    e.add_argument("--trees", help="comma-separated node group names")
    e.add_argument("--materials", help="comma-separated material names")
    e.add_argument("--objects", help="comma-separated object names")
    e.add_argument("--no-geometry", action="store_true",
                   help="skip mesh vertex data (much smaller IR)")
    e.add_argument("--no-images", action="store_true")
    e.add_argument("--unpack-images", metavar="DIR",
                   help="also write packed image data out to DIR")
    e.set_defaults(func=cmd_extract)

    u = sub.add_parser("unpack", help="write packed images out to a folder")
    u.add_argument("blend")
    u.add_argument("-o", "--out", required=True, metavar="DIR")
    u.set_defaults(func=cmd_unpack)

    r = sub.add_parser("report", help="IR -> readable text")
    r.add_argument("ir")
    r.add_argument("--tree", help="dump these node trees in full")
    r.add_argument("--locations", action="store_true",
                   help="include node editor coordinates")
    r.set_defaults(func=cmd_report)

    c = sub.add_parser("codegen", help="IR -> standalone Python source")
    c.add_argument("ir")
    c.add_argument("-o", "--out")
    c.add_argument("--trees")
    c.add_argument("--materials")
    c.add_argument("--objects")
    c.add_argument("--no-collections", action="store_true")
    c.set_defaults(func=cmd_codegen)

    b = sub.add_parser("rebuild", help="IR -> live datablocks")
    b.add_argument("ir")
    b.add_argument("--save", help="write the result to a .blend")
    b.add_argument("--into-current", action="store_true",
                   help="do not wipe the current file first")
    b.add_argument("--no-images", action="store_true")
    b.add_argument("--texture-dirs", help="comma-separated folders to search")
    b.add_argument("--link-sources", action="store_true",
                   help="also link instance-source collections into the scene")
    b.add_argument("--warnings", action="store_true")
    b.set_defaults(func=cmd_rebuild)

    v = sub.add_parser("verify", help="extract -> rebuild -> compare geometry")
    v.add_argument("blend")
    v.add_argument("-o", "--out", help="write the full comparison as JSON")
    v.add_argument("--tolerance", type=float, default=1e-4,
                   help="allowed coordinate drift (default 1e-4); the IR rounds "
                        "vertex coordinates, so an exact replay is not bit-exact")
    v.set_defaults(func=cmd_verify)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
