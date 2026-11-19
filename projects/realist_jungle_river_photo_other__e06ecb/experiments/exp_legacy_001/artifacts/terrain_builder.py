import bpy
import bmesh
import math
from mathutils import Vector, Matrix, Euler
import materials_lib

def river_cx(y):
    # Pronounced, organic S-curve fluvial meander
    # Sweeps from upper right down across center to lower left
    return 3.0 + 20.0 * math.sin(y * 0.032 + 0.3) + 5.0 * math.cos(y * 0.065)

def river_w(y):
    # Channel width naturally varies between 22m and 32m
    return 26.0 + 4.5 * math.sin(y * 0.05 + 0.8)

def get_terrain_z(x, y):
    cx = river_cx(y)
    w = river_w(y)
    xl = cx - w * 0.5
    xr = cx + w * 0.5
    
    # Left Bank: Rainforest High Plateau & Undercut Clay Cliff
    if x < xl:
        d = xl - x
        # Steep clay cut-bank bluff (65-85 deg)
        z_cliff = 5.8 * math.tanh(d / 1.2)
        # Undulating plateau
        z_plat = 5.8 + 0.85 * math.sin(x * 0.04) * math.cos(y * 0.035) + 0.45 * math.sin((x - y) * 0.025)
        z = z_cliff + (z_plat - 5.8) * min(1.0, d / 4.0)
        
        # Sheared Slump Blocks along outer bank
        s1 = math.exp(-((x - (xl + 0.9))**2 + (y - (-4.0))**2) / 4.5) * 1.10
        s2 = math.exp(-((x - (xl + 1.1))**2 + (y - 24.0)**2) / 5.5) * 1.35
        s3 = math.exp(-((x - (xl + 0.8))**2 + (y - (-30.0))**2) / 5.0) * 0.95
        return z + s1 + s2 + s3
        
    # Right Bank: Savanna Point Bar & Tallgrass Floodplain
    elif x > xr:
        d = x - xr
        # Gentle depositional point bar slope (3-8 deg) rising to +2.2m
        z_slope = 2.2 * (min(1.0, d / 10.0) ** 0.85)
        # Rolling savanna grassland plain
        z_plain = 2.2 + 0.60 * math.sin(x * 0.035) + 0.45 * math.cos(y * 0.03) + 0.35 * math.sin((x + y) * 0.04)
        z = z_slope + (z_plain - 2.2) * min(1.0, max(0.0, (d - 7.0) / 14.0))
        
        # Animal drinking trail: 45cm wide depression winding down to water
        trail_dist = abs((y + 10.0) - 0.30 * (x - xr))
        if d < 18.0 and trail_dist < 0.65:
            trail_dip = 0.20 * (math.cos(trail_dist / 0.65 * math.pi * 0.5) ** 2)
            z -= trail_dip
        return z
        
    # Riverbed Bathymetry
    else:
        u = (x - xl) / w # 0 (left cut-bank) to 1 (right point bar)
        # Asymmetrical thalweg profile (deepest at u=0.14, depth -2.8m hugging left bluff)
        if u < 0.14:
            t = u / 0.14
            z = -0.6 - 2.2 * (math.sin(t * math.pi * 0.5) ** 1.5)
        else:
            t = (u - 0.14) / 0.86
            z = -2.8 + 2.8 * (t ** 0.85)
        # Substrate ripples & alluvial shoals
        z += 0.06 * math.sin(x * 0.6 + y * 0.25)
        return z

def build_terrain_mesh(collection, size=220.0, res=260):
    bm = bmesh.new()
    half = size * 0.5
    step = size / res
    
    verts = []
    for i in range(res + 1):
        row = []
        x = -half + i * step
        for j in range(res + 1):
            y = -half + j * step
            z = get_terrain_z(x, y)
            
            # Feather outer borders so terrain transitions smoothly
            border_dist = min(half - abs(x), half - abs(y))
            if border_dist < 18.0:
                feather = (border_dist / 18.0) ** 0.5
                z = z * feather
                
            v = bm.verts.new(Vector((x, y, z)))
            row.append(v)
        verts.append(row)
        
    for i in range(res):
        for j in range(res):
            v1 = verts[i][j]
            v2 = verts[i+1][j]
            v3 = verts[i+1][j+1]
            v4 = verts[i][j+1]
            bm.faces.new((v1, v2, v3, v4))
            
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    
    mesh = bpy.data.meshes.new("Mesh_Terrain_Ecotone")
    bm.to_mesh(mesh)
    bm.free()
    
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()
    
    obj = bpy.data.objects.new("Terrain_Ecotone_Master", mesh)
    mat = materials_lib.create_terrain_shader()
    obj.data.materials.append(mat)
    collection.objects.link(obj)
    return obj

def build_river_water_mesh(collection, size=220.0, res=80):
    bm = bmesh.new()
    half = size * 0.5
    step = size / res
    
    verts = []
    for i in range(res + 1):
        row = []
        x = -half + i * step
        for j in range(res + 1):
            y = -half + j * step
            v = bm.verts.new(Vector((x, y, 0.0)))
            row.append(v)
        verts.append(row)
        
    for i in range(res):
        for j in range(res):
            v1 = verts[i][j]
            v2 = verts[i+1][j]
            v3 = verts[i+1][j+1]
            v4 = verts[i][j+1]
            bm.faces.new((v1, v2, v3, v4))
            
    mesh = bpy.data.meshes.new("Mesh_River_Water")
    bm.to_mesh(mesh)
    bm.free()
    
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()
    
    obj = bpy.data.objects.new("Water_Surface_Manifold", mesh)
    mat = materials_lib.create_river_water_shader()
    obj.data.materials.append(mat)
    collection.objects.link(obj)
    return obj
