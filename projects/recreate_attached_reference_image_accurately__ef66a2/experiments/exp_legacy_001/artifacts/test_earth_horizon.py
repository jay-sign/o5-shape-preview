import bpy
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

earth = bpy.data.objects.get("Planet_Earth")
if earth:
    bpy.data.objects.remove(earth, do_unlink=True)

bpy.ops.mesh.primitive_uv_sphere_add(
    segments=180,
    ring_count=100,
    radius=280.0,
    location=(-225.0, 15.0, -265.0)
)
new_earth = bpy.context.active_object
new_earth.name = "Planet_Earth"
bpy.data.collections["ENV_SPACE"].objects.link(new_earth)
bpy.context.scene.collection.objects.unlink(new_earth)

mat_earth = bpy.data.materials.get("Mat_Ultra_Realistic_Earth")
if mat_earth:
    new_earth.data.materials.append(mat_earth)
for poly in new_earth.data.polygons:
    poly.use_smooth = True
    
# Adjust Sun Key light angle to illuminate the cloud tops from above/front
sun_obj = bpy.data.objects.get("Sun_Key_Obj")
if sun_obj:
    sun_obj.rotation_euler = (math.radians(-35.0), math.radians(25.0), math.radians(-40.0))
    sun_obj.data.energy = 9.0

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 16
scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.filepath = os.path.abspath("test_earth_horizon.png")

print("Rendering Horizon test...", flush=True)
bpy.ops.render.render(write_still=True)
print("Saved test_earth_horizon.png", flush=True)
