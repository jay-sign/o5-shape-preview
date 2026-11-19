import bpy
import bmesh
import math
import os
import shape_tools as st
from mathutils import Vector, Euler, Matrix

def build_perfect_hypogeum():
    st.reset()
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 28
    scene.cycles.preview_samples = 14
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 853
    scene.render.resolution_percentage = 100
    
    # AgX Color Management
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - High Contrast'
    scene.view_settings.exposure = 0.35
    
    # Collections
    col_main = st.ensure_collection("EXP_Cappadocia_Hypogeum")
    col_geo = st.ensure_collection("ENV_ARCHITECTURE")
    col_props = st.ensure_collection("ENV_PROPS")
    col_lights = st.ensure_collection("ENV_LIGHTING")
    
    # -------------------------------------------------------------
    # 1. CAMERA SETUP (24mm Full Frame, Low Subterranean Angle)
    # -------------------------------------------------------------
    cam_data = bpy.data.cameras.new("CAM_Main_Viewpoint")
    cam_data.lens = 25.0
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    cam_data.dof.use_dof = False
    
    cam_obj = bpy.data.objects.new("CAM_Main_Viewpoint", cam_data)
    # Position camera at (0.08, -5.2, 1.20)
    cam_obj.location = Vector((0.08, -5.2, 1.20))
    # Tilted slightly upwards (+3.8 deg) and slight yaw (+1.2 deg)
    cam_obj.rotation_euler = Euler((math.radians(86.2), math.radians(0.0), math.radians(1.2)), 'XYZ')
    bpy.context.scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj
    
    # -------------------------------------------------------------
    # 2. MONOLITHIC SUBTERRANEAN SHELL GEOMETRY
    # -------------------------------------------------------------
    def make_arch_box(name, width, height, y_start, y_end, center_x_start, center_x_end,
                      floor_z=-0.4, wall_ratio=0.52, segments=22, steps=12, top_extra_w=0.0):
        bm = bmesh.new()
        hw = width / 2.0
        h_wall = height * wall_ratio
        h_arch = height - h_wall
        
        # Profile CCW
        profile = [Vector((hw, 0, floor_z)), Vector((hw, 0, h_wall))]
        for i in range(segments + 1):
            ang = (i / segments) * math.pi
            px = (hw + top_extra_w) * math.cos(ang)
            pz = h_wall + h_arch * math.sin(ang)
            profile.append(Vector((px, 0, pz)))
        profile.append(Vector((-hw, 0, h_wall)))
        profile.append(Vector((-hw, 0, floor_z)))
        
        ring_verts = []
        for s in range(steps + 1):
            t = s / steps
            y = y_start + t * (y_end - y_start)
            cx = center_x_start + t * (center_x_end - center_x_start)
            verts = [bm.verts.new((p.x + cx, y, p.z)) for p in profile]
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
    
    # 1. Main Hall: spanning from Y: -7.2 to 0.3
    hall = make_arch_box(
        name="Cutter_Hall",
        width=11.6, height=3.75,
        y_start=-7.2, y_end=0.3,
        center_x_start=0.1, center_x_end=0.1,
        floor_z=-0.4, wall_ratio=0.55, segments=26, steps=16, top_extra_w=0.45
    )
    cutters.append(hall)
    
    # 2. Portal A (Left) - Narrow defensive corridor
    portal_a = make_arch_box(
        name="Cutter_Portal_A",
        width=1.40, height=2.55,
        y_start=-0.2, y_end=4.2,
        center_x_start=-2.65, center_x_end=-2.95,
        floor_z=-0.4, wall_ratio=0.52, segments=20, steps=10
    )
    cutters.append(portal_a)
    
    portal_a_deep = make_arch_box(
        name="Cutter_Portal_A_Deep",
        width=1.25, height=2.35,
        y_start=4.0, y_end=8.5,
        center_x_start=-2.95, center_x_end=-3.40,
        floor_z=-0.4, wall_ratio=0.50, segments=18, steps=8
    )
    cutters.append(portal_a_deep)

    # 3. Portal B (Center) - Golden Chamber Threshold & Inner Sanctum
    portal_b = make_arch_box(
        name="Cutter_Portal_B",
        width=1.52, height=2.75,
        y_start=-0.2, y_end=3.4,
        center_x_start=0.20, center_x_end=0.20,
        floor_z=-0.4, wall_ratio=0.54, segments=22, steps=10
    )
    cutters.append(portal_b)
    
    portal_b_inner = make_arch_box(
        name="Cutter_Portal_B_Inner",
        width=2.40, height=2.90,
        y_start=3.2, y_end=7.5,
        center_x_start=0.22, center_x_end=0.25,
        floor_z=-0.4, wall_ratio=0.54, segments=22, steps=10
    )
    cutters.append(portal_b_inner)

    # 4. Portal C (Right) - Sequential Receding S-Curve Gallery
    # Tier 1: Entrance Arch
    portal_c1 = make_arch_box(
        name="Cutter_Portal_C1",
        width=1.75, height=2.85,
        y_start=-0.2, y_end=3.6,
        center_x_start=2.85, center_x_end=3.30,
        floor_z=-0.4, wall_ratio=0.54, segments=22, steps=10
    )
    cutters.append(portal_c1)
    
    # Tier 2: Middle Arch Rib
    portal_c2 = make_arch_box(
        name="Cutter_Portal_C2",
        width=1.58, height=2.65,
        y_start=3.4, y_end=6.2,
        center_x_start=3.30, center_x_end=4.15,
        floor_z=-0.4, wall_ratio=0.54, segments=20, steps=10
    )
    cutters.append(portal_c2)
    
    # Tier 3: Deep Arch Rib & Rightward bend
    portal_c3 = make_arch_box(
        name="Cutter_Portal_C3",
        width=1.60, height=2.50,
        y_start=6.0, y_end=10.5,
        center_x_start=4.15, center_x_end=5.35,
        floor_z=-0.4, wall_ratio=0.54, segments=20, steps=10
    )
    cutters.append(portal_c3)

    # 5. Wall Niches & Foreground Right Stepped Cutouts
    # Niche in Portal C right wall
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(3.95, 2.4, 1.20))
    niche_c = bpy.context.active_object
    niche_c.name = "Cutter_Niche_C"
    niche_c.scale = (0.50, 0.65, 0.55)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    cutters.append(niche_c)

    # Right foreground alcove & carved opening
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(4.8, -1.2, 1.6))
    right_alcove = bpy.context.active_object
    right_alcove.name = "Cutter_Right_Alcove"
    right_alcove.scale = (2.6, 3.6, 3.2)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    cutters.append(right_alcove)

    # Rock-cut steps in right foreground
    for i, (sz, sx, sy) in enumerate([(0.24, 3.9, -1.0), (0.48, 4.25, -1.0), (0.72, 4.60, -1.0)]):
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
    mod_rem.voxel_size = 0.055
    mod_rem.adaptivity = 0.0
    bpy.ops.object.modifier_apply(modifier="RemeshCave")

    # Flip normals so interior faces point INWARD towards the camera and lights!
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.flip_normals()
    bpy.ops.object.mode_set(mode='OBJECT')

    # Smooth modifier for beautiful organic fillets
    mod_smooth = cave_shell.modifiers.new("Smooth", 'SMOOTH')
    mod_smooth.factor = 0.65
    mod_smooth.iterations = 4
    bpy.ops.object.modifier_apply(modifier="Smooth")

    cave_shell.data.polygons.foreach_set("use_smooth", [True] * len(cave_shell.data.polygons))
    cave_shell.data.update()
    
    # -------------------------------------------------------------
    # 3. TIRHAZ MILLSTONE (ROLLING STONE DOOR)
    # -------------------------------------------------------------
    # In the reference, the millstone sits solidly on the ground
    # Resting against Pillar 1's base on the floor
    bm_stone = bmesh.new()
    segments = 40
    r_outer = 0.65
    r_inner = 0.13
    half_th = 0.17
    
    front_outer = []
    front_inner = []
    back_outer = []
    back_inner = []
    
    for i in range(segments):
        ang = (i / segments) * 2.0 * math.pi
        ca = math.cos(ang)
        sa = math.sin(ang)
        jit = 0.012 * math.sin(ang * 6.0) + 0.006 * math.cos(ang * 11.0)
        ro = r_outer + jit
        ri = r_inner + 0.010 * (math.cos(ang * 4.0))
        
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
    
    # Position millstone grounded on floor at Z = 0.65 (bottom at Z = 0.0)
    # Leaning against Pillar 1 base at X = -1.35, Y = -0.65
    millstone.location = Vector((-1.35, -0.65, 0.64))
    millstone.rotation_euler = Euler((math.radians(84.0), math.radians(-3.0), math.radians(22.0)), 'XYZ')
    
    mod_bev = millstone.modifiers.new("Bevel", 'BEVEL')
    mod_bev.width = 0.02
    mod_bev.segments = 3
    
    # -------------------------------------------------------------
    # 4. PHOTOMETRIC LIGHTING SETUP
    # -------------------------------------------------------------
    def add_light(name, ltype, pos, color, energy, radius=0.1, spot_size=math.radians(45.0), spot_blend=0.35):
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
    l1 = add_light("LGT_PortalB_Hearth", 'POINT', Vector((0.24, 4.6, 0.16)),
                   color=(1.0, 0.56, 0.12), energy=950.0, radius=0.15)
                   
    l1_spill = add_light("LGT_PortalB_Spill", 'POINT', Vector((0.20, 1.6, 0.10)),
                         color=(1.0, 0.50, 0.10), energy=150.0, radius=0.25)

    # Light 2: Receding Tunnel Sequence (Portal C array)
    l2_a = add_light("LGT_TunnelC_01", 'POINT', Vector((3.0, 2.2, 0.55)),
                     color=(1.0, 0.60, 0.18), energy=90.0, radius=0.2)
    l2_b = add_light("LGT_TunnelC_02", 'POINT', Vector((3.8, 4.6, 0.75)),
                     color=(1.0, 0.62, 0.20), energy=240.0, radius=0.25)
    l2_c = add_light("LGT_TunnelC_03", 'POINT', Vector((4.8, 7.5, 0.90)),
                     color=(1.0, 0.58, 0.16), energy=520.0, radius=0.3)

    # Light 3: Left Void Accent / Negative Fill (Portal A)
    l3 = add_light("LGT_ChokeA_NegFill", 'POINT', Vector((-2.9, 4.0, 0.40)),
                   color=(1.0, 0.40, 0.08), energy=18.0, radius=0.4)

    # Light 4: Far Right Raking Graze (2900K warm grazing light on right wall)
    l4 = add_light("LGT_RightWall_Rake", 'SPOT', Vector((5.0, -0.4, 1.75)),
                   color=(1.0, 0.70, 0.30), energy=450.0, radius=0.12,
                   spot_size=math.radians(68.0), spot_blend=0.45)
    l4.rotation_euler = Euler((math.radians(45.0), math.radians(18.0), math.radians(-115.0)), 'XYZ')

    # Light 5: Foreground Ambient Bounce (Behind camera)
    l5 = add_light("LGT_Foreground_Ambient", 'POINT', Vector((0.1, -4.0, 1.8)),
                   color=(1.0, 0.50, 0.15), energy=65.0, radius=1.6)

    # -------------------------------------------------------------
    # 5. PROCEDURAL MATERIALS (Ignimbrite / Tuff Rock & Millstone)
    # -------------------------------------------------------------
    mat_tuff = bpy.data.materials.new("M_Volcanic_Tuff_Ignimbrite")
    nt = mat_tuff.node_tree
    nodes = nt.nodes
    links = nt.links
    nodes.clear()
    
    node_out = nodes.new('ShaderNodeOutputMaterial')
    node_bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    node_bsdf.inputs['Roughness'].default_value = 0.94
    node_bsdf.inputs['Specular IOR Level'].default_value = 0.32
    node_bsdf.inputs['Subsurface Weight'].default_value = 0.08
    node_bsdf.inputs['Subsurface Scale'].default_value = 0.04
    node_bsdf.inputs['Subsurface Radius'].default_value = (0.015, 0.008, 0.003)
    
    node_coord = nodes.new('ShaderNodeTexCoord')
    
    # Macro color variation: Warm buff ochre to rich golden brown
    node_noise_macro = nodes.new('ShaderNodeTexNoise')
    node_noise_macro.inputs['Scale'].default_value = 0.8
    node_noise_macro.inputs['Detail'].default_value = 4.0
    node_noise_macro.inputs['Roughness'].default_value = 0.60
    links.new(node_coord.outputs['Object'], node_noise_macro.inputs['Vector'])
    
    node_ramp_base = nodes.new('ShaderNodeValToRGB')
    node_ramp_base.color_ramp.elements[0].position = 0.15
    node_ramp_base.color_ramp.elements[0].color = (0.44, 0.28, 0.14, 1.0)
    node_ramp_base.color_ramp.elements[1].position = 0.85
    node_ramp_base.color_ramp.elements[1].color = (0.76, 0.54, 0.32, 1.0)
    links.new(node_noise_macro.outputs['Fac'], node_ramp_base.inputs['Fac'])
    
    # Voronoi for clasts
    node_voronoi_clasts = nodes.new('ShaderNodeTexVoronoi')
    node_voronoi_clasts.inputs['Scale'].default_value = 45.0
    links.new(node_coord.outputs['Object'], node_voronoi_clasts.inputs['Vector'])
    
    node_ramp_clasts = nodes.new('ShaderNodeValToRGB')
    node_ramp_clasts.color_ramp.elements[0].position = 0.0
    node_ramp_clasts.color_ramp.elements[0].color = (0.10, 0.09, 0.08, 1.0)
    node_ramp_clasts.color_ramp.elements[1].position = 0.07
    node_ramp_clasts.color_ramp.elements[1].color = (0.88, 0.84, 0.78, 1.0)
    node_ramp_clasts.color_ramp.elements.new(0.11)
    node_ramp_clasts.color_ramp.elements[2].color = (1.0, 1.0, 1.0, 1.0)
    links.new(node_voronoi_clasts.outputs['Distance'], node_ramp_clasts.inputs['Fac'])
    
    node_mix_clasts = nodes.new('ShaderNodeMix')
    node_mix_clasts.data_type = 'RGBA'
    node_mix_clasts.blend_type = 'MULTIPLY'
    node_mix_clasts.inputs['Factor'].default_value = 0.55
    links.new(node_ramp_base.outputs['Color'], node_mix_clasts.inputs['A'])
    links.new(node_ramp_clasts.outputs['Color'], node_mix_clasts.inputs['B'])
    
    # Lichen ONLY on upper-left arch ceiling above Portal A
    # Distance from (-2.6, 0.5, 2.7)
    node_vec_sub = nodes.new('ShaderNodeVectorMath')
    node_vec_sub.operation = 'DISTANCE'
    node_vec_sub.inputs[1].default_value = (-2.65, 0.8, 2.65)
    links.new(node_coord.outputs['Object'], node_vec_sub.inputs[0])
    
    node_lichen_ramp = nodes.new('ShaderNodeValToRGB')
    node_lichen_ramp.color_ramp.elements[0].position = 0.6
    node_lichen_ramp.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0) # Within radius -> lichen
    node_lichen_ramp.color_ramp.elements[1].position = 1.6
    node_lichen_ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0) # Outside radius -> no lichen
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
    node_mix_lichen.inputs['B'].default_value = (0.26, 0.34, 0.16, 1.0) # Subtle olive sage lichen
    
    links.new(node_mix_lichen.outputs['Result'], node_bsdf.inputs['Base Color'])
    
    # Bump / Normal generation: Multi-frequency noise (adze pick marks + fine porosity)
    node_bump_adze = nodes.new('ShaderNodeBump')
    node_bump_adze.inputs['Strength'].default_value = 0.48
    node_bump_adze.inputs['Distance'].default_value = 0.035
    
    node_noise_adze = nodes.new('ShaderNodeTexNoise')
    node_noise_adze.inputs['Scale'].default_value = 24.0
    node_noise_adze.inputs['Detail'].default_value = 5.0
    node_noise_adze.inputs['Roughness'].default_value = 0.65
    links.new(node_coord.outputs['Object'], node_noise_adze.inputs['Vector'])
    links.new(node_noise_adze.outputs['Fac'], node_bump_adze.inputs['Height'])
    
    links.new(node_bump_adze.outputs['Normal'], node_bsdf.inputs['Normal'])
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
    node_bsdf_s.inputs['Roughness'].default_value = 0.90
    node_bsdf_s.inputs['Specular IOR Level'].default_value = 0.35
    
    node_coord_s = nodes_s.new('ShaderNodeTexCoord')
    
    node_noise_s = nodes_s.new('ShaderNodeTexNoise')
    node_noise_s.inputs['Scale'].default_value = 18.0
    node_noise_s.inputs['Detail'].default_value = 5.0
    links_s.new(node_coord_s.outputs['Object'], node_noise_s.inputs['Vector'])
    
    node_ramp_s = nodes_s.new('ShaderNodeValToRGB')
    node_ramp_s.color_ramp.elements[0].position = 0.2
    node_ramp_s.color_ramp.elements[0].color = (0.45, 0.38, 0.30, 1.0)
    node_ramp_s.color_ramp.elements[1].position = 0.8
    node_ramp_s.color_ramp.elements[1].color = (0.72, 0.62, 0.50, 1.0)
    links_s.new(node_noise_s.outputs['Fac'], node_ramp_s.inputs['Fac'])
    
    links_s.new(node_ramp_s.outputs['Color'], node_bsdf_s.inputs['Base Color'])
    
    node_bump_s = nodes_s.new('ShaderNodeBump')
    node_bump_s.inputs['Strength'].default_value = 0.60
    node_bump_s.inputs['Distance'].default_value = 0.03
    links_s.new(node_noise_s.outputs['Fac'], node_bump_s.inputs['Height'])
    links_s.new(node_bump_s.outputs['Normal'], node_bsdf_s.inputs['Normal'])
    
    links_s.new(node_bsdf_s.outputs['BSDF'], node_out_s.inputs['Surface'])
    millstone.data.materials.append(mat_stone)

    # World background: pure black
    world = bpy.data.worlds.new("World_Subterranean")
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.0, 0.0, 0.0, 1.0)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.0
    scene.world = world

    render_path = os.path.abspath("cycles_perfect_test.png")
    scene.render.filepath = render_path
    bpy.ops.render.render(write_still=True)
    print(f"Cycles perfect test render saved to {render_path}")

if __name__ == "__main__":
    build_perfect_hypogeum()
