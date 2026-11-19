import bpy
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

for name in ["Planet_Earth", "Atmosphere_Halo"]:
    obj = bpy.data.objects.get(name)
    if obj:
        bpy.data.objects.remove(obj, do_unlink=True)

col_space = bpy.data.collections.get("ENV_SPACE")

# Refined Photorealistic Earth Shader using 8K NASA Textures directly
mat_earth = bpy.data.materials.new(name="Mat_NASA_Earth_Real")
mat_earth.use_nodes = True
nodes = mat_earth.node_tree.nodes
links = mat_earth.node_tree.links
nodes.clear()

out_e = nodes.new('ShaderNodeOutputMaterial')
out_e.location = (1500, 0)

add_shader = nodes.new('ShaderNodeAddShader')
add_shader.location = (1250, 0)

bsdf_e = nodes.new('ShaderNodeBsdfPrincipled')
bsdf_e.location = (900, 200)
bsdf_e.inputs['IOR'].default_value = 1.333

tex_coord = nodes.new('ShaderNodeTexCoord')
tex_coord.location = (-1600, 0)

mapping = nodes.new('ShaderNodeMapping')
mapping.location = (-1400, 0)
mapping.inputs['Scale'].default_value = (1.0, 1.0, 1.0)
mapping.inputs['Rotation'].default_value = (math.radians(-15.0), math.radians(20.0), math.radians(220.0))
links.new(tex_coord.outputs['UV'], mapping.inputs['Vector'])

# 8K Day Texture
day_img = bpy.data.images.load(os.path.abspath("textures/sss_earth_8k.jpg"))
day_node = nodes.new('ShaderNodeTexImage')
day_node.location = (-1100, 450)
day_node.image = day_img
links.new(mapping.outputs['Vector'], day_node.inputs['Vector'])

# 8K Cloud Texture
cloud_img = bpy.data.images.load(os.path.abspath("textures/sss_clouds_8k.jpg"))
cloud_node = nodes.new('ShaderNodeTexImage')
cloud_node.location = (-1100, 150)
cloud_node.image = cloud_img
links.new(mapping.outputs['Vector'], cloud_node.inputs['Vector'])

# Ocean Tint
ocean_tint = nodes.new('ShaderNodeMixRGB')
ocean_tint.location = (-800, 450)
ocean_tint.blend_type = 'MULTIPLY'
ocean_tint.inputs['Fac'].default_value = 0.85
ocean_tint.inputs['Color2'].default_value = (0.02, 0.08, 0.28, 1.0)
links.new(day_node.outputs['Color'], ocean_tint.inputs['Color1'])

# Cloud density & brightness
cloud_ramp = nodes.new('ShaderNodeValToRGB')
cloud_ramp.location = (-800, 150)
cloud_ramp.color_ramp.elements[0].position = 0.05
cloud_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
cloud_ramp.color_ramp.elements[1].position = 0.50
cloud_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
links.new(cloud_node.outputs['Color'], cloud_ramp.inputs['Fac'])

# Subtle natural cloud micro-structure
noise_micro = nodes.new('ShaderNodeTexNoise')
noise_micro.location = (-1100, -150)
noise_micro.inputs['Scale'].default_value = 60.0
noise_micro.inputs['Detail'].default_value = 6.0
noise_micro.inputs['Roughness'].default_value = 0.55
links.new(mapping.outputs['Vector'], noise_micro.inputs['Vector'])

cloud_detail = nodes.new('ShaderNodeMixRGB')
cloud_detail.location = (-500, 150)
cloud_detail.blend_type = 'OVERLAY'
cloud_detail.inputs['Fac'].default_value = 0.25
links.new(cloud_ramp.outputs['Color'], cloud_detail.inputs['Color1'])
links.new(noise_micro.outputs['Color'], cloud_detail.inputs['Color2'])

# Cloud Color
cloud_color = nodes.new('ShaderNodeMixRGB')
cloud_color.location = (-250, 200)
cloud_color.blend_type = 'MIX'
cloud_color.inputs['Color1'].default_value = (0.60, 0.78, 0.95, 1.0) # Atmospheric blue in cloud shadows
cloud_color.inputs['Color2'].default_value = (1.15, 1.18, 1.25, 1.0) # Brilliant sunlit cloud tops
links.new(cloud_detail.outputs['Color'], cloud_color.inputs['Fac'])

# Mix Ocean with Clouds
mix_surface = nodes.new('ShaderNodeMixRGB')
mix_surface.location = (0, 350)
mix_surface.blend_type = 'MIX'
links.new(cloud_ramp.outputs['Color'], mix_surface.inputs['Fac'])
links.new(ocean_tint.outputs['Color'], mix_surface.inputs['Color1'])
links.new(cloud_color.outputs['Color'], mix_surface.inputs['Color2'])
links.new(mix_surface.outputs['Color'], bsdf_e.inputs['Base Color'])

# Roughness
rough_ramp = nodes.new('ShaderNodeValToRGB')
rough_ramp.location = (0, 100)
rough_ramp.color_ramp.elements[0].position = 0.0
rough_ramp.color_ramp.elements[0].color = (0.04, 0.04, 0.04, 1.0)
rough_ramp.color_ramp.elements[1].position = 1.0
rough_ramp.color_ramp.elements[1].color = (0.85, 0.85, 0.85, 1.0)
links.new(cloud_ramp.outputs['Color'], rough_ramp.inputs['Fac'])
links.new(rough_ramp.outputs['Color'], bsdf_e.inputs['Roughness'])

# 3D Normal Bump
bump_e = nodes.new('ShaderNodeBump')
bump_e.location = (650, 50)
bump_e.inputs['Strength'].default_value = 0.80
bump_e.inputs['Distance'].default_value = 0.18
links.new(cloud_detail.outputs['Color'], bump_e.inputs['Height'])
links.new(bump_e.outputs['Normal'], bsdf_e.inputs['Normal'])

# Atmospheric Rayleigh Scattering Emission on Limb
fresnel_e = nodes.new('ShaderNodeFresnel')
fresnel_e.location = (200, -300)
fresnel_e.inputs['IOR'].default_value = 1.025

atmo_ramp = nodes.new('ShaderNodeValToRGB')
atmo_ramp.location = (500, -300)
atmo_ramp.color_ramp.elements[0].position = 0.0
atmo_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)

s1 = atmo_ramp.color_ramp.elements.new(0.35)
s1.color = (0.02, 0.20, 0.85, 1.0) # Deep Azure Blue

s2 = atmo_ramp.color_ramp.elements.new(0.72)
s2.color = (0.12, 0.78, 1.0, 1.0) # Electric Cyan

atmo_ramp.color_ramp.elements[len(atmo_ramp.color_ramp.elements)-1].position = 0.98
atmo_ramp.color_ramp.elements[len(atmo_ramp.color_ramp.elements)-1].color = (0.90, 0.98, 1.0, 1.0) # Radiant White-Cyan Rim

links.new(fresnel_e.outputs['Fac'], atmo_ramp.inputs['Fac'])

atmo_emission = nodes.new('ShaderNodeEmission')
atmo_emission.location = (850, -300)
atmo_emission.inputs['Strength'].default_value = 24.0
links.new(atmo_ramp.outputs['Color'], atmo_emission.inputs['Color'])

links.new(bsdf_e.outputs['BSDF'], add_shader.inputs[0])
links.new(atmo_emission.outputs['Emission'], add_shader.inputs[1])
links.new(add_shader.outputs['Shader'], out_e.inputs['Surface'])

# Spawn Massive Earth Sphere
# Radius = 380m, Center = (-310.0, 35.0, -240.0)
bpy.ops.mesh.primitive_uv_sphere_add(
    segments=180,
    ring_count=100,
    radius=380.0,
    location=(-310.0, 35.0, -240.0)
)
earth = bpy.context.active_object
earth.name = "Planet_Earth"
col_space.objects.link(earth)
bpy.context.scene.collection.objects.unlink(earth)
earth.data.materials.append(mat_earth)
for poly in earth.data.polygons:
    poly.use_smooth = True

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 16
scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.filepath = os.path.abspath("test_huge_earth.png")

print("Rendering Huge Earth test...", flush=True)
bpy.ops.render.render(write_still=True)
print("Saved test_huge_earth.png", flush=True)
