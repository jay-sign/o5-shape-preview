import bpy
import bmesh
import math
import os
import time
import shape_tools as st
from mathutils import Vector, Euler, Matrix

def build_scene():
    st.reset()
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 32
    scene.cycles.preview_samples = 12
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 6
    scene.cycles.glossy_bounces = 4
    scene.cycles.volume_bounces = 2
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 853
    scene.render.resolution_percentage = 100
    
    # AgX Color Management (Deep photographic chiaroscuro matching reference)
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - High Contrast'
    scene.view_settings.exposure = 0.12
    
    # Collections
    col_main = st.ensure_collection("EXP_Cappadocia_Hypogeum")
    col_geo = st.ensure_collection("ENV_ARCHITECTURE")
    col_props = st.ensure_collection("ENV_PROPS")
    col_lights = st.ensure_collection("ENV_LIGHTING")
    
    # -------------------------------------------------------------
    # 1. CAMERA SETUP (Matching Reference Framing: 24mm, Low Angle)
    # -------------------------------------------------------------
    cam_data = bpy.data.cameras.new("CAM_Main_Viewpoint")
    cam_data.lens = 24.0
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    cam_data.dof.use_dof = False
    
    cam_obj = bpy.data.objects.new("CAM_Main_Viewpoint", cam_data)
    cam_obj.location = Vector((0.02, -4.35, 1.14))
    cam_obj.rotation_euler = Euler((math.radians(86.5), math.radians(0.0), math.radians(0.0)), 'XYZ')
    bpy.context.scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj
    
    # -------------------------------------------------------------
    # 2. ARCH CUTTER HELPER (Organic Straight Subtractive Vaults & Portals)
    # -------------------------------------------------------------
    def make_arch_cutter(name, width, height, y_start, y_end, center_x,
                         floor_z=-0.4, wall_ratio=0.46, segments=26, steps=16,
                         top_extra_w=0.0, z_start=0.0, z_end=0.0, round_top_exp=0.88,
                         floor_flare_in=0.15, jitter=0.015):
        bm = bmesh.new()
        hw = width / 2.0
        h_wall = height * wall_ratio
        h_arch = height - h_wall
        
        profile = [
            Vector((hw - floor_flare_in, 0, floor_z)),
            Vector((hw - floor_flare_in * 0.3, 0, floor_z + 0.35)),
            Vector((hw, 0, h_wall))
        ]
        for i in range(segments + 1):
            ang = (i / segments) * math.pi
            px = (hw + top_extra_w) * math.cos(ang)
            sin_val = math.sin(ang)
            pz = h_wall + h_arch * (sin_val ** round_top_exp)
            profile.append(Vector((px, 0, pz)))
        profile.append(Vector((-hw, 0, h_wall)))
        profile.append(Vector((-(hw - floor_flare_in * 0.3), 0, floor_z + 0.35)))
        profile.append(Vector((-(hw - floor_flare_in), 0, floor_z)))
        
        ring_verts = []
        for s in range(steps + 1):
            t = s / steps
            y = y_start + t * (y_end - y_start)
            cz = z_start + t * (z_end - z_start)
            
            j_x = jitter * math.sin(s * 1.5 + y * 0.7)
            j_z = jitter * math.cos(s * 1.2 + y * 0.5)
            
            verts = [bm.verts.new((p.x + center_x + j_x, y, p.z + cz + j_z)) for p in profile]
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
    
    # 1. Main Foreground Hall & Overhead Vault
    hall = make_arch_cutter(
        name="Cutter_Main_Hall",
        width=5.8, height=3.00,
        y_start=-6.5, y_end=0.4,
        center_x=0.0,
        floor_z=-0.4, wall_ratio=0.46, segments=28, steps=18,
        top_extra_w=0.25, round_top_exp=0.86, floor_flare_in=0.14, jitter=0.02
    )
    cutters.append(hall)
    
    # 2. Portal A (Left Tunnel - STRAIGHT & DEEP extending 12m into dark depth)
    portal_a1 = make_arch_cutter(
        name="Cutter_Portal_A1",
        width=1.40, height=2.35,
        y_start=-0.2, y_end=3.0,
        center_x=-1.85,
        floor_z=-0.4, wall_ratio=0.48, segments=22, steps=12, round_top_exp=0.88, floor_flare_in=0.16
    )
    cutters.append(portal_a1)
    
    portal_a2 = make_arch_cutter(
        name="Cutter_Portal_A2",
        width=1.28, height=2.18,
        y_start=2.8, y_end=7.5,
        center_x=-1.85,
        floor_z=-0.4, wall_ratio=0.46, segments=20, steps=12, round_top_exp=0.90, floor_flare_in=0.12
    )
    cutters.append(portal_a2)

    portal_a3 = make_arch_cutter(
        name="Cutter_Portal_A3",
        width=1.15, height=2.05,
        y_start=7.3, y_end=12.5,
        center_x=-1.85,
        floor_z=-0.4, wall_ratio=0.46, segments=18, steps=10, round_top_exp=0.90, floor_flare_in=0.10
    )
    cutters.append(portal_a3)

    # 3. Portal B (Center Chamber - STRAIGHT & DEEP extending 12m into golden inner sanctum)
    portal_b1 = make_arch_cutter(
        name="Cutter_Portal_B1",
        width=1.38, height=2.42,
        y_start=-0.2, y_end=2.6,
        center_x=0.05,
        floor_z=-0.4, wall_ratio=0.48, segments=24, steps=12, round_top_exp=0.82, floor_flare_in=0.16
    )
    cutters.append(portal_b1)
    
    portal_b2 = make_arch_cutter(
        name="Cutter_Portal_B2",
        width=2.15, height=2.60,
        y_start=2.4, y_end=6.5,
        center_x=0.05,
        floor_z=-0.4, wall_ratio=0.48, segments=24, steps=14, round_top_exp=0.85, floor_flare_in=0.10
    )
    cutters.append(portal_b2)
    
    portal_b3 = make_arch_cutter(
        name="Cutter_Portal_B3",
        width=1.40, height=2.20,
        y_start=6.3, y_end=12.5,
        center_x=0.05,
        floor_z=-0.4, wall_ratio=0.46, segments=20, steps=12, round_top_exp=0.90, floor_flare_in=0.10
    )
    cutters.append(portal_b3)

    # 4. Portal C (Right Gallery - STRAIGHT & DEEP with Sequential Concentric Arch Ribs extending 12m)
    portal_c1 = make_arch_cutter(
        name="Cutter_Portal_C1",
        width=1.52, height=2.50,
        y_start=-0.2, y_end=2.6,
        center_x=1.95,
        floor_z=-0.4, wall_ratio=0.48, segments=22, steps=12, round_top_exp=0.85, floor_flare_in=0.16
    )
    cutters.append(portal_c1)
    
    portal_c2 = make_arch_cutter(
        name="Cutter_Portal_C2",
        width=1.38, height=2.35,
        y_start=2.4, y_end=5.5,
        center_x=1.95,
        floor_z=-0.4, wall_ratio=0.48, segments=22, steps=12, round_top_exp=0.86, floor_flare_in=0.12
    )
    cutters.append(portal_c2)
    
    portal_c3 = make_arch_cutter(
        name="Cutter_Portal_C3",
        width=1.26, height=2.20,
        y_start=5.3, y_end=8.5,
        center_x=1.95,
        floor_z=-0.4, wall_ratio=0.48, segments=20, steps=12, round_top_exp=0.88, floor_flare_in=0.10
    )
    cutters.append(portal_c3)
    
    portal_c4 = make_arch_cutter(
        name="Cutter_Portal_C4",
        width=1.16, height=2.08,
        y_start=8.3, y_end=12.5,
        center_x=1.95,
        floor_z=-0.4, wall_ratio=0.48, segments=18, steps=10, round_top_exp=0.88, floor_flare_in=0.10
    )
    cutters.append(portal_c4)

    # 5. Right Wall Foreground Outside Opening, Steps, and Niche
    right_portal = make_arch_cutter(
        name="Cutter_Right_Outside_Portal",
        width=1.45, height=2.45,
        y_start=-2.6, y_end=0.2,
        center_x=2.90,
        floor_z=-0.4, wall_ratio=0.48, segments=20, steps=10, round_top_exp=0.85, floor_flare_in=0.12
    )
    cutters.append(right_portal)

    # Niche on right wall
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(2.65, 0.70, 1.05))
    niche_c = bpy.context.active_object
    niche_c.name = "Cutter_Niche_C"
    niche_c.scale = (0.35, 0.48, 0.45)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    cutters.append(niche_c)

    # Rock-cut steps in right foreground
    for i, (sz, sx, sy) in enumerate([(0.18, 2.50, -0.90), (0.38, 2.78, -0.90), (0.58, 3.05, -0.90)]):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, sy, sz))
        step_cutter = bpy.context.active_object
        step_cutter.name = f"Cutter_Step_{i}"
        step_cutter.scale = (0.55, 1.10, 0.24)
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
    mod_smooth.factor = 0.60
    mod_smooth.iterations = 4
    bpy.ops.object.modifier_apply(modifier="Smooth")

    # Multi-Frequency Procedural Displacement for Authentic Living Rock Relief & Pitted Cavities
    tex_rock_macro = bpy.data.textures.new("Tex_Rock_Macro", 'CLOUDS')
    tex_rock_macro.noise_scale = 0.45
    tex_rock_macro.noise_depth = 4
    
    mod_disp1 = cave_shell.modifiers.new("RockDisplace_Macro", 'DISPLACE')
    mod_disp1.texture = tex_rock_macro
    mod_disp1.strength = 0.028
    bpy.ops.object.modifier_apply(modifier="RockDisplace_Macro")

    tex_rock_pits = bpy.data.textures.new("Tex_Rock_Pits", 'VORONOI')
    tex_rock_pits.noise_scale = 0.12
    
    mod_disp2 = cave_shell.modifiers.new("RockDisplace_Pits", 'DISPLACE')
    mod_disp2.texture = tex_rock_pits
    mod_disp2.strength = -0.012
    bpy.ops.object.modifier_apply(modifier="RockDisplace_Pits")

    cave_shell.data.polygons.foreach_set("use_smooth", [True] * len(cave_shell.data.polygons))
    cave_shell.data.update()

    # -------------------------------------------------------------
    # 3. TIRHAZ MILLSTONE (ROLLING STONE DOOR) - GROUNDED & ACCURATE
    # -------------------------------------------------------------
    bm_stone = bmesh.new()
    segments = 60
    r_outer = 0.50
    r_inner = 0.10
    half_th = 0.15
    
    front_outer = []
    front_inner = []
    back_outer = []
    back_inner = []
    
    for i in range(segments):
        ang = (i / segments) * 2.0 * math.pi
        ca = math.cos(ang)
        sa = math.sin(ang)
        jit = 0.012 * math.sin(ang * 5.0) + 0.006 * math.cos(ang * 11.0) + 0.003 * math.sin(ang * 23.0)
        ro = r_outer + jit
        sq_fac = (math.cos(ang * 4.0)) * 0.008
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
    
    # Grounded firmly on floor at the base of the left pillar matching reference
    millstone.location = Vector((-1.05, -0.45, 0.45))
    millstone.rotation_euler = Euler((math.radians(82.0), math.radians(-3.0), math.radians(22.0)), 'XYZ')
    
    mod_bev = millstone.modifiers.new("Bevel", 'BEVEL')
    mod_bev.width = 0.018
    mod_bev.segments = 3

    # -------------------------------------------------------------
    # 4. LIGHTING SETUP: OUTSIDE UPWARD SCATTERING LUMINANCE & GOLDEN VAULT GLOW
    # -------------------------------------------------------------
    def add_light(name, ltype, pos, color, energy, radius=0.15, spot_size=math.radians(50.0), spot_blend=0.4,
                  size_x=1.0, size_y=1.0):
        ldata = bpy.data.lights.new(name, ltype)
        ldata.color = color
        ldata.energy = energy
        if ltype in ('POINT', 'SPOT'):
            ldata.shadow_soft_size = radius
        elif ltype == 'AREA':
            ldata.shape = 'RECTANGLE'
            ldata.size = size_x
            ldata.size_y = size_y
        if ltype == 'SPOT':
            ldata.spot_size = spot_size
            ldata.spot_blend = spot_blend
        lobj = bpy.data.objects.new(name, ldata)
        lobj.location = pos
        col_lights.objects.link(lobj)
        return lobj

    # 1. OUTSIDE DAYLIGHT / SUNLIGHT LUMINANCE (From Right Opening)
    # Warm golden natural daylight scattering UPWARDS and ACROSS from the right opening into the ceiling vaults!
    l_outside_sky = add_light(
        name="LGT_Outside_Daylight_Portal",
        ltype='AREA',
        pos=Vector((3.5, -0.8, 1.1)),  # Placed inside opening shining UPWARDS and leftwards
        color=(1.0, 0.78, 0.46),  # Warm golden daylight luminance
        energy=1600.0,
        size_x=1.8, size_y=2.6
    )
    l_outside_sky.rotation_euler = Euler((math.radians(-38.0), math.radians(-30.0), math.radians(-80.0)), 'XYZ')

    # Grazing sunlight beam shooting UPWARDS across the right rock wall and into the upper ceiling arches
    l_outside_sun_up = add_light(
        name="LGT_Outside_Sun_UpwardRake",
        ltype='SPOT',
        pos=Vector((3.8, -1.4, 0.8)),  # Shooting UPWARDS into vault
        color=(1.0, 0.74, 0.40),  # Golden sunlight
        energy=1400.0,
        radius=0.15,
        spot_size=math.radians(75.0),
        spot_blend=0.45
    )
    l_outside_sun_up.rotation_euler = Euler((math.radians(-42.0), math.radians(-25.0), math.radians(-115.0)), 'XYZ')

    # Upward bounce catching the ceiling vault over the right portals
    l_outside_ceil_bounce = add_light(
        name="LGT_Outside_Ceiling_Bounce",
        ltype='POINT',
        pos=Vector((2.1, -0.4, 1.85)),
        color=(1.0, 0.68, 0.32),
        energy=120.0,
        radius=0.85
    )

    # 2. CENTER CHAMBER (PORTAL B) - Smooth Golden Ambient Glow along Straight Deep Corridor
    l_center_inner = add_light(
        name="LGT_PortalB_InnerRoom",
        ltype='POINT',
        pos=Vector((0.05, 4.0, 1.0)),
        color=(1.0, 0.58, 0.16),  # Warm golden ambient chamber glow
        energy=380.0,
        radius=0.85
    )

    l_center_back = add_light(
        name="LGT_PortalB_BackChamber",
        ltype='POINT',
        pos=Vector((0.05, 7.5, 1.15)),
        color=(1.0, 0.50, 0.14),
        energy=200.0,
        radius=0.95
    )

    # Diffuse upward bounce illuminating the inner parabolic archway ceiling
    l_center_arch_up = add_light(
        name="LGT_PortalB_ArchUp",
        ltype='POINT',
        pos=Vector((0.05, 1.6, 0.45)),
        color=(1.0, 0.55, 0.16),
        energy=25.0,
        radius=0.70
    )

    # 3. RECEDING RIGHT TUNNEL (PORTAL C) - Sequential Soft Warm Glow along Straight Deep Corridor
    l_c1 = add_light("LGT_TunnelC_01", 'POINT', Vector((1.95, 2.0, 0.90)),
                     color=(1.0, 0.68, 0.30), energy=65.0, radius=0.55)
    l_c2 = add_light("LGT_TunnelC_02", 'POINT', Vector((1.95, 4.2, 1.00)),
                     color=(1.0, 0.62, 0.25), energy=130.0, radius=0.65)
    l_c3 = add_light("LGT_TunnelC_03", 'POINT', Vector((1.95, 6.8, 1.15)),
                     color=(1.0, 0.56, 0.19), energy=240.0, radius=0.75)
    l_c4 = add_light("LGT_TunnelC_04", 'POINT', Vector((1.95, 9.8, 1.25)),
                     color=(1.0, 0.50, 0.15), energy=350.0, radius=0.85)

    # 4. LEFT DARK DEFENSIVE PORTAL (PORTAL A) - Deep mysterious dark cave
    l_a = add_light("LGT_ChokeA_NegFill", 'POINT', Vector((-1.85, 4.0, 0.5)),
                    color=(1.0, 0.35, 0.08), energy=2.0, radius=0.9)

    # 5. FOREGROUND & CEILING SOFT WARM BOUNCE (Very subtle, keeps stone dark and rich)
    l_fg = add_light("LGT_Foreground_Bounce", 'POINT', Vector((0.0, -3.8, 1.2)),
                     color=(1.0, 0.54, 0.22), energy=10.0, radius=2.5)

    # -------------------------------------------------------------
    # 5. PROCEDURAL MATERIALS - REAL DARK VOLCANIC TUFF & ANDESITE
    # -------------------------------------------------------------
    mat_tuff = bpy.data.materials.new("M_Volcanic_Tuff_Ignimbrite")
    nt = mat_tuff.node_tree
    nodes = nt.nodes
    links = nt.links
    nodes.clear()
    
    node_out = nodes.new('ShaderNodeOutputMaterial')
    node_bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    node_bsdf.inputs['Roughness'].default_value = 0.94
    node_bsdf.inputs['Specular IOR Level'].default_value = 0.25
    node_bsdf.inputs['Subsurface Weight'].default_value = 0.03
    node_bsdf.inputs['Subsurface Scale'].default_value = 0.02
    node_bsdf.inputs['Subsurface Radius'].default_value = (0.012, 0.007, 0.003)
    
    node_coord = nodes.new('ShaderNodeTexCoord')
    
    # 1. Base Rock Albedo - Truly Dark Earthy Umber / Chocolate Tuff (Matching Reference!)
    node_noise_macro = nodes.new('ShaderNodeTexNoise')
    node_noise_macro.inputs['Scale'].default_value = 1.8
    node_noise_macro.inputs['Detail'].default_value = 5.0
    node_noise_macro.inputs['Roughness'].default_value = 0.65
    links.new(node_coord.outputs['Object'], node_noise_macro.inputs['Vector'])
    
    # Deep dark chocolate umber to rich warm tuff brown (DARK, NOT BRIGHT/YELLOW!)
    node_ramp_base = nodes.new('ShaderNodeValToRGB')
    node_ramp_base.color_ramp.elements[0].position = 0.10
    node_ramp_base.color_ramp.elements[0].color = (0.15, 0.08, 0.04, 1.0) # Deep dark chocolate umber
    node_ramp_base.color_ramp.elements[1].position = 0.50
    node_ramp_base.color_ramp.elements[1].color = (0.26, 0.15, 0.08, 1.0) # Rich dark volcanic tuff brown
    node_ramp_base.color_ramp.elements.new(0.85)
    node_ramp_base.color_ramp.elements[2].color = (0.42, 0.26, 0.15, 1.0) # Weathered sandstone midtone
    links.new(node_noise_macro.outputs['Fac'], node_ramp_base.inputs['Fac'])
    
    # 2. Lithic fragments / Basalt & Pumice inclusions
    node_voronoi_clasts = nodes.new('ShaderNodeTexVoronoi')
    node_voronoi_clasts.inputs['Scale'].default_value = 85.0
    links.new(node_coord.outputs['Object'], node_voronoi_clasts.inputs['Vector'])
    
    node_ramp_clasts = nodes.new('ShaderNodeValToRGB')
    node_ramp_clasts.color_ramp.elements[0].position = 0.0
    node_ramp_clasts.color_ramp.elements[0].color = (0.05, 0.04, 0.03, 1.0) # Dark basalt specks
    node_ramp_clasts.color_ramp.elements[1].position = 0.04
    node_ramp_clasts.color_ramp.elements[1].color = (0.55, 0.50, 0.44, 1.0) # Pumice specks
    node_ramp_clasts.color_ramp.elements.new(0.08)
    node_ramp_clasts.color_ramp.elements[2].color = (1.0, 1.0, 1.0, 1.0)
    links.new(node_voronoi_clasts.outputs['Distance'], node_ramp_clasts.inputs['Fac'])
    
    node_mix_clasts = nodes.new('ShaderNodeMix')
    node_mix_clasts.data_type = 'RGBA'
    node_mix_clasts.blend_type = 'MULTIPLY'
    node_mix_clasts.inputs['Factor'].default_value = 0.55
    links.new(node_ramp_base.outputs['Color'], node_mix_clasts.inputs['A'])
    links.new(node_ramp_clasts.outputs['Color'], node_mix_clasts.inputs['B'])
    
    # 3. Lichen Patina (Upper Left Ceiling & Arch Rim)
    node_vec_sub = nodes.new('ShaderNodeVectorMath')
    node_vec_sub.operation = 'DISTANCE'
    node_vec_sub.inputs[1].default_value = (-1.85, -0.4, 2.25)
    links.new(node_coord.outputs['Object'], node_vec_sub.inputs[0])
    
    node_lichen_ramp = nodes.new('ShaderNodeValToRGB')
    node_lichen_ramp.color_ramp.elements[0].position = 0.20
    node_lichen_ramp.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0)
    node_lichen_ramp.color_ramp.elements[1].position = 2.1
    node_lichen_ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)
    links.new(node_vec_sub.outputs['Value'], node_lichen_ramp.inputs['Fac'])
    
    node_noise_lichen = nodes.new('ShaderNodeTexNoise')
    node_noise_lichen.inputs['Scale'].default_value = 8.0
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
    node_mix_lichen.inputs['B'].default_value = (0.12, 0.18, 0.06, 1.0) # Dark olive-green lichen
    
    links.new(node_mix_lichen.outputs['Result'], node_bsdf.inputs['Base Color'])
    
    # 4. Ultra-Fast Combined Rock Bump (Macro facets + Chisel gouges + Porous pitted cavities)
    node_noise_macro_b = nodes.new('ShaderNodeTexNoise')
    node_noise_macro_b.inputs['Scale'].default_value = 3.2
    node_noise_macro_b.inputs['Detail'].default_value = 4.0
    links.new(node_coord.outputs['Object'], node_noise_macro_b.inputs['Vector'])
    
    node_noise_chisel = nodes.new('ShaderNodeTexNoise')
    node_noise_chisel.inputs['Scale'].default_value = 28.0
    node_noise_chisel.inputs['Detail'].default_value = 5.0
    node_noise_chisel.inputs['Roughness'].default_value = 0.65
    links.new(node_coord.outputs['Object'], node_noise_chisel.inputs['Vector'])
    
    node_voronoi_pores = nodes.new('ShaderNodeTexVoronoi')
    node_voronoi_pores.inputs['Scale'].default_value = 110.0
    node_voronoi_pores.feature = 'DISTANCE_TO_EDGE'
    links.new(node_coord.outputs['Object'], node_voronoi_pores.inputs['Vector'])
    
    node_math_1 = nodes.new('ShaderNodeMath')
    node_math_1.operation = 'MULTIPLY_ADD'
    node_math_1.inputs[1].default_value = 0.50
    links.new(node_noise_macro_b.outputs['Fac'], node_math_1.inputs[0])
    
    node_math_2 = nodes.new('ShaderNodeMath')
    node_math_2.operation = 'MULTIPLY_ADD'
    node_math_2.inputs[1].default_value = 0.35
    links.new(node_noise_chisel.outputs['Fac'], node_math_2.inputs[0])
    links.new(node_voronoi_pores.outputs['Distance'], node_math_2.inputs[2])
    
    node_math_add = nodes.new('ShaderNodeMath')
    node_math_add.operation = 'ADD'
    links.new(node_math_1.outputs['Value'], node_math_add.inputs[0])
    links.new(node_math_2.outputs['Value'], node_math_add.inputs[1])
    
    node_bump = nodes.new('ShaderNodeBump')
    node_bump.inputs['Strength'].default_value = 0.90
    node_bump.inputs['Distance'].default_value = 0.045
    links.new(node_math_add.outputs['Value'], node_bump.inputs['Height'])
    links.new(node_bump.outputs['Normal'], node_bsdf.inputs['Normal'])
    
    links.new(node_bsdf.outputs['BSDF'], node_out.inputs['Surface'])
    cave_shell.data.materials.append(mat_tuff)

    # -------------------------------------------------------------
    # 6. MATERIAL 2: TIRHAZ MILLSTONE (DENSE WEATHERED ANDESITE STONE)
    # -------------------------------------------------------------
    mat_stone = bpy.data.materials.new("M_Dense_Andesite_Stone")
    nt_s = mat_stone.node_tree
    nodes_s = nt_s.nodes
    links_s = nt_s.links
    nodes_s.clear()
    
    node_out_s = nodes_s.new('ShaderNodeOutputMaterial')
    node_bsdf_s = nodes_s.new('ShaderNodeBsdfPrincipled')
    node_bsdf_s.inputs['Roughness'].default_value = 0.92
    node_bsdf_s.inputs['Specular IOR Level'].default_value = 0.25
    
    node_coord_s = nodes_s.new('ShaderNodeTexCoord')
    
    node_noise_s = nodes_s.new('ShaderNodeTexNoise')
    node_noise_s.inputs['Scale'].default_value = 22.0
    node_noise_s.inputs['Detail'].default_value = 6.0
    node_noise_s.inputs['Roughness'].default_value = 0.65
    links_s.new(node_coord_s.outputs['Object'], node_noise_s.inputs['Vector'])
    
    # Dark weathered taupe-brown stone matching reference
    node_ramp_s = nodes_s.new('ShaderNodeValToRGB')
    node_ramp_s.color_ramp.elements[0].position = 0.15
    node_ramp_s.color_ramp.elements[0].color = (0.16, 0.13, 0.10, 1.0) # Dark pit
    node_ramp_s.color_ramp.elements[1].position = 0.85
    node_ramp_s.color_ramp.elements[1].color = (0.32, 0.27, 0.22, 1.0) # Dark weathered taupe-brown stone
    links_s.new(node_noise_s.outputs['Fac'], node_ramp_s.inputs['Fac'])
    links_s.new(node_ramp_s.outputs['Color'], node_bsdf_s.inputs['Base Color'])
    
    node_bump_s = nodes_s.new('ShaderNodeBump')
    node_bump_s.inputs['Strength'].default_value = 0.95
    node_bump_s.inputs['Distance'].default_value = 0.040
    links_s.new(node_noise_s.outputs['Fac'], node_bump_s.inputs['Height'])
    links_s.new(node_bump_s.outputs['Normal'], node_bsdf_s.inputs['Normal'])
    
    links_s.new(node_bsdf_s.outputs['BSDF'], node_out_s.inputs['Surface'])
    millstone.data.materials.append(mat_stone)

    # World background
    world = bpy.data.worlds.new("World_Subterranean")
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.008, 0.005, 0.003, 1.0)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.05
    scene.world = world

    # Export lossless .blend
    st.export_blend("scene.blend")
    print("Exported scene.blend successfully!")

    # Render final output
    scene.render.filepath = os.path.abspath("final_render.png")
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    t1 = time.time()
    print(f"Render completed in {t1 - t0:.2f}s -> final_render.png")

if __name__ == "__main__":
    build_scene()
