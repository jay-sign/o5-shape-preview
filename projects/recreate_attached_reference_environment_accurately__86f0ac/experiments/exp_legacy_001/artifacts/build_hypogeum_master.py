import bpy
import bmesh
import math
import os
import shape_tools as st
from mathutils import Vector, Euler, Matrix

def build_hypogeum_master():
    st.reset()
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 32
    scene.cycles.preview_samples = 16
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1280
    scene.render.resolution_percentage = 100
    
    # AgX Color Management
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - High Contrast'
    scene.view_settings.exposure = 0.28
    
    # Collections
    col_main = st.ensure_collection("EXP_Cappadocia_Hypogeum")
    col_geo = st.ensure_collection("ENV_ARCHITECTURE")
    col_props = st.ensure_collection("ENV_PROPS")
    col_lights = st.ensure_collection("ENV_LIGHTING")
    
    # -------------------------------------------------------------
    # 1. CAMERA SETUP
    # -------------------------------------------------------------
    cam_data = bpy.data.cameras.new("CAM_Main_Viewpoint")
    cam_data.lens = 24.5
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    cam_data.dof.use_dof = False
    
    cam_obj = bpy.data.objects.new("CAM_Main_Viewpoint", cam_data)
    cam_obj.location = Vector((0.08, -5.2, 1.22))
    cam_obj.rotation_euler = Euler((math.radians(86.6), math.radians(0.0), math.radians(0.8)), 'XYZ')
    bpy.context.scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj
    
    # -------------------------------------------------------------
    # 2. ARCH CUTTER HELPER
    # -------------------------------------------------------------
    def make_arch_cutter(name, width, height, y_start, y_end, center_x_start, center_x_end,
                         floor_z=-0.4, wall_ratio=0.48, segments=24, steps=14,
                         top_extra_w=0.0, z_start=0.0, z_end=0.0, round_top_exp=1.0):
        bm = bmesh.new()
        hw = width / 2.0
        h_wall = height * wall_ratio
        h_arch = height - h_wall
        
        # Profile CCW with parabolic/elliptical curvature
        profile = [Vector((hw, 0, floor_z)), Vector((hw, 0, h_wall))]
        for i in range(segments + 1):
            ang = (i / segments) * math.pi
            px = (hw + top_extra_w) * math.cos(ang)
            # Arch height with shape exponent for authentic Romanesque/parabolic vaulting
            sin_val = math.sin(ang)
            pz = h_wall + h_arch * (sin_val ** round_top_exp)
            profile.append(Vector((px, 0, pz)))
        profile.append(Vector((-hw, 0, h_wall)))
        profile.append(Vector((-hw, 0, floor_z)))
        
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
    # Width: 12.0m, Height: 3.10m, reaching from Y: -7.5 to 0.4.
    # Note height 3.10m creates the heavy overarching cavern ceiling visible in the reference!
    hall = make_arch_cutter(
        name="Cutter_Main_Hall",
        width=12.0, height=3.05,
        y_start=-7.5, y_end=0.4,
        center_x_start=0.1, center_x_end=0.1,
        floor_z=-0.4, wall_ratio=0.48, segments=28, steps=18,
        top_extra_w=0.4, round_top_exp=0.92
    )
    cutters.append(hall)

    # Ceiling Pockets & Excavation Hollows in Foreground Dome (matches reference organic cave top)
    for i, (hx, hy, hz, rx, ry, rz) in enumerate([
        (-1.8, -1.8, 2.75, 1.4, 1.6, 0.45),
        (0.6, -1.5, 2.80, 1.6, 1.8, 0.50),
        (2.4, -2.0, 2.70, 1.5, 1.5, 0.45),
        (-2.6, 0.2, 2.50, 1.2, 1.2, 0.40),
    ]):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=12, radius=1.0, location=(hx, hy, hz))
        hollow = bpy.context.active_object
        hollow.name = f"Cutter_Ceiling_Hollow_{i}"
        hollow.scale = (rx, ry, rz)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        cutters.append(hollow)
    
    # 2. Portal A (Left Tunnel - Defensive Dark Choke)
    portal_a1 = make_arch_cutter(
        name="Cutter_Portal_A1",
        width=1.52, height=2.45,
        y_start=-0.2, y_end=2.6,
        center_x_start=-2.75, center_x_end=-2.95,
        floor_z=-0.4, wall_ratio=0.50, segments=20, steps=10, round_top_exp=0.95
    )
    cutters.append(portal_a1)
    
    portal_a2 = make_arch_cutter(
        name="Cutter_Portal_A2",
        width=1.35, height=2.25,
        y_start=2.4, y_end=7.5,
        center_x_start=-2.95, center_x_end=-3.60,
        floor_z=-0.4, wall_ratio=0.48, segments=18, steps=10, round_top_exp=0.95
    )
    cutters.append(portal_a2)

    # 3. Portal B (Center Chamber - Radiant Golden Hearth)
    # Outer Portal B Archway
    portal_b1 = make_arch_cutter(
        name="Cutter_Portal_B1",
        width=1.52, height=2.58,
        y_start=-0.2, y_end=2.4,
        center_x_start=0.20, center_x_end=0.20,
        floor_z=-0.4, wall_ratio=0.50, segments=24, steps=10, round_top_exp=0.88
    )
    cutters.append(portal_b1)
    
    # Middle Chamber Archway (Inner room with golden floor)
    portal_b2 = make_arch_cutter(
        name="Cutter_Portal_B2",
        width=2.40, height=2.78,
        y_start=2.2, y_end=5.6,
        center_x_start=0.22, center_x_end=0.25,
        floor_z=-0.4, wall_ratio=0.50, segments=24, steps=12, round_top_exp=0.90
    )
    cutters.append(portal_b2)
    
    # Back Alcove of Center Chamber
    portal_b3 = make_arch_cutter(
        name="Cutter_Portal_B3",
        width=1.55, height=2.25,
        y_start=5.4, y_end=7.6,
        center_x_start=0.25, center_x_end=0.25,
        floor_z=-0.4, wall_ratio=0.48, segments=20, steps=8, round_top_exp=0.95
    )
    cutters.append(portal_b3)

    # 4. Portal C (Right Gallery - Sequential Receding S-Curve)
    # Tier 1: Outer Entrance Arch
    portal_c1 = make_arch_cutter(
        name="Cutter_Portal_C1",
        width=1.82, height=2.68,
        y_start=-0.2, y_end=2.6,
        center_x_start=2.90, center_x_end=3.30,
        floor_z=-0.4, wall_ratio=0.50, segments=22, steps=10, round_top_exp=0.90
    )
    cutters.append(portal_c1)
    
    # Tier 2: Second Arch Rib
    portal_c2 = make_arch_cutter(
        name="Cutter_Portal_C2",
        width=1.62, height=2.52,
        y_start=2.4, y_end=5.2,
        center_x_start=3.30, center_x_end=4.05,
        floor_z=-0.4, wall_ratio=0.50, segments=22, steps=10, round_top_exp=0.90
    )
    cutters.append(portal_c2)
    
    # Tier 3: Third Arch Rib & Curve
    portal_c3 = make_arch_cutter(
        name="Cutter_Portal_C3",
        width=1.52, height=2.38,
        y_start=5.0, y_end=7.8,
        center_x_start=4.05, center_x_end=4.95,
        floor_z=-0.4, wall_ratio=0.50, segments=20, steps=10, round_top_exp=0.92
    )
    cutters.append(portal_c3)
    
    # Tier 4: Deep glowing bend
    portal_c4 = make_arch_cutter(
        name="Cutter_Portal_C4",
        width=1.45, height=2.28,
        y_start=7.6, y_end=11.0,
        center_x_start=4.95, center_x_end=6.10,
        floor_z=-0.4, wall_ratio=0.50, segments=18, steps=10, round_top_exp=0.92
    )
    cutters.append(portal_c4)

    # 5. Right Wall Niche & Rock Steps & Right Outer Arch Frame
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(4.05, 2.2, 1.20))
    niche_c = bpy.context.active_object
    niche_c.name = "Cutter_Niche_C"
    niche_c.scale = (0.55, 0.70, 0.58)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    cutters.append(niche_c)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(4.85, -1.4, 1.5))
    right_alcove = bpy.context.active_object
    right_alcove.name = "Cutter_Right_Alcove"
    right_alcove.scale = (2.6, 3.8, 3.2)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    cutters.append(right_alcove)

    # Rock-cut steps / bench in right foreground
    for i, (sz, sx, sy) in enumerate([(0.22, 3.85, -1.2), (0.45, 4.20, -1.2), (0.68, 4.55, -1.2)]):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, sy, sz))
        step_cutter = bpy.context.active_object
        step_cutter.name = f"Cutter_Step_{i}"
        step_cutter.scale = (0.9, 1.6, 0.35)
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

    # Voxel remesh to unify all intersecting tunnels into seamless organic geometry
    mod_rem = cave_shell.modifiers.new("RemeshCave", 'REMESH')
    mod_rem.mode = 'VOXEL'
    mod_rem.voxel_size = 0.045
    mod_rem.adaptivity = 0.0
    bpy.ops.object.modifier_apply(modifier="RemeshCave")

    # Flip normals so interior faces point INWARD towards the camera and lights!
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.flip_normals()
    bpy.ops.object.mode_set(mode='OBJECT')

    # Smooth modifier for beautiful organic fillets
    mod_smooth = cave_shell.modifiers.new("Smooth", 'SMOOTH')
    mod_smooth.factor = 0.70
    mod_smooth.iterations = 5
    bpy.ops.object.modifier_apply(modifier="Smooth")

    cave_shell.data.polygons.foreach_set("use_smooth", [True] * len(cave_shell.data.polygons))
    cave_shell.data.update()

    # -------------------------------------------------------------
    # 3. TIRHAZ MILLSTONE (ROLLING STONE DOOR)
    # -------------------------------------------------------------
    bm_stone = bmesh.new()
    segments = 48
    r_outer = 0.68
    r_inner = 0.14
    half_th = 0.18
    
    front_outer = []
    front_inner = []
    back_outer = []
    back_inner = []
    
    for i in range(segments):
        ang = (i / segments) * 2.0 * math.pi
        ca = math.cos(ang)
        sa = math.sin(ang)
        # Chiseled circular roughness
        jit = 0.015 * math.sin(ang * 5.0) + 0.008 * math.cos(ang * 13.0) + 0.005 * math.sin(ang * 23.0)
        ro = r_outer + jit
        # Square-rounded inner axle hole
        sq_fac = (math.cos(ang * 4.0)) * 0.02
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
    
    # Grounded on floor at Pillar 1 base: X = -1.10, Y = -0.45, Z = 0.65
    millstone.location = Vector((-1.10, -0.45, 0.65))
    millstone.rotation_euler = Euler((math.radians(84.0), math.radians(-3.0), math.radians(22.0)), 'XYZ')
    
    mod_bev = millstone.modifiers.new("Bevel", 'BEVEL')
    mod_bev.width = 0.025
    mod_bev.segments = 3
    
    # -------------------------------------------------------------
    # 4. LIGHTING SETUP (PRECISE PHOTOMETRIC CHIAROSCURO)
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

    # Light 1: Radiant Golden Hearth behind Portal B (2100K)
    l1 = add_light("LGT_PortalB_Hearth", 'POINT', Vector((0.24, 3.8, 0.16)),
                   color=(1.0, 0.54, 0.12), energy=720.0, radius=0.16)
                   
    l1_spill = add_light("LGT_PortalB_Spill", 'POINT', Vector((0.20, 1.2, 0.12)),
                         color=(1.0, 0.48, 0.10), energy=110.0, radius=0.25)
                         
    l1_back = add_light("LGT_PortalB_Back", 'POINT', Vector((0.25, 6.2, 0.60)),
                        color=(1.0, 0.42, 0.08), energy=140.0, radius=0.35)

    # Light 2: Receding Tunnel Sequence (Portal C array)
    l2_a = add_light("LGT_TunnelC_01", 'POINT', Vector((3.0, 1.8, 0.55)),
                     color=(1.0, 0.58, 0.16), energy=75.0, radius=0.20)
    l2_b = add_light("LGT_TunnelC_02", 'POINT', Vector((3.7, 4.0, 0.72)),
                     color=(1.0, 0.60, 0.18), energy=190.0, radius=0.25)
    l2_c = add_light("LGT_TunnelC_03", 'POINT', Vector((4.6, 6.6, 0.88)),
                     color=(1.0, 0.56, 0.14), energy=420.0, radius=0.30)
    l2_d = add_light("LGT_TunnelC_04", 'POINT', Vector((5.6, 9.4, 1.05)),
                     color=(1.0, 0.52, 0.12), energy=560.0, radius=0.35)

    # Light 3: Left Void Accent / Negative Fill (Portal A)
    l3 = add_light("LGT_ChokeA_NegFill", 'POINT', Vector((-2.9, 3.6, 0.40)),
                   color=(1.0, 0.38, 0.06), energy=12.0, radius=0.40)

    # Light 4: Far Right Raking Graze (2900K warm grazing light on right wall)
    l4 = add_light("LGT_RightWall_Rake", 'SPOT', Vector((4.8, -0.4, 1.70)),
                   color=(1.0, 0.68, 0.28), energy=360.0, radius=0.12,
                   spot_size=math.radians(68.0), spot_blend=0.45)
    l4.rotation_euler = Euler((math.radians(40.0), math.radians(18.0), math.radians(-115.0)), 'XYZ')

    # Light 5: Foreground Ambient Bounce (Behind camera)
    l5 = add_light("LGT_Foreground_Ambient", 'POINT', Vector((0.1, -4.2, 1.6)),
                   color=(1.0, 0.46, 0.12), energy=50.0, radius=1.8)

    # -------------------------------------------------------------
    # 5. PROCEDURAL MATERIALS (Rich Ignimbrite / Tuff Rock with Lichen Patina & Porous Detail)
    # -------------------------------------------------------------
    mat_tuff = bpy.data.materials.new("M_Volcanic_Tuff_Ignimbrite")
    nt = mat_tuff.node_tree
    nodes = nt.nodes
    links = nt.links
    nodes.clear()
    
    node_out = nodes.new('ShaderNodeOutputMaterial')
    node_bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    node_bsdf.inputs['Roughness'].default_value = 0.90
    node_bsdf.inputs['Specular IOR Level'].default_value = 0.30
    node_bsdf.inputs['Subsurface Weight'].default_value = 0.06
    node_bsdf.inputs['Subsurface Scale'].default_value = 0.03
    node_bsdf.inputs['Subsurface Radius'].default_value = (0.015, 0.008, 0.003)
    
    node_coord = nodes.new('ShaderNodeTexCoord')
    
    # 1. Base Ochre / Sandstone color matrix
    node_noise_macro = nodes.new('ShaderNodeTexNoise')
    node_noise_macro.inputs['Scale'].default_value = 1.4
    node_noise_macro.inputs['Detail'].default_value = 5.0
    node_noise_macro.inputs['Roughness'].default_value = 0.60
    links.new(node_coord.outputs['Object'], node_noise_macro.inputs['Vector'])
    
    node_ramp_base = nodes.new('ShaderNodeValToRGB')
    node_ramp_base.color_ramp.elements[0].position = 0.10
    node_ramp_base.color_ramp.elements[0].color = (0.38, 0.22, 0.10, 1.0) # Deep shadow umber
    node_ramp_base.color_ramp.elements[1].position = 0.85
    node_ramp_base.color_ramp.elements[1].color = (0.76, 0.54, 0.32, 1.0) # Warm ochre buff
    links.new(node_noise_macro.outputs['Fac'], node_ramp_base.inputs['Fac'])
    
    # Ambient Occlusion node for realistic underground crevice darkening
    node_ao = nodes.new('ShaderNodeAmbientOcclusion')
    node_ao.inputs['Distance'].default_value = 0.8
    node_ao.samples = 8
    
    node_ao_ramp = nodes.new('ShaderNodeValToRGB')
    node_ao_ramp.color_ramp.elements[0].position = 0.1
    node_ao_ramp.color_ramp.elements[0].color = (0.35, 0.20, 0.10, 1.0) # Dark crevice
    node_ao_ramp.color_ramp.elements[1].position = 0.9
    node_ao_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    links.new(node_ao.outputs['AO'], node_ao_ramp.inputs['Fac'])
    
    node_mix_ao = nodes.new('ShaderNodeMix')
    node_mix_ao.data_type = 'RGBA'
    node_mix_ao.blend_type = 'MULTIPLY'
    node_mix_ao.inputs['Factor'].default_value = 0.60
    links.new(node_ramp_base.outputs['Color'], node_mix_ao.inputs['A'])
    links.new(node_ao_ramp.outputs['Color'], node_mix_ao.inputs['B'])
    
    # 2. Lithic fragments / Pumice & Basalt inclusions
    node_voronoi_clasts = nodes.new('ShaderNodeTexVoronoi')
    node_voronoi_clasts.inputs['Scale'].default_value = 60.0
    links.new(node_coord.outputs['Object'], node_voronoi_clasts.inputs['Vector'])
    
    node_ramp_clasts = nodes.new('ShaderNodeValToRGB')
    node_ramp_clasts.color_ramp.elements[0].position = 0.0
    node_ramp_clasts.color_ramp.elements[0].color = (0.12, 0.10, 0.09, 1.0) # Dark basalt flecks
    node_ramp_clasts.color_ramp.elements[1].position = 0.06
    node_ramp_clasts.color_ramp.elements[1].color = (0.90, 0.86, 0.80, 1.0) # Pale pumice lapilli
    node_ramp_clasts.color_ramp.elements.new(0.12)
    node_ramp_clasts.color_ramp.elements[2].color = (1.0, 1.0, 1.0, 1.0)
    links.new(node_voronoi_clasts.outputs['Distance'], node_ramp_clasts.inputs['Fac'])
    
    node_mix_clasts = nodes.new('ShaderNodeMix')
    node_mix_clasts.data_type = 'RGBA'
    node_mix_clasts.blend_type = 'MULTIPLY'
    node_mix_clasts.inputs['Factor'].default_value = 0.45
    links.new(node_mix_ao.outputs['Result'], node_mix_clasts.inputs['A'])
    links.new(node_ramp_clasts.outputs['Color'], node_mix_clasts.inputs['B'])
    
    # 3. Lichen Patina (Upper Left Ceiling & Arch Rim)
    node_vec_sub = nodes.new('ShaderNodeVectorMath')
    node_vec_sub.operation = 'DISTANCE'
    node_vec_sub.inputs[1].default_value = (-2.60, 0.2, 2.50)
    links.new(node_coord.outputs['Object'], node_vec_sub.inputs[0])
    
    node_lichen_ramp = nodes.new('ShaderNodeValToRGB')
    node_lichen_ramp.color_ramp.elements[0].position = 0.5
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
    node_mix_lichen.inputs['B'].default_value = (0.22, 0.30, 0.12, 1.0) # Vivid olive green lichen
    
    links.new(node_mix_lichen.outputs['Result'], node_bsdf.inputs['Base Color'])
    
    # 4. Multi-Frequency Bump Mapping (Macro rock waves + Adze chisel + Fine porosity)
    node_bump_macro = nodes.new('ShaderNodeBump')
    node_bump_macro.inputs['Strength'].default_value = 0.40
    node_bump_macro.inputs['Distance'].default_value = 0.06
    
    node_noise_macro_bump = nodes.new('ShaderNodeTexNoise')
    node_noise_macro_bump.inputs['Scale'].default_value = 3.5
    node_noise_macro_bump.inputs['Detail'].default_value = 4.0
    links.new(node_coord.outputs['Object'], node_noise_macro_bump.inputs['Vector'])
    links.new(node_noise_macro_bump.outputs['Fac'], node_bump_macro.inputs['Height'])
    
    node_bump_adze = nodes.new('ShaderNodeBump')
    node_bump_adze.inputs['Strength'].default_value = 0.65
    node_bump_adze.inputs['Distance'].default_value = 0.035
    
    node_noise_adze = nodes.new('ShaderNodeTexNoise')
    node_noise_adze.inputs['Scale'].default_value = 32.0
    node_noise_adze.inputs['Detail'].default_value = 6.0
    node_noise_adze.inputs['Roughness'].default_value = 0.70
    links.new(node_coord.outputs['Object'], node_noise_adze.inputs['Vector'])
    links.new(node_noise_adze.outputs['Fac'], node_bump_adze.inputs['Height'])
    
    node_bump_fine = nodes.new('ShaderNodeBump')
    node_bump_fine.inputs['Strength'].default_value = 0.50
    node_bump_fine.inputs['Distance'].default_value = 0.008
    
    node_noise_fine = nodes.new('ShaderNodeTexNoise')
    node_noise_fine.inputs['Scale'].default_value = 160.0
    node_noise_fine.inputs['Detail'].default_value = 5.0
    links.new(node_coord.outputs['Object'], node_noise_fine.inputs['Vector'])
    links.new(node_noise_fine.outputs['Fac'], node_bump_fine.inputs['Height'])
    
    # Link bump chain
    links.new(node_bump_macro.outputs['Normal'], node_bump_adze.inputs['Normal'])
    links.new(node_bump_adze.outputs['Normal'], node_bump_fine.inputs['Normal'])
    links.new(node_bump_fine.outputs['Normal'], node_bsdf.inputs['Normal'])
    links.new(node_bsdf.outputs['BSDF'], node_out.inputs['Surface'])
    
    cave_shell.data.materials.append(mat_tuff)

    # Material 2: Tirhaz Millstone (Dense Andesite Stone)
    mat_stone = bpy.data.materials.new("M_Dense_Andesite_Stone")
    nt_s = mat_stone.node_tree
    nodes_s = nt_s.nodes
    links_s = nt_s.links
    nodes_s.clear()
    
    node_out_s = nodes_s.new('ShaderNodeOutputMaterial')
    node_bsdf_s = nodes_s.new('ShaderNodeBsdfPrincipled')
    node_bsdf_s.inputs['Roughness'].default_value = 0.94
    node_bsdf_s.inputs['Specular IOR Level'].default_value = 0.32
    
    node_coord_s = nodes_s.new('ShaderNodeTexCoord')
    
    node_noise_s = nodes_s.new('ShaderNodeTexNoise')
    node_noise_s.inputs['Scale'].default_value = 24.0
    node_noise_s.inputs['Detail'].default_value = 6.0
    node_noise_s.inputs['Roughness'].default_value = 0.65
    links_s.new(node_coord_s.outputs['Object'], node_noise_s.inputs['Vector'])
    
    node_ramp_s = nodes_s.new('ShaderNodeValToRGB')
    node_ramp_s.color_ramp.elements[0].position = 0.15
    node_ramp_s.color_ramp.elements[0].color = (0.42, 0.36, 0.28, 1.0)
    node_ramp_s.color_ramp.elements[1].position = 0.85
    node_ramp_s.color_ramp.elements[1].color = (0.75, 0.65, 0.52, 1.0)
    links_s.new(node_noise_s.outputs['Fac'], node_ramp_s.inputs['Fac'])
    
    links_s.new(node_ramp_s.outputs['Color'], node_bsdf_s.inputs['Base Color'])
    
    node_bump_s = nodes_s.new('ShaderNodeBump')
    node_bump_s.inputs['Strength'].default_value = 0.80
    node_bump_s.inputs['Distance'].default_value = 0.035
    links_s.new(node_noise_s.outputs['Fac'], node_bump_s.inputs['Height'])
    links_s.new(node_bump_s.outputs['Normal'], node_bsdf_s.inputs['Normal'])
    
    links_s.new(node_bsdf_s.outputs['BSDF'], node_out_s.inputs['Surface'])
    millstone.data.materials.append(mat_stone)

    # World background
    world = bpy.data.worlds.new("World_Subterranean")
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.02, 0.012, 0.006, 1.0)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.2
    scene.world = world

    st.export_blend("scene.blend")
    print("Hypogeum master scene built & exported to scene.blend successfully!")

if __name__ == "__main__":
    build_hypogeum_master()
