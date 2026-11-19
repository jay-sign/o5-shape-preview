import bpy
import bmesh
import math
import os
import shape_tools as st
from mathutils import Vector, Euler, Matrix

def build_scene():
    st.reset()
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 32
    scene.cycles.preview_samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 6
    scene.cycles.glossy_bounces = 4
    scene.cycles.volume_bounces = 2
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 853
    scene.render.resolution_percentage = 100
    
    # AgX Color Management (Photographic dynamic range matching reference)
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - High Contrast'
    scene.view_settings.exposure = 0.25
    
    # Collections
    col_main = st.ensure_collection("EXP_Cappadocia_Hypogeum")
    col_geo = st.ensure_collection("ENV_ARCHITECTURE")
    col_props = st.ensure_collection("ENV_PROPS")
    col_lights = st.ensure_collection("ENV_LIGHTING")
    
    # -------------------------------------------------------------
    # 1. CAMERA SETUP (28mm Lens, Low Subterranean Perspective)
    # -------------------------------------------------------------
    cam_data = bpy.data.cameras.new("CAM_Main_Viewpoint")
    cam_data.lens = 26.5
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    cam_data.dof.use_dof = False
    
    cam_obj = bpy.data.objects.new("CAM_Main_Viewpoint", cam_data)
    cam_obj.location = Vector((0.05, -4.95, 1.18))
    cam_obj.rotation_euler = Euler((math.radians(87.2), math.radians(0.0), math.radians(0.8)), 'XYZ')
    bpy.context.scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj
    
    # -------------------------------------------------------------
    # 2. ARCH CUTTER HELPER
    # -------------------------------------------------------------
    def make_arch_cutter(name, width, height, y_start, y_end, center_x_start, center_x_end,
                         floor_z=-0.4, wall_ratio=0.45, segments=24, steps=12,
                         top_extra_w=0.0, z_start=0.0, z_end=0.0, round_top_exp=0.85,
                         floor_flare_in=0.14):
        bm = bmesh.new()
        hw = width / 2.0
        h_wall = height * wall_ratio
        h_arch = height - h_wall
        
        # Profile CCW with flared base (narrower at floor_z so resulting rock column flares out organically!)
        profile = [
            Vector((hw - floor_flare_in, 0, floor_z)),
            Vector((hw - floor_flare_in * 0.35, 0, floor_z + 0.35)),
            Vector((hw, 0, h_wall))
        ]
        for i in range(segments + 1):
            ang = (i / segments) * math.pi
            px = (hw + top_extra_w) * math.cos(ang)
            sin_val = math.sin(ang)
            pz = h_wall + h_arch * (sin_val ** round_top_exp)
            profile.append(Vector((px, 0, pz)))
        profile.append(Vector((-hw, 0, h_wall)))
        profile.append(Vector((-(hw - floor_flare_in * 0.35), 0, floor_z + 0.35)))
        profile.append(Vector((-(hw - floor_flare_in), 0, floor_z)))
        
        ring_verts = []
        for s in range(steps + 1):
            t = s / steps
            y = y_start + t * (y_end - y_start)
            cx = center_x_start + t * (center_x_end - center_x_start)
            cz = z_start + t * (z_end - z_start)
            verts = [bm.verts.new((p.x + cx, y, p.z + cz)) for p in profile]
            ring_verts.append(verts)
            
        for s in range(steps):
            r1 = ring_verts[s]
            r2 = ring_verts[s + 1]
            n = len(profile)
            for i in range(n - 1):
                bm.faces.new((r1[i], r2[i], r2[i+1], r1[i+1]))
            bm.faces.new((r1[-1], r2[-1], r2[0], r1[0]))
            
        bm.faces.new(ring_verts[0])
        bm.faces.new(list(reversed(ring_verts[-1])))
        
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        col_geo.objects.link(obj)
        return obj

    cutters = []
    
    # 1. Main Foreground Hall & Overhead Dome Vault
    hall = make_arch_cutter(
        name="Cutter_Main_Hall",
        width=11.2, height=2.90,
        y_start=-7.5, y_end=0.2,
        center_x_start=0.10, center_x_end=0.10,
        floor_z=-0.4, wall_ratio=0.45, segments=28, steps=18,
        top_extra_w=0.35, round_top_exp=0.86, floor_flare_in=0.12
    )
    cutters.append(hall)
    
    # 2. Portal A (Left Tunnel - Deep Dark Choke curving left)
    portal_a1 = make_arch_cutter(
        name="Cutter_Portal_A1",
        width=1.42, height=2.32,
        y_start=-0.3, y_end=2.0,
        center_x_start=-2.15, center_x_end=-2.30,
        floor_z=-0.4, wall_ratio=0.48, segments=22, steps=10, round_top_exp=0.88, floor_flare_in=0.18
    )
    cutters.append(portal_a1)
    
    portal_a2 = make_arch_cutter(
        name="Cutter_Portal_A2",
        width=1.28, height=2.15,
        y_start=1.8, y_end=6.5,
        center_x_start=-2.30, center_x_end=-3.10,
        floor_z=-0.4, wall_ratio=0.46, segments=18, steps=10, round_top_exp=0.90, floor_flare_in=0.12
    )
    cutters.append(portal_a2)

    # 3. Portal B (Center Chamber - Radiant Golden Room with Back Wall & Inner Niche)
    # Outer Doorway Arch
    portal_b1 = make_arch_cutter(
        name="Cutter_Portal_B1",
        width=1.38, height=2.42,
        y_start=-0.3, y_end=1.8,
        center_x_start=0.12, center_x_end=0.12,
        floor_z=-0.4, wall_ratio=0.48, segments=24, steps=10, round_top_exp=0.82, floor_flare_in=0.18
    )
    cutters.append(portal_b1)
    
    # Inner Chamber Cavity (terminating at y = 4.2 with back wall!)
    portal_b2 = make_arch_cutter(
        name="Cutter_Portal_B2",
        width=2.10, height=2.55,
        y_start=1.6, y_end=4.0,
        center_x_start=0.14, center_x_end=0.14,
        floor_z=-0.4, wall_ratio=0.48, segments=24, steps=10, round_top_exp=0.84, floor_flare_in=0.12
    )
    cutters.append(portal_b2)
    
    # Recessed inner arch niche in the back wall of Chamber B
    portal_b_niche = make_arch_cutter(
        name="Cutter_Portal_B_Niche",
        width=1.20, height=1.95,
        y_start=3.8, y_end=4.6,
        center_x_start=0.14, center_x_end=0.14,
        floor_z=-0.4, wall_ratio=0.45, segments=20, steps=6, round_top_exp=0.88, floor_flare_in=0.08
    )
    cutters.append(portal_b_niche)

    # 4. Portal C (Right Gallery - Sequential Receding Arches)
    # Tier 1 Outer Arch
    portal_c1 = make_arch_cutter(
        name="Cutter_Portal_C1",
        width=1.62, height=2.50,
        y_start=-0.3, y_end=1.8,
        center_x_start=2.25, center_x_end=2.45,
        floor_z=-0.4, wall_ratio=0.48, segments=22, steps=10, round_top_exp=0.85, floor_flare_in=0.18
    )
    cutters.append(portal_c1)
    
    # Intermediate chamber 1
    portal_c_mid1 = make_arch_cutter(
        name="Cutter_Portal_C_Mid1",
        width=1.85, height=2.48,
        y_start=1.6, y_end=2.8,
        center_x_start=2.45, center_x_end=2.75,
        floor_z=-0.4, wall_ratio=0.48, segments=20, steps=8, round_top_exp=0.85, floor_flare_in=0.12
    )
    cutters.append(portal_c_mid1)

    # Tier 2 Arch Rib
    portal_c2 = make_arch_cutter(
        name="Cutter_Portal_C2",
        width=1.42, height=2.34,
        y_start=2.6, y_end=4.0,
        center_x_start=2.75, center_x_end=3.15,
        floor_z=-0.4, wall_ratio=0.48, segments=20, steps=8, round_top_exp=0.86, floor_flare_in=0.14
    )
    cutters.append(portal_c2)
    
    # Intermediate chamber 2
    portal_c_mid2 = make_arch_cutter(
        name="Cutter_Portal_C_Mid2",
        width=1.65, height=2.30,
        y_start=3.8, y_end=5.2,
        center_x_start=3.15, center_x_end=3.65,
        floor_z=-0.4, wall_ratio=0.48, segments=18, steps=8, round_top_exp=0.86, floor_flare_in=0.10
    )
    cutters.append(portal_c_mid2)

    # Tier 3 Arch Rib & Glowing Deep Bend
    portal_c3 = make_arch_cutter(
        name="Cutter_Portal_C3",
        width=1.32, height=2.20,
        y_start=5.0, y_end=8.5,
        center_x_start=3.65, center_x_end=4.60,
        floor_z=-0.4, wall_ratio=0.48, segments=18, steps=10, round_top_exp=0.88, floor_flare_in=0.10
    )
    cutters.append(portal_c3)

    # 5. Right Wall Foreground Steps, Niche, and Framing Flank
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(3.30, -1.0, 1.35))
    right_alcove = bpy.context.active_object
    right_alcove.name = "Cutter_Right_Alcove"
    right_alcove.scale = (1.8, 3.2, 2.7)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    cutters.append(right_alcove)

    # Small rectangular Wall Niche on right wall
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(3.05, 0.8, 1.05))
    niche_c = bpy.context.active_object
    niche_c.name = "Cutter_Niche_C"
    niche_c.scale = (0.42, 0.52, 0.45)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    cutters.append(niche_c)

    # Rock-cut steps in right foreground
    for i, (sz, sx, sy) in enumerate([(0.16, 2.75, -0.65), (0.34, 3.02, -0.65), (0.52, 3.28, -0.65)]):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, sy, sz))
        step_cutter = bpy.context.active_object
        step_cutter.name = f"Cutter_Step_{i}"
        step_cutter.scale = (0.70, 1.25, 0.24)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        cutters.append(step_cutter)

    # Join all cutters into one unified cave interior
    bpy.ops.object.select_all(action='DESELECT')
    for c in cutters:
        c.select_set(True)
    bpy.context.view_layer.objects.active = cutters[0]
    bpy.ops.object.join()
    cave_shell = bpy.context.active_object
    cave_shell.name = "GEO_Subterranean_Shell"

    # Voxel remesh to fuse all cutters into seamless non-manifold geometry
    mod_rem = cave_shell.modifiers.new("RemeshCave", 'REMESH')
    mod_rem.mode = 'VOXEL'
    mod_rem.voxel_size = 0.035
    mod_rem.adaptivity = 0.0
    bpy.ops.object.modifier_apply(modifier="RemeshCave")

    # Flip normals so interior faces point INWARD towards camera and lights
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.flip_normals()
    bpy.ops.object.mode_set(mode='OBJECT')

    # Smooth modifier for organic fillets
    mod_smooth = cave_shell.modifiers.new("Smooth", 'SMOOTH')
    mod_smooth.factor = 0.60
    mod_smooth.iterations = 4
    bpy.ops.object.modifier_apply(modifier="Smooth")

    # Procedural Noise Displacement on Geometry (for authentic hand-hewn living rock facets)
    tex_displace = bpy.data.textures.new("Tex_Rock_Displace", 'CLOUDS')
    tex_displace.noise_scale = 0.40
    tex_displace.noise_depth = 3
    
    mod_disp = cave_shell.modifiers.new("RockDisplace", 'DISPLACE')
    mod_disp.texture = tex_displace
    mod_disp.strength = 0.018
    bpy.ops.object.modifier_apply(modifier="RockDisplace")

    cave_shell.data.polygons.foreach_set("use_smooth", [True] * len(cave_shell.data.polygons))
    cave_shell.data.update()

    # -------------------------------------------------------------
    # 3. TIRHAZ MILLSTONE (Authentic Round Chiseled Rolling Stone Door)
    # -------------------------------------------------------------
    bm_stone = bmesh.new()
    segments = 64
    r_outer = 0.70
    r_inner = 0.15
    half_th = 0.19
    
    front_outer = []
    front_inner = []
    back_outer = []
    back_inner = []
    
    for i in range(segments):
        ang = (i / segments) * 2.0 * math.pi
        ca = math.cos(ang)
        sa = math.sin(ang)
        # Subtle organic wobble on outer perimeter (round stone, not faceted)
        jit = 0.012 * math.sin(ang * 6.0) + 0.007 * math.cos(ang * 11.0) + 0.004 * math.sin(ang * 23.0)
        ro = r_outer + jit
        
        # Rounded-square center bore hole
        sq_fac = (math.cos(ang * 4.0)) * 0.025
        ri = r_inner + sq_fac
        
        front_outer.append(bm_stone.verts.new((ro * ca, ro * sa, half_th)))
        front_inner.append(bm_stone.verts.new((ri * ca, ri * sa, half_th)))
        back_outer.append(bm_stone.verts.new((ro * ca, ro * sa, -half_th)))
        back_inner.append(bm_stone.verts.new((ri * ca, ri * sa, -half_th)))
        
    for i in range(segments):
        i_next = (i + 1) % segments
        bm_stone.faces.new((front_outer[i], front_outer[i_next], front_inner[i_next], front_inner[i]))
        bm_stone.faces.new((back_inner[i], back_inner[i_next], back_outer[i_next], back_outer[i]))
        bm_stone.faces.new((front_outer[i], back_outer[i], back_outer[i_next], front_outer[i_next]))
        bm_stone.faces.new((front_inner[i], front_inner[i_next], back_inner[i_next], back_inner[i]))
        
    bmesh.ops.recalc_face_normals(bm_stone, faces=bm_stone.faces)
    mesh_stone = bpy.data.meshes.new("GEO_Tirhaz_Millstone")
    bm_stone.to_mesh(mesh_stone)
    bm_stone.free()
    
    millstone = bpy.data.objects.new("GEO_Tirhaz_Millstone", mesh_stone)
    col_props.objects.link(millstone)
    
    # Grounded on floor at Pillar 1 base
    millstone.location = Vector((-0.95, -0.45, 0.66))
    millstone.rotation_euler = Euler((math.radians(84.0), math.radians(-3.0), math.radians(14.0)), 'XYZ')
    
    mod_bev = millstone.modifiers.new("Bevel", 'BEVEL')
    mod_bev.width = 0.025
    mod_bev.segments = 3

    # Add subtle displace to millstone for authentic rough-chiseled face
    tex_stone_disp = bpy.data.textures.new("Tex_Stone_Displace", 'CLOUDS')
    tex_stone_disp.noise_scale = 0.15
    tex_stone_disp.noise_depth = 2
    mod_s_disp = millstone.modifiers.new("StoneDisplace", 'DISPLACE')
    mod_s_disp.texture = tex_stone_disp
    mod_s_disp.strength = 0.012

    # -------------------------------------------------------------
    # 4. PHOTOMETRIC LIGHTING SETUP
    # -------------------------------------------------------------
    def add_light(name, ltype, pos, color, energy, radius=0.15, spot_size=math.radians(50.0), spot_blend=0.4):
        ldata = bpy.data.lights.new(name, ltype)
        ldata.color = color
        ldata.energy = energy
        if ltype in ('POINT', 'SPOT'):
            ldata.shadow_soft_size = radius
        if ltype == 'SPOT':
            ldata.spot_size = spot_size
            ldata.spot_blend = spot_blend
        lobj = bpy.data.objects.new(name, ldata)
        lobj.location = pos
        col_lights.objects.link(lobj)
        return lobj

    # Light 1: Key Radiant Golden Hearth inside Portal B floor (2100K)
    l1 = add_light("LGT_PortalB_Hearth", 'POINT', Vector((0.14, 2.5, 0.10)),
                   color=(1.0, 0.52, 0.10), energy=950.0, radius=0.14)
                   
    l1_threshold = add_light("LGT_PortalB_Threshold", 'POINT', Vector((0.12, 0.6, 0.08)),
                             color=(1.0, 0.48, 0.10), energy=160.0, radius=0.20)

    # Light 2: Receding Tunnel Sequence (Portal C array)
    l2_a = add_light("LGT_TunnelC_01", 'POINT', Vector((2.35, 1.2, 0.45)),
                     color=(1.0, 0.55, 0.14), energy=90.0, radius=0.20)
    l2_b = add_light("LGT_TunnelC_02", 'POINT', Vector((2.95, 3.2, 0.65)),
                     color=(1.0, 0.58, 0.16), energy=260.0, radius=0.25)
    l2_c = add_light("LGT_TunnelC_03", 'POINT', Vector((3.80, 5.8, 0.85)),
                     color=(1.0, 0.54, 0.12), energy=520.0, radius=0.30)

    # Light 3: Left Void Accent / Negative Fill (Portal A)
    l3 = add_light("LGT_ChokeA_NegFill", 'POINT', Vector((-2.45, 2.8, 0.35)),
                   color=(1.0, 0.35, 0.05), energy=12.0, radius=0.40)

    # Light 4: Far Right Raking Graze (2800K grazing light raking the right wall & steps)
    l4 = add_light("LGT_RightWall_Rake", 'SPOT', Vector((3.4, -0.3, 1.55)),
                   color=(1.0, 0.68, 0.28), energy=420.0, radius=0.08,
                   spot_size=math.radians(70.0), spot_blend=0.35)
    l4.rotation_euler = Euler((math.radians(35.0), math.radians(18.0), math.radians(-125.0)), 'XYZ')

    # Light 5: Ceiling & Lichen Soft Warm Fill
    l5_ceil = add_light("LGT_Ceiling_Fill", 'POINT', Vector((-0.6, -2.2, 2.1)),
                        color=(1.0, 0.52, 0.18), energy=55.0, radius=1.8)

    # Light 6: Foreground Ambient Bounce (Warm GI bounce from main transit hall)
    l6_fg = add_light("LGT_Foreground_Ambient", 'POINT', Vector((0.0, -4.5, 1.4)),
                      color=(1.0, 0.46, 0.12), energy=42.0, radius=2.2)

    # -------------------------------------------------------------
    # 5. PROCEDURAL MATERIALS (Photorealistic Volcanic Tuff Ignimbrite)
    # -------------------------------------------------------------
    mat_tuff = bpy.data.materials.new("M_Volcanic_Tuff_Ignimbrite")
    nt = mat_tuff.node_tree
    nodes = nt.nodes
    links = nt.links
    nodes.clear()
    
    node_out = nodes.new('ShaderNodeOutputMaterial')
    node_bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    node_bsdf.inputs['Roughness'].default_value = 0.92
    node_bsdf.inputs['Specular IOR Level'].default_value = 0.30
    node_bsdf.inputs['Subsurface Weight'].default_value = 0.05
    node_bsdf.inputs['Subsurface Scale'].default_value = 0.02
    node_bsdf.inputs['Subsurface Radius'].default_value = (0.015, 0.008, 0.003)
    
    node_coord = nodes.new('ShaderNodeTexCoord')
    
    # 1. Base Ochre Sandstone / Tuff Matrix
    node_noise_macro = nodes.new('ShaderNodeTexNoise')
    node_noise_macro.inputs['Scale'].default_value = 1.8
    node_noise_macro.inputs['Detail'].default_value = 5.0
    node_noise_macro.inputs['Roughness'].default_value = 0.55
    links.new(node_coord.outputs['Object'], node_noise_macro.inputs['Vector'])
    
    node_ramp_base = nodes.new('ShaderNodeValToRGB')
    node_ramp_base.color_ramp.elements[0].position = 0.12
    node_ramp_base.color_ramp.elements[0].color = (0.46, 0.28, 0.14, 1.0) # Deep umber
    node_ramp_base.color_ramp.elements[1].position = 0.85
    node_ramp_base.color_ramp.elements[1].color = (0.76, 0.56, 0.35, 1.0) # Warm ochre buff
    links.new(node_noise_macro.outputs['Fac'], node_ramp_base.inputs['Fac'])
    
    # Ambient Occlusion for natural contact darkening
    node_ao = nodes.new('ShaderNodeAmbientOcclusion')
    node_ao.inputs['Distance'].default_value = 0.80
    node_ao.samples = 8
    
    node_ao_ramp = nodes.new('ShaderNodeValToRGB')
    node_ao_ramp.color_ramp.elements[0].position = 0.1
    node_ao_ramp.color_ramp.elements[0].color = (0.40, 0.22, 0.10, 1.0)
    node_ao_ramp.color_ramp.elements[1].position = 0.85
    node_ao_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    links.new(node_ao.outputs['AO'], node_ao_ramp.inputs['Fac'])
    
    node_mix_ao = nodes.new('ShaderNodeMix')
    node_mix_ao.data_type = 'RGBA'
    node_mix_ao.blend_type = 'MULTIPLY'
    node_mix_ao.inputs['Factor'].default_value = 0.55
    links.new(node_ramp_base.outputs['Color'], node_mix_ao.inputs['A'])
    links.new(node_ao_ramp.outputs['Color'], node_mix_ao.inputs['B'])
    
    # 2. Lithic fragments (basalt specks & pumice flecks)
    node_voronoi_clasts = nodes.new('ShaderNodeTexVoronoi')
    node_voronoi_clasts.inputs['Scale'].default_value = 75.0
    links.new(node_coord.outputs['Object'], node_voronoi_clasts.inputs['Vector'])
    
    node_ramp_clasts = nodes.new('ShaderNodeValToRGB')
    node_ramp_clasts.color_ramp.elements[0].position = 0.0
    node_ramp_clasts.color_ramp.elements[0].color = (0.12, 0.10, 0.09, 1.0) # Basalt flecks
    node_ramp_clasts.color_ramp.elements[1].position = 0.05
    node_ramp_clasts.color_ramp.elements[1].color = (0.92, 0.88, 0.82, 1.0) # Pumice lapilli
    node_ramp_clasts.color_ramp.elements.new(0.10)
    node_ramp_clasts.color_ramp.elements[2].color = (1.0, 1.0, 1.0, 1.0)
    links.new(node_voronoi_clasts.outputs['Distance'], node_ramp_clasts.inputs['Fac'])
    
    node_mix_clasts = nodes.new('ShaderNodeMix')
    node_mix_clasts.data_type = 'RGBA'
    node_mix_clasts.blend_type = 'MULTIPLY'
    node_mix_clasts.inputs['Factor'].default_value = 0.40
    links.new(node_mix_ao.outputs['Result'], node_mix_clasts.inputs['A'])
    links.new(node_ramp_clasts.outputs['Color'], node_mix_clasts.inputs['B'])
    
    # 3. Lichen Patina (Upper Left Ceiling & Arch Rim)
    node_vec_sub = nodes.new('ShaderNodeVectorMath')
    node_vec_sub.operation = 'DISTANCE'
    node_vec_sub.inputs[1].default_value = (-2.10, -0.6, 2.30)
    links.new(node_coord.outputs['Object'], node_vec_sub.inputs[0])
    
    node_lichen_ramp = nodes.new('ShaderNodeValToRGB')
    node_lichen_ramp.color_ramp.elements[0].position = 0.25
    node_lichen_ramp.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0)
    node_lichen_ramp.color_ramp.elements[1].position = 2.0
    node_lichen_ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)
    links.new(node_vec_sub.outputs['Value'], node_lichen_ramp.inputs['Fac'])
    
    node_noise_lichen = nodes.new('ShaderNodeTexNoise')
    node_noise_lichen.inputs['Scale'].default_value = 6.0
    node_noise_lichen.inputs['Detail'].default_value = 3.0
    links.new(node_coord.outputs['Object'], node_noise_lichen.inputs['Vector'])
    
    node_mix_lichen_fac = nodes.new('ShaderNodeMix')
    node_mix_lichen_fac.data_type = 'FLOAT'
    node_mix_lichen_fac.blend_type = 'MULTIPLY'
    node_mix_lichen_fac.inputs['Factor'].default_value = 1.0
    links.new(node_lichen_ramp.outputs['Color'], node_mix_lichen_fac.inputs['A'])
    links.new(node_noise_lichen.outputs['Fac'], node_mix_lichen_fac.inputs['B'])
    
    node_mix_lichen = nodes.new('ShaderNodeMix')
    node_mix_lichen.data_type = 'RGBA'
    node_mix_lichen.blend_type = 'MIX'
    links.new(node_mix_lichen_fac.outputs['Result'], node_mix_lichen.inputs['Factor'])
    links.new(node_mix_clasts.outputs['Result'], node_mix_lichen.inputs['A'])
    node_mix_lichen.inputs['B'].default_value = (0.28, 0.40, 0.16, 1.0) # Authentic olive moss
    
    links.new(node_mix_lichen.outputs['Result'], node_bsdf.inputs['Base Color'])
    
    # 4. Bump Mapping (Fine living rock grit + Adze tool texture + Micro porosity)
    node_bump_macro = nodes.new('ShaderNodeBump')
    node_bump_macro.inputs['Strength'].default_value = 0.40
    node_bump_macro.inputs['Distance'].default_value = 0.04
    
    node_noise_macro_bump = nodes.new('ShaderNodeTexNoise')
    node_noise_macro_bump.inputs['Scale'].default_value = 4.0
    node_noise_macro_bump.inputs['Detail'].default_value = 4.0
    links.new(node_coord.outputs['Object'], node_noise_macro_bump.inputs['Vector'])
    links.new(node_noise_macro_bump.outputs['Fac'], node_bump_macro.inputs['Height'])
    
    node_bump_adze = nodes.new('ShaderNodeBump')
    node_bump_adze.inputs['Strength'].default_value = 0.65
    node_bump_adze.inputs['Distance'].default_value = 0.025
    
    node_noise_adze = nodes.new('ShaderNodeTexNoise')
    node_noise_adze.inputs['Scale'].default_value = 35.0
    node_noise_adze.inputs['Detail'].default_value = 6.0
    node_noise_adze.inputs['Roughness'].default_value = 0.65
    links.new(node_coord.outputs['Object'], node_noise_adze.inputs['Vector'])
    links.new(node_noise_adze.outputs['Fac'], node_bump_adze.inputs['Height'])
    
    node_bump_fine = nodes.new('ShaderNodeBump')
    node_bump_fine.inputs['Strength'].default_value = 0.55
    node_bump_fine.inputs['Distance'].default_value = 0.008
    
    node_voronoi_pores = nodes.new('ShaderNodeTexVoronoi')
    node_voronoi_pores.inputs['Scale'].default_value = 180.0
    node_voronoi_pores.feature = 'DISTANCE_TO_EDGE'
    links.new(node_coord.outputs['Object'], node_voronoi_pores.inputs['Vector'])
    links.new(node_voronoi_pores.outputs['Distance'], node_bump_fine.inputs['Height'])
    
    links.new(node_bump_macro.outputs['Normal'], node_bump_adze.inputs['Normal'])
    links.new(node_bump_adze.outputs['Normal'], node_bump_fine.inputs['Normal'])
    links.new(node_bump_fine.outputs['Normal'], node_bsdf.inputs['Normal'])
    links.new(node_bsdf.outputs['BSDF'], node_out.inputs['Surface'])
    
    cave_shell.data.materials.append(mat_tuff)

    # Material 2: Tirhaz Millstone (Dense Andesite Stone matching cave palette)
    mat_stone = bpy.data.materials.new("M_Dense_Andesite_Stone")
    nt_s = mat_stone.node_tree
    nodes_s = nt_s.nodes
    links_s = nt_s.links
    nodes_s.clear()
    
    node_out_s = nodes_s.new('ShaderNodeOutputMaterial')
    node_bsdf_s = nodes_s.new('ShaderNodeBsdfPrincipled')
    node_bsdf_s.inputs['Roughness'].default_value = 0.92
    node_bsdf_s.inputs['Specular IOR Level'].default_value = 0.30
    
    node_coord_s = nodes_s.new('ShaderNodeTexCoord')
    
    node_noise_s = nodes_s.new('ShaderNodeTexNoise')
    node_noise_s.inputs['Scale'].default_value = 28.0
    node_noise_s.inputs['Detail'].default_value = 6.0
    node_noise_s.inputs['Roughness'].default_value = 0.65
    links_s.new(node_coord_s.outputs['Object'], node_noise_s.inputs['Vector'])
    
    node_ramp_s = nodes_s.new('ShaderNodeValToRGB')
    node_ramp_s.color_ramp.elements[0].position = 0.15
    node_ramp_s.color_ramp.elements[0].color = (0.50, 0.42, 0.32, 1.0)
    node_ramp_s.color_ramp.elements[1].position = 0.85
    node_ramp_s.color_ramp.elements[1].color = (0.78, 0.68, 0.54, 1.0)
    links_s.new(node_noise_s.outputs['Fac'], node_ramp_s.inputs['Fac'])
    
    links_s.new(node_ramp_s.outputs['Color'], node_bsdf_s.inputs['Base Color'])
    
    node_bump_s = nodes_s.new('ShaderNodeBump')
    node_bump_s.inputs['Strength'].default_value = 0.80
    node_bump_s.inputs['Distance'].default_value = 0.025
    links_s.new(node_noise_s.outputs['Fac'], node_bump_s.inputs['Height'])
    links_s.new(node_bump_s.outputs['Normal'], node_bsdf_s.inputs['Normal'])
    
    links_s.new(node_bsdf_s.outputs['BSDF'], node_out_s.inputs['Surface'])
    millstone.data.materials.append(mat_stone)

    # World background
    world = bpy.data.worlds.new("World_Subterranean")
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.015, 0.008, 0.004, 1.0)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.10
    scene.world = world

    st.export_blend("scene.blend")
    print("Hypogeum scene.py built & exported to scene.blend successfully!")

    # Render preview
    render_path = os.path.abspath("preview_perspective.png")
    scene.render.filepath = render_path
    bpy.ops.render.render(write_still=True)
    print(f"Render completed -> {render_path}")

if __name__ == "__main__":
    build_scene()
