import bpy
import bmesh
import math
import os
from mathutils import Vector, Matrix, Euler

# -----------------------------------------------------------------------------
# SHADER GENERATION
# -----------------------------------------------------------------------------

def create_photorealistic_earth_shader():
    mat = bpy.data.materials.new(name="Mat_Ultra_Realistic_Earth")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (1400, 0)
    
    add_shader = nodes.new(type='ShaderNodeAddShader')
    add_shader.location = (1150, 0)
    
    # 1. Base Hydrosphere & Ocean / Continents
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (850, 200)
    bsdf.inputs['IOR'].default_value = 1.333
    
    tex_coord = nodes.new(type='ShaderNodeTexCoord')
    tex_coord.location = (-1400, 0)
    
    mapping = nodes.new(type='ShaderNodeMapping')
    mapping.location = (-1200, 0)
    mapping.inputs['Rotation'].default_value = (0.0, 0.0, math.radians(205.0))
    links.new(tex_coord.outputs['UV'], mapping.inputs['Vector'])
    
    # 8K Day Texture
    day_img = bpy.data.images.load(os.path.abspath("textures/sss_earth_8k.jpg"))
    day_node = nodes.new(type='ShaderNodeTexImage')
    day_node.location = (-950, 450)
    day_node.image = day_img
    links.new(mapping.outputs['Vector'], day_node.inputs['Vector'])
    
    # 8K Cloud Texture
    cloud_img = bpy.data.images.load(os.path.abspath("textures/sss_clouds_8k.jpg"))
    cloud_node = nodes.new(type='ShaderNodeTexImage')
    cloud_node.location = (-950, 150)
    cloud_node.image = cloud_img
    links.new(mapping.outputs['Vector'], cloud_node.inputs['Vector'])
    
    # Deep oceanic navy blue (#020a1c)
    ocean_tint = nodes.new(type='ShaderNodeMixRGB')
    ocean_tint.location = (-650, 450)
    ocean_tint.blend_type = 'MULTIPLY'
    ocean_tint.inputs['Fac'].default_value = 0.90
    ocean_tint.inputs['Color2'].default_value = (0.015, 0.07, 0.24, 1.0)
    links.new(day_node.outputs['Color'], ocean_tint.inputs['Color1'])
    
    # Cloud contrast
    cloud_ramp = nodes.new(type='ShaderNodeValToRGB')
    cloud_ramp.location = (-650, 150)
    cloud_ramp.color_ramp.elements[0].position = 0.05
    cloud_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    cloud_ramp.color_ramp.elements[1].position = 0.65
    cloud_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    links.new(cloud_node.outputs['Color'], cloud_ramp.inputs['Fac'])
    
    # Procedural micro-cloud noise
    noise1 = nodes.new(type='ShaderNodeTexNoise')
    noise1.location = (-950, -50)
    noise1.inputs['Scale'].default_value = 140.0
    noise1.inputs['Detail'].default_value = 8.0
    noise1.inputs['Roughness'].default_value = 0.65
    links.new(mapping.outputs['Vector'], noise1.inputs['Vector'])
    
    cloud_detail = nodes.new(type='ShaderNodeMixRGB')
    cloud_detail.location = (-400, 150)
    cloud_detail.blend_type = 'OVERLAY'
    cloud_detail.inputs['Fac'].default_value = 0.35
    links.new(cloud_ramp.outputs['Color'], cloud_detail.inputs['Color1'])
    links.new(noise1.outputs['Color'], cloud_detail.inputs['Color2'])
    
    # Mix Ocean with Clouds
    mix_surface = nodes.new(type='ShaderNodeMixRGB')
    mix_surface.location = (-150, 350)
    mix_surface.blend_type = 'MIX'
    links.new(cloud_ramp.outputs['Color'], mix_surface.inputs['Fac'])
    links.new(ocean_tint.outputs['Color'], mix_surface.inputs['Color1'])
    
    # Crisp brilliant white clouds
    sunlit_cloud = nodes.new(type='ShaderNodeRGB')
    sunlit_cloud.location = (-400, 350)
    sunlit_cloud.outputs['Color'].default_value = (1.1, 1.15, 1.2, 1.0)
    links.new(sunlit_cloud.outputs['Color'], mix_surface.inputs['Color2'])
    
    links.new(mix_surface.outputs['Color'], bsdf.inputs['Base Color'])
    
    # Roughness: Ocean = 0.08, Clouds = 0.85
    rough_ramp = nodes.new(type='ShaderNodeValToRGB')
    rough_ramp.location = (-150, 100)
    rough_ramp.color_ramp.elements[0].position = 0.0
    rough_ramp.color_ramp.elements[0].color = (0.08, 0.08, 0.08, 1.0)
    rough_ramp.color_ramp.elements[1].position = 1.0
    rough_ramp.color_ramp.elements[1].color = (0.85, 0.85, 0.85, 1.0)
    links.new(cloud_ramp.outputs['Color'], rough_ramp.inputs['Fac'])
    links.new(rough_ramp.outputs['Color'], bsdf.inputs['Roughness'])
    
    # Cloud 3D Relief Bump
    bump = nodes.new(type='ShaderNodeBump')
    bump.location = (500, 50)
    bump.inputs['Strength'].default_value = 0.85
    bump.inputs['Distance'].default_value = 0.18
    links.new(cloud_detail.outputs['Color'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    
    # 2. Atmospheric Rayleigh Scattering (Grazing Limb Halo)
    fresnel = nodes.new(type='ShaderNodeFresnel')
    fresnel.location = (150, -350)
    fresnel.inputs['IOR'].default_value = 1.04
    
    atmo_ramp = nodes.new(type='ShaderNodeValToRGB')
    atmo_ramp.location = (450, -350)
    atmo_ramp.color_ramp.elements[0].position = 0.0
    atmo_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    
    s1 = atmo_ramp.color_ramp.elements.new(0.40)
    s1.color = (0.02, 0.20, 0.80, 1.0) # Rayleigh royal blue
    
    s2 = atmo_ramp.color_ramp.elements.new(0.75)
    s2.color = (0.10, 0.68, 1.0, 1.0) # Electric cyan
    
    atmo_ramp.color_ramp.elements[len(atmo_ramp.color_ramp.elements)-1].position = 0.98
    atmo_ramp.color_ramp.elements[len(atmo_ramp.color_ramp.elements)-1].color = (0.80, 0.95, 1.0, 1.0) # Luminous white-cyan rim
    
    links.new(fresnel.outputs['Fac'], atmo_ramp.inputs['Fac'])
    
    atmo_emission = nodes.new(type='ShaderNodeEmission')
    atmo_emission.location = (750, -350)
    atmo_emission.inputs['Strength'].default_value = 9.5
    links.new(atmo_ramp.outputs['Color'], atmo_emission.inputs['Color'])
    
    links.new(bsdf.outputs['BSDF'], add_shader.inputs[0])
    links.new(atmo_emission.outputs['Emission'], add_shader.inputs[1])
    links.new(add_shader.outputs['Shader'], output.inputs['Surface'])
    
    return mat

def create_starfield_world():
    world = bpy.data.worlds.new(name="Space_World")
    world.use_nodes = True
    nodes = world.node_tree.nodes
    links = world.node_tree.links
    nodes.clear()
    
    out = nodes.new('ShaderNodeOutputWorld')
    bg = nodes.new('ShaderNodeBackground')
    
    tex_coord = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    links.new(tex_coord.outputs['Generated'], mapping.inputs['Vector'])
    
    star_img = bpy.data.images.load(os.path.abspath("textures/sss_stars_8k.jpg"))
    star_node = nodes.new('ShaderNodeTexImage')
    star_node.image = star_img
    links.new(mapping.outputs['Vector'], star_node.inputs['Vector'])
    
    math_mult = nodes.new('ShaderNodeMath')
    math_mult.operation = 'MULTIPLY'
    math_mult.inputs[1].default_value = 0.12 # Pitch black space with faint stars
    links.new(star_node.outputs['Color'], math_mult.inputs[0])
    
    bg.inputs['Strength'].default_value = 1.0
    links.new(math_mult.outputs['Value'], bg.inputs['Color'])
    links.new(bg.outputs['Background'], out.inputs['Surface'])
    
    return world

def build_scene():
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
    # 1. MATERIALS
    # -------------------------------------------------------------
    mat_pvdf = bpy.data.materials.new(name="Mat_PVDF_Wall_Panels")
    mat_pvdf.use_nodes = True
    n = mat_pvdf.node_tree.nodes
    l = mat_pvdf.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    bsdf = n.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.89, 0.91, 0.93, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.08
    bsdf.inputs['Metallic'].default_value = 0.0
    bsdf.inputs['IOR'].default_value = 1.52
    if 'Coat Weight' in bsdf.inputs:
        bsdf.inputs['Coat Weight'].default_value = 0.95
        bsdf.inputs['Coat Roughness'].default_value = 0.03
    elif 'Clearcoat' in bsdf.inputs:
        bsdf.inputs['Clearcoat'].default_value = 0.95
        bsdf.inputs['Clearcoat Roughness'].default_value = 0.03
    l.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    
    mat_floor = bpy.data.materials.new(name="Mat_Epoxy_Floor_Deck")
    mat_floor.use_nodes = True
    n = mat_floor.node_tree.nodes
    l = mat_floor.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    bsdf = n.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.68, 0.71, 0.74, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.12
    bsdf.inputs['Metallic'].default_value = 0.02
    bsdf.inputs['IOR'].default_value = 1.54
    if 'Coat Weight' in bsdf.inputs:
        bsdf.inputs['Coat Weight'].default_value = 0.85
        bsdf.inputs['Coat Roughness'].default_value = 0.04
    elif 'Clearcoat' in bsdf.inputs:
        bsdf.inputs['Clearcoat'].default_value = 0.85
        bsdf.inputs['Clearcoat Roughness'].default_value = 0.04
    l.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    
    mat_copper = bpy.data.materials.new(name="Mat_Safety_Copper_Trim")
    mat_copper.use_nodes = True
    n = mat_copper.node_tree.nodes
    l = mat_copper.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    bsdf = n.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.95, 0.32, 0.05, 1.0)
    bsdf.inputs['Metallic'].default_value = 0.92
    bsdf.inputs['Roughness'].default_value = 0.20
    l.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    
    mat_rubber = bpy.data.materials.new(name="Mat_Dark_Rubber_Gasket")
    mat_rubber.use_nodes = True
    n = mat_rubber.node_tree.nodes
    l = mat_rubber.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    bsdf = n.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.015, 0.015, 0.02, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.75
    l.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    
    mat_titanium = bpy.data.materials.new(name="Mat_Brushed_Titanium")
    mat_titanium.use_nodes = True
    n = mat_titanium.node_tree.nodes
    l = mat_titanium.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    bsdf = n.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.75, 0.78, 0.81, 1.0)
    bsdf.inputs['Metallic'].default_value = 0.85
    bsdf.inputs['Roughness'].default_value = 0.22
    l.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    
    mat_glass = bpy.data.materials.new(name="Mat_Fused_Silica_Glass")
    mat_glass.use_nodes = True
    n = mat_glass.node_tree.nodes
    l = mat_glass.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    mix = n.new('ShaderNodeMixShader')
    lp = n.new('ShaderNodeLightPath')
    transp = n.new('ShaderNodeBsdfTransparent')
    bsdf = n.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.98, 1.0, 0.99, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.001
    bsdf.inputs['IOR'].default_value = 1.458
    if 'Transmission Weight' in bsdf.inputs:
        bsdf.inputs['Transmission Weight'].default_value = 0.995
    elif 'Transmission' in bsdf.inputs:
        bsdf.inputs['Transmission'].default_value = 0.995
    l.new(lp.outputs['Is Shadow Ray'], mix.inputs['Fac'])
    l.new(bsdf.outputs['BSDF'], mix.inputs[1])
    l.new(transp.outputs['BSDF'], mix.inputs[2])
    l.new(mix.outputs['Shader'], out.inputs['Surface'])
    
    mat_led = bpy.data.materials.new(name="Mat_LED_Diffuser")
    mat_led.use_nodes = True
    n = mat_led.node_tree.nodes
    l = mat_led.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputMaterial')
    em = n.new('ShaderNodeEmission')
    em.inputs['Color'].default_value = (0.96, 0.98, 1.00, 1.0)
    em.inputs['Strength'].default_value = 28.0
    l.new(em.outputs['Emission'], out.inputs['Surface'])
    
    mat_earth = create_photorealistic_earth_shader()
    
    # -------------------------------------------------------------
    # 2. FLOOR & COPPER TRIM
    # -------------------------------------------------------------
    bm = bmesh.new()
    v1 = bm.verts.new((-1.80, -14.0, 0.0))
    v2 = bm.verts.new(( 1.60, -14.0, 0.0))
    v3 = bm.verts.new(( 1.60,  10.0, 0.0))
    v4 = bm.verts.new((-1.80,  10.0, 0.0))
    bm.faces.new([v1, v2, v3, v4])
    mesh_fl = bpy.data.meshes.new("Mesh_Floor")
    bm.to_mesh(mesh_fl)
    bm.free()
    floor_obj = bpy.data.objects.new("Floor_Deck", mesh_fl)
    col_arch.objects.link(floor_obj)
    floor_obj.data.materials.append(mat_floor)
    
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-1.805, -2.0, 0.012))
    p_strip = bpy.context.active_object
    p_strip.name = "Safety_Strip_Port"
    p_strip.scale = (0.015, 24.0, 0.024)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    col_arch.objects.link(p_strip)
    bpy.context.scene.collection.objects.unlink(p_strip)
    p_strip.data.materials.append(mat_copper)
    
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(1.605, -2.0, 0.012))
    s_strip = bpy.context.active_object
    s_strip.name = "Safety_Strip_Stbd"
    s_strip.scale = (0.015, 24.0, 0.024)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    col_arch.objects.link(s_strip)
    bpy.context.scene.collection.objects.unlink(s_strip)
    s_strip.data.materials.append(mat_copper)

    # -------------------------------------------------------------
    # 3. STARBOARD WALL & VAULTED CEILING
    # -------------------------------------------------------------
    main_profile = [
        ( 1.61, 0.00), # 0: Stbd Baseboard
        ( 1.55, 0.35), # 1: Baseboard top
        ( 1.55, 1.34), # 2: Lower panel top
        ( 1.58, 1.34), # 3: Shadow gap bottom
        ( 1.58, 1.365),# 4: Shadow gap top
        ( 1.55, 1.365),# 5: Upper panel bottom
        ( 1.55, 2.30), # 6: Upper panel top
        ( 1.48, 2.65), # 7: Shoulder
        ( 1.22, 2.95), # 8: Ceiling slope right
        ( 0.88, 3.25), # 9: Light trough right lip
        ( 0.86, 3.32), # 10: Light slot right
        ( 0.66, 3.35), # 11: Light slot left
        ( 0.63, 3.30), # 12: Light trough left lip
        ( 0.00, 3.42), # 13: Ceiling apex
        (-0.80, 3.40), # 14: Ceiling left
        (-1.60, 3.28), # 15: Ceiling left vault
        (-2.40, 3.05), # 16: Port cove
        (-3.20, 2.75), # 17: Port window top
    ]
    
    bm_main = bmesh.new()
    y_cuts = [-14.0, -11.0, -8.0, -5.0, -2.0, 1.0, 4.0, 7.0, 10.0]
    
    grid = []
    for y in y_cuts:
        row = []
        for x, z in main_profile:
            v = bm_main.verts.new((x, y, z))
            row.append(v)
        grid.append(row)
        
    for j in range(len(y_cuts) - 1):
        for i in range(len(main_profile) - 1):
            v1 = grid[j][i]
            v2 = grid[j][i+1]
            v3 = grid[j+1][i+1]
            v4 = grid[j+1][i]
            bm_main.faces.new([v1, v2, v3, v4])
            
    mesh_main = bpy.data.meshes.new("Mesh_Corridor_Ceiling_Wall")
    bm_main.to_mesh(mesh_main)
    bm_main.free()
    
    obj_main = bpy.data.objects.new("Corridor_Ceiling_Starboard", mesh_main)
    col_arch.objects.link(obj_main)
    obj_main.data.materials.append(mat_pvdf)
    for poly in obj_main.data.polygons:
        poly.use_smooth = True
        
    mod_es = obj_main.modifiers.new(name="EdgeSplit", type='EDGE_SPLIT')
    mod_es.split_angle = math.radians(30.0)

    # -------------------------------------------------------------
    # 4. PORT LOWER SILL
    # -------------------------------------------------------------
    port_sill_profile = [
        (-1.81, 0.00), # Baseboard
        (-2.30, 0.65), # Slanted kicker
        (-2.45, 0.65), # Lean ledge
        (-2.45, 0.72), # Window frame bottom
    ]
    
    bm_sill = bmesh.new()
    sill_grid = []
    for y in y_cuts:
        row = []
        for x, z in port_sill_profile:
            v = bm_sill.verts.new((x, y, z))
            row.append(v)
        sill_grid.append(row)
        
    for j in range(len(y_cuts) - 1):
        for i in range(len(port_sill_profile) - 1):
            v1 = sill_grid[j][i]
            v2 = sill_grid[j][i+1]
            v3 = sill_grid[j+1][i+1]
            v4 = sill_grid[j+1][i]
            bm_sill.faces.new([v1, v2, v3, v4])
            
    mesh_sill = bpy.data.meshes.new("Mesh_Port_Sill")
    bm_sill.to_mesh(mesh_sill)
    bm_sill.free()
    
    obj_sill = bpy.data.objects.new("Port_Lower_Sill", mesh_sill)
    col_arch.objects.link(obj_sill)
    obj_sill.data.materials.append(mat_pvdf)
    for poly in obj_sill.data.polygons:
        poly.use_smooth = True
        
    mod_es_sill = obj_sill.modifiers.new(name="EdgeSplit", type='EDGE_SPLIT')
    mod_es_sill.split_angle = math.radians(30.0)

    # -------------------------------------------------------------
    # 5. PORT WINDOW SYSTEM (Calibrated Rhythmic Bay Layout)
    # -------------------------------------------------------------
    # Bay 1 (foreground huge panoramic window): Y from -13.5m to -1.5m
    # Mullion 1: Y from -1.5m to -0.9m (located at screen-X ≈ 48%!)
    # Bay 2:     Y from -0.9m to +2.5m
    # Mullion 2: Y from +2.5m to +3.0m
    # Bay 3:     Y from +3.0m to +6.0m
    # Mullion 3: Y from +6.0m to +6.5m
    # Bay 4:     Y from +6.5m to +9.2m
    # Aft:       Y from +9.2m to +10.0m
    
    window_bays = [
        (-13.5, -1.5), # Bay 1 (Foreground huge window)
        (-0.9,   2.5), # Bay 2
        ( 3.0,   6.0), # Bay 3
        ( 6.5,   9.2), # Bay 4
    ]
    
    mullions = [
        (-14.0, -13.5),
        (-1.5,   -0.9), # Mullion 1
        ( 2.5,    3.0), # Mullion 2
        ( 6.0,    6.5), # Mullion 3
        ( 9.2,   10.0), # Aft Mullion
    ]
    
    def z_to_x(z):
        t = (z - 0.72) / (2.75 - 0.72)
        return -2.45 + t * (-3.20 - (-2.45))
        
    for idx, (my1, my2) in enumerate(mullions):
        bm_m = bmesh.new()
        v1 = bm_m.verts.new((z_to_x(0.72), my1, 0.72))
        v2 = bm_m.verts.new((z_to_x(0.72), my2, 0.72))
        v3 = bm_m.verts.new((z_to_x(2.75), my2, 2.75))
        v4 = bm_m.verts.new((z_to_x(2.75), my1, 2.75))
        bm_m.faces.new([v1, v2, v3, v4])
        
        mesh_m = bpy.data.meshes.new(f"Mesh_Mullion_{idx+1}")
        bm_m.to_mesh(mesh_m)
        bm_m.free()
        
        obj_m = bpy.data.objects.new(f"Mullion_{idx+1}", mesh_m)
        col_arch.objects.link(obj_m)
        obj_m.data.materials.append(mat_pvdf)
        for poly in obj_m.data.polygons:
            poly.use_smooth = True
        mod_m = obj_m.modifiers.new(name="EdgeSplit", type='EDGE_SPLIT')
        mod_m.split_angle = math.radians(30.0)

    for idx, (wy1, wy2) in enumerate(window_bays):
        pad_y = 0.16
        pad_z = 0.12
        y_min = wy1 + pad_y
        y_max = wy2 - pad_y
        z_min = 0.72 + pad_z
        z_max = 2.75 - pad_z
        r_corner = 0.40
        num_corner = 12
        
        pts_2d = []
        # BR
        for i in range(num_corner + 1):
            th = -math.pi/2 + (math.pi/2)*(i/num_corner)
            pts_2d.append((y_max - r_corner + r_corner*math.cos(th), z_min + r_corner + r_corner*math.sin(th)))
        # TR
        for i in range(num_corner + 1):
            th = 0 + (math.pi/2)*(i/num_corner)
            pts_2d.append((y_max - r_corner + r_corner*math.cos(th), z_max - r_corner + r_corner*math.sin(th)))
        # TL
        for i in range(num_corner + 1):
            th = math.pi/2 + (math.pi/2)*(i/num_corner)
            pts_2d.append((y_min + r_corner + r_corner*math.cos(th), z_max - r_corner + r_corner*math.sin(th)))
        # BL
        for i in range(num_corner + 1):
            th = math.pi + (math.pi/2)*(i/num_corner)
            pts_2d.append((y_min + r_corner + r_corner*math.cos(th), z_min + r_corner + r_corner*math.sin(th)))
            
        N = len(pts_2d)
        bm_w = bmesh.new()
        
        v_b_bl = bm_w.verts.new((z_to_x(0.72), wy1, 0.72))
        v_b_br = bm_w.verts.new((z_to_x(0.72), wy2, 0.72))
        v_b_tr = bm_w.verts.new((z_to_x(2.75), wy2, 2.75))
        v_b_tl = bm_w.verts.new((z_to_x(2.75), wy1, 2.75))
        
        ring0 = [bm_w.verts.new((z_to_x(pz), py, pz)) for py, pz in pts_2d]
        
        mid_y = (y_min + y_max) * 0.5
        mid_z = (z_min + z_max) * 0.5
        
        ring1 = [] # Bevel lip
        ring2 = [] # Gasket
        ring3 = [] # Glass
        
        for py, pz in pts_2d:
            px = z_to_x(pz)
            dy = py - mid_y
            dz = pz - mid_z
            dlen = math.sqrt(dy*dy + dz*dz)
            uy = dy / dlen
            uz = dz / dlen
            
            b_x = px - 0.08 * 0.938
            b_y = py - uy * 0.08
            b_z = pz - 0.08 * 0.347
            ring1.append(bm_w.verts.new((b_x, b_y, b_z)))
            
            g_x = b_x - 0.03 * 0.938
            g_y = b_y - uy * 0.02
            g_z = b_z - 0.03 * 0.347
            ring2.append(bm_w.verts.new((g_x, g_y, g_z)))
            
            gl_x = g_x - 0.02 * 0.938
            gl_y = g_y - uy * 0.01
            gl_z = g_z - 0.02 * 0.347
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
            z_to_x(mid_z) - 0.13 * 0.938,
            mid_y,
            mid_z - 0.13 * 0.347
        ))
        for i in range(N):
            ni = (i + 1) % N
            bm_w.faces.new([ring3[i], ring3[ni], v_gl_center])
            
        i_br = 0
        i_tr = num_corner
        i_tl = 2 * num_corner
        i_bl = 3 * num_corner
        
        for i in range(0, i_tr):
            bm_w.faces.new([v_b_br, ring0[i], ring0[i+1]])
        bm_w.faces.new([v_b_br, v_b_tr, ring0[i_tr]])
        
        for i in range(i_tr, i_tl):
            bm_w.faces.new([v_b_tr, ring0[i], ring0[i+1]])
        bm_w.faces.new([v_b_tr, v_b_tl, ring0[i_tl]])
        
        for i in range(i_tl, i_bl):
            bm_w.faces.new([v_b_tl, ring0[i], ring0[i+1]])
        bm_w.faces.new([v_b_tl, v_b_bl, ring0[i_bl]])
        
        for i in range(i_bl, N - 1):
            bm_w.faces.new([v_b_bl, ring0[i], ring0[i+1]])
        bm_w.faces.new([v_b_bl, ring0[N-1], ring0[0]])
        bm_w.faces.new([v_b_bl, v_b_br, ring0[0]])
        
        mesh_w = bpy.data.meshes.new(f"Mesh_Window_Bay_{idx+1}")
        bm_w.to_mesh(mesh_w)
        bm_w.free()
        
        obj_w = bpy.data.objects.new(f"Window_Bay_{idx+1}", mesh_w)
        col_arch.objects.link(obj_w)
        obj_w.data.materials.append(mat_pvdf)   # 0: PVDF
        obj_w.data.materials.append(mat_rubber) # 1: Rubber
        obj_w.data.materials.append(mat_glass)  # 2: Glass
        
        for p_idx, poly in enumerate(obj_w.data.polygons):
            poly.use_smooth = True
            if N <= p_idx < 3 * N:
                poly.material_index = 1
            elif 3 * N <= p_idx < 4 * N:
                poly.material_index = 2
            else:
                poly.material_index = 0
                
        mod_w = obj_w.modifiers.new(name="EdgeSplit", type='EDGE_SPLIT')
        mod_w.split_angle = math.radians(24.0)

    # -------------------------------------------------------------
    # 6. LINEAR LED CEILING LIGHT FIXTURES
    # -------------------------------------------------------------
    light_bars = [
        (-10.5, -8.5),
        (-7.8,  -5.8),
        (-5.0,  -3.0),
        (-2.2,  -0.2),
        ( 0.6,   2.6),
        ( 3.4,   5.4),
        ( 6.2,   8.2),
        ( 8.6,   9.8),
    ]
    
    for idx, (ly_start, ly_end) in enumerate(light_bars):
        bm_l = bmesh.new()
        lx1 = 0.67
        lx2 = 0.84
        lz1 = 3.34
        lz2 = 3.32
        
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
        area_light.size = 0.18
        area_light.size_y = (ly_end - ly_start)
        area_light.energy = 22.0
        area_light.color = (0.96, 0.98, 1.0)
        
        obj_al = bpy.data.objects.new(name=f"Area_Light_Obj_{idx+1}", object_data=area_light)
        obj_al.location = ((lx1+lx2)*0.5, (ly_start+ly_end)*0.5, (lz1+lz2)*0.5 - 0.03)
        obj_al.rotation_euler = (0.0, math.radians(16.0), 0.0)
        col_lights.objects.link(obj_al)

    # -------------------------------------------------------------
    # 7. AFT BULKHEAD & VIEWPORT DOORWAY
    # -------------------------------------------------------------
    bm_bulk = bmesh.new()
    bulk_pts = [
        (-1.81, 0.00),
        (-2.30, 0.65),
        (-2.45, 0.65),
        (-3.20, 2.75),
        (-2.40, 3.05),
        (-1.60, 3.28),
        (-0.80, 3.40),
        ( 0.00, 3.42),
        ( 0.63, 3.30),
        ( 0.88, 3.25),
        ( 1.22, 2.95),
        ( 1.48, 2.65),
        ( 1.55, 2.30),
        ( 1.55, 0.35),
        ( 1.61, 0.00),
    ]
    verts_bulk = [bm_bulk.verts.new((px, 9.8, pz)) for px, pz in bulk_pts]
    v_c = bm_bulk.verts.new((0.0, 9.8, 1.6))
    for i in range(len(verts_bulk) - 1):
        bm_bulk.faces.new([verts_bulk[i], verts_bulk[i+1], v_c])
    bm_bulk.faces.new([verts_bulk[-1], verts_bulk[0], v_c])
    
    mesh_bulk = bpy.data.meshes.new("Mesh_Aft_Bulkhead")
    bm_bulk.to_mesh(mesh_bulk)
    bm_bulk.free()
    
    obj_bulk = bpy.data.objects.new("Aft_Bulkhead", mesh_bulk)
    col_arch.objects.link(obj_bulk)
    obj_bulk.data.materials.append(mat_pvdf)
    
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 9.74, 1.35))
    door = bpy.context.active_object
    door.name = "Bulkhead_Door"
    door.scale = (1.40, 0.05, 2.30)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    col_arch.objects.link(door)
    bpy.context.scene.collection.objects.unlink(door)
    door.data.materials.append(mat_pvdf)
    
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=32,
        radius=0.28,
        depth=0.06,
        location=(0.0, 9.70, 1.45),
        rotation=(math.radians(90.0), 0.0, 0.0)
    )
    vp_ring = bpy.context.active_object
    vp_ring.name = "Viewport_Rim"
    col_arch.objects.link(vp_ring)
    bpy.context.scene.collection.objects.unlink(vp_ring)
    vp_ring.data.materials.append(mat_titanium)
    
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=32,
        radius=0.23,
        depth=0.03,
        location=(0.0, 9.71, 1.45),
        rotation=(math.radians(90.0), 0.0, 0.0)
    )
    vp_glass = bpy.context.active_object
    vp_glass.name = "Viewport_Glass"
    col_arch.objects.link(vp_glass)
    bpy.context.scene.collection.objects.unlink(vp_glass)
    vp_glass.data.materials.append(mat_glass)

    # -------------------------------------------------------------
    # 8. PLANET EARTH (Curved Horizon + Rayleigh Atmosphere)
    # -------------------------------------------------------------
    # Position Earth sphere: Center at (-38.0, 8.0, -51.5), Radius = 50.0m
    # Top vertex is at Z = -1.5m, so horizon passes at ~40%-60% window height!
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=128,
        ring_count=64,
        radius=50.0,
        location=(-38.0, 8.0, -51.5)
    )
    earth = bpy.context.active_object
    earth.name = "Planet_Earth"
    col_space.objects.link(earth)
    bpy.context.scene.collection.objects.unlink(earth)
    earth.data.materials.append(mat_earth)
    for poly in earth.data.polygons:
        poly.use_smooth = True
        
    earth.rotation_euler = (math.radians(18.0), math.radians(-12.0), math.radians(130.0))
    
    # Direct Solar Sun Key Light (Grazing Terminator)
    sun_data = bpy.data.lights.new(name="Sun_Key", type='SUN')
    sun_data.energy = 5.5
    sun_data.color = (1.0, 0.98, 0.95)
    sun_data.angle = math.radians(0.53)
    
    sun_obj = bpy.data.objects.new(name="Sun_Key_Obj", object_data=sun_data)
    sun_obj.rotation_euler = (math.radians(-28.0), math.radians(40.0), math.radians(-60.0))
    col_space.objects.link(sun_obj)
    
    # Soft 470nm Cyan Planetary Fill into windows (Camera Ray Inactive!)
    fill_data = bpy.data.lights.new(name="Earthshine_Fill", type='AREA')
    fill_data.shape = 'RECTANGLE'
    fill_data.size = 3.0
    fill_data.size_y = 18.0
    fill_data.color = (0.10, 0.58, 1.0) # 470nm Azure Cyan
    fill_data.energy = 95.0
    
    fill_obj = bpy.data.objects.new(name="Earthshine_Fill_Obj", object_data=fill_data)
    fill_obj.location = (-4.3, 0.0, 1.7)
    fill_obj.rotation_euler = (0.0, math.radians(-110.0), 0.0)
    fill_obj.visible_camera = False
    col_lights.objects.link(fill_obj)

    # -------------------------------------------------------------
    # 9. CAMERA SETUP
    # -------------------------------------------------------------
    cam_data = bpy.data.cameras.new(name="Observation_Camera")
    cam_data.lens = 17.5
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 20.25
    cam_data.clip_start = 0.1
    cam_data.clip_end = 300.0
    
    cam_obj = bpy.data.objects.new(name="Camera_Concourse", object_data=cam_data)
    cam_obj.location = (0.36, -7.20, 1.30)
    cam_obj.rotation_euler = (math.radians(90.0), 0.0, math.radians(-1.15))
    col_arch.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj
    
    # -------------------------------------------------------------
    # 10. RENDER & COLOR MANAGEMENT SETUP
    # -------------------------------------------------------------
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.render.threads_mode = 'AUTO'
    scene.cycles.samples = 36
    scene.cycles.preview_samples = 16
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 6
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = 8
    scene.cycles.blur_glossy = 0.5
    scene.cycles.use_light_tree = False
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = 'OPENIMAGEDENOISE'
    
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - High Contrast'
    scene.view_settings.exposure = -0.15
    
    world = create_starfield_world()
    scene.world = world
    
    try:
        bpy.ops.file.pack_all()
    except Exception as e:
        print("Pack note:", e)
        
    blend_path = os.path.abspath("scene.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"Saved {blend_path}")

if __name__ == "__main__":
    build_scene()
