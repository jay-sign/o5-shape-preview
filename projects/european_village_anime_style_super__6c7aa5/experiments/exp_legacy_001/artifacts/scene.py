"""
Val d'Orée-sur-l'Aube (The Golden Meadow Valley)
Production-grade Stylized Anime European Village 3D Environment in Blender 5.0
Visual Style: Studio Ghibli x Makoto Shinkai x Kyoto Animation
"""

import bpy
import bmesh
import math
import mathutils
from mathutils import Vector, Euler, Matrix
import random
import os
import shape_tools as st

# Set deterministic seed
random.seed(42)

def reset_scene():
    st.reset()
    # Ensure collections exist
    for col_name in [
        "ENV_TERRAIN",
        "ENV_WATER",
        "ENV_ARCHITECTURE",
        "ENV_VEGETATION",
        "ENV_PROPS",
        "ENV_ROCKS",
        "ENV_DETAILS",
        "ENV_VFX_LIFE",
        "ENV_LIGHTING",
        "ENV_CAMERAS"
    ]:
        st.ensure_collection(col_name)

# -------------------------------------------------------------------------
# 1. TOPOGRAPHY & TERRAIN MATHEMATICAL FOUNDATION
# -------------------------------------------------------------------------

def river_spline_dist(x, y):
    """
    Computes distance to river centerline and river progress t.
    River flows from (-35, 25) -> (-12, 6) -> (-2, -5) -> (15, -25) -> (35, -50).
    """
    # Approximate river centerline with a smooth cubic curve
    # y = f(x) or parametric
    pts = [
        Vector((-40.0, 30.0, 0.0)),
        Vector((-25.0, 18.0, 0.0)),
        Vector((-12.0, 6.0, 0.0)),
        Vector((-3.0, -4.0, 0.0)),   # Bridge location
        Vector((8.0, -16.0, 0.0)),
        Vector((22.0, -32.0, 0.0)),
        Vector((40.0, -55.0, 0.0))
    ]
    p = Vector((x, y, 0.0))
    min_dist = 999.0
    for i in range(len(pts) - 1):
        p1 = pts[i]
        p2 = pts[i+1]
        seg = p2 - p1
        seg_len_sq = seg.length_squared
        if seg_len_sq < 1e-5:
            continue
        t = max(0.0, min(1.0, (p - p1).dot(seg) / seg_len_sq))
        proj = p1 + seg * t
        d = (p - proj).length
        if d < min_dist:
            min_dist = d
    return min_dist

def path_spline_dist(x, y):
    """
    Computes distance to S-curve cart path centerline.
    Path comes from SW (-18, -25) -> passes near bridge (-3, -4) -> curves to NE village (12, 10) -> (25, 25).
    """
    pts = [
        Vector((-22.0, -28.0, 0.0)),
        Vector((-14.0, -18.0, 0.0)),
        Vector((-7.0, -10.0, 0.0)),
        Vector((-3.0, -4.0, 0.0)),    # Over bridge
        Vector((2.0, 2.0, 0.0)),
        Vector((8.0, 8.0, 0.0)),
        Vector((16.0, 14.0, 0.0)),
        Vector((24.0, 22.0, 0.0)),
        Vector((35.0, 32.0, 0.0))
    ]
    p = Vector((x, y, 0.0))
    min_dist = 999.0
    for i in range(len(pts) - 1):
        p1 = pts[i]
        p2 = pts[i+1]
        seg = p2 - p1
        seg_len_sq = seg.length_squared
        if seg_len_sq < 1e-5:
            continue
        t = max(0.0, min(1.0, (p - p1).dot(seg) / seg_len_sq))
        proj = p1 + seg * t
        d = (p - proj).length
        if d < min_dist:
            min_dist = d
    return min_dist

def get_terrain_elevation(x, y):
    """
    Unified elevation function for the entire landscape.
    Terraced subalpine valley dropping 5.8m from NE to SW with a carved river channel.
    """
    # 1. Base slope dropping from North-East (+5.0m) to South-West (0.0m)
    # Direction vector pointing NE:
    ne_coord = 0.5 * (x + y)
    base_elev = 0.08 * ne_coord + 0.001 * (ne_coord ** 2)
    
    # 2. Gentle rolling pastoral undulations
    macro_undulation = (
        1.1 * math.sin(x * 0.045 + 0.3) * math.cos(y * 0.04) +
        0.6 * math.sin(y * 0.08 - x * 0.03) +
        0.35 * math.sin((x + y) * 0.12)
    )
    
    # 3. Terraced steps on the North-East side
    if ne_coord > 5.0:
        step_val = (ne_coord - 5.0) / 7.0
        step_index = math.floor(step_val)
        frac = step_val - step_index
        # smoothstep terracing
        smooth_frac = frac * frac * (3.0 - 2.0 * frac)
        terrace_boost = (step_index * 1.2) + (smooth_frac * 0.3)
    else:
        terrace_boost = 0.0
        
    elev = base_elev + macro_undulation + terrace_boost + 0.8
    
    # 4. River channel carving
    r_dist = river_spline_dist(x, y)
    river_half_width = 4.2
    if r_dist < river_half_width:
        # Cosine bell carve down to riverbed (-1.4m to -1.8m below valley)
        carve_depth = 1.6 * (1.0 - (r_dist / river_half_width) ** 2)
        elev -= carve_depth
    elif r_dist < river_half_width + 3.0:
        # Riverbank transition
        t = (r_dist - river_half_width) / 3.0
        carve_depth = 0.4 * (1.0 - t) ** 2
        elev -= carve_depth
        
    # 5. Background mountain rise for distance depth
    dist_center = math.sqrt(x*x + y*y)
    if dist_center > 45.0:
        fade = (dist_center - 45.0) / 25.0
        elev += 8.0 * (fade ** 1.8)
        
    return elev

def get_water_z(x, y):
    """
    Water level elevation across the river channel.
    Falls gently from +0.6m in upper cascade to -0.65m downstream.
    """
    # Progress along river
    t = (x - y + 50.0) / 100.0
    t = max(0.0, min(1.0, t))
    return 0.5 * (1.0 - t) - 0.65 * t

# -------------------------------------------------------------------------
# 2. NPR SHADER & MATERIAL PIPELINE
# -------------------------------------------------------------------------

def create_shader_material(name, make_nodes_func):
    """Utility to build procedural node graph materials."""
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    make_nodes_func(nodes, links)
    return mat

def build_all_materials():
    """Builds all anime NPR materials with high-end color harmony."""
    
    # 1. M_Anime_Grass_Hero (Multi-stop gradient + subsurface transmission)
    def mat_grass_nodes(nodes, links):
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (600, 0)
        
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (250, 0)
        
        # Geometry position Z for blade gradient
        geom = nodes.new('ShaderNodeNewGeometry')
        geom.location = (-600, 100)
        
        sep = nodes.new('ShaderNodeSeparateXYZ')
        sep.location = (-400, 100)
        links.new(geom.outputs['Position'], sep.inputs['Vector'])
        
        ramp = nodes.new('ShaderNodeValToRGB')
        ramp.location = (-150, 100)
        ramp.color_ramp.elements[0].position = 0.0
        ramp.color_ramp.elements[0].color = (0.176, 0.290, 0.133, 1.0) # Deep olive moss
        
        el_mid = ramp.color_ramp.elements.new(0.45)
        el_mid.color = (0.35, 0.65, 0.18, 1.0) # Vibrant emerald
        
        el_tip = ramp.color_ramp.elements[1] # Existing second element
        el_tip.position = 1.0
        el_tip.color = (0.83, 0.88, 0.32, 1.0) # Chartreuse gold tip
        
        links.new(sep.outputs['Z'], ramp.inputs['Fac'])
        links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
        
        bsdf.inputs['Roughness'].default_value = 0.5
        bsdf.inputs['Subsurface Weight'].default_value = 0.4
        bsdf.inputs['Subsurface Radius'].default_value = (0.8, 0.9, 0.2)
        
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    
    create_shader_material("M_Anime_Grass_Hero", mat_grass_nodes)

    # 2. M_Anime_Flower_Poppy (Vermilion Red + Dark Center)
    def mat_poppy_nodes(nodes, links):
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (400, 0)
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (100, 0)
        bsdf.inputs['Base Color'].default_value = (0.91, 0.12, 0.18, 1.0) # Vermilion poppy
        bsdf.inputs['Roughness'].default_value = 0.45
        bsdf.inputs['Subsurface Weight'].default_value = 0.3
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    create_shader_material("M_Anime_Flower_Poppy", mat_poppy_nodes)

    # 3. M_Anime_Flower_Cornflower (Deep Cornflower Blue)
    def mat_cornflower_nodes(nodes, links):
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (400, 0)
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (100, 0)
        bsdf.inputs['Base Color'].default_value = (0.22, 0.48, 0.92, 1.0) # Cerulean Cornflower
        bsdf.inputs['Roughness'].default_value = 0.45
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    create_shader_material("M_Anime_Flower_Cornflower", mat_cornflower_nodes)

    # 4. M_Anime_Flower_Buttercup (Golden Buttercup)
    def mat_buttercup_nodes(nodes, links):
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (400, 0)
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (100, 0)
        bsdf.inputs['Base Color'].default_value = (1.0, 0.82, 0.12, 1.0) # Buttercup Gold
        bsdf.inputs['Roughness'].default_value = 0.35
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    create_shader_material("M_Anime_Flower_Buttercup", mat_buttercup_nodes)

    # 5. M_Anime_Flower_Iris (Yellow Flag Iris)
    def mat_iris_nodes(nodes, links):
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (400, 0)
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (100, 0)
        bsdf.inputs['Base Color'].default_value = (0.98, 0.78, 0.15, 1.0)
        bsdf.inputs['Roughness'].default_value = 0.4
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    create_shader_material("M_Anime_Flower_Iris", mat_iris_nodes)

    # 6. M_Anime_Water_Lily (Pure White / Pink-tinged Lily petals)
    def mat_lily_nodes(nodes, links):
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (400, 0)
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (100, 0)
        bsdf.inputs['Base Color'].default_value = (0.98, 0.92, 0.94, 1.0)
        bsdf.inputs['Roughness'].default_value = 0.3
        bsdf.inputs['Subsurface Weight'].default_value = 0.35
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    create_shader_material("M_Anime_Water_Lily", mat_lily_nodes)

    # 7. M_Anime_Lily_Pad (Glossy Emerald Pad)
    def mat_pad_nodes(nodes, links):
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (400, 0)
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (100, 0)
        bsdf.inputs['Base Color'].default_value = (0.16, 0.48, 0.22, 1.0)
        bsdf.inputs['Roughness'].default_value = 0.25
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    create_shader_material("M_Anime_Lily_Pad", mat_pad_nodes)

    # 8. M_Plaster_Kalkputz (Warm Lime-Washed Plaster)
    def mat_plaster_nodes(nodes, links):
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (500, 0)
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (200, 0)
        
        noise = nodes.new('ShaderNodeTexNoise')
        noise.location = (-300, 0)
        noise.inputs['Scale'].default_value = 12.0
        noise.inputs['Detail'].default_value = 4.0
        
        ramp = nodes.new('ShaderNodeValToRGB')
        ramp.location = (-50, 0)
        ramp.color_ramp.elements[0].position = 0.3
        ramp.color_ramp.elements[0].color = (0.95, 0.91, 0.84, 1.0) # Vanilla cream
        ramp.color_ramp.elements[1].position = 0.8
        ramp.color_ramp.elements[1].color = (0.98, 0.95, 0.89, 1.0) # Pure warm plaster
        
        links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
        links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
        bsdf.inputs['Roughness'].default_value = 0.85
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    create_shader_material("M_Plaster_Kalkputz", mat_plaster_nodes)

    # 9. M_Timber_HistoricOak (Dark weathered walnut oak)
    def mat_timber_nodes(nodes, links):
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (400, 0)
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (100, 0)
        bsdf.inputs['Base Color'].default_value = (0.24, 0.15, 0.09, 1.0) # Dark rich oak
        bsdf.inputs['Roughness'].default_value = 0.72
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    create_shader_material("M_Timber_HistoricOak", mat_timber_nodes)

    # 10. M_Roof_Terracotta (Burnt sienna biberschwanz tile)
    def mat_roof_nodes(nodes, links):
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (500, 0)
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (200, 0)
        
        noise = nodes.new('ShaderNodeTexNoise')
        noise.location = (-300, 0)
        noise.inputs['Scale'].default_value = 25.0
        
        ramp = nodes.new('ShaderNodeValToRGB')
        ramp.location = (-50, 0)
        ramp.color_ramp.elements[0].position = 0.2
        ramp.color_ramp.elements[0].color = (0.68, 0.26, 0.15, 1.0) # Burnt terracotta
        ramp.color_ramp.elements[1].position = 0.8
        ramp.color_ramp.elements[1].color = (0.82, 0.42, 0.24, 1.0) # Warm clay
        
        links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
        links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
        bsdf.inputs['Roughness'].default_value = 0.75
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    create_shader_material("M_Roof_Terracotta", mat_roof_nodes)

    # 11. M_Stone_Sandstone (Warm Dordogne sandstone)
    def mat_sandstone_nodes(nodes, links):
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (500, 0)
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (200, 0)
        
        noise = nodes.new('ShaderNodeTexNoise')
        noise.location = (-300, 0)
        noise.inputs['Scale'].default_value = 8.0
        
        ramp = nodes.new('ShaderNodeValToRGB')
        ramp.location = (-50, 0)
        ramp.color_ramp.elements[0].position = 0.2
        ramp.color_ramp.elements[0].color = (0.65, 0.56, 0.45, 1.0) # Warm sandstone
        ramp.color_ramp.elements[1].position = 0.8
        ramp.color_ramp.elements[1].color = (0.78, 0.70, 0.58, 1.0) # Golden stone highlight
        
        links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
        links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
        bsdf.inputs['Roughness'].default_value = 0.82
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    create_shader_material("M_Stone_Sandstone", mat_sandstone_nodes)

    # 12. M_Water_AlpineStream (Crystal clear river with animated caustics)
    def mat_water_nodes(nodes, links):
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (600, 0)
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (250, 0)
        
        bsdf.inputs['Base Color'].default_value = (0.12, 0.45, 0.55, 1.0) # Turquoise cerulean
        bsdf.inputs['Roughness'].default_value = 0.08
        bsdf.inputs['Transmission Weight'].default_value = 0.92
        bsdf.inputs['IOR'].default_value = 1.333
        
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    create_shader_material("M_Water_AlpineStream", mat_water_nodes)

    # 13. M_White_Linen (Clothesline sheets)
    def mat_linen_nodes(nodes, links):
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (400, 0)
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (100, 0)
        bsdf.inputs['Base Color'].default_value = (0.96, 0.96, 0.98, 1.0)
        bsdf.inputs['Roughness'].default_value = 0.6
        bsdf.inputs['Subsurface Weight'].default_value = 0.4
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    create_shader_material("M_White_Linen", mat_linen_nodes)

    # 14. M_Wisteria_Blossom (Pastel Lilac)
    def mat_wisteria_nodes(nodes, links):
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (400, 0)
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (100, 0)
        bsdf.inputs['Base Color'].default_value = (0.72, 0.52, 0.88, 1.0) # Lilac purple
        bsdf.inputs['Roughness'].default_value = 0.4
        bsdf.inputs['Subsurface Weight'].default_value = 0.35
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    create_shader_material("M_Wisteria_Blossom", mat_wisteria_nodes)

    # 15. M_Birch_Bark (Pale birch bark with dark accents)
    def mat_birch_nodes(nodes, links):
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (500, 0)
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (200, 0)
        
        noise = nodes.new('ShaderNodeTexNoise')
        noise.location = (-300, 0)
        noise.inputs['Scale'].default_value = 30.0
        
        ramp = nodes.new('ShaderNodeValToRGB')
        ramp.location = (-50, 0)
        ramp.color_ramp.elements[0].position = 0.35
        ramp.color_ramp.elements[0].color = (0.22, 0.18, 0.16, 1.0) # Dark fleck
        ramp.color_ramp.elements[1].position = 0.45
        ramp.color_ramp.elements[1].color = (0.92, 0.90, 0.86, 1.0) # White bark
        
        links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
        links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
        bsdf.inputs['Roughness'].default_value = 0.68
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    create_shader_material("M_Birch_Bark", mat_birch_nodes)

    # 16. M_Stylized_Smoke (Soft anime chimney smoke)
    def mat_smoke_nodes(nodes, links):
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (400, 0)
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (100, 0)
        bsdf.inputs['Base Color'].default_value = (0.95, 0.95, 0.97, 1.0)
        bsdf.inputs['Roughness'].default_value = 0.9
        bsdf.inputs['Transmission Weight'].default_value = 0.2
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    create_shader_material("M_Stylized_Smoke", mat_smoke_nodes)

    # 17. M_Bread_Crust (Fresh golden baked bread)
    def mat_bread_nodes(nodes, links):
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (400, 0)
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (100, 0)
        bsdf.inputs['Base Color'].default_value = (0.75, 0.42, 0.16, 1.0) # Baked crust
        bsdf.inputs['Roughness'].default_value = 0.75
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    create_shader_material("M_Bread_Crust", mat_bread_nodes)

    # 18. M_Terrain_Landscape (Rich blended ground: grass, stone on slopes, path dirt)
    def mat_terrain_nodes(nodes, links):
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (700, 0)
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (350, 0)
        
        # Slope blend (Geometry Normal Z)
        geom = nodes.new('ShaderNodeNewGeometry')
        geom.location = (-600, 150)
        
        sep = nodes.new('ShaderNodeSeparateXYZ')
        sep.location = (-400, 150)
        links.new(geom.outputs['Normal'], sep.inputs['Vector'])
        
        # Color Ramp for slope
        ramp = nodes.new('ShaderNodeValToRGB')
        ramp.location = (-150, 150)
        ramp.color_ramp.elements[0].position = 0.55
        ramp.color_ramp.elements[0].color = (0.55, 0.48, 0.38, 1.0) # Sandstone / Rock slope
        ramp.color_ramp.elements[1].position = 0.85
        ramp.color_ramp.elements[1].color = (0.28, 0.54, 0.18, 1.0) # Lush green meadow
        
        links.new(sep.outputs['Z'], ramp.inputs['Fac'])
        links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
        bsdf.inputs['Roughness'].default_value = 0.75
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    create_shader_material("M_Terrain_Landscape", mat_terrain_nodes)

# -------------------------------------------------------------------------
# 3. TERRAIN & RIVER GENERATION
# -------------------------------------------------------------------------

def build_terrain():
    """Generates the master continuous 120m x 120m landscape mesh."""
    col = bpy.data.collections.get("ENV_TERRAIN")
    
    mesh = bpy.data.meshes.new("Terrain_Mesh")
    obj = bpy.data.objects.new("GEO_Terrain_Landscape", mesh)
    col.objects.link(obj)
    
    bm = bmesh.new()
    
    size_x = 130.0
    size_y = 130.0
    subdiv_x = 160
    subdiv_y = 160
    
    dx = size_x / subdiv_x
    dy = size_y / subdiv_y
    start_x = -size_x * 0.5
    start_y = -size_y * 0.5
    
    grid = []
    for j in range(subdiv_y + 1):
        row = []
        y = start_y + j * dy
        for i in range(subdiv_x + 1):
            x = start_x + i * dx
            z = get_terrain_elevation(x, y)
            v = bm.verts.new((x, y, z))
            row.append(v)
        grid.append(row)
        
    bm.verts.ensure_lookup_table()
    
    for j in range(subdiv_y):
        for i in range(subdiv_x):
            v1 = grid[j][i]
            v2 = grid[j][i+1]
            v3 = grid[j+1][i+1]
            v4 = grid[j+1][i]
            bm.faces.new((v1, v2, v3, v4))
            
    bm.to_mesh(mesh)
    bm.free()
    
    # mesh.calc_normals() removed in Blender 5.0
    for poly in mesh.polygons:
        poly.use_smooth = True
        
    mat = bpy.data.materials.get("M_Terrain_Landscape")
    if mat:
        mesh.materials.append(mat)
        
    return obj

def build_water_surface():
    """Creates the flowing river water plane."""
    col = bpy.data.collections.get("ENV_WATER")
    
    mesh = bpy.data.meshes.new("Water_Mesh")
    obj = bpy.data.objects.new("GEO_River_Water", mesh)
    col.objects.link(obj)
    
    bm = bmesh.new()
    
    # Generate ribbon along river path
    pts = [
        Vector((-42.0, 32.0, 0.4)),
        Vector((-26.0, 19.0, 0.1)),
        Vector((-13.0, 7.0, -0.2)),
        Vector((-3.0, -4.0, -0.45)),  # Under bridge
        Vector((7.0, -15.0, -0.6)),
        Vector((20.0, -30.0, -0.7)),
        Vector((38.0, -52.0, -0.8))
    ]
    
    width = 5.2
    prev_left = None
    prev_right = None
    
    for i, pt in enumerate(pts):
        if i < len(pts) - 1:
            tang = (pts[i+1] - pt).normalized()
        else:
            tang = (pt - pts[i-1]).normalized()
        norm = Vector((-tang.y, tang.x, 0.0)).normalized()
        
        v_left = bm.verts.new(pt + norm * width)
        v_right = bm.verts.new(pt - norm * width)
        
        if prev_left and prev_right:
            bm.faces.new((prev_left, prev_right, v_right, v_left))
            
        prev_left = v_left
        prev_right = v_right
        
    bm.to_mesh(mesh)
    bm.free()
    
    for poly in mesh.polygons:
        poly.use_smooth = True
        
    mat = bpy.data.materials.get("M_Water_AlpineStream")
    if mat:
        mesh.materials.append(mat)
        
    return obj

def build_terrace_retaining_walls():
    """Constructs drystone retaining walls along the upper farming terraces."""
    col = bpy.data.collections.get("ENV_ARCHITECTURE")
    mat_stone = bpy.data.materials.get("M_Stone_Sandstone")
    
    wall_curves = [
        # Terrace 1: along x in [8, 35], y ~ 12
        [Vector((x, 12.0 + 0.08 * x, get_terrain_elevation(x, 12.0 + 0.08 * x))) for x in range(6, 36, 2)],
        # Terrace 2: along x in [12, 38], y ~ 24
        [Vector((x, 24.0 + 0.06 * x, get_terrain_elevation(x, 24.0 + 0.06 * x))) for x in range(10, 38, 2)],
    ]
    
    for wall_idx, pts in enumerate(wall_curves):
        for i in range(len(pts) - 1):
            p1 = pts[i]
            p2 = pts[i+1]
            mid = (p1 + p2) * 0.5
            seg = p2 - p1
            length = seg.length
            angle = math.atan2(seg.y, seg.x)
            
            # Wall block
            bpy.ops.mesh.primitive_cube_add(
                size=1.0,
                location=(mid.x, mid.y, mid.z - 0.2),
                rotation=(0, 0, angle)
            )
            wall_obj = bpy.context.active_object
            wall_obj.name = f"GEO_TerraceWall_{wall_idx}_{i}"
            wall_obj.scale = (length * 0.52, 0.45, 0.9)
            bpy.ops.object.transform_apply(scale=True)
            
            if mat_stone:
                wall_obj.data.materials.append(mat_stone)
            
            # Unlink from default collection and link to target
            for c in wall_obj.users_collection:
                c.objects.unlink(wall_obj)
            col.objects.link(wall_obj)

# -------------------------------------------------------------------------
# 4. ARCHITECTURE GENERATION
# -------------------------------------------------------------------------

def create_humpback_bridge(x, y, angle_rad):
    """
    Creates the weathered Sandstone Humpback Bridge (Pont des Libellules).
    Spans 6.8m over the river channel with single arch barrel vault, voussoirs, and balustrade.
    """
    col = bpy.data.collections.get("ENV_ARCHITECTURE")
    mat_stone = bpy.data.materials.get("M_Stone_Sandstone")
    
    base_z = get_terrain_elevation(x, y)
    
    mesh = bpy.data.meshes.new("Bridge_Mesh")
    bridge = bpy.data.objects.new("GEO_Humpback_Stone_Bridge", mesh)
    col.objects.link(bridge)
    
    bm = bmesh.new()
    
    # Bridge geometry parameters
    span = 7.2
    width = 3.2
    arch_rise = 1.6
    thickness = 0.5
    segments = 20
    
    # Generate arched deck and barrel vault
    deck_verts_left = []
    deck_verts_right = []
    arch_verts_left = []
    arch_verts_right = []
    
    for i in range(segments + 1):
        u = (i / segments) * 2.0 - 1.0  # -1 to 1
        lx = u * (span * 0.5)
        # Parabolic arch curve
        arch_z = arch_rise * (1.0 - u*u)
        deck_z = arch_z + thickness
        
        # Abutments sink deep into ground (-1.8m)
        if i == 0 or i == segments:
            arch_z = -1.8
            
        v_dl = bm.verts.new((lx, -width * 0.5, deck_z))
        v_dr = bm.verts.new((lx, width * 0.5, deck_z))
        v_al = bm.verts.new((lx, -width * 0.5, arch_z))
        v_ar = bm.verts.new((lx, width * 0.5, arch_z))
        
        deck_verts_left.append(v_dl)
        deck_verts_right.append(v_dr)
        arch_verts_left.append(v_al)
        arch_verts_right.append(v_ar)
        
    bm.verts.ensure_lookup_table()
    
    # Faces
    for i in range(segments):
        # Road deck
        bm.faces.new((deck_verts_left[i], deck_verts_right[i], deck_verts_right[i+1], deck_verts_left[i+1]))
        # Under-arch vault
        bm.faces.new((arch_verts_right[i], arch_verts_left[i], arch_verts_left[i+1], arch_verts_right[i+1]))
        # Side walls (Left & Right)
        bm.faces.new((deck_verts_left[i], deck_verts_left[i+1], arch_verts_left[i+1], arch_verts_left[i]))
        bm.faces.new((deck_verts_right[i+1], deck_verts_right[i], arch_verts_right[i], arch_verts_right[i+1]))
        
    # Stone Balustrades (Parapets)
    for side in [-1, 1]:
        sy = side * (width * 0.5)
        for i in range(segments):
            u1 = (i / segments) * 2.0 - 1.0
            u2 = ((i + 1) / segments) * 2.0 - 1.0
            x1 = u1 * (span * 0.5)
            x2 = u2 * (span * 0.5)
            z1 = arch_rise * (1.0 - u1*u1) + thickness
            z2 = arch_rise * (1.0 - u2*u2) + thickness
            
            p_height = 0.85
            p_thick = 0.28
            
            v1 = bm.verts.new((x1, sy - side * p_thick, z1))
            v2 = bm.verts.new((x2, sy - side * p_thick, z2))
            v3 = bm.verts.new((x2, sy - side * p_thick, z2 + p_height))
            v4 = bm.verts.new((x1, sy - side * p_thick, z1 + p_height))
            
            v5 = bm.verts.new((x1, sy, z1))
            v6 = bm.verts.new((x2, sy, z2))
            v7 = bm.verts.new((x2, sy, z2 + p_height))
            v8 = bm.verts.new((x1, sy, z1 + p_height))
            
            # Balustrade box
            bm.faces.new((v1, v2, v3, v4))
            bm.faces.new((v6, v5, v8, v7))
            bm.faces.new((v4, v3, v7, v8)) # Coping top
            
    bm.to_mesh(mesh)
    bm.free()
    
    # mesh.calc_normals() removed in Blender 5.0
    for poly in mesh.polygons:
        poly.use_smooth = True
        
    bridge.location = (x, y, base_z + 0.4)
    bridge.rotation_euler = (0, 0, angle_rad)
    
    if mat_stone:
        bridge.data.materials.append(mat_stone)
        
    # Add Stone Waypoint Milestone marker
    bpy.ops.mesh.primitive_cylinder_add(
        radius=0.22,
        depth=0.75,
        location=(x - 3.8 * math.cos(angle_rad), y - 3.8 * math.sin(angle_rad), base_z + 0.75),
        rotation=(0, 0.05, angle_rad)
    )
    milestone = bpy.context.active_object
    milestone.name = "PROP_Bridge_Milestone"
    if mat_stone:
        milestone.data.materials.append(mat_stone)
    for c in milestone.users_collection:
        c.objects.unlink(milestone)
    col.objects.link(milestone)
    
    return bridge

def create_watermill_cottage(x, y, angle_rad):
    """
    Creates the Hero Watermill Cottage (Le Moulin aux Épis d'Or).
    Massing: 9.4m x 6.2m, 2.5 stories, timber flume, 2.4m timber breastshot waterwheel.
    """
    col = bpy.data.collections.get("ENV_ARCHITECTURE")
    mat_stone = bpy.data.materials.get("M_Stone_Sandstone")
    mat_plaster = bpy.data.materials.get("M_Plaster_Kalkputz")
    mat_timber = bpy.data.materials.get("M_Timber_HistoricOak")
    mat_roof = bpy.data.materials.get("M_Roof_Terracotta")
    
    ground_z = get_terrain_elevation(x, y)
    
    # Root empty container
    root = bpy.data.objects.new("Watermill_Complex", None)
    root.location = (x, y, ground_z)
    root.rotation_euler = (0, 0, angle_rad)
    col.objects.link(root)
    
    w, l = 6.2, 9.4
    
    # 1. Solid Sandstone Hydraulic Ground Floor with 1.5m anti-slope foundation skirt
    bpy.ops.mesh.primitive_cube_add(
        size=1.0,
        location=(0, 0, 0.8) # extends from -1.5m to +2.5m
    )
    base_floor = bpy.context.active_object
    base_floor.name = "GEO_Watermill_Stone_Base"
    base_floor.scale = (w, l, 4.0)
    bpy.ops.object.transform_apply(scale=True)
    base_floor.parent = root
    if mat_stone:
        base_floor.data.materials.append(mat_stone)
    for c in base_floor.users_collection:
        c.objects.unlink(base_floor)
    col.objects.link(base_floor)
    
    # 2. Upper Living Floor (Half-Timbered Cream Plaster)
    bpy.ops.mesh.primitive_cube_add(
        size=1.0,
        location=(0, 0, 4.1)
    )
    upper_floor = bpy.context.active_object
    upper_floor.name = "GEO_Watermill_Upper_Plaster"
    upper_floor.scale = (w + 0.3, l + 0.3, 2.6)
    bpy.ops.object.transform_apply(scale=True)
    upper_floor.parent = root
    if mat_plaster:
        upper_floor.data.materials.append(mat_plaster)
    for c in upper_floor.users_collection:
        c.objects.unlink(upper_floor)
    col.objects.link(upper_floor)
    
    # Half-Timber Framing Beams (Fachwerk)
    beam_coords = [
        # 4 Corner Posts
        (-w*0.5 - 0.16, -l*0.5 - 0.16, 4.1, 0.22, 0.22, 2.65),
        (w*0.5 + 0.16, -l*0.5 - 0.16, 4.1, 0.22, 0.22, 2.65),
        (-w*0.5 - 0.16, l*0.5 + 0.16, 4.1, 0.22, 0.22, 2.65),
        (w*0.5 + 0.16, l*0.5 + 0.16, 4.1, 0.22, 0.22, 2.65),
        # Horizontal Belt Beams
        (0, -l*0.5 - 0.16, 2.85, w + 0.4, 0.22, 0.22),
        (0, l*0.5 + 0.16, 2.85, w + 0.4, 0.22, 0.22),
        (-w*0.5 - 0.16, 0, 2.85, 0.22, l + 0.4, 0.22),
        (w*0.5 + 0.16, 0, 2.85, 0.22, l + 0.4, 0.22),
        # Eaves Belt Beams
        (0, -l*0.5 - 0.16, 5.35, w + 0.4, 0.22, 0.22),
        (0, l*0.5 + 0.16, 5.35, w + 0.4, 0.22, 0.22),
    ]
    for b_idx, (bx, by, bz, sx, sy, sz) in enumerate(beam_coords):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(bx, by, bz))
        beam = bpy.context.active_object
        beam.name = f"GEO_Watermill_Beam_{b_idx}"
        beam.scale = (sx, sy, sz)
        bpy.ops.object.transform_apply(scale=True)
        beam.parent = root
        if mat_timber:
            beam.data.materials.append(mat_timber)
        for c in beam.users_collection:
            c.objects.unlink(beam)
        col.objects.link(beam)
        
    # 3. Steep 55° Gabled Terracotta Roof
    mesh_roof = bpy.data.meshes.new("Watermill_Roof_Mesh")
    roof = bpy.data.objects.new("GEO_Watermill_Roof", mesh_roof)
    col.objects.link(roof)
    roof.parent = root
    
    bm_r = bmesh.new()
    rw = (w + 1.2) * 0.5
    rl = (l + 1.2) * 0.5
    rh = 3.8
    rz = 5.4
    
    # Prism vertices
    v1 = bm_r.verts.new((-rw, -rl, rz))
    v2 = bm_r.verts.new((rw, -rl, rz))
    v3 = bm_r.verts.new((rw, rl, rz))
    v4 = bm_r.verts.new((-rw, rl, rz))
    
    ridge1 = bm_r.verts.new((0, -rl, rz + rh))
    ridge2 = bm_r.verts.new((0, rl, rz + rh))
    
    bm_r.faces.new((v1, ridge1, ridge2, v4)) # Left slope
    bm_r.faces.new((v2, v3, ridge2, ridge1)) # Right slope
    bm_r.faces.new((v1, v2, ridge1))         # Front gable
    bm_r.faces.new((v4, ridge2, v3))         # Back gable
    
    bm_r.to_mesh(mesh_roof)
    bm_r.free()
    
    if mat_roof:
        roof.data.materials.append(mat_roof)
        
    # 4. The 2.4m Timber Breastshot Watermill Wheel
    wheel_x = -w * 0.5 - 0.75
    wheel_y = -1.2
    wheel_z = 0.8
    
    # Wheel Hub & Iron Axle
    bpy.ops.mesh.primitive_cylinder_add(
        radius=0.35, depth=1.6,
        location=(wheel_x, wheel_y, wheel_z),
        rotation=(0, math.pi*0.5, 0)
    )
    hub = bpy.context.active_object
    hub.name = "GEO_Millwheel_Hub"
    hub.parent = root
    if mat_timber:
        hub.data.materials.append(mat_timber)
    for c in hub.users_collection:
        c.objects.unlink(hub)
    col.objects.link(hub)
    
    # Wheel Outer Rims (Two parallel wooden rims)
    for rim_offset in [-0.45, 0.45]:
        bpy.ops.mesh.primitive_torus_add(
            major_radius=1.2, minor_radius=0.08,
            major_segments=24, minor_segments=8,
            location=(wheel_x + rim_offset, wheel_y, wheel_z),
            rotation=(0, math.pi*0.5, 0)
        )
        rim = bpy.context.active_object
        rim.name = f"GEO_Millwheel_Rim_{rim_offset}"
        rim.parent = root
        if mat_timber:
            rim.data.materials.append(mat_timber)
        for c in rim.users_collection:
            c.objects.unlink(rim)
        col.objects.link(rim)
        
    # 12 Radiating Spokes and Curved Buckets
    for sp_i in range(12):
        sp_ang = sp_i * (2.0 * math.pi / 12.0)
        # Spoke
        bpy.ops.mesh.primitive_cube_add(
            size=1.0,
            location=(wheel_x, wheel_y + 0.55 * math.cos(sp_ang), wheel_z + 0.55 * math.sin(sp_ang)),
            rotation=(sp_ang, 0, 0)
        )
        spoke = bpy.context.active_object
        spoke.name = f"GEO_Millwheel_Spoke_{sp_i}"
        spoke.scale = (0.9, 0.08, 1.1)
        bpy.ops.object.transform_apply(scale=True)
        spoke.parent = root
        if mat_timber:
            spoke.data.materials.append(mat_timber)
        for c in spoke.users_collection:
            c.objects.unlink(spoke)
        col.objects.link(spoke)
        
        # Oak Scoop Bucket
        bpy.ops.mesh.primitive_cube_add(
            size=1.0,
            location=(wheel_x, wheel_y + 1.15 * math.cos(sp_ang), wheel_z + 1.15 * math.sin(sp_ang)),
            rotation=(sp_ang + 0.35, 0, 0)
        )
        bucket = bpy.context.active_object
        bucket.name = f"GEO_Millwheel_Bucket_{sp_i}"
        bucket.scale = (0.95, 0.28, 0.06)
        bpy.ops.object.transform_apply(scale=True)
        bucket.parent = root
        if mat_timber:
            bucket.data.materials.append(mat_timber)
        for c in bucket.users_collection:
            c.objects.unlink(bucket)
        col.objects.link(bucket)

    # 5. Elevated Timber Aqueduct / Flume (+3.2m elevation delivering water to wheel)
    flume_pts = [
        Vector((wheel_x, wheel_y - 0.2, 3.2)),
        Vector((wheel_x, wheel_y + 6.0, 3.5)),
        Vector((wheel_x - 3.0, wheel_y + 12.0, 3.8)),
        Vector((wheel_x - 7.0, wheel_y + 18.0, 4.2))
    ]
    for fi in range(len(flume_pts) - 1):
        fp1 = flume_pts[fi]
        fp2 = flume_pts[fi+1]
        f_mid = (fp1 + fp2) * 0.5
        f_seg = fp2 - fp1
        f_len = f_seg.length
        f_ang = math.atan2(f_seg.y, f_seg.x)
        
        bpy.ops.mesh.primitive_cube_add(
            size=1.0,
            location=(f_mid.x, f_mid.y, f_mid.z),
            rotation=(0, 0, f_ang)
        )
        flume_box = bpy.context.active_object
        flume_box.name = f"GEO_Water_Flume_{fi}"
        flume_box.scale = (0.7, f_len * 1.02, 0.4)
        bpy.ops.object.transform_apply(scale=True)
        flume_box.parent = root
        if mat_timber:
            flume_box.data.materials.append(mat_timber)
        for c in flume_box.users_collection:
            c.objects.unlink(flume_box)
        col.objects.link(flume_box)
        
        # Timber Support Pillars down to ground
        bpy.ops.mesh.primitive_cylinder_add(
            radius=0.14, depth=f_mid.z + 1.5,
            location=(f_mid.x, f_mid.y, (f_mid.z - 1.5) * 0.5)
        )
        post = bpy.context.active_object
        post.name = f"GEO_Flume_Post_{fi}"
        post.parent = root
        if mat_timber:
            post.data.materials.append(mat_timber)
        for c in post.users_collection:
            c.objects.unlink(post)
        col.objects.link(post)

    # 6. Flower Boxes with Red Geraniums on Windows
    for fbox_y in [-2.2, 2.2]:
        bpy.ops.mesh.primitive_cube_add(
            size=1.0,
            location=(w*0.5 + 0.25, fbox_y, 3.4)
        )
        fbox = bpy.context.active_object
        fbox.name = f"GEO_FlowerBox_{fbox_y}"
        fbox.scale = (0.35, 1.2, 0.28)
        bpy.ops.object.transform_apply(scale=True)
        fbox.parent = root
        if mat_timber:
            fbox.data.materials.append(mat_timber)
        for c in fbox.users_collection:
            c.objects.unlink(fbox)
        col.objects.link(fbox)
        
        # Geranium Flower Clumps
        for f_i in range(5):
            bpy.ops.mesh.primitive_uv_sphere_add(
                radius=0.16,
                location=(w*0.5 + 0.28, fbox_y - 0.4 + f_i * 0.2, 3.65)
            )
            flower = bpy.context.active_object
            flower.name = f"GEO_Geranium_{fbox_y}_{f_i}"
            flower.parent = root
            mat_poppy = bpy.data.materials.get("M_Anime_Flower_Poppy")
            if mat_poppy:
                flower.data.materials.append(mat_poppy)
            for c in flower.users_collection:
                c.objects.unlink(flower)
            col.objects.link(flower)
            
    return root

def create_bakery_apothecary(x, y, angle_rad):
    """
    Creates Key Structure 2: The Village Bakery & Apothecary (La Boulangerie de l'Aube).
    Features: Smoked Stone & Red Brick Chimney, Jettied 2nd Story Overhang, Bread Cooling Sill, Wisteria Vine.
    """
    col = bpy.data.collections.get("ENV_ARCHITECTURE")
    mat_stone = bpy.data.materials.get("M_Stone_Sandstone")
    mat_plaster = bpy.data.materials.get("M_Plaster_Kalkputz")
    mat_timber = bpy.data.materials.get("M_Timber_HistoricOak")
    mat_roof = bpy.data.materials.get("M_Roof_Terracotta")
    mat_wisteria = bpy.data.materials.get("M_Wisteria_Blossom")
    mat_smoke = bpy.data.materials.get("M_Stylized_Smoke")
    mat_bread = bpy.data.materials.get("M_Bread_Crust")
    
    ground_z = get_terrain_elevation(x, y)
    
    root = bpy.data.objects.new("Bakery_Complex", None)
    root.location = (x, y, ground_z)
    root.rotation_euler = (0, 0, angle_rad)
    col.objects.link(root)
    
    w, l = 6.0, 8.5
    
    # 1. Ground Floor (Warm Sandstone with anti-slope foundation skirt)
    bpy.ops.mesh.primitive_cube_add(
        size=1.0,
        location=(0, 0, 0.6) # extends down to -1.4m
    )
    g_floor = bpy.context.active_object
    g_floor.name = "GEO_Bakery_Ground_Floor"
    g_floor.scale = (w, l, 3.6)
    bpy.ops.object.transform_apply(scale=True)
    g_floor.parent = root
    if mat_stone:
        g_floor.data.materials.append(mat_stone)
    for c in g_floor.users_collection:
        c.objects.unlink(g_floor)
    col.objects.link(g_floor)
    
    # 2. Jettied Second Floor Overhang (+0.45m overhang over street)
    bpy.ops.mesh.primitive_cube_add(
        size=1.0,
        location=(0.25, 0, 3.8)
    )
    upper_floor = bpy.context.active_object
    upper_floor.name = "GEO_Bakery_Upper_Floor"
    upper_floor.scale = (w + 0.5, l + 0.3, 2.8)
    bpy.ops.object.transform_apply(scale=True)
    upper_floor.parent = root
    if mat_plaster:
        upper_floor.data.materials.append(mat_plaster)
    for c in upper_floor.users_collection:
        c.objects.unlink(upper_floor)
    col.objects.link(upper_floor)
    
    # Carved Corbels supporting the jetty
    for cb_y in [-3.5, -1.8, 0.0, 1.8, 3.5]:
        bpy.ops.mesh.primitive_cube_add(
            size=1.0,
            location=(w*0.5 + 0.15, cb_y, 2.3)
        )
        corbel = bpy.context.active_object
        corbel.name = f"GEO_Corbel_{cb_y}"
        corbel.scale = (0.45, 0.22, 0.35)
        bpy.ops.object.transform_apply(scale=True)
        corbel.parent = root
        if mat_timber:
            corbel.data.materials.append(mat_timber)
        for c in corbel.users_collection:
            c.objects.unlink(corbel)
        col.objects.link(corbel)

    # 3. Gabled Terracotta Roof
    mesh_roof = bpy.data.meshes.new("Bakery_Roof_Mesh")
    roof = bpy.data.objects.new("GEO_Bakery_Roof", mesh_roof)
    col.objects.link(roof)
    roof.parent = root
    
    bm_r = bmesh.new()
    rw = (w + 1.4) * 0.5
    rl = (l + 1.2) * 0.5
    rh = 3.6
    rz = 5.2
    
    v1 = bm_r.verts.new((-rw + 0.25, -rl, rz))
    v2 = bm_r.verts.new((rw + 0.25, -rl, rz))
    v3 = bm_r.verts.new((rw + 0.25, rl, rz))
    v4 = bm_r.verts.new((-rw + 0.25, rl, rz))
    
    ridge1 = bm_r.verts.new((0.25, -rl, rz + rh))
    ridge2 = bm_r.verts.new((0.25, rl, rz + rh))
    
    bm_r.faces.new((v1, ridge1, ridge2, v4))
    bm_r.faces.new((v2, v3, ridge2, ridge1))
    bm_r.faces.new((v1, v2, ridge1))
    bm_r.faces.new((v4, ridge2, v3))
    
    bm_r.to_mesh(mesh_roof)
    bm_r.free()
    
    if mat_roof:
        roof.data.materials.append(mat_roof)

    # 4. External Stone Hearth Chimney & Drifting White Smoke Puffs
    chim_x = -w*0.5 - 0.4
    chim_y = 1.8
    bpy.ops.mesh.primitive_cube_add(
        size=1.0,
        location=(chim_x, chim_y, 4.5)
    )
    chimney = bpy.context.active_object
    chimney.name = "GEO_Bakery_Chimney"
    chimney.scale = (0.9, 1.1, 7.8)
    bpy.ops.object.transform_apply(scale=True)
    chimney.parent = root
    if mat_stone:
        chimney.data.materials.append(mat_stone)
    for c in chimney.users_collection:
        c.objects.unlink(chimney)
    col.objects.link(chimney)
    
    # Stylized White Smoke Puff Spheres drifting eastward
    smoke_puffs = [
        (chim_x, chim_y, 8.6, 0.35),
        (chim_x + 0.4, chim_y + 0.3, 9.2, 0.48),
        (chim_x + 0.9, chim_y + 0.7, 9.9, 0.65),
        (chim_x + 1.6, chim_y + 1.2, 10.7, 0.85),
        (chim_x + 2.5, chim_y + 1.8, 11.6, 1.1),
        (chim_x + 3.6, chim_y + 2.5, 12.6, 1.4),
    ]
    for sm_i, (sm_x, sm_y, sm_z, sm_r) in enumerate(smoke_puffs):
        bpy.ops.mesh.primitive_uv_sphere_add(
            radius=sm_r,
            location=(sm_x, sm_y, sm_z)
        )
        puff = bpy.context.active_object
        puff.name = f"VFX_SmokePuff_{sm_i}"
        puff.parent = root
        if mat_smoke:
            puff.data.materials.append(mat_smoke)
        for c in puff.users_collection:
            c.objects.unlink(puff)
        col.objects.link(puff)

    # 5. Display Window & Bread Cooling Sill with Fresh Miches & Baguettes
    sill_x = w*0.5 + 0.28
    sill_y = -1.2
    sill_z = 1.3
    bpy.ops.mesh.primitive_cube_add(
        size=1.0,
        location=(sill_x, sill_y, sill_z)
    )
    sill = bpy.context.active_object
    sill.name = "GEO_Bread_Cooling_Sill"
    sill.scale = (0.45, 1.6, 0.08)
    bpy.ops.object.transform_apply(scale=True)
    sill.parent = root
    if mat_timber:
        sill.data.materials.append(mat_timber)
    for c in sill.users_collection:
        c.objects.unlink(sill)
    col.objects.link(sill)
    
    # 2 Round Sourdough Loaves (miches)
    for m_i, m_y in enumerate([-0.4, 0.1]):
        bpy.ops.mesh.primitive_uv_sphere_add(
            radius=0.18,
            location=(sill_x, sill_y + m_y, sill_z + 0.12)
        )
        loaf = bpy.context.active_object
        loaf.name = f"PROP_Sourdough_Miche_{m_i}"
        loaf.scale = (1.0, 1.0, 0.6)
        bpy.ops.object.transform_apply(scale=True)
        loaf.parent = root
        if mat_bread:
            loaf.data.materials.append(mat_bread)
        for c in loaf.users_collection:
            c.objects.unlink(loaf)
        col.objects.link(loaf)
        
    # Basket of Baguettes
    bpy.ops.mesh.primitive_cylinder_add(
        radius=0.22, depth=0.35,
        location=(sill_x, sill_y + 0.55, sill_z + 0.18)
    )
    basket = bpy.context.active_object
    basket.name = "PROP_Bread_Basket"
    basket.parent = root
    if mat_timber:
        basket.data.materials.append(mat_timber)
    for c in basket.users_collection:
        c.objects.unlink(basket)
    col.objects.link(basket)
    
    # 3 Baguettes sticking out
    for bg_i in range(3):
        bg_ang = (bg_i - 1) * 0.25
        bpy.ops.mesh.primitive_cylinder_add(
            radius=0.04, depth=0.65,
            location=(sill_x, sill_y + 0.55 + bg_ang * 0.1, sill_z + 0.45),
            rotation=(0, bg_ang, 0)
        )
        baguette = bpy.context.active_object
        baguette.name = f"PROP_Baguette_{bg_i}"
        baguette.parent = root
        if mat_bread:
            baguette.data.materials.append(mat_bread)
        for c in baguette.users_collection:
            c.objects.unlink(baguette)
        col.objects.link(baguette)

    # 6. Climbing Wisteria Vine with Cascading Lilac Clusters
    wisteria_clusters = [
        (w*0.5 + 0.2, -2.8, 3.2, 0.45),
        (w*0.5 + 0.35, -2.2, 3.6, 0.55),
        (w*0.5 + 0.25, -1.6, 3.3, 0.48),
        (w*0.5 + 0.3, -3.2, 2.7, 0.4),
        (w*0.5 + 0.2, -0.6, 3.4, 0.42),
    ]
    for wis_i, (wx, wy, wz, wr) in enumerate(wisteria_clusters):
        bpy.ops.mesh.primitive_uv_sphere_add(
            radius=wr,
            location=(wx, wy, wz)
        )
        wisp = bpy.context.active_object
        wisp.name = f"GEO_Wisteria_Cluster_{wis_i}"
        wisp.scale = (0.7, 0.9, 1.4)
        bpy.ops.object.transform_apply(scale=True)
        wisp.parent = root
        if mat_wisteria:
            wisp.data.materials.append(mat_wisteria)
        for c in wisp.users_collection:
            c.objects.unlink(wisp)
        col.objects.link(wisp)

    return root

def create_village_cottages():
    """Builds additional midground & background Alsatian village homes to complete the settlement."""
    col = bpy.data.collections.get("ENV_ARCHITECTURE")
    mat_stone = bpy.data.materials.get("M_Stone_Sandstone")
    mat_plaster = bpy.data.materials.get("M_Plaster_Kalkputz")
    mat_timber = bpy.data.materials.get("M_Timber_HistoricOak")
    mat_roof = bpy.data.materials.get("M_Roof_Terracotta")
    
    cottages_data = [
        # Village Cottage 1: Upper East Terrace (x=24, y=16)
        (24.0, 16.0, 0.15, 5.5, 7.5, 3.4),
        # Village Cottage 2: Upper North Hillside (x=15, y=32)
        (15.0, 32.0, -0.2, 6.0, 8.0, 3.6),
        # Village Cottage 3: Distant North-East Ridge (x=36, y=34)
        (36.0, 34.0, 0.4, 5.8, 7.2, 3.2),
    ]
    
    for c_i, (cx, cy, cang, cw, cl, ch) in enumerate(cottages_data):
        cz = get_terrain_elevation(cx, cy)
        root = bpy.data.objects.new(f"Village_Cottage_{c_i+1}", None)
        root.location = (cx, cy, cz)
        root.rotation_euler = (0, 0, cang)
        col.objects.link(root)
        
        # Base Plaster Body with deep foundation skirt
        bpy.ops.mesh.primitive_cube_add(
            size=1.0,
            location=(0, 0, 1.2) # extends down to -1.3m
        )
        body = bpy.context.active_object
        body.name = f"GEO_CottageBody_{c_i+1}"
        body.scale = (cw, cl, ch + 2.5)
        bpy.ops.object.transform_apply(scale=True)
        body.parent = root
        if mat_plaster:
            body.data.materials.append(mat_plaster)
        for c in body.users_collection:
            c.objects.unlink(body)
        col.objects.link(body)
        
        # Gabled Roof
        mesh_r = bpy.data.meshes.new(f"CottageRoofMesh_{c_i+1}")
        roof = bpy.data.objects.new(f"GEO_CottageRoof_{c_i+1}", mesh_r)
        col.objects.link(roof)
        roof.parent = root
        
        bm = bmesh.new()
        rw = (cw + 1.0) * 0.5
        rl = (cl + 1.0) * 0.5
        rh = 2.8
        rz = ch + 0.1
        
        v1 = bm.verts.new((-rw, -rl, rz))
        v2 = bm.verts.new((rw, -rl, rz))
        v3 = bm.verts.new((rw, rl, rz))
        v4 = bm.verts.new((-rw, rl, rz))
        
        ridge1 = bm.verts.new((0, -rl, rz + rh))
        ridge2 = bm.verts.new((0, rl, rz + rh))
        
        bm.faces.new((v1, ridge1, ridge2, v4))
        bm.faces.new((v2, v3, ridge2, ridge1))
        bm.faces.new((v1, v2, ridge1))
        bm.faces.new((v4, ridge2, v3))
        
        bm.to_mesh(mesh_r)
        bm.free()
        
        if mat_roof:
            roof.data.materials.append(mat_roof)
            
        # Chimney
        bpy.ops.mesh.primitive_cube_add(
            size=1.0,
            location=(cw*0.35, cl*0.3, rz + rh + 0.4)
        )
        chim = bpy.context.active_object
        chim.name = f"GEO_CottageChimney_{c_i+1}"
        chim.scale = (0.7, 0.7, 1.8)
        bpy.ops.object.transform_apply(scale=True)
        chim.parent = root
        if mat_stone:
            chim.data.materials.append(mat_stone)
        for c in chim.users_collection:
            c.objects.unlink(chim)
        col.objects.link(chim)

# -------------------------------------------------------------------------
# 5. AUXILIARY STRUCTURES & PROPS
# -------------------------------------------------------------------------

def create_timber_drying_shed(x, y, angle_rad):
    """Open-sided timber shelter storing neatly corded birch & oak firewood logs."""
    col = bpy.data.collections.get("ENV_PROPS")
    mat_timber = bpy.data.materials.get("M_Timber_HistoricOak")
    mat_roof = bpy.data.materials.get("M_Roof_Terracotta")
    mat_birch = bpy.data.materials.get("M_Birch_Bark")
    
    gz = get_terrain_elevation(x, y)
    
    root = bpy.data.objects.new("Timber_Drying_Shed", None)
    root.location = (x, y, gz)
    root.rotation_euler = (0, 0, angle_rad)
    col.objects.link(root)
    
    # 4 Corner Posts
    for px in [-1.4, 1.4]:
        for py in [-1.0, 1.0]:
            bpy.ops.mesh.primitive_cylinder_add(
                radius=0.1, depth=2.4,
                location=(px, py, 1.0)
            )
            post = bpy.context.active_object
            post.parent = root
            if mat_timber:
                post.data.materials.append(mat_timber)
            for c in post.users_collection:
                c.objects.unlink(post)
            col.objects.link(post)
            
    # Slanted Shed Roof
    bpy.ops.mesh.primitive_cube_add(
        size=1.0,
        location=(0, 0, 2.2),
        rotation=(0.18, 0, 0)
    )
    roof = bpy.context.active_object
    roof.scale = (3.2, 2.4, 0.12)
    bpy.ops.object.transform_apply(scale=True)
    roof.parent = root
    if mat_roof:
        roof.data.materials.append(mat_roof)
    for c in roof.users_collection:
        c.objects.unlink(roof)
    col.objects.link(roof)
    
    # Stacked Birch Firewood Logs (3 tiers of logs)
    for tier in range(3):
        for lx_i in range(8):
            lx = -1.0 + lx_i * 0.28
            lz = 0.2 + tier * 0.25
            bpy.ops.mesh.primitive_cylinder_add(
                radius=0.11, depth=1.5,
                location=(lx, 0, lz),
                rotation=(math.pi*0.5, 0, 0)
            )
            log = bpy.context.active_object
            log.parent = root
            if mat_birch:
                log.data.materials.append(mat_birch)
            for c in log.users_collection:
                c.objects.unlink(log)
            col.objects.link(log)
            
    return root

def create_village_well(x, y):
    """Hexagonal stone well, conical roof, pulley, and hollowed log water trough."""
    col = bpy.data.collections.get("ENV_PROPS")
    mat_stone = bpy.data.materials.get("M_Stone_Sandstone")
    mat_timber = bpy.data.materials.get("M_Timber_HistoricOak")
    mat_roof = bpy.data.materials.get("M_Roof_Terracotta")
    mat_water = bpy.data.materials.get("M_Water_AlpineStream")
    
    gz = get_terrain_elevation(x, y)
    
    root = bpy.data.objects.new("Village_Well_Complex", None)
    root.location = (x, y, gz)
    col.objects.link(root)
    
    # Hexagonal stone well base
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=6, radius=1.0, depth=1.1,
        location=(0, 0, 0.45)
    )
    base = bpy.context.active_object
    base.parent = root
    if mat_stone:
        base.data.materials.append(mat_stone)
    for c in base.users_collection:
        c.objects.unlink(base)
    col.objects.link(base)
    
    # 2 Wooden Roof Supports
    for sy in [-0.85, 0.85]:
        bpy.ops.mesh.primitive_cylinder_add(
            radius=0.08, depth=2.2,
            location=(0, sy, 1.4)
        )
        sup = bpy.context.active_object
        sup.parent = root
        if mat_timber:
            sup.data.materials.append(mat_timber)
        for c in sup.users_collection:
            c.objects.unlink(sup)
        col.objects.link(sup)
        
    # Conical Shingle Roof
    bpy.ops.mesh.primitive_cone_add(
        vertices=8, radius1=1.3, depth=1.1,
        location=(0, 0, 2.75)
    )
    cone = bpy.context.active_object
    cone.parent = root
    if mat_roof:
        cone.data.materials.append(mat_roof)
    for c in cone.users_collection:
        c.objects.unlink(cone)
    col.objects.link(cone)
    
    # Hollowed Log Water Trough adjacent to well
    bpy.ops.mesh.primitive_cube_add(
        size=1.0,
        location=(1.6, 0.3, 0.25)
    )
    trough = bpy.context.active_object
    trough.scale = (0.7, 2.2, 0.45)
    bpy.ops.object.transform_apply(scale=True)
    trough.parent = root
    if mat_timber:
        trough.data.materials.append(mat_timber)
    for c in trough.users_collection:
        c.objects.unlink(trough)
    col.objects.link(trough)
    
    # Water plane inside trough
    bpy.ops.mesh.primitive_plane_add(
        size=1.0,
        location=(1.6, 0.3, 0.42)
    )
    tw = bpy.context.active_object
    tw.scale = (0.55, 1.9, 1.0)
    bpy.ops.object.transform_apply(scale=True)
    tw.parent = root
    if mat_water:
        tw.data.materials.append(mat_water)
    for c in tw.users_collection:
        c.objects.unlink(tw)
    col.objects.link(tw)
    
    return root

def create_baker_handcart(x, y, angle_rad):
    """
    Two-wheeled wooden cart parked near bridge approach laden with
    woven baskets of harvested wildflowers, wheat sheaves, and straw sunhat.
    """
    col = bpy.data.collections.get("ENV_PROPS")
    mat_timber = bpy.data.materials.get("M_Timber_HistoricOak")
    mat_poppy = bpy.data.materials.get("M_Anime_Flower_Poppy")
    mat_cornflower = bpy.data.materials.get("M_Anime_Flower_Cornflower")
    mat_buttercup = bpy.data.materials.get("M_Anime_Flower_Buttercup")
    
    gz = get_terrain_elevation(x, y)
    
    root = bpy.data.objects.new("Baker_Handcart", None)
    root.location = (x, y, gz + 0.15)
    root.rotation_euler = (0, 0, angle_rad)
    col.objects.link(root)
    
    # Cart Wooden Bed
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.55))
    bed = bpy.context.active_object
    bed.scale = (1.4, 2.2, 0.25)
    bpy.ops.object.transform_apply(scale=True)
    bed.parent = root
    if mat_timber:
        bed.data.materials.append(mat_timber)
    for c in bed.users_collection:
        c.objects.unlink(bed)
    col.objects.link(bed)
    
    # 2 Large Spoked Wheels
    for wx in [-0.8, 0.8]:
        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.55, minor_radius=0.04,
            location=(wx, 0, 0.55),
            rotation=(0, math.pi*0.5, 0)
        )
        wheel = bpy.context.active_object
        wheel.parent = root
        if mat_timber:
            wheel.data.materials.append(mat_timber)
        for c in wheel.users_collection:
            c.objects.unlink(wheel)
        col.objects.link(wheel)
        
        # 6 Spokes per wheel
        for sp_i in range(6):
            sp_a = sp_i * (math.pi / 3.0)
            bpy.ops.mesh.primitive_cylinder_add(
                radius=0.02, depth=1.05,
                location=(wx, 0, 0.55),
                rotation=(sp_a, 0, 0)
            )
            spoke = bpy.context.active_object
            spoke.parent = root
            if mat_timber:
                spoke.data.materials.append(mat_timber)
            for c in spoke.users_collection:
                c.objects.unlink(spoke)
            col.objects.link(spoke)
            
    # Cart Handles
    for hx in [-0.45, 0.45]:
        bpy.ops.mesh.primitive_cylinder_add(
            radius=0.04, depth=1.8,
            location=(hx, -1.6, 0.45),
            rotation=(0.15, 0, 0)
        )
        hdl = bpy.context.active_object
        hdl.parent = root
        if mat_timber:
            hdl.data.materials.append(mat_timber)
        for c in hdl.users_collection:
            c.objects.unlink(hdl)
        col.objects.link(hdl)
        
    # 3 Wicker Baskets with Wildflowers
    basket_mats = [mat_cornflower, mat_buttercup, mat_poppy]
    for b_i, by in enumerate([-0.6, 0.0, 0.6]):
        bpy.ops.mesh.primitive_cylinder_add(
            radius=0.28, depth=0.35,
            location=(0, by, 0.8)
        )
        bsk = bpy.context.active_object
        bsk.parent = root
        if mat_timber:
            bsk.data.materials.append(mat_timber)
        for c in bsk.users_collection:
            c.objects.unlink(bsk)
        col.objects.link(bsk)
        
        # Flower clump in basket
        bpy.ops.mesh.primitive_uv_sphere_add(
            radius=0.25,
            location=(0, by, 1.05)
        )
        fl_clump = bpy.context.active_object
        fl_clump.parent = root
        if basket_mats[b_i]:
            fl_clump.data.materials.append(basket_mats[b_i])
        for c in fl_clump.users_collection:
            c.objects.unlink(fl_clump)
        col.objects.link(fl_clump)
        
    # Straw Sunhat with Crimson Ribbon on handle
    bpy.ops.mesh.primitive_cylinder_add(
        radius=0.22, depth=0.06,
        location=(0.45, -2.1, 0.48),
        rotation=(0.2, 0.1, 0)
    )
    hat = bpy.context.active_object
    hat.parent = root
    if mat_buttercup:
        hat.data.materials.append(mat_buttercup)
    for c in hat.users_collection:
        c.objects.unlink(hat)
    col.objects.link(hat)

def create_billowing_clothesline(x1, y1, x2, y2):
    """Creates clothesline with billowing white linen bedsheets, lavender aprons, and blue stockings."""
    col = bpy.data.collections.get("ENV_PROPS")
    mat_timber = bpy.data.materials.get("M_Timber_HistoricOak")
    mat_linen = bpy.data.materials.get("M_White_Linen")
    mat_wisteria = bpy.data.materials.get("M_Wisteria_Blossom")
    mat_cornflower = bpy.data.materials.get("M_Anime_Flower_Cornflower")
    
    z1 = get_terrain_elevation(x1, y1)
    z2 = get_terrain_elevation(x2, y2)
    
    # 2 Support Poles
    for (px, py, pz) in [(x1, y1, z1), (x2, y2, z2)]:
        bpy.ops.mesh.primitive_cylinder_add(
            radius=0.06, depth=2.8,
            location=(px, py, pz + 1.1)
        )
        pole = bpy.context.active_object
        if mat_timber:
            pole.data.materials.append(mat_timber)
        for c in pole.users_collection:
            c.objects.unlink(pole)
        col.objects.link(pole)
        
    # Hanging Linen Sheets (3 billowing sheets)
    p1 = Vector((x1, y1, z1 + 2.2))
    p2 = Vector((x2, y2, z2 + 2.2))
    seg = p2 - p1
    
    sheet_mats = [mat_linen, mat_wisteria, mat_cornflower]
    for s_i, t in enumerate([0.25, 0.55, 0.82]):
        pos = p1 + seg * t
        # Create billowing plane
        bpy.ops.mesh.primitive_plane_add(
            size=1.0,
            location=(pos.x, pos.y, pos.z - 0.55),
            rotation=(0.15, 0.25 * math.sin(s_i * 2.0), math.atan2(seg.y, seg.x))
        )
        sheet = bpy.context.active_object
        sheet.name = f"PROP_Clothesline_Sheet_{s_i}"
        sheet.scale = (0.9, 1.2, 1.0)
        bpy.ops.object.transform_apply(scale=True)
        if sheet_mats[s_i]:
            sheet.data.materials.append(sheet_mats[s_i])
        for c in sheet.users_collection:
            c.objects.unlink(sheet)
        col.objects.link(sheet)

def create_fences_and_gardens():
    """Builds rustic hazel-wood hurdle / picket fences along garden boundaries."""
    col = bpy.data.collections.get("ENV_PROPS")
    mat_timber = bpy.data.materials.get("M_Timber_HistoricOak")
    
    fence_lines = [
        # Fence along bakery terrace garden (x in [4, 18], y ~ 2)
        [Vector((x, 2.0 + 0.1 * x, 0.0)) for x in range(4, 18, 2)],
        # Fence along cottage 1 yard (x in [20, 28], y ~ 10)
        [Vector((x, 10.0, 0.0)) for x in range(20, 30, 2)],
    ]
    
    for fl_i, pts in enumerate(fence_lines):
        for i in range(len(pts) - 1):
            p1 = pts[i]
            p2 = pts[i+1]
            z1 = get_terrain_elevation(p1.x, p1.y)
            z2 = get_terrain_elevation(p2.x, p2.y)
            mid = (p1 + p2) * 0.5
            mid_z = (z1 + z2) * 0.5
            seg = p2 - p1
            ang = math.atan2(seg.y, seg.x)
            
            # Post
            bpy.ops.mesh.primitive_cylinder_add(
                radius=0.06, depth=1.4,
                location=(p1.x, p1.y, z1 + 0.5)
            )
            post = bpy.context.active_object
            if mat_timber:
                post.data.materials.append(mat_timber)
            for c in post.users_collection:
                c.objects.unlink(post)
            col.objects.link(post)
            
            # Rails
            for rz_off in [0.35, 0.75]:
                bpy.ops.mesh.primitive_cube_add(
                    size=1.0,
                    location=(mid.x, mid.y, mid_z + rz_off),
                    rotation=(0, 0, ang)
                )
                rail = bpy.context.active_object
                rail.scale = (seg.length * 1.02, 0.06, 0.08)
                bpy.ops.object.transform_apply(scale=True)
                if mat_timber:
                    rail.data.materials.append(mat_timber)
                for c in rail.users_collection:
                    c.objects.unlink(rail)
                col.objects.link(rail)

# -------------------------------------------------------------------------
# 6. DENSE 4-TIER BOTANICAL ECOSYSTEM & VEGETATION
# -------------------------------------------------------------------------

def create_hero_white_oak(x, y):
    """
    Creates the Hero White Oak (Quercus robur - Guardian of the Bridge).
    Positioned at foreground left with massive gnarled trunk and sweeping branches framing the shot.
    """
    col = bpy.data.collections.get("ENV_VEGETATION")
    mat_timber = bpy.data.materials.get("M_Timber_HistoricOak")
    mat_grass = bpy.data.materials.get("M_Anime_Grass_Hero")
    
    gz = get_terrain_elevation(x, y)
    
    root = bpy.data.objects.new("Hero_White_Oak", None)
    root.location = (x, y, gz)
    col.objects.link(root)
    
    # 1. Gnarled Oak Trunk with anti-slope roots sinking into ground
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=12, radius=0.95, depth=5.5,
        location=(0, 0, 2.0),
        rotation=(0.12, 0.08, 0.4)
    )
    trunk = bpy.context.active_object
    trunk.parent = root
    if mat_timber:
        trunk.data.materials.append(mat_timber)
    for c in trunk.users_collection:
        c.objects.unlink(trunk)
    col.objects.link(trunk)
    
    # 2. Sweeping Framing Branches reaching over the camera view
    branch_specs = [
        # Major branch sweeping toward NE (framing the upper third of the sky)
        (0.4, 0.3, 4.2, 4.8, 0.42, 0.45, 0.85, 0.4),
        # Secondary branch spreading West
        (-0.5, -0.2, 3.8, 3.6, 0.35, -0.4, -0.6, -0.3),
        # Upward crown branch
        (0.1, 0.1, 4.6, 4.0, 0.38, 0.1, 0.2, 0.1),
    ]
    
    for b_i, (bx, by, bz, blen, brad, rx, ry, rz_ang) in enumerate(branch_specs):
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=10, radius=brad, depth=blen,
            location=(bx + math.sin(rx)*blen*0.5, by + math.sin(ry)*blen*0.5, bz + math.cos(rx)*blen*0.5),
            rotation=(rx, ry, rz_ang)
        )
        branch = bpy.context.active_object
        branch.name = f"GEO_OakBranch_{b_i}"
        branch.parent = root
        if mat_timber:
            branch.data.materials.append(mat_timber)
        for c in branch.users_collection:
            c.objects.unlink(branch)
        col.objects.link(branch)
        
    # 3. Lush Volumetric Foliage "Cloudo-Spheres" (Ghibli/Shinkai canopy clumps)
    canopy_clumps = [
        # Sweeping framing clumps across upper sky
        (2.5, 3.2, 6.2, 2.8, (1.2, 1.0, 0.8)),
        (4.2, 5.0, 7.0, 2.6, (1.1, 1.3, 0.9)),
        (1.0, 2.0, 6.8, 2.4, (1.0, 1.1, 1.0)),
        (3.5, 1.5, 5.8, 2.2, (1.3, 0.9, 0.8)),
        (-1.8, -1.5, 5.2, 2.6, (1.2, 1.1, 0.9)),
        (-2.5, 1.2, 5.6, 2.2, (1.0, 1.2, 0.8)),
        (0.5, 0.0, 7.8, 3.0, (1.3, 1.2, 1.0)),
    ]
    
    for c_i, (cx, cy, cz, crad, cscale) in enumerate(canopy_clumps):
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=16, ring_count=12,
            radius=crad,
            location=(cx, cy, cz)
        )
        clump = bpy.context.active_object
        clump.name = f"GEO_OakCanopyClump_{c_i}"
        clump.scale = cscale
        bpy.ops.object.transform_apply(scale=True)
        clump.parent = root
        
        # Smooth shading
        for p in clump.data.polygons:
            p.use_smooth = True
            
        if mat_grass:
            clump.data.materials.append(mat_grass)
        for c in clump.users_collection:
            c.objects.unlink(clump)
        col.objects.link(clump)
        
    return root

def build_vegetation_and_trees():
    """Scatters trees (Silver Birches, Weeping Willows, and bushes) along terraces and banks."""
    col = bpy.data.collections.get("ENV_VEGETATION")
    
    # Weeping Willows along downstream riverbanks
    willow_locs = [
        (12.0, -22.0, 1.2),
        (22.0, -38.0, 1.1),
        (4.0, -18.0, 1.0),
    ]
    for w_i, (wx, wy, w_scale) in enumerate(willow_locs):
        wz = get_terrain_elevation(wx, wy)
        try:
            tree_obj = st.make('tree_stylized', preset='Tree Fantasy Mid', location=(wx, wy, wz), scale=w_scale, collection='ENV_VEGETATION')
        except Exception as e:
            pass
            
    # Silver Birches on upper terraces & windbreak
    birch_locs = [
        (10.0, 26.0, 1.1),
        (18.0, 28.0, 1.2),
        (28.0, 26.0, 1.0),
        (32.0, 18.0, 1.3),
        (6.0, 36.0, 1.1),
        (-18.0, 24.0, 1.0),
    ]
    for b_i, (bx, by, b_scale) in enumerate(birch_locs):
        bz = get_terrain_elevation(bx, by)
        try:
            birch_obj = st.make('tree_stylized', preset='Birch', location=(bx, by, bz), scale=b_scale, collection='ENV_VEGETATION')
        except Exception as e:
            pass

def build_4tier_grassland():
    """
    Constructs the dense 4-tier grassland ecosystem:
    - Tier 1: Micro-clover & creeping groundcover
    - Tier 2: Wildflower meadow (Poppies, Cornflowers, Buttercups)
    - Tier 3: Hero Tall Grass (Foxtail Barley & curved fescue blades)
    - Tier 4: Riparian yellow irises & water lilies
    """
    col = bpy.data.collections.get("ENV_VEGETATION")
    mat_grass = bpy.data.materials.get("M_Anime_Grass_Hero")
    mat_poppy = bpy.data.materials.get("M_Anime_Flower_Poppy")
    mat_cornflower = bpy.data.materials.get("M_Anime_Flower_Cornflower")
    mat_buttercup = bpy.data.materials.get("M_Anime_Flower_Buttercup")
    mat_iris = bpy.data.materials.get("M_Anime_Flower_Iris")
    mat_lily = bpy.data.materials.get("M_Anime_Water_Lily")
    mat_pad = bpy.data.materials.get("M_Anime_Lily_Pad")
    
    # 1. Base Prototype Grass Blade Clump
    mesh_grass = bpy.data.meshes.new("Grass_Clump_Mesh")
    bm_g = bmesh.new()
    
    # Build 12 curved blade tufts
    for b_i in range(14):
        ang = b_i * (2.0 * math.pi / 14.0) + random.uniform(-0.2, 0.2)
        rad = random.uniform(0.04, 0.18)
        bx = rad * math.cos(ang)
        by = rad * math.sin(ang)
        b_height = random.uniform(0.85, 1.25)
        curve_dir = Vector((math.cos(ang), math.sin(ang), 0.0))
        
        # 4 segments per blade with parabolic curve
        v_prev_l = None
        v_prev_r = None
        for seg_i in range(4):
            t = seg_i / 3.0
            cur_z = t * b_height
            cur_offset = (t ** 1.8) * 0.35 * curve_dir
            b_width = (1.0 - t * 0.85) * 0.045
            
            perp = Vector((-curve_dir.y, curve_dir.x, 0.0))
            p_center = Vector((bx, by, cur_z)) + cur_offset
            vl = bm_g.verts.new(p_center + perp * b_width)
            vr = bm_g.verts.new(p_center - perp * b_width)
            
            if v_prev_l and v_prev_r:
                bm_g.faces.new((v_prev_l, v_prev_r, vr, vl))
            v_prev_l = vl
            v_prev_r = vr
            
    bm_g.to_mesh(mesh_grass)
    bm_g.free()
    
    for poly in mesh_grass.polygons:
        poly.use_smooth = True
        
    proto_grass = bpy.data.objects.new("Proto_Grass_Tuft", mesh_grass)
    col.objects.link(proto_grass)
    if mat_grass:
        proto_grass.data.materials.append(mat_grass)
    proto_grass.hide_render = True
    
    # 2. Scatter Tall Grass Tufts across the valley floor using high-density instancing
    # Focus density in hero camera zones: x in [-25, 20], y in [-30, 20]
    grass_parent = bpy.data.objects.new("GRP_Long_Grass_Meadow", None)
    col.objects.link(grass_parent)
    
    num_tufts = 350
    for i in range(num_tufts):
        gx = random.uniform(-30.0, 25.0)
        gy = random.uniform(-32.0, 25.0)
        
        # Avoid river and path
        r_d = river_spline_dist(gx, gy)
        p_d = path_spline_dist(gx, gy)
        if r_d < 3.2 or p_d < 1.1:
            continue
            
        gz = get_terrain_elevation(gx, gy)
        
        # Instance tuft
        inst = bpy.data.objects.new(f"Grass_Tuft_{i}", mesh_grass)
        col.objects.link(inst)
        inst.location = (gx, gy, gz)
        inst.rotation_euler = (random.uniform(-0.08, 0.08), random.uniform(-0.08, 0.08), random.uniform(0, 6.28))
        s_fac = random.uniform(0.85, 1.3)
        inst.scale = (s_fac, s_fac, s_fac * random.uniform(0.9, 1.4))
        inst.parent = grass_parent
        if mat_grass:
            inst.data.materials.append(mat_grass)

    # 3. Wildflowers Scatter (Poppies, Cornflowers, Buttercups)
    flower_parent = bpy.data.objects.new("GRP_Wildflowers", None)
    col.objects.link(flower_parent)
    
    flower_types = [
        ("Poppy", mat_poppy, 0.16),
        ("Cornflower", mat_cornflower, 0.14),
        ("Buttercup", mat_buttercup, 0.13),
    ]
    
    for fl_name, fl_mat, fl_rad in flower_types:
        # Create prototype flower mesh
        mesh_fl = bpy.data.meshes.new(f"Flower_{fl_name}_Mesh")
        bm_f = bmesh.new()
        # Stem
        bmesh.ops.create_cone(
            bm_f, cap_ends=True, cap_tris=False,
            segments=6, radius1=0.015, radius2=0.015, depth=0.65
        )
        # Petals head
        for p_i in range(5):
            p_ang = p_i * (2.0 * math.pi / 5.0)
            bmesh.ops.create_uvsphere(
                bm_f, u_segments=8, v_segments=6,
                radius=fl_rad,
                matrix=Matrix.Translation((0.08 * math.cos(p_ang), 0.08 * math.sin(p_ang), 0.35))
            )
        bm_f.to_mesh(mesh_fl)
        bm_f.free()
        
        for poly in mesh_fl.polygons:
            poly.use_smooth = True
            
        # Scatter 60 instances of each flower type
        for i in range(60):
            fx = random.uniform(-26.0, 22.0)
            fy = random.uniform(-28.0, 20.0)
            if river_spline_dist(fx, fy) < 3.0 or path_spline_dist(fx, fy) < 0.9:
                continue
            fz = get_terrain_elevation(fx, fy)
            
            fl_inst = bpy.data.objects.new(f"Flower_{fl_name}_{i}", mesh_fl)
            col.objects.link(fl_inst)
            fl_inst.location = (fx, fy, fz + 0.3)
            fl_inst.rotation_euler = (random.uniform(-0.15, 0.15), random.uniform(-0.15, 0.15), random.uniform(0, 6.28))
            fl_inst.parent = flower_parent
            if fl_mat:
                fl_inst.data.materials.append(fl_mat)

    # 4. Riparian Yellow Irises & Water Lilies
    riparian_parent = bpy.data.objects.new("GRP_Riparian_Plants", None)
    col.objects.link(riparian_parent)
    
    # Yellow Flag Iris along riverbank
    mesh_iris = bpy.data.meshes.new("Iris_Mesh")
    bm_i = bmesh.new()
    bmesh.ops.create_cone(bm_i, cap_ends=True, cap_tris=False, segments=6, radius1=0.03, radius2=0.01, depth=1.1)
    bmesh.ops.create_uvsphere(bm_i, u_segments=8, v_segments=6, radius=0.18, matrix=Matrix.Translation((0, 0, 0.55)))
    bm_i.to_mesh(mesh_iris)
    bm_i.free()
    
    for i in range(35):
        # Position near riverbank edge
        angle = random.uniform(0, 6.28)
        # Random point along river
        rx = random.uniform(-25.0, 25.0)
        ry = -0.8 * rx + random.choice([-3.8, 3.8])
        rz = get_terrain_elevation(rx, ry)
        
        iris_inst = bpy.data.objects.new(f"Iris_Plant_{i}", mesh_iris)
        col.objects.link(iris_inst)
        iris_inst.location = (rx, ry, rz + 0.5)
        iris_inst.rotation_euler = (0, 0, random.uniform(0, 6.28))
        iris_inst.parent = riparian_parent
        if mat_iris:
            iris_inst.data.materials.append(mat_iris)

    # Floating Water Lily Pads & Flowers on Millpond
    for lp_i in range(18):
        lx = random.uniform(-8.0, 2.0)
        ly = random.uniform(-8.0, 0.0)
        lz = get_water_z(lx, ly) + 0.02
        
        # Lily Pad Disc
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=12, radius=random.uniform(0.28, 0.45), depth=0.02,
            location=(lx, ly, lz)
        )
        pad = bpy.context.active_object
        pad.name = f"PROP_LilyPad_{lp_i}"
        pad.parent = riparian_parent
        if mat_pad:
            pad.data.materials.append(mat_pad)
        for c in pad.users_collection:
            c.objects.unlink(pad)
        col.objects.link(pad)
        
        # Lily Flower on half of them
        if lp_i % 2 == 0:
            bpy.ops.mesh.primitive_uv_sphere_add(
                radius=0.12,
                location=(lx, ly, lz + 0.08)
            )
            l_fl = bpy.context.active_object
            l_fl.name = f"PROP_LilyFlower_{lp_i}"
            l_fl.parent = riparian_parent
            if mat_lily:
                l_fl.data.materials.append(mat_lily)
            for c in l_fl.users_collection:
                c.objects.unlink(l_fl)
            col.objects.link(l_fl)

# -------------------------------------------------------------------------
# 7. RIVERBED BOULDERS & STREAM ROCKS
# -------------------------------------------------------------------------

def build_river_rocks():
    """Places procedural river boulders and gravel stones along the stream bed."""
    col = bpy.data.collections.get("ENV_ROCKS")
    mat_stone = bpy.data.materials.get("M_Stone_Sandstone")
    
    rock_locations = [
        (-2.0, -4.8, 1.4),   # Near bridge pier
        (-4.5, -3.2, 1.1),   # Upstream bridge
        (-9.0, 1.5, 1.6),    # Near millwheel plunge
        (-14.0, 5.5, 1.3),   # Upper stream cascade
        (4.0, -12.0, 1.5),   # Downstream bend
        (12.0, -24.0, 1.2),  # Lower shallows
        (18.0, -32.0, 1.7),  # Lower boulders
    ]
    
    for r_i, (rx, ry, r_size) in enumerate(rock_locations):
        rz = get_terrain_elevation(rx, ry)
        try:
            rock_obj = st.make(
                'rock',
                seed=r_i + 1,
                size=r_size,
                slice_strength=1.8,
                cut_radius=1.8,
                cut_distance_min=1.25,
                slice_scale=[0.8, 0.8, 0.6],
                voronoi_scale=[0.8, 0.8, 0.6],
                location=(rx, ry, rz - 0.15),
                collection='ENV_ROCKS'
            )
            if mat_stone:
                st.apply_material(rock_obj, mat_stone)
        except Exception as e:
            # Fallback procedural rock
            bpy.ops.mesh.primitive_uv_sphere_add(
                segments=12, ring_count=8, radius=r_size * 0.5,
                location=(rx, ry, rz + 0.1)
            )
            r_fb = bpy.context.active_object
            r_fb.scale = (1.2, 0.9, 0.65)
            bpy.ops.object.transform_apply(scale=True)
            if mat_stone:
                r_fb.data.materials.append(mat_stone)
            for c in r_fb.users_collection:
                c.objects.unlink(r_fb)
            col.objects.link(r_fb)

# -------------------------------------------------------------------------
# 8. LIVING FAUNA, PARTICLES & STORYTELLING DETAILS
# -------------------------------------------------------------------------

def build_living_details():
    """
    Adds kinetic life and environmental storytelling:
    - Sleeping calico cat on sunlit stone windowsill
    - Barn swallows swooping across the river valley
    - Colorful fluttering butterflies over flower meadow
    - Airborne dandelion seeds (pappi) and floating golden sun motes
    """
    col = bpy.data.collections.get("ENV_VFX_LIFE")
    mat_buttercup = bpy.data.materials.get("M_Anime_Flower_Buttercup")
    mat_poppy = bpy.data.materials.get("M_Anime_Flower_Poppy")
    mat_cornflower = bpy.data.materials.get("M_Anime_Flower_Cornflower")
    mat_linen = bpy.data.materials.get("M_White_Linen")
    mat_timber = bpy.data.materials.get("M_Timber_HistoricOak")
    
    # 1. Sleeping Calico Cat on sunlit stone ledge near watermill entrance
    cat_x, cat_y = -3.2, 2.8
    cat_z = get_terrain_elevation(cat_x, cat_y) + 1.2
    
    # Body
    bpy.ops.mesh.primitive_uv_sphere_add(
        radius=0.18,
        location=(cat_x, cat_y, cat_z)
    )
    cat_body = bpy.context.active_object
    cat_body.name = "ANIMA_Sleeping_Cat_Body"
    cat_body.scale = (1.4, 0.9, 0.7)
    bpy.ops.object.transform_apply(scale=True)
    if mat_linen:
        cat_body.data.materials.append(mat_linen)
    for c in cat_body.users_collection:
        c.objects.unlink(cat_body)
    col.objects.link(cat_body)
    
    # Head & Ears
    bpy.ops.mesh.primitive_uv_sphere_add(
        radius=0.11,
        location=(cat_x + 0.18, cat_y, cat_z + 0.05)
    )
    cat_head = bpy.context.active_object
    cat_head.name = "ANIMA_Sleeping_Cat_Head"
    if mat_buttercup:
        cat_head.data.materials.append(mat_buttercup)
    for c in cat_head.users_collection:
        c.objects.unlink(cat_head)
    col.objects.link(cat_head)

    # 2. Barn Swallows swooping across the river
    swallow_paths = [
        (Vector((-5.0, -10.0, 3.5)), Vector((0.15, -0.2, 0.45))),
        (Vector((2.0, -16.0, 4.2)), Vector((0.1, -0.3, 0.65))),
    ]
    for sw_i, (pos, rot) in enumerate(swallow_paths):
        mesh_sw = bpy.data.meshes.new(f"Swallow_Mesh_{sw_i}")
        bm_sw = bmesh.new()
        # Slender body
        bmesh.ops.create_cone(bm_sw, cap_ends=True, cap_tris=False, segments=6, radius1=0.06, radius2=0.01, depth=0.45)
        # Swept wings
        v_w1 = bm_sw.verts.new((-0.6, 0.1, 0.05))
        v_w2 = bm_sw.verts.new((0.6, 0.1, 0.05))
        v_wmid = bm_sw.verts.new((0.0, -0.1, 0.05))
        bm_sw.faces.new((v_w1, v_wmid, v_w2))
        bm_sw.to_mesh(mesh_sw)
        bm_sw.free()
        
        swallow = bpy.data.objects.new(f"ANIMA_Swallow_{sw_i}", mesh_sw)
        col.objects.link(swallow)
        swallow.location = pos
        swallow.rotation_euler = (rot.x, rot.y, rot.z)
        if mat_timber:
            swallow.data.materials.append(mat_timber)

    # 3. Fluttering Butterflies over flower patches
    butterfly_locs = [
        (-8.0, -14.0, 1.4, mat_cornflower),  # Common Blue
        (-12.0, -18.0, 1.6, mat_buttercup),  # Swallowtail
        (-6.0, -8.0, 1.2, mat_linen),        # Cabbage White
        (-15.0, -12.0, 1.8, mat_poppy),      # Red Admiral
        (6.0, -6.0, 1.5, mat_cornflower),
    ]
    for bf_i, (bx, by, b_height, b_mat) in enumerate(butterfly_locs):
        bz = get_terrain_elevation(bx, by) + b_height
        mesh_bf = bpy.data.meshes.new(f"Butterfly_Mesh_{bf_i}")
        bm_bf = bmesh.new()
        # 2 Angled wings
        v_root1 = bm_bf.verts.new((0.0, -0.05, 0.0))
        v_root2 = bm_bf.verts.new((0.0, 0.05, 0.0))
        v_left = bm_bf.verts.new((-0.18, 0.0, 0.12))
        v_right = bm_bf.verts.new((0.18, 0.0, 0.12))
        bm_bf.faces.new((v_root1, v_left, v_root2))
        bm_bf.faces.new((v_root2, v_right, v_root1))
        bm_bf.to_mesh(mesh_bf)
        bm_bf.free()
        
        bf = bpy.data.objects.new(f"ANIMA_Butterfly_{bf_i}", mesh_bf)
        col.objects.link(bf)
        bf.location = (bx, by, bz)
        bf.rotation_euler = (random.uniform(-0.3, 0.3), random.uniform(-0.3, 0.3), random.uniform(0, 6.28))
        if b_mat:
            bf.data.materials.append(b_mat)

    # 4. Airborne Dandelion Seeds (Pappi) drifting across the golden sunbeams
    for d_i in range(35):
        dx = random.uniform(-20.0, 15.0)
        dy = random.uniform(-25.0, 10.0)
        dz = get_terrain_elevation(dx, dy) + random.uniform(0.6, 3.5)
        
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=6, ring_count=4,
            radius=0.035,
            location=(dx, dy, dz)
        )
        dand = bpy.context.active_object
        dand.name = f"VFX_Dandelion_Seed_{d_i}"
        if mat_linen:
            dand.data.materials.append(mat_linen)
        for c in dand.users_collection:
            c.objects.unlink(dand)
        col.objects.link(dand)

# -------------------------------------------------------------------------
# 9. MONUMENTAL SKY & SHINKAI CUMULUS CLOUDS
# -------------------------------------------------------------------------

def build_monumental_sky():
    """Constructs painterly Shinkai-style cumulus cloud formations in the background."""
    col = bpy.data.collections.get("ENV_DETAILS")
    mat_smoke = bpy.data.materials.get("M_Stylized_Smoke")
    
    # Hero Towering Cumulus Clouds in North-East background
    cloud_clusters = [
        # Major Anvil Cumulus Block 1
        (25.0, 65.0, 32.0, 14.0, (1.6, 1.2, 1.5)),
        (38.0, 58.0, 36.0, 16.0, (1.8, 1.4, 1.6)),
        (12.0, 72.0, 28.0, 12.0, (1.4, 1.1, 1.3)),
        # Fluffy midground puffs
        (-35.0, 60.0, 26.0, 10.0, (1.5, 1.0, 1.2)),
        (-50.0, 45.0, 22.0, 12.0, (1.3, 1.2, 1.1)),
    ]
    
    for c_i, (cx, cy, cz, crad, cscale) in enumerate(cloud_clusters):
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=16, ring_count=12,
            radius=crad,
            location=(cx, cy, cz)
        )
        cloud = bpy.context.active_object
        cloud.name = f"GEO_Cumulus_Cloud_{c_i}"
        cloud.scale = cscale
        bpy.ops.object.transform_apply(scale=True)
        for p in cloud.data.polygons:
            p.use_smooth = True
        if mat_smoke:
            cloud.data.materials.append(mat_smoke)
        for c in cloud.users_collection:
            c.objects.unlink(cloud)
        col.objects.link(cloud)

# -------------------------------------------------------------------------
# 10. CINEMATIC LIGHTING & ATMOSPHERE
# -------------------------------------------------------------------------

def setup_cinematic_lighting():
    """
    Configures Golden Magic Hour (L'Heure d'Or) NPR lighting:
    - Sun Altitude: 18.5°, Azimuth: 245° (South-West)
    - Key Sun: 2700K warm honey-amber (#FFAE42)
    - Sky Dome: 7200K cerulean / lilac ambient fill (#5B7FBA)
    """
    col = bpy.data.collections.get("ENV_LIGHTING")
    
    # 1. Primary Directional Sun Key Light
    sun_data = bpy.data.lights.new(name="SUN_Golden_Key", type='SUN')
    sun_data.energy = 4.8
    sun_data.color = (1.0, 0.72, 0.32) # Warm honey amber 2700K
    sun_data.angle = math.radians(1.2) # Soft shadow penumbra
    
    sun_obj = bpy.data.objects.new("SUN_Golden_Key", sun_data)
    col.objects.link(sun_obj)
    
    # Solar geometry: Azimuth 245° (SW), Altitude 18.5°
    sun_obj.rotation_euler = (
        math.radians(18.5),
        math.radians(12.0),
        math.radians(245.0)
    )
    
    # 2. Cerulean / Lilac Ambient Sky World
    world = bpy.context.scene.world
    if world is None:
        world = bpy.data.worlds.new("Anime_World")
        bpy.context.scene.world = world
    world.use_nodes = True
    w_nodes = world.node_tree.nodes
    w_links = world.node_tree.links
    w_nodes.clear()
    
    w_out = w_nodes.new('ShaderNodeOutputWorld')
    w_bg = w_nodes.new('ShaderNodeBackground')
    w_bg.inputs['Color'].default_value = (0.36, 0.50, 0.73, 1.0) # Cerulean / Periwinkle 7200K
    w_bg.inputs['Strength'].default_value = 1.15
    w_links.new(w_bg.outputs['Background'], w_out.inputs['Surface'])

# -------------------------------------------------------------------------
# 11. CINEMATIC CAMERAS SETUP
# -------------------------------------------------------------------------

def setup_cinematic_cameras():
    """Sets up the 4 cinematic camera compositions defined in the shot list."""
    col = bpy.data.collections.get("ENV_CAMERAS")
    
    # 1. HERO MASTER ESTABLISHING (28mm Wide-Angle)
    # Positioned at foreground left (-14, -18, +2.2), framing oak branch, S-curve path, bridge, and watermill
    cam1_data = bpy.data.cameras.new("CAM_01_Hero_Establishing_28mm")
    cam1_data.lens = 28.0
    cam1_data.clip_start = 0.1
    cam1_data.clip_end = 400.0
    
    cam1_obj = bpy.data.objects.new("CAM_01_Hero_Establishing", cam1_data)
    col.objects.link(cam1_obj)
    cam1_obj.location = (-13.5, -18.5, 2.4)
    # Pitched slightly up to frame the sky and oak canopy
    cam1_obj.rotation_euler = (math.radians(82.0), math.radians(0.0), math.radians(-32.0))
    
    # Set as active scene camera
    bpy.context.scene.camera = cam1_obj
    
    # 2. RIVERSIDE WATERMILL (50mm Prime)
    cam2_data = bpy.data.cameras.new("CAM_02_Riverside_Watermill_50mm")
    cam2_data.lens = 50.0
    cam2_obj = bpy.data.objects.new("CAM_02_Riverside_Watermill", cam2_data)
    col.objects.link(cam2_obj)
    cam2_obj.location = (-4.8, -3.2, 0.8)
    cam2_obj.rotation_euler = (math.radians(86.0), math.radians(0.0), math.radians(-15.0))
    
    # 3. BAKERY LANE (85mm Telephoto)
    cam3_data = bpy.data.cameras.new("CAM_03_Bakery_Lane_85mm")
    cam3_data.lens = 85.0
    cam3_obj = bpy.data.objects.new("CAM_03_Bakery_Lane", cam3_data)
    col.objects.link(cam3_obj)
    cam3_obj.location = (2.0, 1.0, 3.2)
    cam3_obj.rotation_euler = (math.radians(85.0), math.radians(0.0), math.radians(45.0))

# -------------------------------------------------------------------------
# MASTER BUILD PIPELINE
# -------------------------------------------------------------------------

def main():
    print("=== BUILDING VAL D'ORÉE-SUR-L'AUBE (ANIME EUROPEAN VILLAGE) ===")
    reset_scene()
    
    print("[1/10] Building NPR Shader Materials...")
    build_all_materials()
    
    print("[2/10] Generating Continuous Landscape Topography & Terracing...")
    ground = build_terrain()
    water = build_water_surface()
    build_terrace_retaining_walls()
    
    print("[3/10] Constructing Humpback Stone Bridge...")
    create_humpback_bridge(x=-3.0, y=-4.0, angle_rad=0.35)
    
    print("[4/10] Constructing Hero Watermill Cottage & 2.4m Timber Wheel...")
    create_watermill_cottage(x=-8.5, y=4.5, angle_rad=-0.45)
    
    print("[5/10] Constructing Village Bakery, Hearth Chimney & Wisteria Porch...")
    create_bakery_apothecary(x=8.5, y=10.5, angle_rad=0.25)
    
    print("[6/10] Constructing Midground Village Settlement Cottages...")
    create_village_cottages()
    
    print("[7/10] Constructing Storytelling Props (Well, Drying Shed, Baker Cart, Clothesline)...")
    create_timber_drying_shed(x=14.0, y=3.5, angle_rad=-0.2)
    create_village_well(x=3.5, y=7.0)
    create_baker_handcart(x=-5.5, y=-7.5, angle_rad=0.55)
    create_billowing_clothesline(x1=6.0, y1=14.0, x2=11.5, y2=16.5)
    create_fences_and_gardens()
    
    print("[8/10] Generating Hero Oak Tree & 4-Tier Dense Botanical Ecosystem...")
    create_hero_white_oak(x=-13.5, y=-9.5)
    build_vegetation_and_trees()
    build_4tier_grassland()
    build_river_rocks()
    
    print("[9/10] Spawning Living Micro-Fauna, Swallows & Drifting Seeds...")
    build_living_details()
    build_monumental_sky()
    
    print("[10/10] Configuring Golden Magic Hour Lighting & Cinematic Cameras...")
    setup_cinematic_lighting()
    setup_cinematic_cameras()
    
    print("=== EXPORTING SCENE.BLEND ===")
    st.export_blend("scene.blend")
    print("=== BUILD COMPLETE SUCCESSFULLY ===")

if __name__ == "__main__":
    main()
