"""
Val-de-Soleil: High-Luminance Anime-Style European Hillside Settlement
Comprehensive AAA-Quality Environment Builder for Blender 5.0
"""

import bpy
import bmesh
import math
import random
import os
from mathutils import Vector, Euler, Matrix
import shape_tools as st

# Set deterministic seed
random.seed(42)

# ==============================================================================
# 1. GROUND ELEVATION & TOPOGRAPHY AUTHORITY
# ==============================================================================
def get_terrain_z(x, y):
    """
    Single-source elevation authority.
    Stepped hillside rising from Tier 1 (Y: -18 to -8) to Tier 4 (Y: +18 to +32).
    """
    # Millpond basin (Tier 1 center/left)
    if -9.5 <= x <= 3.5 and -16.0 <= y <= -6.0:
        dist_to_center = math.hypot(x - (-3.0), y - (-11.0))
        return max(-0.5, -0.5 + 0.12 * dist_to_center)

    # Foreground Quay (Tier 1 left/front)
    if y < -7.0:
        base = 1.8 + 0.05 * (x + 8.0) + 0.04 * (y + 16.0)
        return max(1.4, min(3.5, base))

    # Tier 2 (Focal Hub: Y: -6.0 to +4.5)
    if y >= -6.0 and y < 4.5:
        # River canal cut
        if -1.0 <= x <= 2.2 and y < 1.5:
            return 2.4 + 0.35 * (y + 6.0)
        t = (y - (-6.0)) / 10.5
        base = 5.2 + t * 5.2 + 0.12 * x + 0.08 * math.sin(x * 0.5)
        return base

    # Tier 3 (Upper Promenade: Y: 4.5 to 18.0)
    if y >= 4.5 and y < 18.0:
        t = (y - 4.5) / 13.5
        base = 10.8 + t * 11.5 + 0.20 * x + 0.25 * math.cos(x * 0.4)
        return base

    # Tier 4 (Skyline Ridge & Belfry: Y: 18.0 to 36.0)
    t = (y - 18.0) / 18.0
    base = 22.5 + t * 15.0 + 0.30 * x + 0.4 * math.sin(x * 0.3)
    return base

# ==============================================================================
# 2. NPR ANIME MATERIAL LIBRARY (GHIBLI / SHINKAI PALETTE)
# ==============================================================================
def setup_materials():
    """Build all NPR anime-style materials with rich color ramps and shading response."""
    mats = {}

    def make_principled(name, color, roughness=0.5, specular=0.25, metallic=0.0, transmission=0.0, emission=None, ior=1.45):
        if name in bpy.data.materials:
            mat = bpy.data.materials[name]
        else:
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

    # 1. Terracotta Roof (Vibrant Burnt Orange #D95B32)
    mats['roof_terracotta'] = make_principled('MAT_Roof_Terracotta', (0.85, 0.36, 0.18, 1.0), roughness=0.62, specular=0.30)
    # 2. Terracotta Dark/Ridge (Raw Umber #B84724)
    mats['roof_terracotta_dark'] = make_principled('MAT_Roof_Terracotta_Dark', (0.72, 0.28, 0.14, 1.0), roughness=0.68, specular=0.25)
    # 3. Slate Roof (Dark Grey/Indigo #242B38)
    mats['roof_slate'] = make_principled('MAT_Roof_Slate', (0.14, 0.17, 0.22, 1.0), roughness=0.48, specular=0.40)
    # 4. Roasted Walnut Timbers (#3A2418)
    mats['timber_dark'] = make_principled('MAT_Timber_Dark', (0.23, 0.14, 0.09, 1.0), roughness=0.72, specular=0.18)
    # 5. Sun-Bleached Oak Timbers (#5E4334)
    mats['timber_light'] = make_principled('MAT_Timber_Light', (0.37, 0.26, 0.18, 1.0), roughness=0.78, specular=0.15)
    # 6. Warm Buttermilk Lime Plaster (#F8EED8)
    mats['plaster_warm'] = make_principled('MAT_Plaster_Warm', (0.97, 0.93, 0.84, 1.0), roughness=0.85, specular=0.10)
    # 7. Soft Ochre Plaster (#E8D3A8)
    mats['plaster_ochre'] = make_principled('MAT_Plaster_Ochre', (0.91, 0.82, 0.65, 1.0), roughness=0.85, specular=0.10)
    # 8. Soft Apricot Plaster (#F0D4BE)
    mats['plaster_apricot'] = make_principled('MAT_Plaster_Apricot', (0.94, 0.83, 0.74, 1.0), roughness=0.85, specular=0.10)
    # 9. River Granite Stone (#656A72)
    mats['stone_granite'] = make_principled('MAT_Stone_Granite', (0.40, 0.42, 0.45, 1.0), roughness=0.65, specular=0.30)
    # 10. Warm Sandstone Ashlar (#CBB588)
    mats['stone_sandstone'] = make_principled('MAT_Stone_Sandstone', (0.79, 0.71, 0.53, 1.0), roughness=0.68, specular=0.22)
    # 11. Cobblestone Pavement (#787268)
    mats['cobblestone'] = make_principled('MAT_Cobblestone', (0.47, 0.45, 0.41, 1.0), roughness=0.58, specular=0.28)
    # 12. Patinated Verdigris Copper Spire (#4FB59B)
    mats['copper_patina'] = make_principled('MAT_Copper_Patina', (0.31, 0.71, 0.61, 1.0), roughness=0.52, specular=0.45)
    # 13. Gilded Gold / Brass (#F0C03A)
    mats['gold'] = make_principled('MAT_Gold', (0.94, 0.75, 0.22, 1.0), roughness=0.22, specular=0.85, metallic=0.95)
    # 14. Alpine Water (Glacial Cyan #168596)
    mats['water'] = make_principled('MAT_Water', (0.08, 0.52, 0.59, 1.0), roughness=0.04, specular=0.92, transmission=0.88, ior=1.333)
    # 15. Aerated White Water Foam (#FFFFFF)
    mats['water_foam'] = make_principled('MAT_Water_Foam', (0.98, 0.99, 1.0, 1.0), roughness=0.88, specular=0.15, emission=(1.0, 1.0, 1.0, 1.0, 0.5))
    # 16. Glazed Window Glass (Sky Cerulean #6EA0C4)
    mats['window_glass'] = make_principled('MAT_Window_Glass', (0.43, 0.63, 0.77, 1.0), roughness=0.06, specular=0.85, transmission=0.72, ior=1.52)
    # 17. Vibrant Leaf Green (#3DA322)
    mats['foliage_green'] = make_principled('MAT_Foliage_Green', (0.24, 0.64, 0.14, 1.0), roughness=0.42, specular=0.38)
    # 18. Weeping Willow Lime Green (#94D432)
    mats['foliage_willow'] = make_principled('MAT_Foliage_Willow', (0.58, 0.83, 0.20, 1.0), roughness=0.38, specular=0.38)
    # 19. Wisteria Lilac/Purple Flowers (#9361C4)
    mats['wisteria_flowers'] = make_principled('MAT_Wisteria_Flowers', (0.58, 0.38, 0.77, 1.0), roughness=0.45, specular=0.28)
    # 20. Scarlet Geranium Flowers (#E01E35)
    mats['geranium_flowers'] = make_principled('MAT_Geranium_Flowers', (0.88, 0.12, 0.21, 1.0), roughness=0.42, specular=0.32)
    # 21. Sky Blue Shutters (#5B9BD5)
    mats['shutter_blue'] = make_principled('MAT_Shutter_Blue', (0.35, 0.60, 0.83, 1.0), roughness=0.65, specular=0.20)
    # 22. Sage Green Shutters (#6BAA64)
    mats['shutter_green'] = make_principled('MAT_Shutter_Green', (0.42, 0.66, 0.39, 1.0), roughness=0.65, specular=0.20)
    # 23. White Linen Laundry (#F5F5F7)
    mats['laundry_white'] = make_principled('MAT_Laundry_White', (0.96, 0.96, 0.97, 1.0), roughness=0.82, specular=0.12)
    # 24. Pastel Blue Linen Laundry (#7AB2E6)
    mats['laundry_blue'] = make_principled('MAT_Laundry_Blue', (0.48, 0.70, 0.90, 1.0), roughness=0.82, specular=0.12)
    # 25. Saffron Linen Laundry (#F5BC2C)
    mats['laundry_saffron'] = make_principled('MAT_Laundry_Saffron', (0.96, 0.74, 0.17, 1.0), roughness=0.82, specular=0.12)
    # 26. Vintage Sea-Green Bicycle Enamel (#32A89C)
    mats['bicycle_green'] = make_principled('MAT_Bicycle_Green', (0.20, 0.66, 0.61, 1.0), roughness=0.28, specular=0.65)
    # 27. Wicker Rattan (#CCA062)
    mats['wicker'] = make_principled('MAT_Wicker', (0.80, 0.63, 0.38, 1.0), roughness=0.75, specular=0.12)
    # 28. Crusty Baked Bread (#D48435)
    mats['bread'] = make_principled('MAT_Bread', (0.83, 0.52, 0.21, 1.0), roughness=0.72, specular=0.18)
    # 29. Terracotta Chimney Pot / Clay Flowerpot (#BA5530)
    mats['clay_pot'] = make_principled('MAT_Clay_Pot', (0.73, 0.33, 0.19, 1.0), roughness=0.72, specular=0.18)
    # 30. Striped Canvas Awning (Terracotta & Cream)
    mats['awning'] = make_principled('MAT_Awning_Striped', (0.90, 0.42, 0.24, 1.0), roughness=0.78, specular=0.15)
    # 31. Black Metal / Forged Iron (#1C1D21)
    mats['iron'] = make_principled('MAT_Iron', (0.11, 0.11, 0.13, 1.0), roughness=0.42, specular=0.55, metallic=0.90)
    # 32. Lush Grass Ground (#4AA024)
    mats['grass'] = make_principled('MAT_Grass', (0.29, 0.63, 0.14, 1.0), roughness=0.65, specular=0.25)
    # 33. Calico Cat Fur
    mats['cat_calico'] = make_principled('MAT_Cat_Calico', (0.88, 0.85, 0.80, 1.0), roughness=0.78, specular=0.12)
    # 34. Woodsmoke Plume
    mats['smoke'] = make_principled('MAT_Smoke', (0.96, 0.96, 0.98, 1.0), roughness=0.92, specular=0.0, transmission=0.65, emission=(0.96, 0.96, 0.98, 1.0, 0.4))
    # 35. Monumental Shinkai Cumulonimbus Cloud
    mats['cloud'] = make_principled('MAT_Cloud_Anime', (1.0, 0.98, 0.96, 1.0), roughness=0.92, specular=0.15, emission=(1.0, 0.98, 0.95, 1.0, 0.45))
    # 36. Dark Conifer Pine Green (#1E4F28)
    mats['pine_green'] = make_principled('MAT_Pine_Green', (0.12, 0.31, 0.16, 1.0), roughness=0.55, specular=0.25)

    return mats

# ==============================================================================
# 3. HELPER GEOMETRY UTILITIES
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
    """Add a box centered at (x, y, z) with dimensions (dx, dy, dz)."""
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
        bm.faces.new((verts[0], verts[3], verts[2], verts[1])), # bottom
        bm.faces.new((verts[4], verts[5], verts[6], verts[7])), # top
        bm.faces.new((verts[0], verts[1], verts[5], verts[4])), # front
        bm.faces.new((verts[2], verts[3], verts[7], verts[6])), # back
        bm.faces.new((verts[0], verts[4], verts[7], verts[3])), # left
        bm.faces.new((verts[1], verts[2], verts[6], verts[5])), # right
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

def add_sphere(bm, x, y, z, rx, ry, rz, seg_u=12, seg_v=8, mat_idx=0):
    """Add an ellipsoid sphere at (x, y, z) with radii (rx, ry, rz)."""
    grid = []
    for iv in range(seg_v + 1):
        v_frac = iv / seg_v
        phi = math.pi * (v_frac - 0.5)
        cos_p = math.cos(phi)
        sin_p = math.sin(phi)
        row = []
        for iu in range(seg_u):
            u_frac = iu / seg_u
            theta = 2.0 * math.pi * u_frac
            vx = x + rx * cos_p * math.cos(theta)
            vy = y + ry * cos_p * math.sin(theta)
            vz = z + rz * sin_p
            row.append(bm.verts.new((vx, vy, vz)))
        grid.append(row)

    for iv in range(seg_v):
        for iu in range(seg_u):
            nu = (iu + 1) % seg_u
            v0 = grid[iv][iu]
            v1 = grid[iv][nu]
            v2 = grid[iv+1][nu]
            v3 = grid[iv+1][iu]
            if iv == 0:
                f = bm.faces.new((v0, v2, v3))
            elif iv == seg_v - 1:
                f = bm.faces.new((v0, v1, v2))
            else:
                f = bm.faces.new((v0, v1, v2, v3))
            f.material_index = mat_idx

print("Helper utilities ready.")

# ==============================================================================
# 4. TERRAIN, HYDRAULICS & RETAINING WALLS
# ==============================================================================
def build_terrain_and_water(mats):
    """Build multi-tiered terraced hillside, cobblestone promenade, river channel, and lower millpond."""
    col_terrain = st.ensure_collection("ENV_TERRAIN")
    col_water = st.ensure_collection("ENV_WATER")

    # 1. Terraced Ground Grid
    bm_ground = bmesh.new()
    grid_res_x = 80
    grid_res_y = 90
    min_x, max_x = -26.0, 26.0
    min_y, max_y = -22.0, 38.0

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
            
            if avg_y < -7.0 and avg_z > 0.8:
                f.material_index = 0 # Cobblestone for quay
            elif -6.0 <= avg_y <= 4.5 and abs(avg_x) < 8.5:
                f.material_index = 0 # Cobblestone for Tier 2 plaza
            elif 4.5 <= avg_y <= 18.0 and abs(avg_x) < 4.0:
                f.material_index = 0 # Cobblestone for Tier 3 alley
            elif avg_z < 0.2:
                f.material_index = 1 # Granite / riverbed
            else:
                f.material_index = 2 # Lush Grass

    ground_obj = create_mesh_object("Alpine_Terrace_Ground", bm_ground, col_terrain)
    ground_obj.data.materials.append(mats['cobblestone'])
    ground_obj.data.materials.append(mats['stone_granite'])
    ground_obj.data.materials.append(mats['grass'])

    # 2. Cyclopean Dry-Stone Retaining Walls between Tiers
    bm_walls = bmesh.new()
    
    # Tier 1 to Tier 2 Retaining Wall (Y ≈ -6.2)
    for x in range(-16, 16, 2):
        if -2.2 <= x <= 2.8:
            continue # River gap
        add_box(bm_walls, x + 1.0, -6.2, 3.2, 2.05, 0.85, 4.0, mat_idx=0)
        # Beveled Coping Stones
        add_box(bm_walls, x + 1.0, -6.2, 5.3, 2.15, 0.95, 0.28, mat_idx=1)

    # Tier 2 to Tier 3 Retaining Wall (Y ≈ 4.6)
    for x in range(-14, 15, 2):
        if -1.2 <= x <= 2.2:
            continue # Street gap
        add_box(bm_walls, x + 1.0, 4.6, 8.4, 2.05, 0.85, 4.5, mat_idx=0)
        add_box(bm_walls, x + 1.0, 4.6, 10.7, 2.15, 0.95, 0.28, mat_idx=1)

    # Tier 3 to Tier 4 Retaining Wall (Y ≈ 17.6)
    for x in range(-12, 14, 2):
        if 1.5 <= x <= 3.8:
            continue # Belfry steps gap
        add_box(bm_walls, x + 1.0, 17.6, 19.8, 2.05, 0.85, 5.2, mat_idx=0)
        add_box(bm_walls, x + 1.0, 17.6, 22.5, 2.15, 0.95, 0.28, mat_idx=1)

    # S-Curve Stepped Stone Alleyway Stairs (Tier 1 to Tier 2)
    for step_i in range(12):
        sy = -9.5 + step_i * 0.35
        sz = 2.0 + step_i * 0.28
        add_box(bm_walls, -6.5, sy, sz, 2.2, 0.40, 0.30, mat_idx=1)

    # Stepped Stone Alleyway Stairs (Tier 2 to Tier 3)
    for step_i in range(18):
        sy = -2.2 + step_i * 0.40
        sz = 5.6 + step_i * 0.32
        add_box(bm_walls, -0.2 + math.sin(step_i * 0.3) * 0.4, sy, sz, 2.4, 0.45, 0.35, mat_idx=1)

    # Stepped Stone Alleyway Stairs (Tier 3 to Tier 4 Belfry)
    for step_i in range(24):
        sy = 5.8 + step_i * 0.50
        sz = 11.2 + step_i * 0.48
        add_box(bm_walls, 2.8 + math.cos(step_i * 0.25) * 0.5, sy, sz, 2.2, 0.55, 0.50, mat_idx=1)

    wall_obj = create_mesh_object("Stone_Retaining_Walls", bm_walls, col_terrain)
    wall_obj.data.materials.append(mats['stone_granite'])
    wall_obj.data.materials.append(mats['stone_sandstone'])

    # 3. Water System (Millpond, River Flow, Stepped Weirs, White Foam Rims)
    bm_water = bmesh.new()
    # Lower Millpond Surface (Z = 0.55)
    p_verts = [
        bm_water.verts.new((-12.0, -18.0, 0.55)),
        bm_water.verts.new((5.0, -18.0, 0.55)),
        bm_water.verts.new((5.0, -5.5, 0.55)),
        bm_water.verts.new((-12.0, -5.5, 0.55)),
    ]
    f_pond = bm_water.faces.new(p_verts)
    f_pond.material_index = 0

    # Upper Millrace River Surface (Tier 2: Y = -5.5 to 5.0, Z = 5.2 to 10.8)
    r_verts = [
        bm_water.verts.new((-1.0, -5.5, 5.2)),
        bm_water.verts.new((1.6, -5.5, 5.2)),
        bm_water.verts.new((1.6, 5.2, 10.8)),
        bm_water.verts.new((-1.0, 5.2, 10.8)),
    ]
    f_river = bm_water.faces.new(r_verts)
    f_river.material_index = 0

    # Stepped Cascade Weir 1 (Y: -5.5 to -6.4, Z: 5.2 down to 2.8)
    w1_verts = [
        bm_water.verts.new((-1.0, -5.5, 5.2)),
        bm_water.verts.new((1.6, -5.5, 5.2)),
        bm_water.verts.new((1.7, -6.4, 2.8)),
        bm_water.verts.new((-1.1, -6.4, 2.8)),
    ]
    f_w1 = bm_water.faces.new(w1_verts)
    f_w1.material_index = 1 # Foam

    # Stepped Cascade Weir 2 (Y: -6.4 to -7.5, Z: 2.8 down to 0.58)
    w2_verts = [
        bm_water.verts.new((-1.1, -6.4, 2.8)),
        bm_water.verts.new((1.7, -6.4, 2.8)),
        bm_water.verts.new((2.0, -7.6, 0.58)),
        bm_water.verts.new((-1.4, -7.6, 0.58)),
    ]
    f_w2 = bm_water.faces.new(w2_verts)
    f_w2.material_index = 1 # Foam

    # Waterwheel splash foam sheet (under wheel X: 2.2, Y: -0.5, Z: 5.15)
    add_box(bm_water, 2.2, -0.5, 5.18, 1.4, 1.8, 0.08, mat_idx=1)
    # Foam rim along pond weir basin
    add_box(bm_water, 0.3, -7.8, 0.60, 3.8, 1.4, 0.06, mat_idx=1)

    water_obj = create_mesh_object("Alpine_Water_Mesh", bm_water, col_water)
    water_obj.data.materials.append(mats['water'])
    water_obj.data.materials.append(mats['water_foam'])

    # 4. Riverbed Submerged Pebbles & Boulders
    bm_pebbles = bmesh.new()
    for _ in range(40):
        px = random.uniform(-9.0, 3.0)
        py = random.uniform(-15.0, -6.5)
        pz = random.uniform(-0.35, 0.35)
        pr = random.uniform(0.15, 0.40)
        add_cylinder(bm_pebbles, px, py, pz, pr, pr * 0.7, segments=8, axis='Z', mat_idx=0)
    pebbles_obj = create_mesh_object("Riverbed_Pebbles", bm_pebbles, col_terrain)
    pebbles_obj.data.materials.append(mats['stone_granite'])

    return ground_obj

# ==============================================================================
# 5. PONT-DES-FLEURS BRIDGE & ACTIVE WATERMILL INFRASTRUCTURE
# ==============================================================================
def build_bridge_and_mill(mats):
    """
    Tier 2 Focal Hub:
    - Pont-des-Fleurs (Double-arched cyclopean stone bridge draped in wisteria)
    - Active 2.8m diameter timber overshot waterwheel, flume trestles, sluice gate.
    """
    col_arch = st.ensure_collection("ENV_ARCHITECTURE")
    col_veg = st.ensure_collection("ENV_VEGETATION")

    # 1. PONT-DES-FLEURS (Double-Arched Stone Bridge)
    bm_bridge = bmesh.new()
    
    # Left Abutment (X: -5.2 to -3.0)
    add_box(bm_bridge, -4.2, -4.5, 3.4, 2.4, 3.2, 4.4, mat_idx=0)
    # Central Pier with pointed cutwater (X: 0.3, Y: -4.5)
    add_box(bm_bridge, 0.3, -4.5, 2.8, 1.4, 3.8, 4.8, mat_idx=0)
    # Right Abutment (X: 3.5 to 5.5)
    add_box(bm_bridge, 4.5, -4.5, 3.4, 2.2, 3.2, 4.4, mat_idx=0)

    # Bridge Deck (X: -5.4 to 5.6, Y: -4.5, Z: 5.6)
    add_box(bm_bridge, 0.1, -4.5, 5.6, 11.0, 2.8, 0.45, mat_idx=1)

    # Parapets (South facing camera, North back)
    # South Parapet
    add_box(bm_bridge, 0.1, -5.8, 6.35, 11.0, 0.35, 1.1, mat_idx=0)
    add_box(bm_bridge, 0.1, -5.8, 6.95, 11.2, 0.45, 0.16, mat_idx=1) # Coping stone
    # North Parapet
    add_box(bm_bridge, 0.1, -3.2, 6.35, 11.0, 0.35, 1.1, mat_idx=0)
    add_box(bm_bridge, 0.1, -3.2, 6.95, 11.2, 0.45, 0.16, mat_idx=1)

    # Double Arches (Arch 1: left span, Arch 2: right span)
    for arch_cx in [-1.7, 2.4]:
        arch_r = 1.45
        for seg in range(14):
            ang = math.pi * seg / 13
            vx = arch_cx + arch_r * math.cos(ang)
            vz = 4.1 + arch_r * math.sin(ang)
            add_box(bm_bridge, vx, -4.5, vz, 0.38, 3.0, 0.38, mat_idx=1)

    bridge_obj = create_mesh_object("Pont_des_Fleurs_Bridge", bm_bridge, col_arch)
    bridge_obj.data.materials.append(mats['stone_granite'])
    bridge_obj.data.materials.append(mats['stone_sandstone'])

    # Cascading Wisteria Flower Planters along Bridge Parapet
    bm_wisteria = bmesh.new()
    for fx in [-4.6, -3.4, -2.2, -0.9, 0.3, 1.5, 2.8, 4.0, 5.0]:
        # Green foliage mound on parapet
        add_sphere(bm_wisteria, fx, -6.0, 6.5, 0.45, 0.35, 0.35, seg_u=10, seg_v=6, mat_idx=0)
        # Hanging wisteria racemes (tapered drooping flower clusters)
        for cluster_i in range(3):
            dx = random.uniform(-0.28, 0.28)
            dy = random.uniform(-0.12, 0.12)
            hang_len = random.uniform(0.7, 1.5)
            # Drooping cluster
            add_cylinder(bm_wisteria, fx + dx, -6.15 + dy, 6.2 - hang_len * 0.5, 0.16, hang_len, segments=7, axis='Z', mat_idx=1)
            # Chartreuse leaf accent
            add_sphere(bm_wisteria, fx + dx * 0.7, -6.0 + dy, 6.35, 0.22, 0.18, 0.18, seg_u=8, seg_v=5, mat_idx=2)

    wisteria_obj = create_mesh_object("Bridge_Wisteria_Racemes", bm_wisteria, col_veg)
    wisteria_obj.data.materials.append(mats['foliage_green'])
    wisteria_obj.data.materials.append(mats['wisteria_flowers'])
    wisteria_obj.data.materials.append(mats['foliage_willow'])

    # 2. ACTIVE TIMBER WATERWHEEL & MILL MECHANISM
    # Waterwheel centered at (X: 2.2, Y: -0.5, Z: 6.4), 2.8m diameter, 1.2m width
    bm_wheel = bmesh.new()
    wheel_cx, wheel_cy, wheel_cz = 2.2, -0.5, 6.4
    wheel_r = 1.4  # 2.8m diameter
    wheel_w = 1.2  # 1.2m width

    # Central Axle Beam
    add_cylinder(bm_wheel, wheel_cx, wheel_cy, wheel_cz, 0.24, 2.2, segments=12, axis='Y', mat_idx=0)
    for ay in [-0.85, 0.85]:
        add_cylinder(bm_wheel, wheel_cx, wheel_cy + ay, wheel_cz, 0.28, 0.14, segments=12, axis='Y', mat_idx=2)

    # Double Outer Rim Wheels (Front & Back)
    num_paddles = 16
    for rim_y in [wheel_cy - wheel_w * 0.5, wheel_cy + wheel_w * 0.5]:
        # Radial timber spokes
        for spk_i in range(8):
            ang = 2.0 * math.pi * spk_i / 8
            spk_len = wheel_r - 0.15
            sx = wheel_cx + (spk_len * 0.5) * math.cos(ang)
            sz = wheel_cz + (spk_len * 0.5) * math.sin(ang)
            add_box(bm_wheel, sx, rim_y, sz, 0.09, 0.09, spk_len, mat_idx=0)
        # Circular outer rim segments
        for seg_i in range(num_paddles):
            ang = 2.0 * math.pi * seg_i / num_paddles
            rx = wheel_cx + wheel_r * math.cos(ang)
            rz = wheel_cz + wheel_r * math.sin(ang)
            add_box(bm_wheel, rx, rim_y, rz, 0.14, 0.09, 0.58, mat_idx=0)
            add_box(bm_wheel, rx, rim_y, rz, 0.16, 0.10, 0.14, mat_idx=2)

    # 16 Radial Timber Paddles & Buckets
    for pad_i in range(num_paddles):
        ang = 2.0 * math.pi * pad_i / num_paddles
        px = wheel_cx + (wheel_r - 0.25) * math.cos(ang)
        pz = wheel_cz + (wheel_r - 0.25) * math.sin(ang)
        add_box(bm_wheel, px, wheel_cy, pz, 0.07, wheel_w - 0.04, 0.48, mat_idx=1)

    # Raised Wooden Flume (Bief) on Trestle Supports
    for flume_step in range(8):
        fy = 5.0 - flume_step * 0.68
        fz = 10.8 - flume_step * 0.44
        add_box(bm_wheel, wheel_cx, fy, fz, 1.15, 0.72, 0.09, mat_idx=1)
        add_box(bm_wheel, wheel_cx - 0.55, fy, fz + 0.28, 0.09, 0.72, 0.55, mat_idx=0)
        add_box(bm_wheel, wheel_cx + 0.55, fy, fz + 0.28, 0.09, 0.72, 0.55, mat_idx=0)
        if flume_step in [2, 5, 7]:
            ground_z = get_terrain_z(wheel_cx, fy)
            leg_h = (fz - ground_z)
            add_box(bm_wheel, wheel_cx - 0.45, fy, ground_z + leg_h * 0.5, 0.15, 0.15, leg_h, mat_idx=0)
            add_box(bm_wheel, wheel_cx + 0.45, fy, ground_z + leg_h * 0.5, 0.15, 0.15, leg_h, mat_idx=0)
            add_box(bm_wheel, wheel_cx, fy, ground_z + leg_h * 0.5, 0.95, 0.09, 0.09, mat_idx=1)

    # Sluice Gate Mechanism
    add_box(bm_wheel, wheel_cx, 3.8, 10.2, 1.25, 0.14, 1.9, mat_idx=0)
    add_cylinder(bm_wheel, wheel_cx, 3.8, 11.2, 0.07, 1.3, segments=8, axis='Z', mat_idx=2)
    add_cylinder(bm_wheel, wheel_cx, 3.74, 11.6, 0.35, 0.07, segments=12, axis='Y', mat_idx=2)

    wheel_obj = create_mesh_object("Mill_Waterwheel_Mechanism", bm_wheel, col_arch)
    wheel_obj.data.materials.append(mats['timber_dark'])
    wheel_obj.data.materials.append(mats['timber_light'])
    wheel_obj.data.materials.append(mats['iron'])

# ==============================================================================
# 6. ALSATIAN ARCHITECTURE & BELFRY TOWER BUILDER
# ==============================================================================
def create_alsatian_house(name, pos, rot_z, width, depth, floors, floor_h=2.7,
                           cantilever=0.45, roof_pitch=52.0, plaster_mat_name='plaster_warm',
                           shutter_mat_name='shutter_blue', has_dormers=True,
                           has_flowerboxes=True, is_bakery=False, is_clockmaker=False,
                           mats=None):
    """
    Procedurally construct an authentic Alsatian half-timbered townhouse.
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

    # 1. FOUNDATION SKIRT (extends 2.5m into terrain to guarantee NO floating)
    skirt_depth = 2.8
    b_box(0, 0, -skirt_depth * 0.5, width + 0.3, depth + 0.3, skirt_depth, mat_idx=0) # Granite Foundation

    # 2. GROUND FLOOR (Masonry Stone)
    g_height = floor_h
    b_box(0, 0, g_height * 0.5, width, depth, g_height, mat_idx=0) # Stone

    # Arched Wooden Main Entrance Door
    door_w, door_h = 1.2, 2.2
    b_box(0, -depth * 0.5 - 0.05, door_h * 0.5, door_w, 0.15, door_h, mat_idx=1) # Timber dark
    b_box(0, -depth * 0.5 - 0.12, door_h + 0.1, door_w + 0.4, 0.25, 0.22, mat_idx=2) # Stone Lintel
    b_box(0, -depth * 0.5 - 0.25, 0.12, door_w + 0.6, 0.55, 0.24, mat_idx=2) # Stone doorstep

    # Ground Floor Windows with Timber Shutters
    for win_x in [-width * 0.3, width * 0.3]:
        # Glass pane
        b_box(win_x, -depth * 0.5 - 0.04, 1.45, 0.85, 0.12, 1.2, mat_idx=3)
        # Timber mullion frame
        b_box(win_x, -depth * 0.5 - 0.08, 1.45, 0.95, 0.16, 0.08, mat_idx=1)
        b_box(win_x, -depth * 0.5 - 0.12, 0.82, 1.1, 0.25, 0.14, mat_idx=2) # Sill
        # Open Shutters (Left & Right)
        b_box(win_x - 0.62, -depth * 0.5 - 0.06, 1.45, 0.38, 0.08, 1.2, mat_idx=4) # Shutter Blue/Green
        b_box(win_x + 0.62, -depth * 0.5 - 0.06, 1.45, 0.38, 0.08, 1.2, mat_idx=4)

    # 3. UPPER STOREYS (Cantilevered Jetty & Half-Timber Framing)
    curr_z = g_height
    curr_w = width
    curr_d = depth

    for fl in range(1, floors):
        prev_w = curr_w
        prev_d = curr_d
        curr_w += cantilever * 0.8
        curr_d += cantilever * 0.8
        fl_z = curr_z

        # Cantilever Wooden Corbels supporting overhang
        for cb_i in range(5):
            cb_x = -prev_w * 0.45 + (prev_w * 0.9) * (cb_i / 4.0)
            b_box(cb_x, -prev_d * 0.5 - 0.22, fl_z - 0.2, 0.22, 0.48, 0.38, mat_idx=1)

        # Storey Infill Walls (Warm Plaster)
        b_box(0, 0, fl_z + floor_h * 0.5, curr_w - 0.06, curr_d - 0.06, floor_h, mat_idx=5) # Plaster

        # Half-Timber Framing (Posts, Girts, 45° Saint Andrew's Crosses)
        # Corner Posts
        for c_x in [-curr_w * 0.5, curr_w * 0.5]:
            for c_y in [-curr_d * 0.5, curr_d * 0.5]:
                b_box(c_x, c_y, fl_z + floor_h * 0.5, 0.20, 0.20, floor_h, mat_idx=1)
        
        # Horizontal Girts (Bottom, Mid, Top)
        b_box(0, -curr_d * 0.5 - 0.02, fl_z + 0.08, curr_w + 0.05, 0.16, 0.16, mat_idx=1)
        b_box(0, -curr_d * 0.5 - 0.02, fl_z + floor_h - 0.08, curr_w + 0.05, 0.16, 0.16, mat_idx=1)
        b_box(0, -curr_d * 0.5 - 0.02, fl_z + floor_h * 0.42, curr_w + 0.04, 0.14, 0.12, mat_idx=1)
        
        # Intermediate Vertical Studs & Diagonal Cross Braces
        for st_x in [-curr_w * 0.25, curr_w * 0.25]:
            b_box(st_x, -curr_d * 0.5 - 0.02, fl_z + floor_h * 0.5, 0.16, 0.16, floor_h, mat_idx=1)
            # Diagonal braces (Croix de Saint-André)
            b_box(st_x * 0.5, -curr_d * 0.5 - 0.03, fl_z + floor_h * 0.72, 0.12, 0.12, floor_h * 0.45, mat_idx=1)
            b_box(st_x * 0.5, -curr_d * 0.5 - 0.03, fl_z + floor_h * 0.22, 0.12, 0.12, floor_h * 0.45, mat_idx=1)

        # Upper Storey Casement Windows & Shutters
        for win_x in [-curr_w * 0.28, curr_w * 0.28]:
            win_center_z = fl_z + floor_h * 0.55
            # Glass
            b_box(win_x, -curr_d * 0.5 - 0.04, win_center_z, 0.90, 0.12, 1.25, mat_idx=3)
            # Timber frame & mullions
            b_box(win_x, -curr_d * 0.5 - 0.08, win_center_z, 1.02, 0.16, 1.35, mat_idx=1)
            # Shutters
            b_box(win_x - 0.65, -curr_d * 0.5 - 0.06, win_center_z, 0.38, 0.08, 1.25, mat_idx=4)
            b_box(win_x + 0.65, -curr_d * 0.5 - 0.06, win_center_z, 0.38, 0.08, 1.25, mat_idx=4)

            # Cedar Window Flower Box
            if has_flowerboxes:
                fb_z = fl_z + 0.42
                b_box(win_x, -curr_d * 0.5 - 0.26, fb_z, 1.15, 0.28, 0.24, mat_idx=1, target_bm=bm_props)
                # Green Foliage in box
                b_box(win_x, -curr_d * 0.5 - 0.26, fb_z + 0.18, 1.10, 0.25, 0.22, mat_idx=0, target_bm=bm_veg)
                # Scarlet Geranium Flowers spilling over
                for g_i in range(5):
                    gx = win_x - 0.42 + g_i * 0.21 + random.uniform(-0.04, 0.04)
                    add_sphere(bm_veg, *to_world(gx, -curr_d * 0.5 - 0.34, fb_z + 0.16), 0.10, 0.10, 0.12, seg_u=6, seg_v=4, mat_idx=1)

        curr_z += floor_h

    # 4. STEEP GABLE ROOF (50-55° Pitch) & DORMERS
    roof_h = (curr_w * 0.5) * math.tan(math.radians(roof_pitch))
    roof_z = curr_z
    
    # Roof Gable Infill (Plaster + Timbers)
    b_box(0, 0, roof_z + roof_h * 0.45, curr_w * 0.88, curr_d * 0.95, roof_h * 0.9, mat_idx=5)
    # Gable vertical king post and diagonal struts
    b_box(0, -curr_d * 0.5 - 0.02, roof_z + roof_h * 0.5, 0.18, 0.16, roof_h, mat_idx=1)
    b_box(-curr_w * 0.22, -curr_d * 0.5 - 0.02, roof_z + roof_h * 0.35, 0.14, 0.14, roof_h * 0.65, mat_idx=1)
    b_box(curr_w * 0.22, -curr_d * 0.5 - 0.02, roof_z + roof_h * 0.35, 0.14, 0.14, roof_h * 0.65, mat_idx=1)

    # Terracotta Roof Slabs with Overhangs and Eaves
    roof_overhang_eaves = 0.65
    roof_overhang_gable = 0.55
    total_roof_d = curr_d + roof_overhang_gable * 2.0

    # Left & Right Roof Slopes
    b_box(-curr_w * 0.28, 0, roof_z + roof_h * 0.5, curr_w * 0.68, total_roof_d, 0.22, mat_idx=6) # Roof Terracotta
    b_box(curr_w * 0.28, 0, roof_z + roof_h * 0.5, curr_w * 0.68, total_roof_d, 0.22, mat_idx=6)
    
    # Terracotta Ridge Cap Mortar
    b_box(0, 0, roof_z + roof_h + 0.10, 0.38, total_roof_d + 0.12, 0.18, mat_idx=7) # Terracotta Dark

    # Bargeboards & Eave Fascias (Timber)
    b_box(-curr_w * 0.58, 0, roof_z + 0.1, 0.15, total_roof_d, 0.35, mat_idx=1)
    b_box(curr_w * 0.58, 0, roof_z + 0.1, 0.15, total_roof_d, 0.35, mat_idx=1)

    # Gabled Dormer (Lucarne)
    if has_dormers:
        dm_z = roof_z + roof_h * 0.38
        dm_w, dm_d, dm_h = 1.2, 1.4, 1.3
        b_box(0, -curr_d * 0.35, dm_z, dm_w, dm_d, dm_h, mat_idx=5)
        b_box(0, -curr_d * 0.35 - dm_d * 0.5 - 0.02, dm_z, 0.80, 0.12, 0.85, mat_idx=3)
        b_box(0, -curr_d * 0.35, dm_z + dm_h * 0.5 + 0.18, dm_w + 0.35, dm_d + 0.35, 0.16, mat_idx=6)

    # Rendered Brick Chimney with Terracotta Pot
    chim_x = curr_w * 0.30
    chim_y = curr_d * 0.15
    chim_h = roof_h + 1.4
    b_box(chim_x, chim_y, roof_z + chim_h * 0.5, 0.80, 0.80, chim_h, mat_idx=0)
    # Fluted Terracotta Chimney Pot
    add_cylinder(bm_props, *to_world(chim_x, chim_y, roof_z + chim_h + 0.35), 0.22, 0.70, segments=10, axis='Z', mat_idx=6)

    # 5. SPECIAL STOREFRONT / ARTISAN ELEMENTS
    # A. Boulangerie (Bakery)
    if is_bakery:
        # Striped Canvas Awning over front
        b_box(0, -depth * 0.5 - 1.0, 2.75, width * 0.88, 1.5, 0.08, mat_idx=7, target_bm=bm_props)
        # Wooden display shelf beneath window
        b_box(width * 0.3, -depth * 0.5 - 0.38, 1.0, 1.5, 0.50, 0.08, mat_idx=1, target_bm=bm_props)
        # Rattan Baguette Baskets on display shelf
        for bsk_i in range(2):
            bx = width * 0.3 - 0.38 + bsk_i * 0.75
            b_box(bx, -depth * 0.5 - 0.38, 1.25, 0.38, 0.38, 0.32, mat_idx=8, target_bm=bm_props)
            # Baguettes
            for bg_i in range(3):
                b_box(bx + (bg_i - 1) * 0.09, -depth * 0.5 - 0.38, 1.45 + bg_i * 0.05, 0.08, 0.08, 0.58, mat_idx=9, target_bm=bm_props)

        # Outdoor Domed Clay Bake Oven beside building
        oven_x = width * 0.5 + 1.4
        oven_y = -0.5
        b_box(oven_x, oven_y, 0.6, 1.7, 1.7, 1.2, mat_idx=0, target_bm=bm_props)
        add_sphere(bm_props, *to_world(oven_x, oven_y, 1.45), 0.80, 0.80, 0.65, seg_u=12, seg_v=8, mat_idx=6)
        b_box(oven_x, oven_y - 0.84, 0.9, 0.65, 0.08, 0.55, mat_idx=10, target_bm=bm_props)

        # Stacked Split Birch Firewood Logs under lean-to
        wood_x = width * 0.5 + 1.4
        wood_y = 1.5
        b_box(wood_x, wood_y, 1.85, 1.6, 1.6, 0.08, mat_idx=1, target_bm=bm_props)
        for log_row in range(4):
            for log_col in range(4):
                lx = wood_x - 0.48 + log_col * 0.32
                lz = 0.22 + log_row * 0.26
                b_box(lx, wood_y, lz, 0.24, 1.15, 0.22, mat_idx=1, target_bm=bm_props)

        # Chalkboard Easel Menu Sign
        b_box(-width * 0.5 - 0.85, -depth * 0.5 - 0.55, 0.80, 0.70, 0.10, 1.2, mat_idx=1, target_bm=bm_props)
        b_box(-width * 0.5 - 0.85, -depth * 0.5 - 0.58, 0.85, 0.58, 0.04, 0.90, mat_idx=10, target_bm=bm_props)

        # Chimney Woodsmoke plume
        for smk_i in range(5):
            sz = roof_z + chim_h + 0.8 + smk_i * 0.75
            sx = chim_x + math.sin(smk_i * 0.8) * 0.35
            sy = chim_y + smk_i * 0.30
            sr = 0.35 + smk_i * 0.22
            add_sphere(bm_props, *to_world(sx, sy, sz), sr, sr, sr * 1.2, seg_u=8, seg_v=6, mat_idx=11)

    # B. Maison des Horloges (Clockmaker)
    if is_clockmaker:
        # Projecting Showcase Bay Window
        b_box(width * 0.3, -depth * 0.5 - 0.48, 1.5, 1.7, 0.85, 1.55, mat_idx=3, target_bm=bm_props)
        b_box(width * 0.3, -depth * 0.5 - 0.48, 1.5, 1.8, 0.90, 0.08, mat_idx=1, target_bm=bm_props)
        # Hanging Wrought-Iron Bracket with Brass Pendulum Clock Sign
        b_box(-width * 0.5 - 0.48, -depth * 0.5, 3.2, 0.85, 0.08, 0.48, mat_idx=10, target_bm=bm_props)
        add_cylinder(bm_props, *to_world(-width * 0.5 - 0.85, -depth * 0.5, 2.7), 0.35, 0.08, segments=16, axis='Y', mat_idx=12)

    # Create Main Building Mesh Object
    house_obj = create_mesh_object(name, bm, col_arch)
    house_obj.data.materials.append(mats['stone_granite'])          # 0
    house_obj.data.materials.append(mats['timber_dark'])             # 1
    house_obj.data.materials.append(mats['stone_sandstone'])         # 2
    house_obj.data.materials.append(mats['window_glass'])            # 3
    house_obj.data.materials.append(mats[shutter_mat_name])          # 4
    house_obj.data.materials.append(mats[plaster_mat_name])          # 5
    house_obj.data.materials.append(mats['roof_terracotta'])         # 6
    house_obj.data.materials.append(mats['roof_terracotta_dark'])    # 7

    if len(bm_props.verts) > 0:
        props_obj = create_mesh_object(f"{name}_Props", bm_props, col_props)
        props_obj.data.materials.append(mats['stone_granite'])          # 0
        props_obj.data.materials.append(mats['timber_dark'])             # 1
        props_obj.data.materials.append(mats['stone_sandstone'])         # 2
        props_obj.data.materials.append(mats['window_glass'])            # 3
        props_obj.data.materials.append(mats[shutter_mat_name])          # 4
        props_obj.data.materials.append(mats[plaster_mat_name])          # 5
        props_obj.data.materials.append(mats['clay_pot'])                # 6
        props_obj.data.materials.append(mats['awning'])                  # 7
        props_obj.data.materials.append(mats['wicker'])                  # 8
        props_obj.data.materials.append(mats['bread'])                   # 9
        props_obj.data.materials.append(mats['iron'])                    # 10
        props_obj.data.materials.append(mats['smoke'])                   # 11
        props_obj.data.materials.append(mats['gold'])                    # 12

    if len(bm_veg.verts) > 0:
        veg_obj = create_mesh_object(f"{name}_Flowers", bm_veg, col_veg)
        veg_obj.data.materials.append(mats['foliage_green'])             # 0
        veg_obj.data.materials.append(mats['geranium_flowers'])          # 1

    return house_obj

# ==============================================================================
# 7. ST. JUDE BELFRY & CLOCKTOWER (TIER 4 SKYLINE ANCHOR)
# ==============================================================================
def build_st_jude_belfry(mats):
    """
    Tier 4 Skyline Anchor:
    - Romanesque-Gothic clocktower from warm sandstone ashlar masonry (Z: 24m to 38m)
    - Octagonal timber belfry chamber with louvers
    - Oxidized copper turret spire (copper_patina)
    - Gilded rooster weathercock at apex
    - Large Roman numeral clock face with gold hands.
    """
    col_arch = st.ensure_collection("ENV_ARCHITECTURE")
    col_props = st.ensure_collection("ENV_PROPS")

    bm = bmesh.new()
    bm_props = bmesh.new()

    bx, by, bz = 6.2, 22.0, 24.0
    tower_w, tower_d = 5.4, 5.4
    tower_h = 13.5

    # 1. Foundation Skirt (extends 3m into hillside)
    add_box(bm, bx, by, bz - 1.5, tower_w + 0.5, tower_d + 0.5, 3.5, mat_idx=0)

    # 2. Main Sandstone Ashlar Tower Shaft
    add_box(bm, bx, by, bz + tower_h * 0.5, tower_w, tower_d, tower_h, mat_idx=0)

    # Decorative String Courses
    for mz in [bz + 4.8, bz + 9.2, bz + tower_h]:
        add_box(bm, bx, by, mz, tower_w + 0.40, tower_d + 0.40, 0.35, mat_idx=0)

    # 3. Octagonal Timber Belfry Chamber (Z: bz + tower_h to bz + tower_h + 4.6m)
    belfry_z = bz + tower_h
    belfry_h = 4.4
    add_box(bm, bx, by, belfry_z + belfry_h * 0.5, 4.6, 4.6, belfry_h, mat_idx=1)
    # Louvers (arched openings)
    for side_y in [-2.32, 2.32]:
        add_box(bm, bx, by + side_y, belfry_z + belfry_h * 0.5, 2.4, 0.18, 3.0, mat_idx=2)

    # 4. Patinated Copper Spire (Pyramid Spire)
    spire_base_z = belfry_z + belfry_h
    spire_h = 9.0
    add_box(bm, bx, by, spire_base_z + 0.22, 5.0, 5.0, 0.45, mat_idx=3)
    
    for sp_step in range(16):
        t = sp_step / 16.0
        step_z = spire_base_z + 0.45 + t * (spire_h - 0.45)
        step_w = 4.6 * (1.0 - t * 0.95)
        add_box(bm, bx, by, step_z, step_w, step_w, spire_h / 16.0 + 0.06, mat_idx=3)

    # 5. Gilded Rooster Weathercock & Finial at Apex (Z ≈ 38.0m)
    apex_z = spire_base_z + spire_h
    add_cylinder(bm_props, bx, by, apex_z + 0.35, 0.26, 0.55, segments=12, axis='Z', mat_idx=0)
    add_box(bm_props, bx, by, apex_z + 0.95, 0.75, 0.12, 0.60, mat_idx=0) # Rooster
    add_box(bm_props, bx, by, apex_z + 0.70, 0.95, 0.08, 0.08, mat_idx=0) # N-S
    add_box(bm_props, bx, by, apex_z + 0.70, 0.08, 0.95, 0.08, mat_idx=0) # E-W

    # 6. Large Roman Numeral Clock Face on Tower Facade
    clock_z = bz + 10.8
    clock_y = by - tower_d * 0.5 - 0.14
    add_cylinder(bm, bx, clock_y, clock_z, 1.5, 0.20, segments=24, axis='Y', mat_idx=0)
    add_cylinder(bm, bx, clock_y - 0.05, clock_z, 1.3, 0.12, segments=24, axis='Y', mat_idx=4)
    # Gold hands
    add_box(bm_props, bx - 0.28, clock_y - 0.14, clock_z + 0.28, 0.70, 0.04, 0.08, mat_idx=0)
    add_box(bm_props, bx + 0.32, clock_y - 0.14, clock_z + 0.42, 0.08, 0.04, 0.90, mat_idx=0)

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
# 8. ENVIRONMENTAL STORYTELLING PROPS
# ==============================================================================
def build_storytelling_props(mats):
    """Build detailed lived-in environment props."""
    col_props = st.ensure_collection("ENV_PROPS")
    bm = bmesh.new()

    # 1. VINTAGE SEA-GREEN DELIVERY BICYCLE (Tier 1 Foreground Quay)
    bx, by, bz = -7.2, -14.5, 1.82
    rot_bike = math.radians(24.0)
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

    # Wheels (Rubber & Iron)
    bike_cyl(-0.65, 0, 0.35, 0.35, 0.05, seg=16, axis='Y', mat_idx=1) # Rear
    bike_cyl(0.65, 0, 0.35, 0.35, 0.05, seg=16, axis='Y', mat_idx=1)  # Front
    bike_cyl(-0.65, 0, 0.35, 0.08, 0.08, seg=8, axis='Y', mat_idx=2)
    bike_cyl(0.65, 0, 0.35, 0.08, 0.08, seg=8, axis='Y', mat_idx=2)

    # Step-Through Frame (Sea-Green Enamel)
    bike_box(0.0, 0, 0.45, 0.75, 0.04, 0.04, mat_idx=0)
    bike_box(-0.35, 0, 0.48, 0.04, 0.04, 0.45, mat_idx=0)
    bike_box(0.48, 0, 0.62, 0.04, 0.04, 0.55, mat_idx=0)

    # Saddle (Brown Leather)
    bike_box(-0.38, 0, 0.76, 0.24, 0.18, 0.06, mat_idx=3)

    # Handlebars & Headlamp
    bike_box(0.52, 0, 0.92, 0.06, 0.48, 0.04, mat_idx=2)
    bike_cyl(0.58, 0, 0.88, 0.06, 0.08, seg=10, axis='X', mat_idx=2)

    # Wicker Basket
    bike_box(0.72, 0, 0.78, 0.35, 0.38, 0.28, mat_idx=4)
    # Baguettes
    for bg_i in range(3):
        bg_ang = -0.15 + bg_i * 0.15
        bike_box(0.72 + bg_ang, (bg_i - 1) * 0.09, 0.98 + bg_i * 0.04, 0.08, 0.08, 0.58, mat_idx=5)

    # Leaning Stone Pier
    add_box(bm, bx - 0.4, by + 0.35, bz + 0.45, 0.45, 0.45, 1.15, mat_idx=6)

    # 2. MOORED WOODEN RIVER PUNT (Tier 1 Lower Millpond)
    px, py, pz = -4.5, -11.0, 0.55
    punt_len, punt_w, punt_h = 3.2, 1.2, 0.45

    add_box(bm, px, py, pz - 0.1, punt_len * 0.85, punt_w * 0.8, 0.08, mat_idx=7)
    add_box(bm, px, py - punt_w * 0.45, pz + 0.1, punt_len, 0.08, punt_h, mat_idx=3)
    add_box(bm, px, py + punt_w * 0.45, pz + 0.1, punt_len, 0.08, punt_h, mat_idx=3)
    add_box(bm, px - punt_len * 0.48, py, pz + 0.12, 0.08, punt_w * 0.85, punt_h, mat_idx=3)
    add_box(bm, px + punt_len * 0.48, py, pz + 0.12, 0.08, punt_w * 0.85, punt_h, mat_idx=3)

    for seat_x in [-punt_len * 0.3, 0.0, punt_len * 0.3]:
        add_box(bm, px + seat_x, py, pz + 0.18, 0.28, punt_w * 0.88, 0.05, mat_idx=7)

    # Ash Wood Oars
    add_cylinder(bm, px - 0.3, py, pz + 0.32, 0.04, 2.2, segments=8, axis='Y', mat_idx=7)
    add_cylinder(bm, px + 0.3, py, pz + 0.32, 0.04, 2.2, segments=8, axis='Y', mat_idx=7)
    add_box(bm, px - 0.3, py - 1.0, pz + 0.32, 0.14, 0.45, 0.03, mat_idx=7)
    add_box(bm, px + 0.3, py + 1.0, pz + 0.32, 0.14, 0.45, 0.03, mat_idx=7)

    # Coiled Rope & Ring
    add_cylinder(bm, px - punt_len * 0.48 - 0.4, py - 0.8, pz + 0.05, 0.22, 0.08, segments=12, axis='Z', mat_idx=4)
    add_cylinder(bm, -6.0, -9.5, 1.2, 0.12, 0.04, segments=12, axis='X', mat_idx=1)

    # 3. SLEEPING CALICO CAT (Tier 2 Sunny Stone Ledge)
    cx, cy, cz = 4.8, 0.8, 8.45
    add_cylinder(bm, cx, cy, cz, 0.18, 0.14, segments=12, axis='Z', mat_idx=8)
    add_cylinder(bm, cx + 0.14, cy - 0.08, cz + 0.04, 0.09, 0.12, segments=10, axis='Z', mat_idx=8)
    add_box(bm, cx + 0.18, cy - 0.14, cz + 0.12, 0.04, 0.04, 0.06, mat_idx=8)
    add_box(bm, cx + 0.12, cy - 0.14, cz + 0.12, 0.04, 0.04, 0.06, mat_idx=8)
    add_cylinder(bm, cx - 0.14, cy + 0.06, cz, 0.04, 0.22, segments=8, axis='X', mat_idx=8)

    # 4. BILLOWING LAUNDRY LINES (Tier 3 Upper Alley)
    # Rope
    add_cylinder(bm, 0.0, 10.0, 15.2, 0.015, 5.2, segments=6, axis='X', mat_idx=4)
    add_box(bm, -1.4, 10.0, 14.5, 1.1, 0.02, 1.3, mat_idx=9) # White
    add_box(bm, -0.1, 10.0, 14.65, 0.75, 0.02, 0.95, mat_idx=10) # Blue
    add_box(bm, 1.2, 10.0, 14.6, 0.85, 0.02, 1.05, mat_idx=11) # Saffron

    add_cylinder(bm, 1.0, 14.0, 18.8, 0.015, 4.8, segments=6, axis='X', mat_idx=4)
    add_box(bm, 0.0, 14.0, 18.2, 1.2, 0.02, 1.1, mat_idx=9)
    add_box(bm, 1.6, 14.0, 18.3, 0.9, 0.02, 0.9, mat_idx=10)

    # 5. GARLIC & CHILI STRINGS
    for gar_x in [3.8, 4.2, -4.5, -4.9]:
        add_cylinder(bm, gar_x, -1.8, 8.8, 0.06, 0.7, segments=6, axis='Z', mat_idx=9)
        add_cylinder(bm, gar_x + 0.15, -1.8, 8.8, 0.04, 0.6, segments=6, axis='Z', mat_idx=12)

    # 6. QUAY WATER PUMP & CAN
    add_cylinder(bm, -8.2, -13.5, 2.2, 0.12, 0.85, segments=10, axis='Z', mat_idx=1)
    add_box(bm, -8.2, -13.2, 2.4, 0.06, 0.35, 0.06, mat_idx=1)
    add_cylinder(bm, -8.0, -13.5, 2.0, 0.05, 0.3, segments=8, axis='X', mat_idx=1)
    add_cylinder(bm, -1.2, -4.2, 5.6, 0.12, 0.28, segments=10, axis='Z', mat_idx=13)

    # 7. BARRELS & CRATES
    for bx, by, bz in [(-6.2, -2.8, 6.0), (-6.2, -2.0, 6.0), (3.2, 6.2, 11.8), (3.2, 7.0, 11.8)]:
        add_cylinder(bm, bx, by, bz + 0.45, 0.38, 0.85, segments=12, axis='Z', mat_idx=3)
        add_cylinder(bm, bx, by, bz + 0.25, 0.40, 0.06, segments=12, axis='Z', mat_idx=1)
        add_cylinder(bm, bx, by, bz + 0.65, 0.40, 0.06, segments=12, axis='Z', mat_idx=1)

    for cx, cy, cz in [(-7.2, -1.5, 6.0), (4.5, 5.5, 11.5), (4.5, 5.5, 12.0)]:
        add_box(bm, cx, cy, cz + 0.25, 0.65, 0.55, 0.45, mat_idx=7)

    # Benches
    for bx, by, bz, rot_b in [(-8.0, -11.0, 2.0, 30.0), (2.5, -4.5, 5.8, -15.0), (-2.0, 6.5, 11.5, 45.0)]:
        rad_b = math.radians(rot_b)
        cb, sb = math.cos(rad_b), math.sin(rad_b)
        add_box(bm, bx, by, bz + 0.45, 1.4, 0.45, 0.08, mat_idx=3)
        add_box(bm, bx, by - 0.2, bz + 0.8, 1.4, 0.08, 0.45, mat_idx=3)
        add_box(bm, bx - 0.55, by, bz + 0.22, 0.1, 0.4, 0.44, mat_idx=1)
        add_box(bm, bx + 0.55, by, bz + 0.22, 0.1, 0.4, 0.44, mat_idx=1)

    # Flowerpots
    for pot_i, (px, py, pz) in enumerate([(-1.4, -3.8, 5.6), (-1.4, -3.2, 6.0), (1.5, 7.5, 12.8), (1.5, 8.2, 13.4)]):
        add_cylinder(bm, px, py, pz + 0.18, 0.16, 0.32, segments=10, axis='Z', mat_idx=14)
        add_cylinder(bm, px, py, pz + 0.4, 0.18, 0.2, segments=8, axis='Z', mat_idx=15)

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
# 9. VEGETATION, LANDSCAPING & STYLIZED CANOPIES
# ==============================================================================
def build_vegetation_and_trees(mats):
    """Build weeping willow, water lilies, terraced vineyards, conifer pines, and Ghibli linden trees."""
    col_veg = st.ensure_collection("ENV_VEGETATION")
    bm_custom_veg = bmesh.new()

    # 1. WEEPING WILLOW (Tier 1 Foreground Left framing)
    wx, wy, wz = -10.8, -13.5, 1.8
    # Gnarled curved trunk
    add_cylinder(bm_custom_veg, wx, wy, wz + 1.2, 0.45, 2.4, segments=12, axis='Z', mat_idx=0)
    add_cylinder(bm_custom_veg, wx + 0.4, wy + 0.3, wz + 2.8, 0.35, 1.8, segments=10, axis='Z', mat_idx=0)
    add_cylinder(bm_custom_veg, wx + 0.8, wy + 0.6, wz + 3.8, 0.25, 1.4, segments=8, axis='Z', mat_idx=0)

    # Drooping Weeping Willow Leaf Clusters
    for w_i in range(18):
        ang = 2.0 * math.pi * w_i / 18
        rad = random.uniform(1.4, 2.6)
        lx = wx + 0.8 + rad * math.cos(ang)
        ly = wy + 0.6 + rad * math.sin(ang)
        top_z = wz + 4.4 + random.uniform(-0.4, 0.4)
        hang_h = random.uniform(2.2, 3.5)
        # Drooping leaf cylinder
        add_cylinder(bm_custom_veg, lx, ly, top_z - hang_h * 0.5, 0.38, hang_h, segments=7, axis='Z', mat_idx=1)

    # 2. WATER LILIES IN THE MILLPOND
    for lp_i in range(22):
        lx = random.uniform(-9.0, 2.0)
        ly = random.uniform(-15.5, -6.5)
        lr = random.uniform(0.18, 0.38)
        add_cylinder(bm_custom_veg, lx, ly, 0.57, lr, 0.02, segments=10, axis='Z', mat_idx=2)
        if lp_i % 3 == 0:
            add_cylinder(bm_custom_veg, lx, ly, 0.61, 0.08, 0.08, segments=8, axis='Z', mat_idx=3)

    # 3. TERRACED VINEYARDS (Tier 3 hillside)
    for row_y in [12.5, 14.5, 16.5]:
        rz = get_terrain_z(-6.0, row_y)
        for px in [-9.0, -7.0, -5.0, -3.5]:
            add_cylinder(bm_custom_veg, px, row_y, rz + 0.75, 0.06, 1.5, segments=6, axis='Z', mat_idx=0)
        add_box(bm_custom_veg, -6.2, row_y, rz + 0.75, 6.0, 0.55, 1.1, mat_idx=2)

    # 4. BACKGROUND PINES (Tier 4 ridge)
    for pine_i in range(32):
        px = random.uniform(-20.0, 20.0)
        py = random.uniform(26.0, 36.0)
        pz = get_terrain_z(px, py)
        p_h = random.uniform(7.0, 11.0)
        p_w = random.uniform(2.0, 3.5)
        # Trunk
        add_cylinder(bm_custom_veg, px, py, pz + p_h * 0.25, 0.20, p_h * 0.5, segments=6, axis='Z', mat_idx=0)
        # Conical segments
        for cone_step in range(4):
            cz = pz + p_h * (0.35 + cone_step * 0.18)
            cw = p_w * (1.0 - cone_step * 0.22)
            add_cylinder(bm_custom_veg, px, py, cz, cw * 0.5, p_h * 0.28, segments=7, axis='Z', mat_idx=4)

    custom_veg_obj = create_mesh_object("Custom_Vegetation_And_Trees", bm_custom_veg, col_veg)
    custom_veg_obj.data.materials.append(mats['timber_dark'])       # 0
    custom_veg_obj.data.materials.append(mats['foliage_willow'])    # 1
    custom_veg_obj.data.materials.append(mats['foliage_green'])     # 2
    custom_veg_obj.data.materials.append(mats['geranium_flowers'])  # 3
    custom_veg_obj.data.materials.append(mats['pine_green'])        # 4

    # 5. HIGH-QUALITY STYLIZED TREES USING shape_tools (st.make)
    try:
        # Town Plaza Linden (Tier 2 left, X: -8.5, Y: 1.5)
        t1 = st.make('tree_stylized', preset='Tree Big Fantasy', height=10.0)
        t1.name = "Tree_Tier2_Plaza"
        t1.location = (-8.5, 1.5, get_terrain_z(-8.5, 1.5))
        col_veg.objects.link(t1)
        
        # Upper Terrace (Tier 3 right, X: 6.5, Y: 12.0)
        t2 = st.make('tree_stylized', preset='Tree Fantasy Mid', height=8.5)
        t2.name = "Tree_Tier3_Terrace"
        t2.location = (6.5, 12.0, get_terrain_z(6.5, 12.0))
        col_veg.objects.link(t2)
        
        # Belfry Courtyard (Tier 4 left, X: 2.5, Y: 22.0)
        t3 = st.make('tree_stylized', preset='Birch', height=9.0)
        t3.name = "Tree_Tier4_Belfry"
        t3.location = (2.5, 22.0, get_terrain_z(2.5, 22.0))
        col_veg.objects.link(t3)
    except Exception as e:
        print(f"Note: Ghibli tree generation error: {e}")

# ==============================================================================
# 10. SKYBOX & "SHINKAI" VOLUMETRIC CUMULONIMBUS CLOUDS
# ==============================================================================
def build_skybox_and_clouds(mats):
    """Build Shinkai skybox mountains and volumetric clouds."""
    col_sky = st.ensure_collection("ENV_SKY")
    
    # Background Mountain Horizon
    bm_mountains = bmesh.new()
    m_verts = []
    for mx in range(-45, 46, 4):
        mz = 36.0 + 9.0 * math.sin(mx * 0.25) + 4.5 * math.cos(mx * 0.6)
        m_verts.append((mx, 42.0, mz))

    for i in range(len(m_verts) - 1):
        x0, y0, z0 = m_verts[i]
        x1, y1, z1 = m_verts[i+1]
        v0 = bm_mountains.verts.new((x0, y0, 10.0))
        v1 = bm_mountains.verts.new((x1, y1, 10.0))
        v2 = bm_mountains.verts.new((x1, y1, z1))
        v3 = bm_mountains.verts.new((x0, y0, z0))
        f = bm_mountains.faces.new((v0, v1, v2, v3))
        f.material_index = 0

    mount_obj = create_mesh_object("Background_Alpine_Peaks", bm_mountains, col_sky)
    mount_obj.data.materials.append(mats['stone_granite'])

    # Monumental Volumetric Cumulonimbus Cloud Banks (sculpted cloud hulls)
    bm_clouds = bmesh.new()
    cloud_clusters = [
        # Main Giant Tower behind St. Jude Belfry (Center-Right Golden Ratio)
        (7.0, 48.0, 48.0, 16.0, 12.0, 18.0),
        (13.0, 46.0, 42.0, 14.0, 10.0, 14.0),
        (0.0, 50.0, 44.0, 15.0, 11.0, 15.0),
        # Left Supporting Cloud Mass
        (-12.0, 48.0, 40.0, 14.0, 10.0, 13.0),
        (-6.0, 52.0, 45.0, 15.0, 12.0, 16.0),
        (-18.0, 46.0, 35.0, 12.0, 9.0, 11.0),
        # Towering Billowy Puffs
        (5.0, 47.0, 56.0, 10.0, 8.0, 9.0),
        (-2.0, 49.0, 54.0, 9.0, 7.0, 8.5),
        # Cloud base
        (0.0, 45.0, 30.0, 45.0, 18.0, 6.0),
    ]

    for cx, cy, cz, dx, dy, dz in cloud_clusters:
        # Build sphere ellipsoids for clouds
        add_sphere(bm_clouds, cx, cy, cz, dx * 0.5, dy * 0.5, dz * 0.5, seg_u=14, seg_v=10, mat_idx=0)

    cloud_obj = create_mesh_object("Shinkai_Cumulonimbus_Hulls", bm_clouds, col_sky)
    cloud_obj.data.materials.append(mats['cloud'])

    # Apply the volumetric cloud generator modifier for AAA quality volumetrics!
    try:
        st.make('cloud', obj=cloud_obj, density=3500.0, noise_displacement_scale=0.16)
        print("Volumetric cloud modifier applied.")
    except Exception as e:
        print(f"Note: Cloud modifier skipped (using fallback direct material): {e}")

    return cloud_obj

# ==============================================================================
# 11. CAMERA STAGING & LENS PRESETS
# ==============================================================================
def setup_camera():
    """
    Setup 38mm lens camera to reveal all vertical tiers and the clouds/sky.
    """
    col_cam = st.ensure_collection("ENV_CAMERA")
    
    # Remove existing cameras
    for cam in bpy.data.cameras:
        bpy.data.cameras.remove(cam)

    cam_data = bpy.data.cameras.new("Hero_Anime_Camera")
    cam_data.lens = 36.0
    cam_data.shift_y = 0.16
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    
    # Depth of Field
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = 18.5
    cam_data.dof.aperture_fstop = 5.6

    cam_obj = bpy.data.objects.new("Hero_Anime_Camera", cam_data)
    col_cam.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj

    # Position
    cam_obj.location = (-6.5, -24.0, 4.8)
    
    # Level horizon pitch 0.0°
    dx = 0.5 - (-6.5)
    dy = 2.0 - (-24.0)
    yaw = math.atan2(dx, dy)
    cam_obj.rotation_euler = (math.radians(90.0), 0.0, -yaw)

    return cam_obj

# ==============================================================================
# 12. LIGHTING, ATMOSPHERE & COLOR MANAGEMENT
# ==============================================================================
def setup_lighting_and_atmosphere():
    """
    Setup High-Luminance Mid-Morning Sunlight & Sky Dome.
    """
    col_light = st.ensure_collection("ENV_LIGHTING")

    # Remove existing lights
    for lt in bpy.data.lights:
        bpy.data.lights.remove(lt)

    # 1. Sun Light (5400K pale gold key)
    sun_data = bpy.data.lights.new(name="Sun_Key_5400K", type='SUN')
    sun_data.energy = 6.2
    sun_data.color = (1.0, 0.95, 0.86)
    sun_data.angle = math.radians(0.8)

    sun_obj = bpy.data.objects.new("Sun_Key_5400K", sun_data)
    col_light.objects.link(sun_obj)

    # Azimuth 125°, Elevation 40°
    elev_rad = math.radians(40.0)
    azim_rad = math.radians(125.0)
    sun_obj.rotation_euler = (math.radians(90.0 - 40.0), math.radians(12.0), math.radians(125.0 - 180.0))

    # 2. Warm Ground Bounce Fill Light (Under-eave / courtyard bounce)
    bounce_data = bpy.data.lights.new(name="Ground_Bounce_Fill", type='SUN')
    bounce_data.energy = 1.0
    bounce_data.color = (0.88, 0.65, 0.45)
    bounce_obj = bpy.data.objects.new("Ground_Bounce_Fill", bounce_data)
    col_light.objects.link(bounce_obj)
    bounce_obj.rotation_euler = (math.radians(-45.0), 0.0, math.radians(45.0))

    # 3. Sky Dome World Shader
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
    
    # Zenith Cobalt #164E8C (0.086, 0.306, 0.549) to Horizon Aquamarine #7CD0E8 (0.486, 0.816, 0.910)
    w_tex_coord = wnodes.new('ShaderNodeTexCoord')
    w_sep_xyz = wnodes.new('ShaderNodeSeparateXYZ')
    w_ramp = wnodes.new('ShaderNodeValToRGB')
    
    w_ramp.color_ramp.elements[0].position = 0.1
    w_ramp.color_ramp.elements[0].color = (0.486, 0.816, 0.910, 1.0)
    w_ramp.color_ramp.elements[1].position = 0.8
    w_ramp.color_ramp.elements[1].color = (0.086, 0.306, 0.549, 1.0)

    wlinks.new(w_tex_coord.outputs['Normal'], w_sep_xyz.inputs['Vector'])
    wlinks.new(w_sep_xyz.outputs['Z'], w_ramp.inputs['Fac'])
    wlinks.new(w_ramp.outputs['Color'], w_bg.inputs['Color'])
    w_bg.inputs['Strength'].default_value = 1.6
    wlinks.new(w_bg.outputs['Background'], w_out.inputs['Surface'])

    # 4. Color Management (AgX High Contrast, +0.35 EV Exposure)
    bpy.context.scene.view_settings.view_transform = 'AgX'
    bpy.context.scene.view_settings.look = 'AgX - High Contrast'
    bpy.context.scene.view_settings.exposure = 0.35

# ==============================================================================
# 13. MAIN ORCHESTRATOR
# ==============================================================================
def build_scene():
    st.reset()

    # Materials
    mats = setup_materials()

    # Topography & Water
    build_terrain_and_water(mats)

    # Bridge & Mill wheel
    build_bridge_and_mill(mats)

    # Townhouses:
    # Bakery (Right Tier 2)
    create_alsatian_house(
        name="Maison_Boulangerie",
        pos=(7.5, -2.0, get_terrain_z(7.5, -2.0)),
        rot_z=-15.0,
        width=5.8, depth=6.8, floors=3,
        floor_h=2.7, cantilever=0.45, roof_pitch=52.0,
        plaster_mat_name='plaster_warm', shutter_mat_name='shutter_green',
        has_dormers=True, has_flowerboxes=True, is_bakery=True,
        mats=mats
    )

    # Clockmaker (Left Tier 2)
    create_alsatian_house(
        name="Maison_des_Horloges",
        pos=(-7.5, -2.0, get_terrain_z(-7.5, -2.0)),
        rot_z=20.0,
        width=5.4, depth=6.2, floors=3,
        floor_h=2.7, cantilever=0.45, roof_pitch=50.0,
        plaster_mat_name='plaster_ochre', shutter_mat_name='shutter_blue',
        has_dormers=True, has_flowerboxes=True, is_clockmaker=True,
        mats=mats
    )

    # Mill House (Center Tier 2)
    create_alsatian_house(
        name="Maison_du_Meunier",
        pos=(3.5, 0.5, get_terrain_z(3.5, 0.5)),
        rot_z=-5.0,
        width=4.8, depth=5.5, floors=2,
        floor_h=2.8, cantilever=0.4, roof_pitch=48.0,
        plaster_mat_name='plaster_warm', shutter_mat_name='shutter_green',
        has_dormers=True, has_flowerboxes=True,
        mats=mats
    )

    # Upper Promenade Townhouses:
    # Left Townhouse (Tier 3 Left)
    create_alsatian_house(
        name="Townhouse_Tier3_Left",
        pos=(-6.5, 8.5, get_terrain_z(-6.5, 8.5)),
        rot_z=25.0,
        width=5.2, depth=6.0, floors=3,
        floor_h=2.7, cantilever=0.45, roof_pitch=52.0,
        plaster_mat_name='plaster_apricot', shutter_mat_name='shutter_blue',
        has_dormers=True, has_flowerboxes=True,
        mats=mats
    )

    # Right Townhouse (Tier 3 Right)
    create_alsatian_house(
        name="Townhouse_Tier3_Right",
        pos=(6.5, 9.0, get_terrain_z(6.5, 9.0)),
        rot_z=-20.0,
        width=5.5, depth=6.4, floors=3,
        floor_h=2.7, cantilever=0.45, roof_pitch=54.0,
        plaster_mat_name='plaster_warm', shutter_mat_name='shutter_green',
        has_dormers=True, has_flowerboxes=True,
        mats=mats
    )

    # Upper Alley Townhouse (Tier 3 Center-Back)
    create_alsatian_house(
        name="Townhouse_Tier3_Upper",
        pos=(-2.0, 15.5, get_terrain_z(-2.0, 15.5)),
        rot_z=10.0,
        width=5.0, depth=5.8, floors=3,
        floor_h=2.6, cantilever=0.4, roof_pitch=50.0,
        plaster_mat_name='plaster_ochre', shutter_mat_name='shutter_blue',
        has_dormers=True, has_flowerboxes=True,
        mats=mats
    )

    # Belfry Tower (Tier 4 Skyline Anchor)
    build_st_jude_belfry(mats)

    # Storytelling Props
    build_storytelling_props(mats)

    # Vegetation
    build_vegetation_and_trees(mats)

    # Clouds & Skybox
    build_skybox_and_clouds(mats)

    # Camera Staging
    setup_camera()

    # Lighting
    setup_lighting_and_atmosphere()

    # Save
    st.export_blend("scene.blend")
    print("Scene build complete!")

if __name__ == "__main__":
    build_scene()
