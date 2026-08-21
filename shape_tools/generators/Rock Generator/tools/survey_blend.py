"""High-level survey of a .blend file's datablocks.

Usage:
    python survey_blend.py <file.blend>

Prints a census of every datablock collection in bpy.data, then drills into
objects, modifiers, node groups and materials just far enough to reveal where
the "workflow" lives. Deliberately read-only.
"""

import sys
import bpy


def load(path):
    bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)


def census():
    print("=" * 78)
    print("DATABLOCK CENSUS")
    print("=" * 78)
    for attr in dir(bpy.data):
        if attr.startswith("_"):
            continue
        try:
            coll = getattr(bpy.data, attr)
        except Exception:
            continue
        if not hasattr(coll, "__len__") or isinstance(coll, (str, bytes)):
            continue
        try:
            n = len(coll)
        except Exception:
            continue
        if n:
            print(f"  {attr:24s} {n:5d}")


def objects():
    print()
    print("=" * 78)
    print("OBJECTS")
    print("=" * 78)
    for ob in bpy.data.objects:
        print(f"\n  [{ob.type}] {ob.name!r}")
        print(f"      loc={tuple(round(v, 4) for v in ob.location)} "
              f"rot={tuple(round(v, 4) for v in ob.rotation_euler)} "
              f"scale={tuple(round(v, 4) for v in ob.scale)}")
        if ob.data and hasattr(ob.data, "vertices"):
            me = ob.data
            print(f"      mesh {me.name!r}: verts={len(me.vertices)} "
                  f"edges={len(me.edges)} polys={len(me.polygons)}")
        if ob.material_slots:
            mats = [ms.material.name if ms.material else None
                    for ms in ob.material_slots]
            print(f"      materials={mats}")
        for md in ob.modifiers:
            print(f"      MOD [{md.type}] {md.name!r}")
            if md.type == "NODES":
                ng = getattr(md, "node_group", None)
                print(f"           node_group={ng.name if ng else None}")
        for c in ob.constraints:
            print(f"      CON [{c.type}] {c.name!r}")
        if ob.particle_systems:
            for ps in ob.particle_systems:
                print(f"      PSYS {ps.name!r} settings={ps.settings.name!r}")


def node_groups():
    print()
    print("=" * 78)
    print("NODE GROUPS")
    print("=" * 78)
    for ng in bpy.data.node_groups:
        users = ng.users
        print(f"\n  [{ng.bl_idname}] {ng.name!r}  nodes={len(ng.nodes)} "
              f"links={len(ng.links)} users={users}")
        # interface (Blender 4.x+ tree interface)
        if hasattr(ng, "interface"):
            for item in ng.interface.items_tree:
                if item.item_type == "SOCKET":
                    print(f"      IF {item.in_out:6s} [{item.socket_type}] "
                          f"{item.name!r}")
                else:
                    print(f"      IF PANEL {item.name!r}")
        types = {}
        for nd in ng.nodes:
            types[nd.bl_idname] = types.get(nd.bl_idname, 0) + 1
        print(f"      node types: {dict(sorted(types.items()))}")


def materials():
    print()
    print("=" * 78)
    print("MATERIALS")
    print("=" * 78)
    for mat in bpy.data.materials:
        nt = mat.node_tree
        print(f"\n  {mat.name!r} users={mat.users}")
        if nt:
            types = {}
            for nd in nt.nodes:
                types[nd.bl_idname] = types.get(nd.bl_idname, 0) + 1
            print(f"      nodes={len(nt.nodes)} links={len(nt.links)}")
            print(f"      node types: {dict(sorted(types.items()))}")


def scenes():
    print()
    print("=" * 78)
    print("SCENES / COLLECTIONS")
    print("=" * 78)
    for sc in bpy.data.scenes:
        print(f"\n  scene {sc.name!r} engine={sc.render.engine} "
              f"frames={sc.frame_start}..{sc.frame_end} fps={sc.render.fps}")
        print(f"      res={sc.render.resolution_x}x{sc.render.resolution_y} "
              f"@{sc.render.resolution_percentage}%")
        if sc.world:
            print(f"      world={sc.world.name!r}")

        def walk(coll, depth=2):
            pad = "  " * depth
            print(f"{pad}COLL {coll.name!r} objects="
                  f"{[o.name for o in coll.objects]}")
            for ch in coll.children:
                walk(ch, depth + 1)
        walk(sc.collection)


def misc():
    print()
    print("=" * 78)
    print("IMAGES / TEXTS / ACTIONS / LIBRARIES")
    print("=" * 78)
    for img in bpy.data.images:
        print(f"  IMG {img.name!r} src={img.source} size={tuple(img.size)} "
              f"packed={bool(img.packed_file)} path={img.filepath!r}")
    for txt in bpy.data.texts:
        print(f"  TXT {txt.name!r} lines={len(txt.lines)}")
    for act in bpy.data.actions:
        # Blender 4.4+ uses slotted actions; .fcurves was removed in 5.0.
        n = 0
        for layer in getattr(act, "layers", []):
            for strip in layer.strips:
                for cb in getattr(strip, "channelbags", []):
                    n += len(cb.fcurves)
        print(f"  ACT {act.name!r} fcurves={n} "
              f"slots={len(getattr(act, 'slots', []))}")
    for lib in bpy.data.libraries:
        print(f"  LIB {lib.name!r} path={lib.filepath!r}")


if __name__ == "__main__":
    path = sys.argv[1]
    load(path)
    print(f"FILE: {path}")
    print(f"blend version written by: {bpy.data.version}")
    print(f"running bpy: {bpy.app.version_string}")
    census()
    scenes()
    objects()
    node_groups()
    materials()
    misc()
