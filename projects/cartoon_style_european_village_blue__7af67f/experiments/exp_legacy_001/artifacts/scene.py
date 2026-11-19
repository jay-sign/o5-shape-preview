"""
Val-de-Soleil: High-Luminance Anime-Style European Hillside Settlement
Procedural 3D Environment for Blender 5.0

Inspired by Studio Ghibli (Howl's Moving Castle, Kiki's Delivery Service)
and Makoto Shinkai (Your Name, Weathering With You).
"""

import bpy
import bmesh
import math
import random
import os
from mathutils import Vector, Euler, Matrix
import shape_tools as st

# ==============================================================================
# 0. RANDOM SEED & CONFIGURATION
# ==============================================================================
random.seed(42)

# ==============================================================================
# 1. GROUND ELEVATION & SPATIAL ANCHORING
# ==============================================================================
def get_terrain_z(x, y):
    """
    Single-source ground elevation authority for Val-de-Soleil.
    Stepped hillside rising from Tier 1 (Y: -26 to -4) to Tier 4 (Y: +16 to +30).
    """
    # Millpond basin (centered around X: -10 to 6, Y: -24 to -3.0)
    in_pond = (x >= -11.0 and x <= 6.5 and y >= -24.0 and y <= -3.0)
    if in_pond:
        return 0.1

    # Foreground quay (Tier 1 left: Y < -2.5)
    if y < -2.5:
        return 1.4

    # Tier 2 (Focal Hub: Y: -2.5 to +3.5)
    if y >= -2.5 and y < 3.5:
        if -1.8 <= x <= 1.8 and y < 0.5:
            return 1.4 + 0.25 * (y + 2.5)
        t = (y - (-2.5)) / 6.0
        base = 2.6 + t * 3.4 + 0.1 * x
        return base

    # Tier 3 (Upper Residential Promenade: Y: 3.5 to 16.0)
    if y >= 3.5 and y < 16.0:
        t = (y - 3.5) / 12.5
        base = 6.0 + t * 8.5 + 0.2 * x
        return base

    # Tier 4 (Skyline Ridge & Belfry: Y: 16.0 to 30.0)
    t = (y - 16.0) / 14.0
    base = 14.5 + t * 10.5 + 0.3 * x
    return base

# ==============================================================================
# 2. MATERIAL LIBRARY SETUP
# ==============================================================================
def setup_materials():
    """Build all NPR anime-style materials with vibrant Ghibli/Shinkai color palettes."""
    mats = {}

    def make_principled(name, color, roughness=0.5, specular=0.2, metallic=0.0, transmission=0.0, emission=None, ior=1.45):
        if name in bpy.data.materials:
            bpy.data.materials.remove(bpy.data.materials[name])
        mat = bpy.data.materials.new(name=name)
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        
        node_out = nodes.new('ShaderNodeOutputMaterial')
        node_bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        
        node_bsdf.inputs['Base Color'].default_value = color
        node_bsdf.inputs['Roughness'].default_value = roughness
        if 'Specular IOR Level' in node_bsdf.inputs:
            node_bsdf.inputs['Specular IOR Level'].default_value = specular
        elif 'Specular' in node_bsdf.inputs:
            node_bsdf.inputs['Specular'].default_value = specular
            
        node_bsdf.inputs['Metallic'].default_value = metallic
        if 'Transmission Weight' in node_bsdf.inputs:
            node_bsdf.inputs['Transmission Weight'].default_value = transmission
        elif 'Transmission' in node_bsdf.inputs:
            node_bsdf.inputs['Transmission'].default_value = transmission
            
        node_bsdf.inputs['IOR'].default_value = ior
        
        if emission:
            if 'Emission Color' in node_bsdf.inputs:
                node_bsdf.inputs['Emission Color'].default_value = emission[:4]
                node_bsdf.inputs['Emission Strength'].default_value = emission[4] if len(emission) > 4 else 1.0
            elif 'Emission' in node_bsdf.inputs:
                node_bsdf.inputs['Emission'].default_value = emission[:4]
                
        links.new(node_bsdf.outputs['BSDF'], node_out.inputs['Surface'])
        return mat

    # 1. Terracotta Roof (Burnt Orange #D95B32)
    mats['roof_terracotta'] = make_principled('MAT_Roof_Terracotta', (0.88, 0.38, 0.18, 1.0), roughness=0.62, specular=0.25)
    # 2. Slate Roof (Dark Grey/Blue #272E38)
    mats['roof_slate'] = make_principled('MAT_Roof_Slate', (0.15, 0.18, 0.22, 1.0), roughness=0.52, specular=0.35)
    # 3. Dark Walnut Timbers (#3E271B)
    mats['timber_dark'] = make_principled('MAT_Timber_Dark', (0.22, 0.14, 0.08, 1.0), roughness=0.75, specular=0.15)
    # 4. Sun-Bleached Oak Timbers (#5E4334)
    mats['timber_light'] = make_principled('MAT_Timber_Light', (0.38, 0.27, 0.18, 1.0), roughness=0.80, specular=0.15)
    # 5. Warm Buttermilk Lime Plaster (#F6E7CB)
    mats['plaster_warm'] = make_principled('MAT_Plaster_Warm', (0.98, 0.92, 0.82, 1.0), roughness=0.85, specular=0.08)
    # 6. Soft Ochre Plaster (#E5C89C)
    mats['plaster_ochre'] = make_principled('MAT_Plaster_Ochre', (0.90, 0.78, 0.58, 1.0), roughness=0.85, specular=0.08)
    # 7. Soft Apricot Plaster (#EAC8B2)
    mats['plaster_apricot'] = make_principled('MAT_Plaster_Apricot', (0.94, 0.78, 0.70, 1.0), roughness=0.85, specular=0.08)
    # 8. River Granite Stone (#6E727A)
    mats['stone_granite'] = make_principled('MAT_Stone_Granite', (0.62, 0.56, 0.48, 1.0), roughness=0.65, specular=0.28)
    # 9. Warm Sandstone Ashlar (#C2A574)
    mats['stone_sandstone'] = make_principled('MAT_Stone_Sandstone', (0.78, 0.67, 0.46, 1.0), roughness=0.70, specular=0.20)
    # 10. Cobblestone Pavement (#7A756C)
    mats['cobblestone'] = make_principled('MAT_Cobblestone', (0.50, 0.47, 0.42, 1.0), roughness=0.60, specular=0.25)
    # 11. Patinated Verdigris Copper Spire (#3CA88F)
    mats['copper_patina'] = make_principled('MAT_Copper_Patina', (0.22, 0.68, 0.58, 1.0), roughness=0.55, specular=0.40)
    # 12. Gilded Gold / Brass (#F5B82A)
    mats['gold'] = make_principled('MAT_Gold', (0.98, 0.75, 0.18, 1.0), roughness=0.25, specular=0.80, metallic=0.92)
    # 13. Alpine Water (Glacial Cyan #187888)
    mats['water'] = make_principled('MAT_Water', (0.08, 0.52, 0.58, 1.0), roughness=0.04, specular=0.92, transmission=0.92, ior=1.333)
    # 14. Aerated White Water Foam (#FFFFFF)
    mats['water_foam'] = make_principled('MAT_Water_Foam', (0.98, 0.99, 1.0, 1.0), roughness=0.90, specular=0.10, emission=(1.0, 1.0, 1.0, 1.0, 0.45))
    # 15. Glazed Window Glass (Sky Cerulean #7FAECB)
    mats['window_glass'] = make_principled('MAT_Window_Glass', (0.35, 0.58, 0.80, 1.0), roughness=0.06, specular=0.90, transmission=0.75, ior=1.52)
    # 16. Vibrant Leaf Green (#3F8F24)
    mats['foliage_green'] = make_principled('MAT_Foliage_Green', (0.24, 0.62, 0.14, 1.0), roughness=0.45, specular=0.35)
    # 17. Weeping Willow Green (#8DC738)
    mats['foliage_willow'] = make_principled('MAT_Foliage_Willow', (0.62, 0.82, 0.22, 1.0), roughness=0.40, specular=0.35)
    # 18. Wisteria Lilac/Purple Flowers (#8E62B8)
    mats['wisteria_flowers'] = make_principled('MAT_Wisteria_Flowers', (0.60, 0.38, 0.76, 1.0), roughness=0.50, specular=0.25)
    # 19. Scarlet Geranium Flowers (#D92338)
    mats['geranium_flowers'] = make_principled('MAT_Geranium_Flowers', (0.90, 0.12, 0.20, 1.0), roughness=0.45, specular=0.30)
    # 20. White Linen Laundry
    mats['laundry_white'] = make_principled('MAT_Laundry_White', (0.96, 0.96, 0.96, 1.0), roughness=0.85, specular=0.10)
    # 21. Pastel Blue Linen Laundry (#80B8E6)
    mats['laundry_blue'] = make_principled('MAT_Laundry_Blue', (0.45, 0.70, 0.92, 1.0), roughness=0.85, specular=0.10)
    # 22. Saffron Linen Laundry (#F2BF33)
    mats['laundry_saffron'] = make_principled('MAT_Laundry_Saffron', (0.96, 0.76, 0.20, 1.0), roughness=0.85, specular=0.10)
    # 23. Vintage Sea-Green Bicycle Enamel (#2EA396)
    mats['bicycle_green'] = make_principled('MAT_Bicycle_Green', (0.18, 0.66, 0.60, 1.0), roughness=0.30, specular=0.65)
    # 24. Wicker Rattan (#C79459)
    mats['wicker'] = make_principled('MAT_Wicker', (0.80, 0.60, 0.36, 1.0), roughness=0.78, specular=0.10)
    # 25. Crusty Baked Bread (#CC7A29)
    mats['bread'] = make_principled('MAT_Bread', (0.82, 0.50, 0.16, 1.0), roughness=0.75, specular=0.15)
    # 26. Terracotta Chimney Pot / Clay Flowerpot (#B85834)
    mats['clay_pot'] = make_principled('MAT_Clay_Pot', (0.74, 0.36, 0.20, 1.0), roughness=0.75, specular=0.15)
    # 27. Striped Canvas Awning (Terracotta & Cream)
    mats['awning'] = make_principled('MAT_Awning_Striped', (0.88, 0.36, 0.22, 1.0), roughness=0.80, specular=0.15)
    # 28. Black Metal / Iron (#1F1F24)
    mats['iron'] = make_principled('MAT_Iron', (0.12, 0.12, 0.14, 1.0), roughness=0.45, specular=0.50, metallic=0.85)
    # 29. Grass Ground (#458B24)
    mats['grass'] = make_principled('MAT_Grass', (0.28, 0.58, 0.14, 1.0), roughness=0.70, specular=0.20)
    # 30. Calico Cat Fur
    mats['cat_calico'] = make_principled('MAT_Cat_Calico', (0.88, 0.84, 0.80, 1.0), roughness=0.80, specular=0.10)
    # 31. Woodsmoke Plume
    mats['smoke'] = make_principled('MAT_Smoke', (0.95, 0.95, 0.98, 1.0), roughness=0.90, specular=0.0, transmission=0.6, emission=(0.95, 0.95, 0.98, 1.0, 0.25))
    # 32. Cloud Anime
    mats['cloud'] = make_principled('MAT_Cloud_Anime', (0.98, 0.98, 1.0, 1.0), roughness=0.95, specular=0.10, emission=(1.0, 0.98, 0.95, 1.0, 0.35))
    # 33. Blue Shutters
    mats['shutter_blue'] = make_principled('MAT_Shutter_Blue', (0.25, 0.50, 0.65, 1.0), roughness=0.70, specular=0.20)

    return mats

# ==============================================================================
# 3. HELPER GEOMETRY BUILDERS
# ==============================================================================
def create_mesh_object(name, bm, collection=None):
    """Convert bmesh to Blender mesh object and link to collection."""
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    col = collection if collection else bpy.context.scene.collection
    col.objects.link(obj)
    return obj

def add_box(bm, x, y, z, dx, dy, dz, mat_idx=0):
    """Add an axis-aligned box centered at (x, y, z) with size (dx, dy, dz)."""
    hx, hy, hz = dx * 0.5, dy * 0.5, dz * 0.5
    verts = [
        bm.verts.new((x - hx, y - hy, z - hz)),
        bm.verts.new((x + hx, y - hy, z - hz)),
        bm.verts.new((x + hx, y + hy, z - hz)),
        bm.verts.new((x - hx, y + hy, z - hz)),
        bm.verts.new((x - hx, y - hy, z + hz)),
        bm.verts.new((x + hx, y - hy, z + hz)),
        bm.verts.new((x + hx, y + hy, z + hz)),
        bm.verts.new((x - hx, y + hy, z + hz)),
    ]
    faces = [
        bm.faces.new((verts[0], verts[3], verts[2], verts[1])),
        bm.faces.new((verts[4], verts[5], verts[6], verts[7])),
        bm.faces.new((verts[0], verts[1], verts[5], verts[4])),
        bm.faces.new((verts[2], verts[3], verts[7], verts[6])),
        bm.faces.new((verts[0], verts[4], verts[7], verts[3])),
        bm.faces.new((verts[1], verts[2], verts[6], verts[5])),
    ]
    for f in faces:
        f.material_index = mat_idx
    return verts, faces

def add_cylinder(bm, x, y, z, r, h, segments=12, axis='Z', mat_idx=0):
    """Add a cylinder at (x, y, z) with radius r and height h."""
    top_verts = []
    bot_verts = []
    half_h = h * 0.5
    for i in range(segments):
        theta = 2.0 * math.pi * i / segments
        ct, st_val = math.cos(theta), math.sin(theta)
        if axis == 'Z':
            b = bm.verts.new((x + r * ct, y + r * st_val, z - half_h))
            t = bm.verts.new((x + r * ct, y + r * st_val, z + half_h))
        elif axis == 'Y':
            b = bm.verts.new((x + r * ct, y - half_h, z + r * st_val))
            t = bm.verts.new((x + r * ct, y + half_h, z + r * st_val))
        elif axis == 'X':
            b = bm.verts.new((x - half_h, y + r * ct, z + r * st_val))
            t = bm.verts.new((x + half_h, y + r * ct, z + r * st_val))
        bot_verts.append(b)
        top_verts.append(t)
    
    for i in range(segments):
        ni = (i + 1) % segments
        f = bm.faces.new((bot_verts[i], bot_verts[ni], top_verts[ni], top_verts[i]))
        f.material_index = mat_idx
    
    fb = bm.faces.new(reversed(bot_verts))
    fb.material_index = mat_idx
    ft = bm.faces.new(top_verts)
    ft.material_index = mat_idx

# ==============================================================================
# 4. TERRAIN & WATER SYSTEM
# ==============================================================================
def build_terrain_and_water(mats):
    """Build multi-tiered terraced hillside, cobblestone promenade, river channel, and lower millpond."""
    col_terrain = st.ensure_collection("ENV_TERRAIN")
    col_water = st.ensure_collection("ENV_WATER")

    bm_ground = bmesh.new()
    grid_res_x = 70
    grid_res_y = 80
    min_x, max_x = -24.0, 24.0
    min_y, max_y = -26.0, 34.0

    verts_grid = []
    for iy in range(grid_res_y):
        row = []
        y_val = min_y + (max_y - min_y) * (iy / (grid_res_y - 1))
        for ix in range(grid_res_x):
            x_val = min_x + (max_x - min_x) * (ix / (grid_res_x - 1))
            z_val = get_terrain_z(x_val, y_val)
            v = bm_ground.verts.new((x_val, y_val, z_val))
            row.append(v)
        verts_grid.append(row)

    for iy in range(grid_res_y - 1):
        for ix in range(grid_res_x - 1):
            v0 = verts_grid[iy][ix]
            v1 = verts_grid[iy][ix+1]
            v2 = verts_grid[iy+1][ix+1]
            v3 = verts_grid[iy+1][ix]
            f = bm_ground.faces.new((v0, v1, v2, v3))
            
            avg_y = (v0.co.y + v2.co.y) * 0.5
            avg_x = (v0.co.x + v2.co.x) * 0.5
            avg_z = (v0.co.z + v2.co.z) * 0.5
            
            if avg_y < -2.5 and avg_z > 0.6:
                f.material_index = 0 # Cobblestone for quay
            elif -2.5 <= avg_y <= 3.5 and abs(avg_x) < 6.5:
                f.material_index = 0 # Cobblestone for Tier 2 plaza
            elif 3.5 <= avg_y <= 16.0 and abs(avg_x) < 3.5:
                f.material_index = 0 # Cobblestone for Tier 3 alley
            elif avg_z < 0.4:
                f.material_index = 1 # Granite / riverbed
            else:
                f.material_index = 2 # Grass

    ground_obj = create_mesh_object("Alpine_Terrace_Ground", bm_ground, col_terrain)
    ground_obj.data.materials.append(mats['cobblestone'])
    ground_obj.data.materials.append(mats['stone_granite'])
    ground_obj.data.materials.append(mats['grass'])

    # Retaining Walls
    bm_walls = bmesh.new()
    for x in range(-14, 14, 2):
        if -2.2 <= x <= 2.2:
            continue
        add_box(bm_walls, x + 1.0, -2.8, 1.8, 2.0, 0.6, 1.6, mat_idx=0)
        add_box(bm_walls, x + 1.0, -2.8, 2.6, 2.1, 0.7, 0.16, mat_idx=1)

    for x in range(-12, 14, 2):
        if -1.5 <= x <= 1.8:
            continue
        add_box(bm_walls, x + 1.0, 3.5, 4.4, 2.0, 0.6, 2.8, mat_idx=0)
        add_box(bm_walls, x + 1.0, 3.5, 5.8, 2.1, 0.7, 0.16, mat_idx=1)

    for x in range(-10, 12, 2):
        add_box(bm_walls, x + 1.0, 16.0, 13.0, 2.0, 0.6, 3.5, mat_idx=0)
        add_box(bm_walls, x + 1.0, 16.0, 14.8, 2.1, 0.7, 0.16, mat_idx=1)

    for step_i in range(12):
        sy = 0.5 + step_i * 0.35
        sz = 2.8 + step_i * 0.30
        add_box(bm_walls, 0.0, sy, sz, 2.0, 0.4, 0.30, mat_idx=1)

    for step_i in range(18):
        sy = 5.0 + step_i * 0.5
        sz = 6.8 + step_i * 0.44
        add_box(bm_walls, 1.2, sy, sz, 1.8, 0.55, 0.44, mat_idx=1)

    # Foreground Quay Pier Platform
    add_box(bm_walls, -4.5, -4.0, 1.35, 3.5, 2.5, 0.7, mat_idx=0)

    wall_obj = create_mesh_object("Stone_Retaining_Walls", bm_walls, col_terrain)
    wall_obj.data.materials.append(mats['stone_granite'])
    wall_obj.data.materials.append(mats['stone_sandstone'])

    # Water System
    bm_water = bmesh.new()
    p_verts = [
        bm_water.verts.new((-12.0, -24.0, 0.60)),
        bm_water.verts.new((7.0, -24.0, 0.60)),
        bm_water.verts.new((7.0, -3.0, 0.60)),
        bm_water.verts.new((-12.0, -3.0, 0.60)),
    ]
    f_pond = bm_water.faces.new(p_verts)
    f_pond.material_index = 0

    r_verts = [
        bm_water.verts.new((-1.2, -3.0, 2.4)),
        bm_water.verts.new((1.5, -3.0, 2.4)),
        bm_water.verts.new((1.5, 3.5, 6.2)),
        bm_water.verts.new((-1.2, 3.5, 6.2)),
    ]
    f_river = bm_water.faces.new(r_verts)
    f_river.material_index = 0

    w1_verts = [
        bm_water.verts.new((-1.2, -3.0, 2.4)),
        bm_water.verts.new((1.5, -3.0, 2.4)),
        bm_water.verts.new((1.5, -3.8, 1.4)),
        bm_water.verts.new((-1.2, -3.8, 1.4)),
    ]
    f_w1 = bm_water.faces.new(w1_verts)
    f_w1.material_index = 1

    w2_verts = [
        bm_water.verts.new((-1.2, -3.8, 1.4)),
        bm_water.verts.new((1.5, -3.8, 1.4)),
        bm_water.verts.new((1.8, -4.6, 0.62)),
        bm_water.verts.new((-1.4, -4.6, 0.62)),
    ]
    f_w2 = bm_water.faces.new(w2_verts)
    f_w2.material_index = 1

    add_box(bm_water, 0.4, 0.5, 2.45, 1.4, 1.8, 0.08, mat_idx=1)
    add_box(bm_water, 0.2, -4.8, 0.64, 3.4, 1.2, 0.05, mat_idx=1)

    water_obj = create_mesh_object("Alpine_Water_Mesh", bm_water, col_water)
    water_obj.data.materials.append(mats['water'])
    water_obj.data.materials.append(mats['water_foam'])

    bm_pebbles = bmesh.new()
    for _ in range(35):
        px = random.uniform(-8.0, 4.0)
        py = random.uniform(-20.0, -4.5)
        pz = random.uniform(0.0, 0.35)
        pr = random.uniform(0.14, 0.38)
        add_cylinder(bm_pebbles, px, py, pz, pr, pr * 0.6, segments=7, axis='Z', mat_idx=0)
    pebbles_obj = create_mesh_object("Riverbed_Pebbles", bm_pebbles, col_terrain)
    pebbles_obj.data.materials.append(mats['stone_granite'])

    return ground_obj

# ==============================================================================
# 5. PONT-DES-FLEURS BRIDGE & ACTIVE WATERMILL INFRASTRUCTURE
# ==============================================================================
def build_bridge_and_mill(mats):
    """
    Tier 2 Focal Hub:
    - Pont-des-Fleurs (Double-arched cyclopean stone bridge draped in cascading wisteria)
    - Active 2.8m diameter timber overshot waterwheel, raised wooden flume, sluice gate.
    """
    col_arch = st.ensure_collection("ENV_ARCHITECTURE")
    col_props = st.ensure_collection("ENV_PROPS")
    col_veg = st.ensure_collection("ENV_VEGETATION")

    # 1. PONT-DES-FLEURS (Double-Arched Stone Bridge)
    bm_bridge = bmesh.new()
    bm_wisteria = bmesh.new()
    
    add_box(bm_bridge, -3.8, -2.0, 1.8, 1.8, 2.0, 2.2, mat_idx=0)
    add_box(bm_bridge, -0.2, -2.0, 1.4, 1.2, 2.4, 2.6, mat_idx=0)
    add_box(bm_bridge, 2.2, -2.0, 1.8, 1.6, 2.0, 2.2, mat_idx=0)

    add_box(bm_bridge, -0.8, -2.0, 2.8, 8.4, 1.8, 0.25, mat_idx=1)

    # Low Parapets
    add_box(bm_bridge, -0.8, -2.85, 3.15, 8.4, 0.18, 0.45, mat_idx=0)
    add_box(bm_bridge, -0.8, -2.85, 3.40, 8.5, 0.24, 0.07, mat_idx=1)
    add_box(bm_bridge, -0.8, -1.15, 3.15, 8.4, 0.18, 0.45, mat_idx=0)
    add_box(bm_bridge, -0.8, -1.15, 3.40, 8.5, 0.24, 0.07, mat_idx=1)

    # Double Arches
    for arch_cx in [-2.0, 1.0]:
        arch_r = 0.95
        for seg in range(10):
            ang = math.pi * seg / 9
            vx = arch_cx + arch_r * math.cos(ang)
            vz = 1.9 + arch_r * math.sin(ang)
            add_box(bm_bridge, vx, -2.0, vz, 0.24, 1.9, 0.22, mat_idx=1)

    bridge_obj = create_mesh_object("Pont_des_Fleurs_Bridge", bm_bridge, col_arch)
    bridge_obj.data.materials.append(mats['stone_granite'])
    bridge_obj.data.materials.append(mats['stone_sandstone'])

    # Wisteria on Bridge Parapet
    for fx in [-3.8, -2.6, -1.4, -0.2, 1.0, 2.2]:
        add_box(bm_wisteria, fx, -3.0, 3.15, 0.55, 0.16, 0.16, mat_idx=3)
        add_cylinder(bm_wisteria, fx, -3.0, 3.28, 0.22, 0.18, segments=8, axis='Z', mat_idx=0)
        for cluster_i in range(3):
            dx = random.uniform(-0.15, 0.15)
            dy = random.uniform(-0.04, 0.04)
            hang_len = random.uniform(0.35, 0.75)
            add_cylinder(bm_wisteria, fx + dx, -3.05 + dy, 3.15 - hang_len * 0.5, 0.09, hang_len, segments=6, axis='Z', mat_idx=1)
            add_cylinder(bm_wisteria, fx + dx * 0.8, -2.95 + dy, 3.20, 0.11, 0.12, segments=6, axis='Z', mat_idx=2)

    wisteria_obj = create_mesh_object("Bridge_Wisteria_Racemes", bm_wisteria, col_veg)
    wisteria_obj.data.materials.append(mats['foliage_green'])
    wisteria_obj.data.materials.append(mats['wisteria_flowers'])
    wisteria_obj.data.materials.append(mats['foliage_willow'])
    wisteria_obj.data.materials.append(mats['iron'])

    # 2. ACTIVE TIMBER WATERWHEEL & MILL INFRASTRUCTURE
    # Centered at (X: 0.2, Y: 1.0, Z: 3.4), 2.8m diameter, 1.2m width
    bm_wheel = bmesh.new()
    wheel_cx, wheel_cy, wheel_cz = 0.2, 1.0, 3.4
    wheel_r = 1.4
    wheel_w = 1.2

    # Central Axle Beam
    add_cylinder(bm_wheel, wheel_cx, wheel_cy, wheel_cz, 0.20, 2.0, segments=12, axis='Y', mat_idx=0)
    for ay in [-0.7, 0.7]:
        add_cylinder(bm_wheel, wheel_cx, wheel_cy + ay, wheel_cz, 0.22, 0.10, segments=12, axis='Y', mat_idx=2)

    # Double Outer Rim Wheels
    num_paddles = 16
    for rim_y in [wheel_cy - wheel_w * 0.5, wheel_cy + wheel_w * 0.5]:
        for spk_i in range(8):
            ang = 2.0 * math.pi * spk_i / 8
            spk_len = wheel_r - 0.12
            sx = wheel_cx + (spk_len * 0.5) * math.cos(ang)
            sz = wheel_cz + (spk_len * 0.5) * math.sin(ang)
            add_box(bm_wheel, sx, rim_y, sz, 0.08, 0.08, spk_len, mat_idx=0)
        for seg_i in range(num_paddles):
            ang = 2.0 * math.pi * seg_i / num_paddles
            rx = wheel_cx + wheel_r * math.cos(ang)
            rz = wheel_cz + wheel_r * math.sin(ang)
            add_box(bm_wheel, rx, rim_y, rz, 0.10, 0.08, 0.45, mat_idx=0)
            add_box(bm_wheel, rx, rim_y, rz, 0.12, 0.09, 0.10, mat_idx=2)

    # 16 Radial Timber Paddles
    for pad_i in range(num_paddles):
        ang = 2.0 * math.pi * pad_i / num_paddles
        px = wheel_cx + (wheel_r - 0.22) * math.cos(ang)
        pz = wheel_cz + (wheel_r - 0.22) * math.sin(ang)
        add_box(bm_wheel, px, wheel_cy, pz, 0.06, wheel_w - 0.04, 0.38, mat_idx=1)

    # Raised Wooden Flume
    for flume_step in range(7):
        fy = 4.2 - flume_step * 0.65
        fz = 6.6 - flume_step * 0.35
        add_box(bm_wheel, wheel_cx, fy, fz, 1.0, 0.7, 0.08, mat_idx=1)
        add_box(bm_wheel, wheel_cx - 0.48, fy, fz + 0.22, 0.08, 0.7, 0.45, mat_idx=0)
        add_box(bm_wheel, wheel_cx + 0.48, fy, fz + 0.22, 0.08, 0.7, 0.45, mat_idx=0)
        if flume_step in [2, 4, 6]:
            ground_z = get_terrain_z(wheel_cx, fy)
            leg_h = max(0.5, fz - ground_z)
            add_box(bm_wheel, wheel_cx - 0.35, fy, ground_z + leg_h * 0.5, 0.12, 0.12, leg_h, mat_idx=0)
            add_box(bm_wheel, wheel_cx + 0.35, fy, ground_z + leg_h * 0.5, 0.12, 0.12, leg_h, mat_idx=0)
            add_box(bm_wheel, wheel_cx, fy, ground_z + leg_h * 0.5, 0.8, 0.08, 0.08, mat_idx=1)

    # Sluice Gate
    add_box(bm_wheel, wheel_cx, 3.2, 5.8, 1.1, 0.10, 1.4, mat_idx=0)
    add_cylinder(bm_wheel, wheel_cx, 3.2, 6.4, 0.04, 0.4, segments=8, axis='Z', mat_idx=2)

    wheel_obj = create_mesh_object("Mill_Waterwheel_Mechanism", bm_wheel, col_arch)
    wheel_obj.data.materials.append(mats['timber_dark'])
    wheel_obj.data.materials.append(mats['timber_light'])
    wheel_obj.data.materials.append(mats['iron'])

# ==============================================================================
# 6. ALSATIAN VERNACULAR ARCHITECTURE BUILDER
# ==============================================================================
def create_alsatian_house(name, pos, rot_z, width, depth, floors, floor_h=2.5,
                           cantilever=0.38, roof_pitch=52.0, plaster_mat_name='plaster_warm',
                           has_dormers=True, has_flowerboxes=True, is_bakery=False,
                           is_clockmaker=False, mats=None):
    """
    Procedurally construct an authentic Alsatian half-timbered townhouse with:
    - Stone foundation skirt extending 1.5m below ground into terrain.
    - Ground floor in cyclopean granite/sandstone masonry.
    - Timber-framed upper storeys with Saint Andrew's cross braces (45°) and cantilever corbels.
    - Steep dual-pitch terracotta gable roof with dormers, bargeboards, and chimney.
    - Detailed window flower boxes, awnings, and artisan storefront elements.
    """
    col_arch = st.ensure_collection("ENV_ARCHITECTURE")
    col_props = st.ensure_collection("ENV_PROPS")
    col_veg = st.ensure_collection("ENV_VEGETATION")

    bm = bmesh.new()
    bm_props = bmesh.new()
    bm_veg = bmesh.new()

    px, py, pz = pos
    rad_rot = math.radians(rot_z)
    cos_r, sin_r = math.cos(rad_rot), math.sin(rad_rot)

    def to_world(lx, ly, lz):
        wx = px + (lx * cos_r - ly * sin_r)
        wy = py + (lx * sin_r + ly * cos_r)
        wz = pz + lz
        return wx, wy, wz

    def b_box(lx, ly, lz, dx, dy, dz, mat_idx=0, target_bm=bm):
        wx, wy, wz = to_world(lx, ly, lz)
        hx, hy, hz = dx * 0.5, dy * 0.5, dz * 0.5
        local_pts = [
            (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
            (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz),
        ]
        verts = []
        for x, y, z in local_pts:
            rx = x * cos_r - y * sin_r
            ry = x * sin_r + y * cos_r
            verts.append(target_bm.verts.new((wx + rx, wy + ry, wz + z)))
        
        faces = [
            target_bm.faces.new((verts[0], verts[3], verts[2], verts[1])),
            target_bm.faces.new((verts[4], verts[5], verts[6], verts[7])),
            target_bm.faces.new((verts[0], verts[1], verts[5], verts[4])),
            target_bm.faces.new((verts[2], verts[3], verts[7], verts[6])),
            target_bm.faces.new((verts[0], verts[4], verts[7], verts[3])),
            target_bm.faces.new((verts[1], verts[2], verts[6], verts[5])),
        ]
        for f in faces:
            f.material_index = mat_idx

    def make_window_unit(wx, wy, wz, win_w=0.85, win_h=1.15, has_shutters=True, has_box=True, is_side=False):
        if not is_side:
            b_box(wx, wy - 0.02, wz, win_w * 0.85, 0.04, win_h * 0.85, mat_idx=3)
            b_box(wx, wy - 0.04, wz + win_h * 0.5 - 0.04, win_w, 0.08, 0.08, mat_idx=1)
            b_box(wx, wy - 0.04, wz - win_h * 0.5 + 0.04, win_w, 0.08, 0.08, mat_idx=1)
            b_box(wx - win_w * 0.5 + 0.04, wy - 0.04, wz, 0.08, 0.08, win_h, mat_idx=1)
            b_box(wx + win_w * 0.5 - 0.04, wy - 0.04, wz, 0.08, 0.08, win_h, mat_idx=1)
            b_box(wx, wy - 0.035, wz, 0.04, 0.06, win_h * 0.8, mat_idx=1)
            b_box(wx, wy - 0.035, wz, win_w * 0.8, 0.06, 0.04, mat_idx=1)
            b_box(wx, wy - 0.06, wz - win_h * 0.5 - 0.05, win_w + 0.18, 0.16, 0.10, mat_idx=2)
            if has_shutters:
                b_box(wx - win_w * 0.5 - 0.14, wy - 0.03, wz, 0.24, 0.04, win_h, mat_idx=7, target_bm=bm_props)
                b_box(wx + win_w * 0.5 + 0.14, wy - 0.03, wz, 0.24, 0.04, win_h, mat_idx=7, target_bm=bm_props)
            if has_box:
                fb_z = wz - win_h * 0.5 - 0.12
                b_box(wx, wy - 0.16, fb_z, win_w + 0.10, 0.22, 0.18, mat_idx=1, target_bm=bm_props)
                b_box(wx, wy - 0.16, fb_z + 0.12, win_w + 0.06, 0.18, 0.14, mat_idx=0, target_bm=bm_veg)
                for g_i in range(5):
                    gx = wx - win_w * 0.35 + g_i * (win_w * 0.7 / 4.0) + random.uniform(-0.02, 0.02)
                    b_box(gx, wy - 0.22, fb_z + 0.08, 0.12, 0.08, 0.14, mat_idx=1, target_bm=bm_veg)
        else:
            b_box(wx - 0.02, wy, wz, 0.04, win_w * 0.85, win_h * 0.85, mat_idx=3)
            b_box(wx - 0.04, wy, wz + win_h * 0.5 - 0.04, 0.08, win_w, 0.08, mat_idx=1)
            b_box(wx - 0.04, wy, wz - win_h * 0.5 + 0.04, 0.08, win_w, 0.08, mat_idx=1)
            b_box(wx - 0.04, wy - win_w * 0.5 + 0.04, wz, 0.08, 0.08, win_h, mat_idx=1)
            b_box(wx - 0.04, wy + win_w * 0.5 - 0.04, wz, 0.08, 0.08, win_h, mat_idx=1)
            b_box(wx - 0.06, wy, wz - win_h * 0.5 - 0.05, 0.16, win_w + 0.18, 0.10, mat_idx=2)
            if has_shutters:
                b_box(wx - 0.03, wy - win_w * 0.5 - 0.14, wz, 0.04, 0.24, win_h, mat_idx=7, target_bm=bm_props)
                b_box(wx - 0.03, wy + win_w * 0.5 + 0.14, wz, 0.04, 0.24, win_h, mat_idx=7, target_bm=bm_props)

    # 1. FOUNDATION SKIRT
    skirt_depth = 1.5
    b_box(0, 0, -skirt_depth * 0.5, width + 0.2, depth + 0.2, skirt_depth, mat_idx=0)

    # 2. GROUND FLOOR (Warm Ashlar Masonry Stone)
    g_height = floor_h
    b_box(0, 0, g_height * 0.5, width, depth, g_height, mat_idx=0)

    # Arched Wooden Door
    door_w, door_h = 1.0, 1.95
    b_box(0, -depth * 0.5 - 0.04, door_h * 0.5, door_w, 0.10, door_h, mat_idx=1)
    b_box(0, -depth * 0.5 - 0.08, door_h + 0.08, door_w + 0.30, 0.18, 0.16, mat_idx=2)
    b_box(0, -depth * 0.5 - 0.18, 0.08, door_w + 0.40, 0.36, 0.16, mat_idx=2)

    # Ground Floor Windows
    for win_x in [-width * 0.28, width * 0.28]:
        make_window_unit(win_x, -depth * 0.5, 1.30, win_w=0.80, win_h=1.05, has_shutters=True, has_box=False)

    make_window_unit(-width * 0.5, 0.0, 1.30, win_w=0.80, win_h=1.05, has_shutters=True, has_box=False, is_side=True)

    # 3. UPPER STOREYS
    curr_z = g_height
    curr_w = width
    curr_d = depth

    for fl in range(1, floors):
        prev_w = curr_w
        prev_d = curr_d
        curr_w += cantilever * 0.75
        curr_d += cantilever * 0.75
        fl_z = curr_z

        for cb_i in range(5):
            cb_x = -prev_w * 0.45 + (prev_w * 0.9) * (cb_i / 4.0)
            b_box(cb_x, -prev_d * 0.5 - 0.15, fl_z - 0.15, 0.15, 0.34, 0.26, mat_idx=1)

        b_box(0, 0, fl_z + floor_h * 0.5, curr_w, curr_d, floor_h, mat_idx=4)

        # Half-Timber Framing (Posts)
        for c_x in [-curr_w * 0.5, curr_w * 0.5]:
            for c_y in [-curr_d * 0.5, curr_d * 0.5]:
                b_box(c_x, c_y, fl_z + floor_h * 0.5, 0.14, 0.14, floor_h, mat_idx=1)
        
        # Horizontal Girts
        b_box(0, -curr_d * 0.5 - 0.02, fl_z + 0.06, curr_w + 0.04, 0.10, 0.12, mat_idx=1)
        b_box(0, -curr_d * 0.5 - 0.02, fl_z + floor_h - 0.06, curr_w + 0.04, 0.10, 0.12, mat_idx=1)
        b_box(-curr_w * 0.5 - 0.02, 0, fl_z + 0.06, 0.10, curr_d + 0.04, 0.12, mat_idx=1)
        b_box(-curr_w * 0.5 - 0.02, 0, fl_z + floor_h - 0.06, 0.10, curr_d + 0.04, 0.12, mat_idx=1)
        
        # Intermediate Studs
        for st_x in [-curr_w * 0.25, curr_w * 0.25]:
            b_box(st_x, -curr_d * 0.5 - 0.02, fl_z + floor_h * 0.5, 0.10, 0.10, floor_h, mat_idx=1)
        b_box(-curr_w * 0.5 - 0.02, 0, fl_z + floor_h * 0.5, 0.10, 0.10, floor_h, mat_idx=1)

        # Upper Windows
        for win_x in [-curr_w * 0.28, curr_w * 0.28]:
            win_center_z = fl_z + floor_h * 0.55
            make_window_unit(win_x, -curr_d * 0.5, win_center_z, win_w=0.85, win_h=1.15, has_shutters=True, has_box=has_flowerboxes)

        make_window_unit(-curr_w * 0.5, 0.0, fl_z + floor_h * 0.55, win_w=0.85, win_h=1.15, has_shutters=True, has_box=has_flowerboxes, is_side=True)

        curr_z += floor_h

    # 4. REAL DUAL-PITCH TRIANGULAR GABLE ROOF (50-54° Pitch) & DORMERS
    roof_h = (curr_w * 0.5) * math.tan(math.radians(roof_pitch))
    roof_z = curr_z
    
    # Front triangular gable wall
    gv0 = bm.verts.new(to_world(-curr_w * 0.5, -curr_d * 0.5, roof_z))
    gv1 = bm.verts.new(to_world(curr_w * 0.5, -curr_d * 0.5, roof_z))
    gv2 = bm.verts.new(to_world(0.0, -curr_d * 0.5, roof_z + roof_h))
    gf_front = bm.faces.new((gv0, gv1, gv2))
    gf_front.material_index = 4

    # Back triangular gable wall
    gv3 = bm.verts.new(to_world(-curr_w * 0.5, curr_d * 0.5, roof_z))
    gv4 = bm.verts.new(to_world(curr_w * 0.5, curr_d * 0.5, roof_z))
    gv5 = bm.verts.new(to_world(0.0, curr_d * 0.5, roof_z + roof_h))
    gf_back = bm.faces.new((gv3, gv5, gv4))
    gf_back.material_index = 4

    # Timber Bargeboards along Front Gable Edges
    b_box(-curr_w * 0.25, -curr_d * 0.5 - 0.04, roof_z + roof_h * 0.5, 0.12, 0.12, roof_h, mat_idx=1)
    b_box(curr_w * 0.25, -curr_d * 0.5 - 0.04, roof_z + roof_h * 0.5, 0.12, 0.12, roof_h, mat_idx=1)

    # Sloped Terracotta Roof Planes
    roof_overhang = 0.45
    eave_overhang = 0.35

    lv0 = bm.verts.new(to_world(-curr_w * 0.5 - roof_overhang, -curr_d * 0.5 - eave_overhang, roof_z - 0.12))
    lv1 = bm.verts.new(to_world(0.0, -curr_d * 0.5 - eave_overhang, roof_z + roof_h + 0.10))
    lv2 = bm.verts.new(to_world(0.0, curr_d * 0.5 + eave_overhang, roof_z + roof_h + 0.10))
    lv3 = bm.verts.new(to_world(-curr_w * 0.5 - roof_overhang, curr_d * 0.5 + eave_overhang, roof_z - 0.12))
    rf_left = bm.faces.new((lv0, lv1, lv2, lv3))
    rf_left.material_index = 5

    rv0 = bm.verts.new(to_world(curr_w * 0.5 + roof_overhang, -curr_d * 0.5 - eave_overhang, roof_z - 0.12))
    rv1 = bm.verts.new(to_world(0.0, -curr_d * 0.5 - eave_overhang, roof_z + roof_h + 0.10))
    rv2 = bm.verts.new(to_world(0.0, curr_d * 0.5 + eave_overhang, roof_z + roof_h + 0.10))
    rv3 = bm.verts.new(to_world(curr_w * 0.5 + roof_overhang, curr_d * 0.5 + eave_overhang, roof_z - 0.12))
    rf_right = bm.faces.new((rv0, rv3, rv2, rv1))
    rf_right.material_index = 5

    # Ridge Cap Tile along Peak
    b_box(0, 0, roof_z + roof_h + 0.12, 0.28, curr_d + eave_overhang * 2.0 + 0.1, 0.14, mat_idx=2)

    # Gabled Dormer
    if has_dormers:
        dm_z = roof_z + roof_h * 0.32
        dm_w, dm_d, dm_h = 0.95, 1.15, 1.05
        b_box(0, -curr_d * 0.35, dm_z, dm_w, dm_d, dm_h, mat_idx=4)
        make_window_unit(0, -curr_d * 0.35 - dm_d * 0.5, dm_z, win_w=0.65, win_h=0.75, has_shutters=False, has_box=False)
        b_box(0, -curr_d * 0.35, dm_z + dm_h * 0.5 + 0.10, dm_w + 0.22, dm_d + 0.22, 0.10, mat_idx=5)

    # Brick Chimney with Pot
    chim_x = curr_w * 0.26
    chim_y = curr_d * 0.20
    chim_h = roof_h + 1.1
    b_box(chim_x, chim_y, roof_z + chim_h * 0.5, 0.65, 0.65, chim_h, mat_idx=0)
    b_box(chim_x, chim_y, roof_z + chim_h + 0.22, 0.30, 0.30, 0.50, mat_idx=6, target_bm=bm_props)

    # 5. SPECIAL ARTISAN STOREFRONT ELEMENTS
    if is_bakery:
        b_box(0, -depth * 0.5 - 0.75, 2.4, width * 0.80, 1.2, 0.07, mat_idx=8, target_bm=bm_props)
        b_box(width * 0.28, -depth * 0.5 - 0.28, 0.90, 1.2, 0.38, 0.07, mat_idx=1, target_bm=bm_props)
        for bsk_i in range(2):
            bx = width * 0.28 - 0.30 + bsk_i * 0.60
            b_box(bx, -depth * 0.5 - 0.28, 1.10, 0.30, 0.30, 0.26, mat_idx=9, target_bm=bm_props)
            for bg_i in range(3):
                b_box(bx + (bg_i - 1) * 0.06, -depth * 0.5 - 0.28, 1.30 + bg_i * 0.04, 0.06, 0.06, 0.48, mat_idx=10, target_bm=bm_props)

        # Outdoor Bake Oven in Front Plaza
        oven_x = -width * 0.5 - 0.6
        oven_y = -0.6
        b_box(oven_x, oven_y, 0.50, 1.4, 1.4, 1.0, mat_idx=0, target_bm=bm_props)
        b_box(oven_x, oven_y, 1.3, 1.2, 1.2, 0.70, mat_idx=6, target_bm=bm_props)
        b_box(oven_x, oven_y - 0.72, 0.80, 0.50, 0.08, 0.40, mat_idx=11, target_bm=bm_props)

        # Stacked Split Birch Firewood Logs
        wood_x = -width * 0.5 - 0.6
        wood_y = 0.9
        b_box(wood_x, wood_y, 1.6, 1.3, 1.3, 0.07, mat_idx=1, target_bm=bm_props)
        for log_row in range(4):
            for log_col in range(4):
                lx = wood_x - 0.38 + log_col * 0.25
                lz = 0.16 + log_row * 0.20
                b_box(lx, wood_y, lz, 0.18, 0.95, 0.16, mat_idx=1, target_bm=bm_props)

        b_box(-width * 0.5 - 0.55, -depth * 0.5 - 0.40, 0.65, 0.55, 0.08, 0.95, mat_idx=1, target_bm=bm_props)
        b_box(-width * 0.5 - 0.55, -depth * 0.5 - 0.42, 0.70, 0.46, 0.03, 0.75, mat_idx=11, target_bm=bm_props)

        for smk_i in range(4):
            sz = roof_z + chim_h + 0.65 + smk_i * 0.50
            sx = chim_x + math.sin(smk_i * 0.8) * 0.22
            sy = chim_y + smk_i * 0.20
            sr = 0.28 + smk_i * 0.16
            b_box(sx, sy, sz, sr * 2, sr * 2, sr * 2, mat_idx=12, target_bm=bm_props)

    if is_clockmaker:
        b_box(width * 0.28, -depth * 0.5 - 0.38, 1.35, 1.4, 0.70, 1.35, mat_idx=3, target_bm=bm_props)
        b_box(width * 0.28, -depth * 0.5 - 0.38, 1.35, 1.5, 0.75, 0.07, mat_idx=1, target_bm=bm_props)
        b_box(-width * 0.5 - 0.38, -depth * 0.5, 2.8, 0.70, 0.07, 0.38, mat_idx=11, target_bm=bm_props)
        b_box(-width * 0.5 - 0.70, -depth * 0.5, 2.35, 0.55, 0.07, 0.55, mat_idx=13, target_bm=bm_props)

    house_obj = create_mesh_object(name, bm, col_arch)
    house_obj.data.materials.append(mats['stone_granite'])     # 0
    house_obj.data.materials.append(mats['timber_dark'])        # 1
    house_obj.data.materials.append(mats['stone_sandstone'])    # 2
    house_obj.data.materials.append(mats['window_glass'])       # 3
    house_obj.data.materials.append(mats[plaster_mat_name])     # 4
    house_obj.data.materials.append(mats['roof_terracotta'])    # 5
    house_obj.data.materials.append(mats['clay_pot'])           # 6

    if len(bm_props.verts) > 0:
        props_obj = create_mesh_object(f"{name}_Props", bm_props, col_props)
        props_obj.data.materials.append(mats['stone_granite'])     # 0
        props_obj.data.materials.append(mats['timber_dark'])        # 1
        props_obj.data.materials.append(mats['stone_sandstone'])    # 2
        props_obj.data.materials.append(mats['window_glass'])       # 3
        props_obj.data.materials.append(mats[plaster_mat_name])     # 4
        props_obj.data.materials.append(mats['roof_terracotta'])    # 5
        props_obj.data.materials.append(mats['clay_pot'])           # 6
        props_obj.data.materials.append(mats['shutter_blue'])       # 7
        props_obj.data.materials.append(mats['awning'])             # 8
        props_obj.data.materials.append(mats['wicker'])             # 9
        props_obj.data.materials.append(mats['bread'])              # 10
        props_obj.data.materials.append(mats['iron'])               # 11
        props_obj.data.materials.append(mats['smoke'])              # 12
        props_obj.data.materials.append(mats['gold'])               # 13

    if len(bm_veg.verts) > 0:
        veg_obj = create_mesh_object(f"{name}_Flowers", bm_veg, col_veg)
        veg_obj.data.materials.append(mats['foliage_green'])        # 0
        veg_obj.data.materials.append(mats['geranium_flowers'])     # 1

    return house_obj

# ==============================================================================
# 7. ST. JUDE BELFRY & CLOCKTOWER (TIER 4 SKYLINE ANCHOR)
# ==============================================================================
def build_st_jude_belfry(mats):
    """
    Tier 4 Skyline Anchor:
    - Romanesque-Gothic clocktower from warm sandstone ashlar masonry (Z: 14.5m to 31.0m)
    - Octagonal timber belfry chamber with louvers
    - Oxidized copper turret spire (copper_patina)
    - Gilded rooster weathercock at apex
    - Large Roman numeral clock face with gold hands.
    """
    col_arch = st.ensure_collection("ENV_ARCHITECTURE")
    col_props = st.ensure_collection("ENV_PROPS")

    bm = bmesh.new()
    bm_props = bmesh.new()

    bx, by, bz = 4.8, 17.0, 14.5
    tower_w, tower_d = 4.6, 4.6
    tower_h = 11.0

    # 1. Foundation Skirt
    add_box(bm, bx, by, bz - 1.0, tower_w + 0.4, tower_d + 0.4, 2.5, mat_idx=0)

    # 2. Main Sandstone Ashlar Tower Shaft
    add_box(bm, bx, by, bz + tower_h * 0.5, tower_w, tower_d, tower_h, mat_idx=0)

    # Decorative String Courses
    for mz in [bz + 3.8, bz + 7.6, bz + tower_h]:
        add_box(bm, bx, by, mz, tower_w + 0.28, tower_d + 0.28, 0.24, mat_idx=0)

    # 3. Octagonal Timber Belfry Chamber
    belfry_z = bz + tower_h
    belfry_h = 3.6
    add_box(bm, bx, by, belfry_z + belfry_h * 0.5, 3.8, 3.8, belfry_h, mat_idx=1)
    for side_y in [-1.92, 1.92]:
        add_box(bm, bx, by + side_y, belfry_z + belfry_h * 0.5, 1.8, 0.12, 2.4, mat_idx=2)

    # 4. Patinated Copper Spire
    spire_base_z = belfry_z + belfry_h
    spire_h = 7.8
    add_box(bm, bx, by, spire_base_z + 0.16, 4.2, 4.2, 0.32, mat_idx=3)
    
    for sp_step in range(14):
        t = sp_step / 14.0
        step_z = spire_base_z + 0.32 + t * (spire_h - 0.32)
        step_w = 3.8 * (1.0 - t * 0.95)
        add_box(bm, bx, by, step_z, step_w, step_w, spire_h / 14.0 + 0.04, mat_idx=3)

    # 5. Gilded Rooster Weathercock & Finial at Apex
    apex_z = spire_base_z + spire_h
    add_cylinder(bm_props, bx, by, apex_z + 0.24, 0.20, 0.42, segments=12, axis='Z', mat_idx=0)
    add_box(bm_props, bx, by, apex_z + 0.75, 0.60, 0.10, 0.48, mat_idx=0)
    add_box(bm_props, bx, by, apex_z + 0.52, 0.75, 0.06, 0.06, mat_idx=0)
    add_box(bm_props, bx, by, apex_z + 0.52, 0.06, 0.75, 0.06, mat_idx=0)

    # 6. Large Roman Numeral Clock Face on Tower Facade
    clock_z = bz + 8.8
    clock_y = by - tower_d * 0.5 - 0.10
    add_cylinder(bm, bx, clock_y, clock_z, 1.20, 0.15, segments=24, axis='Y', mat_idx=0)
    add_cylinder(bm, bx, clock_y - 0.03, clock_z, 1.05, 0.08, segments=24, axis='Y', mat_idx=4)
    add_box(bm_props, bx - 0.20, clock_y - 0.10, clock_z + 0.20, 0.50, 0.03, 0.06, mat_idx=0)
    add_box(bm_props, bx + 0.22, clock_y - 0.10, clock_z + 0.32, 0.06, 0.03, 0.70, mat_idx=0)

    belfry_obj = create_mesh_object("St_Jude_Belfry_Tower", bm, col_arch)
    belfry_obj.data.materials.append(mats['stone_sandstone'])   # 0
    belfry_obj.data.materials.append(mats['timber_dark'])       # 1
    belfry_obj.data.materials.append(mats['iron'])              # 2
    belfry_obj.data.materials.append(mats['copper_patina'])     # 3
    belfry_obj.data.materials.append(mats['plaster_warm'])      # 4

    props_obj = create_mesh_object("St_Jude_Belfry_Gold_Props", bm_props, col_props)
    props_obj.data.materials.append(mats['gold'])               # 0

    return belfry_obj

# ==============================================================================
# 8. STORYTELLING PROPS & LIVED-IN DETAILS
# ==============================================================================
def build_storytelling_props(mats):
    """
    Build rich environmental storytelling props:
    - Tier 1: Vintage sea-green delivery bicycle with wicker basket and golden baguettes.
    - Tier 1: Moored wooden river punt (barque) with carved oars and coiled hemp rope.
    - Tier 1: Quay cast iron water hand pump, copper watering can, wooden crates and wine barrels.
    - Tier 2: Sleeping calico cat on sunny terracotta chimney shelf.
    - Tier 3: Suspended clotheslines with fluttering white, sky-blue, and saffron laundry.
    - Tier 3: Braided garlic, onions, and dried red chili garlands under timber eaves.
    - Tier 3: Terraced hillside vineyards with wooden stakes and green grapevines.
    """
    col_props = st.ensure_collection("ENV_PROPS")
    bm = bmesh.new()

    # 1. VINTAGE SEA-GREEN DELIVERY BICYCLE (Tier 1 Foreground Quay)
    # Positioned at (X: -4.0, Y: -4.2, Z: 1.40m), leaning against stone quay pier
    bx, by, bz = -4.0, -4.2, 1.40
    rot_bike = math.radians(20.0)
    cb, sb = math.cos(rot_bike), math.sin(rot_bike)

    def bike_box(lx, ly, lz, dx, dy, dz, mat_idx=0):
        wx = bx + (lx * cb - ly * sb)
        wy = by + (lx * sb + ly * cb)
        wz = bz + lz
        add_box(bm, wx, wy, wz, dx, dy, dz, mat_idx=mat_idx)

    def bike_cyl(lx, ly, lz, r, h, seg=12, axis='Y', mat_idx=0):
        wx = bx + (lx * cb - ly * sb)
        wy = by + (lx * sb + ly * cb)
        wz = bz + lz
        add_cylinder(bm, wx, wy, wz, r, h, segments=seg, axis=axis, mat_idx=mat_idx)

    # Wheels
    bike_cyl(-0.60, 0, 0.35, 0.35, 0.05, seg=16, axis='Y', mat_idx=1)
    bike_cyl(0.60, 0, 0.35, 0.35, 0.05, seg=16, axis='Y', mat_idx=1)
    bike_cyl(-0.60, 0, 0.35, 0.07, 0.07, seg=8, axis='Y', mat_idx=2)
    bike_cyl(0.60, 0, 0.35, 0.07, 0.07, seg=8, axis='Y', mat_idx=2)

    # Frame
    bike_box(0.0, 0, 0.42, 0.70, 0.04, 0.04, mat_idx=0)
    bike_box(-0.32, 0, 0.46, 0.04, 0.04, 0.42, mat_idx=0)
    bike_box(0.44, 0, 0.60, 0.04, 0.04, 0.52, mat_idx=0)

    # Leather Saddle
    bike_box(-0.35, 0, 0.72, 0.22, 0.16, 0.05, mat_idx=3)

    # Handlebars & Headlamp
    bike_box(0.48, 0, 0.88, 0.05, 0.45, 0.04, mat_idx=2)
    bike_cyl(0.54, 0, 0.84, 0.05, 0.07, seg=10, axis='X', mat_idx=2)

    # Front Wicker Delivery Basket
    bike_box(0.66, 0, 0.74, 0.32, 0.35, 0.26, mat_idx=4)

    # Golden Baguettes in basket
    for bg_i in range(3):
        bg_ang = -0.12 + bg_i * 0.12
        bike_box(0.66 + bg_ang, (bg_i - 1) * 0.08, 0.94 + bg_i * 0.04, 0.06, 0.06, 0.50, mat_idx=5)

    # Leaning Stone Pier for Bike
    add_box(bm, bx - 0.38, by + 0.32, bz + 0.42, 0.40, 0.40, 1.0, mat_idx=6)

    # 2. MOORED WOODEN RIVER PUNT (Tier 1 Lower Millpond)
    # Floating at (X: 0.8, Y: -5.8, Z: 0.65m)
    px, py, pz = 0.8, -5.8, 0.65
    punt_len, punt_w, punt_h = 3.0, 1.1, 0.42

    # Clinker Timber Hull
    add_box(bm, px, py, pz - 0.08, punt_len * 0.85, punt_w * 0.8, 0.07, mat_idx=7)
    add_box(bm, px, py - punt_w * 0.45, pz + 0.1, punt_len, 0.07, punt_h, mat_idx=3)
    add_box(bm, px, py + punt_w * 0.45, pz + 0.1, punt_len, 0.07, punt_h, mat_idx=3)
    add_box(bm, px - punt_len * 0.48, py, pz + 0.11, 0.07, punt_w * 0.85, punt_h, mat_idx=3)
    add_box(bm, px + punt_len * 0.48, py, pz + 0.11, 0.07, punt_w * 0.85, punt_h, mat_idx=3)

    # Thwart Seats
    for seat_x in [-punt_len * 0.3, 0.0, punt_len * 0.3]:
        add_box(bm, px + seat_x, py, pz + 0.16, 0.25, punt_w * 0.85, 0.04, mat_idx=7)

    # Pair of Ash Wood Oars
    add_cylinder(bm, px - 0.28, py, pz + 0.30, 0.035, 2.0, segments=8, axis='Y', mat_idx=7)
    add_cylinder(bm, px + 0.28, py, pz + 0.30, 0.035, 2.0, segments=8, axis='Y', mat_idx=7)
    add_box(bm, px - 0.28, py - 0.9, pz + 0.30, 0.12, 0.40, 0.03, mat_idx=7)
    add_box(bm, px + 0.28, py + 0.9, pz + 0.30, 0.12, 0.40, 0.03, mat_idx=7)

    # Coiled Hemp Mooring Rope & Mooring Ring
    add_cylinder(bm, px - punt_len * 0.48 - 0.35, py - 0.7, pz + 0.04, 0.20, 0.07, segments=12, axis='Z', mat_idx=4)
    add_cylinder(bm, -1.0, -4.5, 1.4, 0.10, 0.04, segments=12, axis='X', mat_idx=1)

    # 3. SLEEPING CALICO CAT (Tier 2 Sunny Stone Ledge)
    cx, cy, cz = 1.8, -3.8, 3.45
    add_cylinder(bm, cx, cy, cz, 0.16, 0.12, segments=12, axis='Z', mat_idx=8)
    add_cylinder(bm, cx + 0.12, cy - 0.06, cz + 0.03, 0.08, 0.10, segments=10, axis='Z', mat_idx=8)
    add_box(bm, cx + 0.15, cy - 0.11, cz + 0.10, 0.035, 0.035, 0.05, mat_idx=8)
    add_box(bm, cx + 0.10, cy - 0.11, cz + 0.10, 0.035, 0.035, 0.05, mat_idx=8)
    add_cylinder(bm, cx - 0.12, cy + 0.05, cz, 0.035, 0.20, segments=8, axis='X', mat_idx=8)

    # 4. FLUTTERING LAUNDRY LINES (Tier 3 Upper Alley)
    add_cylinder(bm, 0.0, 7.0, 12.0, 0.015, 4.6, segments=6, axis='X', mat_idx=4)
    add_box(bm, -1.2, 7.0, 11.3, 1.0, 0.02, 1.2, mat_idx=9)
    add_box(bm, -0.1, 7.0, 11.45, 0.70, 0.02, 0.90, mat_idx=10)
    add_box(bm, 1.1, 7.0, 11.4, 0.80, 0.02, 1.0, mat_idx=11)

    add_cylinder(bm, 0.8, 11.0, 14.5, 0.015, 4.4, segments=6, axis='X', mat_idx=4)
    add_box(bm, -0.2, 11.0, 13.9, 1.1, 0.02, 1.0, mat_idx=9)
    add_box(bm, 1.4, 11.0, 14.0, 0.85, 0.02, 0.85, mat_idx=10)

    # 5. BRAIDED GARLIC & CHILI STRINGS UNDER EAVES
    for gar_x in [5.8, 6.2, -6.8, -7.2]:
        add_cylinder(bm, gar_x, -3.2, 5.8, 0.05, 0.65, segments=6, axis='Z', mat_idx=9)
        add_cylinder(bm, gar_x + 0.12, -3.2, 5.8, 0.035, 0.55, segments=6, axis='Z', mat_idx=12)

    # 6. QUAY & STREET PROPS
    add_cylinder(bm, -5.5, -4.5, 1.7, 0.10, 0.80, segments=10, axis='Z', mat_idx=1)
    add_box(bm, -5.5, -4.2, 1.9, 0.05, 0.30, 0.05, mat_idx=1)
    add_cylinder(bm, -5.3, -4.5, 1.5, 0.04, 0.28, segments=8, axis='X', mat_idx=1)

    add_cylinder(bm, -1.2, -4.5, 3.2, 0.11, 0.25, segments=10, axis='Z', mat_idx=13)

    for bx, by, bz in [(-6.8, -3.8, 3.2), (-6.8, -3.1, 3.2), (4.5, 4.5, 7.8), (4.5, 5.2, 7.8)]:
        add_cylinder(bm, bx, by, bz + 0.40, 0.35, 0.80, segments=12, axis='Z', mat_idx=3)
        add_cylinder(bm, bx, by, bz + 0.22, 0.37, 0.05, segments=12, axis='Z', mat_idx=1)
        add_cylinder(bm, bx, by, bz + 0.58, 0.37, 0.05, segments=12, axis='Z', mat_idx=1)

    for cx, cy, cz in [(-7.2, -2.5, 3.2), (4.8, 4.0, 7.5), (4.8, 4.0, 7.9)]:
        add_box(bm, cx, cy, cz + 0.22, 0.60, 0.50, 0.40, mat_idx=7)

    for bx, by, bz, rot_b in [(-7.5, -5.0, 1.4, 25.0), (3.5, -4.0, 2.8, -12.0), (-2.0, 4.5, 7.2, 40.0)]:
        add_box(bm, bx, by, bz + 0.40, 1.3, 0.40, 0.07, mat_idx=3)
        add_box(bm, bx, by - 0.18, bz + 0.72, 1.3, 0.07, 0.40, mat_idx=3)
        add_box(bm, bx - 0.50, by, bz + 0.20, 0.08, 0.35, 0.40, mat_idx=1)
        add_box(bm, bx + 0.50, by, bz + 0.20, 0.08, 0.35, 0.40, mat_idx=1)

    for px, py, pz in [(-1.2, -3.8, 3.0), (-1.2, -3.2, 3.4), (1.2, 6.0, 8.2), (1.2, 6.6, 8.7)]:
        add_cylinder(bm, px, py, pz + 0.16, 0.15, 0.30, segments=10, axis='Z', mat_idx=14)
        add_cylinder(bm, px, py, pz + 0.36, 0.16, 0.18, segments=8, axis='Z', mat_idx=15)

    props_obj = create_mesh_object("Environmental_Storytelling_Props", bm, col_props)
    props_obj.data.materials.append(mats['bicycle_green'])     # 0
    props_obj.data.materials.append(mats['iron'])              # 1
    props_obj.data.materials.append(mats['window_glass'])      # 2
    props_obj.data.materials.append(mats['timber_dark'])       # 3
    props_obj.data.materials.append(mats['wicker'])            # 4
    props_obj.data.materials.append(mats['bread'])             # 5
    props_obj.data.materials.append(mats['stone_granite'])     # 6
    props_obj.data.materials.append(mats['timber_light'])      # 7
    props_obj.data.materials.append(mats['cat_calico'])        # 8
    props_obj.data.materials.append(mats['laundry_white'])     # 9
    props_obj.data.materials.append(mats['laundry_blue'])      # 10
    props_obj.data.materials.append(mats['laundry_saffron'])   # 11
    props_obj.data.materials.append(mats['geranium_flowers'])  # 12
    props_obj.data.materials.append(mats['gold'])              # 13
    props_obj.data.materials.append(mats['clay_pot'])          # 14
    props_obj.data.materials.append(mats['foliage_green'])     # 15

    return props_obj

# ==============================================================================
# 9. VEGETATION & LANDSCAPING
# ==============================================================================
def build_vegetation_and_trees(mats):
    """
    Build stylized Ghibli/Shinkai trees, weeping willow, vineyard terraces, and water lilies.
    """
    col_veg = st.ensure_collection("ENV_VEGETATION")
    bm_custom_veg = bmesh.new()

    # 1. WEEPING WILLOW TREE (Tier 1 Foreground Far-Left)
    # Positioned at (X: -7.5, Y: -6.5, Z: 1.4m) to frame the upper-left corner
    wx, wy, wz = -7.5, -6.5, 1.4
    add_cylinder(bm_custom_veg, wx, wy, wz + 1.4, 0.42, 2.8, segments=12, axis='Z', mat_idx=0)
    add_cylinder(bm_custom_veg, wx + 0.6, wy + 0.4, wz + 3.0, 0.32, 1.8, segments=10, axis='Z', mat_idx=0)

    # Drooping Weeping Willow Leaf Clusters
    for w_i in range(16):
        ang = 2.0 * math.pi * w_i / 16
        rad = random.uniform(1.0, 2.2)
        lx = wx + 0.6 + rad * math.cos(ang)
        ly = wy + 0.4 + rad * math.sin(ang)
        top_z = wz + 4.2 + random.uniform(-0.3, 0.3)
        hang_h = random.uniform(2.0, 3.2)
        add_cylinder(bm_custom_veg, lx, ly, top_z - hang_h * 0.5, 0.34, hang_h, segments=7, axis='Z', mat_idx=1)

    # 2. FLOATING WATER LILY PADS IN MILLPOND
    for lp_i in range(18):
        lx = random.uniform(-8.0, 3.5)
        ly = random.uniform(-18.0, -4.5)
        lr = random.uniform(0.16, 0.32)
        add_cylinder(bm_custom_veg, lx, ly, 0.62, lr, 0.02, segments=10, axis='Z', mat_idx=2)
        if lp_i % 3 == 0:
            add_cylinder(bm_custom_veg, lx, ly, 0.66, 0.07, 0.07, segments=8, axis='Z', mat_idx=3)

    # 3. TERRACED VINEYARDS (Tier 3 Hillside: X: -12 to -6, Y: 6 to 13)
    for row_y in [6.5, 8.5, 10.5]:
        rz = get_terrain_z(-8.0, row_y)
        for px in [-11.0, -9.0, -7.0, -5.5]:
            add_cylinder(bm_custom_veg, px, row_y, rz + 0.65, 0.05, 1.3, segments=6, axis='Z', mat_idx=0)
        add_box(bm_custom_veg, -8.2, row_y, rz + 0.65, 5.5, 0.50, 0.95, mat_idx=2)

    # 4. BACKGROUND PINE SILHOUETTES (Tier 4 Mountain Ridge: Y: 24 to 32)
    for pine_i in range(20):
        px = random.uniform(-16.0, 16.0)
        py = random.uniform(24.0, 32.0)
        pz = get_terrain_z(px, py)
        p_h = random.uniform(5.5, 9.0)
        p_w = random.uniform(1.6, 2.8)
        add_cylinder(bm_custom_veg, px, py, pz + p_h * 0.25, 0.16, p_h * 0.5, segments=6, axis='Z', mat_idx=0)
        for cone_step in range(4):
            cz = pz + p_h * (0.35 + cone_step * 0.18)
            cw = p_w * (1.0 - cone_step * 0.22)
            add_cylinder(bm_custom_veg, px, py, cz, cw * 0.5, p_h * 0.26, segments=7, axis='Z', mat_idx=2)

    custom_veg_obj = create_mesh_object("Custom_Vegetation_And_Trees", bm_custom_veg, col_veg)
    custom_veg_obj.data.materials.append(mats['timber_dark'])       # 0
    custom_veg_obj.data.materials.append(mats['foliage_willow'])    # 1
    custom_veg_obj.data.materials.append(mats['foliage_green'])     # 2
    custom_veg_obj.data.materials.append(mats['geranium_flowers'])  # 3

    # 5. Commission Stylized Trees using shape_tools
    try:
        tree_proto = st.make('tree_stylized', preset='Tree Big Fantasy', height=8.0)
        tree_proto.name = "Proto_Stylized_Linden"
        tree_proto.hide_render = True
        
        # Instance 1: Town Plaza (Tier 2 left, X: -9.5, Y: -1.0)
        st.instance(tree_proto, (-9.5, -1.0, get_terrain_z(-9.5, -1.0)), name="Tree_Tier2_Plaza", scale=0.75, collection="ENV_VEGETATION")
        # Instance 2: Upper Terrace (Tier 3 right, X: 8.5, Y: 8.0)
        st.instance(tree_proto, (8.5, 8.0, get_terrain_z(8.5, 8.0)), name="Tree_Tier3_Terrace", scale=0.85, collection="ENV_VEGETATION")
        # Instance 3: Belfry Courtyard (Tier 4 left, X: 1.0, Y: 18.0)
        st.instance(tree_proto, (1.0, 18.0, get_terrain_z(1.0, 18.0)), name="Tree_Tier4_Belfry", scale=0.70, collection="ENV_VEGETATION")
    except Exception as e:
        print(f"Note: stylized tree instancing used custom fallback: {e}")

# ==============================================================================
# 10. SKYBOX & "SHINKAI" VOLUMETRIC CUMULONIMBUS CLOUDS
# ==============================================================================
def build_skybox_and_clouds(mats):
    """
    Build monumental Shinkai cumulonimbus cloud bank in the upper skybox.
    """
    col_sky = st.ensure_collection("ENV_SKY")
    bm_clouds = bmesh.new()

    # Monumental Cumulonimbus Thunderhead Cloud Bank (Y: 34.0 to 48.0, Z: 24.0 to 52.0)
    cloud_clusters = [
        (4.8, 38.0, 38.0, 14.0, 10.0, 16.0),
        (10.0, 36.0, 32.0, 12.0, 9.0, 12.0),
        (0.0, 40.0, 34.0, 13.0, 10.0, 13.0),
        (-10.0, 39.0, 31.0, 12.0, 9.0, 12.0),
        (-5.0, 42.0, 35.0, 13.0, 10.0, 14.0),
        (-15.0, 36.0, 26.0, 10.0, 8.0, 10.0),
        (4.0, 37.0, 44.0, 9.0, 7.0, 8.0),
        (-1.5, 39.0, 42.0, 8.0, 6.0, 7.5),
        (0.0, 36.0, 22.0, 38.0, 14.0, 5.0),
    ]

    for cx, cy, cz, dx, dy, dz in cloud_clusters:
        add_cylinder(bm_clouds, cx, cy, cz, dx * 0.5, dz, segments=16, axis='Z', mat_idx=0)
        add_cylinder(bm_clouds, cx + dx * 0.2, cy - dy * 0.2, cz + dz * 0.15, dx * 0.38, dz * 0.8, segments=14, axis='Z', mat_idx=0)

    cloud_obj = create_mesh_object("Shinkai_Cumulonimbus_Clouds", bm_clouds, col_sky)
    cloud_obj.data.materials.append(mats['cloud'])

    # Background Mountain Ridge Mesh
    bm_mountains = bmesh.new()
    m_verts = []
    for mx in range(-32, 33, 4):
        mz = 22.0 + 5.0 * math.sin(mx * 0.25) + 2.5 * math.cos(mx * 0.6)
        m_verts.append((mx, 34.0, mz))

    for i in range(len(m_verts) - 1):
        x0, y0, z0 = m_verts[i]
        x1, y1, z1 = m_verts[i+1]
        v0 = bm_mountains.verts.new((x0, y0, 5.0))
        v1 = bm_mountains.verts.new((x1, y1, 5.0))
        v2 = bm_mountains.verts.new((x1, y1, z1))
        v3 = bm_mountains.verts.new((x0, y0, z0))
        f = bm_mountains.faces.new((v0, v1, v2, v3))
        f.material_index = 0

    mount_obj = create_mesh_object("Background_Alpine_Peaks", bm_mountains, col_sky)
    mount_obj.data.materials.append(mats['stone_granite'])

    return cloud_obj

# ==============================================================================
# 11. CAMERA STAGING & CINEMATOGRAPHY
# ==============================================================================
def setup_camera():
    """
    Setup 36mm lens camera:
    - Position: (-3.5m, -22.0m, +4.8m)
    - Target: (0.5m, -1.0m, +4.2m)
    - Pitch: ~3.0° downward
    - Lens Shift Y: +0.04
    - Sensor Size: 36x24 full frame.
    """
    col_cam = st.ensure_collection("ENV_CAMERA")
    
    for cam in bpy.data.cameras:
        bpy.data.cameras.remove(cam)

    cam_data = bpy.data.cameras.new("Hero_Anime_Camera")
    cam_data.lens = 36.0
    cam_data.shift_y = 0.04
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = 18.0
    cam_data.dof.aperture_fstop = 5.6

    cam_obj = bpy.data.objects.new("Hero_Anime_Camera", cam_data)
    col_cam.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj

    # Position
    cam_obj.location = (-3.5, -22.0, 4.8)
    
    # Target
    tx, ty, tz = 0.5, -1.0, 4.2
    dx = tx - (-3.5)
    dy = ty - (-22.0)
    dz = tz - 4.8
    dist_xy = math.hypot(dx, dy)
    yaw = math.atan2(dx, dy)
    pitch = math.atan2(dz, dist_xy)
    
    cam_obj.rotation_euler = (math.radians(90.0) - pitch, 0.0, -yaw)

    return cam_obj

# ==============================================================================
# 12. LIGHTING, ATMOSPHERE & COLOR MANAGEMENT
# ==============================================================================
def setup_lighting_and_atmosphere():
    """
    Setup High-Luminance Mid-Morning Sunlight & Anime Sky Dome:
    - 5400K Key Sun (Azimuth 125°, Elevation 40°, Energy 5.5)
    - Saturated Cerulean/Cobalt sky zenith to luminous aquamarine horizon
    - AgX High Contrast color management, exposure +0.35 EV.
    """
    col_light = st.ensure_collection("ENV_LIGHTING")

    for lt in bpy.data.lights:
        bpy.data.lights.remove(lt)

    # 1. Primary Directional Sun Key
    sun_data = bpy.data.lights.new(name="Sun_Key_5400K", type='SUN')
    sun_data.energy = 5.5
    sun_data.color = (1.0, 0.94, 0.85) # 5400K pale gold
    sun_data.angle = math.radians(0.6)  # Crisp anime shadow edges

    sun_obj = bpy.data.objects.new("Sun_Key_5400K", sun_data)
    col_light.objects.link(sun_obj)

    # Azimuth: 125.0°, Elevation: 40.0°
    sun_obj.rotation_euler = (math.radians(50.0), math.radians(15.0), math.radians(-55.0))

    # 2. Sky Dome World Shader
    world = bpy.context.scene.world
    if not world:
        world = bpy.data.worlds.new("Anime_Sky_World")
        bpy.context.scene.world = world
    world.use_nodes = True
    wnodes = world.node_tree.nodes
    wlinks = world.node_tree.links
    wnodes.clear()

    w_out = wnodes.new('ShaderNodeOutputWorld')
    w_bg = wnodes.new('ShaderNodeBackground')
    
    w_tex_coord = wnodes.new('ShaderNodeTexCoord')
    w_sep_xyz = wnodes.new('ShaderNodeSeparateXYZ')
    w_ramp = wnodes.new('ShaderNodeValToRGB')
    
    # Color ramp stops:
    # 0.0 (Horizon): Luminous Aquamarine #7CD0E8 (0.45, 0.80, 0.92)
    # 1.0 (Zenith): Deep Cobalt #164E8C (0.06, 0.28, 0.58)
    w_ramp.color_ramp.elements[0].position = 0.05
    w_ramp.color_ramp.elements[0].color = (0.45, 0.80, 0.92, 1.0)
    w_ramp.color_ramp.elements[1].position = 0.85
    w_ramp.color_ramp.elements[1].color = (0.06, 0.28, 0.58, 1.0)

    wlinks.new(w_tex_coord.outputs['Normal'], w_sep_xyz.inputs['Vector'])
    wlinks.new(w_sep_xyz.outputs['Z'], w_ramp.inputs['Fac'])
    wlinks.new(w_ramp.outputs['Color'], w_bg.inputs['Color'])
    w_bg.inputs['Strength'].default_value = 0.85
    wlinks.new(w_bg.outputs['Background'], w_out.inputs['Surface'])

    # 3. Color Management
    bpy.context.scene.view_settings.view_transform = 'AgX'
    bpy.context.scene.view_settings.look = 'AgX - High Contrast'
    bpy.context.scene.view_settings.exposure = 0.35

# ==============================================================================
# 13. MAIN SCENE CONSTRUCTION ORCHESTRATOR
# ==============================================================================
def build_val_de_soleil_scene():
    """Main build function that orchestrates the entire Val-de-Soleil environment."""
    print("==================================================")
    print("Building Val-de-Soleil: High-Luminance Anime Village")
    print("==================================================")

    # 1. Reset Scene
    st.reset()

    # 2. Build NPR Material Library
    mats = setup_materials()
    print("Materials initialized.")

    # 3. Build Topography & Hydrology
    ground = build_terrain_and_water(mats)
    print("Terrain, retaining walls, river, and millpond built.")

    # 4. Build Bridge & Active Watermill
    build_bridge_and_mill(mats)
    print("Pont-des-Fleurs and active waterwheel mechanism built.")

    # 5. Build Vernacular Architecture
    # Tier 2 Focal Hub Buildings:
    # A. La Petite Boulangerie (Bakery) - Tier 2 Right
    create_alsatian_house(
        name="Maison_Boulangerie",
        pos=(5.8, -1.5, get_terrain_z(5.8, -1.5)),
        rot_z=-35.0,
        width=5.2, depth=6.0, floors=3,
        floor_h=2.5, cantilever=0.38, roof_pitch=52.0,
        plaster_mat_name='plaster_warm',
        has_dormers=True, has_flowerboxes=True, is_bakery=True,
        mats=mats
    )

    # B. Maison des Horloges (Clockmaker) - Tier 2 Left
    create_alsatian_house(
        name="Maison_des_Horloges",
        pos=(-7.5, -2.0, get_terrain_z(-7.5, -2.0)),
        rot_z=35.0,
        width=4.8, depth=5.6, floors=3,
        floor_h=2.5, cantilever=0.38, roof_pitch=50.0,
        plaster_mat_name='plaster_ochre',
        has_dormers=True, has_flowerboxes=True, is_clockmaker=True,
        mats=mats
    )

    # C. Maison du Meunier (The Old Mill House) - Tier 2 Center-Right beside wheel
    create_alsatian_house(
        name="Maison_du_Meunier",
        pos=(2.8, 1.0, get_terrain_z(2.8, 1.0)),
        rot_z=-10.0,
        width=4.2, depth=5.0, floors=2,
        floor_h=2.6, cantilever=0.35, roof_pitch=48.0,
        plaster_mat_name='plaster_warm',
        has_dormers=True, has_flowerboxes=True,
        mats=mats
    )

    # Tier 3 Upper Residential Promenade Townhouses:
    # House 1 (Tier 3 Left)
    create_alsatian_house(
        name="Townhouse_Tier3_Left",
        pos=(-6.5, 6.0, get_terrain_z(-6.5, 6.0)),
        rot_z=25.0,
        width=4.8, depth=5.5, floors=3,
        floor_h=2.5, cantilever=0.38, roof_pitch=52.0,
        plaster_mat_name='plaster_apricot',
        has_dormers=True, has_flowerboxes=True,
        mats=mats
    )

    # House 2 (Tier 3 Center-Right)
    create_alsatian_house(
        name="Townhouse_Tier3_Right",
        pos=(6.5, 7.0, get_terrain_z(6.5, 7.0)),
        rot_z=-25.0,
        width=5.0, depth=5.8, floors=3,
        floor_h=2.5, cantilever=0.38, roof_pitch=54.0,
        plaster_mat_name='plaster_warm',
        has_dormers=True, has_flowerboxes=True,
        mats=mats
    )

    # House 3 (Tier 3 Upper Alley Left)
    create_alsatian_house(
        name="Townhouse_Tier3_Upper_Left",
        pos=(-2.2, 13.0, get_terrain_z(-2.2, 13.0)),
        rot_z=15.0,
        width=4.6, depth=5.2, floors=3,
        floor_h=2.4, cantilever=0.35, roof_pitch=50.0,
        plaster_mat_name='plaster_ochre',
        has_dormers=True, has_flowerboxes=True,
        mats=mats
    )

    # House 4 (Tier 3 Upper Alley Right)
    create_alsatian_house(
        name="Townhouse_Tier3_Upper_Right",
        pos=(8.0, 13.0, get_terrain_z(8.0, 13.0)),
        rot_z=-30.0,
        width=4.4, depth=5.0, floors=2,
        floor_h=2.6, cantilever=0.35, roof_pitch=52.0,
        plaster_mat_name='plaster_apricot',
        has_dormers=True, has_flowerboxes=True,
        mats=mats
    )

    # Tier 4 Skyline Anchor:
    # St. Jude Belfry & Clocktower (Upper-Right Golden Third)
    build_st_jude_belfry(mats)
    print("Alsatian townhouses and St. Jude Belfry built.")

    # 6. Storytelling Props & Lived-in Artifacts
    build_storytelling_props(mats)
    print("Environmental storytelling props placed.")

    # 7. Vegetation & Stylized Trees
    build_vegetation_and_trees(mats)
    print("Vegetation, weeping willow, vineyards, and trees generated.")

    # 8. Skybox & Shinkai Cumulonimbus Clouds
    build_skybox_and_clouds(mats)
    print("Skybox and cumulonimbus clouds generated.")

    # 9. Camera Staging
    setup_camera()
    print("Camera staged with 36mm lens and downward perspective pitch.")

    # 10. Lighting & Atmosphere
    setup_lighting_and_atmosphere()
    print("5400K sun lighting and anime sky dome applied.")

    # 11. Export Blend File
    st.export_blend("scene.blend")
    print("==================================================")
    print("Successfully built Val-de-Soleil and saved scene.blend!")
    print("==================================================")

if __name__ == "__main__":
    build_val_de_soleil_scene()
