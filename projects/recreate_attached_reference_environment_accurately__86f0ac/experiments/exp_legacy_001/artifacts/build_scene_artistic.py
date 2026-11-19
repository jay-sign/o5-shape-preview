import bpy
import bmesh
import math
import os
import sys
from mathutils import Vector, Euler, Matrix

def build_scene():
    # Reset scene
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 48
    scene.cycles.preview_samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 6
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
    scene.view_settings.exposure = 0.20
    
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
    # 1. CAMERA SETUP (Matching Reference Framing: 26.5mm, Low Subterranean Angle)
    # -------------------------------------------------------------
    cam_data = bpy.data.cameras.new("CAM_Main_Viewpoint")
    cam_data.lens = 26.5
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    cam_data.dof.use_dof = False
    
    cam_obj = bpy.data.objects.new("CAM_Main_Viewpoint", cam_data)
    cam_obj.location = Vector((0.05, -4.65, 1.18))
    cam_obj.rotation_euler = Euler((math.radians(86.5), math.radians(0.0), math.radians(0.5)), 'XYZ')
    col_main.objects.link(cam_obj)
    scene.camera = cam_obj
    
    # -------------------------------------------------------------
    # 2. ARCH CUTTER HELPER (Organic Parabolic & Romanesque Subtractive Profiles)
    # -------------------------------------------------------------
    def make_arch_cutter(name, width, height, y_start, y_end, center_x_start, center_x_end,
                         floor_z=-0.4, wall_ratio=0.44, segments=28, steps=18,
                         top_extra_w=0.0, z_start=0.0, z_end=0.0, round_top_exp=0.84,
                         floor_flare_in=0.18, x_curve_fn=None):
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
    
    # 1. Main Foreground Hall & Overhead Dome Vault
    hall = make_arch_cutter(
        name="Cutter_Main_Hall",
        width=11.2, height=3.05,
        y_start=-7.0, y_end=0.2,
        center_x_start=0.10, center_x_end=0.10,
        floor_z=-0.4, wall_ratio=0.42, segments=32, steps=20,
        top_extra_w=0.45, round_top_exp=0.82, floor_flare_in=0.15
    )
    cutters.append(hall)
    
    # 2. Portal A (Left Tunnel - Defensive Dark Choke)
    portal_a1 = make_arch_cutter(
        name="Cutter_Portal_A1",
        width=1.62, height=2.45,
        y_start=-0.3, y_end=2.0,
        center_x_start=-2.10, center_x_end=-2.30,
        floor_z=-0.4, wall_ratio=0.46, segments=24, steps=12, round_top_exp=0.86, floor_flare_in=0.20
    )
    cutters.append(portal_a1)
    
    portal_a2 = make_arch_cutter(
        name="Cutter_Portal_A2",
        width=1.35, height=2.20,
        y_start=1.8, y_end=7.0,
        center_x_start=-2.30, center_x_end=-3.10,
        floor_z=-0.4, wall_ratio=0.46, segments=20, steps=12, round_top_exp=0.88, floor_flare_in=0.12
    )
    cutters.append(portal_a2)

    # 3. Portal B (Center Chamber - Radiant Golden Hearth)
    # Outer archway
    portal_b1 = make_arch_cutter(
        name="Cutter_Portal_B1",
        width=1.46, height=2.58,
        y_start=-0.3, y_end=2.0,
        center_x_start=0.10, center_x_end=0.10,
        floor_z=-0.4, wall_ratio=0.48, segments=26, steps=12, round_top_exp=0.80, floor_flare_in=0.20
    )
    cutters.append(portal_b1)
    
    # Inner Chamber room (wider vaulted room inside)
    portal_b2 = make_arch_cutter(
        name="Cutter_Portal_B2",
        width=2.50, height=2.75,
        y_start=1.8, y_end=5.5,
        center_x_start=0.12, center_x_end=0.15,
        floor_z=-0.4, wall_ratio=0.48, segments=26, steps=14, round_top_exp=0.84, floor_flare_in=0.12
    )
    cutters.append(portal_b2)
    
    # Inner portal in back wall of chamber B
    portal_b3 = make_arch_cutter(
        name="Cutter_Portal_B3",
        width=1.35, height=2.10,
        y_start=5.3, y_end=7.5,
        center_x_start=0.15, center_x_end=0.15,
        floor_z=-0.4, wall_ratio=0.46, segments=20, steps=8, round_top_exp=0.90, floor_flare_in=0.10
    )
    cutters.append(portal_b3)

    # 4. Portal C (Right Gallery - Sequential Receding S-Curve with 4 Distinct Stepped Arch Ribs)
    # Tier 1: Outer Entrance Arch (Center X = 2.25)
    portal_c1 = make_arch_cutter(
        name="Cutter_Portal_C1",
        width=1.75, height=2.62,
        y_start=-0.3, y_end=1.9,
        center_x_start=2.22, center_x_end=2.50,
        floor_z=-0.4, wall_ratio=0.48, segments=26, steps=12, round_top_exp=0.84, floor_flare_in=0.20
    )
    cutters.append(portal_c1)
    
    # Tier 2: Second Arch Rib
    portal_c2 = make_arch_cutter(
        name="Cutter_Portal_C2",
        width=1.52, height=2.42,
        y_start=1.7, y_end=3.9,
        center_x_start=2.50, center_x_end=3.05,
        floor_z=-0.4, wall_ratio=0.48, segments=24, steps=12, round_top_exp=0.86, floor_flare_in=0.14
    )
    cutters.append(portal_c2)
    
    # Tier 3: Third Arch Rib & Curve
    portal_c3 = make_arch_cutter(
        name="Cutter_Portal_C3",
        width=1.40, height=2.28,
        y_start=3.7, y_end=6.2,
        center_x_start=3.05, center_x_end=3.85,
        floor_z=-0.4, wall_ratio=0.48, segments=22, steps=12, round_top_exp=0.88, floor_flare_in=0.10
    )
    cutters.append(portal_c3)
    
    # Tier 4: Deep glowing bend curving further right
    portal_c4 = make_arch_cutter(
        name="Cutter_Portal_C4",
        width=1.35, height=2.18,
        y_start=6.0, y_end=9.5,
        center_x_start=3.85, center_x_end=4.90,
        floor_z=-0.4, wall_ratio=0.48, segments=20, steps=12, round_top_exp=0.88, floor_flare_in=0.10
    )
    cutters.append(portal_c4)

    # 5. Right Wall Foreground Steps, Niche, and Framing Flank
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(3.45, -0.9, 1.45))
    right_alcove = bpy.context.active_object
    right_alcove.name = "Cutter_Right_Alcove"
    right_alcove.scale = (1.9, 3.4, 2.9)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    cutters.append(right_alcove)

    # Niche on right wall
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(3.10, 1.1, 1.15))
    niche_c = bpy.context.active_object
    niche_c.name = "Cutter_Niche_C"
    niche_c.scale = (0.50, 0.65, 0.55)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    cutters.append(niche_c)

    # Rock-cut steps in right foreground (prominently in camera frame)
    for i, (sz, sx, sy) in enumerate([(0.18, 2.80, -0.75), (0.38, 3.10, -0.75), (0.58, 3.40, -0.75)]):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, sy, sz))
        step_cutter = bpy.context.active_object
        step_cutter.name = f"Cutter_Step_{i}"
        step_cutter.scale = (0.80, 1.4, 0.28)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        cutters.append(step_cutter)

    # Hollows / carved pockets in the central pillars (matching historical troglodyte hand-hewn pockets)
    for i, (px, py, pz, sx, sy, sz) in enumerate([
        (-0.95, -0.2, 1.5, 0.25, 0.35, 0.30),
        (1.15, -0.3, 1.4, 0.22, 0.30, 0.28),
        (1.20, 0.5, 0.9, 0.20, 0.35, 0.35),
        (-1.10, 0.6, 1.2, 0.20, 0.30, 0.30)
    ]):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.20, location=(px, py, pz))
        pocket = bpy.context.active_object
        pocket.name = f"Cutter_Pocket_{i}"
        pocket.scale = (sx/0.2, sy/0.2, sz/0.2)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        cutters.append(pocket)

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
    mod_rem.voxel_size = 0.034
    mod_rem.adaptivity = 0.0
    bpy.ops.object.modifier_apply(modifier="RemeshCave")

    # Flip normals so interior faces point INWARD towards camera and lights
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.flip_normals()
    bpy.ops.object.mode_set(mode='OBJECT')

    # Smooth modifier for organic fillets
    mod_smooth = cave_shell.modifiers.new("Smooth", 'SMOOTH')
    mod_smooth.factor = 0.65
    mod_smooth.iterations = 4
    bpy.ops.object.modifier_apply(modifier="Smooth")

    # Procedural Noise Displacement on Geometry (for authentic hand-hewn living rock facets)
    tex_displace = bpy.data.textures.new("Tex_Rock_Displace", 'CLOUDS')
    tex_displace.noise_scale = 0.32
    tex_displace.noise_depth = 3
    
    mod_disp = cave_shell.modifiers.new("RockDisplace", 'DISPLACE')
    mod_disp.texture = tex_displace
    mod_disp.strength = 0.022
    bpy.ops.object.modifier_apply(modifier="RockDisplace")

    cave_shell.data.polygons.foreach_set("use_smooth", [True] * len(cave_shell.data.polygons))
    cave_shell.data.update()

    # -------------------------------------------------------------
    # 3. TIRHAZ MILLSTONE (ROLLING STONE DOOR)
    # -------------------------------------------------------------
    bm_stone = bmesh.new()
    segments = 64
    r_outer = 0.72
    r_inner = 0.14
    half_th = 0.20
    
    front_outer = []
    front_inner = []
    back_outer = []
    back_inner = []
    
    for i in range(segments):
        ang = (i / segments) * 2.0 * math.pi
        ca = math.cos(ang)
        sa = math.sin(ang)
        # Organic edge chipping and natural stone irregularities
        jit = 0.020 * math.sin(ang * 4.0) + 0.012 * math.cos(ang * 11.0) + 0.006 * math.sin(ang * 23.0)
        ro = r_outer + jit
        # Square-ish chiseled central axle hole
        sq_fac = (math.cos(ang * 4.0)) * 0.022 + 0.006 * math.sin(ang * 8.0)
        ri = r_inner + sq_fac
        
        # Slight convex dome on faces
        face_puff = 0.012 * (1.0 - (ro / r_outer))
        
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
    
    # Grounded on floor at left archway / pillar base (Matching reference position: lower-left)
    millstone.location = Vector((-1.32, -0.65, 0.69))
    millstone.rotation_euler = Euler((math.radians(82.0), math.radians(-3.0), math.radians(22.0)), 'XYZ')
    
    mod_bev = millstone.modifiers.new("Bevel", 'BEVEL')
    mod_bev.width = 0.032
    mod_bev.segments = 4
    
    # Subsurface and stone displacement for rough picked texture
    mod_sub = millstone.modifiers.new("Subsurf", 'SUBSURF')
    mod_sub.levels = 1
    mod_sub.render_levels = 2
    
    tex_stone_disp = bpy.data.textures.new("Tex_Stone_Disp", 'STUCCI')
    tex_stone_disp.noise_scale = 0.08
    mod_sdisp = millstone.modifiers.new("StoneDisplace", 'DISPLACE')
    mod_sdisp.texture = tex_stone_disp
    mod_sdisp.strength = 0.010

    # -------------------------------------------------------------
    # 4. PHOTOMETRIC LIGHTING SETUP (PRECISE CHIAROSCURO & WARMTH)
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
    # Deep warm golden-amber 2100K: (1.0, 0.52, 0.10)
    l1 = add_light("LGT_PortalB_Hearth", 'POINT', Vector((0.14, 3.2, 0.18)),
                   color=(1.0, 0.52, 0.10), energy=380.0, radius=0.18)
                   
    # Spill at portal B threshold
    l1_spill = add_light("LGT_PortalB_Spill", 'POINT', Vector((0.12, 0.8, 0.10)),
                         color=(1.0, 0.46, 0.08), energy=65.0, radius=0.25)
                         
    # Soft backlight inside chamber B back room
    l1_back = add_light("LGT_PortalB_Back", 'POINT', Vector((0.15, 5.8, 0.65)),
                        color=(1.0, 0.40, 0.06), energy=70.0, radius=0.35)

    # 2. Receding Tunnel Sequence (Portal C array - warm subtle sequential illumination)
    l2_a = add_light("LGT_TunnelC_01", 'POINT', Vector((2.35, 1.4, 0.55)),
                     color=(1.0, 0.54, 0.14), energy=45.0, radius=0.22)
    l2_b = add_light("LGT_TunnelC_02", 'POINT', Vector((2.95, 3.4, 0.72)),
                     color=(1.0, 0.56, 0.16), energy=85.0, radius=0.28)
    l2_c = add_light("LGT_TunnelC_03", 'POINT', Vector((3.75, 5.8, 0.88)),
                     color=(1.0, 0.52, 0.12), energy=140.0, radius=0.35)
    l2_d = add_light("LGT_TunnelC_04", 'POINT', Vector((4.65, 8.5, 1.05)),
                     color=(1.0, 0.48, 0.10), energy=180.0, radius=0.40)

    # 3. Left Void Accent / Negative Fill (Portal A - very low, keeps shadow rich without pure black clip)
    l3 = add_light("LGT_ChokeA_NegFill", 'POINT', Vector((-2.45, 3.2, 0.40)),
                   color=(1.0, 0.32, 0.04), energy=4.0, radius=0.45)

    # 4. Far Right Raking Graze (2900K intense grazing light raking the right wall & steps)
    l4 = add_light("LGT_RightWall_Rake", 'SPOT', Vector((3.45, -0.3, 1.65)),
                   color=(1.0, 0.70, 0.28), energy=360.0, radius=0.08,
                   spot_size=math.radians(72.0), spot_blend=0.40)
    l4.rotation_euler = Euler((math.radians(35.0), math.radians(18.0), math.radians(-125.0)), 'XYZ')

    # 5. Foreground Ambient Bounce (Gentle warm fill behind camera)
    l6_fg = add_light("LGT_Foreground_Ambient", 'POINT', Vector((0.0, -4.5, 1.4)),
                      color=(1.0, 0.45, 0.12), energy=22.0, radius=2.5)

    # -------------------------------------------------------------
    # 5. PROCEDURAL MATERIALS (High Tactile Contrast & Real Pitted Porosity)
    # -------------------------------------------------------------
    mat_tuff = bpy.data.materials.new("M_Volcanic_Tuff_Ignimbrite")
    mat_tuff.use_nodes = True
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
    node_ramp_base.color_ramp.elements[0].color = (0.32, 0.17, 0.08, 1.0) # Deep shadow umber
    node_ramp_base.color_ramp.elements[1].position = 0.88
    node_ramp_base.color_ramp.elements[1].color = (0.72, 0.48, 0.26, 1.0) # Rich warm ochre
    links.new(node_noise_macro.outputs['Fac'], node_ramp_base.inputs['Fac'])
    
    # Ambient Occlusion node for realistic underground crevice darkening
    node_ao = nodes.new('ShaderNodeAmbientOcclusion')
    node_ao.inputs['Distance'].default_value = 0.85
    node_ao.samples = 12
    
    node_ao_ramp = nodes.new('ShaderNodeValToRGB')
    node_ao_ramp.color_ramp.elements[0].position = 0.05
    node_ao_ramp.color_ramp.elements[0].color = (0.24, 0.12, 0.05, 1.0) # Dark crevice
    node_ao_ramp.color_ramp.elements[1].position = 0.80
    node_ao_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    links.new(node_ao.outputs['AO'], node_ao_ramp.inputs['Fac'])
    
    node_mix_ao = nodes.new('ShaderNodeMix')
    node_mix_ao.data_type = 'RGBA'
    node_mix_ao.blend_type = 'MULTIPLY'
    node_mix_ao.inputs['Factor'].default_value = 0.70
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
    node_vec_sub.inputs[1].default_value = (-2.00, -0.6, 2.30)
    links.new(node_coord.outputs['Object'], node_vec_sub.inputs[0])
    
    node_lichen_ramp = nodes.new('ShaderNodeValToRGB')
    node_lichen_ramp.color_ramp.elements[0].position = 0.2
    node_lichen_ramp.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0)
    node_lichen_ramp.color_ramp.elements[1].position = 2.4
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
    node_mix_lichen.inputs['B'].default_value = (0.22, 0.32, 0.12, 1.0) # Vivid olive green lichen
    
    links.new(node_mix_lichen.outputs['Result'], node_bsdf.inputs['Base Color'])
    
    # 4. Multi-Frequency Bump Mapping (Macro rock waves + Adze chisel + Fine porosity)
    node_bump_macro = nodes.new('ShaderNodeBump')
    node_bump_macro.inputs['Strength'].default_value = 0.50
    node_bump_macro.inputs['Distance'].default_value = 0.05
    
    node_noise_macro_bump = nodes.new('ShaderNodeTexNoise')
    node_noise_macro_bump.inputs['Scale'].default_value = 3.2
    node_noise_macro_bump.inputs['Detail'].default_value = 4.0
    links.new(node_coord.outputs['Object'], node_noise_macro_bump.inputs['Vector'])
    links.new(node_noise_macro_bump.outputs['Fac'], node_bump_macro.inputs['Height'])
    
    node_bump_adze = nodes.new('ShaderNodeBump')
    node_bump_adze.inputs['Strength'].default_value = 0.75
    node_bump_adze.inputs['Distance'].default_value = 0.028
    
    node_noise_adze = nodes.new('ShaderNodeTexNoise')
    node_noise_adze.inputs['Scale'].default_value = 28.0
    node_noise_adze.inputs['Detail'].default_value = 6.0
    node_noise_adze.inputs['Roughness'].default_value = 0.70
    links.new(node_coord.outputs['Object'], node_noise_adze.inputs['Vector'])
    links.new(node_noise_adze.outputs['Fac'], node_bump_adze.inputs['Height'])
    
    # Voronoi Pitted Pores
    node_bump_fine = nodes.new('ShaderNodeBump')
    node_bump_fine.inputs['Strength'].default_value = 0.65
    node_bump_fine.inputs['Distance'].default_value = 0.008
    
    node_voronoi_pores = nodes.new('ShaderNodeTexVoronoi')
    node_voronoi_pores.inputs['Scale'].default_value = 160.0
    node_voronoi_pores.feature = 'DISTANCE_TO_EDGE'
    links.new(node_coord.outputs['Object'], node_voronoi_pores.inputs['Vector'])
    links.new(node_voronoi_pores.outputs['Distance'], node_bump_fine.inputs['Height'])
    
    # Link bump chain
    links.new(node_bump_macro.outputs['Normal'], node_bump_adze.inputs['Normal'])
    links.new(node_bump_adze.outputs['Normal'], node_bump_fine.inputs['Normal'])
    links.new(node_bump_fine.outputs['Normal'], node_bsdf.inputs['Normal'])
    links.new(node_bsdf.outputs['BSDF'], node_out.inputs['Surface'])
    
    cave_shell.data.materials.append(mat_tuff)

    # Material 2: Tirhaz Millstone (Dense Andesite Stone)
    mat_stone = bpy.data.materials.new("M_Dense_Andesite_Stone")
    mat_stone.use_nodes = True
    nt_s = mat_stone.node_tree
    nodes_s = nt_s.nodes
    links_s = nt_s.links
    nodes_s.clear()
    
    node_out_s = nodes_s.new('ShaderNodeOutputMaterial')
    node_bsdf_s = nodes_s.new('ShaderNodeBsdfPrincipled')
    node_bsdf_s.inputs['Roughness'].default_value = 0.90
    node_bsdf_s.inputs['Specular IOR Level'].default_value = 0.28
    
    node_coord_s = nodes_s.new('ShaderNodeTexCoord')
    
    node_noise_s = nodes_s.new('ShaderNodeTexNoise')
    node_noise_s.inputs['Scale'].default_value = 22.0
    node_noise_s.inputs['Detail'].default_value = 6.0
    node_noise_s.inputs['Roughness'].default_value = 0.65
    links_s.new(node_coord_s.outputs['Object'], node_noise_s.inputs['Vector'])
    
    node_ramp_s = nodes_s.new('ShaderNodeValToRGB')
    node_ramp_s.color_ramp.elements[0].position = 0.12
    node_ramp_s.color_ramp.elements[0].color = (0.36, 0.30, 0.22, 1.0)
    node_ramp_s.color_ramp.elements[1].position = 0.88
    node_ramp_s.color_ramp.elements[1].color = (0.68, 0.58, 0.44, 1.0)
    links_s.new(node_noise_s.outputs['Fac'], node_ramp_s.inputs['Fac'])
    
    # Radial dressing marks on stone face
    node_radial_tex = nodes_s.new('ShaderNodeTexNoise')
    node_radial_tex.inputs['Scale'].default_value = 45.0
    node_radial_tex.inputs['Detail'].default_value = 4.0
    links_s.new(node_coord_s.outputs['Object'], node_radial_tex.inputs['Vector'])
    
    links_s.new(node_ramp_s.outputs['Color'], node_bsdf_s.inputs['Base Color'])
    
    node_bump_s = nodes_s.new('ShaderNodeBump')
    node_bump_s.inputs['Strength'].default_value = 0.80
    node_bump_s.inputs['Distance'].default_value = 0.025
    links_s.new(node_noise_s.outputs['Fac'], node_bump_s.inputs['Height'])
    links_s.new(node_bump_s.outputs['Normal'], node_bsdf_s.inputs['Normal'])
    
    links_s.new(node_bsdf_s.outputs['BSDF'], node_out_s.inputs['Surface'])
    millstone.data.materials.append(mat_stone)

    # World background (Zero emission so outside light doesn't contaminate underground chiaroscuro)
    world = bpy.data.worlds.new("World_Subterranean")
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.0, 0.0, 0.0, 1.0)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.0
    scene.world = world

    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath("scene.blend"))
    print("Scene built successfully!")

if __name__ == "__main__":
    build_scene()
