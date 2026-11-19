import bpy
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

# 1. Clean existing Earth objects
for name in ["Planet_Earth", "Atmosphere_Halo"]:
    obj = bpy.data.objects.get(name)
    if obj:
        bpy.data.objects.remove(obj, do_unlink=True)

col_space = bpy.data.collections.get("ENV_SPACE")
if not col_space:
    col_space = bpy.data.collections.new("ENV_SPACE")
    bpy.context.scene.collection.children.link(col_space)

# 2. Photorealistic Cloud & Earth Shader
mat_earth = bpy.data.materials.new(name="Mat_Ultra_Realistic_Earth_V2")
mat_earth.use_nodes = True
nodes = mat_earth.node_tree.nodes
links = mat_earth.node_tree.links
nodes.clear()

out_e = nodes.new('ShaderNodeOutputMaterial')
out_e.location = (1400, 0)

bsdf_e = nodes.new('ShaderNodeBsdfPrincipled')
bsdf_e.location = (1000, 200)
bsdf_e.inputs['IOR'].default_value = 1.333

tex_coord = nodes.new('ShaderNodeTexCoord')
tex_coord.location = (-1600, 0)

mapping = nodes.new('ShaderNodeMapping')
mapping.location = (-1400, 0)
mapping.inputs['Scale'].default_value = (2.2, 2.2, 1.0)
mapping.inputs['Rotation'].default_value = (0.0, 0.0, math.radians(110.0))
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

# Ocean Tint (Deep dark navy blue)
ocean_tint = nodes.new('ShaderNodeMixRGB')
ocean_tint.location = (-800, 450)
ocean_tint.blend_type = 'MULTIPLY'
ocean_tint.inputs['Fac'].default_value = 0.90
ocean_tint.inputs['Color2'].default_value = (0.015, 0.06, 0.22, 1.0)
links.new(day_node.outputs['Color'], ocean_tint.inputs['Color1'])

# Cloud density ramp - High density coverage
cloud_ramp = nodes.new('ShaderNodeValToRGB')
cloud_ramp.location = (-800, 150)
cloud_ramp.color_ramp.elements[0].position = 0.02
cloud_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
cloud_ramp.color_ramp.elements[1].position = 0.40
cloud_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
links.new(cloud_node.outputs['Color'], cloud_ramp.inputs['Fac'])

# Procedural high-frequency cloud swirls
noise_cloud1 = nodes.new('ShaderNodeTexNoise')
noise_cloud1.location = (-1100, -100)
noise_cloud1.inputs['Scale'].default_value = 180.0
noise_cloud1.inputs['Detail'].default_value = 8.0
noise_cloud1.inputs['Roughness'].default_value = 0.65
links.new(mapping.outputs['Vector'], noise_cloud1.inputs['Vector'])

noise_cloud2 = nodes.new('ShaderNodeTexNoise')
noise_cloud2.location = (-1100, -300)
noise_cloud2.inputs['Scale'].default_value = 450.0
noise_cloud2.inputs['Detail'].default_value = 6.0
noise_cloud2.inputs['Roughness'].default_value = 0.70
links.new(mapping.outputs['Vector'], noise_cloud2.inputs['Vector'])

cloud_noise_mix = nodes.new('ShaderNodeMixRGB')
cloud_noise_mix.location = (-750, -150)
cloud_noise_mix.blend_type = 'OVERLAY'
cloud_noise_mix.inputs['Fac'].default_value = 0.50
links.new(noise_cloud1.outputs['Color'], cloud_noise_mix.inputs['Color1'])
links.new(noise_cloud2.outputs['Color'], cloud_noise_mix.inputs['Color2'])

cloud_detail = nodes.new('ShaderNodeMixRGB')
cloud_detail.location = (-500, 150)
cloud_detail.blend_type = 'OVERLAY'
cloud_detail.inputs['Fac'].default_value = 0.45
links.new(cloud_ramp.outputs['Color'], cloud_detail.inputs['Color1'])
links.new(cloud_noise_mix.outputs['Color'], cloud_detail.inputs['Color2'])

# Cloud Color: Realistic cloud shading
cloud_color = nodes.new('ShaderNodeMixRGB')
cloud_color.location = (-250, 200)
cloud_color.blend_type = 'MIX'
cloud_color.inputs['Color1'].default_value = (0.55, 0.72, 0.92, 1.0) # Atmospheric blue in valley
cloud_color.inputs['Color2'].default_value = (1.12, 1.16, 1.22, 1.0) # Radiant sunlit cloud tops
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
bump_e.inputs['Strength'].default_value = 0.95
bump_e.inputs['Distance'].default_value = 0.25
links.new(cloud_detail.outputs['Color'], bump_e.inputs['Height'])
links.new(bump_e.outputs['Normal'], bsdf_e.inputs['Normal'])

links.new(bsdf_e.outputs['BSDF'], out_e.inputs['Surface'])

# 3. Create Atmosphere Halo Material (Rayleigh Scattering Shell)
mat_atmo = bpy.data.materials.new(name="Mat_Atmosphere_Rayleigh")
mat_atmo.use_nodes = True
anodes = mat_atmo.node_tree.nodes
alinks = mat_atmo.node_tree.links
anodes.clear()

a_out = anodes.new('ShaderNodeOutputMaterial')
a_out.location = (1000, 0)

a_add = anodes.new('ShaderNodeAddShader')
a_add.location = (750, 0)

a_fresnel = anodes.new('ShaderNodeFresnel')
a_fresnel.location = (0, 0)
a_fresnel.inputs['IOR'].default_value = 1.028

a_ramp = anodes.new('ShaderNodeValToRGB')
a_ramp.location = (250, 0)
a_ramp.color_ramp.elements[0].position = 0.0
a_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 0.0)

s1 = a_ramp.color_ramp.elements.new(0.30)
s1.color = (0.01, 0.18, 0.85, 0.3) # Deep azure blue

s2 = a_ramp.color_ramp.elements.new(0.68)
s2.color = (0.10, 0.75, 1.0, 0.8) # Vibrant electric cyan

a_ramp.color_ramp.elements[len(a_ramp.color_ramp.elements)-1].position = 0.98
a_ramp.color_ramp.elements[len(a_ramp.color_ramp.elements)-1].color = (0.90, 0.98, 1.0, 1.0) # Brilliant white-cyan rim

alinks.new(a_fresnel.outputs['Fac'], a_ramp.inputs['Fac'])

a_em = anodes.new('ShaderNodeEmission')
a_em.location = (500, 150)
a_em.inputs['Strength'].default_value = 22.0
alinks.new(a_ramp.outputs['Color'], a_em.inputs['Color'])

a_transp = anodes.new('ShaderNodeBsdfTransparent')
a_transp.location = (500, -150)
a_transp.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)

# Mix Transparent with Emission based on alpha/factor
a_mix = anodes.new('ShaderNodeMixShader')
a_mix.location = (750, 150)
alinks.new(a_ramp.outputs['Alpha'], a_mix.inputs['Fac'])
alinks.new(a_transp.outputs['BSDF'], a_mix.inputs[1])
alinks.new(a_em.outputs['Emission'], a_mix.inputs[2])

alinks.new(a_mix.outputs['Shader'], a_out.inputs['Surface'])

# 4. Spawn Earth & Atmosphere Meshes
bpy.ops.mesh.primitive_uv_sphere_add(
    segments=180,
    ring_count=100,
    radius=160.0,
    location=(-125.0, 10.0, -108.0)
)
earth = bpy.context.active_object
earth.name = "Planet_Earth"
col_space.objects.link(earth)
bpy.context.scene.collection.objects.unlink(earth)
earth.data.materials.append(mat_earth)
for poly in earth.data.polygons:
    poly.use_smooth = True
earth.rotation_euler = (math.radians(10.0), math.radians(-5.0), math.radians(115.0))

# Atmosphere Outer Shell
bpy.ops.mesh.primitive_uv_sphere_add(
    segments=180,
    ring_count=100,
    radius=161.2,
    location=(-125.0, 10.0, -108.0)
)
atmo = bpy.context.active_object
atmo.name = "Atmosphere_Halo"
col_space.objects.link(atmo)
bpy.context.scene.collection.objects.unlink(atmo)
atmo.data.materials.append(mat_atmo)
for poly in atmo.data.polygons:
    poly.use_smooth = True

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 16
scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.filepath = os.path.abspath("test_atmo_preview.png")

print("Rendering Atmosphere test...", flush=True)
bpy.ops.render.render(write_still=True)
print("Saved test_atmo_preview.png", flush=True)
