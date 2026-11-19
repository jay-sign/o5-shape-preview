import bpy
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

earth = bpy.data.objects.get("Planet_Earth")
if earth:
    bpy.data.objects.remove(earth, do_unlink=True)

col_space = bpy.data.collections.get("ENV_SPACE")

# -------------------------------------------------------------
# Dramatic Photorealistic Earth Shader (Matching Reference 100%)
# -------------------------------------------------------------
mat_earth = bpy.data.materials.new(name="Mat_Cinematic_Reference_Earth")
mat_earth.use_nodes = True
nodes = mat_earth.node_tree.nodes
links = mat_earth.node_tree.links
nodes.clear()

out_e = nodes.new('ShaderNodeOutputMaterial')
out_e.location = (1800, 0)

add_shader = nodes.new('ShaderNodeAddShader')
add_shader.location = (1500, 0)

# Surface BSDF
bsdf_e = nodes.new('ShaderNodeBsdfPrincipled')
bsdf_e.location = (1150, 200)
bsdf_e.inputs['IOR'].default_value = 1.333

tex_coord = nodes.new('ShaderNodeTexCoord')
tex_coord.location = (-1800, 0)

mapping = nodes.new('ShaderNodeMapping')
mapping.location = (-1600, 0)
mapping.inputs['Scale'].default_value = (1.5, 1.5, 1.0)
mapping.inputs['Rotation'].default_value = (math.radians(-10.0), math.radians(20.0), math.radians(210.0))
links.new(tex_coord.outputs['UV'], mapping.inputs['Vector'])

# 8K Day Texture
day_img = bpy.data.images.load(os.path.abspath("textures/sss_earth_8k.jpg"))
day_node = nodes.new('ShaderNodeTexImage')
day_node.location = (-1300, 450)
day_node.image = day_img
links.new(mapping.outputs['Vector'], day_node.inputs['Vector'])

# 8K Cloud Texture
cloud_img = bpy.data.images.load(os.path.abspath("textures/sss_clouds_8k.jpg"))
cloud_node = nodes.new('ShaderNodeTexImage')
cloud_node.location = (-1300, 150)
cloud_node.image = cloud_img
links.new(mapping.outputs['Vector'], cloud_node.inputs['Vector'])

# Ocean Tint (Cinematic Deep Space Navy #02091c)
ocean_tint = nodes.new('ShaderNodeMixRGB')
ocean_tint.location = (-950, 450)
ocean_tint.blend_type = 'MULTIPLY'
ocean_tint.inputs['Fac'].default_value = 0.92
ocean_tint.inputs['Color2'].default_value = (0.010, 0.045, 0.18, 1.0)
links.new(day_node.outputs['Color'], ocean_tint.inputs['Color1'])

# Cloud contrast & density
cloud_ramp = nodes.new('ShaderNodeValToRGB')
cloud_ramp.location = (-950, 150)
cloud_ramp.color_ramp.elements[0].position = 0.04
cloud_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
cloud_ramp.color_ramp.elements[1].position = 0.48
cloud_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
links.new(cloud_node.outputs['Color'], cloud_ramp.inputs['Fac'])

# Subtle procedural micro-cirrus
noise_micro = nodes.new('ShaderNodeTexNoise')
noise_micro.location = (-1300, -150)
noise_micro.inputs['Scale'].default_value = 120.0
noise_micro.inputs['Detail'].default_value = 8.0
noise_micro.inputs['Roughness'].default_value = 0.60
links.new(mapping.outputs['Vector'], noise_micro.inputs['Vector'])

cloud_detail = nodes.new('ShaderNodeMixRGB')
cloud_detail.location = (-700, 150)
cloud_detail.blend_type = 'OVERLAY'
cloud_detail.inputs['Fac'].default_value = 0.30
links.new(cloud_ramp.outputs['Color'], cloud_detail.inputs['Color1'])
links.new(noise_micro.outputs['Color'], cloud_detail.inputs['Color2'])

# Cloud Shading: Moody deep blue shadows vs bright cool-white sunlit crests
cloud_color = nodes.new('ShaderNodeMixRGB')
cloud_color.location = (-450, 200)
cloud_color.blend_type = 'MIX'
cloud_color.inputs['Color1'].default_value = (0.08, 0.22, 0.55, 1.0) # Deep atmospheric indigo shadow
cloud_color.inputs['Color2'].default_value = (1.10, 1.15, 1.22, 1.0) # Sunlit cloud top
links.new(cloud_detail.outputs['Color'], cloud_color.inputs['Fac'])

# Mix Ocean with Clouds
mix_surface = nodes.new('ShaderNodeMixRGB')
mix_surface.location = (-200, 350)
mix_surface.blend_type = 'MIX'
links.new(cloud_ramp.outputs['Color'], mix_surface.inputs['Fac'])
links.new(ocean_tint.outputs['Color'], mix_surface.inputs['Color1'])
links.new(cloud_color.outputs['Color'], mix_surface.inputs['Color2'])
links.new(mix_surface.outputs['Color'], bsdf_e.inputs['Base Color'])

# Roughness
rough_ramp = nodes.new('ShaderNodeValToRGB')
rough_ramp.location = (-200, 100)
rough_ramp.color_ramp.elements[0].position = 0.0
rough_ramp.color_ramp.elements[0].color = (0.04, 0.04, 0.04, 1.0)
rough_ramp.color_ramp.elements[1].position = 1.0
rough_ramp.color_ramp.elements[1].color = (0.85, 0.85, 0.85, 1.0)
links.new(cloud_ramp.outputs['Color'], rough_ramp.inputs['Fac'])
links.new(rough_ramp.outputs['Color'], bsdf_e.inputs['Roughness'])

# 3D Normal Bump for Cloud Billows
bump_e = nodes.new('ShaderNodeBump')
bump_e.location = (650, 50)
bump_e.inputs['Strength'].default_value = 1.10
bump_e.inputs['Distance'].default_value = 0.25
links.new(cloud_detail.outputs['Color'], bump_e.inputs['Height'])
links.new(bump_e.outputs['Normal'], bsdf_e.inputs['Normal'])

# Atmospheric Rayleigh Scattering Fringe (Luminous Cyan & Royal Azure Halo)
fresnel_atmo = nodes.new('ShaderNodeFresnel')
fresnel_atmo.location = (200, -300)
fresnel_atmo.inputs['IOR'].default_value = 1.035

atmo_ramp = nodes.new('ShaderNodeValToRGB')
atmo_ramp.location = (500, -300)
atmo_ramp.color_ramp.elements[0].position = 0.0
atmo_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)

s1 = atmo_ramp.color_ramp.elements.new(0.35)
s1.color = (0.01, 0.18, 0.85, 1.0) # Deep Azure Blue

s2 = atmo_ramp.color_ramp.elements.new(0.70)
s2.color = (0.10, 0.78, 1.0, 1.0) # Electric Cyan

atmo_ramp.color_ramp.elements[len(atmo_ramp.color_ramp.elements)-1].position = 0.98
atmo_ramp.color_ramp.elements[len(atmo_ramp.color_ramp.elements)-1].color = (0.90, 0.98, 1.0, 1.0) # Brilliant White-Cyan Rim

links.new(fresnel_atmo.outputs['Fac'], atmo_ramp.inputs['Fac'])

atmo_emission = nodes.new('ShaderNodeEmission')
atmo_emission.location = (850, -300)
atmo_emission.inputs['Strength'].default_value = 32.0
links.new(atmo_ramp.outputs['Color'], atmo_emission.inputs['Color'])

links.new(bsdf_e.outputs['BSDF'], add_shader.inputs[0])
links.new(atmo_emission.outputs['Emission'], add_shader.inputs[1])
links.new(add_shader.outputs['Shader'], out_e.inputs['Surface'])

# -------------------------------------------------------------
# Earth Mesh Placement: Exact Horizon Curvature
# -------------------------------------------------------------
bpy.ops.mesh.primitive_uv_sphere_add(
    segments=180,
    ring_count=100,
    radius=80.0,
    location=(-68.0, 12.0, -58.0)
)
earth = bpy.context.active_object
earth.name = "Planet_Earth"
col_space.objects.link(earth)
bpy.context.scene.collection.objects.unlink(earth)
earth.data.materials.append(mat_earth)
for poly in earth.data.polygons:
    poly.use_smooth = True
    
earth.rotation_euler = (math.radians(12.0), math.radians(-10.0), math.radians(145.0))

# Sun Key Light (Grazing solar terminator across cloud deck)
sun_obj = bpy.data.objects.get("Sun_Key_Obj")
if sun_obj:
    sun_obj.rotation_euler = (math.radians(-22.0), math.radians(35.0), math.radians(-50.0))
    sun_obj.data.energy = 8.5

# Interior Color Grading adjustments
scene = bpy.context.scene
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - High Contrast'
scene.view_settings.exposure = -0.30

# Render snapshot
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 16
scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.filepath = os.path.abspath("test_cinematic_earth.png")

print("Rendering Cinematic Earth test...", flush=True)
bpy.ops.render.render(write_still=True)
print("Saved test_cinematic_earth.png", flush=True)
