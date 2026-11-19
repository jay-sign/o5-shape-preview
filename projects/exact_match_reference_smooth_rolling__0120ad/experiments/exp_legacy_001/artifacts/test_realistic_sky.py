import bpy
import bmesh
import math
import mathutils
import os
import random
import time

bpy.ops.wm.read_homefile(use_empty=True)

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 16
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 2
scene.cycles.transparent_max_bounces = 2
scene.cycles.transmission_bounces = 2
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - High Contrast'
scene.view_settings.exposure = 0.25

# Create a clean planar Sky Backdrop behind the hill
# Camera is at (0, -14, cam_z) looking towards (4, 14.5, target_z)
# Background plane at Y = 45m, perpendicular to line of sight
bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0, 48.0, 18.0))
sky_plane = bpy.context.active_object
sky_plane.name = "Sky_Backdrop"
sky_plane.scale = (160.0, 90.0, 1.0)
sky_plane.rotation_euler = (math.radians(82.0), 0.0, 0.0)

mat_sky = bpy.data.materials.new("M_Realistic_DeepBlue_Sky")
nodes_s = mat_sky.node_tree.nodes
links_s = mat_sky.node_tree.links
nodes_s.clear()

node_out = nodes_s.new("ShaderNodeOutputMaterial")
node_emit = nodes_s.new("ShaderNodeEmission")
node_emit.inputs["Strength"].default_value = 1.05

# UV coordinates of the backdrop plane: U is horizontal (0 to 1), V is vertical (0 to 1)
node_tc = nodes_s.new("ShaderNodeTexCoord")
node_sep_uv = nodes_s.new("ShaderNodeSeparateXYZ")
links_s.new(node_tc.outputs["UV"], node_sep_uv.inputs["Vector"])

# Realistic Deep Dark Blue Rayleigh Sky Gradient
node_ramp_sky = nodes_s.new("ShaderNodeValToRGB")
r_sky = node_ramp_sky.color_ramp
r_sky.interpolation = 'EASE'
# Horizon (V=0.15): Soft luminous cyan-blue
r_sky.elements[0].position = 0.10
r_sky.elements[0].color = (0.28, 0.58, 0.90, 1.0)
# Mid-sky (V=0.45): Saturated deep royal blue
r_sky.elements[1].position = 0.40
r_sky.elements[1].color = (0.05, 0.22, 0.65, 1.0)
# Upper-sky (V=0.75): Deep rich sapphire
elem3 = r_sky.elements.new(0.70)
elem3.color = (0.02, 0.10, 0.45, 1.0)
# Zenith (V=1.0): Deep dark navy cobalt
elem4 = r_sky.elements.new(0.98)
elem4.color = (0.008, 0.045, 0.24, 1.0)

links_s.new(node_sep_uv.outputs["Y"], node_ramp_sky.inputs["Fac"])

# Layer 1: Realistic Cirrus Clouds (horizontally elongated filaments with natural curl)
node_map_c1 = nodes_s.new("ShaderNodeMapping")
node_map_c1.vector_type = 'POINT'
# Natural horizontal stretch (2.5x horizontal, not extreme weird lines)
node_map_c1.inputs["Scale"].default_value = (3.2, 1.4, 1.0)
node_map_c1.inputs["Location"].default_value = (0.2, 0.1, 0.0)
links_s.new(node_tc.outputs["UV"], node_map_c1.inputs["Vector"])

node_noise1 = nodes_s.new("ShaderNodeTexNoise")
node_noise1.inputs["Scale"].default_value = 3.8
node_noise1.inputs["Detail"].default_value = 12.0
node_noise1.inputs["Roughness"].default_value = 0.55
node_noise1.inputs["Distortion"].default_value = 1.4
links_s.new(node_map_c1.outputs["Vector"], node_noise1.inputs["Vector"])

# Layer 2: Delicate wispy mare's tails
node_map_c2 = nodes_s.new("ShaderNodeMapping")
node_map_c2.vector_type = 'POINT'
node_map_c2.inputs["Scale"].default_value = (5.5, 2.2, 1.0)
node_map_c2.inputs["Location"].default_value = (0.45, -0.15, 0.0)
links_s.new(node_tc.outputs["UV"], node_map_c2.inputs["Vector"])

node_noise2 = nodes_s.new("ShaderNodeTexNoise")
node_noise2.inputs["Scale"].default_value = 6.0
node_noise2.inputs["Detail"].default_value = 10.0
node_noise2.inputs["Roughness"].default_value = 0.60
node_noise2.inputs["Distortion"].default_value = 1.8
links_s.new(node_map_c2.outputs["Vector"], node_noise2.inputs["Vector"])

# Mix two noise layers
node_mix_noise = nodes_s.new("ShaderNodeMix")
node_mix_noise.data_type = 'FLOAT'
node_mix_noise.inputs[0].default_value = 0.40 # Factor
links_s.new(node_noise1.outputs["Fac"], node_mix_noise.inputs[2]) # A
links_s.new(node_noise2.outputs["Fac"], node_mix_noise.inputs[3]) # B

# Cloud opacity ramp
node_ramp_cloud = nodes_s.new("ShaderNodeValToRGB")
r_c = node_ramp_cloud.color_ramp
r_c.interpolation = 'LINEAR'
r_c.elements[0].position = 0.52
r_c.elements[0].color = (0.0, 0.0, 0.0, 0.0)
r_c.elements[1].position = 0.74
r_c.elements[1].color = (1.0, 1.0, 1.0, 0.95)
links_s.new(node_mix_noise.outputs[0], node_ramp_cloud.inputs["Fac"])

# Mask clouds so they appear in upper sky (V > 0.38)
node_cloud_vmask = nodes_s.new("ShaderNodeMapRange")
node_cloud_vmask.inputs["From Min"].default_value = 0.35
node_cloud_vmask.inputs["From Max"].default_value = 0.58
node_cloud_vmask.inputs["To Min"].default_value = 0.0
node_cloud_vmask.inputs["To Max"].default_value = 1.0
links_s.new(node_sep_uv.outputs["Y"], node_cloud_vmask.inputs["Value"])

node_cloud_fac = nodes_s.new("ShaderNodeMath")
node_cloud_fac.operation = 'MULTIPLY'
links_s.new(node_ramp_cloud.outputs["Color"], node_cloud_fac.inputs[0])
links_s.new(node_cloud_vmask.outputs["Result"], node_cloud_fac.inputs[1])

# Mix deep blue sky with pure white clouds
node_mix_sky = nodes_s.new("ShaderNodeMix")
node_mix_sky.data_type = 'RGBA'
node_mix_sky.inputs[7].default_value = (1.0, 1.0, 1.0, 1.0) # White clouds
links_s.new(node_cloud_fac.outputs["Value"], node_mix_sky.inputs[0])
links_s.new(node_ramp_sky.outputs["Color"], node_mix_sky.inputs[6])

links_s.new(node_mix_sky.outputs[2], node_emit.inputs["Color"])
links_s.new(node_emit.outputs["Emission"], node_out.inputs["Surface"])

sky_plane.data.materials.append(mat_sky)

# Set camera
cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 45.0
cam_data.sensor_width = 36.0
cam_data.sensor_height = 20.25
cam_obj = bpy.data.objects.new("MainCamera", cam_data)
bpy.context.scene.collection.objects.link(cam_obj)
scene.camera = cam_obj
cam_obj.location = (0.0, -14.0, 1.65)
cam_obj.rotation_euler = (math.radians(82.0), 0.0, 0.0)

scene.render.filepath = os.path.abspath("test_realistic_sky.png")
bpy.ops.render.render(write_still=True)
print("Rendered realistic sky backdrop test.")
