"""
The Fluvial Ecotone: Equatorial Rainforest Meets Backlit Savanna
Master procedural environment builder for Blender 5.0.
"""

import bpy
import bmesh
import math
from mathutils import Vector, Matrix, Euler, Quaternion
import random

import shape_tools as st
import materials_lib
import terrain_builder as tb
import vegetation_builder as vb
import props_builder as pb
import sky_builder as sb

def build_scene():
    print("=========================================================")
    print("Building Photorealistic Fluvial Ecotone 3D Environment...")
    print("=========================================================")
    
    # 1. Reset and initialize scene
    st.reset()
    scene = bpy.context.scene
    
    # Render settings
    scene.render.engine = 'CYCLES'
    if hasattr(scene.cycles, 'samples'):
        scene.cycles.samples = 128
        scene.cycles.preview_samples = 32
        scene.cycles.use_denoising = True
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.exposure = 0.35
    
    # 2. Setup Collections
    col_terrain = st.ensure_collection("ENV_TERRAIN")
    col_water = st.ensure_collection("ENV_WATER")
    col_canopy = st.ensure_collection("ENV_JUNGLE_CANOPY")
    col_understory = st.ensure_collection("ENV_JUNGLE_UNDERSTORY")
    col_grass = st.ensure_collection("ENV_SAVANNA_GRASS")
    col_savanna_trees = st.ensure_collection("ENV_SAVANNA_TREES")
    col_hero = st.ensure_collection("ENV_HERO_PROPS")
    col_rocks = st.ensure_collection("ENV_ROCKS")
    col_atmos = st.ensure_collection("ENV_ATMOSPHERE")
    col_sky = st.ensure_collection("ENV_SKY_DOME")
    col_camera = st.ensure_collection("ENV_CAMERAS")
    col_lights = st.ensure_collection("ENV_LIGHTING")
    
    # 3. Build Sky Dome (320m radius hemisphere)
    print("1. Creating Atmospheric Sky Dome & Sunrise Horizon...")
    sb.build_sky_dome(col_sky, radius=320.0)
    
    # 4. Build Geomorphological Terrain and River Water (220m x 220m)
    print("2. Generating 220m x 220m Geomorphological Terrain...")
    terrain_obj = tb.build_terrain_mesh(col_terrain, size=220.0, res=260)
    water_obj = tb.build_river_water_mesh(col_water, size=220.0, res=90)
    
    # 5. Build Hero Foreground Staging (Quadrant 3, Lower-Left Anchor)
    print("3. Staging Hero Foreground Nurse Log & Alocasia Broadleaves...")
    nurse_log = vb.build_hero_nurse_log(
        col_hero,
        p_start=Vector((-5.5, -12.2, tb.get_terrain_z(-5.5, -12.2) + 0.38)),
        p_end=Vector((-1.8, -7.5, 0.05)),
        radius=0.38
    )
    
    # Hero Alocasia Clumps in lower-left foreground
    alocasia_main = vb.build_alocasia_clump(
        col_hero,
        location=Vector((-4.3, -10.0, tb.get_terrain_z(-4.3, -10.0))),
        scale=1.25,
        count=6
    )
    alocasia_side1 = vb.build_alocasia_clump(
        col_hero,
        location=Vector((-5.4, -7.5, tb.get_terrain_z(-5.4, -7.5))),
        scale=1.05,
        count=5
    )
    alocasia_side2 = vb.build_alocasia_clump(
        col_hero,
        location=Vector((-6.2, -13.0, tb.get_terrain_z(-6.2, -13.0))),
        scale=1.30,
        count=5
    )
    
    # Story: Lowland Tapir 3-toed footprints in plastic mud
    tapir_pts = [
        Vector((-3.8, -10.8, tb.get_terrain_z(-3.8, -10.8))),
        Vector((-3.5, -10.2, tb.get_terrain_z(-3.5, -10.2))),
        Vector((-3.2, -9.6, tb.get_terrain_z(-3.2, -9.6))),
        Vector((-2.8, -9.0, tb.get_terrain_z(-2.8, -9.0)))
    ]
    pb.build_tapir_tracks(col_hero, tapir_pts)
    
    # Story: Electric-blue jewel damselflies hovering over quiet eddy pool
    damselfly_locs = [
        Vector((-2.0, -8.6, 0.35)),
        Vector((-1.7, -8.1, 0.40)),
        Vector((1.2, -4.0, 0.30))
    ]
    pb.build_damselflies(col_hero, damselfly_locs)
    
    # 6. Midground Drift Snag & Trapped River Foam
    print("4. Placing Midground Drift Snag & Hyacinths...")
    pb.build_drift_snag(col_hero, location=Vector((4.5, 3.2, -0.15)))
    
    # 7. Rainforest Biome (Left Bank Plateau & Cut-Bank)
    print("5. Cultivating Dense Multi-Tiered Tropical Rainforest Canopy...")
    ceiba_pos = Vector((-18.0, -4.0, tb.get_terrain_z(-18.0, -4.0)))
    vb.build_ceiba_tree(col_canopy, location=ceiba_pos, height=38.0)
    
    ficus_pos = Vector((-11.0, -2.0, tb.get_terrain_z(-11.0, -2.0)))
    vb.build_ficus_tree(col_canopy, location=ficus_pos, height=28.0)
    
    # Secondary Ceiba Giants along the plateau
    vb.build_ceiba_tree(col_canopy, location=Vector((-35.0, 20.0, tb.get_terrain_z(-35.0, 20.0))), height=34.0)
    vb.build_ceiba_tree(col_canopy, location=Vector((-28.0, -35.0, tb.get_terrain_z(-28.0, -35.0))), height=32.0)
    vb.build_ceiba_tree(col_canopy, location=Vector((-45.0, -10.0, tb.get_terrain_z(-45.0, -10.0))), height=36.0)
    
    # Extensive Rainforest Climax Trees covering the entire left plateau
    print("   Populating Rainforest Plateau Trees...")
    rainforest_tree_coords = []
    random.seed(303)
    for tx in range(-90, -12, 10):
        for ty in range(-85, 85, 10):
            jx = tx + random.uniform(-3.5, 3.5)
            jy = ty + random.uniform(-3.5, 3.5)
            
            cx = tb.river_cx(jy)
            w = tb.river_w(jy)
            xl = cx - w * 0.5
            
            if jx < xl - 2.0:
                th = random.uniform(24.0, 32.0)
                rainforest_tree_coords.append((jx, jy, th))
                
    try:
        albero_proto = st.make("tree_albero", preset="Tree_01", height=24.0, collection=col_canopy)
        albero_proto.hide_render = True
        albero_proto.hide_viewport = True
        
        for idx, (tx, ty, th) in enumerate(rainforest_tree_coords):
            tz = tb.get_terrain_z(tx, ty)
            st.instance(
                albero_proto,
                location=(tx, ty, tz),
                name=f"Canopy_Albero_Tree_{idx+1}",
                scale=th / 24.0,
                rotation=(0, 0, (idx * 1.35) % (2.0 * math.pi)),
                collection=col_canopy
            )
    except Exception as e:
        print("   Albero generation note:", e)
        for idx, (tx, ty, th) in enumerate(rainforest_tree_coords[:12]):
            tz = tb.get_terrain_z(tx, ty)
            vb.build_ceiba_tree(col_canopy, location=Vector((tx, ty, tz)), height=th)
            
    # Sub-canopy Tree Ferns (Cyathea dealbata)
    print("   Planting Sub-Canopy Tree Ferns...")
    for tf_x in range(-55, -8, 7):
        for tf_y in range(-50, 50, 8):
            jx = tf_x + random.uniform(-2.0, 2.0)
            jy = tf_y + random.uniform(-2.0, 2.0)
            cx = tb.river_cx(jy)
            w = tb.river_w(jy)
            xl = cx - w * 0.5
            if jx < xl - 0.5:
                tz = tb.get_terrain_z(jx, jy)
                vb.build_tree_fern(col_understory, location=Vector((jx, jy, tz)), height=random.uniform(6.5, 8.5))
                
    # Peach Palms (Bactris gasipaes)
    print("   Planting Peach Palms...")
    for px in range(-50, -10, 10):
        for py in range(-45, 45, 12):
            jx = px + random.uniform(-2.5, 2.5)
            jy = py + random.uniform(-2.5, 2.5)
            cx = tb.river_cx(jy)
            w = tb.river_w(jy)
            xl = cx - w * 0.5
            if jx < xl - 1.0:
                tz = tb.get_terrain_z(jx, jy)
                pb.build_peach_palm(col_understory, location=Vector((jx, jy, tz)), height=random.uniform(10.0, 13.0))
                
    # Heliconia rostrata Flower Clusters along the understory and river margin
    print("   Planting Heliconia Flower Clusters...")
    for hx in range(-35, -5, 6):
        for hy in range(-35, 35, 7):
            jx = hx + random.uniform(-1.5, 1.5)
            jy = hy + random.uniform(-1.5, 1.5)
            cx = tb.river_cx(jy)
            w = tb.river_w(jy)
            xl = cx - w * 0.5
            if jx < xl + 0.5:
                tz = tb.get_terrain_z(jx, jy)
                pb.build_heliconia_clump(col_understory, location=Vector((jx, jy, tz)), scale=random.uniform(0.9, 1.25))
                
    # 8. Savanna Tallgrass Meadow Biome (Right Bank)
    print("6. Populating Vast Backlit Savanna Tallgrass Meadow (450+ Tussocks)...")
    random.seed(505)
    
    # Dense field covering the entire right bank (x > xr)
    for gx in range(0, 95, 3):
        for gy in range(-90, 90, 3):
            jx = gx + random.uniform(-1.1, 1.1)
            jy = gy + random.uniform(-1.1, 1.1)
            
            cx = tb.river_cx(jy)
            w = tb.river_w(jy)
            xr = cx + w * 0.5
            
            if jx > xr + 0.4:
                jz = tb.get_terrain_z(jx, jy)
                variety = 'elephant' if random.random() < 0.68 else 'oat'
                scale_g = random.uniform(0.85, 1.30)
                
                # Densify and heighten in camera field of view
                if jy < 15.0 and jx < 35.0:
                    scale_g *= 1.18
                    
                vb.build_tallgrass_tussock(col_grass, location=Vector((jx, jy, jz)), scale=scale_g, variety=variety)
                
    # Riparian Reeds along Point Bar Waterline
    print("   Placing Riparian Reeds along Sandbar Waterline...")
    for ry in range(-75, 75, 3):
        rcx = tb.river_cx(ry)
        rw = tb.river_w(ry)
        rxr = rcx + rw * 0.5
        
        rx = rxr + random.uniform(0.1, 1.8)
        ry_j = ry + random.uniform(-0.8, 0.8)
        rz = tb.get_terrain_z(rx, ry_j)
        
        if rz < 1.0:
            vb.build_reed_clump(col_grass, location=Vector((rx, ry_j, rz)), scale=random.uniform(0.9, 1.4))
            
    # Quartzite River Pebbles on Sand Margin
    print("   Scattering Quartzite River Stones on Sand Shoals...")
    pebble_pts = []
    for _ in range(75):
        py = random.uniform(-50.0, 25.0)
        pcx = tb.river_cx(py)
        pw = tb.river_w(py)
        pxr = pcx + pw * 0.5
        px = pxr + random.uniform(-0.4, 3.2)
        pz = tb.get_terrain_z(px, py)
        pebble_pts.append(Vector((px, py, pz)))
    pb.scatter_river_pebbles(col_rocks, pebble_pts)
    
    # Large River Rocks
    try:
        r1 = st.make("rock", seed=12, size=1.8, collection=col_rocks)
        r1_x, r1_y = 6.5, -6.0
        r1.location = Vector((r1_x, r1_y, tb.get_terrain_z(r1_x, r1_y) - 0.2))
        
        r2 = st.make("rock", seed=34, size=1.4, collection=col_rocks)
        r2_x, r2_y = 8.2, 4.0
        r2.location = Vector((r2_x, r2_y, tb.get_terrain_z(r2_x, r2_y) - 0.15))
        
        r3 = st.make("rock", seed=77, size=2.2, collection=col_rocks)
        r3_x, r3_y = -8.5, -4.5
        r3.location = Vector((r3_x, r3_y, tb.get_terrain_z(r3_x, r3_y) - 0.3))
    except Exception as e:
        print("   Rock generation note:", e)
        
    # Distant Horizon Acacia tortilis Trees
    print("7. Planting Distant Savanna Acacia Horizon Trees...")
    vb.build_acacia_tree(
        col_savanna_trees,
        location=Vector((55.0, 48.0, tb.get_terrain_z(55.0, 48.0))),
        height=11.5
    )
    vb.build_acacia_tree(
        col_savanna_trees,
        location=Vector((68.0, 22.0, tb.get_terrain_z(68.0, 22.0))),
        height=10.2
    )
    vb.build_acacia_tree(
        col_savanna_trees,
        location=Vector((60.0, -25.0, tb.get_terrain_z(60.0, -25.0))),
        height=9.8
    )
    vb.build_acacia_tree(
        col_savanna_trees,
        location=Vector((75.0, -5.0, tb.get_terrain_z(75.0, -5.0))),
        height=10.5
    )
    
    # 9. Volumetric River Mist Domain
    print("8. Setting Up Volumetric River Mist Domain...")
    pb.build_river_mist_volume(
        col_atmos,
        bounds_min=(-30.0, -90.0, -0.8),
        bounds_max=(60.0, 90.0, 8.5)
    )
    
    # 10. Lighting Setup (Early-Morning Low Sun Chiaroscuro)
    print("9. Configuring Chiaroscuro Lighting Architecture...")
    st.light(
        "golden_hour",
        sun_energy=5.8,
        sun_color=(1.0, 0.74, 0.42),
        elevation=14.5,
        azimuth=238.0,
        sky_color=(0.45, 0.60, 0.88),
        sky_strength=0.42,
        fill_energy=0.48,
        fill_color=(0.35, 0.52, 0.82),
        exposure=0.35
    )
    
    # 11. Cinematic Shore-Level Camera
    print("10. Positioning Cinematic 32mm Shoreline Camera...")
    cam_data = bpy.data.cameras.new("Cam_Cinematic_ShoreLevel")
    cam_data.lens = 32.0 # 32mm focal length
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = 7.80
    cam_data.dof.aperture_fstop = 4.5
    
    cam_obj = bpy.data.objects.new("Cam_Cinematic_ShoreLevel", cam_data)
    cam_obj.location = Vector((-4.20, -11.50, 1.15))
    
    # Camera rotation: Pitch +4.5 (up), Yaw +24.0 (right across river), Roll -0.5
    pitch_rad = math.radians(88.0)
    yaw_rad = math.radians(-24.0)
    roll_rad = math.radians(-0.5)
    cam_obj.rotation_euler = Euler((pitch_rad, roll_rad, yaw_rad), 'XYZ')
    
    col_camera.objects.link(cam_obj)
    scene.camera = cam_obj
    
    # 12. Final Lossless Scene Blend Export
    print("11. Exporting Final scene.blend...")
    st.export_blend("scene.blend")
    print("=========================================================")
    print("Successfully built and saved scene.blend!")
    print("=========================================================")

if __name__ == "__main__":
    build_scene()
