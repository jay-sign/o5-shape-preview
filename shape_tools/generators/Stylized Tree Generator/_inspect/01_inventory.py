"""Top-level inventory of a .blend: what datablocks exist and how they relate."""
import sys, os
import bpy

BLEND = sys.argv[-1]
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(BLEND))

print("=" * 78)
print("FILE:", os.path.basename(BLEND))
print("blender that wrote it:", bpy.data.version)
print("=" * 78)

for coll in ("objects", "collections", "node_groups", "materials", "images",
             "meshes", "curves", "texts", "actions", "worlds", "scenes",
             "particles", "brushes", "linestyles", "shape_keys"):
    d = getattr(bpy.data, coll, None)
    if d is None:
        continue
    print(f"\n### {coll}  ({len(d)})")
    for item in d:
        extra = ""
        if coll == "objects":
            extra = f"  type={item.type}  mods=[{','.join(m.type for m in item.modifiers)}]"
            if item.parent:
                extra += f"  parent={item.parent.name}"
            extra += f"  users_collection=[{','.join(c.name for c in item.users_collection)}]"
        elif coll == "node_groups":
            extra = f"  bl_idname={item.bl_idname}  nodes={len(item.nodes)}  links={len(item.links)}"
        elif coll == "collections":
            extra = (f"  objects={len(item.objects)}  children="
                     f"[{','.join(c.name for c in item.children)}]")
        elif coll == "materials":
            extra = f"  use_nodes={item.use_nodes}  nodes={len(item.node_tree.nodes) if item.node_tree else 0}"
        elif coll == "images":
            extra = (f"  size={tuple(item.size)}  packed={item.packed_file is not None}"
                     f"  src={item.source}  file={item.filepath}")
        elif coll == "meshes":
            extra = f"  v={len(item.vertices)} e={len(item.edges)} p={len(item.polygons)}"
        asset = "  [ASSET]" if getattr(item, "asset_data", None) else ""
        print(f"  {item.name!r}{extra}{asset}")

# ---- who uses which node group (modifiers) ----
print("\n### GEOMETRY NODES MODIFIERS")
for obj in bpy.data.objects:
    for m in obj.modifiers:
        if m.type == "NODES":
            print(f"  {obj.name!r}.{m.name!r} -> node_group="
                  f"{m.node_group.name if m.node_group else None!r}")
            # modifier-level inputs (the user-facing parameters)
            try:
                keys = [k for k in m.keys() if not k.startswith("_")]
                for k in keys:
                    print(f"      {k} = {m[k]!r}")
            except Exception as e:
                print("      (no keys)", e)

# ---- assets, with catalogs ----
print("\n### ASSET-MARKED DATABLOCKS")
for coll in ("objects", "node_groups", "materials", "collections", "worlds"):
    for item in getattr(bpy.data, coll):
        ad = getattr(item, "asset_data", None)
        if ad:
            print(f"  [{coll}] {item.name!r} catalog={ad.catalog_simple_name!r} "
                  f"desc={ad.description!r} tags={[t.name for t in ad.tags]}")
