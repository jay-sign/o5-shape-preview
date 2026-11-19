"""
Hero Props & Micro-Storytelling assets for 'The Rooftop Haven of the Sunlit Felines'.
"""

import bpy
import bmesh
import math
import random
from mathutils import Vector, Matrix, Euler

def create_milk_saucer(location, mats, collection=None):
    """Creates a glazed ceramic saucer with blue cobalt trim and milk/water."""
    if collection is None:
        collection = bpy.context.scene.collection
        
    bm = bmesh.new()
    # Dish profile: revolved or circle-extruded saucer
    r_outer = 0.085
    r_inner = 0.075
    r_base = 0.050
    h_lip = 0.022
    h_base = 0.005
    
    # Outer dish
    bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=r_outer, radius2=r_base, depth=h_lip)
    # Move so base is at z=0
    for v in bm.verts:
        v.co.z += h_lip * 0.5
        
    mesh_saucer = bpy.data.meshes.new("Ceramic_Saucer_Mesh")
    bm.to_mesh(mesh_saucer)
    bm.free()
    
    obj_saucer = bpy.data.objects.new("Glazed_Milk_Saucer", mesh_saucer)
    obj_saucer.location = location
    obj_saucer.data.materials.append(mats.get("ceramic_saucer", mats.get("terracotta")))
    collection.objects.link(obj_saucer)
    for p in mesh_saucer.polygons:
        p.use_smooth = True
        
    # Liquid milk/water surface
    bm_liq = bmesh.new()
    bmesh.ops.create_circle(bm_liq, cap_ends=True, segments=20, radius=r_inner)
    mesh_liq = bpy.data.meshes.new("Saucer_Liquid_Mesh")
    bm_liq.to_mesh(mesh_liq)
    bm_liq.free()
    
    obj_liq = bpy.data.objects.new("Saucer_Milk_Liquid", mesh_liq)
    obj_liq.location = (location[0], location[1], location[2] + h_lip * 0.75)
    obj_liq.data.materials.append(mats.get("milk_water", mats.get("water")))
    collection.objects.link(obj_liq)
    
    return obj_saucer

def create_paw_prints(start_pt, end_pt, count, mats, collection=None):
    """Creates damp wet feline paw prints leading from saucer to cat."""
    if collection is None:
        collection = bpy.context.scene.collection
        
    mat_paw = mats.get("wet_paw", mats.get("wood_chestnut"))
    start = Vector(start_pt)
    end = Vector(end_pt)
    
    paw_group = []
    for i in range(count):
        t = (i + 1) / (count + 1)
        # Alternate left/right offset for natural gait
        side_offset = 0.035 * (1 if i % 2 == 0 else -1)
        dir_vec = (end - start).normalized()
        perp_vec = Vector((-dir_vec.y, dir_vec.x, 0)).normalized()
        
        pos = start + dir_vec * (t * (end - start).length) + perp_vec * side_offset
        # Slight jitter
        pos.x += random.uniform(-0.005, 0.005)
        pos.y += random.uniform(-0.005, 0.005)
        
        # Build one paw print (central palm + 4 toe beans)
        bm = bmesh.new()
        # Palm pad (heart/triangle shape)
        bmesh.ops.create_circle(bm, cap_ends=True, segments=12, radius=0.012)
        for v in bm.verts:
            if v.co.y < 0:
                v.co.y *= 1.2
            v.co.x *= 1.1
        # 4 Toe beans
        toe_offsets = [
            (-0.012, 0.018), (-0.004, 0.024), (0.004, 0.024), (0.012, 0.018)
        ]
        for tx, ty in toe_offsets:
            bmesh.ops.create_circle(bm, cap_ends=True, segments=8, radius=0.004)
            for v in bm.verts[-9:]:
                v.co.x += tx
                v.co.y += ty
        mesh_paw = bpy.data.meshes.new(f"Wet_Paw_Print_{i}_Mesh")
        bm.to_mesh(mesh_paw)
        bm.free()
        
        obj_paw = bpy.data.objects.new(f"Wet_Paw_Print_{i}", mesh_paw)
        obj_paw.location = (pos.x, pos.y, pos.z + 0.001)
        # Orient along walk direction
        yaw = math.atan2(dir_vec.y, dir_vec.x) - math.pi/2
        obj_paw.rotation_euler = (0, 0, yaw + random.uniform(-0.1, 0.1))
        obj_paw.data.materials.append(mat_paw)
        collection.objects.link(obj_paw)
        paw_group.append(obj_paw)
        
    return paw_group

def create_sardine_tin_and_bones(location, rot_z, mats, collection=None):
    """Creates rolled-open sardine tin and delicate fishbone trophy."""
    if collection is None:
        collection = bpy.context.scene.collection
        
    loc = Vector(location)
    mat_tin = mats.get("tin_can", mats.get("wrought_iron"))
    mat_bone = mats.get("fishbone", mats.get("terracotta"))
    
    # 1. Sardine Tin Can (oblong with curled lid)
    bm_tin = bmesh.new()
    bmesh.ops.create_cube(bm_tin, size=1.0)
    for v in bm_tin.verts:
        v.co.x *= 0.09  # width 9cm
        v.co.y *= 0.05  # length 5cm
        v.co.z = (v.co.z + 0.5) * 0.022 # height 2.2cm
    mesh_tin = bpy.data.meshes.new("Sardine_Tin_Mesh")
    bm_tin.to_mesh(mesh_tin)
    bm_tin.free()
    
    obj_tin = bpy.data.objects.new("Sardine_Tin", mesh_tin)
    obj_tin.location = loc
    obj_tin.rotation_euler = (0, 0, rot_z)
    obj_tin.data.materials.append(mat_tin)
    collection.objects.link(obj_tin)
    
    # Curled rolled lid
    curve_lid = bpy.data.curves.new("Tin_Lid_Curve", type='CURVE')
    curve_lid.dimensions = '3D'
    curve_lid.bevel_depth = 0.002
    curve_lid.extrude = 0.04
    spline = curve_lid.splines.new('BEZIER')
    lid_pts = [
        Vector((-0.03, 0.0, 0.022)),
        Vector((-0.045, 0.0, 0.035)),
        Vector((-0.04, 0.0, 0.05)),
        Vector((-0.025, 0.0, 0.045))
    ]
    spline.bezier_points.add(len(lid_pts) - 1)
    for i, pt in enumerate(lid_pts):
        spline.bezier_points[i].co = pt
        spline.bezier_points[i].handle_left_type = 'AUTO'
        spline.bezier_points[i].handle_right_type = 'AUTO'
        
    obj_lid = bpy.data.objects.new("Sardine_Tin_Lid", curve_lid)
    obj_lid.location = loc
    obj_lid.rotation_euler = (0, 0, rot_z)
    obj_lid.data.materials.append(mat_tin)
    collection.objects.link(obj_lid)
    
    # 2. Fishbone Skeleton Trophy
    bone_curve = bpy.data.curves.new("Fishbone_Spine", type='CURVE')
    bone_curve.dimensions = '3D'
    bone_curve.bevel_depth = 0.0018
    
    # Central spine
    spline_sp = bone_curve.splines.new('BEZIER')
    sp_pts = [
        Vector((0.0, 0.0, 0.003)),
        Vector((0.03, 0.005, 0.004)),
        Vector((0.06, 0.002, 0.003)),
        Vector((0.09, -0.004, 0.002))
    ]
    spline_sp.bezier_points.add(len(sp_pts) - 1)
    for i, pt in enumerate(sp_pts):
        spline_sp.bezier_points[i].co = pt
        spline_sp.bezier_points[i].handle_left_type = 'AUTO'
        spline_sp.bezier_points[i].handle_right_type = 'AUTO'
        
    # Rib bones branching off spine
    for i in range(6):
        t = 0.015 + i * 0.012
        rib_len = 0.016 * (1.0 - 0.12 * abs(i - 2.5))
        for side in [-1, 1]:
            rib_sp = bone_curve.splines.new('POLY')
            p_root = Vector((t, 0.002, 0.003))
            p_tip = Vector((t + 0.004, 0.002 + side * rib_len, 0.005))
            rib_sp.points.add(1)
            rib_sp.points[0].co = (p_root.x, p_root.y, p_root.z, 1.0)
            rib_sp.points[1].co = (p_tip.x, p_tip.y, p_tip.z, 1.0)
            
    # Tail fin rays
    for ang in [-25, -10, 0, 10, 25]:
        fin_sp = bone_curve.splines.new('POLY')
        p_root = Vector((0.09, -0.004, 0.002))
        rad = math.radians(ang)
        p_tip = p_root + Vector((math.cos(rad) * 0.018, math.sin(rad) * 0.018, 0.002))
        fin_sp.points.add(1)
        fin_sp.points[0].co = (p_root.x, p_root.y, p_root.z, 1.0)
        fin_sp.points[1].co = (p_tip.x, p_tip.y, p_tip.z, 1.0)
        
    obj_bone = bpy.data.objects.new("Fishbone_Trophy", bone_curve)
    obj_bone.location = loc + Vector((0.10, 0.04, 0.0))
    obj_bone.rotation_euler = (0, 0, rot_z + 0.35)
    obj_bone.data.materials.append(mat_bone)
    collection.objects.link(obj_bone)
    
    return obj_tin, obj_bone

def create_catwalk_bridge(start_pt, end_pt, width, thickness, mats, collection=None):
    """Creates a weathered chestnut wood bridge plank spanning the alley gap."""
    if collection is None:
        collection = bpy.context.scene.collection
        
    p1 = Vector(start_pt)
    p2 = Vector(end_pt)
    span_vec = p2 - p1
    span_len = span_vec.length
    dir_unit = span_vec.normalized()
    perp_unit = Vector((-dir_unit.y, dir_unit.x, 0.0)).normalized()
    
    mat_wood = mats.get("wood_chestnut", mats.get("terracotta"))
    mat_iron = mats.get("wrought_iron", mats.get("metal_rusted"))
    
    # 1. Main Plank Mesh
    bm = bmesh.new()
    # Create plank subdivisions along length to allow gentle sag and notch details
    segs_len = 16
    for i in range(segs_len + 1):
        t = i / segs_len
        center_pt = p1 + dir_unit * (t * span_len)
        # Gentle natural deflection sag in the middle
        sag = 0.025 * math.sin(t * math.pi)
        center_pt.z -= sag
        
        # 4 vertices per cross-section
        v_bl = bm.verts.new(center_pt - perp_unit * (width * 0.5) - Vector((0, 0, thickness)))
        v_br = bm.verts.new(center_pt + perp_unit * (width * 0.5) - Vector((0, 0, thickness)))
        v_tl = bm.verts.new(center_pt - perp_unit * (width * 0.5))
        v_tr = bm.verts.new(center_pt + perp_unit * (width * 0.5))
        
    bm.verts.ensure_lookup_table()
    # Connect rings
    for i in range(segs_len):
        idx = i * 4
        # Bottom
        bm.faces.new([bm.verts[idx], bm.verts[idx+1], bm.verts[idx+5], bm.verts[idx+4]])
        # Top
        bm.faces.new([bm.verts[idx+2], bm.verts[idx+6], bm.verts[idx+7], bm.verts[idx+3]])
        # Left
        bm.faces.new([bm.verts[idx], bm.verts[idx+4], bm.verts[idx+6], bm.verts[idx+2]])
        # Right
        bm.faces.new([bm.verts[idx+1], bm.verts[idx+3], bm.verts[idx+7], bm.verts[idx+5]])
        
    # Caps
    bm.faces.new([bm.verts[0], bm.verts[2], bm.verts[3], bm.verts[1]])
    last = segs_len * 4
    bm.faces.new([bm.verts[last], bm.verts[last+1], bm.verts[last+3], bm.verts[last+2]])
    
    mesh_plank = bpy.data.meshes.new("Catwalk_Plank_Mesh")
    bm.to_mesh(mesh_plank)
    bm.free()
    
    obj_plank = bpy.data.objects.new("Catwalk_Chestnut_Bridge", mesh_plank)
    obj_plank.data.materials.append(mat_wood)
    collection.objects.link(obj_plank)
    
    # 2. Hand-Carved Lateral Grip Notches (small shallow cross-grooves)
    bm_notches = bmesh.new()
    num_notches = 12
    for n in range(num_notches):
        t = (n + 1) / (num_notches + 1)
        pt = p1 + dir_unit * (t * span_len)
        pt.z -= 0.025 * math.sin(t * math.pi)
        # Small notch cube
        bmesh.ops.create_cube(bm_notches, size=1.0)
        # Transform last 8 verts
        for v in bm_notches.verts[-8:]:
            v.co.x = pt.x + perp_unit.x * (v.co.x * width * 0.7) + dir_unit.x * (v.co.y * 0.015)
            v.co.y = pt.y + perp_unit.y * (v.co.x * width * 0.7) + dir_unit.y * (v.co.y * 0.015)
            v.co.z = pt.z + 0.001 + (v.co.z * 0.004)
            
    mesh_notches = bpy.data.meshes.new("Catwalk_Notches_Mesh")
    bm_notches.to_mesh(mesh_notches)
    bm_notches.free()
    
    obj_notches = bpy.data.objects.new("Catwalk_Grip_Notches", mesh_notches)
    obj_notches.data.materials.append(mat_wood)
    collection.objects.link(obj_notches)
    
    # 3. Rusted Iron End Reinforcement Straps & Forged Nails
    for end_pt_pos in [p1, p2]:
        bm_strap = bmesh.new()
        bmesh.ops.create_cube(bm_strap, size=1.0)
        for v in bm_strap.verts:
            v.co.x *= width * 1.08
            v.co.y *= 0.045
            v.co.z *= thickness * 1.15
            
        mesh_strap = bpy.data.meshes.new("Iron_Strap_Mesh")
        bm_strap.to_mesh(mesh_strap)
        bm_strap.free()
        
        obj_strap = bpy.data.objects.new("Catwalk_Iron_Strap", mesh_strap)
        obj_strap.location = end_pt_pos - Vector((0, 0, thickness * 0.45))
        yaw = math.atan2(dir_unit.y, dir_unit.x)
        obj_strap.rotation_euler = (0, 0, yaw)
        obj_strap.data.materials.append(mat_iron)
        collection.objects.link(obj_strap)
        
        # Square-headed iron nails
        for n_side in [-1, 1]:
            bm_nail = bmesh.new()
            bmesh.ops.create_cube(bm_nail, size=0.012)
            mesh_nail = bpy.data.meshes.new("Iron_Nail_Mesh")
            bm_nail.to_mesh(mesh_nail)
            bm_nail.free()
            obj_nail = bpy.data.objects.new("Forged_Iron_Nail", mesh_nail)
            obj_nail.location = end_pt_pos + perp_unit * (n_side * width * 0.35) + Vector((0, 0, 0.006))
            obj_nail.rotation_euler = (0, 0, yaw + random.uniform(-0.2, 0.2))
            obj_nail.data.materials.append(mat_iron)
            collection.objects.link(obj_nail)
            
    return obj_plank

def create_attic_window(location, rot_z, width, height, mats, collection=None):
    """Creates a recessed wooden window with open green shutters and fluttering lace curtain."""
    if collection is None:
        collection = bpy.context.scene.collection
        
    loc = Vector(location)
    mat_shutter = mats.get("shutter_green", mats.get("wood_chestnut"))
    mat_wood = mats.get("wood_chestnut", mats.get("terracotta"))
    mat_glass = mats.get("ceramic_saucer", mats.get("terracotta")) # reflective / glazed
    mat_curtain = mats.get("linen_white", mats.get("terracotta"))
    mat_brass = mats.get("brass_bell", mats.get("wrought_iron"))
    
    rot_mat = Matrix.Rotation(rot_z, 4, 'Z')
    
    # 1. Window Frame (Recessed Wood)
    bm_frame = bmesh.new()
    bmesh.ops.create_cube(bm_frame, size=1.0)
    for v in bm_frame.verts:
        v.co.x *= width
        v.co.y *= 0.12 # depth into wall
        v.co.z *= height
    mesh_frame = bpy.data.meshes.new("Window_Frame_Mesh")
    bm_frame.to_mesh(mesh_frame)
    bm_frame.free()
    
    obj_frame = bpy.data.objects.new("Attic_Window_Frame", mesh_frame)
    obj_frame.location = loc
    obj_frame.rotation_euler = (0, 0, rot_z)
    obj_frame.data.materials.append(mat_wood)
    collection.objects.link(obj_frame)
    
    # 2. Window Glass Panes & Muntins
    bm_glass = bmesh.new()
    bmesh.ops.create_grid(bm_glass, x_segments=2, y_segments=3, size=1.0)
    for v in bm_glass.verts:
        v.co.x *= width * 0.45
        v.co.y *= height * 0.45
    mesh_glass = bpy.data.meshes.new("Window_Glass_Mesh")
    bm_glass.to_mesh(mesh_glass)
    bm_glass.free()
    
    obj_glass = bpy.data.objects.new("Window_Glass", mesh_glass)
    obj_glass.location = loc + rot_mat @ Vector((0, 0.02, 0))
    obj_glass.rotation_euler = (math.pi/2, 0, rot_z)
    obj_glass.data.materials.append(mat_glass)
    collection.objects.link(obj_glass)
    
    # 3. Louvered Green Wooden Shutters (Left & Right, propped ajar)
    shutter_w = width * 0.48
    shutter_h = height * 0.95
    for side, open_ang in [(-1, math.radians(-75)), (1, math.radians(65))]:
        bm_shutter = bmesh.new()
        # Shutter outer frame
        bmesh.ops.create_cube(bm_shutter, size=1.0)
        for v in bm_shutter.verts:
            v.co.x = (v.co.x + 0.5) * shutter_w # hinge at x=0
        # Louver slats
        num_slats = 10
        for s in range(num_slats):
            sz = -shutter_h * 0.4 + (s / (num_slats - 1)) * (shutter_h * 0.8)
            bmesh.ops.create_cube(bm_shutter, size=1.0)
            for v in bm_shutter.verts[-8:]:
                v.co.x = (v.co.x + 0.5) * (shutter_w * 0.8) + shutter_w * 0.1
                v.co.y *= 0.015
                v.co.z = sz + (v.co.z * 0.025) + (v.co.y * math.tan(math.radians(25)))
        mesh_shutter = bpy.data.meshes.new(f"Shutter_{'R' if side>0 else 'L'}_Mesh")
        bm_shutter.to_mesh(mesh_shutter)
        bm_shutter.free()
        
        obj_shutter = bpy.data.objects.new(f"Shutter_{'R' if side>0 else 'L'}", mesh_shutter)
        hinge_offset = rot_mat @ Vector((side * width * 0.48, -0.06, 0))
        obj_shutter.location = loc + hinge_offset
        obj_shutter.rotation_euler = (0, 0, rot_z + open_ang)
        obj_shutter.data.materials.append(mat_shutter)
        collection.objects.link(obj_shutter)
        
    # 4. Fluttering Lace Curtain inside window
    bm_curtain = bmesh.new()
    bmesh.ops.create_grid(bm_curtain, x_segments=8, y_segments=10, size=1.0)
    for v in bm_curtain.verts:
        v.co.x *= width * 0.42
        v.co.y *= height * 0.45
        # Flutter wave
        v.co.z = 0.03 * math.sin(v.co.x * 6.0) * math.cos(v.co.y * 4.0) + 0.02 * math.sin(v.co.y * 8.0)
    mesh_curtain = bpy.data.meshes.new("Lace_Curtain_Mesh")
    bm_curtain.to_mesh(mesh_curtain)
    bm_curtain.free()
    
    obj_curtain = bpy.data.objects.new("Fluttering_Lace_Curtain", mesh_curtain)
    obj_curtain.location = loc + rot_mat @ Vector((-width * 0.15, 0.04, 0))
    obj_curtain.rotation_euler = (math.pi/2, 0, rot_z)
    obj_curtain.data.materials.append(mat_curtain)
    collection.objects.link(obj_curtain)
    
    # 5. Brass Jingle Bell on Red Ribbon (snagged on shutter latch)
    bm_bell = bmesh.new()
    bmesh.ops.create_uvsphere(bm_bell, u_segments=12, v_segments=10, radius=0.014)
    for v in bm_bell.verts:
        if v.co.z < 0:
            v.co.z *= 0.6
    mesh_bell = bpy.data.meshes.new("Brass_Bell_Mesh")
    bm_bell.to_mesh(mesh_bell)
    bm_bell.free()
    
    obj_bell = bpy.data.objects.new("Brass_Jingle_Bell", mesh_bell)
    obj_bell.location = loc + rot_mat @ Vector((-width * 0.42, -0.12, -height * 0.1))
    obj_bell.data.materials.append(mat_brass)
    collection.objects.link(obj_bell)
    
    return obj_frame

def create_claw_post(location, height, radius, mats, collection=None):
    """Creates a vertical cedar wood post deeply shredded by cat claws."""
    if collection is None:
        collection = bpy.context.scene.collection
        
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=radius, radius2=radius, depth=height)
    for v in bm.verts:
        v.co.z += height * 0.5
        # Claw gouges between 0.2m and 0.6m height
        if 0.2 < v.co.z < 0.6:
            angle = math.atan2(v.co.y, v.co.x)
            v.co.x *= 1.0 + 0.12 * math.sin(angle * 8.0) * math.sin(v.co.z * 25.0)
            v.co.y *= 1.0 + 0.12 * math.cos(angle * 8.0) * math.sin(v.co.z * 25.0)
            
    mesh_post = bpy.data.meshes.new("Claw_Post_Mesh")
    bm.to_mesh(mesh_post)
    bm.free()
    
    obj_post = bpy.data.objects.new("Claw_Sharpening_Post", mesh_post)
    obj_post.location = location
    obj_post.data.materials.append(mats.get("wood_chestnut", mats.get("terracotta")))
    collection.objects.link(obj_post)
    for p in mesh_post.polygons:
        p.use_smooth = True
    return obj_post

print("scene_props module loaded.")
