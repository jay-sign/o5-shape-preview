"""
Ligurian Coastal Architecture & Structural systems for 'The Rooftop Haven of the Sunlit Felines'.
"""

import bpy
import bmesh
import math
import random
from mathutils import Vector, Matrix, Euler

def create_carved_stone_corbel(location, length=0.6, height=0.45, width=0.18, mats=None, collection=None):
    """Creates an ornate carved sandstone corbel bracket supporting balconies/eaves."""
    if collection is None:
        collection = bpy.context.scene.collection
    if mats is None:
        mats = {}
        
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x = (v.co.x - 0.5) * length
        v.co.y *= width
        v.co.z = (v.co.z - 0.5) * height
        # Carve lower corner to give nice bracket curve
        if v.co.x < -length * 0.3 and v.co.z < -height * 0.3:
            v.co.x *= 0.6
            v.co.z *= 0.6
            
    mesh = bpy.data.meshes.new("Stone_Corbel_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    
    obj = bpy.data.objects.new("Carved_Stone_Corbel", mesh)
    obj.location = location
    obj.data.materials.append(mats.get("limestone", mats.get("terracotta")))
    collection.objects.link(obj)
    for p in mesh.polygons:
        p.use_smooth = True
    return obj

def create_wrought_iron_railing(location, width, height, rot_z, mats, collection=None):
    """Creates an ornate hand-forged wrought iron railing with scrolls and balusters."""
    if collection is None:
        collection = bpy.context.scene.collection
        
    mat_iron = mats.get("wrought_iron", mats.get("metal_rusted"))
    rot_mat = Matrix.Rotation(rot_z, 4, 'Z')
    
    # 1. Top and Bottom Rail Bars
    curve_rails = bpy.data.curves.new("Railing_Bars_Curve", type='CURVE')
    curve_rails.dimensions = '3D'
    curve_rails.bevel_depth = 0.018
    curve_rails.bevel_resolution = 3
    
    # Top handrail
    sp_top = curve_rails.splines.new('POLY')
    sp_top.points.add(1)
    sp_top.points[0].co = (-width * 0.5, 0, height, 1.0)
    sp_top.points[1].co = (width * 0.5, 0, height, 1.0)
    
    # Bottom bottom bar
    sp_bot = curve_rails.splines.new('POLY')
    sp_bot.points.add(1)
    sp_bot.points[0].co = (-width * 0.5, 0, 0.08, 1.0)
    sp_bot.points[1].co = (width * 0.5, 0, 0.08, 1.0)
    
    # Vertical balusters and ornamental scrolls
    num_balusters = max(3, int(width / 0.18))
    for b in range(num_balusters + 1):
        bx = -width * 0.5 + (b / num_balusters) * width
        sp_v = curve_rails.splines.new('POLY')
        sp_v.points.add(1)
        sp_v.points[0].co = (bx, 0, 0.02, 1.0)
        sp_v.points[1].co = (bx, 0, height, 1.0)
        
        # Add decorative spiral scroll between balusters
        if b < num_balusters:
            cx = bx + (0.5 * width / num_balusters)
            sp_s = curve_rails.splines.new('BEZIER')
            pts = [
                Vector((cx - 0.035, 0, height * 0.45)),
                Vector((cx, 0, height * 0.70)),
                Vector((cx + 0.035, 0, height * 0.45)),
                Vector((cx, 0, height * 0.25)),
                Vector((cx - 0.02, 0, height * 0.45))
            ]
            sp_s.bezier_points.add(len(pts) - 1)
            for pi, pt in enumerate(pts):
                sp_s.bezier_points[pi].co = pt
                sp_s.bezier_points[pi].handle_left_type = 'AUTO'
                sp_s.bezier_points[pi].handle_right_type = 'AUTO'
                
    obj_rail = bpy.data.objects.new("Wrought_Iron_Railing", curve_rails)
    obj_rail.location = location
    obj_rail.rotation_euler = (0, 0, rot_z)
    obj_rail.data.materials.append(mat_iron)
    collection.objects.link(obj_rail)
    return obj_rail

def create_stone_balcony(location, width, depth, rot_z, mats, collection=None):
    """Creates a cantilevered stone balcony with slate floor, corbels, and wrought iron railings."""
    if collection is None:
        collection = bpy.context.scene.collection
        
    loc = Vector(location)
    mat_stone = mats.get("limestone", mats.get("terracotta"))
    
    # Balcony floor slab (slate/limestone)
    bm_slab = bmesh.new()
    bmesh.ops.create_cube(bm_slab, size=1.0)
    for v in bm_slab.verts:
        v.co.x *= width
        v.co.y = (v.co.y + 0.5) * depth # extends forward from wall
        v.co.z = (v.co.z + 0.5) * 0.12  # thickness 12cm
        
    mesh_slab = bpy.data.meshes.new("Balcony_Slab_Mesh")
    bm_slab.to_mesh(mesh_slab)
    bm_slab.free()
    
    obj_slab = bpy.data.objects.new("Stone_Balcony_Slab", mesh_slab)
    obj_slab.location = loc
    obj_slab.rotation_euler = (0, 0, rot_z)
    obj_slab.data.materials.append(mat_stone)
    collection.objects.link(obj_slab)
    
    # Supporting carved corbel brackets underneath
    num_corbels = max(2, int(width / 1.0) + 1)
    rot_mat = Matrix.Rotation(rot_z, 4, 'Z')
    for ci in range(num_corbels):
        cx = -width * 0.5 + (ci / (num_corbels - 1)) * width * 0.85 + width * 0.075
        corbel_pos = loc + rot_mat @ Vector((cx, 0.05, 0.0))
        create_carved_stone_corbel(corbel_pos, length=depth * 0.75, height=0.45, width=0.16, mats=mats, collection=collection)
        
    # Front and Side Wrought Iron Railings
    rail_h = 0.88
    # Front rail
    front_pos = loc + rot_mat @ Vector((0, depth, 0.12))
    create_wrought_iron_railing(front_pos, width, rail_h, rot_z, mats, collection)
    # Left side rail
    left_pos = loc + rot_mat @ Vector((-width * 0.5, depth * 0.5, 0.12))
    create_wrought_iron_railing(left_pos, depth, rail_h, rot_z + math.pi/2, mats, collection)
    # Right side rail
    right_pos = loc + rot_mat @ Vector((width * 0.5, depth * 0.5, 0.12))
    create_wrought_iron_railing(right_pos, depth, rail_h, rot_z - math.pi/2, mats, collection)
    
    return obj_slab

def create_wooden_pergola(location, width_x, length_y, height_z, mats, collection=None):
    """Creates a rustic timber pergola on rooftop terraces for climbing vines."""
    if collection is None:
        collection = bpy.context.scene.collection
        
    mat_wood = mats.get("wood_chestnut", mats.get("terracotta"))
    loc = Vector(location)
    
    bm = bmesh.new()
    # 4 Vertical corner posts
    post_r = 0.065
    for px in [-width_x * 0.5, width_x * 0.5]:
        for py in [-length_y * 0.5, length_y * 0.5]:
            bmesh.ops.create_cube(bm, size=1.0)
            for v in bm.verts[-8:]:
                v.co.x = px + v.co.x * post_r * 2
                v.co.y = py + v.co.y * post_r * 2
                v.co.z = (v.co.z + 0.5) * height_z
                
    # 2 Longitudinal main beams
    beam_w = 0.08
    beam_h = 0.14
    for px in [-width_x * 0.5, width_x * 0.5]:
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts[-8:]:
            v.co.x = px + v.co.x * beam_w
            v.co.y = v.co.y * (length_y * 1.15)
            v.co.z = height_z + (v.co.z + 0.5) * beam_h
            
    # Cross-rafters
    num_rafters = max(3, int(length_y / 0.55))
    rafter_w = 0.05
    rafter_h = 0.10
    for r in range(num_rafters):
        ry = -length_y * 0.5 + (r / (num_rafters - 1)) * length_y
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts[-8:]:
            v.co.x = v.co.x * (width_x * 1.18)
            v.co.y = ry + v.co.y * rafter_w
            v.co.z = height_z + beam_h + (v.co.z + 0.5) * rafter_h
            
    mesh = bpy.data.meshes.new("Pergola_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    
    obj = bpy.data.objects.new("Wooden_Pergola_Trellis", mesh)
    obj.location = loc
    obj.data.materials.append(mat_wood)
    collection.objects.link(obj)
    return obj

def create_chimney_stack(location, size_x, size_y, height_z, num_flues, mats, collection=None):
    """Creates traditional Mediterranean brick/stucco chimney stack with terracotta flues and stone cap."""
    if collection is None:
        collection = bpy.context.scene.collection
        
    mat_stucco = mats.get("stucco_ochre", mats.get("terracotta"))
    mat_tile = mats.get("terracotta", mats.get("wood_chestnut"))
    mat_stone = mats.get("limestone", mats.get("terracotta"))
    
    loc = Vector(location)
    
    # 1. Main Chimney Shaft
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size_x
        v.co.y *= size_y
        v.co.z = (v.co.z + 0.5) * height_z
        
    # Cornice trim at top
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts[-8:]:
        v.co.x *= size_x * 1.12
        v.co.y *= size_y * 1.12
        v.co.z = height_z + (v.co.z + 0.5) * 0.08
        
    mesh_shaft = bpy.data.meshes.new("Chimney_Shaft_Mesh")
    bm.to_mesh(mesh_shaft)
    bm.free()
    
    obj_shaft = bpy.data.objects.new("Chimney_Stack", mesh_shaft)
    obj_shaft.location = loc
    obj_shaft.data.materials.append(mat_stucco)
    collection.objects.link(obj_shaft)
    
    # 2. Terracotta Flue Cowls (cylindrical pots)
    flue_h = 0.38
    flue_r = 0.085
    step_y = size_y / (num_flues + 1)
    for fi in range(num_flues):
        fy = -size_y * 0.5 + (fi + 1) * step_y
        bm_flue = bmesh.new()
        bmesh.ops.create_cone(bm_flue, cap_ends=True, segments=12, radius1=flue_r, radius2=flue_r * 0.9, depth=flue_h)
        for v in bm_flue.verts:
            v.co.z += flue_h * 0.5
            
        mesh_flue = bpy.data.meshes.new(f"Flue_Pot_{fi}_Mesh")
        bm_flue.to_mesh(mesh_flue)
        bm_flue.free()
        
        obj_flue = bpy.data.objects.new(f"Chimney_Flue_{fi}", mesh_flue)
        obj_flue.location = loc + Vector((0, fy, height_z + 0.08))
        obj_flue.data.materials.append(mat_tile)
        collection.objects.link(obj_flue)
        
    # 3. Flat Stone Slab Roof / Wind Baffle over flues
    bm_cap = bmesh.new()
    # 4 small stone corner pillars
    pillar_h = 0.22
    for px in [-size_x * 0.45, size_x * 0.45]:
        for py in [-size_y * 0.45, size_y * 0.45]:
            bmesh.ops.create_cube(bm_cap, size=1.0)
            for v in bm_cap.verts[-8:]:
                v.co.x = px + v.co.x * 0.05
                v.co.y = py + v.co.y * 0.05
                v.co.z = height_z + 0.08 + (v.co.z + 0.5) * (flue_h + pillar_h)
                
    # Flat top stone slab
    bmesh.ops.create_cube(bm_cap, size=1.0)
    for v in bm_cap.verts[-8:]:
        v.co.x *= size_x * 1.25
        v.co.y *= size_y * 1.25
        v.co.z = height_z + 0.08 + flue_h + pillar_h + (v.co.z + 0.5) * 0.06
        
    mesh_cap = bpy.data.meshes.new("Chimney_Cap_Mesh")
    bm_cap.to_mesh(mesh_cap)
    bm_cap.free()
    
    obj_cap = bpy.data.objects.new("Chimney_Stone_Cap", mesh_cap)
    obj_cap.location = loc
    obj_cap.data.materials.append(mat_stone)
    collection.objects.link(obj_cap)
    
    return obj_shaft

def create_copper_wind_vane(location, mats, collection=None):
    """Creates a weathered copper wind vane with feline silhouette on zinc cap."""
    if collection is None:
        collection = bpy.context.scene.collection
        
    mat_copper = mats.get("copper_patina", mats.get("wrought_iron"))
    loc = Vector(location)
    
    bm = bmesh.new()
    # Mast rod
    bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.015, radius2=0.008, depth=0.85)
    for v in bm.verts:
        v.co.z += 0.425
        
    # Cardinal arms (N-S, E-W)
    for ang in [0, math.pi/2]:
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts[-8:]:
            v.co.x = (v.co.x * math.cos(ang) - v.co.y * math.sin(ang)) * 0.4
            v.co.y = (v.co.x * math.sin(ang) + v.co.y * math.cos(ang)) * 0.4
            v.co.z = 0.55 + v.co.z * 0.015
            
    # Arrow / Silhouette fin at top
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts[-8:]:
        v.co.x *= 0.35 # length
        v.co.y *= 0.012
        v.co.z = 0.78 + v.co.z * 0.12
        
    mesh = bpy.data.meshes.new("Wind_Vane_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    
    obj = bpy.data.objects.new("Copper_Wind_Vane", mesh)
    obj.location = loc
    obj.data.materials.append(mat_copper)
    collection.objects.link(obj)
    return obj

def create_utility_cables(anchor_points, mats, collection=None):
    """Creates sagging power/telephone cables spanning across rooftop anchor posts."""
    if collection is None:
        collection = bpy.context.scene.collection
        
    mat_cable = mats.get("wrought_iron", mats.get("metal_rusted"))
    
    curve = bpy.data.curves.new("Utility_Cables_Curve", type='CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth = 0.008
    curve.bevel_resolution = 3
    
    for i in range(len(anchor_points) - 1):
        p1 = Vector(anchor_points[i])
        p2 = Vector(anchor_points[i + 1])
        span_len = (p2 - p1).length
        
        spline = curve.splines.new('BEZIER')
        # 3 points: start, mid (with catenary sag), end
        mid = (p1 + p2) * 0.5
        sag = span_len * 0.065 # natural wire catenary sag
        mid.z -= sag
        
        pts = [p1, mid, p2]
        spline.bezier_points.add(2)
        for pi, pt in enumerate(pts):
            spline.bezier_points[pi].co = pt
            spline.bezier_points[pi].handle_left_type = 'AUTO'
            spline.bezier_points[pi].handle_right_type = 'AUTO'
            
    obj = bpy.data.objects.new("Rooftop_Utility_Cables", curve)
    obj.data.materials.append(mat_cable)
    collection.objects.link(obj)
    return obj

def create_cobblestone_alley(location, length_y, width_x, mats, collection=None):
    """Creates the deep Tier 1 alleyway floor with river stones and central drainage gutter."""
    if collection is None:
        collection = bpy.context.scene.collection
        
    loc = Vector(location)
    mat_cobble = mats.get("cobblestone", mats.get("limestone"))
    mat_iron = mats.get("wrought_iron", mats.get("metal_rusted"))
    
    # 1. Alley Floor with V-shaped central gutter
    bm = bmesh.new()
    segs_y = max(4, int(length_y / 1.0))
    segs_x = 8
    
    for iy in range(segs_y + 1):
        y = -length_y * 0.5 + (iy / segs_y) * length_y
        for ix in range(segs_x + 1):
            t_x = ix / segs_x
            x = -width_x * 0.5 + t_x * width_x
            # V-gutter depression in center (x=0)
            gutter_depth = 0.08 * (1.0 - 2.0 * abs(t_x - 0.5))
            z = -gutter_depth
            bm.verts.new(Vector((x, y, z)))
            
    bm.verts.ensure_lookup_table()
    for iy in range(segs_y):
        for ix in range(segs_x):
            v0 = bm.verts[iy * (segs_x + 1) + ix]
            v1 = bm.verts[iy * (segs_x + 1) + ix + 1]
            v2 = bm.verts[(iy + 1) * (segs_x + 1) + ix + 1]
            v3 = bm.verts[(iy + 1) * (segs_x + 1) + ix]
            bm.faces.new([v0, v1, v2, v3])
            
    mesh = bpy.data.meshes.new("Cobblestone_Alley_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    
    obj_alley = bpy.data.objects.new("Cobblestone_Alley_Floor", mesh)
    obj_alley.location = loc
    obj_alley.data.materials.append(mat_cobble)
    collection.objects.link(obj_alley)
    for p in mesh.polygons:
        p.use_smooth = True
        
    # 2. Drainage Iron Grates along central gutter
    num_grates = max(2, int(length_y / 4.0))
    for gi in range(num_grates):
        gy = -length_y * 0.4 + gi * (length_y * 0.8 / max(1, num_grates - 1))
        bm_g = bmesh.new()
        bmesh.ops.create_cube(bm_g, size=1.0)
        for v in bm_g.verts:
            v.co.x *= 0.35 # width 35cm
            v.co.y *= 0.35 # length 35cm
            v.co.z = (v.co.z + 0.5) * 0.02
        mesh_g = bpy.data.meshes.new(f"Drain_Grate_{gi}_Mesh")
        bm_g.to_mesh(mesh_g)
        bm_g.free()
        
        obj_g = bpy.data.objects.new(f"Drain_Grate_{gi}", mesh_g)
        obj_g.location = loc + Vector((0, gy, -0.075))
        obj_g.data.materials.append(mat_iron)
        collection.objects.link(obj_g)
        
    return obj_alley

print("scene_architecture module loaded.")
