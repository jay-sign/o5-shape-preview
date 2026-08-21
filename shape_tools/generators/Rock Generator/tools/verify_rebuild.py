"""Structural verification: rebuild specs into an empty file and diff vs spec.

Usage:
    python verify_rebuild.py <spec_pkg_dir> [--tree NAME] [--all]

Compares, per tree: node set, node types, every link (by node+socket index),
socket default values, color ramps and curve mappings. Reports exactly what
drifted, which is the only way to trust a 140-node reconstruction.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "python_api")))

import bpy  # noqa: E402
from blendnodes.images import build_images  # noqa: E402
from blendnodes.runtime import (build_tree, build_material, BuildReport,  # noqa: E402
                                resolve_socket, apply_scene)


def link_set(tree):
    out = set()
    for lk in tree.links:
        fi = list(lk.from_node.outputs).index(lk.from_socket)
        ti = list(lk.to_node.inputs).index(lk.to_socket)
        out.add((lk.from_node.name, fi, lk.to_node.name, ti))
    return out


def spec_link_set(spec, tree):
    """Spec links, with indices remapped through identifier resolution.

    A node whose socket layout is derived from outside the tree (Render Layers
    grows sockets per enabled render pass) lands its sockets at different
    indices than the source file had. The runtime resolves those by identifier,
    so the expectation has to be resolved the same way or every such link reads
    as both missing and extra.
    """
    quiet = BuildReport()
    out = set()
    for l in spec["links"]:
        fi, ti = l["from_index"], l["to_index"]
        fn, tn = tree.nodes.get(l["from_node"]), tree.nodes.get(l["to_node"])
        if fn is not None:
            s = resolve_socket(list(fn.outputs), fi, l.get("from_socket"),
                               "", quiet, l.get("from_socket_name"))
            if s is not None:
                fi = list(fn.outputs).index(s)
        if tn is not None:
            s = resolve_socket(list(tn.inputs), ti, l.get("to_socket"), "",
                               quiet, l.get("to_socket_name"))
            if s is not None:
                ti = list(tn.inputs).index(s)
        out.add((l["from_node"], fi, l["to_node"], ti))
    return out


def approx(a, b, tol=1e-5):
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(approx(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, float) or isinstance(b, float):
        try:
            return abs(float(a) - float(b)) <= tol
        except (TypeError, ValueError):
            return a == b
    return a == b


def compare_tree(spec, tree):
    issues = []

    spec_nodes = {n["name"]: n for n in spec["nodes"]}
    live_nodes = {n.name: n for n in tree.nodes}

    missing = set(spec_nodes) - set(live_nodes)
    extra = set(live_nodes) - set(spec_nodes)
    for m in sorted(missing):
        issues.append(f"MISSING NODE {m!r} ({spec_nodes[m]['bl_idname']})")
    for e in sorted(extra):
        issues.append(f"EXTRA NODE {e!r} ({live_nodes[e].bl_idname})")

    for nm in sorted(set(spec_nodes) & set(live_nodes)):
        sn, ln = spec_nodes[nm], live_nodes[nm]
        if sn["bl_idname"] != ln.bl_idname:
            issues.append(f"TYPE {nm!r}: {sn['bl_idname']} != {ln.bl_idname}")
            continue
        # props
        for k, v in (sn.get("props") or {}).items():
            if isinstance(v, dict):      # datablock ref
                got = getattr(ln, k, None)
                got_name = getattr(got, "name", None)
                if got_name != v.get("name"):
                    issues.append(
                        f"PROP {nm!r}.{k}: want ref {v.get('name')!r} got {got_name!r}")
                continue
            if not hasattr(ln, k):
                issues.append(f"PROP {nm!r}.{k}: attribute absent")
                continue
            got = getattr(ln, k)
            if hasattr(got, "__len__") and not isinstance(got, str):
                got = list(got)
            if not approx(v, got):
                issues.append(f"PROP {nm!r}.{k}: want {v!r} got {got!r}")
        # node group ref
        if sn.get("node_group"):
            got = getattr(ln, "node_tree", None)
            if getattr(got, "name", None) != sn["node_group"]:
                issues.append(
                    f"GROUP {nm!r}: want {sn['node_group']!r} "
                    f"got {getattr(got, 'name', None)!r}")
        # socket defaults
        for which, sock_specs, socks in (("in", sn.get("inputs", []), list(ln.inputs)),
                                         ("out", sn.get("outputs", []), list(ln.outputs))):
            quiet = BuildReport()
            for ss in sock_specs:
                if "default_value" not in ss:
                    continue
                idx = ss["index"]
                sock = resolve_socket(socks, idx, ss.get("identifier"),
                                      "", quiet, ss.get("name"))
                if sock is None:
                    issues.append(
                        f"SOCKET {nm!r}.{which}[{idx}] {ss['name']!r}: "
                        f"absent (node has {len(socks)})")
                    continue
                if not hasattr(sock, "default_value"):
                    continue
                want = ss["default_value"]
                got = sock.default_value
                if hasattr(got, "__len__") and not isinstance(got, str):
                    got = list(got)
                if isinstance(want, dict):
                    if getattr(sock.default_value, "name", None) != want.get("name"):
                        issues.append(
                            f"SOCKET {nm!r}.{which}[{idx}] {ss['name']!r}: "
                            f"want ref {want.get('name')!r}")
                    continue
                if not approx(want, got):
                    issues.append(
                        f"SOCKET {nm!r}.{which}[{idx}] {ss['name']!r}: "
                        f"want {want!r} got {got!r}")
        # color ramp
        if sn.get("color_ramp") and getattr(ln, "color_ramp", None):
            want = sn["color_ramp"]["elements"]
            got = ln.color_ramp.elements
            if len(want) != len(got):
                issues.append(f"RAMP {nm!r}: {len(want)} stops != {len(got)}")
            else:
                for i, (w, g) in enumerate(zip(want, got)):
                    if not approx(w["position"], g.position):
                        issues.append(
                            f"RAMP {nm!r}[{i}] pos {w['position']} != {g.position}")
                    if not approx(w["color"], list(g.color)):
                        issues.append(
                            f"RAMP {nm!r}[{i}] color {w['color']} != {list(g.color)}")
        # curve mapping
        if sn.get("curve_mapping") and getattr(ln, "mapping", None) is not None:
            for ci, cs in enumerate(sn["curve_mapping"]["curves"]):
                if ci >= len(ln.mapping.curves):
                    issues.append(f"CURVE {nm!r}: curve {ci} absent")
                    continue
                lc = ln.mapping.curves[ci]
                if len(cs["points"]) != len(lc.points):
                    issues.append(
                        f"CURVE {nm!r}[{ci}]: {len(cs['points'])} pts "
                        f"!= {len(lc.points)}")
                    continue
                for pi, (w, g) in enumerate(zip(cs["points"], lc.points)):
                    if not approx(w["location"], list(g.location)):
                        issues.append(
                            f"CURVE {nm!r}[{ci}][{pi}]: {w['location']} "
                            f"!= {list(g.location)}")
                    if w["handle_type"] != g.handle_type:
                        issues.append(
                            f"CURVE {nm!r}[{ci}][{pi}] handle: "
                            f"{w['handle_type']} != {g.handle_type}")

    want_links, got_links = spec_link_set(spec, tree), link_set(tree)
    for lk in sorted(want_links - got_links):
        issues.append(f"MISSING LINK {lk[0]!r}[{lk[1]}] -> {lk[2]!r}[{lk[3]}]")
    for lk in sorted(got_links - want_links):
        issues.append(f"EXTRA LINK {lk[0]!r}[{lk[1]}] -> {lk[2]!r}[{lk[3]}]")

    return issues


def main():
    # The spec package is imported by its own name, with its containing
    # directory on sys.path. Importing it as "<parent>.<pkg>" instead would
    # require the parent to be a package too, which a plain output directory
    # from codegen.py is not.
    spec_dir = os.path.abspath(os.path.normpath(sys.argv[1]))
    sys.path.insert(0, os.path.dirname(spec_dir))
    pkg = os.path.basename(spec_dir)
    mod = __import__(pkg, fromlist=["TREES", "MATERIALS", "SCENES"])

    # Accept either the codegen output package itself (TREES defined on it) or
    # a hand-written wrapper package that keeps the generated specs in a
    # ``trees`` submodule, which is how rock_generator is laid out.
    if not hasattr(mod, "TREES"):
        sub = getattr(mod, "trees", None)
        if sub is None:
            sub = __import__(f"{pkg}.trees",
                             fromlist=["TREES", "MATERIALS", "SCENES"])
        if not hasattr(sub, "TREES"):
            raise SystemExit(
                f"{sys.argv[1]}: no TREES registry found, neither on {pkg!r} "
                f"nor on {pkg}.trees - is this a codegen output directory?")
        mod = sub

    TREES, MATERIALS = mod.TREES, mod.MATERIALS
    SCENES = getattr(mod, "SCENES", [])
    IMAGES = getattr(mod, "IMAGES", [])
    spec_root = os.path.dirname(os.path.abspath(mod.__file__))

    only = None
    if "--tree" in sys.argv:
        only = sys.argv[sys.argv.index("--tree") + 1]

    bpy.ops.wm.read_homefile(use_empty=True)
    report = BuildReport()

    # Images before anything that could reference them: a texture node whose
    # image datablock does not exist yet resolves to None and stays that way.
    if IMAGES:
        build_images(IMAGES, os.path.join(spec_root, "images"), report=report)

    # Scene render state next: Render Layers sockets depend on the engine and
    # the view layer's enabled passes.
    for sspec in SCENES:
        apply_scene(sspec, report=report)

    # Materials first: geometry-tree interfaces may default to a Material.
    built_mats = {}
    for name, spec in MATERIALS.items():
        mat, _ = build_material(spec, registry=TREES, report=report)
        built_mats[name] = mat
    built_trees = {}
    for name, spec in TREES.items():
        if only and name != only:
            continue
        tree, _ = build_tree(spec, registry=TREES, report=report)
        built_trees[name] = tree

    print("=" * 78)
    print("BUILD REPORT")
    print("=" * 78)
    print(report.summary())

    total = 0
    print("\n" + "=" * 78)
    print("STRUCTURAL DIFF (spec vs rebuilt)")
    print("=" * 78)
    for name, spec in TREES.items():
        tree = bpy.data.node_groups.get(name)
        if tree is None:
            print(f"\n  {name!r}: NOT BUILT")
            continue
        issues = compare_tree(spec, tree)
        total += len(issues)
        status = "OK" if not issues else f"{len(issues)} ISSUES"
        print(f"\n  {name!r} [{len(spec['nodes'])} nodes]: {status}")
        for i in issues[:40]:
            print(f"      {i}")
        if len(issues) > 40:
            print(f"      ... and {len(issues) - 40} more")

    for name, spec in MATERIALS.items():
        mat = built_mats.get(name)
        if mat is None or not spec.get("node_tree"):
            continue
        issues = compare_tree(spec["node_tree"], mat.node_tree)
        total += len(issues)
        status = "OK" if not issues else f"{len(issues)} ISSUES"
        print(f"\n  MATERIAL {name!r} "
              f"[{len(spec['node_tree']['nodes'])} nodes]: {status}")
        for i in issues[:40]:
            print(f"      {i}")
        if len(issues) > 40:
            print(f"      ... and {len(issues) - 40} more")

    print(f"\nTOTAL ISSUES: {total}")
    return 0 if total == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
