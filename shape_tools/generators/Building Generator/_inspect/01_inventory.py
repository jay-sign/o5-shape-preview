"""Top-level inventory of the Buildings Generator .blend."""
import bpy, os, sys, collections

BLEND = sys.argv[-1]
bpy.ops.wm.open_mainfile(filepath=BLEND)

D = bpy.data
print("=" * 70)
print("BLEND:", BLEND)
print("version made by:", D.version)
print("=" * 70)

counts = {}
for attr in ("objects", "meshes", "collections", "materials", "images", "node_groups",
             "curves", "texts", "worlds", "scenes", "actions", "particles", "brushes"):
    try:
        counts[attr] = len(getattr(D, attr))
    except AttributeError:
        pass
print("DATABLOCK COUNTS:")
for k, v in sorted(counts.items(), key=lambda x: -x[1]):
    print(f"  {k:<14} {v}")

print()
print("SCENES:", [s.name for s in D.scenes])
print("COLLECTIONS:", [c.name for c in D.collections][:60])

print()
print("=" * 70)
print("OBJECTS (%d)" % len(D.objects))
print("=" * 70)
by_type = collections.Counter(o.type for o in D.objects)
print("by type:", dict(by_type))
print()
for o in sorted(D.objects, key=lambda o: o.name):
    mods = [(m.type, m.name, getattr(getattr(m, "node_group", None), "name", "")) for m in o.modifiers]
    users = o.users
    print(f"  {o.name!r:<34} type={o.type:<10} users={users} mods={mods}")

print()
print("=" * 70)
print("NODE GROUPS (%d)" % len(D.node_groups))
print("=" * 70)
for ng in sorted(D.node_groups, key=lambda n: n.name):
    print(f"  {ng.name!r:<40} bl_idname={ng.bl_idname:<28} nodes={len(ng.nodes):<4} links={len(ng.links):<4} users={ng.users}")

print()
print("=" * 70)
print("MATERIALS (%d)" % len(D.materials))
print("=" * 70)
for m in sorted(D.materials, key=lambda m: m.name):
    n = len(m.node_tree.nodes) if m.use_nodes and m.node_tree else 0
    print(f"  {m.name!r:<40} nodes={n:<4} users={m.users}")

print()
print("=" * 70)
print("IMAGES (%d)" % len(D.images))
print("=" * 70)
for im in sorted(D.images, key=lambda i: i.name):
    print(f"  {im.name!r:<44} size={tuple(im.size)} src={im.source} packed={bool(im.packed_file)} "
          f"file={im.filepath[:60]!r}")
