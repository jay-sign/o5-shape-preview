"""Dump the interface (parameters) of the geometry node groups, with panels."""
import sys, os
import bpy

BLEND = sys.argv[-1]
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(BLEND))

TREES = ["Stylized Tree Generator GN", "Stylized Tree Block GN", "Scatter STG",
         "Add Wind Leaves", "Wind", "Object Rotation to Normals"]


def walk(items, depth=0):
    for it in items:
        pad = "  " * depth
        if it.item_type == "PANEL":
            print(f"{pad}--- PANEL {it.name!r} "
                  f"default_closed={getattr(it, 'default_closed', None)}")
            walk(it.interface_items, depth + 1)
            continue
        # SOCKET
        st = it.socket_type
        bits = [f"{pad}{it.identifier:12s} {it.in_out:6s} {st:22s} {it.name!r}"]
        for attr in ("default_value", "min_value", "max_value", "subtype",
                     "description", "hide_value", "force_non_field",
                     "default_input", "structure_type"):
            if hasattr(it, attr):
                v = getattr(it, attr)
                try:
                    if hasattr(v, "__len__") and not isinstance(v, str):
                        v = tuple(round(float(x), 6) for x in v)
                    elif isinstance(v, float):
                        v = round(v, 6)
                except Exception:
                    pass
                if v not in ("", None, False):
                    bits.append(f"{attr}={v!r}")
        print("  ".join(bits))


for name in TREES:
    ng = bpy.data.node_groups.get(name)
    if not ng:
        print(f"!! no node group {name!r}")
        continue
    print("=" * 78)
    print(f"{name}   nodes={len(ng.nodes)} links={len(ng.links)}")
    print("=" * 78)
    walk(ng.interface.items_tree)

# Which enum values exist for menu sockets? Read from the modifier RNA instead.
print("\n\n### MENU SOCKET ENUM ITEMS (from Menu Switch nodes)")
for name in TREES:
    ng = bpy.data.node_groups.get(name)
    if not ng:
        continue
    for n in ng.nodes:
        if n.bl_idname == "GeometryNodeMenuSwitch":
            items = [i.name for i in n.enum_definition.enum_items]
            print(f"  [{name}] {n.name!r} label={n.label!r} items={items}")
