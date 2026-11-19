"""
Coppi Terracotta Roofs & Drainage systems for 'The Rooftop Haven of the Sunlit Felines'.
"""

import bpy
import bmesh
import math
import random
from mathutils import Vector, Matrix, Euler

def create_single_coppo_tile_mesh(name="Coppo_Tile"):
    """
    Creates one standard tapered barrel tile (coppo): 42cm length, curved cross-section.
    """
    bm = bmesh.new()
    length = 0.42
    r_wide = 0.085
    r_narrow = 0.068
    thickness = 0.014
    segs = 8
    
    # Generate outer and inner arc profile along length
    for y_idx, (y_pos, r_rad) in enumerate([(0.0, r_wide), (length, r_narrow)]):
        for i in range(segs + 1):
            ang = math.pi * (i / segs)
            x_out = math.cos(ang) * r_rad
            z_out = math.sin(ang) * r_rad
            x_in = math.cos(ang) * (r_rad - thickness)
            z_in = math.sin(ang) * (r_rad - thickness)
            
            bm.verts.new(Vector((x_out, y_pos, z_out)))
            bm.verts.new(Vector((x_in, y_pos, z_in)))
            
    bm.verts.ensure_lookup_table()
    num_pts_per_end = (segs + 1) * 2
    for i in range(segs):
        v0 = bm.verts[i * 2]
        v1 = bm.verts[(i + 1) * 2]
        v2 = bm.verts[num_pts_per_end + (i + 1) * 2]
        v3 = bm.verts[num_pts_per_end + i * 2]
        bm.faces.new([v0, v1, v2, v3])
        
        vi0 = bm.verts[i * 2 + 1]
        vi1 = bm.verts[(i + 1) * 2 + 1]
        vi2 = bm.verts[num_pts_per_end + (i + 1) * 2 + 1]
        vi3 = bm.verts[num_pts_per_end + i * 2 + 1]
        bm.faces.new([vi0, vi3, vi2, vi1])
        
    bm.faces.new([bm.verts[0], bm.verts[num_pts_per_end], bm.verts[num_pts_per_end + 1], bm.verts[1]])
    i_r = segs * 2
    bm.faces.new([bm.verts[i_r], bm.verts[i_r + 1], bm.verts[num_pts_per_end + i_r + 1], bm.verts[num_pts_per_end + i_r]])
    
    for i in range(segs):
        bm.faces.new([bm.verts[i*2], bm.verts[i*2+1], bm.verts[(i+1)*2+1], bm.verts[(i+1)*2]])
        bm.faces.new([bm.verts[num_pts_per_end+i*2], bm.verts[num_pts_per_end+(i+1)*2], bm.verts[num_pts_per_end+(i+1)*2+1], bm.verts[num_pts_per_end+i*2+1]])
        
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    return mesh

def create_coppi_roof(origin, width_x, length_y, slope_angle_deg, slope_dir_x, mats, name_prefix="Roof", collection=None):
    """
    Creates an authentic Mediterranean coppi roof with pan tiles (canali) and cover tiles (embrici).
    """
    if collection is None:
        collection = bpy.context.scene.collection
        
    mat_tile = mats.get("terracotta", mats.get("wood_chestnut"))
    tile_mesh = create_single_coppo_tile_mesh("Base_Coppo_Tile")
    
    rad_slope = math.radians(slope_angle_deg)
    col_spacing = 0.165
    row_step = 0.35
    
    num_cols = max(2, int(width_x / col_spacing))
    num_rows = max(2, int(length_y / row_step))
    
    bm_combined = bmesh.new()
    
    for c in range(num_cols):
        gx = origin[0] + (c - num_cols * 0.5) * col_spacing
        for r in range(num_rows):
            gy = origin[1] + (r - num_rows * 0.5) * row_step
            gz = origin[2] - (c * col_spacing) * math.sin(rad_slope) * slope_dir_x
            
            # 1. Pan tile (canale)
            pan_mat = Matrix.Translation(Vector((gx, gy, gz))) @ \
                      Matrix.Rotation(math.radians(-slope_dir_x * slope_angle_deg), 4, 'Y') @ \
                      Matrix.Rotation(math.pi, 4, 'Y') @ \
                      Matrix.Rotation(random.uniform(-0.04, 0.04), 4, 'Z')
                      
            bm_temp = bmesh.new()
            bm_temp.from_mesh(tile_mesh)
            bm_temp.transform(pan_mat)
            vmap = {v: bm_combined.verts.new(v.co) for v in bm_temp.verts}
            for f in bm_temp.faces:
                bm_combined.faces.new([vmap[v] for v in f.verts])
            bm_temp.free()
            
            # 2. Cover tile (embrice)
            cov_gx = gx + (col_spacing * 0.5)
            cov_gz = gz - (col_spacing * 0.5) * math.sin(rad_slope) * slope_dir_x + 0.045
            
            cov_mat = Matrix.Translation(Vector((cov_gx, gy, cov_gz))) @ \
                      Matrix.Rotation(math.radians(slope_dir_x * slope_angle_deg), 4, 'Y') @ \
                      Matrix.Rotation(random.uniform(-0.04, 0.04), 4, 'Z')
                      
            bm_temp2 = bmesh.new()
            bm_temp2.from_mesh(tile_mesh)
            bm_temp2.transform(cov_mat)
            vmap2 = {v: bm_combined.verts.new(v.co) for v in bm_temp2.verts}
            for f in bm_temp2.faces:
                bm_combined.faces.new([vmap2[v] for v in f.verts])
            bm_temp2.free()
            
    mesh_roof = bpy.data.meshes.new(f"{name_prefix}_Coppi_Mesh")
    bm_combined.to_mesh(mesh_roof)
    bm_combined.free()
    
    obj_roof = bpy.data.objects.new(f"{name_prefix}_Coppi_Tiles", mesh_roof)
    obj_roof.data.materials.append(mat_tile)
    collection.objects.link(obj_roof)
    for p in mesh_roof.polygons:
        p.use_smooth = True
        
    return obj_roof

def create_ridge_capping(start_pt, end_pt, mats, name="Roof_Ridge_Crest", collection=None):
    """
    Creates large semicircular ridge capping tiles (coppi di colmo) along the apex line.
    """
    if collection is None:
        collection = bpy.context.scene.collection
        
    p1 = Vector(start_pt)
    p2 = Vector(end_pt)
    ridge_vec = p2 - p1
    length = ridge_vec.length
    dir_u = ridge_vec.normalized()
    
    mat_tile = mats.get("terracotta", mats.get("wood_chestnut"))
    tile_mesh = create_single_coppo_tile_mesh("Ridge_Crest_Tile")
    
    step = 0.38
    num_tiles = max(2, int(length / step))
    yaw = math.atan2(dir_u.y, dir_u.x) - math.pi/2
    
    bm_ridge = bmesh.new()
    for i in range(num_tiles):
        t = i / max(1, num_tiles - 1)
        pos = p1 + dir_u * (t * length)
        
        s_mat = Matrix.Scale(1.25, 4)
        r_mat = Matrix.Rotation(yaw + random.uniform(-0.03, 0.03), 4, 'Z')
        t_mat = Matrix.Translation(pos)
        trans = t_mat @ r_mat @ s_mat
        
        bm_temp = bmesh.new()
        bm_temp.from_mesh(tile_mesh)
        bm_temp.transform(trans)
        vmap = {v: bm_ridge.verts.new(v.co) for v in bm_temp.verts}
        for f in bm_temp.faces:
            bm_ridge.faces.new([vmap[v] for v in f.verts])
        bm_temp.free()
        
    mesh_ridge = bpy.data.meshes.new(f"{name}_Mesh")
    bm_ridge.to_mesh(mesh_ridge)
    bm_ridge.free()
    
    obj_ridge = bpy.data.objects.new(name, mesh_ridge)
    obj_ridge.data.materials.append(mat_tile)
    collection.objects.link(obj_ridge)
    for p in mesh_ridge.polygons:
        p.use_smooth = True
    return obj_ridge

def create_copper_gutter_and_downpipe(start_pt, end_pt, downpipe_ground_z, mats, collection=None):
    """
    Creates rolled-edge verdigris copper gutter along eave and downpipe to alley.
    """
    if collection is None:
        collection = bpy.context.scene.collection
        
    p1 = Vector(start_pt)
    p2 = Vector(end_pt)
    gutter_vec = p2 - p1
    length = gutter_vec.length
    dir_u = gutter_vec.normalized()
    perp_u = Vector((-dir_u.y, dir_u.x, 0)).normalized()
    
    mat_copper = mats.get("copper_patina", mats.get("wrought_iron"))
    
    # 1. Gutter U-profile along eave
    curve_gut = bpy.data.curves.new("Copper_Gutter_Curve", type='CURVE')
    curve_gut.dimensions = '3D'
    curve_gut.bevel_depth = 0.065
    curve_gut.bevel_resolution = 4
    
    spline = curve_gut.splines.new('POLY')
    spline.points.add(1)
    spline.points[0].co = (p1.x, p1.y, p1.z, 1.0)
    spline.points[1].co = (p2.x, p2.y, p2.z, 1.0)
    
    obj_gut = bpy.data.objects.new("Eave_Copper_Gutter", curve_gut)
    obj_gut.data.materials.append(mat_copper)
    collection.objects.link(obj_gut)
    
    # 2. Downpipe (Vertical cylinder with swan-neck bend at top)
    curve_pipe = bpy.data.curves.new("Verdigris_Downpipe_Curve", type='CURVE')
    curve_pipe.dimensions = '3D'
    curve_pipe.bevel_depth = 0.045
    curve_pipe.bevel_resolution = 4
    
    spline_pipe = curve_pipe.splines.new('BEZIER')
    pipe_top = p1 + Vector((0, 0.1, 0))
    pipe_wall = pipe_top + Vector((-perp_u.x * 0.15, -perp_u.y * 0.15, -0.3))
    pipe_bot = Vector((pipe_wall.x, pipe_wall.y, downpipe_ground_z))
    
    pts = [pipe_top, pipe_wall, pipe_bot]
    spline_pipe.bezier_points.add(len(pts) - 1)
    for i, pt in enumerate(pts):
        bp = spline_pipe.bezier_points[i]
        bp.co = pt
        bp.handle_left_type = 'AUTO'
        bp.handle_right_type = 'AUTO'
        
    obj_pipe = bpy.data.objects.new("Verdigris_Downpipe", curve_pipe)
    obj_pipe.data.materials.append(mat_copper)
    collection.objects.link(obj_pipe)
    
    # 3. Wall mounting brackets along downpipe
    num_brackets = 4
    for b in range(num_brackets):
        bz = downpipe_ground_z + (b + 0.5) * ((pipe_wall.z - downpipe_ground_z) / num_brackets)
        bm_b = bmesh.new()
        bmesh.ops.create_cone(bm_b, cap_ends=True, segments=8, radius1=0.055, radius2=0.055, depth=0.02)
        mesh_b = bpy.data.meshes.new("Pipe_Bracket_Mesh")
        bm_b.to_mesh(mesh_b)
        bm_b.free()
        obj_b = bpy.data.objects.new("Downpipe_Bracket", mesh_b)
        obj_b.location = (pipe_wall.x, pipe_wall.y, bz)
        obj_b.data.materials.append(mats.get("wrought_iron", mat_copper))
        collection.objects.link(obj_b)
        
    return obj_gut, obj_pipe

print("scene_roof module loaded.")
