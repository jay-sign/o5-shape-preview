import sys, os, math, random
from pathlib import Path
preview_dir = Path(__file__).resolve().parents[2]
if str(preview_dir) not in sys.path:
    sys.path.insert(0, str(preview_dir))

import bpy
import bmesh
from mathutils import Vector, Euler, Matrix
import shape_tools as st

st.reset()
random.seed(42)

# Load real PBR materials
mat_stone = st.material('stone')
mat_grey = st.material('stone_grey')
mat_snow = st.material('snow')
mat_wood = st.material('wood')
mat_dirt = st.material('dirt')

# Camera
cam_pos = Vector((-12.4, -34.8, 2421.65))
cam_rot = Euler((math.radians(86.5), 0.0, -math.radians(32.0)), 'XYZ')
cam_data = bpy.data.cameras.new(name="MainCinematicCamera_Data")
cam_data.lens = 32.0
cam_data.sensor_width = 36.0
cam_data.sensor_height = 24.0
cam_data.clip_start = 0.1
cam_data.clip_end = 35000.0
cam_data.dof.use_dof = True
cam_data.dof.focus_distance = 3.80
cam_data.dof.aperture_fstop = 9.0

cam_obj = bpy.data.objects.new(name="MainCinematicCamera", object_data=cam_data)
cam_obj.location = cam_pos
cam_obj.rotation_euler = cam_rot
bpy.context.scene.collection.objects.link(cam_obj)
bpy.context.scene.camera = cam_obj

# Sun light (Golden hour 215° Azim, 21.5° Elev)
azim_rad = math.radians(215.0)
elev_rad = math.radians(21.5)
sx = math.sin(azim_rad) * math.cos(elev_rad)
sy = math.cos(azim_rad) * math.cos(elev_rad)
sz = math.sin(elev_rad)
sun_dir = Vector((-sx, -sy, -sz)).normalized()

sun_data = bpy.data.lights.new(name="Sun_Data", type='SUN')
sun_data.energy = 8.0
sun_data.color = (1.0, 0.78, 0.54)
sun_data.angle = math.radians(1.2)
sun_obj = bpy.data.objects.new(name="Sun", object_data=sun_data)
sun_obj.rotation_euler = sun_dir.to_track_quat('-Z', 'Y').to_euler()
bpy.context.scene.collection.objects.link(sun_obj)

# Sky fill light
fill_data = bpy.data.lights.new(name="Fill_Data", type='SUN')
fill_data.energy = 2.0
fill_data.color = (0.42, 0.60, 0.95)
fill_obj = bpy.data.objects.new(name="Fill", object_data=fill_data)
fill_obj.rotation_euler = Euler((math.radians(20.0), 0.0, math.radians(50.0)), 'XYZ')
bpy.context.scene.collection.objects.link(fill_obj)

# World background
world = bpy.context.scene.world
if not world:
    world = bpy.data.worlds.new("Alpine_World")
    bpy.context.scene.world = world
world.use_nodes = True
w_nodes = world.node_tree.nodes
w_links = world.node_tree.links
w_nodes.clear()
w_out = w_nodes.new(type="ShaderNodeOutputWorld")
w_bg = w_nodes.new(type="ShaderNodeBackground")
w_links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])
w_bg.inputs["Color"].default_value = (0.35, 0.55, 0.85, 1.0) # Alpine blue sky
w_bg.inputs["Strength"].default_value = 1.2

print("Setup completed in test_final_render.py")
