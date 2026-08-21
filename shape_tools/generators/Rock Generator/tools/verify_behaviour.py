"""Behavioural verification: does the Python rebuild produce the same geometry?

Usage:
    python verify_behaviour.py [--truth reports/truth_all.json] [--write-truth]

Structural verification (verify_rebuild.py) proves the reconstructed node trees
*look* like the originals. That is necessary but not sufficient — a mis-set
socket or a wrongly-ordered input mesh yields an identical-looking tree with
different output. This script closes the loop: it builds the whole system from
Python in an empty file, evaluates it through the depsgraph, and compares vertex
counts, bounding boxes, attribute sets and an order-sensitive position checksum
against ground truth measured from the original .blend.

With --write-truth it measures the .blend instead and records the truth file.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "python_api")))

import bpy  # noqa: E402

BLEND = os.path.abspath(os.path.join(HERE, "..", "blender", "Rock_GN.blend"))
DEFAULT_TRUTH = os.path.abspath(os.path.join(HERE, "..", "reports",
                                             "truth_all.json"))

# Objects to compare, and whether their output is instances (needing realize).
TARGETS = {"Rock_GN": {"realize": False},
           "Plane": {"realize": True}}


def measure_blend():
    """Ground truth: evaluate the original .blend."""
    from rock_generator.api import evaluate
    bpy.ops.wm.open_mainfile(filepath=BLEND, load_ui=False)
    out = {}
    for name, opts in TARGETS.items():
        ob = bpy.data.objects.get(name)
        if ob is None:
            out[name] = {"error": "object missing"}
            continue
        out[name] = evaluate(ob, realize=opts["realize"])
    return out


def measure_rebuild():
    """Build the same system from Python only, then evaluate it."""
    from rock_generator import api
    bpy.ops.wm.read_homefile(use_empty=True)

    report = api.ensure_library()

    rock = api.create_rock()                      # defaults == the .blend
    problems = []
    ground = api.scatter_rocks(problems=problems)

    out = {"Rock_GN": api.evaluate(rock, realize=False),
           "Plane": api.evaluate(ground, realize=True)}
    return out, report, problems


def compare(truth, got):
    """Diff two measurement dicts, tolerating float noise in derived stats."""
    issues = []
    for name, want in truth.items():
        have = got.get(name)
        if have is None:
            issues.append(f"{name}: not built")
            continue
        for key in ("vertices", "edges", "polygons"):
            if want.get(key) != have.get(key):
                issues.append(
                    f"{name}.{key}: want {want.get(key)} got {have.get(key)}")
        for key in ("bbox_min", "bbox_max", "centroid"):
            a, b = want.get(key), have.get(key)
            if a is None or b is None:
                continue
            if any(abs(x - y) > 1e-4 for x, y in zip(a, b)):
                issues.append(f"{name}.{key}: want {a} got {b}")
        if want.get("pos_sha256") != have.get("pos_sha256"):
            if want.get("pos_sorted_sha256") == have.get("pos_sorted_sha256") \
                    and want.get("pos_sorted_sha256"):
                issues.append(
                    f"{name}: same vertex positions, different vertex ORDER "
                    f"(pos_sha256 {want.get('pos_sha256')} != "
                    f"{have.get('pos_sha256')})")
            else:
                issues.append(
                    f"{name}.pos_sha256: want {want.get('pos_sha256')} "
                    f"got {have.get('pos_sha256')}")
        wa, ha = set(want.get("attributes") or []), set(have.get("attributes") or [])
        if wa != ha:
            if wa - ha:
                issues.append(f"{name}: missing attributes {sorted(wa - ha)}")
            if ha - wa:
                issues.append(f"{name}: extra attributes {sorted(ha - wa)}")
        wm = [m for m in (want.get("materials") or []) if m]
        hm = [m for m in (have.get("materials") or []) if m]
        if wm != hm:
            issues.append(f"{name}.materials: want {wm} got {hm}")
    return issues


def main():
    argv = sys.argv[1:]
    truth_path = DEFAULT_TRUTH
    if "--truth" in argv:
        truth_path = argv[argv.index("--truth") + 1]

    if "--write-truth" in argv:
        truth = measure_blend()
        os.makedirs(os.path.dirname(truth_path), exist_ok=True)
        with open(truth_path, "w", encoding="utf-8") as fh:
            json.dump(truth, fh, indent=1)
        print(f"wrote {truth_path}")
        for name, st in truth.items():
            print(f"  {name}: {st.get('vertices')} verts  "
                  f"sha {st.get('pos_sha256')}")
        return 0

    truth = json.load(open(truth_path, encoding="utf-8"))
    got, report, problems = measure_rebuild()

    print("=" * 78)
    print("BUILD REPORT")
    print("=" * 78)
    print(report.summary())
    if problems:
        print("\nscatter parameter problems:")
        for p in problems:
            print(f"  {p}")

    print("\n" + "=" * 78)
    print("BEHAVIOURAL DIFF (.blend truth vs Python rebuild)")
    print("=" * 78)
    for name in truth:
        w, h = truth[name], got.get(name, {})
        print(f"\n  {name}")
        print(f"      verts    {w.get('vertices')!s:>10} | {h.get('vertices')!s:>10}")
        print(f"      polys    {w.get('polygons')!s:>10} | {h.get('polygons')!s:>10}")
        print(f"      sha256   {w.get('pos_sha256')!s:>10} | {h.get('pos_sha256')!s:>10}")
        print(f"      bbox_min {w.get('bbox_min')} | {h.get('bbox_min')}")
        print(f"      bbox_max {w.get('bbox_max')} | {h.get('bbox_max')}")

    issues = compare(truth, got)
    print("\n" + "-" * 78)
    if not issues:
        print("MATCH: rebuild is geometrically identical to the source .blend")
        return 0
    for i in issues:
        print(f"  {i}")
    print(f"\nTOTAL ISSUES: {len(issues)}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
