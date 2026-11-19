import bpy
import os

filepath = os.path.abspath("scene.blend")
print(f"Checking {filepath}...", flush=True)
bpy.ops.wm.open_mainfile(filepath=filepath)

print(f"Scene Objects ({len(bpy.data.objects)}):", [o.name for o in bpy.data.objects], flush=True)
print(f"Scene Materials ({len(bpy.data.materials)}):", [m.name for m in bpy.data.materials], flush=True)
print(f"Scene Lights ({len(bpy.data.lights)}):", [l.name for l in bpy.data.lights], flush=True)
print(f"Camera: {bpy.context.scene.camera.name}", flush=True)
print(f"Render Engine: {bpy.context.scene.render.engine}", flush=True)
print(f"Blend file size: {os.path.getsize(filepath) / (1024*1024):.2f} MB", flush=True)
print("Verification complete! Ready for delivery.", flush=True)
