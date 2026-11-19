import bpy

bpy.ops.wm.open_mainfile(filepath="scene.blend")
print(f"Total objects in scene.blend: {len(bpy.data.objects)}")
for obj in bpy.data.objects:
    print(f"  [{obj.type}] {obj.name} @ {obj.location}")
