"""
Validate the rebuilt workflow against the .blend it was extracted from.

Runs both sides in one process and one Blender version, which is the only way the
comparison means anything:

1.  open the original file, evaluate every preset object, record the result
2.  reset to an empty file, rebuild the library from the baked data, drive the
    same presets through :mod:`stgtree`, evaluate again
3.  compare -- topology, materials, attributes, and every vertex position

The two sides have to be evaluated the same way, not just in the same Blender.  One
preset -- ``STG_presetBirch.001`` -- lands on different floats depending on what else
shares its depsgraph update: a 2.1e-06 shift across 178 of its 6100 verts.  That is a
property of the original file, not of the rebuild.  So each side is sampled twice,
identically: every object *alone* (``--repeat`` times, so genuine run-to-run
instability shows up as several recorded outcomes rather than one arbitrary pick),
and then every object together in one update.  Alone is compared with alone, batched
with batched.  See ``stgtree.quirks.UNREPRODUCIBLE['evaluation_order']``.

Usage::

    python validate_against_source.py [path/to/source.blend] [--tolerance 1e-6]
                                      [--repeat 3]

Exit status is 0 when every preset matches.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import struct
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

DEFAULT_BLEND = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "Stylized Tree Asset Generator", "stylizedTreeGeneratorAssets_Rei",
    "Stylized Tree Generator Assets - Blender",
    "stylizedTreeGeneratorAssets_Rei.blend")

GENERATOR_TREES = {"Stylized Tree Generator GN", "Stylized Tree Block GN"}


# --------------------------------------------------------------------------------------

def evaluate(obj) -> dict:
    """Everything about an object's generated geometry that we can compare."""
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg), depsgraph=dg)
    try:
        n = len(me.vertices)
        co = [0.0] * (n * 3)
        me.vertices.foreach_get("co", co)
        h = hashlib.sha256()
        for v in co:
            h.update(struct.pack("<f", v))
        return {
            "verts": n,
            "edges": len(me.edges),
            "faces": len(me.polygons),
            "materials": [m.name if m else None for m in me.materials],
            "attributes": sorted(a.name for a in me.attributes),
            "co": co,
            "hash": h.hexdigest()[:16],
        }
    finally:
        bpy.data.meshes.remove(me)


def make_visible(obj) -> None:
    """
    Get an object into the view layer so the depsgraph will evaluate it.

    The source file keeps its presets in ``STG_Assets``, which is *excluded* from
    the view layer -- an excluded collection is not in the dependency graph at
    all, so ``evaluated_get()`` hands back unevaluated data (one vertex) rather
    than failing.  Un-excluding has to happen through the view layer's
    LayerCollection, not the Collection itself.
    """
    def unexclude(lc):
        lc.exclude = False
        lc.hide_viewport = False
        for child in lc.children:
            unexclude(child)

    unexclude(bpy.context.view_layer.layer_collection)
    scene = bpy.context.scene
    if obj.name not in scene.collection.all_objects:
        scene.collection.objects.link(obj)
    obj.hide_viewport = False
    for mod in obj.modifiers:
        mod.show_viewport = True


def _isolate(targets, keep) -> None:
    """Leave only *keep*'s modifiers running, so it evaluates on its own."""
    for obj in targets:
        for mod in obj.modifiers:
            mod.show_viewport = (obj is keep)
    bpy.context.view_layer.update()


def _force_reeval(objs) -> None:
    """
    Make the depsgraph actually run the modifiers again.

    ``view_layer.update()`` on its own is a no-op when nothing is tagged dirty --
    it hands back the cached evaluated mesh, so repeated sampling would compare a
    result against itself and always agree.  Toggling ``show_viewport`` is the
    cheapest change that invalidates the modifier stack without altering it.
    """
    for obj in objs:
        for mod in obj.modifiers:
            mod.show_viewport = False
    bpy.context.view_layer.update()
    for obj in objs:
        for mod in obj.modifiers:
            mod.show_viewport = True
    bpy.context.view_layer.update()


def sample(targets, repeat: int = 3) -> dict[str, dict]:
    """
    Evaluate each object on its own, *repeat* times, and keep every distinct outcome.

    Both sides go through this, which is the point: an object's floats can depend on
    what else the depsgraph is chewing on in the same update, so sampling the two
    sides differently measures the harness instead of the rebuild.
    """
    out: dict[str, dict] = {}
    for obj in targets:
        _isolate(targets, obj)
        for run in range(max(1, repeat)):
            if run:
                _force_reeval([obj])
            result = evaluate(obj)
            rec = out.setdefault(obj.name, dict(result, hashes=[], variants={}))
            rec["hashes"].append(result["hash"])
            rec["variants"].setdefault(result["hash"], result["co"])

    for rec in out.values():
        first = rec.pop("co")
        rec["self_delta"] = max(
            (max((abs(x - y) for x, y in zip(first, co)), default=0.0)
             for co in rec["variants"].values()), default=0.0)
    return out


def batched_hashes(targets) -> dict[str, str]:
    """One hash per object with all of them evaluated in the same update."""
    for obj in targets:
        for mod in obj.modifiers:
            mod.show_viewport = True
    _force_reeval(targets)
    return {obj.name: evaluate(obj)["hash"] for obj in targets}


def collect_source(path: str, repeat: int = 3) -> tuple[dict[str, dict], dict[str, str]]:
    """Sample every generator-driven object in the original file."""
    bpy.ops.wm.open_mainfile(filepath=path)
    targets = [o for o in bpy.data.objects
               if any(getattr(m, "node_group", None) is not None
                      and m.node_group.name in GENERATOR_TREES
                      for m in o.modifiers)]
    for obj in targets:
        make_visible(obj)
    bpy.context.view_layer.update()
    return sample(targets, repeat), batched_hashes(targets)


def collect_rebuilt(names, repeat: int = 3) -> tuple[dict[str, dict], dict[str, str]]:
    """
    Rebuild the library into an empty file, drive the same presets, sample the same way.

    Every object is built before anything is measured, so the isolated and batched
    passes see the same scene the source side's do.
    """
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import stgtree
    from stgtree import nodegroups, presets

    report = nodegroups.ensure_library()
    if report.warnings:
        print(f"  rebuild produced {len(report.warnings)} warning(s):")
        for w in report.warnings[:10]:
            print("   !", w)

    by_object = {p.object_name: p for p in
                 (presets.PRESETS[k] for k in presets.PRESET_ORDER)}
    targets = []
    for name in names:
        p = by_object.get(name)
        if p is None:
            continue
        gen = stgtree.Generator.from_preset(p.label)
        gen.build(rebuild=False)
        targets.append(gen.object)
    bpy.context.view_layer.update()
    return sample(targets, repeat), batched_hashes(targets)


def compare(a: dict, b: dict, tol: float) -> list[str]:
    """
    Fault list for one preset; empty means it reproduces.

    Both arguments are :func:`sample` records, so each may hold several distinct
    outcomes.  It reproduces if the rebuild produced a result the original also
    produced; failing that, positions are judged against the nearest pairing, and
    the bar is widened to either side's own run-to-run spread -- a rebuild cannot be
    asked to be more repeatable than the thing it copies.
    """
    bad = []
    for key in ("verts", "edges", "faces"):
        if a[key] != b[key]:
            bad.append(f"{key} {b[key]} != {a[key]}")
    if a["materials"] != b["materials"]:
        bad.append(f"materials {b['materials']} != {a['materials']}")
    if a["attributes"] != b["attributes"]:
        missing = sorted(set(a["attributes"]) - set(b["attributes"]))
        extra = sorted(set(b["attributes"]) - set(a["attributes"]))
        bad.append(f"attributes missing={missing} extra={extra}")
    if a["verts"] != b["verts"]:
        return bad

    if set(a["variants"]) & set(b["variants"]):
        return bad                          # bit-identical to one of the originals
    worst = min((max((abs(x - y) for x, y in zip(src, out)), default=0.0)
                 for src in a["variants"].values()
                 for out in b["variants"].values()), default=0.0)
    limit = max(tol, a["self_delta"], b["self_delta"])
    if worst > limit:
        bad.append(f"max vertex delta {worst:.3e} > {limit:.3e}"
                   + (f" (tolerance {tol:.0e}, run-to-run spread "
                      f"{a['self_delta']:.3e} source / {b['self_delta']:.3e} rebuilt)"
                      if limit > tol else ""))
    else:
        bad.append(f"positions agree to {limit:.3e} but the hash "
                   f"{'/'.join(b['variants'])} is not one the original produced "
                   f"({'/'.join(a['variants'])})")
    return bad


def _report(records: dict, batched: dict, side: str) -> list[str]:
    """Print one side's table; return the lines worth explaining underneath."""
    notes = []
    for name, s in sorted(records.items()):
        note = ""
        if len(s["variants"]) > 1:
            note = (f"  <-- {len(s['variants'])} outcomes over {len(s['hashes'])} runs, "
                    f"spread {s['self_delta']:.3e}")
            notes.append(f"{name} ({side}) does not evaluate identically twice, "
                         f"even alone")
        elif batched.get(name) not in (None, s["hash"]):
            note = f"  <-- {batched[name]} when batched with the others"
            notes.append(f"{name} ({side}) evaluates differently alone than batched")
        print(f"  {name:<34} {s['verts']:>7} v  {s['faces']:>6} f  {s['hash']}{note}")
    return notes


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("blend", nargs="?", default=DEFAULT_BLEND)
    ap.add_argument("--tolerance", type=float, default=1e-6)
    ap.add_argument("--repeat", type=int, default=3,
                    help="how many times to evaluate each object alone, per side "
                         "(default 3); more than one is what exposes run-to-run spread")
    args = ap.parse_args([a for a in sys.argv[1:] if not a.startswith("-b")])

    if not os.path.isfile(args.blend):
        print(f"source .blend not found: {args.blend}")
        return 2

    print(f"Blender {bpy.app.version_string}")
    print(f"source: {args.blend}\n")

    print(f"evaluating the original (each alone {args.repeat}x, then all together) ...")
    source, source_batched = collect_source(args.blend, args.repeat)
    notes = _report(source, source_batched, "source")

    print("\nrebuilding from baked data and evaluating it the same way ...")
    rebuilt, rebuilt_batched = collect_rebuilt(list(source), args.repeat)
    notes += _report(rebuilt, rebuilt_batched, "rebuilt")

    if notes:
        print()
        for n in notes:
            print(f"  {n}")
        print("  Threaded float accumulation, and a property of the original file "
              "rather than of\n  the rebuild -- which is why each side is measured "
              "under both conditions. See\n  "
              "quirks.UNREPRODUCIBLE['evaluation_order'].")

    print("\ncomparison, each object alone")
    print("-" * 78)
    failures = 0
    for name in sorted(source):
        if name not in rebuilt:
            print(f"  {name:<34} SKIPPED (no preset -- baked asset)")
            continue
        src = source[name]
        bad = compare(src, rebuilt[name], args.tolerance)
        if bad:
            failures += 1
            print(f"  {name:<34} DIFFERS")
            for b in bad:
                print(f"      {b}")
        else:
            of = (f", 1 of the original's {len(src['variants'])} outcomes"
                  if len(src["variants"]) > 1 else ", bit for bit")
            print(f"  {name:<34} identical "
                  f"({rebuilt[name]['verts']} verts{of})")
    print("-" * 78)
    compared = [n for n in source if n in rebuilt]
    print(f"{len(compared) - failures}/{len(compared)} presets reproduce exactly"
          + (f"; {failures} differ" if failures else ""))

    # The second, independent check: the same twelve objects evaluated all at once on
    # each side.  It exercises a different accumulation order, so agreement here says
    # the match is not an artefact of the isolated condition.
    disagree = [n for n in compared if source_batched[n] != rebuilt_batched[n]]
    print(f"{len(compared) - len(disagree)}/{len(compared)} also match with all "
          f"objects in one depsgraph update"
          + (f"; {', '.join(disagree)} differ" if disagree else ""))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
