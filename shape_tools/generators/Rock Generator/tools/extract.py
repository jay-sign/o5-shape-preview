"""Extract any .blend's node-based workflow into a standalone Python package.

This is the reusable process, with the rock generator as its first customer.
Nothing here knows anything about rocks.

    python tools/extract.py <file.blend> <out_dir> [options]

Four stages, each independently runnable:

  1. dump      dump_nodetree.py  .blend  -> ir.json
                 Read-only reflection over bpy.data. Every node's RNA
                 properties are captured generically rather than from a
                 per-node-type whitelist, which is why it survives node types
                 the author never saw.
  2. images    export_images.py  .blend  -> <out_dir>/images/, _images.py
                 Pixel data, taken from the .blend's packed blocks so the
                 original absolute texture paths stop mattering.
  3. codegen   codegen.py        ir.json -> <out_dir>/*.py
                 Emits one module per tree holding a plain ``SPEC`` dict, plus
                 an __init__ exposing TREES / MATERIALS / SCENES / IMAGES. Pure
                 data: imports no bpy, references no .blend.
  4. verify    verify_rebuild.py <out_dir>
                 Rebuilds the specs into an empty file and diffs node sets,
                 every link by socket index, socket defaults, colour ramps and
                 curve mappings. Non-zero exit means drift.

Each stage is a separate subprocess so a crash in one cannot corrupt another's
Blender state, and so you can rerun just the stage you are debugging.

Options:
    --name NAME       package name for the output dir (default: dir basename)
    --trees A,B       only these node groups
    --materials X,Y   only these materials
    --meshes A,B      also bake these objects' mesh data (sculpts, vertex
                      groups, UVs) into the package — needed whenever authored
                      geometry feeds the workflow and cannot be regenerated
    --skip-verify     stop after codegen
    --keep-ir         leave ir.json next to the package for inspection

What this does and does not carry is documented in LIMITS.md; the short version
is that node graphs, socket values, embedded curves/ramps, scene render state
and (with --meshes) mesh data round-trip, while external file references,
physics caches and anything computed by a solver do not.
"""

import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def run(label, script, args):
    """Run one pipeline stage in its own interpreter. Returns its exit code."""
    cmd = [sys.executable, os.path.join(HERE, script)] + args
    print(f"\n{'=' * 78}\n{label}\n{'=' * 78}")
    print("  $ " + " ".join(
        (a if " " not in a else f'"{a}"') for a in cmd[1:]))
    proc = subprocess.run(cmd)
    if proc.returncode != 0:
        print(f"  -> {label} exited {proc.returncode}")
    return proc.returncode


def main():
    ap = argparse.ArgumentParser(
        prog="extract.py",
        description="Reverse-engineer a .blend's node workflow into Python.")
    ap.add_argument("blend", help="source .blend (never modified)")
    ap.add_argument("out_dir", help="package directory to create")
    ap.add_argument("--name", default=None,
                    help="package name (default: out_dir basename)")
    ap.add_argument("--trees", default=None, help="comma-separated node groups")
    ap.add_argument("--materials", default=None,
                    help="comma-separated materials")
    ap.add_argument("--meshes", default=None,
                    help="comma-separated objects whose mesh data to bake in")
    ap.add_argument("--skip-verify", action="store_true")
    ap.add_argument("--skip-images", action="store_true",
                    help="do not export textures (rarely what you want)")
    ap.add_argument("--keep-ir", action="store_true")
    args = ap.parse_args()

    blend = os.path.abspath(args.blend)
    if not os.path.isfile(blend):
        sys.exit(f"no such .blend: {blend}")
    out_dir = os.path.abspath(args.out_dir)
    os.makedirs(out_dir, exist_ok=True)
    ir = os.path.join(out_dir if args.keep_ir else os.path.dirname(out_dir),
                      (args.name or os.path.basename(out_dir)) + "_ir.json")

    if run("1/4  DUMP", "dump_nodetree.py", [blend, ir]):
        sys.exit(1)

    # Images before codegen so the generated __init__ picks up _images.py.
    # Always run: a texture node whose image datablock is missing resolves to
    # None and silently renders flat, which is the single easiest way for an
    # otherwise-correct rebuild to look wrong.
    if not args.skip_images:
        if run("2/4  IMAGES", "export_images.py", [blend, out_dir]):
            sys.exit(1)

    cg = [ir, out_dir]
    if args.trees:
        cg += ["--trees", args.trees]
    if args.materials:
        cg += ["--materials", args.materials]
    if run("3/4  CODEGEN", "codegen.py", cg):
        sys.exit(1)

    if args.meshes:
        # Mesh data is opt-in because it is usually the bulk of the output and
        # is only needed when authored geometry feeds the workflow.
        mesh_dir = os.path.join(out_dir, "meshes")
        if run("3b   MESH DATA", "export_mesh.py",
               [blend, mesh_dir] + [n for n in args.meshes.split(",") if n]):
            sys.exit(1)

    code = 0
    if args.skip_verify:
        print("\nskipping verification (--skip-verify)")
    else:
        code = run("4/4  VERIFY", "verify_rebuild.py", [out_dir, "--all"])

    if not args.keep_ir and os.path.exists(ir):
        os.remove(ir)

    print(f"\n{'=' * 78}")
    print(f"package: {out_dir}")
    print("  import it with that directory's parent on sys.path;")
    print("  TREES / MATERIALS / SCENES are on the package.")
    print("VERIFIED: structurally identical to source"
          if code == 0 and not args.skip_verify else
          "NOT VERIFIED" if not args.skip_verify else "verification skipped")
    return code


if __name__ == "__main__":
    sys.exit(main())
