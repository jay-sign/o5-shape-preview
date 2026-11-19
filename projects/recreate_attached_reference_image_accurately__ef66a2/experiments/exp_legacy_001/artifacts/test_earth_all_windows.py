import bpy
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

earth = bpy.data.objects.get("Planet_Earth")

# Let's test placing a large sphere (radius 600m) at X = -550, Y = 160, Z = -380
earth.location = (-550.0, 160.0, -380.0)
earth.scale = (4.0, 4.0, 4.0) # 600m radius
earth.rotation_euler = (math.radians(8.0), math.radians(-14.0), math.radians(145.0))

# Atmospheric & Earth shader adjustments for deep blue-green luminance
mat_earth = bpy.data.materials.get("Mat_Orbital_Earth_Master")
if mat_earth:
    nodes = mat_earth.node_tree.nodes
    links = mat_earth.node_tree.links
    
    # Ocean tint with dark blue-green / teal depth
    ocean_tint = nodes.get("Mix") # or find by type
    for node in nodes:
        if node.name == "Mix" or (node.type == 'MIX_RGB' and node.blend_type == 'MULTIPLY'):
            node.inputs['Color2'].default_value = (0.010, 0.050, 0.090, 1.0) # Rich deep teal-navy
            
    # Atmosphere ramp with glowing cyan-teal / blue luminance
    atmo_ramp = None
    for node in nodes:
        if node.type == 'VALTORGB' and node.location.y < 0:
            atmo_ramp = node
            break
            
    if atmo_ramp:
        # Elements: 0: black, 1: deep indigo-teal, 2: electric cyan-green, 3: brilliant rim
        elems = atmo_ramp.color_ramp.elements
        if len(elems) >= 3:
            elems[1].color = (0.01, 0.12, 0.35, 1.0) # Deep blue-teal
            elems[2].color = (0.04, 0.48, 0.72, 1.0) # Glowing electric cyan-teal
            if len(elems) >= 4:
                elems[3].color = (0.35, 0.75, 0.95, 1.0) # Brilliant atmosphere limb

scene = bpy.context.scene
scene.render.resolution_x = 640
scene.render.resolution_y = 360
scene.cycles.samples = 16
scene.render.filepath = os.path.abspath("test_earth_5050_all_windows.png")

bpy.ops.render.render(write_still=True)
print("Rendered test_earth_5050_all_windows.png", flush=True)
