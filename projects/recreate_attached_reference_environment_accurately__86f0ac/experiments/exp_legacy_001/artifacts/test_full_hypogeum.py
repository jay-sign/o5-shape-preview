import bpy
import bmesh
import math
import os
from mathutils import Vector, Euler, Matrix

def build_and_render_test():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 48
    scene.cycles.preview_samples = 16
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 853
    
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - High Contrast'
    scene.view_settings.exposure = 0.45
    
    col = bpy.context.scene.collection
    
    # -------------------------------------------------------------
    # 1. CAMERA SETUP
    # -------------------------------------------------------------
    cam_data = bpy.data.cameras.new("CAM_Main_Viewpoint")
    cam_data.lens = 28.0
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    cam_obj = bpy.data.objects.new("CAM_Main_Viewpoint", cam_data)
    cam_obj.location = Vector((0.0, -2.7, 1.18))
    # Slight upward pitch (+3.5 deg) and very slight right yaw (+2 deg)
    cam_obj.rotation_euler = Euler((math.radians(86.5), math.radians(0.0), math.radians(2.0)), 'XYZ')
    col.objects.link(cam_obj)
    scene.camera = cam_obj
    
    # -------------------------------------------------------------
    # 2. SUBTRACTIVE ROCK MASS & CUTTERS
    # -------------------------------------------------------------
    # Outer rock box
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 2.5, 1.4))
    rock_mass = bpy.context.active_object
    rock_mass.name = "GEO_Subterranean_Shell"
    rock_mass.scale = (14.0, 16.0, 5.8)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    
    def make_arch_cutter(name, width, height, y_start, y_end, center_x_start, center_x_end,
                         floor_z=-0.3, wall_ratio=0.55, segments=20, steps=14, top_extra_w=0.0):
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
        col.objects.link(obj)
        return obj

    cutters = []
    
    # 1. Main Hall Cutter (where camera is standing, extending back to camera position)
    # Open front to Y = -6.0 so camera is well inside the hollow space
    hall = make_arch_cutter(
        name="Cutter_Main_Hall",
        width=8.4, height=3.3,
        y_start=-6.0, y_end=1.1,
        center_x_start=-0.1, center_x_end=-0.1,
        floor_z=-0.3, wall_ratio=0.55, segments=24, steps=16, top_extra_w=0.3
    )
    cutters.append(hall)
    
    # 2. Left Portal (Portal A) - Tunnel leading to dark corridor
    portal_a = make_arch_cutter(
        name="Cutter_Portal_A",
        width=1.18, height=2.18,
        y_start=0.8, y_end=6.5,
        center_x_start=-2.15, center_x_end=-2.65,
        floor_z=-0.3, wall_ratio=0.52, segments=18, steps=12
    )
    cutters.append(portal_a)
    
    # Portal A inner chamber / back room
    portal_a_back = make_arch_cutter(
        name="Cutter_Portal_A_Back",
        width=1.8, height=2.4,
        y_start=3.5, y_end=8.0,
        center_x_start=-2.6, center_x_end=-2.8,
        floor_z=-0.3, wall_ratio=0.5, segments=16, steps=8
    )
    cutters.append(portal_a_back)

    # 3. Center Portal (Portal B) - Golden Chamber
    portal_b = make_arch_cutter(
        name="Cutter_Portal_B",
        width=1.36, height=2.32,
        y_start=0.8, y_end=3.4,
        center_x_start=0.15, center_x_end=0.15,
        floor_z=-0.3, wall_ratio=0.55, segments=20, steps=8
    )
    cutters.append(portal_b)
    
    # Portal B Inner Chamber (glowing room behind inner arch)
    portal_b_inner = make_arch_cutter(
        name="Cutter_Portal_B_Inner",
        width=2.1, height=2.5,
        y_start=3.2, y_end=6.5,
        center_x_start=0.18, center_x_end=0.20,
        floor_z=-0.3, wall_ratio=0.55, segments=20, steps=8
    )
    cutters.append(portal_b_inner)

    # 4. Right Portal (Portal C) - Sequential receding gallery
    # Segment C1: Entrance arch
    portal_c1 = make_arch_cutter(
        name="Cutter_Portal_C1",
        width=1.55, height=2.48,
        y_start=0.8, y_end=3.5,
        center_x_start=2.35, center_x_end=2.65,
        floor_z=-0.3, wall_ratio=0.55, segments=20, steps=10
    )
    cutters.append(portal_c1)
    
    # Segment C2: Second arch rib & corridor
    portal_c2 = make_arch_cutter(
        name="Cutter_Portal_C2",
        width=1.45, height=2.38,
        y_start=3.3, y_end=5.8,
        center_x_start=2.65, center_x_end=3.25,
        floor_z=-0.3, wall_ratio=0.55, segments=20, steps=10
    )
    cutters.append(portal_c2)
    
    # Segment C3: Third arch rib & curving deep chamber
    portal_c3 = make_arch_cutter(
        name="Cutter_Portal_C3",
        width=1.6, height=2.30,
        y_start=5.6, y_end=9.0,
        center_x_start=3.25, center_x_end=4.20,
        floor_z=-0.3, wall_ratio=0.55, segments=20, steps=10
    )
    cutters.append(portal_c3)

    # 5. Carved Wall Niches & Ledges on the Right Foreground
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(3.0, 2.2, 1.0))
    niche_c = bpy.context.active_object
    niche_c.name = "Cutter_Niche_C"
    niche_c.scale = (0.5, 0.6, 0.45)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    cutters.append(niche_c)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(3.6, -0.4, 1.4))
    right_alcove = bpy.context.active_object
    right_alcove.name = "Cutter_Right_Alcove"
    right_alcove.scale = (1.8, 2.8, 2.8)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    cutters.append(right_alcove)

    for i, (sz, sx, sy) in enumerate([(0.22, 2.95, -0.5), (0.44, 3.20, -0.5), (0.66, 3.45, -0.5)]):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, sy, sz))
        step_cutter = bpy.context.active_object
        step_cutter.name = f"Cutter_Step_{i}"
        step_cutter.scale = (0.7, 1.2, 0.3)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        cutters.append(step_cutter)

    # Apply all booleans to rock mass
    bpy.context.view_layer.objects.active = rock_mass
    for cutter in cutters:
        mod = rock_mass.modifiers.new("Bool", 'BOOLEAN')
        mod.operation = 'DIFFERENCE'
        mod.object = cutter
        mod.solver = 'EXACT'
        bpy.ops.object.modifier_apply(modifier="Bool")
        bpy.data.objects.remove(cutter)

    # Apply Voxel Remesh to unify geometry into a smooth organic filleted cave
    mod_remesh = rock_mass.modifiers.new("Remesh", 'REMESH')
    mod_remesh.mode = 'VOXEL'
    mod_remesh.voxel_size = 0.045
    mod_remesh.adaptivity = 0.0
    bpy.ops.object.modifier_apply(modifier="Remesh")

    # Apply Smooth modifier to create natural filleted transitions and eliminate facets
    mod_smooth = rock_mass.modifiers.new("Smooth", 'SMOOTH')
    mod_smooth.factor = 0.6
    mod_smooth.iterations = 4
    bpy.ops.object.modifier_apply(modifier="Smooth")

    rock_mass.data.polygons.foreach_set("use_smooth", [True] * len(rock_mass.data.polygons))
    rock_mass.data.update()
    
    # -------------------------------------------------------------
    # 3. TIRHAZ MILLSTONE (ROLLING STONE DOOR)
    # -------------------------------------------------------------
    bm_stone = bmesh.new()
    segments = 36
    r_outer = 0.725
    r_inner = 0.14
    half_th = 0.19
    
    front_outer = []
    front_inner = []
    back_outer = []
    back_inner = []
    
    for i in range(segments):
        ang = (i / segments) * 2.0 * math.pi
        ca = math.cos(ang)
        sa = math.sin(ang)
        jit = 0.015 * math.sin(ang * 5.0) + 0.008 * math.cos(ang * 9.0)
        ro = r_outer + jit
        ri = r_inner + 0.012 * (math.cos(ang * 4.0))
        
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
    col.objects.link(millstone)
    
    millstone.location = Vector((-1.32, -0.35, 0.725))
    millstone.rotation_euler = Euler((math.radians(86.0), math.radians(-4.0), math.radians(24.0)), 'XYZ')
    
    mod_bev = millstone.modifiers.new("Bevel", 'BEVEL')
    mod_bev.width = 0.025
    mod_bev.segments = 3
    
    # -------------------------------------------------------------
    # 4. LIGHTING SETUP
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
        col.objects.link(lobj)
        return lobj

    # Light 1: Key Central Chamber (Golden Hearth behind Portal B)
    l1 = add_light("LGT_PortalB_Hearth", 'POINT', Vector((0.20, 4.2, 0.22)),
                   color=(1.0, 0.58, 0.16), energy=850.0, radius=0.15)
                   
    l1_spill = add_light("LGT_PortalB_Spill", 'POINT', Vector((0.15, 2.0, 0.15)),
                         color=(1.0, 0.54, 0.14), energy=160.0, radius=0.25)

    # Light 2: Receding Tunnel Sequence (Portal C array)
    l2_a = add_light("LGT_TunnelC_01", 'POINT', Vector((2.40, 2.8, 0.55)),
                     color=(1.0, 0.62, 0.22), energy=100.0, radius=0.2)
    l2_b = add_light("LGT_TunnelC_02", 'POINT', Vector((2.85, 4.8, 0.75)),
                     color=(1.0, 0.64, 0.24), energy=220.0, radius=0.25)
    l2_c = add_light("LGT_TunnelC_03", 'POINT', Vector((3.60, 7.2, 0.90)),
                     color=(1.0, 0.60, 0.18), energy=450.0, radius=0.3)

    # Light 3: Left Void Accent / Negative Fill (Portal A)
    l3 = add_light("LGT_ChokeA_NegFill", 'POINT', Vector((-2.40, 3.8, 0.40)),
                   color=(1.0, 0.42, 0.10), energy=18.0, radius=0.4)

    # Light 4: Far Right Raking Graze
    l4 = add_light("LGT_RightWall_Rake", 'SPOT', Vector((3.60, 0.4, 1.60)),
                   color=(1.0, 0.72, 0.35), energy=380.0, radius=0.1,
                   spot_size=math.radians(65.0), spot_blend=0.45)
    l4.rotation_euler = Euler((math.radians(45.0), math.radians(20.0), math.radians(-110.0)), 'XYZ')

    # Light 5: Foreground Ambient Bounce
    l5 = add_light("LGT_Foreground_Ambient", 'POINT', Vector((0.0, -2.0, 1.8)),
                   color=(1.0, 0.52, 0.18), energy=60.0, radius=1.2)

    # -------------------------------------------------------------
    # 5. PROCEDURAL MATERIALS
    # -------------------------------------------------------------
    mat_tuff = bpy.data.materials.new("M_Volcanic_Tuff_Ignimbrite")
    nt = mat_tuff.node_tree
    nodes = nt.nodes
    links = nt.links
    nodes.clear()
    
    node_out = nodes.new('ShaderNodeOutputMaterial')
    node_bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    node_bsdf.inputs['Roughness'].default_value = 0.92
    node_bsdf.inputs['Specular IOR Level'].default_value = 0.35
    node_bsdf.inputs['Subsurface Weight'].default_value = 0.06
    node_bsdf.inputs['Subsurface Scale'].default_value = 0.05
    node_bsdf.inputs['Subsurface Radius'].default_value = (0.015, 0.008, 0.003)
    
    node_coord = nodes.new('ShaderNodeTexCoord')
    
    node_noise_macro = nodes.new('ShaderNodeTexNoise')
    node_noise_macro.inputs['Scale'].default_value = 1.2
    node_noise_macro.inputs['Detail'].default_value = 4.0
    node_noise_macro.inputs['Roughness'].default_value = 0.6
    links.new(node_coord.outputs['Object'], node_noise_macro.inputs['Vector'])
    
    node_ramp_base = nodes.new('ShaderNodeValToRGB')
    node_ramp_base.color_ramp.elements[0].position = 0.2
    node_ramp_base.color_ramp.elements[0].color = (0.48, 0.32, 0.18, 1.0)
    node_ramp_base.color_ramp.elements[1].position = 0.8
    node_ramp_base.color_ramp.elements[1].color = (0.76, 0.58, 0.38, 1.0)
    links.new(node_noise_macro.outputs['Fac'], node_ramp_base.inputs['Fac'])
    
    node_voronoi_clasts = nodes.new('ShaderNodeTexVoronoi')
    node_voronoi_clasts.inputs['Scale'].default_value = 45.0
    links.new(node_coord.outputs['Object'], node_voronoi_clasts.inputs['Vector'])
    
    node_ramp_clasts = nodes.new('ShaderNodeValToRGB')
    node_ramp_clasts.color_ramp.elements[0].position = 0.0
    node_ramp_clasts.color_ramp.elements[0].color = (0.12, 0.11, 0.10, 1.0)
    node_ramp_clasts.color_ramp.elements[1].position = 0.08
    node_ramp_clasts.color_ramp.elements[1].color = (0.85, 0.82, 0.78, 1.0)
    node_ramp_clasts.color_ramp.elements.new(0.12)
    node_ramp_clasts.color_ramp.elements[2].color = (1.0, 1.0, 1.0, 1.0)
    links.new(node_voronoi_clasts.outputs['Distance'], node_ramp_clasts.inputs['Fac'])
    
    node_mix_clasts = nodes.new('ShaderNodeMix')
    node_mix_clasts.data_type = 'RGBA'
    node_mix_clasts.blend_type = 'MULTIPLY'
    node_mix_clasts.inputs['Factor'].default_value = 0.65
    links.new(node_ramp_base.outputs['Color'], node_mix_clasts.inputs['A'])
    links.new(node_ramp_clasts.outputs['Color'], node_mix_clasts.inputs['B'])
    
    node_sep_xyz = nodes.new('ShaderNodeSeparateXYZ')
    links.new(node_coord.outputs['Object'], node_sep_xyz.inputs['Vector'])
    
    node_math_lichen = nodes.new('ShaderNodeMath')
    node_math_lichen.operation = 'MULTIPLY'
    node_math_z = nodes.new('ShaderNodeMath')
    node_math_z.operation = 'SUBTRACT'
    node_math_z.inputs[1].default_value = 1.6
    links.new(node_sep_xyz.outputs['Z'], node_math_z.inputs[0])
    
    node_math_x = nodes.new('ShaderNodeMath')
    node_math_x.operation = 'SUBTRACT'
    node_math_x.inputs[0].default_value = -0.6
    links.new(node_sep_xyz.outputs['X'], node_math_x.inputs[1])
    
    links.new(node_math_z.outputs['Value'], node_math_lichen.inputs[0])
    links.new(node_math_x.outputs['Value'], node_math_lichen.inputs[1])
    
    node_lichen_clamp = nodes.new('ShaderNodeClamp')
    node_lichen_clamp.inputs['Min'].default_value = 0.0
    node_lichen_clamp.inputs['Max'].default_value = 1.0
    links.new(node_math_lichen.outputs['Value'], node_lichen_clamp.inputs['Value'])
    
    node_mix_lichen = nodes.new('ShaderNodeMix')
    node_mix_lichen.data_type = 'RGBA'
    node_mix_lichen.blend_type = 'MIX'
    links.new(node_lichen_clamp.outputs['Result'], node_mix_lichen.inputs['Factor'])
    links.new(node_mix_clasts.outputs['Result'], node_mix_lichen.inputs['A'])
    node_mix_lichen.inputs['B'].default_value = (0.32, 0.38, 0.22, 1.0)
    
    links.new(node_mix_lichen.outputs['Result'], node_bsdf.inputs['Base Color'])
    
    node_bump_adze = nodes.new('ShaderNodeBump')
    node_bump_adze.inputs['Strength'].default_value = 0.45
    node_bump_adze.inputs['Distance'].default_value = 0.05
    
    node_noise_adze = nodes.new('ShaderNodeTexNoise')
    node_noise_adze.inputs['Scale'].default_value = 24.0
    node_noise_adze.inputs['Detail'].default_value = 6.0
    node_noise_adze.inputs['Roughness'].default_value = 0.65
    links.new(node_coord.outputs['Object'], node_noise_adze.inputs['Vector'])
    links.new(node_noise_adze.outputs['Fac'], node_bump_adze.inputs['Height'])
    
    node_bump_micro = nodes.new('ShaderNodeBump')
    node_bump_micro.inputs['Strength'].default_value = 0.35
    node_bump_micro.inputs['Distance'].default_value = 0.015
    
    node_noise_micro = nodes.new('ShaderNodeTexNoise')
    node_noise_micro.inputs['Scale'].default_value = 120.0
    node_noise_micro.inputs['Detail'].default_value = 4.0
    links.new(node_coord.outputs['Object'], node_noise_micro.inputs['Vector'])
    links.new(node_noise_micro.outputs['Fac'], node_bump_micro.inputs['Height'])
    links.new(node_bump_micro.outputs['Normal'], node_bump_adze.inputs['Normal'])
    
    links.new(node_bump_adze.outputs['Normal'], node_bsdf.inputs['Normal'])
    links.new(node_bsdf.outputs['BSDF'], node_out.inputs['Surface'])
    
    rock_mass.data.materials.append(mat_tuff)

    # Material 2: Tirhaz Millstone
    mat_stone = bpy.data.materials.new("M_Dense_Andesite_Stone")
    nt_s = mat_stone.node_tree
    nodes_s = nt_s.nodes
    links_s = nt_s.links
    nodes_s.clear()
    
    node_out_s = nodes_s.new('ShaderNodeOutputMaterial')
    node_bsdf_s = nodes_s.new('ShaderNodeBsdfPrincipled')
    node_bsdf_s.inputs['Roughness'].default_value = 0.88
    node_bsdf_s.inputs['Specular IOR Level'].default_value = 0.35
    
    node_coord_s = nodes_s.new('ShaderNodeTexCoord')
    
    node_noise_s = nodes_s.new('ShaderNodeTexNoise')
    node_noise_s.inputs['Scale'].default_value = 18.0
    node_noise_s.inputs['Detail'].default_value = 6.0
    links_s.new(node_coord_s.outputs['Object'], node_noise_s.inputs['Vector'])
    
    node_ramp_s = nodes_s.new('ShaderNodeValToRGB')
    node_ramp_s.color_ramp.elements[0].position = 0.25
    node_ramp_s.color_ramp.elements[0].color = (0.50, 0.44, 0.36, 1.0)
    node_ramp_s.color_ramp.elements[1].position = 0.75
    node_ramp_s.color_ramp.elements[1].color = (0.68, 0.60, 0.50, 1.0)
    links_s.new(node_noise_s.outputs['Fac'], node_ramp_s.inputs['Fac'])
    links_s.new(node_ramp_s.outputs['Color'], node_bsdf_s.inputs['Base Color'])
    
    node_bump_s = nodes_s.new('ShaderNodeBump')
    node_bump_s.inputs['Strength'].default_value = 0.6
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

    render_path = os.path.abspath("test_render.png")
    scene.render.filepath = render_path
    bpy.ops.render.render(write_still=True)
    print(f"Test render saved to {render_path}")

if __name__ == "__main__":
    build_and_render_test()
