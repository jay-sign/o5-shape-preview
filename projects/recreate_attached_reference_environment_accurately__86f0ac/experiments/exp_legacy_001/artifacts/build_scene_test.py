import bpy
import bmesh
import math
from mathutils import Vector, Euler, Matrix
import os

def build_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 32
    scene.cycles.preview_samples = 16
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 853
    scene.render.resolution_percentage = 100
    
    # AgX color management
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - High Contrast'
    scene.view_settings.exposure = 0.3
    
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
    # 1. CAMERA SETUP
    # -------------------------------------------------------------
    cam_data = bpy.data.cameras.new("CAM_Main_Viewpoint")
    cam_data.lens = 28.0
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    cam_data.dof.use_dof = False
    
    cam_obj = bpy.data.objects.new("CAM_Main_Viewpoint", cam_data)
    # Position camera in front of the portals
    cam_obj.location = Vector((0.0, -2.6, 1.15))
    cam_obj.rotation_euler = Euler((math.radians(87.0), math.radians(0.0), math.radians(2.0)), 'XYZ')
    bpy.context.scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj
    
    # -------------------------------------------------------------
    # 2. SOLID ROCK MASS & SUBTRACTIVE CUTTERS
    # -------------------------------------------------------------
    # Create solid bounding rock
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 2.5, 1.5))
    rock_mass = bpy.context.active_object
    rock_mass.name = "GEO_Subterranean_Shell"
    rock_mass.scale = (16.0, 18.0, 7.0)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    # Move to geo collection
    bpy.context.scene.collection.objects.unlink(rock_mass)
    col_geo.objects.link(rock_mass)
    
    # Helper to build an arched tunnel bmesh
    def make_arch_cutter(name, width, height, y_start, y_end, center_x_start, center_x_end,
                         floor_z=-0.3, wall_ratio=0.55, segments=18, steps=12, top_extra_w=0.0):
        bm = bmesh.new()
        hw = width / 2.0
        h_wall = height * wall_ratio
        h_arch = height - h_wall
        
        # 2D profile
        profile = [Vector((-hw, 0, floor_z)), Vector((-hw, 0, h_wall))]
        for i in range(segments + 1):
            ang = math.pi - (i / segments) * math.pi
            px = (hw + top_extra_w) * math.cos(ang)
            pz = h_wall + h_arch * math.sin(ang)
            profile.append(Vector((px, 0, pz)))
        profile.append(Vector((hw, 0, h_wall)))
        profile.append(Vector((hw, 0, floor_z)))
        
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
                bm.faces.new((r1[i], r1[i+1], r2[i+1], r2[i]))
            bm.faces.new((r1[-1], r1[0], r2[0], r2[-1]))
            
        bm.faces.new(ring_verts[0])
        bm.faces.new(list(reversed(ring_verts[-1])))
        
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        col_geo.objects.link(obj)
        return obj

    cutters = []
    
    # 1. Main Hall Cutter (where camera is standing)
    # Spans from Y: -4.5 to 1.1, X: -4.2 to 3.8, Height: 3.2m
    hall = make_arch_cutter(
        name="Cutter_Main_Hall",
        width=8.2, height=3.3,
        y_start=-5.0, y_end=1.1,
        center_x_start=-0.1, center_x_end=-0.1,
        floor_z=-0.3, wall_ratio=0.55, segments=24, steps=14, top_extra_w=0.3
    )
    cutters.append(hall)
    
    # 2. Left Portal (Portal A) - Tunnel leading to dark corridor
    # Center X: -2.15, Width: 1.15, Height: 2.15, Y: 0.8 to 7.0, curving to X: -2.6
    portal_a = make_arch_cutter(
        name="Cutter_Portal_A",
        width=1.18, height=2.18,
        y_start=0.8, y_end=7.0,
        center_x_start=-2.15, center_x_end=-2.65,
        floor_z=-0.3, wall_ratio=0.52, segments=18, steps=12
    )
    cutters.append(portal_a)
    
    # Portal A inner chamber / back room (wide cavity in back)
    portal_a_back = make_arch_cutter(
        name="Cutter_Portal_A_Back",
        width=1.8, height=2.4,
        y_start=3.5, y_end=8.0,
        center_x_start=-2.6, center_x_end=-2.8,
        floor_z=-0.3, wall_ratio=0.5, segments=16, steps=8
    )
    cutters.append(portal_a_back)

    # 3. Center Portal (Portal B) - Golden Chamber
    # Front entrance: Center X: 0.15, Width: 1.35, Height: 2.32, Y: 0.8 to 3.2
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
    # Niche in Portal C right wall
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(3.0, 2.2, 1.0))
    niche_c = bpy.context.active_object
    niche_c.name = "Cutter_Niche_C"
    niche_c.scale = (0.5, 0.6, 0.45)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    cutters.append(niche_c)

    # Right foreground wall cutout / alcove (where grazing light hits and steps exist)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(3.6, -0.4, 1.4))
    right_alcove = bpy.context.active_object
    right_alcove.name = "Cutter_Right_Alcove"
    right_alcove.scale = (1.8, 2.8, 2.8)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    cutters.append(right_alcove)

    # Steps cut into right wall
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

    print("Booleans applied. Starting Voxel Remesh...")

    # Apply Voxel Remesh to unify geometry into a smooth organic filleted cave
    mod_remesh = rock_mass.modifiers.new("Remesh", 'REMESH')
    mod_remesh.mode = 'VOXEL'
    mod_remesh.voxel_size = 0.045  # Clean high resolution
    mod_remesh.adaptivity = 0.0
    bpy.ops.object.modifier_apply(modifier="Remesh")

    # Apply Smooth modifier to create natural filleted transitions and eliminate facets
    mod_smooth = rock_mass.modifiers.new("Smooth", 'SMOOTH')
    mod_smooth.factor = 0.6
    mod_smooth.iterations = 4
    bpy.ops.object.modifier_apply(modifier="Smooth")

    # Set smooth shading
    rock_mass.data.polygons.foreach_set("use_smooth", [True] * len(rock_mass.data.polygons))
    rock_mass.data.update()

    print(f"Rock mass remeshed: {len(rock_mass.data.vertices)} vertices, {len(rock_mass.data.polygons)} polygons")
    
    # -------------------------------------------------------------
    # 3. TIRHAZ MILLSTONE (ROLLING STONE DOOR)
    # -------------------------------------------------------------
    # Create the circular carved stone door
    # D = 1.45m (radius 0.725m), Thickness = 0.38m, Center hole d = 0.28m (radius 0.14m)
    bm_stone = bmesh.new()
    segments = 36
    r_outer = 0.725
    r_inner = 0.14
    half_th = 0.19
    
    # Build a cylinder with hole
    # Front ring (outer and inner), Back ring (outer and inner)
    front_outer = []
    front_inner = []
    back_outer = []
    back_inner = []
    
    for i in range(segments):
        ang = (i / segments) * 2.0 * math.pi
        ca = math.cos(ang)
        sa = math.sin(ang)
        # Add slight organic jitter
        jit = 0.015 * math.sin(ang * 5.0) + 0.008 * math.cos(ang * 9.0)
        ro = r_outer + jit
        
        # Inner hole is slightly square-rounded
        ri = r_inner + 0.012 * (math.cos(ang * 4.0))
        
        front_outer.append(bm_stone.verts.new((ro * ca, ro * sa, half_th)))
        front_inner.append(bm_stone.verts.new((ri * ca, ri * sa, half_th)))
        back_outer.append(bm_stone.verts.new((ro * ca, ro * sa, -half_th)))
        back_inner.append(bm_stone.verts.new((ri * ca, ri * sa, -half_th)))
        
    for i in range(segments):
        i_next = (i + 1) % segments
        # Front annular face
        bm_stone.faces.new((front_outer[i], front_outer[i_next], front_inner[i_next], front_inner[i]))
        # Back annular face
        bm_stone.faces.new((back_inner[i], back_inner[i_next], back_outer[i_next], back_outer[i]))
        # Outer rim
        bm_stone.faces.new((front_outer[i], back_outer[i], back_outer[i_next], front_outer[i_next]))
        # Inner hole rim
        bm_stone.faces.new((front_inner[i], front_inner[i_next], back_inner[i_next], back_inner[i]))
        
    mesh_stone = bpy.data.meshes.new("GEO_Tirhaz_Millstone")
    bm_stone.to_mesh(mesh_stone)
    bm_stone.free()
    
    millstone = bpy.data.objects.new("GEO_Tirhaz_Millstone", mesh_stone)
    col_props.objects.link(millstone)
    
    # Position millstone in lower-left foreground
    # Resting on floor at Z ~ 0.72 (bottom at Z ~ 0.0)
    millstone.location = Vector((-1.32, -0.35, 0.725))
    millstone.rotation_euler = Euler((math.radians(86.0), math.radians(-4.0), math.radians(24.0)), 'XYZ')
    
    # Bevel and smooth
    mod_bev = millstone.modifiers.new("Bevel", 'BEVEL')
    mod_bev.width = 0.025
    mod_bev.segments = 3
    
    # -------------------------------------------------------------
    # 4. PHOTOMETRIC LIGHTING SETUP
    # -------------------------------------------------------------
    def add_light(name, ltype, pos, color, energy, radius=0.1, spot_size=math.radians(45.0), spot_blend=0.35):
        ldata = bpy.data.lights.new(name, ltype)
        ldata.color = color
        ldata.energy = energy
        if ltype == 'POINT' or ltype == 'SPOT':
            ldata.shadow_soft_size = radius
        if ltype == 'SPOT':
            ldata.spot_size = spot_size
            ldata.spot_blend = spot_blend
        lobj = bpy.data.objects.new(name, ldata)
        lobj.location = pos
        col_lights.objects.link(lobj)
        return lobj

    # Light 1: Key Central Chamber (Golden Hearth / Uplight behind Portal B)
    # 2100K: Rich warm golden amber (R: 1.0, G: 0.58, B: 0.16)
    l1 = add_light("LGT_PortalB_Hearth", 'POINT', Vector((0.20, 4.2, 0.22)),
                   color=(1.0, 0.58, 0.16), energy=650.0, radius=0.15)
                   
    # Additional glow at floor of Portal B threshold
    l1_spill = add_light("LGT_PortalB_Spill", 'POINT', Vector((0.15, 2.2, 0.15)),
                         color=(1.0, 0.54, 0.14), energy=120.0, radius=0.25)

    # Light 2: Receding Tunnel Sequence (Portal C array)
    # 2300K - 2500K
    l2_a = add_light("LGT_TunnelC_01", 'POINT', Vector((2.40, 2.8, 0.55)),
                     color=(1.0, 0.62, 0.22), energy=80.0, radius=0.2)
    l2_b = add_light("LGT_TunnelC_02", 'POINT', Vector((2.85, 4.8, 0.75)),
                     color=(1.0, 0.64, 0.24), energy=180.0, radius=0.25)
    l2_c = add_light("LGT_TunnelC_03", 'POINT', Vector((3.60, 7.2, 0.90)),
                     color=(1.0, 0.60, 0.18), energy=350.0, radius=0.3)

    # Light 3: Left Void Accent / Negative Fill (Portal A)
    # Deep warm umber, very dim (1850K)
    l3 = add_light("LGT_ChokeA_NegFill", 'POINT', Vector((-2.40, 3.8, 0.40)),
                   color=(1.0, 0.42, 0.10), energy=15.0, radius=0.4)

    # Light 4: Far Right Raking Graze (Warm 2900K grazing light on stepped wall)
    l4 = add_light("LGT_RightWall_Rake", 'SPOT', Vector((3.60, 0.4, 1.60)),
                   color=(1.0, 0.72, 0.35), energy=320.0, radius=0.1,
                   spot_size=math.radians(65.0), spot_blend=0.45)
    l4.rotation_euler = Euler((math.radians(45.0), math.radians(20.0), math.radians(-110.0)), 'XYZ')

    # Light 5: Foreground Ambient Bounce (Warm diffuse fill behind camera)
    l5 = add_light("LGT_Foreground_Ambient", 'POINT', Vector((0.0, -2.0, 1.8)),
                   color=(1.0, 0.52, 0.18), energy=45.0, radius=1.2)

    # -------------------------------------------------------------
    # 5. PROCEDURAL MATERIALS (Ignimbrite / Tuff Rock & Millstone)
    # -------------------------------------------------------------
    # Material 1: Living Volcanic Ignimbrite (Tuff Rock)
    mat_tuff = bpy.data.materials.new("M_Volcanic_Tuff_Ignimbrite")
    mat_tuff.use_nodes = True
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
    
    # Texture coordinate & mapping
    node_coord = nodes.new('ShaderNodeTexCoord')
    
    # Noise texture for macro color variation (Ochre buff to warm umber)
    node_noise_macro = nodes.new('ShaderNodeTexNoise')
    node_noise_macro.inputs['Scale'].default_value = 1.2
    node_noise_macro.inputs['Detail'].default_value = 4.0
    node_noise_macro.inputs['Roughness'].default_value = 0.6
    links.new(node_coord.outputs['Object'], node_noise_macro.inputs['Vector'])
    
    node_ramp_base = nodes.new('ShaderNodeValToRGB')
    node_ramp_base.color_ramp.elements[0].position = 0.2
    node_ramp_base.color_ramp.elements[0].color = (0.48, 0.32, 0.18, 1.0) # Deep umber
    node_ramp_base.color_ramp.elements[1].position = 0.8
    node_ramp_base.color_ramp.elements[1].color = (0.76, 0.58, 0.38, 1.0) # Warm ochre buff
    links.new(node_noise_macro.outputs['Fac'], node_ramp_base.inputs['Fac'])
    
    # Voronoi for basalt clasts and lapilli inclusions
    node_voronoi_clasts = nodes.new('ShaderNodeTexVoronoi')
    node_voronoi_clasts.inputs['Scale'].default_value = 45.0
    links.new(node_coord.outputs['Object'], node_voronoi_clasts.inputs['Vector'])
    
    node_ramp_clasts = nodes.new('ShaderNodeValToRGB')
    node_ramp_clasts.color_ramp.elements[0].position = 0.0
    node_ramp_clasts.color_ramp.elements[0].color = (0.12, 0.11, 0.10, 1.0) # Basalt dark speck
    node_ramp_clasts.color_ramp.elements[1].position = 0.08
    node_ramp_clasts.color_ramp.elements[1].color = (0.85, 0.82, 0.78, 1.0) # Pumice light speck
    node_ramp_clasts.color_ramp.elements.new(0.12)
    node_ramp_clasts.color_ramp.elements[2].color = (1.0, 1.0, 1.0, 1.0) # Neutral
    links.new(node_voronoi_clasts.outputs['Distance'], node_ramp_clasts.inputs['Fac'])
    
    # Mix base color with clasts
    node_mix_clasts = nodes.new('ShaderNodeMix')
    node_mix_clasts.data_type = 'RGBA'
    node_mix_clasts.blend_type = 'MULTIPLY'
    node_mix_clasts.inputs['Factor'].default_value = 0.65
    links.new(node_ramp_base.outputs['Color'], node_mix_clasts.inputs['A'])
    links.new(node_ramp_clasts.outputs['Color'], node_mix_clasts.inputs['B'])
    
    # Lichen / Moss bio-film on upper left ceiling
    # Mask based on object position (Z > 1.8, X < -0.8) + noise
    node_sep_xyz = nodes.new('ShaderNodeSeparateXYZ')
    links.new(node_coord.outputs['Object'], node_sep_xyz.inputs['Vector'])
    
    # Green moss color mix
    node_lichen_noise = nodes.new('ShaderNodeTexNoise')
    node_lichen_noise.inputs['Scale'].default_value = 3.5
    node_lichen_noise.inputs['Detail'].default_value = 3.0
    links.new(node_coord.outputs['Object'], node_lichen_noise.inputs['Vector'])
    
    node_math_lichen = nodes.new('ShaderNodeMath')
    node_math_lichen.operation = 'MULTIPLY'
    # Mask: (Z - 1.5) * (-X - 0.5)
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
    # Olive lichen color
    node_mix_lichen.inputs['B'].default_value = (0.32, 0.38, 0.22, 1.0)
    
    links.new(node_mix_lichen.outputs['Result'], node_bsdf.inputs['Base Color'])
    
    # Bump / Normal generation: Multi-frequency noise (adze pick marks + fine porosity)
    node_bump_adze = nodes.new('ShaderNodeBump')
    node_bump_adze.inputs['Strength'].default_value = 0.45
    node_bump_adze.inputs['Distance'].default_value = 0.05
    
    node_noise_adze = nodes.new('ShaderNodeTexNoise')
    node_noise_adze.inputs['Scale'].default_value = 24.0
    node_noise_adze.inputs['Detail'].default_value = 6.0
    node_noise_adze.inputs['Roughness'].default_value = 0.65
    links.new(node_coord.outputs['Object'], node_noise_adze.inputs['Vector'])
    links.new(node_noise_adze.outputs['Fac'], node_bump_adze.inputs['Height'])
    
    # Micro porosity bump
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

    # Material 2: Tirhaz Millstone (Dense Andesite Stone)
    mat_stone = bpy.data.materials.new("M_Dense_Andesite_Stone")
    mat_stone.use_nodes = True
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
    node_ramp_s.color_ramp.elements[0].color = (0.50, 0.44, 0.36, 1.0) # Cooler grey-brown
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

    # -------------------------------------------------------------
    # 6. VOLUMETRIC ATMOSPHERE BOX
    # -------------------------------------------------------------
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 2.0, 1.5))
    fog_box = bpy.context.active_object
    fog_box.name = "GEO_Atmospheric_Container"
    fog_box.scale = (16.0, 18.0, 7.0)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    col_geo.objects.link(fog_box)
    
    mat_fog = bpy.data.materials.new("M_Subterranean_Atmosphere_Volume")
    mat_fog.use_nodes = True
    nt_f = mat_fog.node_tree
    nodes_f = nt_f.nodes
    links_f = nt_f.links
    nodes_f.clear()
    
    node_out_f = nodes_f.new('ShaderNodeOutputMaterial')
    node_vol = nodes_f.new('ShaderNodeVolumePrincipled')
    node_vol.inputs['Color'].default_value = (0.77, 0.62, 0.45, 1.0) # Warm golden buff
    node_vol.inputs['Density'].default_value = 0.012
    node_vol.inputs['Anisotropy'].default_value = 0.65
    
    links_f.new(node_vol.outputs['Volume'], node_out_f.inputs['Volume'])
    fog_box.data.materials.append(mat_fog)

    # World background: pure black (subterranean dark void outside)
    world = bpy.data.worlds.new("World_Subterranean")
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.0, 0.0, 0.0, 1.0)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.0
    scene.world = world

    print("Scene build complete. Saving scene.blend and rendering test image...")
    bpy.ops.wm.save_as_mainfile(filepath="scene.blend")
    
    scene.render.filepath = os.path.abspath("preview_test.png")
    bpy.ops.render.render(write_still=True)
    print("Preview render saved to preview_test.png")

if __name__ == "__main__":
    build_scene()
