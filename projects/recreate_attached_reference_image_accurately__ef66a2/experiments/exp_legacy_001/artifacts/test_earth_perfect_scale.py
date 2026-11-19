import bpy
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

for name in ["Planet_Earth", "Atmosphere_Halo"]:
    obj = bpy.data.objects.get(name)
    if obj:
        bpy.data.objects.remove(obj, do_unlink=True)

col_space = bpy.data.collections.get("ENV_SPACE")

# ------------------------------------------------------------------
# Photorealistic Orbital Earth Shader with Vast Cloud Scale & Depth
# ------------------------------------------------------------------
mat_earth = bpy.data.materials.new(name="Mat_Orbital_Earth_Master")
mat_earth.use_nodes = True
nodes = mat_earth.node_tree.nodes
links = mat_earth.node_tree.links
nodes.clear()

out_e = nodes.new('ShaderNodeOutputMaterial')
out_e.location = (1700, 0)

add_shader = nodes.new('ShaderNodeAddShader')
add_shader.location = (1450, 0)

# Surface BSDF
bsdf_e = nodes.new('ShaderNodeBsdfPrincipled')
bsdf_e.location = (1100, 200)
bsdf_e.inputs['IOR'].default_value = 1.333

tex_coord = nodes.new('ShaderNodeTexCoord')
tex_coord.location = (-1700, 0)

mapping = nodes.new('ShaderNodeMapping')
mapping.location = (-1500, 0)
# Orient specifically onto the dense storm/cloud system
mapping.inputs['Scale'].default_value = (1.1, 1.1, 1.0)
mapping.inputs['Rotation'].default_value = (math.radians(35.0), math.radians(-10.0), math.radians(55.0))
links.new(tex_coord.outputs['UV'], mapping.inputs['Vector'])

# 8K Day Texture
day_img = bpy.data.images.load(os.path.abspath("textures/sss_earth_8k.jpg"))
day_node = nodes.new('ShaderNodeTexImage')
day_node.location = (-1200, 450)
day_node.image = day_img
links.new(mapping.outputs['Vector'], day_node.inputs['Vector'])

# 8K Cloud Texture
cloud_img = bpy.data.images.load(os.path.abspath("textures/sss_clouds_8k.jpg"))
cloud_node = nodes.new('ShaderNodeTexImage')
cloud_node.location = (-1200, 150)
cloud_node.image = cloud_img
links.new(mapping.outputs['Vector'], cloud_node.inputs['Vector'])

# Ocean Tint (Rich deep navy blue)
ocean_tint = nodes.new('ShaderNodeMixRGB')
ocean_tint.location = (-900, 450)
ocean_tint.blend_type = 'MULTIPLY'
ocean_tint.inputs['Fac'].default_value = 0.82
ocean_tint.inputs['Color2'].default_value = (0.02, 0.08, 0.28, 1.0)
links.new(day_node.outputs['Color'], ocean_tint.inputs['Color1'])

# Cloud density & contrast (Expanded white coverage)
cloud_ramp = nodes.new('ShaderNodeValToRGB')
cloud_ramp.location = (-900, 150)
cloud_ramp.color_ramp.elements[0].position = 0.02
cloud_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
cloud_ramp.color_ramp.elements[1].position = 0.35
cloud_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
links.new(cloud_node.outputs['Color'], cloud_ramp.inputs['Fac'])

# Procedural high-altitude cirrus wisps overlay
noise_cirrus = nodes.new('ShaderNodeTexNoise')
noise_cirrus.location = (-1200, -150)
noise_cirrus.inputs['Scale'].default_value = 45.0
noise_cirrus.inputs['Detail'].default_value = 6.0
noise_cirrus.inputs['Roughness'].default_value = 0.60
links.new(mapping.outputs['Vector'], noise_cirrus.inputs['Vector'])

cloud_combined = nodes.new('ShaderNodeMixRGB')
cloud_combined.location = (-650, 150)
cloud_combined.blend_type = 'SCREEN'
cloud_combined.inputs['Fac'].default_value = 0.35
links.new(cloud_ramp.outputs['Color'], cloud_combined.inputs['Color1'])
links.new(noise_cirrus.outputs['Color'], cloud_combined.inputs['Color2'])

# Cloud Shading: Sunlit tops vs Shadowed bases
cloud_color = nodes.new('ShaderNodeMixRGB')
cloud_color.location = (-400, 200)
cloud_color.blend_type = 'MIX'
cloud_color.inputs['Color1'].default_value = (0.62, 0.78, 0.95, 1.0) # Atmospheric blue in valley
cloud_color.inputs['Color2'].default_value = (1.18, 1.22, 1.28, 1.0) # Sunlit cloud top
links.new(cloud_combined.outputs['Color'], cloud_color.inputs['Fac'])

# Mix Ocean with Clouds
mix_surface = nodes.new('ShaderNodeMixRGB')
mix_surface.location = (-150, 350)
mix_surface.blend_type = 'MIX'
links.new(cloud_combined.outputs['Color'], mix_surface.inputs['Fac'])
links.new(ocean_tint.outputs['Color'], mix_surface.inputs['Color1'])
links.new(cloud_color.outputs['Color'], mix_surface.inputs['Color2'])

# Grazing Atmospheric Haze on Cloud Horizon
fresnel_haze = nodes.new('ShaderNodeFresnel')
fresnel_haze.location = (-400, 500)
fresnel_haze.inputs['IOR'].default_value = 1.035

haze_ramp = nodes.new('ShaderNodeValToRGB')
haze_ramp.location = (-150, 550)
haze_ramp.color_ramp.elements[0].position = 0.0
haze_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
haze_ramp.color_ramp.elements[1].position = 0.85
haze_ramp.color_ramp.elements[1].color = (0.20, 0.75, 1.0, 1.0) # Cyan atmospheric haze
links.new(fresnel_haze.outputs['Fac'], haze_ramp.inputs['Fac'])

mix_with_haze = nodes.new('ShaderNodeMixRGB')
mix_with_haze.location = (150, 350)
mix_with_haze.blend_type = 'ADD'
mix_with_haze.inputs['Fac'].default_value = 0.65
links.new(mix_surface.outputs['Color'], mix_with_haze.inputs['Color1'])
links.new(haze_ramp.outputs['Color'], mix_with_haze.inputs['Color2'])
links.new(mix_with_haze.outputs['Color'], bsdf_e.inputs['Base Color'])

# Roughness
rough_ramp = nodes.new('ShaderNodeValToRGB')
rough_ramp.location = (-150, 100)
rough_ramp.color_ramp.elements[0].position = 0.0
rough_ramp.color_ramp.elements[0].color = (0.04, 0.04, 0.04, 1.0)
rough_ramp.color_ramp.elements[1].position = 1.0
rough_ramp.color_ramp.elements[1].color = (0.85, 0.85, 0.85, 1.0)
links.new(cloud_combined.outputs['Color'], rough_ramp.inputs['Fac'])
links.new(rough_ramp.outputs['Color'], bsdf_e.inputs['Roughness'])

# 3D Normal Bump for Cloud Volume
bump_e = nodes.new('ShaderNodeBump')
bump_e.location = (700, 50)
bump_e.inputs['Strength'].default_value = 0.85
bump_e.inputs['Distance'].default_value = 0.20
links.new(cloud_combined.outputs['Color'], bump_e.inputs['Height'])
links.new(bump_e.outputs['Normal'], bsdf_e.inputs['Normal'])

# Atmospheric Rayleigh Scattering Emission (Radiant Cyan-Azure Halo)
fresnel_atmo = nodes.new('ShaderNodeFresnel')
fresnel_atmo.location = (200, -300)
fresnel_atmo.inputs['IOR'].default_value = 1.022

atmo_ramp = nodes.new('ShaderNodeValToRGB')
atmo_ramp.location = (500, -300)
atmo_ramp.color_ramp.elements[0].position = 0.0
atmo_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)

s1 = atmo_ramp.color_ramp.elements.new(0.30)
s1.color = (0.01, 0.18, 0.85, 1.0) # Deep Azure Blue

s2 = atmo_ramp.color_ramp.elements.new(0.70)
s2.color = (0.10, 0.78, 1.0, 1.0) # Radiant Cyan

atmo_ramp.color_ramp.elements[len(atmo_ramp.color_ramp.elements)-1].position = 0.98
atmo_ramp.color_ramp.elements[len(atmo_ramp.color_ramp.elements)-1].color = (0.92, 0.98, 1.0, 1.0) # Brilliant White-Cyan Rim

links.new(fresnel_atmo.outputs['Fac'], atmo_ramp.inputs['Fac'])

atmo_emission = nodes.new('ShaderNodeEmission')
atmo_emission.location = (850, -300)
atmo_emission.inputs['Strength'].default_value = 26.0
links.new(atmo_ramp.outputs['Color'], atmo_emission.inputs['Color'])

links.new(bsdf_e.outputs['BSDF'], add_shader.inputs[0])
links.new(atmo_emission.outputs['Emission'], add_shader.inputs[1])
links.new(add_shader.outputs['Shader'], out_e.inputs['Surface'])

# Spawn Earth Sphere (Radius = 380m, Centered for grand panoramic curvature)
bpy.ops.mesh.primitive_uv_sphere_add(
    segments=200,
    ring_count=120,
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
scene.render.filepath = os.path.abspath("test_perfect_earth.png")

print("Rendering Perfect Earth test...", flush=True)
bpy.ops.render.render(write_still=True)
print("Saved test_perfect_earth.png", flush=True)
