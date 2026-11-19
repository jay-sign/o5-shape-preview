import bpy
import bmesh
import math
import os
from mathutils import Vector, Matrix, Euler

def build_complete_master_scene():
    print("Building Photorealistic Master Orbital Scene...", flush=True)
    
    # -------------------------------------------------------------
    # 0. INITIALIZE & CLEANUP
    # -------------------------------------------------------------
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for block in bpy.data.meshes: bpy.data.meshes.remove(block)
    for block in bpy.data.materials: bpy.data.materials.remove(block)
    for block in bpy.data.textures: bpy.data.textures.remove(block)
    for block in bpy.data.images: bpy.data.images.remove(block)
    for block in bpy.data.lights: bpy.data.lights.remove(block)
    for block in bpy.data.cameras: bpy.data.cameras.remove(block)
    for block in bpy.data.collections: bpy.data.collections.remove(block)
    
    col_arch = bpy.data.collections.new("ENV_ARCHITECTURE")
    col_lights = bpy.data.collections.new("ENV_LIGHTING")
    col_space = bpy.data.collections.new("ENV_SPACE")
    bpy.context.scene.collection.children.link(col_arch)
    bpy.context.scene.collection.children.link(col_lights)
    bpy.context.scene.collection.children.link(col_space)
    
    # -------------------------------------------------------------
    # 1. WORLD & DEEP SPACE ENVIRONMENT
    # -------------------------------------------------------------
    world = bpy.data.worlds.new(name="Space_World")
    world.use_nodes = True
    wnodes = world.node_tree.nodes
    wlinks = world.node_tree.links
    wnodes.clear()
    
    w_out = wnodes.new('ShaderNodeOutputWorld')
    w_out.location = (600, 0)
    w_bg = wnodes.new('ShaderNodeBackground')
    w_bg.location = (300, 0)
    
    stars_path = os.path.abspath("textures/sss_stars_8k.jpg")
    if os.path.exists(stars_path):
        stars_img = bpy.data.images.load(stars_path)
        stars_node = wnodes.new('ShaderNodeTexEnvironment')
        stars_node.location = (-200, 0)
        stars_node.image = stars_img
        
        w_mult = wnodes.new('ShaderNodeMixRGB')
        w_mult.location = (50, 0)
        w_mult.blend_type = 'MULTIPLY'
        w_mult.inputs['Fac'].default_value = 1.0
        w_mult.inputs['Color2'].default_value = (0.35, 0.40, 0.55, 1.0)
        wlinks.new(stars_node.outputs['Color'], w_mult.inputs['Color1'])
        
        w_bg.inputs['Strength'].default_value = 1.2
        wlinks.new(w_mult.outputs['Color'], w_bg.inputs['Color'])
    else:
        w_bg.inputs['Color'].default_value = (0.0003, 0.0006, 0.0015, 1.0)
        w_bg.inputs['Strength'].default_value = 1.0
        
    wlinks.new(w_bg.outputs['Background'], w_out.inputs['Surface'])
    bpy.context.scene.world = world

    # -------------------------------------------------------------
    # 2. PBR MATERIALS
    # -------------------------------------------------------------
    # A. Wall Panels Material (Satin PVDF off-white with smooth clearcoat)
    mat_wall = bpy.data.materials.new(name="Mat_PVDF_Wall_Panels")
    mat_wall.use_nodes = True
    n = mat_wall.node_tree.nodes
    l = mat_wall.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    bsdf_w = n.new('ShaderNodeBsdfPrincipled')
    bsdf_w.inputs['Base Color'].default_value = (0.54, 0.57, 0.61, 1.0)
    bsdf_w.inputs['Roughness'].default_value = 0.15
    bsdf_w.inputs['Metallic'].default_value = 0.0
    bsdf_w.inputs['IOR'].default_value = 1.50
    if 'Coat Weight' in bsdf_w.inputs:
        bsdf_w.inputs['Coat Weight'].default_value = 0.65
        bsdf_w.inputs['Coat Roughness'].default_value = 0.04
    elif 'Clearcoat' in bsdf_w.inputs:
        bsdf_w.inputs['Clearcoat'].default_value = 0.65
        bsdf_w.inputs['Clearcoat Roughness'].default_value = 0.04
        
    # Subtle panel micro-texture
    tex_w = n.new('ShaderNodeTexCoord')
    noise_w = n.new('ShaderNodeTexNoise')
    noise_w.inputs['Scale'].default_value = 180.0
    noise_w.inputs['Detail'].default_value = 4.0
    noise_w.inputs['Roughness'].default_value = 0.5
    l.new(tex_w.outputs['Object'], noise_w.inputs['Vector'])
    bump_w = n.new('ShaderNodeBump')
    bump_w.inputs['Strength'].default_value = 0.008
    bump_w.inputs['Distance'].default_value = 0.002
    l.new(noise_w.outputs['Fac'], bump_w.inputs['Height'])
    l.new(bump_w.outputs['Normal'], bsdf_w.inputs['Normal'])
    
    l.new(bsdf_w.outputs['BSDF'], out.inputs['Surface'])

    # B. Ceiling Material (Slate Grey, shaded & recessed)
    mat_ceiling = bpy.data.materials.new(name="Mat_Ceiling_Slate")
    mat_ceiling.use_nodes = True
    n = mat_ceiling.node_tree.nodes
    l = mat_ceiling.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    bsdf_c = n.new('ShaderNodeBsdfPrincipled')
    bsdf_c.inputs['Base Color'].default_value = (0.18, 0.22, 0.26, 1.0)
    bsdf_c.inputs['Roughness'].default_value = 0.42
    bsdf_c.inputs['Metallic'].default_value = 0.02
    bsdf_c.inputs['IOR'].default_value = 1.50
    l.new(bsdf_c.outputs['BSDF'], out.inputs['Surface'])

    # C. Epoxy Deck Material (Medium Slate Grey with Dual-Zone Buffed Sheen)
    mat_floor = bpy.data.materials.new(name="Mat_Epoxy_Floor_Deck")
    mat_floor.use_nodes = True
    n = mat_floor.node_tree.nodes
    l = mat_floor.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    bsdf_f = n.new('ShaderNodeBsdfPrincipled')
    bsdf_f.inputs['Base Color'].default_value = (0.28, 0.32, 0.36, 1.0)
    bsdf_f.inputs['Roughness'].default_value = 0.20
    bsdf_f.inputs['Metallic'].default_value = 0.01
    bsdf_f.inputs['IOR'].default_value = 1.52
    if 'Coat Weight' in bsdf_f.inputs:
        bsdf_f.inputs['Coat Weight'].default_value = 0.55
        bsdf_f.inputs['Coat Roughness'].default_value = 0.06
    elif 'Clearcoat' in bsdf_f.inputs:
        bsdf_f.inputs['Clearcoat'].default_value = 0.55
        bsdf_f.inputs['Clearcoat Roughness'].default_value = 0.06
        
    tex_f = n.new('ShaderNodeTexCoord')
    noise_f = n.new('ShaderNodeTexNoise')
    noise_f.inputs['Scale'].default_value = 75.0
    noise_f.inputs['Detail'].default_value = 4.0
    noise_f.inputs['Roughness'].default_value = 0.65
    l.new(tex_f.outputs['Object'], noise_f.inputs['Vector'])
    
    bump_f = n.new('ShaderNodeBump')
    bump_f.inputs['Strength'].default_value = 0.010
    bump_f.inputs['Distance'].default_value = 0.004
    l.new(noise_f.outputs['Fac'], bump_f.inputs['Height'])
    l.new(bump_f.outputs['Normal'], bsdf_f.inputs['Normal'])
    
    l.new(bsdf_f.outputs['BSDF'], out.inputs['Surface'])

    # D. Safety Copper Trim (Vivid Anodized Copper/Orange)
    mat_copper = bpy.data.materials.new(name="Mat_Safety_Copper_Trim")
    mat_copper.use_nodes = True
    n = mat_copper.node_tree.nodes
    l = mat_copper.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    bsdf_cp = n.new('ShaderNodeBsdfPrincipled')
    bsdf_cp.inputs['Base Color'].default_value = (0.88, 0.24, 0.03, 1.0)
    bsdf_cp.inputs['Metallic'].default_value = 0.88
    bsdf_cp.inputs['Roughness'].default_value = 0.22
    l.new(bsdf_cp.outputs['BSDF'], out.inputs['Surface'])

    # E. Dark Rubber Gaskets / Recessed Frame Joints
    mat_rubber = bpy.data.materials.new(name="Mat_Dark_Rubber_Gasket")
    mat_rubber.use_nodes = True
    n = mat_rubber.node_tree.nodes
    l = mat_rubber.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    bsdf_rb = n.new('ShaderNodeBsdfPrincipled')
    bsdf_rb.inputs['Base Color'].default_value = (0.015, 0.015, 0.02, 1.0)
    bsdf_rb.inputs['Roughness'].default_value = 0.60
    l.new(bsdf_rb.outputs['BSDF'], out.inputs['Surface'])

    # F. Brushed Titanium / Viewport Collar
    mat_titanium = bpy.data.materials.new(name="Mat_Brushed_Titanium")
    mat_titanium.use_nodes = True
    n = mat_titanium.node_tree.nodes
    l = mat_titanium.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    bsdf_ti = n.new('ShaderNodeBsdfPrincipled')
    bsdf_ti.inputs['Base Color'].default_value = (0.45, 0.49, 0.53, 1.0)
    bsdf_ti.inputs['Metallic'].default_value = 0.85
    bsdf_ti.inputs['Roughness'].default_value = 0.25
    l.new(bsdf_ti.outputs['BSDF'], out.inputs['Surface'])

    # G. Fused Silica Window Glass
    mat_glass = bpy.data.materials.new(name="Mat_Fused_Silica_Glass")
    mat_glass.use_nodes = True
    n = mat_glass.node_tree.nodes
    l = mat_glass.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    
    light_path = n.new('ShaderNodeLightPath')
    mix_shadow = n.new('ShaderNodeMixShader')
    transp_pure = n.new('ShaderNodeBsdfTransparent')
    transp_pure.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
    
    mix_glass = n.new('ShaderNodeMixShader')
    fresnel = n.new('ShaderNodeFresnel')
    fresnel.inputs['IOR'].default_value = 1.458
    
    transp_view = n.new('ShaderNodeBsdfTransparent')
    transp_view.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
    
    glossy = n.new('ShaderNodeBsdfGlossy')
    glossy.inputs['Color'].default_value = (0.92, 0.96, 1.0, 1.0)
    glossy.inputs['Roughness'].default_value = 0.002
    
    math_mult = n.new('ShaderNodeMath')
    math_mult.operation = 'MULTIPLY'
    math_mult.inputs[1].default_value = 0.05
    l.new(fresnel.outputs['Fac'], math_mult.inputs[0])
    
    l.new(math_mult.outputs['Value'], mix_glass.inputs['Fac'])
    l.new(transp_view.outputs['BSDF'], mix_glass.inputs[1])
    l.new(glossy.outputs['BSDF'], mix_glass.inputs[2])
    
    l.new(light_path.outputs['Is Shadow Ray'], mix_shadow.inputs['Fac'])
    l.new(mix_glass.outputs['Shader'], mix_shadow.inputs[1])
    l.new(transp_pure.outputs['BSDF'], mix_shadow.inputs[2])
    
    l.new(mix_shadow.outputs['Shader'], out.inputs['Surface'])

    # H. LED Diffuser (Clean Aerospace 6000K Emissive)
    mat_led = bpy.data.materials.new(name="Mat_LED_Diffuser")
    mat_led.use_nodes = True
    n = mat_led.node_tree.nodes
    l = mat_led.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    em = n.new('ShaderNodeEmission')
    em.inputs['Color'].default_value = (0.94, 0.97, 1.00, 1.0)
    em.inputs['Strength'].default_value = 24.0
    l.new(em.outputs['Emission'], out.inputs['Surface'])

    # I. Master Photorealistic Earth Shader (Immense Cloud Scale & Rayleigh Glow)
    mat_earth = bpy.data.materials.new(name="Mat_Orbital_Earth_Master")
    mat_earth.use_nodes = True
    nodes = mat_earth.node_tree.nodes
    links = mat_earth.node_tree.links
    nodes.clear()

    out_e = nodes.new('ShaderNodeOutputMaterial')
    out_e.location = (1700, 0)

    add_shader = nodes.new('ShaderNodeAddShader')
    add_shader.location = (1450, 0)

    bsdf_e = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf_e.location = (1100, 200)
    bsdf_e.inputs['IOR'].default_value = 1.333

    tex_coord = nodes.new('ShaderNodeTexCoord')
    tex_coord.location = (-1700, 0)

    mapping = nodes.new('ShaderNodeMapping')
    mapping.location = (-1500, 0)
    # Fine scale for massive cloud system detail
    mapping.inputs['Scale'].default_value = (2.8, 2.8, 1.0)
    mapping.inputs['Rotation'].default_value = (math.radians(28.0), math.radians(-12.0), math.radians(65.0))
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

    # Ocean Tint
    ocean_tint = nodes.new('ShaderNodeMixRGB')
    ocean_tint.location = (-900, 450)
    ocean_tint.blend_type = 'MULTIPLY'
    ocean_tint.inputs['Fac'].default_value = 0.85
    ocean_tint.inputs['Color2'].default_value = (0.018, 0.07, 0.25, 1.0)
    links.new(day_node.outputs['Color'], ocean_tint.inputs['Color1'])

    # Cloud density & contrast
    cloud_ramp = nodes.new('ShaderNodeValToRGB')
    cloud_ramp.location = (-900, 150)
    cloud_ramp.color_ramp.elements[0].position = 0.03
    cloud_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    cloud_ramp.color_ramp.elements[1].position = 0.40
    cloud_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    links.new(cloud_node.outputs['Color'], cloud_ramp.inputs['Fac'])

    # Procedural multi-frequency micro-cirrus & cumulus billows
    noise_cloud_micro = nodes.new('ShaderNodeTexNoise')
    noise_cloud_micro.location = (-1200, -150)
    noise_cloud_micro.inputs['Scale'].default_value = 80.0
    noise_cloud_micro.inputs['Detail'].default_value = 8.0
    noise_cloud_micro.inputs['Roughness'].default_value = 0.60
    links.new(mapping.outputs['Vector'], noise_cloud_micro.inputs['Vector'])

    cloud_combined = nodes.new('ShaderNodeMixRGB')
    cloud_combined.location = (-650, 150)
    cloud_combined.blend_type = 'SCREEN'
    cloud_combined.inputs['Fac'].default_value = 0.35
    links.new(cloud_ramp.outputs['Color'], cloud_combined.inputs['Color1'])
    links.new(noise_cloud_micro.outputs['Color'], cloud_combined.inputs['Color2'])

    # Realistic cloud two-tone lighting
    cloud_color = nodes.new('ShaderNodeMixRGB')
    cloud_color.location = (-400, 200)
    cloud_color.blend_type = 'MIX'
    cloud_color.inputs['Color1'].default_value = (0.60, 0.76, 0.94, 1.0) # Atmospheric blue in valley shadows
    cloud_color.inputs['Color2'].default_value = (1.18, 1.22, 1.28, 1.0) # Brilliant sunlit cloud tops
    links.new(cloud_combined.outputs['Color'], cloud_color.inputs['Fac'])

    # Mix Ocean with Clouds
    mix_surface = nodes.new('ShaderNodeMixRGB')
    mix_surface.location = (-150, 350)
    mix_surface.blend_type = 'MIX'
    links.new(cloud_combined.outputs['Color'], mix_surface.inputs['Fac'])
    links.new(ocean_tint.outputs['Color'], mix_surface.inputs['Color1'])
    links.new(cloud_color.outputs['Color'], mix_surface.inputs['Color2'])

    # Grazing Atmospheric Rayleigh Scattering Haze on Horizon
    fresnel_haze = nodes.new('ShaderNodeFresnel')
    fresnel_haze.location = (-400, 500)
    fresnel_haze.inputs['IOR'].default_value = 1.030

    haze_ramp = nodes.new('ShaderNodeValToRGB')
    haze_ramp.location = (-150, 550)
    haze_ramp.color_ramp.elements[0].position = 0.0
    haze_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    haze_ramp.color_ramp.elements[1].position = 0.85
    haze_ramp.color_ramp.elements[1].color = (0.22, 0.76, 1.0, 1.0)
    links.new(fresnel_haze.outputs['Fac'], haze_ramp.inputs['Fac'])

    mix_with_haze = nodes.new('ShaderNodeMixRGB')
    mix_with_haze.location = (150, 350)
    mix_with_haze.blend_type = 'ADD'
    mix_with_haze.inputs['Fac'].default_value = 0.70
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
    bump_e.inputs['Strength'].default_value = 0.90
    bump_e.inputs['Distance'].default_value = 0.22
    links.new(cloud_combined.outputs['Color'], bump_e.inputs['Height'])
    links.new(bump_e.outputs['Normal'], bsdf_e.inputs['Normal'])

    # Atmospheric Rayleigh Scattering Emission (Radiant Cyan-Azure Rim)
    fresnel_atmo = nodes.new('ShaderNodeFresnel')
    fresnel_atmo.location = (200, -300)
    fresnel_atmo.inputs['IOR'].default_value = 1.020

    atmo_ramp = nodes.new('ShaderNodeValToRGB')
    atmo_ramp.location = (500, -300)
    atmo_ramp.color_ramp.elements[0].position = 0.0
    atmo_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)

    s1 = atmo_ramp.color_ramp.elements.new(0.32)
    s1.color = (0.01, 0.18, 0.85, 1.0) # Deep Azure Blue

    s2 = atmo_ramp.color_ramp.elements.new(0.68)
    s2.color = (0.12, 0.78, 1.0, 1.0) # Radiant Electric Cyan

    atmo_ramp.color_ramp.elements[len(atmo_ramp.color_ramp.elements)-1].position = 0.98
    atmo_ramp.color_ramp.elements[len(atmo_ramp.color_ramp.elements)-1].color = (0.92, 0.98, 1.0, 1.0) # Brilliant White-Cyan Rim

    links.new(fresnel_atmo.outputs['Fac'], atmo_ramp.inputs['Fac'])

    atmo_emission = nodes.new('ShaderNodeEmission')
    atmo_emission.location = (850, -300)
    atmo_emission.inputs['Strength'].default_value = 28.0
    links.new(atmo_ramp.outputs['Color'], atmo_emission.inputs['Color'])

    links.new(bsdf_e.outputs['BSDF'], add_shader.inputs[0])
    links.new(atmo_emission.outputs['Emission'], add_shader.inputs[1])
    links.new(add_shader.outputs['Shader'], out_e.inputs['Surface'])

    # -------------------------------------------------------------
    # 3. WATERTIGHT CORRIDOR GEOMETRY & ARCHITECTURE
    # -------------------------------------------------------------
    # Cross-section profile from Port Baseboard to Starboard Baseboard:
    full_profile = [
        (-1.85, 0.00), # 0: Port Baseboard bottom
        (-2.35, 0.68), # 1: Port Slanted Kicker top
        (-2.55, 0.68), # 2: Port Lean Rail outer
        (-2.55, 0.76), # 3: Port Window Sill bottom
        (-3.35, 2.75), # 4: Port Window Top lintel
        (-2.40, 3.10), # 5: Port Ceiling Cove
        (-1.50, 3.30), # 6: Port Vault Left
        (-0.60, 3.42), # 7: Port Vault Mid
        ( 0.00, 3.45), # 8: Ceiling Apex
        ( 0.60, 3.32), # 9: Starboard Spine Lip Left
        ( 0.65, 3.38), # 10: Starboard Light Slot Left
        ( 0.86, 3.36), # 11: Starboard Light Slot Right
        ( 0.90, 3.28), # 12: Starboard Spine Lip Right
        ( 1.28, 2.95), # 13: Starboard Ceiling Slope
        ( 1.52, 2.62), # 14: Starboard Shoulder
        ( 1.58, 2.30), # 15: Starboard Upper Panel Top
        ( 1.58, 1.365),# 16: Starboard Shadow Gap Top
        ( 1.61, 1.365),# 17: Starboard Shadow Gap Inset Top
        ( 1.61, 1.34), # 18: Starboard Shadow Gap Inset Bottom
        ( 1.58, 1.34), # 19: Starboard Shadow Gap Bottom
        ( 1.58, 0.38), # 20: Starboard Lower Panel Bottom
        ( 1.68, 0.00), # 21: Starboard Baseboard Bottom
    ]

    # Clean longitudinal slicing along Y: from Y = -16.0 to Y = +11.5
    y_cuts = [-16.0, -13.5, -11.0, -8.0, -5.5, -3.0, -0.5, 2.0, 4.5, 7.0, 9.5, 11.5]

    # Floor Deck (Watertight fit from X=-1.85 to X=1.68, Y=-16.0 to Y=11.5)
    bm_fl = bmesh.new()
    vf1 = bm_fl.verts.new((-1.85, -16.0, 0.0))
    vf2 = bm_fl.verts.new(( 1.68, -16.0, 0.0))
    vf3 = bm_fl.verts.new(( 1.68,  11.5, 0.0))
    vf4 = bm_fl.verts.new((-1.85,  11.5, 0.0))
    bm_fl.faces.new([vf1, vf2, vf3, vf4])
    
    mesh_fl = bpy.data.meshes.new("Mesh_Floor")
    bm_fl.to_mesh(mesh_fl)
    bm_fl.free()
    floor_obj = bpy.data.objects.new("Floor_Deck", mesh_fl)
    col_arch.objects.link(floor_obj)
    floor_obj.data.materials.append(mat_floor)

    # Port Safety Copper Strip at X = -1.845 along floor base
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-1.845, -2.25, 0.010))
    p_strip = bpy.context.active_object
    p_strip.name = "Safety_Strip_Port"
    p_strip.scale = (0.015, 27.5, 0.020)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    col_arch.objects.link(p_strip)
    bpy.context.scene.collection.objects.unlink(p_strip)
    p_strip.data.materials.append(mat_copper)

    # Starboard Wall & Vaulted Ceiling Shell
    stbd_ceil_indices = list(range(4, 22))
    bm_main = bmesh.new()
    
    grid_main = []
    for y in y_cuts:
        row = []
        for idx in stbd_ceil_indices:
            x, z = full_profile[idx]
            v = bm_main.verts.new((x, y, z))
            row.append(v)
        grid_main.append(row)
        
    for j in range(len(y_cuts) - 1):
        for i in range(len(stbd_ceil_indices) - 1):
            v1 = grid_main[j][i]
            v2 = grid_main[j][i+1]
            v3 = grid_main[j+1][i+1]
            v4 = grid_main[j+1][i]
            bm_main.faces.new([v1, v2, v3, v4])
            
    mesh_main = bpy.data.meshes.new("Mesh_Corridor_Ceiling_Wall")
    bm_main.to_mesh(mesh_main)
    bm_main.free()
    
    obj_main = bpy.data.objects.new("Corridor_Ceiling_Starboard", mesh_main)
    col_arch.objects.link(obj_main)
    obj_main.data.materials.append(mat_wall)    # Slot 0: Wall
    obj_main.data.materials.append(mat_ceiling) # Slot 1: Ceiling
    
    for p_idx, poly in enumerate(obj_main.data.polygons):
        poly.use_smooth = True
        seg_i = p_idx % (len(stbd_ceil_indices) - 1)
        prof_idx = stbd_ceil_indices[seg_i]
        if 4 <= prof_idx <= 12:
            poly.material_index = 1 # Ceiling Slate
        else:
            poly.material_index = 0 # Wall PVDF
            
    mod_es = obj_main.modifiers.new(name="EdgeSplit", type='EDGE_SPLIT')
    mod_es.split_angle = math.radians(30.0)

    # Port Lower Sill (Indices 0 to 3 in full_profile)
    port_sill_indices = [0, 1, 2, 3]
    bm_sill = bmesh.new()
    grid_sill = []
    for y in y_cuts:
        row = []
        for idx in port_sill_indices:
            x, z = full_profile[idx]
            v = bm_sill.verts.new((x, y, z))
            row.append(v)
        grid_sill.append(row)
        
    for j in range(len(y_cuts) - 1):
        for i in range(len(port_sill_indices) - 1):
            v1 = grid_sill[j][i]
            v2 = grid_sill[j][i+1]
            v3 = grid_sill[j+1][i+1]
            v4 = grid_sill[j+1][i]
            bm_sill.faces.new([v1, v2, v3, v4])
            
    mesh_sill = bpy.data.meshes.new("Mesh_Port_Sill")
    bm_sill.to_mesh(mesh_sill)
    bm_sill.free()
    
    obj_sill = bpy.data.objects.new("Port_Lower_Sill", mesh_sill)
    col_arch.objects.link(obj_sill)
    obj_sill.data.materials.append(mat_wall)
    for poly in obj_sill.data.polygons:
        poly.use_smooth = True
    mod_es_sill = obj_sill.modifiers.new(name="EdgeSplit", type='EDGE_SPLIT')
    mod_es_sill.split_angle = math.radians(30.0)

    # Port Window Wall Structure & Cutouts
    def get_window_x(z):
        t = (z - 0.76) / (2.75 - 0.76)
        return -2.55 + t * (-3.35 - (-2.55))

    window_bays = [
        (-13.5, -1.5), # Bay 1
        (-0.9,   2.5), # Bay 2
        ( 3.0,   6.0), # Bay 3
        ( 6.5,   9.5), # Bay 4
    ]
    
    mullion_defs = [
        (-16.0, -13.5),
        (-1.5,   -0.9), # Mullion 1
        ( 2.5,    3.0), # Mullion 2
        ( 6.0,    6.5), # Mullion 3
        ( 9.5,   11.5), # Aft Mullion (Solid closure meeting Aft Bulkhead)
    ]
    
    bm_wall = bmesh.new()
    for my1, my2 in mullion_defs:
        v1 = bm_wall.verts.new((get_window_x(0.76), my1, 0.76))
        v2 = bm_wall.verts.new((get_window_x(0.76), my2, 0.76))
        v3 = bm_wall.verts.new((get_window_x(2.75), my2, 2.75))
        v4 = bm_wall.verts.new((get_window_x(2.75), my1, 2.75))
        bm_wall.faces.new([v1, v2, v3, v4])
        
    for wy1, wy2 in window_bays:
        vb1 = bm_wall.verts.new((get_window_x(0.76), wy1, 0.76))
        vb2 = bm_wall.verts.new((get_window_x(0.76), wy2, 0.76))
        vb3 = bm_wall.verts.new((get_window_x(0.86), wy2, 0.86))
        vb4 = bm_wall.verts.new((get_window_x(0.86), wy1, 0.86))
        bm_wall.faces.new([vb1, vb2, vb3, vb4])
        
        vt1 = bm_wall.verts.new((get_window_x(2.65), wy1, 2.65))
        vt2 = bm_wall.verts.new((get_window_x(2.65), wy2, 2.65))
        vt3 = bm_wall.verts.new((get_window_x(2.75), wy2, 2.75))
        vt4 = bm_wall.verts.new((get_window_x(2.75), wy1, 2.75))
        bm_wall.faces.new([vt1, vt2, vt3, vt4])
        
    mesh_wall = bpy.data.meshes.new("Mesh_Port_Wall_Solid")
    bm_wall.to_mesh(mesh_wall)
    bm_wall.free()
    
    obj_wall = bpy.data.objects.new("Port_Window_Wall_Structure", mesh_wall)
    col_arch.objects.link(obj_wall)
    obj_wall.data.materials.append(mat_wall)
    for poly in obj_wall.data.polygons:
        poly.use_smooth = True
    mod_w_es = obj_wall.modifiers.new(name="EdgeSplit", type='EDGE_SPLIT')
    mod_w_es.split_angle = math.radians(30.0)

    # 4 Beveled Window Units (Opening + Frame + Dark Gasket + Glass)
    for idx, (wy1, wy2) in enumerate(window_bays):
        y_min = wy1 + 0.12
        y_max = wy2 - 0.12
        z_min = 0.86
        z_max = 2.65
        r_corner = 0.36
        num_corner = 12
        
        pts_2d = []
        for i in range(num_corner + 1):
            th = -math.pi/2 + (math.pi/2)*(i/num_corner)
            pts_2d.append((y_max - r_corner + r_corner*math.cos(th), z_min + r_corner + r_corner*math.sin(th)))
        for i in range(num_corner + 1):
            th = 0 + (math.pi/2)*(i/num_corner)
            pts_2d.append((y_max - r_corner + r_corner*math.cos(th), z_max - r_corner + r_corner*math.sin(th)))
        for i in range(num_corner + 1):
            th = math.pi/2 + (math.pi/2)*(i/num_corner)
            pts_2d.append((y_min + r_corner + r_corner*math.cos(th), z_max - r_corner + r_corner*math.sin(th)))
        for i in range(num_corner + 1):
            th = math.pi + (math.pi/2)*(i/num_corner)
            pts_2d.append((y_min + r_corner + r_corner*math.cos(th), z_min + r_corner + r_corner*math.sin(th)))
            
        N = len(pts_2d)
        bm_w = bmesh.new()
        
        mid_y = (y_min + y_max) * 0.5
        mid_z = (z_min + z_max) * 0.5
        
        ring0 = [bm_w.verts.new((get_window_x(pz), py, pz)) for py, pz in pts_2d]
        ring1 = []
        ring2 = []
        ring3 = []
        
        for py, pz in pts_2d:
            px = get_window_x(pz)
            dy = py - mid_y
            dz = pz - mid_z
            dlen = math.sqrt(dy*dy + dz*dz)
            uy = dy / dlen
            uz = dz / dlen
            
            b_x = px - 0.08 * 0.928
            b_y = py - uy * 0.08
            b_z = pz - 0.08 * 0.372
            ring1.append(bm_w.verts.new((b_x, b_y, b_z)))
            
            g_x = b_x - 0.03 * 0.928
            g_y = b_y - uy * 0.02
            g_z = b_z - 0.03 * 0.372
            ring2.append(bm_w.verts.new((g_x, g_y, g_z)))
            
            gl_x = g_x - 0.02 * 0.928
            gl_y = g_y - uy * 0.01
            gl_z = g_z - 0.02 * 0.372
            ring3.append(bm_w.verts.new((gl_x, gl_y, gl_z)))
            
        for i in range(N):
            ni = (i + 1) % N
            bm_w.faces.new([ring0[i], ring0[ni], ring1[ni], ring1[i]])
            
        for i in range(N):
            ni = (i + 1) % N
            bm_w.faces.new([ring1[i], ring1[ni], ring2[ni], ring2[i]])
            
        for i in range(N):
            ni = (i + 1) % N
            bm_w.faces.new([ring2[i], ring2[ni], ring3[ni], ring3[i]])
            
        v_gl_center = bm_w.verts.new((
            get_window_x(mid_z) - 0.13 * 0.928,
            mid_y,
            mid_z - 0.13 * 0.372
        ))
        for i in range(N):
            ni = (i + 1) % N
            bm_w.faces.new([ring3[i], ring3[ni], v_gl_center])
            
        mesh_w = bpy.data.meshes.new(f"Mesh_Window_Frame_{idx+1}")
        bm_w.to_mesh(mesh_w)
        bm_w.free()
        
        obj_w = bpy.data.objects.new(f"Window_Frame_{idx+1}", mesh_w)
        col_arch.objects.link(obj_w)
        obj_w.data.materials.append(mat_wall)   # 0: Wall Frame
        obj_w.data.materials.append(mat_rubber) # 1: Rubber Gasket
        obj_w.data.materials.append(mat_glass)  # 2: Fused Silica Glass
        
        for p_idx, poly in enumerate(obj_w.data.polygons):
            poly.use_smooth = True
            if N <= p_idx < 2 * N:
                poly.material_index = 1
            elif 2 * N <= p_idx < 3 * N:
                poly.material_index = 1
            elif 3 * N <= p_idx < 4 * N:
                poly.material_index = 2
            else:
                poly.material_index = 0
                
        mod_w = obj_w.modifiers.new(name="EdgeSplit", type='EDGE_SPLIT')
        mod_w.split_angle = math.radians(30.0)

    # -------------------------------------------------------------
    # 4. AFT BULKHEAD ARCHITECTURE (BEAUTIFUL SEAMLESS CLOSURE)
    # -------------------------------------------------------------
    # Located at Y = 10.5m with recessed doorway and beveled circular viewport
    # A. Bulkhead Wall Portal Frame
    bm_bulk = bmesh.new()
    verts_bulk_outer = [bm_bulk.verts.new((px, 10.5, pz)) for px, pz in full_profile]
    
    # Door cutout perimeter in bulkhead: X = -0.70 to +0.70, Z = 0.00 to 2.30
    # Rounded top corners for door arch
    door_pts = []
    r_d = 0.30
    n_d = 8
    # Bottom Right
    door_pts.append((0.70, 0.00))
    # Top Right
    for i in range(n_d + 1):
        th = 0 + (math.pi/2)*(i/n_d)
        door_pts.append((0.70 - r_d + r_d*math.cos(th), 2.30 - r_d + r_d*math.sin(th)))
    # Top Left
    for i in range(n_d + 1):
        th = math.pi/2 + (math.pi/2)*(i/n_d)
        door_pts.append((-0.70 + r_d + r_d*math.cos(th), 2.30 - r_d + r_d*math.sin(th)))
    # Bottom Left
    door_pts.append((-0.70, 0.00))
    
    verts_door_inner = [bm_bulk.verts.new((dx, 10.5, dz)) for dx, dz in door_pts]
    
    # Center vertex for bulkhead skin triangulation
    v_c_bulk = bm_bulk.verts.new((0.0, 10.5, 2.85))
    
    # Build bulkhead face surrounding door
    for i in range(len(verts_bulk_outer) - 1):
        bm_bulk.faces.new([verts_bulk_outer[i], verts_bulk_outer[i+1], v_c_bulk])
    bm_bulk.faces.new([verts_bulk_outer[-1], verts_bulk_outer[0], v_c_bulk])
    
    mesh_bulk = bpy.data.meshes.new("Mesh_Aft_Bulkhead")
    bm_bulk.to_mesh(mesh_bulk)
    bm_bulk.free()
    
    obj_bulk = bpy.data.objects.new("Aft_Bulkhead", mesh_bulk)
    col_arch.objects.link(obj_bulk)
    obj_bulk.data.materials.append(mat_wall)
    
    # B. Recessed Airtight Bulkhead Door (at Y = 10.65m)
    bm_door = bmesh.new()
    v_d_outer = [bm_door.verts.new((dx, 10.65, dz)) for dx, dz in door_pts]
    v_d_mid = bm_door.verts.new((0.0, 10.65, 1.15))
    for i in range(len(v_d_outer) - 1):
        bm_door.faces.new([v_d_outer[i], v_d_outer[i+1], v_d_mid])
    bm_door.faces.new([v_d_outer[-1], v_d_outer[0], v_d_mid])
    
    # Door Jamb / Return Walls (from Y=10.5 to Y=10.65)
    v_jamb_front = [bm_door.verts.new((dx, 10.50, dz)) for dx, dz in door_pts]
    for i in range(len(door_pts) - 1):
        bm_door.faces.new([v_jamb_front[i], v_jamb_front[i+1], v_d_outer[i+1], v_d_outer[i]])
        
    mesh_door = bpy.data.meshes.new("Mesh_Bulkhead_Door")
    bm_door.to_mesh(mesh_door)
    bm_door.free()
    
    obj_door = bpy.data.objects.new("Bulkhead_Door", mesh_door)
    col_arch.objects.link(obj_door)
    obj_door.data.materials.append(mat_wall)
    for poly in obj_door.data.polygons:
        poly.use_smooth = True
        
    # C. Central Circular Viewport Collar (Titanium Bevel)
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=48,
        radius=0.32,
        depth=0.08,
        location=(0.0, 10.61, 1.45),
        rotation=(math.radians(90.0), 0.0, 0.0)
    )
    vp_ring = bpy.context.active_object
    vp_ring.name = "Viewport_Rim"
    col_arch.objects.link(vp_ring)
    bpy.context.scene.collection.objects.unlink(vp_ring)
    vp_ring.data.materials.append(mat_titanium)
    
    # D. Circular Viewport Glass & Gasket
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=48,
        radius=0.25,
        depth=0.04,
        location=(0.0, 10.62, 1.45),
        rotation=(math.radians(90.0), 0.0, 0.0)
    )
    vp_glass = bpy.context.active_object
    vp_glass.name = "Viewport_Glass"
    col_arch.objects.link(vp_glass)
    bpy.context.scene.collection.objects.unlink(vp_glass)
    vp_glass.data.materials.append(mat_glass)

    # -------------------------------------------------------------
    # 5. LINEAR LED CEILING LIGHT FIXTURES
    # -------------------------------------------------------------
    light_bars = [
        (-10.5, -8.5),
        (-7.8,  -5.8),
        (-5.0,  -3.0),
        (-2.2,  -0.2),
        ( 0.6,   2.6),
        ( 3.4,   5.4),
        ( 6.2,   8.2),
        ( 8.6,  10.2),
    ]
    
    for idx, (ly_start, ly_end) in enumerate(light_bars):
        bm_l = bmesh.new()
        lx1 = 0.66
        lx2 = 0.85
        lz1 = 3.37
        lz2 = 3.35
        
        v1 = bm_l.verts.new((lx1, ly_start, lz1))
        v2 = bm_l.verts.new((lx2, ly_start, lz2))
        v3 = bm_l.verts.new((lx2, ly_end,   lz2))
        v4 = bm_l.verts.new((lx1, ly_end,   lz1))
        bm_l.faces.new([v1, v2, v3, v4])
        
        mesh_l = bpy.data.meshes.new(f"Mesh_LED_Strip_{idx+1}")
        bm_l.to_mesh(mesh_l)
        bm_l.free()
        
        obj_l = bpy.data.objects.new(f"LED_Strip_{idx+1}", mesh_l)
        col_lights.objects.link(obj_l)
        obj_l.data.materials.append(mat_led)
        
        area_light = bpy.data.lights.new(name=f"Area_LED_{idx+1}", type='AREA')
        area_light.shape = 'RECTANGLE'
        area_light.size = 0.16
        area_light.size_y = (ly_end - ly_start)
        area_light.energy = 16.0
        area_light.color = (0.95, 0.97, 1.0)
        
        obj_al = bpy.data.objects.new(name=f"Area_Light_Obj_{idx+1}", object_data=area_light)
        obj_al.location = ((lx1+lx2)*0.5, (ly_start+ly_end)*0.5, (lz1+lz2)*0.5 - 0.03)
        obj_al.rotation_euler = (0.0, math.radians(16.0), 0.0)
        col_lights.objects.link(obj_al)

    # -------------------------------------------------------------
    # 6. CELESTIAL PLANET EARTH & ATMOSPHERE SYSTEM
    # -------------------------------------------------------------
    # Massive 450m radius UV sphere positioned for sweeping panoramic curvature across all 4 windows
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=200,
        ring_count=120,
        radius=450.0,
        location=(-360.0, 45.0, -280.0)
    )
    earth = bpy.context.active_object
    earth.name = "Planet_Earth"
    col_space.objects.link(earth)
    bpy.context.scene.collection.objects.unlink(earth)
    earth.data.materials.append(mat_earth)
    for poly in earth.data.polygons:
        poly.use_smooth = True
        
    # Direct Solar Sun Key Light (Grazing Terminator on cloud tops)
    sun_data = bpy.data.lights.new(name="Sun_Key", type='SUN')
    sun_data.energy = 8.5
    sun_data.color = (1.0, 0.98, 0.95)
    sun_data.angle = math.radians(0.53)
    
    sun_obj = bpy.data.objects.new(name="Sun_Key_Obj", object_data=sun_data)
    sun_obj.rotation_euler = (math.radians(-26.0), math.radians(32.0), math.radians(-48.0))
    col_space.objects.link(sun_obj)
    
    # Soft 470nm Cyan Planetary Fill into windows
    fill_data = bpy.data.lights.new(name="Earthshine_Fill", type='AREA')
    fill_data.shape = 'RECTANGLE'
    fill_data.size = 3.5
    fill_data.size_y = 22.0
    fill_data.color = (0.08, 0.52, 0.98)
    fill_data.energy = 42.0
    
    fill_obj = bpy.data.objects.new(name="Earthshine_Fill_Obj", object_data=fill_data)
    fill_obj.location = (-4.8, -1.0, 1.7)
    fill_obj.rotation_euler = (0.0, math.radians(-110.0), 0.0)
    fill_obj.visible_camera = False
    col_lights.objects.link(fill_obj)

    # -------------------------------------------------------------
    # 7. CINEMATIC CAMERA SETUP
    # -------------------------------------------------------------
    cam_data = bpy.data.cameras.new(name="Observation_Camera")
    cam_data.lens = 17.5
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 20.25
    cam_data.clip_start = 0.1
    cam_data.clip_end = 1200.0
    
    cam_obj = bpy.data.objects.new(name="Camera_Concourse", object_data=cam_data)
    cam_obj.location = (0.36, -7.20, 1.30)
    cam_obj.rotation_euler = (math.radians(90.0), 0.0, math.radians(-1.15))
    col_arch.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj
    
    # -------------------------------------------------------------
    # 8. RENDER & COLOR MANAGEMENT CONFIGURATION
    # -------------------------------------------------------------
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.render.threads_mode = 'AUTO'
    scene.cycles.samples = 32
    scene.cycles.preview_samples = 16
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 6
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 8
    scene.cycles.blur_glossy = 0.5
    scene.cycles.use_light_tree = False
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = 'OPENIMAGEDENOISE'
    
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    
    # AgX Base Contrast with calibrated exposure
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Base Contrast'
    scene.view_settings.exposure = -0.45
    
    try:
        bpy.ops.file.pack_all()
    except Exception as e:
        print("Pack note:", e)
        
    blend_path = os.path.abspath("scene.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"Saved {blend_path}", flush=True)

if __name__ == "__main__":
    build_complete_master_scene()
