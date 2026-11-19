import bpy
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

earth = bpy.data.objects.get("Planet_Earth")
if earth:
    bpy.data.objects.remove(earth, do_unlink=True)

# Create Earth sphere
bpy.ops.mesh.primitive_uv_sphere_add(
    segments=180,
    ring_count=100,
    radius=160.0,
    location=(-125.0, 10.0, -108.0)
)
earth = bpy.context.active_object
earth.name = "Planet_Earth"
bpy.data.collections["ENV_SPACE"].objects.link(earth)
bpy.context.scene.collection.objects.unlink(earth)

mat_earth = bpy.data.materials.get("Mat_Ultra_Realistic_Earth")
if mat_earth:
    earth.data.materials.append(mat_earth)
for poly in earth.data.polygons:
    poly.use_smooth = True
    
# Rotation of Earth to align cloud systems
earth.rotation_euler = (math.radians(10.0), math.radians(-5.0), math.radians(115.0))

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 16
scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.filepath = os.path.abspath("test_earth_test1.png")

print("Rendering Earth test 1...", flush=True)
bpy.ops.render.render(write_still=True)
print("Saved test_earth_test1.png", flush=True)
