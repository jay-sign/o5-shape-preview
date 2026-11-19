"""
The Rooftop Haven of the Sunlit Felines (Il Rifugio dei Tetti)
A Masterpiece Procedural 3D Environment in Blender 5.0.
"""

import bpy
import bmesh
import math
import random
from mathutils import Vector, Matrix, Euler
import shape_tools as st

# Import our dedicated modular generators
import scene_materials
import scene_cat
import scene_props
import scene_roof
import scene_architecture
import scene_environment

def build_scene():
    print("==========================================================")
    print("Building 'The Rooftop Haven of the Sunlit Felines'...")
    print("==========================================================")
    
    # 1. Deterministic Random Seed & Reset
    random.seed(42)
    st.reset()
    
    # 2. Setup Collections
    col_macro        = st.ensure_collection("ENV_MACRO")
    col_arch         = st.ensure_collection("ENV_ARCHITECTURE")
    col_tier4        = st.ensure_collection("ENV_TIER4_HIGHWAYS")
    col_tier3        = st.ensure_collection("ENV_TIER3_HERO")
    col_tier2        = st.ensure_collection("ENV_TIER2_BALCONIES")
    col_veg          = st.ensure_collection("ENV_VEGETATION")
    col_props        = st.ensure_collection("ENV_PROPS")
    col_light        = st.ensure_collection("ENV_LIGHTING")
    col_camera       = st.ensure_collection("ENV_CAMERA")
    
    # 3. Create Procedural Shader Library
    print("Creating procedural materials...")
    mats = scene_materials.build_materials()
    
    # 4. Deep Tier 1: Cobblestone Alleyway Floor & Drainage
    print("Building Tier 1 Cobblestone Alley Floor...")
    scene_architecture.create_cobblestone_alley(
        location=(0.0, 0.0, 0.0),
        length_y=24.0,
        width_x=2.2,
        mats=mats,
        collection=col_arch
    )
    
    # Fishmonger crates in alley corner
    for c_i, (cx, cy, cz, crot) in enumerate([
        (-0.85, -2.5, 0.0, 0.15),
        (-0.82, -2.0, 0.0, -0.22),
        (-0.84, -2.25, 0.32, 0.05),
        (0.85, 3.5, 0.0, 0.35)
    ]):
        bm_cr = bmesh.new()
        bmesh.ops.create_cube(bm_cr, size=1.0)
        for v in bm_cr.verts:
            v.co.x *= 0.55
            v.co.y *= 0.40
            v.co.z = (v.co.z + 0.5) * 0.32
        mesh_cr = bpy.data.meshes.new(f"Fishmonger_Crate_{c_i}_Mesh")
        bm_cr.to_mesh(mesh_cr)
        bm_cr.free()
        obj_cr = bpy.data.objects.new(f"Fishmonger_Crate_{c_i}", mesh_cr)
        obj_cr.location = (cx, cy, cz)
        obj_cr.rotation_euler = (0, 0, crot)
        obj_cr.data.materials.append(mats["wood_chestnut"])
        col_props.objects.link(obj_cr)
        
    # 5. Building A (Left / North Facade - Hero Building)
    print("Building Building A (North Ochre Facade)...")
    # Foundation skirt (-1.5m deep) + main 3-storey facade
    bm_a = bmesh.new()
    bmesh.ops.create_cube(bm_a, size=1.0)
    for v in bm_a.verts:
        v.co.x = -1.1 - (v.co.x + 0.5) * 5.5 # X from -1.1 to -6.6
        v.co.y = (v.co.y * 22.0)             # Y from -11.0 to +11.0
        v.co.z = -1.5 + (v.co.z + 0.5) * 10.5 # Z from -1.5 to +9.0
    mesh_a = bpy.data.meshes.new("Building_A_Facade_Mesh")
    bm_a.to_mesh(mesh_a)
    bm_a.free()
    
    obj_a = bpy.data.objects.new("Building_A_Facade_Ochre", mesh_a)
    obj_a.data.materials.append(mats["stucco_ochre"])
    col_arch.objects.link(obj_a)
    
    # Windows & Shutters on Building A
    win_positions_a = [
        # (x, y, z, w, h)
        (-1.1, -4.5, 4.8, 0.85, 1.25),
        (-1.1, 1.5, 4.8, 0.85, 1.25),
        (-1.1, 5.5, 4.8, 0.85, 1.25),
        (-1.1, -4.5, 1.8, 0.85, 1.35),
        (-1.1, 5.5, 1.8, 0.85, 1.35),
    ]
    for wi, (wx, wy, wz, ww, wh) in enumerate(win_positions_a):
        scene_props.create_attic_window(
            location=(wx, wy, wz),
            rot_z=math.pi/2,
            width=ww,
            height=wh,
            mats=mats,
            collection=col_arch
        )
        
    # Hero Attic Dormer Window on Building A (Tier 3 Hero Zone)
    scene_props.create_attic_window(
        location=(-2.85, -0.65, 8.85),
        rot_z=0.0,
        width=0.95,
        height=1.35,
        mats=mats,
        collection=col_tier3
    )

    # 6. Building B (Right / South-East Facade & Rooftop Terrace)
    print("Building Building B (South Peach/Rose Facade & Terrace)...")
    # Main lower block (Z: -1.5m to 7.6m)
    bm_b = bmesh.new()
    bmesh.ops.create_cube(bm_b, size=1.0)
    for v in bm_b.verts:
        v.co.x = 1.1 + (v.co.x + 0.5) * 5.5  # X from 1.1 to 6.6
        v.co.y = (v.co.y * 22.0)             # Y from -11.0 to +11.0
        v.co.z = -1.5 + (v.co.z + 0.5) * 9.1 # Z from -1.5 to +7.6
    mesh_b = bpy.data.meshes.new("Building_B_Lower_Mesh")
    bm_b.to_mesh(mesh_b)
    bm_b.free()
    
    obj_b = bpy.data.objects.new("Building_B_Facade_Peach", mesh_b)
    obj_b.data.materials.append(mats["stucco_peach"])
    col_arch.objects.link(obj_b)
    
    # Building B Setback Upper Tower (Z: 7.6m to 12.8m, X: 2.8m to 6.6m)
    bm_b_up = bmesh.new()
    bmesh.ops.create_cube(bm_b_up, size=1.0)
    for v in bm_b_up.verts:
        v.co.x = 2.8 + (v.co.x + 0.5) * 3.8  # X from 2.8 to 6.6
        v.co.y = -6.0 + (v.co.y + 0.5) * 16.0 # Y from -6.0 to +10.0
        v.co.z = 7.6 + (v.co.z + 0.5) * 5.2   # Z from 7.6 to 12.8
    mesh_b_up = bpy.data.meshes.new("Building_B_Upper_Mesh")
    bm_b_up.to_mesh(mesh_b_up)
    bm_b_up.free()
    
    obj_b_up = bpy.data.objects.new("Building_B_Tower_Rose", mesh_b_up)
    obj_b_up.data.materials.append(mats["stucco_rose"])
    col_arch.objects.link(obj_b_up)
    
    # Windows on Building B
    win_positions_b = [
        (1.1, -3.5, 4.8, 0.85, 1.25),
        (1.1, 4.5, 4.8, 0.85, 1.25),
        (1.1, -3.5, 1.8, 0.85, 1.35),
        (1.1, 4.5, 1.8, 0.85, 1.35),
        (2.8, 0.5, 9.8, 0.85, 1.25), # Tower window overlooking terrace
    ]
    for wi, (wx, wy, wz, ww, wh) in enumerate(win_positions_b):
        scene_props.create_attic_window(
            location=(wx, wy, wz),
            rot_z=-math.pi/2 if wx < 2.0 else 0.0,
            width=ww,
            height=wh,
            mats=mats,
            collection=col_arch
        )

    # 7. Tier 2: Balconies, Pergolas & Laundry Lines
    print("Building Tier 2 Balconies & Pergolas...")
    # Cantilevered Stone Balcony on Building B (Z = 4.2m)
    scene_architecture.create_stone_balcony(
        location=(1.1, 0.5, 4.2),
        width=2.4,
        depth=0.95,
        rot_z=-math.pi/2,
        mats=mats,
        collection=col_tier2
    )
    
    # Rooftop Pergola on Building B Terrace (X: 1.2 to 2.7, Y: -1.0 to 3.0, Z: 7.6m)
    scene_architecture.create_wooden_pergola(
        location=(1.95, 1.0, 7.6),
        width_x=1.5,
        length_y=3.8,
        height_z=2.4,
        mats=mats,
        collection=col_tier2
    )
    
    # Laundry Lines across alley
    print("Building Sun-bleached Laundry Lines...")
    scene_environment.create_laundry_line(
        p1=(-1.1, 3.2, 6.2),
        p2=(1.1, 3.8, 6.2),
        num_sheets=3,
        mats=mats,
        collection=col_tier2
    )
    scene_environment.create_laundry_line(
        p1=(-1.1, -3.5, 5.5),
        p2=(1.1, -3.0, 5.5),
        num_sheets=3,
        mats=mats,
        collection=col_tier2
    )

    # 8. Tier 3: Hero Coppi Roofs, Ridge & Catwalk Bridge
    print("Building Tier 3 Hero Coppi Roofs & Bridge...")
    # Building A Hero Roof: slopes down from apex (X = -3.5m, Z = 9.2m) to eave (X = -1.1m, Z = 7.85m)
    # Slope angle ~22 deg
    scene_roof.create_coppi_roof(
        origin=(-2.3, 0.0, 8.52),
        width_x=2.4,
        length_y=16.0,
        slope_angle_deg=22.0,
        slope_dir_x=1, # slopes down toward +X (the alley eave)
        mats=mats,
        name_prefix="Building_A_Hero_Roof",
        collection=col_tier3
    )
    
    # Roof Ridge Capping Tiles along apex (X = -3.5m, Z = 9.2m)
    scene_roof.create_ridge_capping(
        start_pt=(-3.5, -8.0, 9.2),
        end_pt=(-3.5, 8.0, 9.2),
        mats=mats,
        name="Apex_Ridge_Capping",
        collection=col_tier4
    )
    
    # Transverse Hero Ridge Crest where the cat sits! (X = -2.8m to -1.2m, Y = 0.0m, Z = 8.35m)
    scene_roof.create_ridge_capping(
        start_pt=(-2.8, 0.0, 8.65),
        end_pt=(-1.2, 0.0, 8.10),
        mats=mats,
        name="Hero_Perch_Transverse_Ridge",
        collection=col_tier3
    )
    
    # Copper Gutters & Verdigris Downpipes along eaves
    scene_roof.create_copper_gutter_and_downpipe(
        start_pt=(-1.05, -7.5, 7.82),
        end_pt=(-1.05, 7.5, 7.82),
        downpipe_ground_z=0.0,
        mats=mats,
        collection=col_arch
    )
    scene_roof.create_copper_gutter_and_downpipe(
        start_pt=(1.05, 7.5, 7.58),
        end_pt=(1.05, -7.5, 7.58),
        downpipe_ground_z=0.0,
        mats=mats,
        collection=col_arch
    )
    
    # Catwalk Chestnut Bridge Plank spanning the 2.2m gap between roofs!
    print("Building Catwalk Bridge Plank...")
    scene_props.create_catwalk_bridge(
        start_pt=(-1.1, 1.1, 7.85),
        end_pt=(1.1, 1.4, 7.82),
        width=0.24,
        thickness=0.048,
        mats=mats,
        collection=col_tier3
    )

    # 9. HERO FELINE & HERO PROPS
    print("Building Hero Feline & Hero Props...")
    # Hero Cat resting in sphinx pose on the warm ridge crest tile!
    cat_obj = scene_cat.create_hero_cat(
        location=(-1.80, 0.0, 8.36),
        rotation=(math.radians(-4), math.radians(12), math.radians(28)), # angled slightly along ridge
        scale=1.0,
        collection=col_props
    )
    
    # Glazed Ceramic Milk Saucer
    scene_props.create_milk_saucer(
        location=(-2.15, -0.48, 8.28),
        mats=mats,
        collection=col_props
    )
    
    # Wet Paw Prints leading from saucer to cat
    scene_props.create_paw_prints(
        start_pt=(-2.10, -0.42, 8.29),
        end_pt=(-1.82, -0.05, 8.35),
        count=4,
        mats=mats,
        collection=col_props
    )
    
    # Fishmonger's Sardine Tin & Fishbone Trophy tucked near chimney/eaves
    scene_props.create_sardine_tin_and_bones(
        location=(-2.65, 0.85, 8.68),
        rot_z=0.45,
        mats=mats,
        collection=col_props
    )
    
    # Claw-sharpening cedar post on pergola
    scene_props.create_claw_post(
        location=(1.25, -0.8, 7.6),
        height=2.2,
        radius=0.065,
        mats=mats,
        collection=col_props
    )

    # 10. Tier 4: Apex Flues, Chimney Stacks & Copper Wind Vane
    print("Building Tier 4 Chimney Highway & Apex Flues...")
    # Main Chimney Stack on Building A apex
    scene_architecture.create_chimney_stack(
        location=(-3.5, 1.2, 9.2),
        size_x=0.95,
        size_y=1.65,
        height_z=2.4,
        num_flues=3,
        mats=mats,
        collection=col_tier4
    )
    # Secondary Chimney Stack on Building A
    scene_architecture.create_chimney_stack(
        location=(-3.5, -4.5, 9.2),
        size_x=0.85,
        size_y=1.2,
        height_z=2.0,
        num_flues=2,
        mats=mats,
        collection=col_tier4
    )
    # Chimney Stack on Building B upper tower
    scene_architecture.create_chimney_stack(
        location=(4.5, 2.5, 12.8),
        size_x=0.9,
        size_y=1.4,
        height_z=1.8,
        num_flues=2,
        mats=mats,
        collection=col_tier4
    )
    
    # Weathered Copper Wind Vane atop Chimney
    scene_architecture.create_copper_wind_vane(
        location=(-3.5, 1.2, 12.3),
        mats=mats,
        collection=col_tier4
    )
    
    # Rooftop Utility Cables spanning across buildings
    scene_architecture.create_utility_cables(
        anchor_points=[
            (-3.5, -7.0, 11.5),
            (-3.5, 1.2, 11.8),
            (2.8, 4.0, 13.5),
            (4.5, 9.0, 14.2)
        ],
        mats=mats,
        collection=col_tier4
    )

    # 11. Vegetation: Bougainvillea Trellis, Potted Herbs, Cypress Trees
    print("Building Vegetation & Bougainvillea...")
    # Cascading Bougainvillea climbing sunny wall and framing roof edge
    scene_environment.create_bougainvillea_system(
        root_pos=(-1.15, -2.5, 0.0),
        wall_pts=[
            Vector((-1.15, -2.2, 2.5)),
            Vector((-1.15, -1.8, 5.0)),
            Vector((-1.15, -1.4, 7.5)),
            Vector((-1.8, -1.2, 8.4)),
            Vector((-2.4, -1.0, 9.2)),
            Vector((-2.8, -0.4, 9.8))
        ],
        mats=mats,
        collection=col_veg
    )
    
    # Potted Herbs (Catmint, Rosemary, Lavender, Geraniums)
    pot_placements = [
        # (x, y, z, r, h, type)
        (1.2, 0.2, 4.2, 0.14, 0.28, "lavender"),
        (1.2, 0.8, 4.2, 0.13, 0.26, "rosemary"),
        (1.2, 1.4, 4.2, 0.12, 0.24, "geranium"),
        (1.3, -0.4, 7.6, 0.18, 0.35, "catmint"),   # Catmint where cats nap!
        (1.3, 2.2, 7.6, 0.16, 0.32, "rosemary"),
        (1.3, 3.2, 7.6, 0.15, 0.30, "lavender"),
        (-2.2, 0.8, 8.52, 0.14, 0.28, "geranium"), # Near dormer window
        (-2.8, -1.2, 8.8, 0.15, 0.30, "catmint")
    ]
    for px, py, pz, pr, ph, ptype in pot_placements:
        scene_environment.create_terracotta_pot_with_herb(
            location=(px, py, pz),
            radius=pr,
            height=ph,
            plant_type=ptype,
            mats=mats,
            collection=col_veg
        )

    # 12. Midground & Background Cascading Town Buildings
    print("Building Midground Cascading Town Buildings...")
    bg_buildings = [
        # (name, x, y, z, wx, wy, wz, mat_name)
        ("BG_Building_C_Olive", -1.5, 15.0, -10.0, 7.0, 8.0, 16.0, "stucco_olive"),
        ("BG_Building_D_Cream", 5.0, 18.0, -15.0, 8.0, 8.0, 18.0, "stucco_cream"),
        ("BG_Building_E_Rose", -8.0, 22.0, -20.0, 9.0, 10.0, 20.0, "stucco_rose"),
        ("BG_Building_F_Ochre", 2.0, 28.0, -28.0, 10.0, 10.0, 22.0, "stucco_ochre")
    ]
    for bname, bx, by, bz, bwx, bwy, bwz, bmat in bg_buildings:
        bm_bg = bmesh.new()
        bmesh.ops.create_cube(bm_bg, size=1.0)
        for v in bm_bg.verts:
            v.co.x = bx + v.co.x * bwx
            v.co.y = by + v.co.y * bwy
            v.co.z = bz + (v.co.z + 0.5) * bwz
        mesh_bg = bpy.data.meshes.new(f"{bname}_Mesh")
        bm_bg.to_mesh(mesh_bg)
        bm_bg.free()
        obj_bg = bpy.data.objects.new(bname, mesh_bg)
        obj_bg.data.materials.append(mats.get(bmat, mats["stucco_ochre"]))
        col_macro.objects.link(obj_bg)
        
        # Add simple coppi roof on background building
        scene_roof.create_coppi_roof(
            origin=(bx, by, bz + bwz),
            width_x=bwx * 0.9,
            length_y=bwy * 0.9,
            slope_angle_deg=18.0,
            slope_dir_x=1,
            mats=mats,
            name_prefix=f"{bname}_Roof",
            collection=col_macro
        )

    # 13. Macro Sea, Limestone Cliffs & Sailboats
    print("Building Macro Mediterranean Sea & Cliffs...")
    scene_environment.create_sea_and_distant_landscape(mats=mats, collection=col_macro)
    
    # Add coastal sea boulders at base using shape_tools rock generator
    print("Generating Sea Cliff Limestone Boulders with shape_tools...")
    try:
        boulder1 = st.make('rock', cut_distance_min=0.95, cut_radius=1.8, seed=3, size=4.5,
                           slice_scale=[0.6, 0.6, 1.2], slice_strength=4.2, voronoi_scale=[0.6, 0.6, 1.0],
                           name="Sea_Cliff_Boulder_1", collection=col_macro)
        boulder1.location = (18.0, 45.0, -38.0)
        st.apply_material(boulder1, mats["limestone"])
        
        boulder2 = st.make('rock', cut_distance_min=0.95, cut_radius=1.8, seed=7, size=3.8,
                           slice_scale=[0.6, 0.6, 1.2], slice_strength=4.2, voronoi_scale=[0.6, 0.6, 1.0],
                           name="Sea_Cliff_Boulder_2", collection=col_macro)
        boulder2.location = (28.0, 65.0, -42.0)
        st.apply_material(boulder2, mats["limestone"])
    except Exception as e:
        print(f"Rock generator note: {e}")

    # Add background Mediterranean Cypress / Olive Trees on cliff terrace
    print("Generating Mediterranean Cypress & Olive Trees...")
    try:
        cypress1 = st.make('tree_albero', preset='Tree_05', height=9.5, name="Terrace_Cypress_1", collection=col_macro)
        cypress1.location = (14.0, 32.0, -18.0)
        
        cypress2 = st.make('tree_albero', preset='Tree_05', height=8.0, name="Terrace_Cypress_2", collection=col_macro)
        cypress2.location = (16.5, 36.0, -22.0)
    except Exception as e:
        print(f"Tree generator note: {e}")

    # 14. Atmospheric Volumetric Marine Haze Box
    print("Creating Atmospheric Marine Haze Box...")
    bm_vol = bmesh.new()
    bmesh.ops.create_cube(bm_vol, size=1.0)
    for v in bm_vol.verts:
        v.co.x = v.co.x * 60.0
        v.co.y = 15.0 + v.co.y * 70.0
        v.co.z = -5.0 + (v.co.z + 0.5) * 30.0
    mesh_vol = bpy.data.meshes.new("Marine_Haze_Box_Mesh")
    bm_vol.to_mesh(mesh_vol)
    bm_vol.free()
    
    obj_vol = bpy.data.objects.new("Marine_Haze_Volume", mesh_vol)
    mat_vol = bpy.data.materials.new(name="Mat_Marine_Haze")
    mat_vol.use_nodes = True
    v_nodes = mat_vol.node_tree.nodes
    v_links = mat_vol.node_tree.links
    v_nodes.clear()
    v_out = v_nodes.new("ShaderNodeOutputMaterial")
    v_vol = v_nodes.new("ShaderNodeVolumePrincipled")
    v_vol.inputs["Density"].default_value = 0.006 # low density coastal haze
    v_vol.inputs["Color"].default_value = (0.95, 0.88, 0.78, 1.0) # Warm golden scatter
    v_vol.inputs["Anisotropy"].default_value = 0.45 # Forward scattering for sun rays
    v_links.new(v_vol.outputs["Volume"], v_out.inputs["Volume"])
    obj_vol.data.materials.append(mat_vol)
    col_macro.objects.link(obj_vol)

    # 15. Lighting Setup (Golden Hour Profile: 14.2 deg elevation, 242 deg azimuth)
    print("Setting up Golden Hour Lighting...")
    st.light("golden_hour")
    
    # Custom Directional Sun matching exact design specifications: 14.2 deg elevation, 242 deg SW azimuth
    sun_data = bpy.data.lights.new(name="Sun_GoldenHour_Direct", type='SUN')
    sun_data.energy = 4.8
    sun_data.color = (1.0, 0.78, 0.52) # Warm 3200K amber gold
    sun_data.angle = math.radians(1.2)
    
    sun_obj = bpy.data.objects.new("Sun_GoldenHour_Direct", sun_data)
    # 14.2 deg elevation above horizon, 242 deg azimuth (South-West)
    sun_obj.rotation_euler = (math.radians(90 - 14.2), math.radians(0), math.radians(242 - 180))
    col_light.objects.link(sun_obj)
    
    # Warm Terracotta Secondary Bounce Fill Light (3500K glow illuminating eaves/underbelly)
    bounce_data = bpy.data.lights.new(name="Terracotta_Bounce_Fill", type='POINT')
    bounce_data.energy = 120.0
    bounce_data.color = (1.0, 0.65, 0.38) # 3500K warm terracotta glow
    bounce_data.shadow_soft_size = 1.2
    bounce_obj = bpy.data.objects.new("Terracotta_Bounce_Fill", bounce_data)
    bounce_obj.location = (-1.8, 0.2, 7.9) # just below hero ridge
    col_light.objects.link(bounce_obj)
    
    # Cool Deep Cobalt Sky Fill from opposite side
    sky_fill_data = bpy.data.lights.new(name="Cobalt_Sky_Fill", type='SUN')
    sky_fill_data.energy = 0.85
    sky_fill_data.color = (0.45, 0.62, 0.95) # Deep Mediterranean cobalt-cyan fill
    sky_fill_obj = bpy.data.objects.new("Cobalt_Sky_Fill", sky_fill_data)
    sky_fill_obj.rotation_euler = (math.radians(45), math.radians(0), math.radians(62))
    col_light.objects.link(sky_fill_obj)

    # 16. Hero Camera Setup (Feline Eye-Level at 0.35m)
    print("Setting up Hero Feline Camera...")
    cam_data = bpy.data.cameras.new(name="Hero_Feline_Camera")
    cam_data.lens = 35.0 # 35mm wide-normal cinematic framing
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = 1.95 # Focused right on hero cat's muzzle & eyes
    cam_data.dof.aperture_fstop = 4.0
    
    cam_obj = bpy.data.objects.new("Hero_Feline_Camera", cam_data)
    # Camera at 0.35m height above ridge tile surface (Z = 8.35 + 0.35 = 8.70m)
    # Positioned at X = -1.35, Y = -1.85, looking along ridge towards cat and sea horizon
    cam_obj.location = (-1.35, -1.85, 8.65)
    # Pitch: +3 deg slight upward tilt, yaw: ~168 deg (looking +Y, slight -X towards cat)
    cam_obj.rotation_euler = (math.radians(87.0), math.radians(0.0), math.radians(-12.0))
    col_camera.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj
    
    # Render settings
    bpy.context.scene.render.engine = 'BLENDER_EEVEE'
    bpy.context.scene.render.resolution_x = 1920
    bpy.context.scene.render.resolution_y = 1080
    bpy.context.scene.render.resolution_percentage = 100
    
    # Export final scene.blend
    print("Exporting final scene.blend...")
    st.export_blend("scene.blend")
    print("==========================================================")
    print("SUCCESS: 'The Rooftop Haven of the Sunlit Felines' built!")
    print("==========================================================")

if __name__ == "__main__":
    build_scene()
