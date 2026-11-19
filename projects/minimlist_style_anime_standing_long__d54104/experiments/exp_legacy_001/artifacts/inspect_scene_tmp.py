import bpy
import sys

bpy.ops.wm.open_mainfile(filepath="scene.blend")
print("Scene Name:", bpy.context.scene.name)
print("Camera:", bpy.context.scene.camera.name if bpy.context.scene.camera else "None")
print("World:", bpy.context.scene.world.name if bpy.context.scene.world else "None")
print("Total objects in scene:", len(bpy.context.scene.objects))
for obj in bpy.context.scene.objects:
    print(f"  {obj.name}: loc={obj.location}, mats={[m.name if m else 'None' for m in obj.data.materials] if hasattr(obj.data, 'materials') else []}")

print("\n--- All Materials ---")
for mat in bpy.data.materials:
    print(f"  {mat.name}")
