"""
Vegetation, Macro Environment & Atmosphere systems for 'The Rooftop Haven of the Sunlit Felines'.
"""

import bpy
import bmesh
import math
import random
from mathutils import Vector, Matrix, Euler
import shape_tools as st

def create_terracotta_pot_with_herb(location, radius, height, plant_type, mats, collection=None):
    """
    Creates a Tuscan terracotta pot with specific botanical flora (catmint, rosemary, lavender, geranium).
    """
    if collection is None:
        collection = bpy.context.scene.collection
        
    mat_pot = mats.get("pot_clay", mats.get("terracotta"))
    loc = Vector(location)
    
    # 1. Terracotta Planter Pot (tapered with rolled rim)
    bm_pot = bmesh.new()
    bmesh.ops.create_cone(bm_pot, cap_ends=True, segments=16, radius1=radius, radius2=radius * 0.75, depth=height)
    for v in bm_pot.verts:
        v.co.z += height * 0.5
        
    # Rolled rim at top
    bmesh.ops.create_cone(bm_pot, cap_ends=True, segments=16, radius1=radius * 1.12, radius2=radius * 1.12, depth=height * 0.15)
    for v in bm_pot.verts[-34:]: # last created rim verts
        v.co.z += height * 0.925
        
    mesh_pot = bpy.data.meshes.new("Terracotta_Pot_Mesh")
    bm_pot.to_mesh(mesh_pot)
    bm_pot.free()
    
    obj_pot = bpy.data.objects.new(f"Pot_{plant_type}", mesh_pot)
    obj_pot.location = loc
    obj_pot.data.materials.append(mat_pot)
    collection.objects.link(obj_pot)
    for p in mesh_pot.polygons:
        p.use_smooth = True
        
    # 2. Plant / Herb Geometry
    mat_foliage = mats.get("herb_foliage", mats.get("bougainvillea_leaf"))
    
    if plant_type == "lavender":
        mat_bloom = mats.get("lavender", mats.get("terracotta"))
        # Bushy base + tall purple flower spires
        bm_p = bmesh.new()
        bmesh.ops.create_uvsphere(bm_p, u_segments=10, v_segments=8, radius=radius * 0.95)
        for v in bm_p.verts:
            v.co.z = height + (v.co.z + radius * 0.95) * 0.6
        mesh_p = bpy.data.meshes.new("Lavender_Base_Mesh")
        bm_p.to_mesh(mesh_p)
        bm_p.free()
        obj_base = bpy.data.objects.new("Lavender_Base", mesh_p)
        obj_base.location = loc
        obj_base.data.materials.append(mat_foliage)
        collection.objects.link(obj_base)
        
        # Flower spires
        curve_sp = bpy.data.curves.new("Lavender_Spires", type='CURVE')
        curve_sp.dimensions = '3D'
        curve_sp.bevel_depth = 0.015
        num_spires = 12
        for s in range(num_spires):
            ang = random.uniform(0, 2 * math.pi)
            r_dist = random.uniform(0.02, radius * 0.8)
            sp_len = random.uniform(0.18, 0.32)
            sp = curve_sp.splines.new('POLY')
            sp.points.add(1)
            p0 = Vector((math.cos(ang) * r_dist, math.sin(ang) * r_dist, height + 0.05))
            p1 = p0 + Vector((math.cos(ang) * 0.04, math.sin(ang) * 0.04, sp_len))
            sp.points[0].co = (p0.x, p0.y, p0.z, 1.0)
            sp.points[1].co = (p1.x, p1.y, p1.z, 1.0)
        obj_sp = bpy.data.objects.new("Lavender_Spires", curve_sp)
        obj_sp.location = loc
        obj_sp.data.materials.append(mat_bloom)
        collection.objects.link(obj_sp)
        
    elif plant_type == "geranium":
        mat_bloom = mats.get("geranium", mats.get("terracotta"))
        # Rounded green leaves + scarlet blossom clusters
        bm_p = bmesh.new()
        bmesh.ops.create_uvsphere(bm_p, u_segments=12, v_segments=10, radius=radius * 1.1)
        for v in bm_p.verts:
            v.co.z = height + (v.co.z + radius * 1.1) * 0.65
        mesh_p = bpy.data.meshes.new("Geranium_Foliage_Mesh")
        bm_p.to_mesh(mesh_p)
        bm_p.free()
        obj_base = bpy.data.objects.new("Geranium_Foliage", mesh_p)
        obj_base.location = loc
        obj_base.data.materials.append(mat_foliage)
        collection.objects.link(obj_base)
        
        # Red blooms
        bm_b = bmesh.new()
        num_blooms = 8
        for bi in range(num_blooms):
            bang = (bi / num_blooms) * 2 * math.pi + random.uniform(-0.2, 0.2)
            bx = math.cos(bang) * radius * 0.85
            by = math.sin(bang) * radius * 0.85
            bz = height + radius * 0.85 + random.uniform(0.02, 0.08)
            bmesh.ops.create_uvsphere(bm_b, u_segments=8, v_segments=6, radius=0.038)
            for v in bm_b.verts[-50:]:
                v.co.x += bx
                v.co.y += by
                v.co.z += bz
        mesh_b = bpy.data.meshes.new("Geranium_Blooms_Mesh")
        bm_b.to_mesh(mesh_b)
        bm_b.free()
        obj_b = bpy.data.objects.new("Geranium_Blooms", mesh_b)
        obj_b.location = loc
        obj_b.data.materials.append(mat_bloom)
        collection.objects.link(obj_b)
        
    else: # catmint or rosemary
        bm_p = bmesh.new()
        bmesh.ops.create_uvsphere(bm_p, u_segments=12, v_segments=10, radius=radius * 1.15)
        for v in bm_p.verts:
            # Fluffy mound
            v.co.z = height + (v.co.z + radius * 1.15) * 0.75
            # Slight depression in center if catmint (where cat rolled)
            if plant_type == "catmint" and (v.co.x**2 + v.co.y**2) < (radius * 0.4)**2:
                v.co.z *= 0.75
        mesh_p = bpy.data.meshes.new(f"{plant_type}_Mesh")
        bm_p.to_mesh(mesh_p)
        bm_p.free()
        obj_base = bpy.data.objects.new(f"{plant_type}_Plant", mesh_p)
        obj_base.location = loc
        obj_base.data.materials.append(mat_foliage)
        collection.objects.link(obj_base)
        for p in mesh_p.polygons:
            p.use_smooth = True
            
    return obj_pot

def create_bougainvillea_system(root_pos, wall_pts, mats, collection=None):
    """
    Creates the cascading bougainvillea vine trunk, green leaf clumps, and vibrant magenta bract clusters.
    """
    if collection is None:
        collection = bpy.context.scene.collection
        
    mat_wood = mats.get("wood_chestnut", mats.get("terracotta"))
    mat_bract = mats.get("bougainvillea_bract", mats.get("terracotta"))
    mat_leaf = mats.get("bougainvillea_leaf", mats.get("herb_foliage"))
    
    # 1. Woody Gnarled Vine Trunk (Bezier curve with taper)
    curve_trunk = bpy.data.curves.new("Bougainvillea_Trunk_Curve", type='CURVE')
    curve_trunk.dimensions = '3D'
    curve_trunk.bevel_depth = 0.045
    curve_trunk.bevel_resolution = 4
    
    spline = curve_trunk.splines.new('BEZIER')
    spline.bezier_points.add(len(wall_pts) - 1)
    for i, pt in enumerate(wall_pts):
        bp = spline.bezier_points[i]
        bp.co = pt
        bp.handle_left_type = 'AUTO'
        bp.handle_right_type = 'AUTO'
        # Taper along vine
        bp.radius = 1.0 - 0.65 * (i / max(1, len(wall_pts) - 1))
        
    obj_trunk = bpy.data.objects.new("Bougainvillea_Vine_Trunk", curve_trunk)
    obj_trunk.data.materials.append(mat_wood)
    collection.objects.link(obj_trunk)
    
    # 2. Cascading Clusters of Magenta Bracts and Leaves along the vine
    bm_bracts = bmesh.new()
    bm_leaves = bmesh.new()
    
    for i, pt in enumerate(wall_pts[1:]):
        # Place 4-6 flower clusters around each node
        num_clusters = 5
        for c in range(num_clusters):
            cx = pt[0] + random.uniform(-0.35, 0.35)
            cy = pt[1] + random.uniform(-0.35, 0.35)
            cz = pt[2] + random.uniform(-0.25, 0.25)
            
            # Magenta flower bract ball
            bmesh.ops.create_uvsphere(bm_bracts, u_segments=8, v_segments=6, radius=random.uniform(0.10, 0.18))
            for v in bm_bracts.verts[-44:]:
                v.co.x += cx
                v.co.y += cy
                v.co.z += cz
                
            # Green leaf cluster
            bmesh.ops.create_uvsphere(bm_leaves, u_segments=6, v_segments=5, radius=random.uniform(0.12, 0.20))
            for v in bm_leaves.verts[-26:]:
                v.co.x += cx + random.uniform(-0.08, 0.08)
                v.co.y += cy + random.uniform(-0.08, 0.08)
                v.co.z += cz - 0.06
                
    mesh_bracts = bpy.data.meshes.new("Bougainvillea_Bracts_Mesh")
    bm_bracts.to_mesh(mesh_bracts)
    bm_bracts.free()
    obj_bracts = bpy.data.objects.new("Bougainvillea_Bract_Clusters", mesh_bracts)
    obj_bracts.data.materials.append(mat_bract)
    collection.objects.link(obj_bracts)
    for p in mesh_bracts.polygons:
        p.use_smooth = True
        
    mesh_leaves = bpy.data.meshes.new("Bougainvillea_Leaves_Mesh")
    bm_leaves.to_mesh(mesh_leaves)
    bm_leaves.free()
    obj_leaves = bpy.data.objects.new("Bougainvillea_Leaf_Clusters", mesh_leaves)
    obj_leaves.data.materials.append(mat_leaf)
    collection.objects.link(obj_leaves)
    for p in mesh_leaves.polygons:
        p.use_smooth = True
        
    return obj_trunk, obj_bracts

def create_laundry_line(p1, p2, num_sheets, mats, collection=None):
    """
    Creates hemp clothesline strung across alley with billowing white linen bedsheets and shirts.
    """
    if collection is None:
        collection = bpy.context.scene.collection
        
    pt1 = Vector(p1)
    pt2 = Vector(p2)
    span_len = (pt2 - pt1).length
    dir_u = (pt2 - pt1).normalized()
    
    mat_rope = mats.get("wood_chestnut", mats.get("terracotta"))
    mat_white = mats.get("linen_white", mats.get("ceramic_saucer"))
    mat_blue = mats.get("linen_blue", mats.get("linen_white"))
    
    # 1. Hemp Rope Line with catenary sag
    curve_rope = bpy.data.curves.new("Laundry_Rope_Curve", type='CURVE')
    curve_rope.dimensions = '3D'
    curve_rope.bevel_depth = 0.006
    curve_rope.bevel_resolution = 3
    
    spline = curve_rope.splines.new('BEZIER')
    mid = (pt1 + pt2) * 0.5
    sag = span_len * 0.05
    mid.z -= sag
    pts = [pt1, mid, pt2]
    spline.bezier_points.add(2)
    for i, pt in enumerate(pts):
        spline.bezier_points[i].co = pt
        spline.bezier_points[i].handle_left_type = 'AUTO'
        spline.bezier_points[i].handle_right_type = 'AUTO'
        
    obj_rope = bpy.data.objects.new("Laundry_Rope", curve_rope)
    obj_rope.data.materials.append(mat_rope)
    collection.objects.link(obj_rope)
    
    # 2. Billowing Linen Bed-Sheets and Clothes
    step = span_len / (num_sheets + 1)
    for si in range(num_sheets):
        t = (si + 1) / (num_sheets + 1)
        hang_pos = pt1 + dir_u * (t * span_len)
        hang_pos.z -= sag * math.sin(t * math.pi)
        
        sheet_w = random.uniform(0.45, 0.75)
        sheet_h = random.uniform(0.65, 1.10)
        
        bm_cloth = bmesh.new()
        bmesh.ops.create_grid(bm_cloth, x_segments=8, y_segments=10, size=1.0)
        for v in bm_cloth.verts:
            v.co.x = v.co.x * sheet_w
            v.co.y = - (v.co.y + 0.5) * sheet_h # hangs downward in Y
            # Gentle sea breeze billow in Z (or X/Y depending on orientation)
            billow = 0.06 * math.sin(v.co.y * 3.5) * (1.0 - 0.3 * (v.co.y / -sheet_h))
            v.co.z = billow
            
        mesh_cloth = bpy.data.meshes.new(f"Laundry_Sheet_{si}_Mesh")
        bm_cloth.to_mesh(mesh_cloth)
        bm_cloth.free()
        
        obj_cloth = bpy.data.objects.new(f"Laundry_Sheet_{si}", mesh_cloth)
        obj_cloth.location = hang_pos
        # Orient along line direction and rotate so Y hangs down
        yaw = math.atan2(dir_u.y, dir_u.x)
        obj_cloth.rotation_euler = (math.pi/2, 0, yaw)
        mat_assigned = mat_white if si % 2 == 0 else mat_blue
        obj_cloth.data.materials.append(mat_assigned)
        collection.objects.link(obj_cloth)
        for p in mesh_cloth.polygons:
            p.use_smooth = True
            
    return obj_rope

def create_sea_and_distant_landscape(mats, collection=None):
    """
    Creates Mediterranean sea plane, limestone coastal sea cliffs, cypress headland, and sailboats.
    """
    if collection is None:
        collection = bpy.context.scene.collection
        
    mat_sea = mats.get("sea_water", mats.get("milk_water"))
    mat_stone = mats.get("limestone", mats.get("stone_grey"))
    mat_white = mats.get("linen_white", mats.get("ceramic_saucer"))
    
    # 1. Expansive Mediterranean Sea Plane (extends from Y=10m to Y=350m, Z = -45.0m)
    bm_sea = bmesh.new()
    bmesh.ops.create_grid(bm_sea, x_segments=32, y_segments=32, size=1.0)
    for v in bm_sea.verts:
        v.co.x *= 400.0
        v.co.y = 150.0 + v.co.y * 300.0
        v.co.z = -45.0
    mesh_sea = bpy.data.meshes.new("Mediterranean_Sea_Mesh")
    bm_sea.to_mesh(mesh_sea)
    bm_sea.free()
    
    obj_sea = bpy.data.objects.new("Mediterranean_Sea_Plane", mesh_sea)
    obj_sea.data.materials.append(mat_sea)
    collection.objects.link(obj_sea)
    for p in mesh_sea.polygons:
        p.use_smooth = True
        
    # 2. Coastal Limestone Cliffs (Plunging 45m into the sea on the right/background)
    bm_cliff = bmesh.new()
    # Create stepped cliff geometry descending to sea
    segs_c_x = 16
    segs_c_y = 20
    for iy in range(segs_c_y + 1):
        cy = 15.0 + (iy / segs_c_y) * 120.0
        for ix in range(segs_c_x + 1):
            cx = 12.0 + (ix / segs_c_x) * 60.0
            # Height drops from town terrace (+5m) down to sea level (-45m)
            t_drop = (ix / segs_c_x)
            cz = 5.0 - t_drop * 50.0 + 3.5 * math.sin(cx * 0.12) * math.cos(cy * 0.08)
            bm_cliff.verts.new(Vector((cx, cy, cz)))
            
    bm_cliff.verts.ensure_lookup_table()
    for iy in range(segs_c_y):
        for ix in range(segs_c_x):
            v0 = bm_cliff.verts[iy * (segs_c_x + 1) + ix]
            v1 = bm_cliff.verts[iy * (segs_c_x + 1) + ix + 1]
            v2 = bm_cliff.verts[(iy + 1) * (segs_c_x + 1) + ix + 1]
            v3 = bm_cliff.verts[(iy + 1) * (segs_c_x + 1) + ix]
            bm_cliff.faces.new([v0, v1, v2, v3])
            
    mesh_cliff = bpy.data.meshes.new("Coastal_Limestone_Cliffs_Mesh")
    bm_cliff.to_mesh(mesh_cliff)
    bm_cliff.free()
    
    obj_cliff = bpy.data.objects.new("Coastal_Limestone_Cliffs", mesh_cliff)
    obj_cliff.data.materials.append(mat_stone)
    collection.objects.link(obj_cliff)
    for p in mesh_cliff.polygons:
        p.use_smooth = True
        
    # 3. Distant Sailboats on the Sea (Silhouettes catching golden sun)
    sailboat_positions = [
        (25.0, 110.0, -45.0, 1.2),
        (-35.0, 160.0, -45.0, 1.5),
        (70.0, 210.0, -45.0, 2.0),
        (-10.0, 260.0, -45.0, 2.4)
    ]
    for s_idx, (sx, sy, sz, s_scale) in enumerate(sailboat_positions):
        bm_boat = bmesh.new()
        # Hull
        bmesh.ops.create_cone(bm_boat, cap_ends=True, segments=8, radius1=0.6 * s_scale, radius2=0.2 * s_scale, depth=3.0 * s_scale)
        for v in bm_boat.verts:
            v.co.y += 1.5 * s_scale
            v.co.z *= 0.4
        # Main triangular white sail catching golden light
        bmesh.ops.create_cone(bm_boat, cap_ends=True, segments=3, radius1=1.4 * s_scale, radius2=0.05, depth=4.5 * s_scale)
        for v in bm_boat.verts[-6:]:
            v.co.x *= 0.05
            v.co.z += 2.5 * s_scale
            
        mesh_boat = bpy.data.meshes.new(f"Sailboat_{s_idx}_Mesh")
        bm_boat.to_mesh(mesh_boat)
        bm_boat.free()
        
        obj_boat = bpy.data.objects.new(f"Distant_Sailboat_{s_idx}", mesh_boat)
        obj_boat.location = (sx, sy, sz)
        obj_boat.rotation_euler = (0, 0, random.uniform(0, math.pi*2))
        obj_boat.data.materials.append(mat_white)
        collection.objects.link(obj_boat)
        
    # 4. Swallows in the golden sky
    bm_swallows = bmesh.new()
    num_birds = 12
    for b in range(num_birds):
        bx = random.uniform(-15.0, 25.0)
        by = random.uniform(10.0, 45.0)
        bz = random.uniform(14.0, 22.0)
        # V-wing shape
        bmesh.ops.create_cone(bm_swallows, cap_ends=True, segments=4, radius1=0.25, radius2=0.02, depth=0.08)
        for v in bm_swallows.verts[-10:]:
            v.co.x = bx + v.co.x * 1.5
            v.co.y = by + v.co.y * 0.4
            v.co.z = bz + abs(v.co.x - bx) * 0.35 # V-wing
            
    mesh_birds = bpy.data.meshes.new("Sky_Swallows_Mesh")
    bm_swallows.to_mesh(mesh_birds)
    bm_swallows.free()
    obj_birds = bpy.data.objects.new("Sky_Swallows", mesh_birds)
    obj_birds.data.materials.append(mats.get("wrought_iron", mat_stone))
    collection.objects.link(obj_birds)
    
    return obj_sea, obj_cliff

print("scene_environment module loaded.")
