"""
Bake the runtime data files for the ``stgtree`` package.

Takes the full IR produced by ``blendkit extract`` and writes:

    stgtree/data/stg_ir.json.gz   node groups + materials + images + base meshes
    stgtree/data/presets.json     recovered presets and the parameter schema

Everything the generator needs at runtime lives in those two files, so the
original .blend is never opened again.
"""
from __future__ import annotations

import gzip
import json
import os
import re
import sys
from collections import OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "stgtree", "data")

# Node groups the generator actually needs.  'Scatter STG' and
# 'Object Rotation to Normals' are standalone user-facing assets; keep them, they
# are small and part of the shipped workflow.
KEEP_MESHES = {"Icosphere.001", "Icosphere.004"}

SECTION_TYPES = {"NodeSocketString"}


def slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")
    return re.sub(r"_+", "_", s)


def build_schema(ir: dict, tree_name: str) -> "OrderedDict[str, dict]":
    """Interface -> ordered {identifier: field}, sections from header strings."""
    ng = ir["node_groups"][tree_name]
    out: "OrderedDict[str, dict]" = OrderedDict()
    section = "global"
    for it in ng.get("interface", []):
        if it.get("item_type") == "PANEL" or it.get("in_out") != "INPUT":
            continue
        stype, name = it.get("socket_type"), it.get("name") or ""
        if stype in SECTION_TYPES and not name:
            section = slug(it.get("default_value"))
            continue
        if stype == "NodeSocketGeometry":
            continue
        out[it["identifier"]] = {
            "identifier": it["identifier"],
            "section": section,
            "name": name,
            "key": f"{section}.{slug(name)}" if section != "global" else slug(name),
            "socket_type": stype,
            "default": it.get("default_value"),
            "min": it.get("min_value"),
            "max": it.get("max_value"),
            "subtype": it.get("subtype"),
            "description": it.get("description") or "",
        }
    return out


def main(ir_path: str) -> int:
    with open(ir_path, encoding="utf-8") as fh:
        ir = json.load(fh)

    os.makedirs(DATA, exist_ok=True)

    # ---------- graph IR ----------
    base_meshes = {}
    for o in ir["objects"].values():
        m = o.get("mesh")
        if m and m.get("name") in KEEP_MESHES:
            base_meshes[m["name"]] = m

    graph = {
        "format": ir.get("format"),
        "source_version": ir.get("source_version"),
        "source_file": os.path.basename(ir.get("filepath", "")),
        "node_groups": ir["node_groups"],
        "materials": ir["materials"],
        "images": {k: v for k, v in ir["images"].items() if k != "Render Result"},
        "base_meshes": base_meshes,
    }
    gz = os.path.join(DATA, "stg_ir.json.gz")
    payload = json.dumps(graph, separators=(",", ":")).encode("utf-8")
    with gzip.open(gz, "wb", compresslevel=9) as fh:
        fh.write(payload)
    print(f"{gz}  {os.path.getsize(gz)/1024:.0f} KiB "
          f"(from {len(payload)/1024:.0f} KiB json)")
    print(f"   node_groups={len(graph['node_groups'])} "
          f"materials={len(graph['materials'])} images={len(graph['images'])} "
          f"base_meshes={sorted(base_meshes)}")

    # ---------- presets + schema ----------
    trees = ["Stylized Tree Generator GN", "Stylized Tree Block GN",
             "Scatter STG", "Add Wind Leaves"]
    schema = {t: build_schema(ir, t) for t in trees if t in ir["node_groups"]}

    presets = OrderedDict()
    for oname in sorted(ir["objects"]):
        o = ir["objects"][oname]
        stack = []
        for mod in o.get("modifiers", []):
            if mod.get("type") != "NODES":
                continue
            tree = (mod.get("properties", {}).get("node_group") or {}).get("name")
            entry = {"modifier": mod.get("name"), "tree": tree, "params": {}}
            fields = schema.get(tree)
            if fields:
                ov = mod.get("node_group_overrides") or {}
                for ident, f in fields.items():
                    if ident in ov:
                        v = ov[ident]
                        if isinstance(v, dict) and "__id__" in v:
                            v = {"__id__": v["__id__"], "name": v.get("name")}
                        entry["params"][f["key"]] = v
            stack.append(entry)
        if not stack:
            continue
        mesh = o.get("mesh") or {}
        presets[oname] = {
            "object": oname,
            "base_mesh": mesh.get("name"),
            "base_mesh_kind": ("single_vertex" if mesh.get("vertex_count") == 1
                               else "baked" if mesh.get("name") in KEEP_MESHES
                               else "other"),
            "location": o.get("location"),
            "rotation_euler": o.get("rotation_euler"),
            "scale": o.get("scale"),
            "modifiers": stack,
        }

    out = {
        "schema": {t: list(f.values()) for t, f in schema.items()},
        "presets": presets,
    }
    pj = os.path.join(DATA, "presets.json")
    with open(pj, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print(f"{pj}  {os.path.getsize(pj)/1024:.0f} KiB  "
          f"presets={len(presets)} schemas={ {t: len(f) for t, f in schema.items()} }")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "out/stg.json"))
