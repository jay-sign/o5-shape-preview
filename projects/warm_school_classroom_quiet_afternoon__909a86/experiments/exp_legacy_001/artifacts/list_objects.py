import bpy

blend_path = "scene.blend"
bpy.ops.wm.open_mainfile(filepath=blend_path)

print("All objects in scene.blend:")
for obj in bpy.data.objects:
    print(f" - {obj.name} (type: {obj.type})")
