import bpy
import bmesh
import math
import os
import sys
from mathutils import Vector, Euler, Matrix

def build_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 64
    scene.cycles.preview_samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 10
    scene.cycles.diffuse_bounces = 8
    scene.cycles.glossy_bounces = 4
    scene.cycles.volume_bounces = 2
    scene.cycles.transparent_max_bounces = 4
    
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 853
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    
    # AgX Color Management (Photographic dynamic range matching reference)
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - High Contrast'
    scene.view_settings.exposure = 0.40
    
    # Collections
    col_main = bpy.data.collections.new("EXP_Cappadocia_Hypogeum")
    bpy.context.scene.collection.children.link(col_main)
    
    col_geo = bpy.data.collections.new("ENV_ARCHITECTURE")
    col_props = bpy.data.collections.new("ENV_PROPS")
    col_lights = bpy.data.collections.new("ENV_LIGHTING")
    
    col_main.children.link(col_geo)
    col_main.children.link(col_props)
    col_main.children.link(col_lights)
    
    # -------------------------------------------------------------
    # 1. CAMERA SETUP (Matching Reference Framing: 24.5mm, Low Subterranean Angle)
    # -------------------------------------------------------------
    cam_data = bpy.data.cameras.new("CAM_Main_Viewpoint")
    cam_data.lens = 24.5
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    cam_data.dof.use_dof = False
    
    cam_obj = bpy.data.objects.new("CAM_Main_Viewpoint", cam_data)
    cam_obj.location = Vector((0.02, -4.30, 1.14))
    cam_obj.rotation_euler = Euler((math.radians(86.8), math.radians(0.0), math.radians(0.2)), 'XYZ')
    col_main.objects.link(cam_obj)
    scene.camera = cam_obj
    
    # -------------------------------------------------------------
    # 2. ARCH CUTTER HELPER (Organic Subtractive Vault Profiles)
    # -------------------------------------------------------------
    def make_arch_cutter(name, width, height, y_start, y_end, center_x_start, center_x_end,
                         floor_z=-0.4, wall_ratio=0.38, segments=30, steps=20,
                         top_extra_w=0.0, z_start=0.0, z_end=0.0, round_top_exp=0.78,
                         floor_flare_in=0.22, x_curve_fn=None):
        bm = bmesh.new()
        hw = width / 2.0
        h_wall = height * wall_ratio
        h_arch = height - h_wall
        
        # Profile CCW with flared base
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
            if x_curve_fn:
                cx = x_curve_fn(t)
            else:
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
    
    # 1. Main Foreground Hall & Overhead Dome Vault (Continuous grand dome ceiling)
    hall = make_arch_cutter(
        name="Cutter_Main_Hall",
        width=11.2, height=3.85,
        y_start=-6.5, y_end=0.2,
        center_x_start=0.08, center_x_end=0.08,
        floor_z=-0.4, wall_ratio=0.34, segments=36, steps=24,
        top_extra_w=0.70, round_top_exp=0.72, floor_flare_in=0.18
    )
    cutters.append(hall)
    
    # 2. Portal A (Left Tunnel - Defensive Dark Choke)
    # Center X = -2.15
    portal_a1 = make_arch_cutter(
        name="Cutter_Portal_A1",
        width=1.75, height=2.68,
        y_start=-0.3, y_end=2.2,
        center_x_start=-2.15, center_x_end=-2.35,
        floor_z=-0.4, wall_ratio=0.45, segments=26, steps=12, round_top_exp=0.82, floor_flare_in=0.22
    )
    cutters.append(portal_a1)
    
    portal_a2 = make_arch_cutter(
        name="Cutter_Portal_A2",
        width=1.40, height=2.25,
        y_start=2.0, y_end=7.0,
        center_x_start=-2.35, center_x_end=-3.15,
        floor_z=-0.4, wall_ratio=0.45, segments=20, steps=12, round_top_exp=0.88, floor_flare_in=0.12
    )
    cutters.append(portal_a2)

    # 3. Portal B (Center Chamber - Radiant Golden Hearth)
    # Center X = 0.05
    portal_b1 = make_arch_cutter(
        name="Cutter_Portal_B1",
        width=1.50, height=2.80,
        y_start=-0.3, y_end=2.0,
        center_x_start=0.05, center_x_end=0.05,
        floor_z=-0.4, wall_ratio=0.48, segments=28, steps=12, round_top_exp=0.74, floor_flare_in=0.22
    )
    cutters.append(portal_b1)
    
    # Inner Chamber room (wider vaulted room inside)
    portal_b2 = make_arch_cutter(
        name="Cutter_Portal_B2",
        width=2.65, height=2.95,
        y_start=1.8, y_end=5.4,
        center_x_start=0.06, center_x_end=0.08,
        floor_z=-0.4, wall_ratio=0.48, segments=28, steps=14, round_top_exp=0.78, floor_flare_in=0.12
    )
    cutters.append(portal_b2)
    
    # Inner portal in back wall of chamber B
    portal_b3 = make_arch_cutter(
        name="Cutter_Portal_B3",
        width=1.38, height=2.22,
        y_start=5.2, y_end=7.5,
        center_x_start=0.08, center_x_end=0.08,
        floor_z=-0.4, wall_ratio=0.46, segments=20, steps=8, round_top_exp=0.90, floor_flare_in=0.10
    )
    cutters.append(portal_b3)

    # 4. Portal C (Right Gallery - Sequential Receding S-Curve with 4 Distinct Stepped Arch Ribs)
    # Tier 1: Outer Entrance Arch (Center X = 2.18)
    portal_c1 = make_arch_cutter(
        name="Cutter_Portal_C1",
        width=1.90, height=2.85,
        y_start=-0.3, y_end=1.8,
        center_x_start=2.18, center_x_end=2.45,
        floor_z=-0.4, wall_ratio=0.48, segments=28, steps=12, round_top_exp=0.78, floor_flare_in=0.24
    )
    cutters.append(portal_c1)
    
    # Tier 2: Second Arch Rib
    portal_c2 = make_arch_cutter(
        name="Cutter_Portal_C2",
        width=1.65, height=2.58,
        y_start=1.6, y_end=3.8,
        center_x_start=2.45, center_x_end=3.00,
        floor_z=-0.4, wall_ratio=0.48, segments=24, steps=12, round_top_exp=0.82, floor_flare_in=0.16
    )
    cutters.append(portal_c2)
    
    # Tier 3: Third Arch Rib & Curve
    portal_c3 = make_arch_cutter(
        name="Cutter_Portal_C3",
        width=1.48, height=2.40,
        y_start=3.6, y_end=6.0,
        center_x_start=3.00, center_x_end=3.80,
        floor_z=-0.4, wall_ratio=0.48, segments=22, steps=12, round_top_exp=0.86, floor_flare_in=0.12
    )
    cutters.append(portal_c3)
    
    # Tier 4: Deep glowing bend curving further right
    portal_c4 = make_arch_cutter(
        name="Cutter_Portal_C4",
        width=1.38, height=2.25,
        y_start=5.8, y_end=9.5,
        center_x_start=3.80, center_x_end=4.85,
        floor_z=-0.4, wall_ratio=0.48, segments=20, steps=12, round_top_exp=0.88, floor_flare_in=0.10
    )
    cutters.append(portal_c4)

    # 5. Right Wall Framing & Steps
    # Arched niche on right wall
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(2.85, 1.1, 1.15))
    niche_c = bpy.context.active_object
    niche_c.name = "Cutter_Niche_C"
    niche_c.scale = (0.40, 0.60, 0.50)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    cutters.append(niche_c)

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
    mod_rem.voxel_size = 0.026
    mod_rem.adaptivity = 0.0
    bpy.ops.object.modifier_apply(modifier="RemeshCave")

    # Flip normals so interior faces point INWARD towards camera and lights
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.flip_normals()
    bpy.ops.object.mode_set(mode='OBJECT')

    # Smooth modifier for organic fillets
    mod_smooth = cave_shell.modifiers.new("Smooth", 'SMOOTH')
    mod_smooth.factor = 0.50
    mod_smooth.iterations = 3
    bpy.ops.object.modifier_apply(modifier="Smooth")

    # Procedural Noise Displacement on Geometry (for authentic hand-hewn living rock facets)
    tex_displace = bpy.data.textures.new("Tex_Rock_Displace", 'CLOUDS')
    tex_displace.noise_scale = 0.20
    tex_displace.noise_depth = 3
    
    mod_disp = cave_shell.modifiers.new("RockDisplace", 'DISPLACE')
    mod_disp.texture = tex_displace
    mod_disp.strength = 0.030
    bpy.ops.object.modifier_apply(modifier="RockDisplace")

    cave_shell.data.polygons.foreach_set("use_smooth", [True] * len(cave_shell.data.polygons))
    cave_shell.data.update()

    # -------------------------------------------------------------
    # 3. RIGHT ROCK-CUT STEPS & LEDGE (ADDITIVE SUBTRACTIVE GEOMETRY)
    # -------------------------------------------------------------
    bm_steps = bmesh.new()
    # Step 1 (Lower step)
    step1 = bmesh.ops.create_cube(bm_steps, size=1.0)
    for v in step1['verts']:
        v.co.x = v.co.x * 0.70 + 2.55
        v.co.y = v.co.y * 1.40 - 0.70
        v.co.z = v.co.z * 0.22 - 0.29
        
    # Step 2 (Upper step)
    step2 = bmesh.ops.create_cube(bm_steps, size=1.0)
    for v in step2['verts']:
        v.co.x = v.co.x * 0.70 + 2.95
        v.co.y = v.co.y * 1.40 - 0.70
        v.co.z = v.co.z * 0.42 - 0.19

    bmesh.ops.recalc_face_normals(bm_steps, faces=bm_steps.faces)
    mesh_steps = bpy.data.meshes.new("GEO_Rock_Steps")
    bm_steps.to_mesh(mesh_steps)
    bm_steps.free()
    
    steps_obj = bpy.data.objects.new("GEO_Rock_Steps", mesh_steps)
    col_geo.objects.link(steps_obj)
    
    mod_sbev = steps_obj.modifiers.new("Bevel", 'BEVEL')
    mod_sbev.width = 0.06
    mod_sbev.segments = 4
    
    mod_ssub = steps_obj.modifiers.new("Subsurf", 'SUBSURF')
    mod_ssub.levels = 1
    
    tex_step_disp = bpy.data.textures.new("Tex_Step_Disp", 'CLOUDS')
    tex_step_disp.noise_scale = 0.15
    mod_sdisp = steps_obj.modifiers.new("Displace", 'DISPLACE')
    mod_sdisp.texture = tex_step_disp
    mod_sdisp.strength = 0.015

    # -------------------------------------------------------------
    # 4. TIRHAZ MILLSTONE (ROLLING STONE DOOR) - FULLY GROUNDED & AUTHENTIC
    # -------------------------------------------------------------
    bm_stone = bmesh.new()
    segments = 64
    r_outer = 0.63
    r_inner = 0.135
    half_th = 0.17
    
    front_outer = []
    front_inner = []
    back_outer = []
    back_inner = []
    
    for i in range(segments):
        ang = (i / segments) * 2.0 * math.pi
        ca = math.cos(ang)
        sa = math.sin(ang)
        # Organic edge chipping and natural stone irregularities
        jit = 0.015 * math.sin(ang * 4.0) + 0.008 * math.cos(ang * 11.0) + 0.004 * math.sin(ang * 23.0)
        ro = r_outer + jit
        # Clean circular bore hole with subtle chiseled facets
        ri = r_inner + 0.004 * math.cos(ang * 8.0)
        
        face_puff = 0.010 * (1.0 - (ro / r_outer))
        
        front_outer.append(bm_stone.verts.new((ro * ca, ro * sa, half_th + face_puff)))
        front_inner.append(bm_stone.verts.new((ri * ca, ri * sa, half_th)))
        back_outer.append(bm_stone.verts.new((ro * ca, ro * sa, -half_th - face_puff)))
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
    
    # Grounded on floor at left archway / pillar base (Floor is at Z = -0.40)
    # Positioned matching reference image (leaning against left pillar base, lower left third)
    millstone.rotation_euler = Euler((math.radians(83.0), math.radians(-2.0), math.radians(24.0)), 'XYZ')
    millstone.location = Vector((-1.38, -0.75, 0.240))
    
    mod_bev = millstone.modifiers.new("Bevel", 'BEVEL')
    mod_bev.width = 0.026
    mod_bev.segments = 4
    
    mod_sub = millstone.modifiers.new("Subsurf", 'SUBSURF')
    mod_sub.levels = 1
    mod_sub.render_levels = 2
    
    tex_stone_disp = bpy.data.textures.new("Tex_Stone_Disp", 'STUCCI')
    tex_stone_disp.noise_scale = 0.06
    mod_sdisp = millstone.modifiers.new("StoneDisplace", 'DISPLACE')
    mod_sdisp.texture = tex_stone_disp
    mod_sdisp.strength = 0.012

    # -------------------------------------------------------------
    # 5. PHOTOMETRIC LIGHTING SETUP (PRECISE CHIAROSCURO & WARMTH)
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

    # 1. Primary Central Radiant Hearth (Golden Floor Glow inside Portal B)
    # 2050K intense warm golden glow
    l1 = add_light("LGT_PortalB_Hearth", 'POINT', Vector((0.08, 2.6, -0.22)),
                   color=(1.0, 0.50, 0.08), energy=440.0, radius=0.18)
                   
    # Spill at portal B threshold creating the glowing pool on the floor
    l1_spill = add_light("LGT_PortalB_Spill", 'POINT', Vector((0.06, 0.7, -0.28)),
                         color=(1.0, 0.44, 0.06), energy=45.0, radius=0.25)
                         
    # Soft backlight inside chamber B back room
    l1_back = add_light("LGT_PortalB_Back", 'POINT', Vector((0.08, 5.5, 0.30)),
                        color=(1.0, 0.38, 0.05), energy=65.0, radius=0.35)

    # 2. Receding Tunnel Sequence (Portal C array - warm indirect grazing along right wall)
    l2_a = add_light("LGT_TunnelC_01", 'POINT', Vector((2.35, 1.4, 0.30)),
                     color=(1.0, 0.52, 0.12), energy=35.0, radius=0.25)
    l2_b = add_light("LGT_TunnelC_02", 'POINT', Vector((2.95, 3.2, 0.40)),
                     color=(1.0, 0.54, 0.14), energy=65.0, radius=0.30)
    l2_c = add_light("LGT_TunnelC_03", 'POINT', Vector((3.75, 5.5, 0.55)),
                     color=(1.0, 0.50, 0.10), energy=110.0, radius=0.35)
    l2_d = add_light("LGT_TunnelC_04", 'POINT', Vector((4.65, 8.0, 0.70)),
                     color=(1.0, 0.46, 0.08), energy=150.0, radius=0.40)

    # 3. Left Void Accent / Negative Fill (Portal A)
    l3 = add_light("LGT_ChokeA_NegFill", 'POINT', Vector((-2.55, 3.0, 0.0)),
                   color=(1.0, 0.30, 0.03), energy=3.0, radius=0.45)

    # 4. Far Right Raking Graze (2900K intense grazing light raking the right wall & steps)
    l4 = add_light("LGT_RightWall_Rake", 'SPOT', Vector((3.20, -0.6, 1.10)),
                   color=(1.0, 0.72, 0.30), energy=560.0, radius=0.08,
                   spot_size=math.radians(75.0), spot_blend=0.35)
    l4.rotation_euler = Euler((math.radians(35.0), math.radians(20.0), math.radians(-125.0)), 'XYZ')

    # 5. Foreground Ambient Bounce (Gentle warm fill behind camera)
    l6_fg = add_light("LGT_Foreground_Ambient", 'POINT', Vector((0.0, -4.2, 1.05)),
                      color=(1.0, 0.46, 0.12), energy=38.0, radius=2.5)

    # Dedicated soft bounce for millstone face so its rough texture and hole are beautifully revealed
    l_stone = add_light("LGT_Millstone_Bounce", 'POINT', Vector((-0.95, -2.0, 0.55)),
                        color=(1.0, 0.48, 0.14), energy=28.0, radius=1.2)

    # 6. Upper Vaults & Lichen Soft Warm Fill (Brings out the grand overhead ceiling & green lichen)
    l_vault = add_light("LGT_Vault_Ambient", 'POINT', Vector((-0.5, -1.6, 2.3)),
                        color=(1.0, 0.50, 0.16), energy=70.0, radius=1.8)

    # -------------------------------------------------------------
    # 6. PROCEDURAL MATERIALS (High Tactile Contrast & Real Pitted Porosity)
    # -------------------------------------------------------------
    mat_tuff = bpy.data.materials.new("M_Volcanic_Tuff_Ignimbrite")
    nt = mat_tuff.node_tree
    nodes = nt.nodes
    links = nt.links
    nodes.clear()
    
    node_out = nodes.new('ShaderNodeOutputMaterial')
    node_bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    node_bsdf.inputs['Roughness'].default_value = 0.92
    node_bsdf.inputs['Specular IOR Level'].default_value = 0.28
    node_bsdf.inputs['Subsurface Weight'].default_value = 0.05
    node_bsdf.inputs['Subsurface Scale'].default_value = 0.020
    node_bsdf.inputs['Subsurface Radius'].default_value = (0.015, 0.008, 0.003)
    
    node_coord = nodes.new('ShaderNodeTexCoord')
    
    # 1. Base Ochre / Sandstone color matrix
    node_noise_macro = nodes.new('ShaderNodeTexNoise')
    node_noise_macro.inputs['Scale'].default_value = 1.6
    node_noise_macro.inputs['Detail'].default_value = 6.0
    node_noise_macro.inputs['Roughness'].default_value = 0.65
    links.new(node_coord.outputs['Object'], node_noise_macro.inputs['Vector'])
    
    node_ramp_base = nodes.new('ShaderNodeValToRGB')
    node_ramp_base.color_ramp.elements[0].position = 0.08
    node_ramp_base.color_ramp.elements[0].color = (0.28, 0.15, 0.07, 1.0) # Deep shadow umber
    node_ramp_base.color_ramp.elements[1].position = 0.88
    node_ramp_base.color_ramp.elements[1].color = (0.75, 0.48, 0.24, 1.0) # Rich warm ochre
    links.new(node_noise_macro.outputs['Fac'], node_ramp_base.inputs['Fac'])
    
    # Ambient Occlusion node for realistic underground crevice darkening
    node_ao = nodes.new('ShaderNodeAmbientOcclusion')
    node_ao.inputs['Distance'].default_value = 0.85
    node_ao.samples = 12
    
    node_ao_ramp = nodes.new('ShaderNodeValToRGB')
    node_ao_ramp.color_ramp.elements[0].position = 0.05
    node_ao_ramp.color_ramp.elements[0].color = (0.20, 0.10, 0.04, 1.0) # Dark crevice
    node_ao_ramp.color_ramp.elements[1].position = 0.80
    node_ao_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    links.new(node_ao.outputs['AO'], node_ao_ramp.inputs['Fac'])
    
    node_mix_ao = nodes.new('ShaderNodeMix')
    node_mix_ao.data_type = 'RGBA'
    node_mix_ao.blend_type = 'MULTIPLY'
    node_mix_ao.inputs['Factor'].default_value = 0.72
    links.new(node_ramp_base.outputs['Color'], node_mix_ao.inputs['A'])
    links.new(node_ao_ramp.outputs['Color'], node_mix_ao.inputs['B'])
    
    # 2. Lithic fragments / Pumice & Basalt inclusions
    node_voronoi_clasts = nodes.new('ShaderNodeTexVoronoi')
    node_voronoi_clasts.inputs['Scale'].default_value = 75.0
    links.new(node_coord.outputs['Object'], node_voronoi_clasts.inputs['Vector'])
    
    node_ramp_clasts = nodes.new('ShaderNodeValToRGB')
    node_ramp_clasts.color_ramp.elements[0].position = 0.0
    node_ramp_clasts.color_ramp.elements[0].color = (0.08, 0.07, 0.06, 1.0) # Dark basalt flecks
    node_ramp_clasts.color_ramp.elements[1].position = 0.05
    node_ramp_clasts.color_ramp.elements[1].color = (0.85, 0.80, 0.72, 1.0) # Pale pumice lapilli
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
    node_vec_sub.inputs[1].default_value = (-2.00, -0.6, 2.10)
    links.new(node_coord.outputs['Object'], node_vec_sub.inputs[0])
    
    node_lichen_ramp = nodes.new('ShaderNodeValToRGB')
    node_lichen_ramp.color_ramp.elements[0].position = 0.2
    node_lichen_ramp.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0)
    node_lichen_ramp.color_ramp.elements[1].position = 2.6
    node_lichen_ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)
    links.new(node_vec_sub.outputs['Value'], node_lichen_ramp.inputs['Fac'])
    
    node_noise_lichen = nodes.new('ShaderNodeTexNoise')
    node_noise_lichen.inputs['Scale'].default_value = 8.0
    node_noise_lichen.inputs['Detail'].default_value = 4.0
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
    node_mix_lichen.inputs['B'].default_value = (0.24, 0.35, 0.10, 1.0) # Vivid olive green lichen
    
    links.new(node_mix_lichen.outputs['Result'], node_bsdf.inputs['Base Color'])
    
    # 4. Multi-Frequency Bump Mapping (Macro rock waves + Adze chisel + Fine porosity)
    node_bump_macro = nodes.new('ShaderNodeBump')
    node_bump_macro.inputs['Strength'].default_value = 0.65
    node_bump_macro.inputs['Distance'].default_value = 0.06
    
    node_noise_macro_bump = nodes.new('ShaderNodeTexNoise')
    node_noise_macro_bump.inputs['Scale'].default_value = 3.2
    node_noise_macro_bump.inputs['Detail'].default_value = 4.0
    links.new(node_coord.outputs['Object'], node_noise_macro_bump.inputs['Vector'])
    links.new(node_noise_macro_bump.outputs['Fac'], node_bump_macro.inputs['Height'])
    
    node_bump_adze = nodes.new('ShaderNodeBump')
    node_bump_adze.inputs['Strength'].default_value = 0.90
    node_bump_adze.inputs['Distance'].default_value = 0.035
    
    node_noise_adze = nodes.new('ShaderNodeTexNoise')
    node_noise_adze.inputs['Scale'].default_value = 26.0
    node_noise_adze.inputs['Detail'].default_value = 6.0
    node_noise_adze.inputs['Roughness'].default_value = 0.70
    links.new(node_coord.outputs['Object'], node_noise_adze.inputs['Vector'])
    links.new(node_noise_adze.outputs['Fac'], node_bump_adze.inputs['Height'])
    
    # Voronoi Pitted Pores
    node_bump_fine = nodes.new('ShaderNodeBump')
    node_bump_fine.inputs['Strength'].default_value = 0.85
    node_bump_fine.inputs['Distance'].default_value = 0.012
    
    node_voronoi_pores = nodes.new('ShaderNodeTexVoronoi')
    node_voronoi_pores.inputs['Scale'].default_value = 140.0
    node_voronoi_pores.feature = 'DISTANCE_TO_EDGE'
    links.new(node_coord.outputs['Object'], node_voronoi_pores.inputs['Vector'])
    links.new(node_voronoi_pores.outputs['Distance'], node_bump_fine.inputs['Height'])
    
    # Link bump chain
    links.new(node_bump_macro.outputs['Normal'], node_bump_adze.inputs['Normal'])
    links.new(node_bump_adze.outputs['Normal'], node_bump_fine.inputs['Normal'])
    links.new(node_bump_fine.outputs['Normal'], node_bsdf.inputs['Normal'])
    links.new(node_bsdf.outputs['BSDF'], node_out.inputs['Surface'])
    
    cave_shell.data.materials.append(mat_tuff)
    steps_obj.data.materials.append(mat_tuff)

    # Material 2: Tirhaz Millstone (Dense Andesite Stone)
    mat_stone = bpy.data.materials.new("M_Dense_Andesite_Stone")
    nt_s = mat_stone.node_tree
    nodes_s = nt_s.nodes
    links_s = nt_s.links
    nodes_s.clear()
    
    node_out_s = nodes_s.new('ShaderNodeOutputMaterial')
    node_bsdf_s = nodes_s.new('ShaderNodeBsdfPrincipled')
    node_bsdf_s.inputs['Roughness'].default_value = 0.88
    node_bsdf_s.inputs['Specular IOR Level'].default_value = 0.28
    
    node_coord_s = nodes_s.new('ShaderNodeTexCoord')
    
    node_noise_s = nodes_s.new('ShaderNodeTexNoise')
    node_noise_s.inputs['Scale'].default_value = 22.0
    node_noise_s.inputs['Detail'].default_value = 6.0
    node_noise_s.inputs['Roughness'].default_value = 0.65
    links_s.new(node_coord_s.outputs['Object'], node_noise_s.inputs['Vector'])
    
    node_ramp_s = nodes_s.new('ShaderNodeValToRGB')
    node_ramp_s.color_ramp.elements[0].position = 0.10
    node_ramp_s.color_ramp.elements[0].color = (0.34, 0.28, 0.20, 1.0)
    node_ramp_s.color_ramp.elements[1].position = 0.88
    node_ramp_s.color_ramp.elements[1].color = (0.72, 0.62, 0.48, 1.0)
    links_s.new(node_noise_s.outputs['Fac'], node_ramp_s.inputs['Fac'])
    
    links_s.new(node_ramp_s.outputs['Color'], node_bsdf_s.inputs['Base Color'])
    
    node_bump_s = nodes_s.new('ShaderNodeBump')
    node_bump_s.inputs['Strength'].default_value = 0.85
    node_bump_s.inputs['Distance'].default_value = 0.030
    links_s.new(node_noise_s.outputs['Fac'], node_bump_s.inputs['Height'])
    links_s.new(node_bump_s.outputs['Normal'], node_bsdf_s.inputs['Normal'])
    
    links_s.new(node_bsdf_s.outputs['BSDF'], node_out_s.inputs['Surface'])
    millstone.data.materials.append(mat_stone)

    # World background
    world = bpy.data.worlds.new("World_Subterranean")
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.0, 0.0, 0.0, 1.0)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.0
    scene.world = world

    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath("scene.blend"))
    print("Scene built successfully!")

if __name__ == "__main__":
    build_scene()
