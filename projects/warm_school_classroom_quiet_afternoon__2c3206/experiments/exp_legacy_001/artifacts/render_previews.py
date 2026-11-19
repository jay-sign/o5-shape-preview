import bpy
import math
from mathutils import Vector, Euler

# Load scene.blend
bpy.ops.wm.open_mainfile(filepath="scene.blend")
scene = bpy.context.scene

# Configure Cycles
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU' # safe default, check if GPU available
scene.cycles.samples = 64
scene.cycles.use_denoising = True
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100

# Try GPU if available
try:
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.refresh_devices()
    for device_type in ['CUDA', 'OPTIX', 'HIP', 'METAL']:
        try:
            prefs.compute_device_type = device_type
            devices = prefs.get_devices_for_type(device_type)
            if devices:
                for d in devices:
                    d.use = True
                scene.cycles.device = 'GPU'
                print(f"Using GPU device type: {device_type}")
                break
        except Exception:
            pass
except Exception as e:
    print("GPU config note:", e)

# Render main camera
scene.render.filepath = "preview_main.png"
bpy.ops.render.render(write_still=True)
print("Rendered preview_main.png")

# Setup perspective / wide overview camera
cam_data = bpy.data.cameras.new("Cam_Perspective")
cam_data.lens = 28.0
cam_obj = bpy.data.objects.new("Cam_Perspective", cam_data)
bpy.context.scene.collection.objects.link(cam_obj)
cam_obj.location = (2.8, -3.8, 2.2)
cam_target = Vector((-0.5, 0.5, 1.0))
cam_dir = cam_target - cam_obj.location
cam_obj.rotation_euler = cam_dir.to_track_quat('-Z', 'Y').to_euler()
scene.camera = cam_obj
scene.render.filepath = "preview_perspective.png"
bpy.ops.render.render(write_still=True)
print("Rendered preview_perspective.png")

# Setup hero island closeup camera
cam_hero_data = bpy.data.cameras.new("Cam_Hero")
cam_hero_data.lens = 50.0
cam_hero_obj = bpy.data.objects.new("Cam_Hero", cam_hero_data)
bpy.context.scene.collection.objects.link(cam_hero_obj)
cam_hero_obj.location = (0.2, -0.6, 1.3)
cam_hero_target = Vector((-0.7, 0.4, 0.75))
cam_hero_dir = cam_hero_target - cam_hero_obj.location
cam_hero_obj.rotation_euler = cam_hero_dir.to_track_quat('-Z', 'Y').to_euler()
scene.camera = cam_hero_obj
scene.render.filepath = "preview_hero_island.png"
bpy.ops.render.render(write_still=True)
print("Rendered preview_hero_island.png")

# Setup topdown camera
cam_top_data = bpy.data.cameras.new("Cam_Topdown")
cam_top_data.lens = 24.0
cam_top_obj = bpy.data.objects.new("Cam_Topdown", cam_top_data)
bpy.context.scene.collection.objects.link(cam_top_obj)
cam_top_obj.location = (0.0, 0.0, 5.5)
cam_top_obj.rotation_euler = Euler((0, 0, 0), 'XYZ')
scene.camera = cam_top_obj
scene.render.filepath = "preview_topdown.png"
bpy.ops.render.render(write_still=True)
print("Rendered preview_topdown.png")

print("All preview renders completed.")
