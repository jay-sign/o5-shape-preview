"""
Hero Feline generator for 'The Rooftop Haven of the Sunlit Felines'.
Builds a beautiful, anatomically grounded cat resting in sphinx pose.
"""

import bpy
import bmesh
import math
from mathutils import Vector, Matrix, Euler

def create_cat_material():
    mat = bpy.data.materials.new(name="Mat_Hero_Cat_Fur")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    out_node = nodes.new(type="ShaderNodeOutputMaterial")
    bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.52
    bsdf.inputs["Subsurface Weight"].default_value = 0.18
    bsdf.inputs["Subsurface Radius"].default_value = (0.9, 0.45, 0.25)
    bsdf.inputs["Subsurface Scale"].default_value = 0.04
    bsdf.inputs["Specular IOR Level"].default_value = 0.65
    
    tex_coord = nodes.new(type="ShaderNodeTexCoord")
    mapping = nodes.new(type="ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (4.5, 9.0, 4.5)
    links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])
    
    wave = nodes.new(type="ShaderNodeTexWave")
    wave.wave_type = 'BANDS'
    wave.rings_direction = 'Z'
    wave.inputs["Scale"].default_value = 5.5
    wave.inputs["Distortion"].default_value = 3.2
    wave.inputs["Detail"].default_value = 4.0
    wave.inputs["Detail Roughness"].default_value = 0.5
    links.new(mapping.outputs["Vector"], wave.inputs["Vector"])
    
    noise = nodes.new(type="ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 14.0
    noise.inputs["Detail"].default_value = 5.0
    links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    
    mix_stripe = nodes.new(type="ShaderNodeMix")
    mix_stripe.data_type = 'FLOAT'
    mix_stripe.inputs["Factor"].default_value = 0.35
    links.new(wave.outputs["Color"], mix_stripe.inputs[2])
    links.new(noise.outputs["Fac"], mix_stripe.inputs[3])
    
    ramp = nodes.new(type="ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.28
    ramp.color_ramp.elements[0].color = (0.35, 0.12, 0.03, 1.0) # Dark warm brown tabby stripe
    ramp.color_ramp.elements.new(0.55)
    ramp.color_ramp.elements[1].position = 0.55
    ramp.color_ramp.elements[1].color = (0.88, 0.48, 0.15, 1.0) # Rich golden ginger
    ramp.color_ramp.elements[2].position = 0.82
    ramp.color_ramp.elements[2].color = (0.95, 0.85, 0.70, 1.0) # Warm cream bib highlight
    links.new(mix_stripe.outputs["Result"], ramp.inputs["Fac"])
    
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])
    return mat

def create_cat_eyes_material():
    mat = bpy.data.materials.new(name="Mat_Cat_Eyes")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out_node = nodes.new(type="ShaderNodeOutputMaterial")
    bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.62, 0.78, 0.22, 1.0) # Luminous amber-green
    bsdf.inputs["Roughness"].default_value = 0.04
    bsdf.inputs["Specular IOR Level"].default_value = 0.85
    links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])
    return mat

def create_cat_nose_material():
    mat = bpy.data.materials.new(name="Mat_Cat_Nose")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out_node = nodes.new(type="ShaderNodeOutputMaterial")
    bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.88, 0.48, 0.48, 1.0) # Soft pink leather
    bsdf.inputs["Roughness"].default_value = 0.32
    bsdf.inputs["Subsurface Weight"].default_value = 0.3
    links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])
    return mat

def create_hero_cat(location=(0, 0, 0), rotation=(0, 0, 0), scale=1.0, collection=None):
    """
    Builds the hero feline resting in sphinx pose.
    """
    if collection is None:
        collection = bpy.context.scene.collection
        
    mat_fur = create_cat_material()
    mat_eyes = create_cat_eyes_material()
    mat_nose = create_cat_nose_material()
    
    cat_root = bpy.data.objects.new("Hero_Feline_GingerTabby", None)
    cat_root.location = location
    cat_root.rotation_euler = rotation
    cat_root.scale = (scale, scale, scale)
    collection.objects.link(cat_root)
    
    # 1. Torso / Body (Sphinx pose - resting on belly)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=0.20)
    for v in bm.verts:
        y_fac = v.co.y
        x_width = 1.0 - 0.2 * (y_fac / 0.20)
        v.co.x *= 0.85 * x_width
        v.co.y *= 1.45
        if v.co.z < 0:
            v.co.z *= 0.65
        else:
            v.co.z *= 0.95 + 0.15 * math.cos(y_fac * 5.0)
    mesh_body = bpy.data.meshes.new("Cat_Body_Mesh")
    bm.to_mesh(mesh_body)
    bm.free()
    
    obj_body = bpy.data.objects.new("Cat_Torso", mesh_body)
    obj_body.location = (0, 0, 0.11)
    obj_body.parent = cat_root
    obj_body.data.materials.append(mat_fur)
    collection.objects.link(obj_body)
    
    mod_sub = obj_body.modifiers.new(name="Subdivision", type='SUBSURF')
    mod_sub.levels = 1
    mod_sub.render_levels = 2
    for p in mesh_body.polygons:
        p.use_smooth = True
        
    # 2. Chest & Shoulder Mass
    bm_chest = bmesh.new()
    bmesh.ops.create_uvsphere(bm_chest, u_segments=16, v_segments=12, radius=0.13)
    for v in bm_chest.verts:
        v.co.x *= 0.9
        v.co.y *= 0.9
        v.co.z *= 1.15
    mesh_chest = bpy.data.meshes.new("Cat_Chest_Mesh")
    bm_chest.to_mesh(mesh_chest)
    bm_chest.free()
    
    obj_chest = bpy.data.objects.new("Cat_Chest", mesh_chest)
    obj_chest.location = (0, 0.16, 0.15)
    obj_chest.parent = cat_root
    obj_chest.data.materials.append(mat_fur)
    collection.objects.link(obj_chest)
    for p in mesh_chest.polygons:
        p.use_smooth = True
        
    # 3. Head & Muzzle
    bm_head = bmesh.new()
    bmesh.ops.create_uvsphere(bm_head, u_segments=20, v_segments=16, radius=0.095)
    for v in bm_head.verts:
        if v.co.y < 0:
            v.co.y *= 0.9
        else:
            v.co.y *= 1.1
        if v.co.z < 0.02 and v.co.y > -0.02:
            v.co.x *= 1.18
    mesh_head = bpy.data.meshes.new("Cat_Head_Mesh")
    bm_head.to_mesh(mesh_head)
    bm_head.free()
    
    obj_head = bpy.data.objects.new("Cat_Head", mesh_head)
    # Head turned slightly toward viewer/horizon
    obj_head.location = (0.01, 0.25, 0.24)
    obj_head.rotation_euler = (math.radians(-6), math.radians(4), math.radians(16))
    obj_head.parent = cat_root
    obj_head.data.materials.append(mat_fur)
    collection.objects.link(obj_head)
    for p in mesh_head.polygons:
        p.use_smooth = True
        
    # Muzzle & Whisker Pads
    bm_muzzle = bmesh.new()
    bmesh.ops.create_uvsphere(bm_muzzle, u_segments=12, v_segments=10, radius=0.042)
    for v in bm_muzzle.verts:
        v.co.x *= 1.2
        v.co.y *= 1.1
        v.co.z *= 0.75
    mesh_muzzle = bpy.data.meshes.new("Cat_Muzzle_Mesh")
    bm_muzzle.to_mesh(mesh_muzzle)
    bm_muzzle.free()
    
    obj_muzzle = bpy.data.objects.new("Cat_Muzzle", mesh_muzzle)
    obj_muzzle.location = (0, 0.07, -0.02)
    obj_muzzle.parent = obj_head
    obj_muzzle.data.materials.append(mat_fur)
    collection.objects.link(obj_muzzle)
    for p in mesh_muzzle.polygons:
        p.use_smooth = True
        
    # Nose Leather
    bm_nose = bmesh.new()
    bmesh.ops.create_cone(bm_nose, cap_ends=True, segments=8, radius1=0.013, radius2=0.002, depth=0.012)
    for v in bm_nose.verts:
        v.co.x *= 1.1
    mesh_nose = bpy.data.meshes.new("Cat_Nose_Mesh")
    bm_nose.to_mesh(mesh_nose)
    bm_nose.free()
    
    obj_nose = bpy.data.objects.new("Cat_Nose", mesh_nose)
    obj_nose.location = (0, 0.105, -0.008)
    obj_nose.rotation_euler = (math.radians(70), 0, 0)
    obj_nose.parent = obj_head
    obj_nose.data.materials.append(mat_nose)
    collection.objects.link(obj_nose)
    
    # Eyes (Left & Right)
    for side in [-1, 1]:
        bm_eye = bmesh.new()
        bmesh.ops.create_uvsphere(bm_eye, u_segments=12, v_segments=10, radius=0.015)
        for v in bm_eye.verts:
            v.co.x *= 1.1
            v.co.y *= 0.6
            v.co.z *= 0.85
        mesh_eye = bpy.data.meshes.new(f"Cat_Eye_{'R' if side>0 else 'L'}_Mesh")
        bm_eye.to_mesh(mesh_eye)
        bm_eye.free()
        
        obj_eye = bpy.data.objects.new(f"Cat_Eye_{'R' if side>0 else 'L'}", mesh_eye)
        obj_eye.location = (side * 0.04, 0.062, 0.02)
        obj_eye.rotation_euler = (math.radians(10), math.radians(side * -15), math.radians(side * 20))
        obj_eye.parent = obj_head
        obj_eye.data.materials.append(mat_eyes)
        collection.objects.link(obj_eye)
        for p in mesh_eye.polygons:
            p.use_smooth = True
            
    # Ears
    for side in [-1, 1]:
        bm_ear = bmesh.new()
        bmesh.ops.create_cone(bm_ear, cap_ends=True, segments=10, radius1=0.042, radius2=0.004, depth=0.075)
        for v in bm_ear.verts:
            v.co.x *= 0.75
            if v.co.y > 0:
                v.co.y *= 0.3
            else:
                v.co.y *= 0.85
        mesh_ear = bpy.data.meshes.new(f"Cat_Ear_{'R' if side>0 else 'L'}_Mesh")
        bm_ear.to_mesh(mesh_ear)
        bm_ear.free()
        
        obj_ear = bpy.data.objects.new(f"Cat_Ear_{'R' if side>0 else 'L'}", mesh_ear)
        obj_ear.location = (side * 0.055, -0.01, 0.075)
        obj_ear.rotation_euler = (math.radians(-15), math.radians(side * 28), math.radians(side * -18))
        obj_ear.parent = obj_head
        obj_ear.data.materials.append(mat_fur)
        collection.objects.link(obj_ear)
        for p in mesh_ear.polygons:
            p.use_smooth = True

    # 4. Forelegs & Paws
    for side in [-1, 1]:
        bm_leg = bmesh.new()
        bmesh.ops.create_cone(bm_leg, cap_ends=True, segments=12, radius1=0.03, radius2=0.03, depth=0.16)
        for v in bm_leg.verts:
            v.co.x *= 0.85
        mesh_leg = bpy.data.meshes.new(f"Cat_Foreleg_{'R' if side>0 else 'L'}_Mesh")
        bm_leg.to_mesh(mesh_leg)
        bm_leg.free()
        
        obj_leg = bpy.data.objects.new(f"Cat_Foreleg_{'R' if side>0 else 'L'}", mesh_leg)
        obj_leg.location = (side * 0.065, 0.20, 0.045)
        obj_leg.rotation_euler = (math.radians(75), 0, math.radians(side * -5))
        obj_leg.parent = cat_root
        obj_leg.data.materials.append(mat_fur)
        collection.objects.link(obj_leg)
        for p in mesh_leg.polygons:
            p.use_smooth = True
            
        bm_paw = bmesh.new()
        bmesh.ops.create_uvsphere(bm_paw, u_segments=12, v_segments=10, radius=0.035)
        for v in bm_paw.verts:
            v.co.x *= 0.95
            v.co.y *= 1.35
            v.co.z *= 0.55
        mesh_paw = bpy.data.meshes.new(f"Cat_Paw_{'R' if side>0 else 'L'}_Mesh")
        bm_paw.to_mesh(mesh_paw)
        bm_paw.free()
        
        obj_paw = bpy.data.objects.new(f"Cat_Paw_{'R' if side>0 else 'L'}", mesh_paw)
        obj_paw.location = (side * 0.06, 0.29, 0.02)
        obj_paw.parent = cat_root
        obj_paw.data.materials.append(mat_fur)
        collection.objects.link(obj_paw)
        for p in mesh_paw.polygons:
            p.use_smooth = True

    # 5. Hind Haunches
    for side in [-1, 1]:
        bm_haunch = bmesh.new()
        bmesh.ops.create_uvsphere(bm_haunch, u_segments=16, v_segments=12, radius=0.12)
        for v in bm_haunch.verts:
            v.co.x *= 0.75
            v.co.y *= 1.3
            v.co.z *= 0.85
        mesh_haunch = bpy.data.meshes.new(f"Cat_Haunch_{'R' if side>0 else 'L'}_Mesh")
        bm_haunch.to_mesh(mesh_haunch)
        bm_haunch.free()
        
        obj_haunch = bpy.data.objects.new(f"Cat_Haunch_{'R' if side>0 else 'L'}", mesh_haunch)
        obj_haunch.location = (side * 0.11, -0.11, 0.09)
        obj_haunch.rotation_euler = (math.radians(-10), math.radians(side * 12), math.radians(side * 8))
        obj_haunch.parent = cat_root
        obj_haunch.data.materials.append(mat_fur)
        collection.objects.link(obj_haunch)
        for p in mesh_haunch.polygons:
            p.use_smooth = True

    # 6. Tail
    curve_data = bpy.data.curves.new("Cat_Tail_Curve", type='CURVE')
    curve_data.dimensions = '3D'
    curve_data.bevel_depth = 0.020
    curve_data.bevel_resolution = 4
    
    spline = curve_data.splines.new('BEZIER')
    tail_pts = [
        Vector((0.0, -0.26, 0.07)),
        Vector((0.07, -0.30, 0.04)),
        Vector((0.16, -0.24, 0.02)),
        Vector((0.20, -0.09, 0.02)),
        Vector((0.17, 0.04, 0.03)),
        Vector((0.13, 0.13, 0.04))
    ]
    spline.bezier_points.add(len(tail_pts) - 1)
    for i, pt in enumerate(tail_pts):
        bp = spline.bezier_points[i]
        bp.co = pt
        bp.handle_left_type = 'AUTO'
        bp.handle_right_type = 'AUTO'
        bp.radius = 1.0 - 0.5 * (i / (len(tail_pts) - 1))
        
    obj_tail = bpy.data.objects.new("Cat_Tail", curve_data)
    obj_tail.parent = cat_root
    obj_tail.data.materials.append(mat_fur)
    collection.objects.link(obj_tail)
    
    # 7. Whiskers
    whisker_curve = bpy.data.curves.new("Cat_Whiskers_Curve", type='CURVE')
    whisker_curve.dimensions = '3D'
    whisker_curve.bevel_depth = 0.0011
    whisker_curve.bevel_resolution = 2
    
    mat_whisker = bpy.data.materials.new(name="Mat_Cat_Whiskers")
    mat_whisker.use_nodes = True
    mat_whisker.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.95, 0.92, 0.85, 1.0)
    mat_whisker.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = 0.4
    mat_whisker.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.2
    
    whisker_angles = [
        (-1, 5, 25, 0.085), (-1, -8, 20, 0.095), (-1, 15, 30, 0.075), (-1, -18, 35, 0.075),
        (1, 5, 25, 0.085), (1, -8, 20, 0.095), (1, 15, 30, 0.075), (1, -18, 35, 0.075)
    ]
    for side, ang_up, ang_back, w_len in whisker_angles:
        sp = whisker_curve.splines.new('BEZIER')
        p0 = Vector((side * 0.032, 0.075, -0.01))
        p1 = p0 + Vector((side * math.cos(math.radians(ang_back)) * 0.5 * w_len,
                          math.sin(math.radians(ang_back)) * -0.3 * w_len,
                          math.sin(math.radians(ang_up)) * 0.5 * w_len))
        p2 = p0 + Vector((side * math.cos(math.radians(ang_back)) * w_len,
                          math.sin(math.radians(ang_back)) * -0.6 * w_len,
                          math.sin(math.radians(ang_up)) * w_len - 0.012))
        sp.bezier_points.add(2)
        sp.bezier_points[0].co = p0
        sp.bezier_points[1].co = p1
        sp.bezier_points[2].co = p2
    obj_whiskers = bpy.data.objects.new("Cat_Whiskers", whisker_curve)
    obj_whiskers.parent = obj_head
    obj_whiskers.matrix_local = Matrix.Identity(4)
    obj_whiskers.data.materials.append(mat_whisker)
    collection.objects.link(obj_whiskers)
    
    return cat_root
print("scene_cat module loaded.")
