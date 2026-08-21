"""Build one of everything and prove it.

    cd "experiments/Shape Exp -speedrun"
    ../../.venv/Scripts/python.exe -m shape_tools.selftest
    ../../.venv/Scripts/python.exe -m shape_tools.selftest --only rock,terrain
    ../../.venv/Scripts/python.exe -m shape_tools.selftest --all      # includes city

Each kind gets its own Blender subprocess, so one crash costs one kind instead
of the run, and the process-global ``bpy`` state cannot leak between them.

Per kind the gate is: the adapter returns an Object, :func:`scene.measure`
reports geometry *after* the auto-realize pass, and three previews land on disk.
The measurement gate is the one that matters - ``building``, ``city`` and
``cloud`` all report zero vertices under a naive ``to_mesh()`` because their
graphs emit instances, and that is exactly the trap this catches.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import registry
from .runner import clean_log, run_bpy

OUT_DIR = registry.EXP_ROOT / "out" / "selftest"

#: Everything except city, which appends from a 565 MB .blend and takes ~20 s.
DEFAULT_KINDS = ("rock", "terrain", "building", "tree_stylized", "cloud", "tree_albero")

#: Build arguments chosen to be quick while still exercising the real path.
CASES: dict[str, dict] = {
    "rock": {"seed": 3, "size": 1.6},
    "terrain": {"seed": 11, "vertices_x": 128, "vertices_y": 128, "size_x": 40.0,
                "size_y": 40.0, "mountain_height": 1.5},
    "building": {"preset": "Building 5", "floors": 4},
    "tree_stylized": {"preset": "Birch"},
    "cloud": {"radius": 8.0, "subdivisions": 2},
    "tree_albero": {"preset": "Tree_01", "height": 12.0},
    "city": {"blocks": (2, 2), "block_size": 60.0},
}

#: Kinds that legitimately have no vertices, so a zero count is not a failure.
NO_MESH_OK = {"cloud"}

_SCRIPT = """
import json, time
import bpy
from shape_tools import scene, generators

kind = {kind!r}
kwargs = json.loads({kwargs!r})
out_dir = {out_dir!r}

scene.reset()
started = time.time()
obj = generators.make(kind, **kwargs)
build_seconds = time.time() - started

info = scene.measure(obj)
previews = scene.preview(
    [obj], out_dir, prefix=kind, shading={shading!r},
    resolution=512, samples=16, isolate=True, ground_plane=True,
)

emit({{
    "kind": kind,
    "object": obj.name,
    "type": obj.type,
    "tagged": obj.get("shape_kind"),
    "build_seconds": round(build_seconds, 2),
    "vertices": info.get("vertices", 0),
    "polygons": info.get("polygons", 0),
    "materials": info.get("materials", []),
    "bbox_min": info.get("bbox_min"),
    "bbox_max": info.get("bbox_max"),
    "measure_error": info.get("error"),
    "previews": previews,
}})
"""


def run_kind(
    kind: str,
    *,
    out_dir: Path,
    timeout: float | None = None,
    shading: str = "solid",
) -> dict:
    """Build, measure and preview one kind in its own Blender process."""
    spec = registry.spec(kind)
    kwargs = CASES.get(kind, {})
    source = _SCRIPT.format(
        kind=kind, kwargs=json.dumps(kwargs), out_dir=str(out_dir), shading=shading
    )
    budget = timeout if timeout is not None else max(300.0, spec.approx_seconds * 12 + 180)

    started = time.time()
    result = run_bpy(source, kinds=(kind, "rock"), artifact_dir=out_dir, timeout=budget)
    elapsed = time.time() - started

    data = result.get("data") or {}
    failures = []
    if not result["ok"]:
        failures.append(result["error"] or "subprocess failed")
    elif not data:
        failures.append("no result emitted")
    else:
        if not data.get("object"):
            failures.append("adapter returned no object")
        if data.get("tagged") != kind:
            failures.append(f"missing shape_kind tag (got {data.get('tagged')!r})")
        if not data.get("vertices") and kind not in NO_MESH_OK:
            failures.append(
                f"0 vertices after realize - measure said {data.get('measure_error')!r}"
            )
        missing = [v for v in ("perspective", "topdown", "ground")
                   if not (out_dir / f"{kind}_{v}.png").exists()]
        if missing:
            failures.append(f"previews missing: {', '.join(missing)}")

    return {
        "kind": kind,
        "ok": not failures,
        "seconds": round(elapsed, 1),
        "failures": failures,
        "data": data,
        "log": clean_log(result["stderr"] or result["stdout"], limit=1200) if failures else "",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", help="comma-separated kinds to run")
    parser.add_argument("--all", action="store_true",
                        help="include city (565 MB append, ~20 s)")
    parser.add_argument("--out", default=str(OUT_DIR), help="preview output directory")
    parser.add_argument("--timeout", type=float, default=None, help="per-kind seconds")
    parser.add_argument(
        "--material", action="store_true",
        help="render EEVEE material previews instead of Workbench solid "
             "(prettier, but ~13 s per kind for procedural shaders)",
    )
    args = parser.parse_args(argv)
    shading = "material" if args.material else "solid"

    if args.only:
        kinds = tuple(k.strip() for k in args.only.split(",") if k.strip())
        for kind in kinds:
            registry.spec(kind)  # fail fast on a typo
    else:
        kinds = registry.KINDS if args.all else DEFAULT_KINDS

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"shape_tools selftest -> {out_dir}")
    print(f"python: {registry.VENV_PYTHON}")
    print(f"kinds : {', '.join(kinds)}   shading: {shading}\n")

    results = []
    for kind in kinds:
        print(f"  {kind:15s} ", end="", flush=True)
        result = run_kind(kind, out_dir=out_dir, timeout=args.timeout, shading=shading)
        results.append(result)
        data = result["data"]
        if result["ok"]:
            print(
                f"ok   {result['seconds']:6.1f}s  "
                f"{data.get('vertices', 0):>9,} verts  "
                f"{len(data.get('previews', []))}/3 previews"
            )
        else:
            print(f"FAIL {result['seconds']:6.1f}s")
            for failure in result["failures"]:
                print(f"      - {failure}")
            if result["log"]:
                print("      log: " + result["log"].replace("\n", "\n           "))

    passed = sum(1 for r in results if r["ok"])
    print(f"\n{passed}/{len(results)} passed")

    report = out_dir / "selftest.json"
    report.write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
    print(f"report: {report}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
