"""Per-tree parameter table for all 29 building node groups + facade mesh survey."""
import os, sys, json, math, collections

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "python_api"))

import bpy
from blendkit import ir as bkir

BLEND = sys.argv[-1]
OUT = os.path.join(HERE, "..", "python_api", "out")
bpy.ops.wm.open_mainfile(filepath=BLEND)

ir = bkir.read_ir(os.path.join(OUT, "ir_gn_only.json"))
trees = ir["node_groups"]
order = sorted(trees, key=lambda n: int(n[1:]))


def node_by_name(tree, name):
    for n in tree["nodes"]:
        if n["name"] == name:
            return n
    return None


def sock_val(node, idx):
    for s in node["inputs"]:
        if s["index"] == idx:
            return s["default_value"]
    return None


def incoming(tree):
    m = {}
    for l in tree["links"]:
        m.setdefault(l["to_node"], []).append(l)
    return m


print("=" * 100)
print("STRUCTURAL SIGNATURE PER TREE")
print("=" * 100)
sig_counter = collections.Counter()
for name in order:
    t = trees[name]
    hist = collections.Counter(n["bl_idname"] for n in t["nodes"])
    sig = tuple(sorted((k.replace("GeometryNode", "GN").replace("FunctionNode", "FN"), v)
                       for k, v in hist.items()))
    sig_counter[sig] += 1
    print(f"{name:<5} nodes={len(t['nodes']):<3} links={len(t['links']):<3} " +
          " ".join(f"{k}={v}" for k, v in sig))

print()
print("distinct signatures:", len(sig_counter))
for sig, c in sig_counter.most_common():
    print(f"  x{c}: " + " ".join(f"{k}={v}" for k, v in sig))

print()
print("=" * 100)
print("PARAMETERS PER TREE")
print("=" * 100)
table = {}
for name in order:
    t = trees[name]
    inc = incoming(t)
    entry = {}

    cube = node_by_name(t, "Cube")
    entry["cube_size"] = sock_val(cube, 0) if cube else None
    entry["cube_verts"] = [sock_val(cube, i) for i in (1, 2, 3)] if cube else None

    setmat = node_by_name(t, "Set Material")
    entry["slab_material"] = (sock_val(setmat, 2) or {}).get("name") if setmat else None

    sna = node_by_name(t, "Store Named Attribute")
    entry["uv_attr"] = sock_val(sna, 2) if sna else None
    entry["uv_domain"] = sna["properties"].get("domain") if sna else None

    # every mesh line in the tree
    entry["mesh_lines"] = {}
    for n in t["nodes"]:
        if n["bl_idname"] == "GeometryNodeMeshLine":
            entry["mesh_lines"][n["name"]] = {
                "count": sock_val(n, 0), "offset": sock_val(n, 3),
                "start": sock_val(n, 2), "mode": n["properties"].get("mode"),
                "count_mode": n["properties"].get("count_mode"),
                "resolution": sock_val(n, 1),
            }

    # collection info nodes -> which fc collections
    entry["collections"] = {}
    for n in t["nodes"]:
        if n["bl_idname"] == "GeometryNodeCollectionInfo":
            c = sock_val(n, 0)
            entry["collections"][n["name"]] = {
                "collection": (c or {}).get("name"),
                "space": n["properties"].get("transform_space"),
                "separate": sock_val(n, 1), "reset": sock_val(n, 2),
            }

    # each Instance on Points branch: what points, what instance, rotation source,
    # and the Transform that follows it
    branches = []
    for n in t["nodes"]:
        if n["bl_idname"] != "GeometryNodeInstanceOnPoints":
            continue
        links = {l["to_index"]: l for l in inc.get(n["name"], [])}
        points_src = links.get(0, {}).get("from_node")
        inst_src = links.get(2, {}).get("from_node")
        rot_src = links.get(5, {}).get("from_node")
        # follow to the Transform node downstream
        down = [l for l in t["links"] if l["from_node"] == n["name"]]
        xf = None
        for l in down:
            nd = node_by_name(t, l["to_node"])
            if nd and nd["bl_idname"] == "GeometryNodeTransform":
                xf = nd
                break
        align = node_by_name(t, rot_src) if rot_src else None
        branches.append({
            "iop": n["name"],
            "points": points_src,
            "instance_from": inst_src,
            "rotation_from": rot_src,
            "iop_scale": sock_val(n, 6),
            "iop_rotation": sock_val(n, 5),
            "align_axis": align["properties"].get("axis") if align and
                          align["bl_idname"] == "FunctionNodeAlignEulerToVector" else None,
            "align_vector": sock_val(align, 2) if align and
                            align["bl_idname"] == "FunctionNodeAlignEulerToVector" else None,
            "align_pivot": align["properties"].get("pivot_axis") if align and
                           align["bl_idname"] == "FunctionNodeAlignEulerToVector" else None,
            "xf_name": xf["name"] if xf else None,
            "xf_translation": sock_val(xf, 2) if xf else None,
            "xf_rotation": sock_val(xf, 3) if xf else None,
            "xf_scale": sock_val(xf, 4) if xf else None,
        })
    entry["branches"] = branches
    table[name] = entry

with open(os.path.join(OUT, "tree_params.json"), "w", encoding="utf-8") as fh:
    json.dump(table, fh, indent=1)

for name in order:
    e = table[name]
    print(f"\n--- {name} ---  slab_mat={e['slab_material']}  cube_size={e['cube_size']}")
    for ml, v in e["mesh_lines"].items():
        print(f"    meshline {ml!r}: count={v['count']} offset={v['offset']} "
              f"start={v['start']} mode={v['mode']}/{v['count_mode']}")
    for cn, v in e["collections"].items():
        print(f"    collinfo {cn!r}: {v['collection']} space={v['space']}")
    for b in e["branches"]:
        rot = b["xf_rotation"] or [0, 0, 0]
        deg = [round(math.degrees(r), 2) for r in rot]
        print(f"    {b['iop']:<24} pts={b['points']!r:<14} inst={b['instance_from']!r:<22} "
              f"align={b['align_axis']}/{b['align_vector']} "
              f"T={b['xf_translation']} Rdeg={deg} S={b['xf_scale']}")

# facade meshes
print()
print("=" * 100)
print("FACADE OBJECTS f1..f28")
print("=" * 100)
for o in sorted(bpy.data.objects, key=lambda o: (len(o.name), o.name)):
    if not o.name.startswith("f") or o.type != "MESH":
        continue
    m = o.data
    coords = [v.co for v in m.vertices]
    if coords:
        bb = [[min(c[i] for c in coords), max(c[i] for c in coords)] for i in range(3)]
        bbs = "  ".join(f"{'xyz'[i]}[{bb[i][0]:+.3f},{bb[i][1]:+.3f}]" for i in range(3))
    else:
        bbs = "(empty)"
    print(f"  {o.name:<5} verts={len(m.vertices):<6} polys={len(m.polygons):<6} "
          f"uv={[l.name for l in m.uv_layers]} mats={[mm.name if mm else None for mm in m.materials]}")
    print(f"        loc={tuple(round(v,3) for v in o.location)} "
          f"rot={tuple(round(math.degrees(v),2) for v in o.rotation_euler)} "
          f"scale={tuple(round(v,3) for v in o.scale)}")
    print(f"        bbox(local) {bbs}")

# building objects: modifier overrides + transforms
print()
print("=" * 100)
print("BUILDING OBJECTS")
print("=" * 100)
for o in sorted(bpy.data.objects, key=lambda o: o.name):
    if not o.name.startswith("Building"):
        continue
    mod = o.modifiers[0]
    keys = {k: (mod[k] if not hasattr(mod[k], "name") else mod[k].name)
            for k in mod.keys() if not k.startswith("_")}
    print(f"  {o.name:<14} ng={mod.node_group.name:<5} basemesh_verts={len(o.data.vertices)} "
          f"slots={[s.material.name if s.material else None for s in o.material_slots]} "
          f"overrides={keys}")
    print(f"        loc={tuple(round(v,3) for v in o.location)} "
          f"scale={tuple(round(v,3) for v in o.scale)}")
