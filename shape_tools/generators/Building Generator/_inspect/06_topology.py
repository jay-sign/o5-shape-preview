"""Derive the exact connected topology per tree -> compact preset spec."""
import os, sys, json, math, collections

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "python_api"))

from blendkit import ir as bkir

OUT = os.path.join(HERE, "..", "python_api", "out")
ir = bkir.read_ir(os.path.join(OUT, "ir_gn_only.json"))
trees = ir["node_groups"]
order = sorted(trees, key=lambda n: int(n[1:]))


def build_index(t):
    nodes = {n["name"]: n for n in t["nodes"]}
    inc = collections.defaultdict(list)
    out = collections.defaultdict(list)
    for l in t["links"]:
        inc[l["to_node"]].append(l)
        out[l["from_node"]].append(l)
    return nodes, inc, out


def sock(node, idx):
    for s in node["inputs"]:
        if s["index"] == idx:
            return s["default_value"]
    return None


specs = {}
print("=" * 108)
print(f"{'tree':<5} {'walls':<6} {'orphan':<7} {'slab_ml':<12} {'wall_ml':<10} "
      f"{'coll':<6} {'slab_mat':<9} cube_size")
print("=" * 108)

for name in order:
    t = trees[name]
    nodes, inc, out = build_index(t)

    join = next(n for n in t["nodes"] if n["bl_idname"] == "GeometryNodeJoinGeometry")
    gout = next(n for n in t["nodes"] if n["bl_idname"] == "NodeGroupOutput")
    # nodes feeding Join Geometry
    join_srcs = [l["from_node"] for l in inc[join["name"]]]

    cube = nodes.get("Cube")
    setmat = next((n for n in t["nodes"]
                   if n["bl_idname"] == "GeometryNodeSetMaterial"), None)

    walls, orphans = [], []
    slab = None
    for n in t["nodes"]:
        if n["bl_idname"] != "GeometryNodeInstanceOnPoints":
            continue
        links = {l["to_index"]: l for l in inc[n["name"]]}
        points_node = links.get(0, {}).get("from_node")
        inst_node = links.get(2, {}).get("from_node")
        rot_node = links.get(5, {}).get("from_node")
        inst = nodes.get(inst_node) if inst_node else None

        # downstream Transform (may be absent -> IoP feeds Join directly)
        downstream_xf = None
        for l in out[n["name"]]:
            nd = nodes.get(l["to_node"])
            if nd and nd["bl_idname"] == "GeometryNodeTransform":
                downstream_xf = nd
                break

        # is this branch actually joined?
        terminal = downstream_xf["name"] if downstream_xf else n["name"]
        connected = terminal in join_srcs

        if inst and inst["bl_idname"] == "GeometryNodeCollectionInfo":
            coll = (sock(inst, 0) or {}).get("name")
            align = nodes.get(rot_node) if rot_node else None
            rec = {
                "collection": coll,
                "points": points_node,
                "align_axis": align["properties"].get("axis") if align else None,
                "align_pivot": align["properties"].get("pivot_axis") if align else None,
                "align_vector": sock(align, 2) if align else None,
                "align_factor": sock(align, 1) if align else None,
                "align_rotation": sock(align, 0) if align else None,
                "translation": sock(downstream_xf, 2) if downstream_xf else [0, 0, 0],
                "rotation": sock(downstream_xf, 3) if downstream_xf else [0, 0, 0],
                "scale": sock(downstream_xf, 4) if downstream_xf else [1, 1, 1],
                "iop": n["name"], "xf": downstream_xf["name"] if downstream_xf else None,
                "connected": connected,
            }
            (walls if connected else orphans).append(rec)
        else:
            # slab branch: instance comes from Transform <- Set Material
            pre_xf = inst if inst and inst["bl_idname"] == "GeometryNodeTransform" else None
            slab = {
                "points": points_node,
                "pre_translation": sock(pre_xf, 2) if pre_xf else [0, 0, 0],
                "pre_rotation": sock(pre_xf, 3) if pre_xf else [0, 0, 0],
                "pre_scale": sock(pre_xf, 4) if pre_xf else [1, 1, 1],
                "post_translation": sock(downstream_xf, 2) if downstream_xf else None,
                "connected": connected, "iop": n["name"],
            }

    mesh_lines = {}
    for n in t["nodes"]:
        if n["bl_idname"] == "GeometryNodeMeshLine":
            mesh_lines[n["name"]] = {
                "count": sock(n, 0), "start": sock(n, 2), "offset": sock(n, 3),
                "mode": n["properties"].get("mode"),
                "count_mode": n["properties"].get("count_mode"),
            }

    sna = next((n for n in t["nodes"]
                if n["bl_idname"] == "GeometryNodeStoreNamedAttribute"), None)

    spec = {
        "name": name,
        "cube_size": sock(cube, 0) if cube else None,
        "cube_verts": [sock(cube, i) for i in (1, 2, 3)] if cube else None,
        "slab_material": (sock(setmat, 2) or {}).get("name") if setmat else None,
        "uv_attribute": sock(sna, 2) if sna else None,
        "uv_domain": sna["properties"].get("domain") if sna else None,
        "uv_data_type": sna["properties"].get("data_type") if sna else None,
        "mesh_lines": mesh_lines,
        "walls": walls,
        "orphan_walls": orphans,
        "slab": slab,
    }
    specs[name] = spec

    colls = sorted({w["collection"] for w in walls})
    wall_mls = sorted({w["points"] for w in walls})
    print(f"{name:<5} {len(walls):<6} {len(orphans):<7} "
          f"{str(slab['points'] if slab else None):<12} {','.join(wall_mls):<10} "
          f"{','.join(colls):<6} {str(spec['slab_material']):<9} "
          f"{[round(v,3) for v in spec['cube_size']]}")

with open(os.path.join(OUT, "presets_raw.json"), "w", encoding="utf-8") as fh:
    json.dump(specs, fh, indent=1)
print("\nwrote presets_raw.json")

# --- verify against ground truth --------------------------------------------------
truth = bkir.read_ir(os.path.join(OUT, "ground_truth.json"))
FACADE_STATS = {"f1": (10, 6)}          # verts, polys ; others are quads
print()
print("=" * 108)
print("PREDICTED vs ACTUAL vertex/poly counts")
print("=" * 108)
bad = 0
for bname, rec in sorted(truth.items(), key=lambda kv: int(kv[0].split()[-1])):
    ng = rec["node_group"]
    spec = specs[ng]
    for floors_s, got in rec["floors"].items():
        floors = int(floors_s)
        slab_pts = spec["slab"]["points"]
        slab_ml = spec["mesh_lines"][slab_pts]
        slab_n = floors if slab_pts == "Mesh Line" else slab_ml["count"]
        v = p = 0
        for w in spec["walls"]:
            fv, fp = FACADE_STATS.get(
                w["collection"].replace("fc", "f"), (4, 1))
            wall_n = floors if w["points"] == "Mesh Line" else \
                spec["mesh_lines"][w["points"]]["count"]
            v += fv * wall_n
            p += fp * wall_n
        v += 8 * slab_n
        p += 6 * slab_n
        ok = (v == got["verts"] and p == got["polys"])
        if not ok:
            bad += 1
            print(f"  MISMATCH {bname:<13} {ng:<5} floors={floors}: "
                  f"predicted {v}v/{p}p  actual {got['verts']}v/{got['polys']}p")
print(f"\n{'ALL MATCH' if bad == 0 else str(bad) + ' MISMATCHES'} "
      f"({sum(len(r['floors']) for r in truth.values())} cases checked)")
