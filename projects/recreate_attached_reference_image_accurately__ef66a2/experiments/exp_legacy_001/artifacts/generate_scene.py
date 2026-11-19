import bpy
import bmesh
import math
import os
from mathutils import Vector, Matrix, Euler

import test_earth_setup

def build_orbital_concourse():
    # Reset
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for block in bpy.data.meshes: bpy.data.meshes.remove(block)
    for block in bpy.data.materials: bpy.data.materials.remove(block)
    for block in bpy.data.textures: bpy.data.textures.remove(block)
    for block in bpy.data.images: bpy.data.images.remove(block)
    for block in bpy.data.lights: bpy.data.lights.remove(block)
    for block in bpy.data.cameras: bpy.data.cameras.remove(block)
    for block in bpy.data.collections: bpy.data.collections.remove(block)
    
    # Collections
    col_arch = bpy.data.collections.new("ENV_ARCHITECTURE")
    col_lights = bpy.data.collections.new("ENV_LIGHTING")
    col_space = bpy.data.collections.new("ENV_SPACE")
    bpy.context.scene.collection.children.link(col_arch)
    bpy.context.scene.collection.children.link(col_lights)
    bpy.context.scene.collection.children.link(col_space)
    
    # -------------------------------------------------------------
    # 1. MATERIALS DEFINITION
    # -------------------------------------------------------------
    # --- Mat 1: Aerospace PVDF Glossy White Cladding ---
    mat_pvdf = bpy.data.materials.new(name="Mat_PVDF_Wall_Panels")
    mat_pvdf.use_nodes = True
    n_pvdf = mat_pvdf.node_tree.nodes
    l_pvdf = mat_pvdf.node_tree.links
    n_pvdf.clear()
    
    out_pvdf = n_pvdf.new(type='ShaderNodeOutputMaterial')
    out_pvdf.location = (600, 0)
    
    bsdf_pvdf = n_pvdf.new(type='ShaderNodeBsdfPrincipled')
    bsdf_pvdf.location = (300, 0)
    bsdf_pvdf.inputs['Base Color'].default_value = (0.89, 0.91, 0.93, 1.0)
    bsdf_pvdf.inputs['Roughness'].default_value = 0.10
    bsdf_pvdf.inputs['Metallic'].default_value = 0.0
    bsdf_pvdf.inputs['IOR'].default_value = 1.52
    if 'Coat Weight' in bsdf_pvdf.inputs:
        bsdf_pvdf.inputs['Coat Weight'].default_value = 0.90
        bsdf_pvdf.inputs['Coat Roughness'].default_value = 0.03
    elif 'Clearcoat' in bsdf_pvdf.inputs:
        bsdf_pvdf.inputs['Clearcoat'].default_value = 0.90
        bsdf_pvdf.inputs['Clearcoat Roughness'].default_value = 0.03
        
    tc_pvdf = n_pvdf.new(type='ShaderNodeTexCoord')
    tc_pvdf.location = (-400, -200)
    noise_pvdf = n_pvdf.new(type='ShaderNodeTexNoise')
    noise_pvdf.location = (-200, -200)
    noise_pvdf.inputs['Scale'].default_value = 450.0
    noise_pvdf.inputs['Detail'].default_value = 4.0
    
    bump_pvdf = n_pvdf.new(type='ShaderNodeBump')
    bump_pvdf.location = (50, -200)
    bump_pvdf.inputs['Strength'].default_value = 0.010
    bump_pvdf.inputs['Distance'].default_value = 0.001
    
    l_pvdf.new(tc_pvdf.outputs['Object'], noise_pvdf.inputs['Vector'])
    l_pvdf.new(noise_pvdf.outputs['Fac'], bump_pvdf.inputs['Height'])
    l_pvdf.new(bump_pvdf.outputs['Normal'], bsdf_pvdf.inputs['Normal'])
    l_pvdf.new(bsdf_pvdf.outputs['BSDF'], out_pvdf.inputs['Surface'])
    
    # --- Mat 2: Monolithic Epoxy Deck (Dual-Zone Pedestrian Wear) ---
    mat_floor = bpy.data.materials.new(name="Mat_Epoxy_Floor_Deck")
    mat_floor.use_nodes = True
    n_fl = mat_floor.node_tree.nodes
    l_fl = mat_floor.node_tree.links
    n_fl.clear()
    
    out_fl = n_fl.new(type='ShaderNodeOutputMaterial')
    out_fl.location = (600, 0)
    
    bsdf_fl = n_fl.new(type='ShaderNodeBsdfPrincipled')
    bsdf_fl.location = (300, 0)
    bsdf_fl.inputs['Base Color'].default_value = (0.71, 0.74, 0.77, 1.0)
    bsdf_fl.inputs['Metallic'].default_value = 0.02
    bsdf_fl.inputs['IOR'].default_value = 1.54
    if 'Coat Weight' in bsdf_fl.inputs:
        bsdf_fl.inputs['Coat Weight'].default_value = 0.75
        bsdf_fl.inputs['Coat Roughness'].default_value = 0.04
    elif 'Clearcoat' in bsdf_fl.inputs:
        bsdf_fl.inputs['Clearcoat'].default_value = 0.75
        bsdf_fl.inputs['Clearcoat Roughness'].default_value = 0.04
        
    tc_fl = n_fl.new(type='ShaderNodeTexCoord')
    tc_fl.location = (-600, 0)
    sep_fl = n_fl.new(type='ShaderNodeSeparateXYZ')
    sep_fl.location = (-400, 100)
    
    ramp_fl = n_fl.new(type='ShaderNodeValToRGB')
    ramp_fl.location = (-200, 100)
    ramp_fl.color_ramp.elements[0].position = 0.0
    ramp_fl.color_ramp.elements[0].color = (0.12, 0.12, 0.12, 1.0) # glossy center wear lane
    ramp_fl.color_ramp.elements[1].position = 1.0
    ramp_fl.color_ramp.elements[1].color = (0.22, 0.22, 0.22, 1.0) # satin edge
    
    noise_fl = n_fl.new(type='ShaderNodeTexNoise')
    noise_fl.location = (-400, -200)
    noise_fl.inputs['Scale'].default_value = 240.0
    noise_fl.inputs['Detail'].default_value = 6.0
    
    bump_fl = n_fl.new(type='ShaderNodeBump')
    bump_fl.location = (50, -200)
    bump_fl.inputs['Strength'].default_value = 0.005
    bump_fl.inputs['Distance'].default_value = 0.001
    
    l_fl.new(tc_fl.outputs['Object'], sep_fl.inputs['Vector'])
    l_fl.new(sep_fl.outputs['X'], ramp_fl.inputs['Fac'])
    l_fl.new(ramp_fl.outputs['Color'], bsdf_fl.inputs['Roughness'])
    l_fl.new(tc_fl.outputs['Object'], noise_fl.inputs['Vector'])
    l_fl.new(noise_fl.outputs['Fac'], bump_fl.inputs['Height'])
    l_fl.new(bump_fl.outputs['Normal'], bsdf_fl.inputs['Normal'])
    l_fl.new(bsdf_fl.outputs['BSDF'], out_fl.inputs['Surface'])
    
    # --- Mat 3: Safety Copper / Orange Trim ---
    mat_copper = bpy.data.materials.new(name="Mat_Safety_Copper_Trim")
    mat_copper.use_nodes = True
    n_cop = mat_copper.node_tree.nodes
    l_cop = mat_copper.node_tree.links
    n_cop.clear()
    out_cop = n_cop.new(type='ShaderNodeOutputMaterial')
    bsdf_cop = n_cop.new(type='ShaderNodeBsdfPrincipled')
    bsdf_cop.inputs['Base Color'].default_value = (0.92, 0.32, 0.06, 1.0)
    bsdf_cop.inputs['Metallic'].default_value = 0.88
    bsdf_cop.inputs['Roughness'].default_value = 0.25
    l_cop.new(bsdf_cop.outputs['BSDF'], out_cop.inputs['Surface'])
    
    # --- Mat 4: Dark Charcoal Fluoroelastomer Gasket ---
    mat_rubber = bpy.data.materials.new(name="Mat_Dark_Rubber_Gasket")
    mat_rubber.use_nodes = True
    n_rub = mat_rubber.node_tree.nodes
    l_rub = mat_rubber.node_tree.links
    n_rub.clear()
    out_rub = n_rub.new(type='ShaderNodeOutputMaterial')
    bsdf_rub = n_rub.new(type='ShaderNodeBsdfPrincipled')
    bsdf_rub.inputs['Base Color'].default_value = (0.025, 0.025, 0.03, 1.0)
    bsdf_rub.inputs['Roughness'].default_value = 0.70
    bsdf_rub.inputs['Metallic'].default_value = 0.0
    l_rub.new(bsdf_rub.outputs['BSDF'], out_rub.inputs['Surface'])
    
    # --- Mat 5: Brushed Titanium ---
    mat_titanium = bpy.data.materials.new(name="Mat_Brushed_Titanium")
    mat_titanium.use_nodes = True
    n_ti = mat_titanium.node_tree.nodes
    l_ti = mat_titanium.node_tree.links
    n_ti.clear()
    out_ti = n_ti.new(type='ShaderNodeOutputMaterial')
    bsdf_ti = n_ti.new(type='ShaderNodeBsdfPrincipled')
    bsdf_ti.inputs['Base Color'].default_value = (0.75, 0.78, 0.81, 1.0)
    bsdf_ti.inputs['Metallic'].default_value = 0.85
    bsdf_ti.inputs['Roughness'].default_value = 0.22
    l_ti.new(bsdf_ti.outputs['BSDF'], out_ti.inputs['Surface'])
    
    # --- Mat 6: Fused Silica Window Glass ---
    mat_glass = bpy.data.materials.new(name="Mat_Fused_Silica_Glass")
    mat_glass.use_nodes = True
    n_gl = mat_glass.node_tree.nodes
    l_gl = mat_glass.node_tree.links
    n_gl.clear()
    
    out_gl = n_gl.new(type='ShaderNodeOutputMaterial')
    out_gl.location = (600, 0)
    
    mix_gl = n_gl.new(type='ShaderNodeMixShader')
    mix_gl.location = (350, 0)
    
    lp_gl = n_gl.new(type='ShaderNodeLightPath')
    lp_gl.location = (100, 200)
    
    transp_gl = n_gl.new(type='ShaderNodeBsdfTransparent')
    transp_gl.location = (100, -100)
    transp_gl.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
    
    bsdf_gl = n_gl.new(type='ShaderNodeBsdfPrincipled')
    bsdf_gl.location = (100, 50)
    bsdf_gl.inputs['Base Color'].default_value = (0.98, 1.0, 0.99, 1.0)
    bsdf_gl.inputs['Roughness'].default_value = 0.001
    bsdf_gl.inputs['IOR'].default_value = 1.458
    if 'Transmission Weight' in bsdf_gl.inputs:
        bsdf_gl.inputs['Transmission Weight'].default_value = 0.995
    elif 'Transmission' in bsdf_gl.inputs:
        bsdf_gl.inputs['Transmission'].default_value = 0.995
        
    l_gl.new(lp_gl.outputs['Is Shadow Ray'], mix_gl.inputs['Fac'])
    l_gl.new(bsdf_gl.outputs['BSDF'], mix_gl.inputs[1])
    l_gl.new(transp_gl.outputs['BSDF'], mix_gl.inputs[2])
    l_gl.new(mix_gl.outputs['Shader'], out_gl.inputs['Surface'])
    
    # --- Mat 7: Linear LED Polycarbonate Diffuser ---
    mat_led = bpy.data.materials.new(name="Mat_LED_Diffuser")
    mat_led.use_nodes = True
    n_led = mat_led.node_tree.nodes
    l_led = mat_led.node_tree.links
    n_led.clear()
    out_led = n_led.new(type='ShaderNodeOutputMaterial')
    em_led = n_led.new(type='ShaderNodeEmission')
    em_led.inputs['Color'].default_value = (0.96, 0.98, 1.00, 1.0)
    em_led.inputs['Strength'].default_value = 16.0
    l_led.new(em_led.outputs['Emission'], out_led.inputs['Surface'])
    
    # --- Mat 8: Ultra Photorealistic Earth Shader ---
    mat_earth = test_earth_setup.create_photorealistic_earth_shader()
    
    # -------------------------------------------------------------
    # 2. FLOOR DECK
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
    
    # -------------------------------------------------------------
    # 3. SAFETY COPPER STRIPS (Port & Starboard)
    # -------------------------------------------------------------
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
    # 4. STARBOARD WALL & VAULTED CEILING
    # -------------------------------------------------------------
    main_profile = [
        ( 1.61, 0.00), # 0: Stbd Baseboard bottom
        ( 1.55, 0.35), # 1: Baseboard top
        ( 1.55, 1.34), # 2: Lower panel top
        ( 1.58, 1.34), # 3: Shadow gap bottom
        ( 1.58, 1.365),# 4: Shadow gap top
        ( 1.55, 1.365),# 5: Upper panel bottom
        ( 1.55, 2.30), # 6: Upper panel top
        ( 1.48, 2.65), # 7: Shoulder curve
        ( 1.22, 2.95), # 8: Ceiling slope right
        ( 0.88, 3.25), # 9: Light trough right lip
        ( 0.86, 3.32), # 10: Light slot right
        ( 0.66, 3.35), # 11: Light slot left
        ( 0.63, 3.30), # 12: Light trough left lip
        ( 0.00, 3.42), # 13: Ceiling apex center
        (-0.80, 3.40), # 14: Ceiling left
        (-1.60, 3.28), # 15: Ceiling left vault
        (-2.40, 3.05), # 16: Port cove
        (-3.20, 2.75), # 17: Port window top junction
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
        
    # -------------------------------------------------------------
    # 5. PORT LOWER SILL & KICKBOARD
    # -------------------------------------------------------------
    port_sill_profile = [
        (-1.81, 0.00), # 0: Baseboard bottom
        (-2.30, 0.65), # 1: Slanted kickboard top
        (-2.45, 0.65), # 2: Observation lean ledge
        (-2.45, 0.72), # 3: Window bottom frame lip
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

    # -------------------------------------------------------------
    # 6. PORT WINDOW SYSTEM (4 Observation Bays + Mullions)
    # -------------------------------------------------------------
    # Bay 1 (foreground) extends from Y = -13.5m to Y = -3.2m
    # Mullion 1: Y from -3.2m to -2.6m
    # Bay 2: Y from -2.6m to +1.2m
    # Mullion 2: Y from +1.2m to +1.7m
    # Bay 3: Y from +1.7m to +5.2m
    # Mullion 3: Y from +5.2m to +5.7m
    # Bay 4: Y from +5.7m to +9.2m
    # Bulkhead end: Y from +9.2m to +10.0m
    
    window_bays = [
        (-13.5, -3.2), # Bay 1 (Foreground huge window)
        (-2.6,   1.2), # Bay 2
        ( 1.7,   5.2), # Bay 3
        ( 5.7,   9.2), # Bay 4
    ]
    
    mullions = [
        (-14.0, -13.5),
        (-3.2,   -2.6), # Mullion 1
        ( 1.2,    1.7), # Mullion 2
        ( 5.2,    5.7), # Mullion 3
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

    for idx, (wy1, wy2) in enumerate(window_bays):
        pad_y = 0.16
        pad_z = 0.12
        y_min = wy1 + pad_y
        y_max = wy2 - pad_y
        z_min = 0.72 + pad_z
        z_max = 2.75 - pad_z
        r_corner = 0.40
        num_corner = 10
        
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
            
            # Bevel lip
            b_x = px - 0.08 * 0.938
            b_y = py - uy * 0.08
            b_z = pz - 0.08 * 0.347
            ring1.append(bm_w.verts.new((b_x, b_y, b_z)))
            
            # Gasket
            g_x = b_x - 0.03 * 0.938
            g_y = b_y - uy * 0.02
            g_z = b_z - 0.03 * 0.347
            ring2.append(bm_w.verts.new((g_x, g_y, g_z)))
            
            # Glass
            gl_x = g_x - 0.02 * 0.938
            gl_y = g_y - uy * 0.01
            gl_z = g_z - 0.02 * 0.347
            ring3.append(bm_w.verts.new((gl_x, gl_y, gl_z)))
            
        # Bevel Quads
        for i in range(N):
            ni = (i + 1) % N
            bm_w.faces.new([ring0[i], ring0[ni], ring1[ni], ring1[i]])
            
        # Gasket Quads
        for i in range(N):
            ni = (i + 1) % N
            bm_w.faces.new([ring1[i], ring1[ni], ring2[ni], ring2[i]])
            
        # Gasket Step
        for i in range(N):
            ni = (i + 1) % N
            bm_w.faces.new([ring2[i], ring2[ni], ring3[ni], ring3[i]])
            
        # Glass Pane
        v_gl_center = bm_w.verts.new((
            z_to_x(mid_z) - 0.13 * 0.938,
            mid_y,
            mid_z - 0.13 * 0.347
        ))
        for i in range(N):
            ni = (i + 1) % N
            bm_w.faces.new([ring3[i], ring3[ni], v_gl_center])
            
        # Surrounding Outer Wall Faces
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

    # -------------------------------------------------------------
    # 7. LINEAR LED CEILING LIGHT FIXTURES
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
        
        # Area fill light
        area_light = bpy.data.lights.new(name=f"Area_LED_{idx+1}", type='AREA')
        area_light.shape = 'RECTANGLE'
        area_light.size = 0.18
        area_light.size_y = (ly_end - ly_start)
        area_light.energy = 38.0
        area_light.color = (0.96, 0.98, 1.0)
        
        obj_al = bpy.data.objects.new(name=f"Area_Light_Obj_{idx+1}", object_data=area_light)
        obj_al.location = ((lx1+lx2)*0.5, (ly_start+ly_end)*0.5, (lz1+lz2)*0.5 - 0.03)
        obj_al.rotation_euler = (0.0, math.radians(16.0), 0.0)
        col_lights.objects.link(obj_al)

    # -------------------------------------------------------------
    # 8. AFT BULKHEAD & AIRTIGHT VIEWPORT DOORWAY (Y = +9.8m)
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
    
    # Door panel
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 9.74, 1.35))
    door = bpy.context.active_object
    door.name = "Bulkhead_Door"
    door.scale = (1.40, 0.05, 2.30)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    col_arch.objects.link(door)
    bpy.context.scene.collection.objects.unlink(door)
    door.data.materials.append(mat_pvdf)
    
    # Viewport Titanium Rim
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
    
    # Viewport Glass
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
    # 9. PLANET EARTH & CELESTIAL ENVIRONMENT
    # -------------------------------------------------------------
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=128,
        ring_count=64,
        radius=50.0,
        location=(-46.0, 6.0, -37.0)
    )
    earth = bpy.context.active_object
    earth.name = "Planet_Earth"
    col_space.objects.link(earth)
    bpy.context.scene.collection.objects.unlink(earth)
    earth.data.materials.append(mat_earth)
    for poly in earth.data.polygons:
        poly.use_smooth = True
        
    earth.rotation_euler = (math.radians(16.0), math.radians(-12.0), math.radians(135.0))
    
    # Direct Solar Key Light (Grazing Sun on Earth)
    sun_data = bpy.data.lights.new(name="Sun_Key", type='SUN')
    sun_data.energy = 6.0
    sun_data.color = (1.0, 0.98, 0.95)
    sun_data.angle = math.radians(0.53)
    
    sun_obj = bpy.data.objects.new(name="Sun_Key_Obj", object_data=sun_data)
    sun_obj.rotation_euler = (math.radians(-24.0), math.radians(35.0), math.radians(-55.0))
    col_space.objects.link(sun_obj)
    
    # Soft 470nm Cyan Planetary Fill into windows
    fill_data = bpy.data.lights.new(name="Earthshine_Fill", type='AREA')
    fill_data.shape = 'RECTANGLE'
    fill_data.size = 3.0
    fill_data.size_y = 18.0
    fill_data.color = (0.16, 0.65, 1.0) # Vibrant 470nm Azure Cyan
    fill_data.energy = 85.0
    
    fill_obj = bpy.data.objects.new(name="Earthshine_Fill_Obj", object_data=fill_data)
    fill_obj.location = (-4.3, 0.0, 1.7)
    fill_obj.rotation_euler = (0.0, math.radians(-110.0), 0.0)
    col_lights.objects.link(fill_obj)

    # -------------------------------------------------------------
    # 10. CINEMATIC CAMERA SETUP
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
    # 11. RENDER & COLOR MANAGEMENT SETUP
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
    scene.view_settings.exposure = 0.0
    
    world = bpy.data.worlds.new(name="Space_World")
    world.use_nodes = True
    bg = world.node_tree.nodes['Background']
    bg.inputs['Color'].default_value = (0.0001, 0.0002, 0.0005, 1.0)
    bg.inputs['Strength'].default_value = 1.0
    scene.world = world
    
    try:
        bpy.ops.file.pack_all()
    except Exception as e:
        print("Pack note:", e)
        
    blend_path = os.path.abspath("scene.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"Saved {blend_path}")

if __name__ == "__main__":
    build_orbital_concourse()
