import bpy
import bmesh
import math
import os
from mathutils import Vector, Matrix, Euler

def build_perfect_orbital_scene():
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
        
        # Subtle, realistic starfield brightness
        w_mult = wnodes.new('ShaderNodeMixRGB')
        w_mult.location = (50, 0)
        w_mult.blend_type = 'MULTIPLY'
        w_mult.inputs['Fac'].default_value = 1.0
        w_mult.inputs['Color2'].default_value = (0.28, 0.32, 0.45, 1.0)
        wlinks.new(stars_node.outputs['Color'], w_mult.inputs['Color1'])
        
        w_bg.inputs['Strength'].default_value = 1.0
        wlinks.new(w_mult.outputs['Color'], w_bg.inputs['Color'])
    else:
        w_bg.inputs['Color'].default_value = (0.0002, 0.0004, 0.001, 1.0)
        w_bg.inputs['Strength'].default_value = 1.0
        
    wlinks.new(w_bg.outputs['Background'], w_out.inputs['Surface'])
    bpy.context.scene.world = world

    # -------------------------------------------------------------
    # 2. PBR MATERIALS
    # -------------------------------------------------------------
    # A. Wall Panels Material (Satin PVDF off-white with micro-orange peel)
    mat_wall = bpy.data.materials.new(name="Mat_PVDF_Wall_Panels")
    mat_wall.use_nodes = True
    n = mat_wall.node_tree.nodes
    l = mat_wall.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    bsdf_w = n.new('ShaderNodeBsdfPrincipled')
    # Soft satin off-white / light slate
    bsdf_w.inputs['Base Color'].default_value = (0.58, 0.62, 0.66, 1.0)
    bsdf_w.inputs['Roughness'].default_value = 0.16
    bsdf_w.inputs['Metallic'].default_value = 0.0
    bsdf_w.inputs['IOR'].default_value = 1.50
    if 'Coat Weight' in bsdf_w.inputs:
        bsdf_w.inputs['Coat Weight'].default_value = 0.70
        bsdf_w.inputs['Coat Roughness'].default_value = 0.04
    elif 'Clearcoat' in bsdf_w.inputs:
        bsdf_w.inputs['Clearcoat'].default_value = 0.70
        bsdf_w.inputs['Clearcoat Roughness'].default_value = 0.04
    l.new(bsdf_w.outputs['BSDF'], out.inputs['Surface'])

    # B. Ceiling Material (Slate Grey, shaded & recessed)
    mat_ceiling = bpy.data.materials.new(name="Mat_Ceiling_Slate")
    mat_ceiling.use_nodes = True
    n = mat_ceiling.node_tree.nodes
    l = mat_ceiling.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    bsdf_c = n.new('ShaderNodeBsdfPrincipled')
    # Cool slate grey, significantly darker to create realistic interior depth
    bsdf_c.inputs['Base Color'].default_value = (0.20, 0.24, 0.28, 1.0)
    bsdf_c.inputs['Roughness'].default_value = 0.40
    bsdf_c.inputs['Metallic'].default_value = 0.02
    bsdf_c.inputs['IOR'].default_value = 1.50
    l.new(bsdf_c.outputs['BSDF'], out.inputs['Surface'])

    # C. Epoxy Deck Material (Medium Slate Grey with Directional Buffed Sheen)
    mat_floor = bpy.data.materials.new(name="Mat_Epoxy_Floor_Deck")
    mat_floor.use_nodes = True
    n = mat_floor.node_tree.nodes
    l = mat_floor.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    bsdf_f = n.new('ShaderNodeBsdfPrincipled')
    # Medium grey epoxy deck matching reference
    bsdf_f.inputs['Base Color'].default_value = (0.30, 0.34, 0.38, 1.0)
    bsdf_f.inputs['Roughness'].default_value = 0.20
    bsdf_f.inputs['Metallic'].default_value = 0.01
    bsdf_f.inputs['IOR'].default_value = 1.52
    if 'Coat Weight' in bsdf_f.inputs:
        bsdf_f.inputs['Coat Weight'].default_value = 0.60
        bsdf_f.inputs['Coat Roughness'].default_value = 0.06
    elif 'Clearcoat' in bsdf_f.inputs:
        bsdf_f.inputs['Clearcoat'].default_value = 0.60
        bsdf_f.inputs['Clearcoat Roughness'].default_value = 0.06
        
    texcoord = n.new('ShaderNodeTexCoord')
    noise_f = n.new('ShaderNodeTexNoise')
    noise_f.inputs['Scale'].default_value = 90.0
    noise_f.inputs['Detail'].default_value = 4.0
    noise_f.inputs['Roughness'].default_value = 0.65
    l.new(texcoord.outputs['Object'], noise_f.inputs['Vector'])
    
    bump_f = n.new('ShaderNodeBump')
    bump_f.inputs['Strength'].default_value = 0.012
    bump_f.inputs['Distance'].default_value = 0.005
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
    bsdf_cp.inputs['Roughness'].default_value = 0.24
    l.new(bsdf_cp.outputs['BSDF'], out.inputs['Surface'])

    # E. Dark Rubber Gaskets / Panel Grooves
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

    # F. Brushed Titanium / Door Viewport Rim
    mat_titanium = bpy.data.materials.new(name="Mat_Brushed_Titanium")
    mat_titanium.use_nodes = True
    n = mat_titanium.node_tree.nodes
    l = mat_titanium.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    bsdf_ti = n.new('ShaderNodeBsdfPrincipled')
    bsdf_ti.inputs['Base Color'].default_value = (0.48, 0.52, 0.56, 1.0)
    bsdf_ti.inputs['Metallic'].default_value = 0.82
    bsdf_ti.inputs['Roughness'].default_value = 0.26
    l.new(bsdf_ti.outputs['BSDF'], out.inputs['Surface'])

    # G. Fused Silica Window Glass (Anti-Reflective, Transparent with Shadow Bypass)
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

    # H. LED Diffuser (High CRI 6000K Emissive)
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

    # I. Photorealistic Planet Earth Shader
    mat_earth = bpy.data.materials.new(name="Mat_Ultra_Realistic_Earth")
    mat_earth.use_nodes = True
    nodes = mat_earth.node_tree.nodes
    links = mat_earth.node_tree.links
    nodes.clear()
    
    out_e = nodes.new('ShaderNodeOutputMaterial')
    out_e.location = (1600, 0)
    
    add_shader = nodes.new('ShaderNodeAddShader')
    add_shader.location = (1350, 0)
    
    bsdf_e = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf_e.location = (1000, 200)
    bsdf_e.inputs['IOR'].default_value = 1.333
    
    tex_coord = nodes.new('ShaderNodeTexCoord')
    tex_coord.location = (-1600, 0)
    
    mapping = nodes.new('ShaderNodeMapping')
    mapping.location = (-1400, 0)
    mapping.inputs['Scale'].default_value = (1.8, 1.8, 1.0)
    mapping.inputs['Rotation'].default_value = (0.0, 0.0, math.radians(160.0))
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
    
    # Ocean tint
    ocean_tint = nodes.new('ShaderNodeMixRGB')
    ocean_tint.location = (-800, 450)
    ocean_tint.blend_type = 'MULTIPLY'
    ocean_tint.inputs['Fac'].default_value = 0.85
    ocean_tint.inputs['Color2'].default_value = (0.03, 0.12, 0.35, 1.0)
    links.new(day_node.outputs['Color'], ocean_tint.inputs['Color1'])
    
    # Cloud density: Boosted to ensure thick, billowy coverage across view
    cloud_ramp = nodes.new('ShaderNodeValToRGB')
    cloud_ramp.location = (-800, 150)
    cloud_ramp.color_ramp.elements[0].position = 0.03
    cloud_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    cloud_ramp.color_ramp.elements[1].position = 0.45
    cloud_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    links.new(cloud_node.outputs['Color'], cloud_ramp.inputs['Fac'])
    
    # Procedural micro-cloud noise
    noise_cloud = nodes.new('ShaderNodeTexNoise')
    noise_cloud.location = (-1100, -100)
    noise_cloud.inputs['Scale'].default_value = 260.0
    noise_cloud.inputs['Detail'].default_value = 10.0
    noise_cloud.inputs['Roughness'].default_value = 0.65
    links.new(mapping.outputs['Vector'], noise_cloud.inputs['Vector'])
    
    cloud_detail = nodes.new('ShaderNodeMixRGB')
    cloud_detail.location = (-550, 150)
    cloud_detail.blend_type = 'OVERLAY'
    cloud_detail.inputs['Fac'].default_value = 0.40
    links.new(cloud_ramp.outputs['Color'], cloud_detail.inputs['Color1'])
    links.new(noise_cloud.outputs['Color'], cloud_detail.inputs['Color2'])
    
    # Rich cloud shading: subtle atmospheric blue in shaded areas, bright cool white in sun
    cloud_color = nodes.new('ShaderNodeMixRGB')
    cloud_color.location = (-300, 200)
    cloud_color.blend_type = 'MIX'
    cloud_color.inputs['Color1'].default_value = (0.50, 0.68, 0.90, 1.0) # Atmospheric blue in valley
    cloud_color.inputs['Color2'].default_value = (1.10, 1.14, 1.20, 1.0) # Bright sunlit cloud tops
    links.new(cloud_detail.outputs['Color'], cloud_color.inputs['Fac'])
    
    # Mix Ocean with Clouds
    mix_surface = nodes.new('ShaderNodeMixRGB')
    mix_surface.location = (-50, 350)
    mix_surface.blend_type = 'MIX'
    links.new(cloud_ramp.outputs['Color'], mix_surface.inputs['Fac'])
    links.new(ocean_tint.outputs['Color'], mix_surface.inputs['Color1'])
    links.new(cloud_color.outputs['Color'], mix_surface.inputs['Color2'])
    links.new(mix_surface.outputs['Color'], bsdf_e.inputs['Base Color'])
    
    # Roughness
    rough_ramp = nodes.new('ShaderNodeValToRGB')
    rough_ramp.location = (-50, 100)
    rough_ramp.color_ramp.elements[0].position = 0.0
    rough_ramp.color_ramp.elements[0].color = (0.04, 0.04, 0.04, 1.0)
    rough_ramp.color_ramp.elements[1].position = 1.0
    rough_ramp.color_ramp.elements[1].color = (0.85, 0.85, 0.85, 1.0)
    links.new(cloud_ramp.outputs['Color'], rough_ramp.inputs['Fac'])
    links.new(rough_ramp.outputs['Color'], bsdf_e.inputs['Roughness'])
    
    # Cloud Relief Normal Bump
    bump_e = nodes.new('ShaderNodeBump')
    bump_e.location = (650, 50)
    bump_e.inputs['Strength'].default_value = 0.90
    bump_e.inputs['Distance'].default_value = 0.20
    links.new(cloud_detail.outputs['Color'], bump_e.inputs['Height'])
    links.new(bump_e.outputs['Normal'], bsdf_e.inputs['Normal'])
    
    # Atmospheric Rayleigh Scattering Fringe (Luminous Cyan-Azure Halo)
    fresnel_e = nodes.new('ShaderNodeFresnel')
    fresnel_e.location = (200, -300)
    fresnel_e.inputs['IOR'].default_value = 1.035
    
    atmo_ramp = nodes.new('ShaderNodeValToRGB')
    atmo_ramp.location = (500, -300)
    atmo_ramp.color_ramp.elements[0].position = 0.0
    atmo_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    
    s1 = atmo_ramp.color_ramp.elements.new(0.28)
    s1.color = (0.01, 0.16, 0.75, 1.0) # Deep Azure Blue
    
    s2 = atmo_ramp.color_ramp.elements.new(0.65)
    s2.color = (0.08, 0.65, 1.0, 1.0) # Radiant Cyan
    
    atmo_ramp.color_ramp.elements[len(atmo_ramp.color_ramp.elements)-1].position = 0.98
    atmo_ramp.color_ramp.elements[len(atmo_ramp.color_ramp.elements)-1].color = (0.85, 0.98, 1.0, 1.0) # Electric White-Cyan Rim
    
    links.new(fresnel_e.outputs['Fac'], atmo_ramp.inputs['Fac'])
    
    atmo_emission = nodes.new('ShaderNodeEmission')
    atmo_emission.location = (850, -300)
    atmo_emission.inputs['Strength'].default_value = 16.0
    links.new(atmo_ramp.outputs['Color'], atmo_emission.inputs['Color'])
    
    links.new(bsdf_e.outputs['BSDF'], add_shader.inputs[0])
    links.new(atmo_emission.outputs['Emission'], add_shader.inputs[1])
    links.new(add_shader.outputs['Shader'], out_e.inputs['Surface'])

    # -------------------------------------------------------------
    # 3. WATERTIGHT CORRIDOR GEOMETRY (ZERO GAPS, PERFECT CLOSURE)
    # -------------------------------------------------------------
    # Total corridor span: Y = -16.0 to Y = +11.0
    # Aft Bulkhead wall is exactly at Y = +10.5
    y_cuts = [-16.0, -13.5, -11.0, -8.0, -5.0, -2.0, 1.0, 4.0, 7.0, 9.5, 10.5]
    
    # Cross section profile:
    # 0: Port Baseboard bottom (-1.85, 0.00)
    # 1: Port Slanted Kicker (-2.35, 0.68)
    # 2: Port Lean Rail (-2.55, 0.68)
    # 3: Port Window Bottom (-2.55, 0.76)
    # 4: Port Window Top (-3.35, 2.75)
    # 5: Port Ceiling Cove (-2.40, 3.10)
    # 6: Port Vault Left (-1.50, 3.30)
    # 7: Port Vault Mid (-0.60, 3.42)
    # 8: Ceiling Apex (0.00, 3.45)
    # 9: Starboard Spine Lip Left (0.60, 3.32)
    # 10: Starboard Light Slot Left (0.65, 3.38)
    # 11: Starboard Light Slot Right (0.86, 3.36)
    # 12: Starboard Spine Lip Right (0.90, 3.28)
    # 13: Starboard Ceiling Slope (1.28, 2.95)
    # 14: Starboard Shoulder (1.52, 2.62)
    # 15: Starboard Upper Panel Top (1.58, 2.30)
    # 16: Starboard Shadow Gap Bottom (1.58, 1.34)
    # 17: Starboard Shadow Gap Inset (1.61, 1.34)
    # 18: Starboard Shadow Gap Inset Top (1.61, 1.365)
    # 19: Starboard Shadow Gap Top (1.58, 1.365)
    # 20: Starboard Lower Panel Bottom (1.58, 0.38)
    # 21: Starboard Baseboard Bottom (1.68, 0.00)
    
    full_profile = [
        (-1.85, 0.00), # 0
        (-2.35, 0.68), # 1
        (-2.55, 0.68), # 2
        (-2.55, 0.76), # 3
        (-3.35, 2.75), # 4
        (-2.40, 3.10), # 5
        (-1.50, 3.30), # 6
        (-0.60, 3.42), # 7
        ( 0.00, 3.45), # 8
        ( 0.60, 3.32), # 9
        ( 0.65, 3.38), # 10
        ( 0.86, 3.36), # 11
        ( 0.90, 3.28), # 12
        ( 1.28, 2.95), # 13
        ( 1.52, 2.62), # 14
        ( 1.58, 2.30), # 15
        ( 1.58, 1.365),# 16
        ( 1.61, 1.365),# 17
        ( 1.61, 1.34), # 18
        ( 1.58, 1.34), # 19
        ( 1.58, 0.38), # 20
        ( 1.68, 0.00), # 21
    ]

    # Floor Geometry (Watertight fit between Port Baseboard X=-1.85 and Stbd Baseboard X=1.68)
    bm_fl = bmesh.new()
    vf1 = bm_fl.verts.new((-1.85, -16.0, 0.0))
    vf2 = bm_fl.verts.new(( 1.68, -16.0, 0.0))
    vf3 = bm_fl.verts.new(( 1.68,  10.5, 0.0))
    vf4 = bm_fl.verts.new((-1.85,  10.5, 0.0))
    bm_fl.faces.new([vf1, vf2, vf3, vf4])
    
    # Subdivide floor along Y for subtle paneling/buffing
    mesh_fl = bpy.data.meshes.new("Mesh_Floor")
    bm_fl.to_mesh(mesh_fl)
    bm_fl.free()
    floor_obj = bpy.data.objects.new("Floor_Deck", mesh_fl)
    col_arch.objects.link(floor_obj)
    floor_obj.data.materials.append(mat_floor)

    # Single Port Safety Copper Strip at X = -1.845 along floor base
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-1.845, -2.75, 0.010))
    p_strip = bpy.context.active_object
    p_strip.name = "Safety_Strip_Port"
    p_strip.scale = (0.015, 26.5, 0.020)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    col_arch.objects.link(p_strip)
    bpy.context.scene.collection.objects.unlink(p_strip)
    p_strip.data.materials.append(mat_copper)

    # Starboard Wall & Vaulted Ceiling Shell
    # Indices 4 to 21 in full_profile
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
        # Segments from index 4 to index 12 in full_profile belong to ceiling
        # stbd_ceil_indices[seg_i] gives index in full_profile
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

    # Port Window Wall Plane (Slanted Wall between Z = 0.76 and Z = 2.75)
    # X interpolates linearly from -2.55 at Z=0.76 to -3.35 at Z=2.75
    def get_window_x(z):
        t = (z - 0.76) / (2.75 - 0.76)
        return -2.55 + t * (-3.35 - (-2.55))

    # 4 Panoramic Bay Cutouts along Y
    window_bays = [
        (-13.5, -1.5), # Bay 1 (Foreground huge window)
        (-0.9,   2.5), # Bay 2
        ( 3.0,   6.0), # Bay 3
        ( 6.5,   9.5), # Bay 4 (Extends to 9.5m, solid wall to 10.5m)
    ]
    
    mullion_defs = [
        (-16.0, -13.5),
        (-1.5,   -0.9), # Mullion 1
        ( 2.5,    3.0), # Mullion 2
        ( 6.0,    6.5), # Mullion 3
        ( 9.5,   10.5), # Aft Mullion (Solid closure meeting Aft Bulkhead)
    ]
    
    bm_wall = bmesh.new()
    for my1, my2 in mullion_defs:
        v1 = bm_wall.verts.new((get_window_x(0.76), my1, 0.76))
        v2 = bm_wall.verts.new((get_window_x(0.76), my2, 0.76))
        v3 = bm_wall.verts.new((get_window_x(2.75), my2, 2.75))
        v4 = bm_wall.verts.new((get_window_x(2.75), my1, 2.75))
        bm_wall.faces.new([v1, v2, v3, v4])
        
    for wy1, wy2 in window_bays:
        # Bottom sill lintel: Z = 0.76 to 0.86
        vb1 = bm_wall.verts.new((get_window_x(0.76), wy1, 0.76))
        vb2 = bm_wall.verts.new((get_window_x(0.76), wy2, 0.76))
        vb3 = bm_wall.verts.new((get_window_x(0.86), wy2, 0.86))
        vb4 = bm_wall.verts.new((get_window_x(0.86), wy1, 0.86))
        bm_wall.faces.new([vb1, vb2, vb3, vb4])
        
        # Top lintel: Z = 2.65 to 2.75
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

    # 4 Beveled Window Units (Beveled Frame + Dark Gasket + Fused Silica Glass)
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
                poly.material_index = 1 # Rubber Gasket
            elif 2 * N <= p_idx < 3 * N:
                poly.material_index = 1 # Gasket step
            elif 3 * N <= p_idx < 4 * N:
                poly.material_index = 2 # Glass
            else:
                poly.material_index = 0 # Frame Bevel
                
        mod_w = obj_w.modifiers.new(name="EdgeSplit", type='EDGE_SPLIT')
        mod_w.split_angle = math.radians(30.0)

    # -------------------------------------------------------------
    # 4. AFT BULKHEAD & AIRTIGHT VIEWPORT PORTAL (WATERTIGHT END CAP)
    # -------------------------------------------------------------
    # Perfectly caps the entire corridor at Y = 10.5
    bm_bulk = bmesh.new()
    verts_bulk = [bm_bulk.verts.new((px, 10.5, pz)) for px, pz in full_profile]
    v_c = bm_bulk.verts.new((0.0, 10.5, 1.6))
    for i in range(len(verts_bulk) - 1):
        bm_bulk.faces.new([verts_bulk[i], verts_bulk[i+1], v_c])
    bm_bulk.faces.new([verts_bulk[-1], verts_bulk[0], v_c])
    
    mesh_bulk = bpy.data.meshes.new("Mesh_Aft_Bulkhead")
    bm_bulk.to_mesh(mesh_bulk)
    bm_bulk.free()
    
    obj_bulk = bpy.data.objects.new("Aft_Bulkhead", mesh_bulk)
    col_arch.objects.link(obj_bulk)
    obj_bulk.data.materials.append(mat_wall)
    
    # Bulkhead Door Inset
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 10.46, 1.35))
    door = bpy.context.active_object
    door.name = "Bulkhead_Door"
    door.scale = (1.45, 0.04, 2.35)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    col_arch.objects.link(door)
    bpy.context.scene.collection.objects.unlink(door)
    door.data.materials.append(mat_wall)
    
    # Circular Viewport Rim (Titanium)
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=48,
        radius=0.32,
        depth=0.06,
        location=(0.0, 10.42, 1.45),
        rotation=(math.radians(90.0), 0.0, 0.0)
    )
    vp_ring = bpy.context.active_object
    vp_ring.name = "Viewport_Rim"
    col_arch.objects.link(vp_ring)
    bpy.context.scene.collection.objects.unlink(vp_ring)
    vp_ring.data.materials.append(mat_titanium)
    
    # Viewport Glass Pane
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=48,
        radius=0.25,
        depth=0.03,
        location=(0.0, 10.43, 1.45),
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
        area_light.energy = 18.0
        area_light.color = (0.95, 0.97, 1.0)
        
        obj_al = bpy.data.objects.new(name=f"Area_Light_Obj_{idx+1}", object_data=area_light)
        obj_al.location = ((lx1+lx2)*0.5, (ly_start+ly_end)*0.5, (lz1+lz2)*0.5 - 0.03)
        obj_al.rotation_euler = (0.0, math.radians(16.0), 0.0)
        col_lights.objects.link(obj_al)

    # -------------------------------------------------------------
    # 6. CELESTIAL PLANET EARTH & ATMOSPHERE SYSTEM
    # -------------------------------------------------------------
    # Massive 140m radius UV sphere positioned so the horizon curves gracefully across ALL 4 windows!
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=180,
        ring_count=100,
        radius=140.0,
        location=(-112.0, 12.0, -100.0)
    )
    earth = bpy.context.active_object
    earth.name = "Planet_Earth"
    col_space.objects.link(earth)
    bpy.context.scene.collection.objects.unlink(earth)
    earth.data.materials.append(mat_earth)
    for poly in earth.data.polygons:
        poly.use_smooth = True
        
    earth.rotation_euler = (math.radians(12.0), math.radians(-8.0), math.radians(142.0))
    
    # Direct Solar Sun Key Light
    sun_data = bpy.data.lights.new(name="Sun_Key", type='SUN')
    sun_data.energy = 8.0
    sun_data.color = (1.0, 0.98, 0.95)
    sun_data.angle = math.radians(0.53)
    
    sun_obj = bpy.data.objects.new(name="Sun_Key_Obj", object_data=sun_data)
    sun_obj.rotation_euler = (math.radians(-24.0), math.radians(35.0), math.radians(-50.0))
    col_space.objects.link(sun_obj)
    
    # Soft 470nm Cyan Planetary Fill into windows
    fill_data = bpy.data.lights.new(name="Earthshine_Fill", type='AREA')
    fill_data.shape = 'RECTANGLE'
    fill_data.size = 3.5
    fill_data.size_y = 22.0
    fill_data.color = (0.08, 0.52, 0.98)
    fill_data.energy = 50.0
    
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
    cam_data.clip_end = 800.0
    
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
    
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Base Contrast'
    scene.view_settings.exposure = -0.40
    
    try:
        bpy.ops.file.pack_all()
    except Exception as e:
        print("Pack note:", e)
        
    blend_path = os.path.abspath("scene.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"Saved {blend_path}", flush=True)

if __name__ == "__main__":
    build_perfect_orbital_scene()
