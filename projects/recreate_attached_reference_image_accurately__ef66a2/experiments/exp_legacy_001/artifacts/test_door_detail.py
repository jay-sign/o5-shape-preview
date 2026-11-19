import bpy
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

# Make the front door viewport ring and arch trim have crisp contrast
vp_rim = bpy.data.objects.get("Gate_Viewport_Titanium_Bezel")
if vp_rim:
    vp_rim.location.y = 10.46 # Bring slightly forward so it catches grazing light
    
vp_ring_outer = bpy.data.objects.get("Gate_Viewport_Outer_Ring")
if vp_ring_outer:
    vp_ring_outer.location.y = 10.44

# Add subtle accent light dedicated to the aft bulkhead to highlight its architectural details
col_lights = bpy.data.collections.get("02_LIGHTING")
bulk_accent = bpy.data.lights.new(name="Bulkhead_Accent", type='SPOT')
bulk_accent.energy = 4.5
bulk_accent.spot_size = math.radians(45.0)
bulk_accent.spot_blend = 0.5
bulk_accent.color = (0.85, 0.92, 1.0)

obj_ba = bpy.data.objects.new(name="Bulkhead_Accent_Obj", object_data=bulk_accent)
obj_ba.location = (0.0, 6.5, 3.1)
obj_ba.rotation_euler = (math.radians(-72.0), 0.0, 0.0)
col_lights.objects.link(obj_ba)

scene = bpy.context.scene
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.cycles.samples = 48
scene.render.filepath = os.path.abspath("test_door_detail.png")

bpy.ops.render.render(write_still=True)
print("Rendered test_door_detail.png", flush=True)
