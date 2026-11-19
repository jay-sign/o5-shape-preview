"""
Test script to generate and verify the procedural feline model in sphinx pose.
"""
import bpy
import bmesh
import math
from mathutils import Vector, Matrix, Euler

# Clear existing objects
bpy.ops.wm.read_factory_settings(use_empty=True)

def create_cat_material():
    mat = bpy.data.materials.new(name="Mat_Hero_Cat_Fur")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    out_node = nodes.new(type="ShaderNodeOutputMaterial")
    out_node.location = (600, 0)
    
    bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
    bsdf.location = (300, 0)
    bsdf.inputs["Roughness"].default_value = 0.55
    bsdf.inputs["Subsurface Weight"].default_value = 0.15
    bsdf.inputs["Subsurface Radius"].default_value = (0.8, 0.4, 0.2)
    bsdf.inputs["Subsurface Scale"].default_value = 0.05
    bsdf.inputs["Specular IOR Level"].default_value = 0.6
    
    # Procedural Tabby / Calico Fur Texture
    tex_coord = nodes.new(type="ShaderNodeTexCoord")
    tex_coord.location = (-700, 0)
    
    mapping = nodes.new(type="ShaderNodeMapping")
    mapping.location = (-500, 0)
    mapping.inputs["Scale"].default_value = (4.0, 8.0, 4.0)
    links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])
    
    # Wave texture for tabby stripes
    wave = nodes.new(type="ShaderNodeTexWave")
    wave.location = (-300, 100)
    wave.wave_type = 'BANDS'
    wave.rings_direction = 'Z'
    wave.inputs["Scale"].default_value = 5.0
    wave.inputs["Distortion"].default_value = 3.5
    wave.inputs["Detail"].default_value = 4.0
    wave.inputs["Detail Roughness"].default_value = 0.5
    links.new(mapping.outputs["Vector"], wave.inputs["Vector"])
    
    # Noise texture for fur breakup & patchiness
    noise = nodes.new(type="ShaderNodeTexNoise")
    noise.location = (-300, -150)
    noise.inputs["Scale"].default_value = 12.0
    noise.inputs["Detail"].default_value = 5.0
    links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    
    # Mix for stripe mask
    mix_stripe = nodes.new(type="ShaderNodeMix")
    mix_stripe.data_type = 'FLOAT'
    mix_stripe.location = (-100, 50)
    mix_stripe.inputs["Factor"].default_value = 0.4
    links.new(wave.outputs["Color"], mix_stripe.inputs[2])
    links.new(noise.outputs["Fac"], mix_stripe.inputs[3])
    
    # Color Ramp for Ginger Tabby Palette
    ramp = nodes.new(type="ShaderNodeValToRGB")
    ramp.location = (50, 50)
    # 0.0: Dark warm brown stripe (#733010)
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (0.35, 0.12, 0.03, 1.0)
    # 0.5: Rich golden ginger (#E27D2C)
    ramp.color_ramp.elements.new(0.55)
    ramp.color_ramp.elements[1].position = 0.55
    ramp.color_ramp.elements[1].color = (0.88, 0.48, 0.15, 1.0)
    # 1.0: Warm cream / golden highlight (#F4D0A4)
    ramp.color_ramp.elements[2].position = 0.85
    ramp.color_ramp.elements[2].color = (0.95, 0.82, 0.65, 1.0)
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
    bsdf.inputs["Base Color"].default_value = (0.55, 0.75, 0.18, 1.0)  # Luminous amber-green
    bsdf.inputs["Roughness"].default_value = 0.05
    bsdf.inputs["Specular IOR Level"].default_value = 0.8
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
    bsdf.inputs["Base Color"].default_value = (0.85, 0.45, 0.45, 1.0)  # Soft pink leather
    bsdf.inputs["Roughness"].default_value = 0.35
    bsdf.inputs["Subsurface Weight"].default_value = 0.25
    links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])
    return mat

def build_cat(location=(0, 0, 0), rotation_z=0.0, scale=1.0):
    """
    Builds a detailed feline model resting in sphinx pose.
    """
    mat_fur = create_cat_material()
    mat_eyes = create_cat_eyes_material()
    mat_nose = create_cat_nose_material()
    
    cat_root = bpy.data.objects.new("Hero_Feline", None)
    cat_root.location = location
    cat_root.rotation_euler = (0, 0, rotation_z)
    cat_root.scale = (scale, scale, scale)
    bpy.context.scene.collection.objects.link(cat_root)
    
    # 1. Torso / Body (Sphinx pose - resting on belly)
    bm = bmesh.new()
    # Create body ellipsoid
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=0.22)
    # Deform into resting feline torso
    for v in bm.verts:
        # Stretch along Y (spine), widen across X (ribcage), flatten base Z (belly)
        y_fac = v.co.y
        x_width = 1.0 - 0.2 * (y_fac / 0.22)  # slightly wider at ribs than hips
        v.co.x *= 0.85 * x_width
        v.co.y *= 1.45  # length along spine (~0.64m total)
        # Flatten belly at bottom
        if v.co.z < 0:
            v.co.z *= 0.65
        else:
            # Arch spine slightly
            v.co.z *= 0.95 + 0.15 * math.cos(y_fac * 5.0)
    
    mesh_body = bpy.data.meshes.new("Cat_Body_Mesh")
    bm.to_mesh(mesh_body)
    bm.free()
    
    obj_body = bpy.data.objects.new("Cat_Torso", mesh_body)
    obj_body.location = (0, 0, 0.12)
    obj_body.parent = cat_root
    obj_body.data.materials.append(mat_fur)
    bpy.context.scene.collection.objects.link(obj_body)
    
    # Subsurf & Smooth
    mod_sub = obj_body.modifiers.new(name="Subdivision", type='SUBSURF')
    mod_sub.levels = 1
    mod_sub.render_levels = 2
    for p in mesh_body.polygons:
        p.use_smooth = True
        
    # 2. Chest & Shoulder Mass
    bm_chest = bmesh.new()
    bmesh.ops.create_uvsphere(bm_chest, u_segments=16, v_segments=12, radius=0.14)
    for v in bm_chest.verts:
        v.co.x *= 0.9
        v.co.y *= 0.9
        v.co.z *= 1.15
    mesh_chest = bpy.data.meshes.new("Cat_Chest_Mesh")
    bm_chest.to_mesh(mesh_chest)
    bm_chest.free()
    
    obj_chest = bpy.data.objects.new("Cat_Chest", mesh_chest)
    obj_chest.location = (0, 0.18, 0.16)
    obj_chest.parent = cat_root
    obj_chest.data.materials.append(mat_fur)
    bpy.context.scene.collection.objects.link(obj_chest)
    for p in mesh_chest.polygons:
        p.use_smooth = True
        
    # 3. Head & Muzzle
    bm_head = bmesh.new()
    bmesh.ops.create_uvsphere(bm_head, u_segments=20, v_segments=16, radius=0.10)
    for v in bm_head.verts:
        # Widen cheeks, flatten forehead slightly
        if v.co.y < 0: # back of skull
            v.co.y *= 0.9
        else: # face
            v.co.y *= 1.1
        # cheek pouches
        if v.co.z < 0.02 and v.co.y > -0.02:
            v.co.x *= 1.18
    mesh_head = bpy.data.meshes.new("Cat_Head_Mesh")
    bm_head.to_mesh(mesh_head)
    bm_head.free()
    
    obj_head = bpy.data.objects.new("Cat_Head", mesh_head)
    # Head turned slightly toward viewer (+12 deg Z, +5 deg Y)
    obj_head.location = (0.01, 0.28, 0.26)
    obj_head.rotation_euler = (math.radians(-8), math.radians(5), math.radians(14))
    obj_head.parent = cat_root
    obj_head.data.materials.append(mat_fur)
    bpy.context.scene.collection.objects.link(obj_head)
    for p in mesh_head.polygons:
        p.use_smooth = True
        
    # Muzzle & Whisker Pads
    bm_muzzle = bmesh.new()
    bmesh.ops.create_uvsphere(bm_muzzle, u_segments=12, v_segments=10, radius=0.045)
    for v in bm_muzzle.verts:
        v.co.x *= 1.2  # wide whisker pads
        v.co.y *= 1.1
        v.co.z *= 0.75
    mesh_muzzle = bpy.data.meshes.new("Cat_Muzzle_Mesh")
    bm_muzzle.to_mesh(mesh_muzzle)
    bm_muzzle.free()
    
    obj_muzzle = bpy.data.objects.new("Cat_Muzzle", mesh_muzzle)
    obj_muzzle.location = (0, 0.075, -0.02)
    obj_muzzle.parent = obj_head
    obj_muzzle.data.materials.append(mat_fur)
    bpy.context.scene.collection.objects.link(obj_muzzle)
    for p in mesh_muzzle.polygons:
        p.use_smooth = True
        
    # Nose Leather
    bm_nose = bmesh.new()
    bmesh.ops.create_cone(bm_nose, cap_ends=True, cap_tris=False, segments=8, radius1=0.014, radius2=0.002, depth=0.012)
    for v in bm_nose.verts:
        v.co.x *= 1.1
    mesh_nose = bpy.data.meshes.new("Cat_Nose_Mesh")
    bm_nose.to_mesh(mesh_nose)
    bm_nose.free()
    
    obj_nose = bpy.data.objects.new("Cat_Nose", mesh_nose)
    obj_nose.location = (0, 0.11, -0.008)
    obj_nose.rotation_euler = (math.radians(70), 0, 0)
    obj_nose.parent = obj_head
    obj_nose.data.materials.append(mat_nose)
    bpy.context.scene.collection.objects.link(obj_nose)
    
    # Eyes (Left & Right)
    for side in [-1, 1]:
        bm_eye = bmesh.new()
        bmesh.ops.create_uvsphere(bm_eye, u_segments=12, v_segments=10, radius=0.016)
        for v in bm_eye.verts:
            v.co.x *= 1.1
            v.co.y *= 0.6
            v.co.z *= 0.85
        mesh_eye = bpy.data.meshes.new(f"Cat_Eye_{'R' if side>0 else 'L'}_Mesh")
        bm_eye.to_mesh(mesh_eye)
        bm_eye.free()
        
        obj_eye = bpy.data.objects.new(f"Cat_Eye_{'R' if side>0 else 'L'}", mesh_eye)
        obj_eye.location = (side * 0.042, 0.065, 0.022)
        obj_eye.rotation_euler = (math.radians(10), math.radians(side * -15), math.radians(side * 20))
        obj_eye.parent = obj_head
        obj_eye.data.materials.append(mat_eyes)
        bpy.context.scene.collection.objects.link(obj_eye)
        for p in mesh_eye.polygons:
            p.use_smooth = True
            
    # Ears (Triangular upright feline ears with curved concha)
    for side in [-1, 1]:
        bm_ear = bmesh.new()
        bmesh.ops.create_cone(bm_ear, cap_ends=True, cap_tris=False, segments=10, radius1=0.045, radius2=0.005, depth=0.08)
        for v in bm_ear.verts:
            v.co.x *= 0.75
            # Flatten in Y to create cupped ear shell
            if v.co.y > 0:
                v.co.y *= 0.3
            else:
                v.co.y *= 0.85
        mesh_ear = bpy.data.meshes.new(f"Cat_Ear_{'R' if side>0 else 'L'}_Mesh")
        bm_ear.to_mesh(mesh_ear)
        bm_ear.free()
        
        obj_ear = bpy.data.objects.new(f"Cat_Ear_{'R' if side>0 else 'L'}", mesh_ear)
        obj_ear.location = (side * 0.058, -0.01, 0.08)
        obj_ear.rotation_euler = (math.radians(-15), math.radians(side * 28), math.radians(side * -18))
        obj_ear.parent = obj_head
        obj_ear.data.materials.append(mat_fur)
        bpy.context.scene.collection.objects.link(obj_ear)
        for p in mesh_ear.polygons:
            p.use_smooth = True

    # 4. Front Paws (Extended forward in sphinx pose)
    for side in [-1, 1]:
        # Upper forearm
        bm_leg = bmesh.new()
        bmesh.ops.create_cone(bm_leg, cap_ends=True, segments=12, radius1=0.032, radius2=0.032, depth=0.18)
        for v in bm_leg.verts:
            v.co.x *= 0.85
        mesh_leg = bpy.data.meshes.new(f"Cat_Foreleg_{'R' if side>0 else 'L'}_Mesh")
        bm_leg.to_mesh(mesh_leg)
        bm_leg.free()
        
        obj_leg = bpy.data.objects.new(f"Cat_Foreleg_{'R' if side>0 else 'L'}", mesh_leg)
        obj_leg.location = (side * 0.07, 0.22, 0.05)
        obj_leg.rotation_euler = (math.radians(75), 0, math.radians(side * -5))
        obj_leg.parent = cat_root
        obj_leg.data.materials.append(mat_fur)
        bpy.context.scene.collection.objects.link(obj_leg)
        for p in mesh_leg.polygons:
            p.use_smooth = True
            
        # Paw (Tucked/flat resting on tile)
        bm_paw = bmesh.new()
        bmesh.ops.create_uvsphere(bm_paw, u_segments=12, v_segments=10, radius=0.038)
        for v in bm_paw.verts:
            v.co.x *= 0.95
            v.co.y *= 1.35
            v.co.z *= 0.55  # flattened pad
        mesh_paw = bpy.data.meshes.new(f"Cat_Paw_{'R' if side>0 else 'L'}_Mesh")
        bm_paw.to_mesh(mesh_paw)
        bm_paw.free()
        
        obj_paw = bpy.data.objects.new(f"Cat_Paw_{'R' if side>0 else 'L'}", mesh_paw)
        obj_paw.location = (side * 0.065, 0.32, 0.02)
        obj_paw.parent = cat_root
        obj_paw.data.materials.append(mat_fur)
        bpy.context.scene.collection.objects.link(obj_paw)
        for p in mesh_paw.polygons:
            p.use_smooth = True

    # 5. Hind Haunches (Folded neatly at flanks)
    for side in [-1, 1]:
        bm_haunch = bmesh.new()
        bmesh.ops.create_uvsphere(bm_haunch, u_segments=16, v_segments=12, radius=0.13)
        for v in bm_haunch.verts:
            v.co.x *= 0.75
            v.co.y *= 1.3
            v.co.z *= 0.85
        mesh_haunch = bpy.data.meshes.new(f"Cat_Haunch_{'R' if side>0 else 'L'}_Mesh")
        bm_haunch.to_mesh(mesh_haunch)
        bm_haunch.free()
        
        obj_haunch = bpy.data.objects.new(f"Cat_Haunch_{'R' if side>0 else 'L'}", mesh_haunch)
        obj_haunch.location = (side * 0.12, -0.12, 0.10)
        obj_haunch.rotation_euler = (math.radians(-10), math.radians(side * 12), math.radians(side * 8))
        obj_haunch.parent = cat_root
        obj_haunch.data.materials.append(mat_fur)
        bpy.context.scene.collection.objects.link(obj_haunch)
        for p in mesh_haunch.polygons:
            p.use_smooth = True

    # 6. Tail (Curving gracefully around flank)
    curve_data = bpy.data.curves.new("Cat_Tail_Curve", type='CURVE')
    curve_data.dimensions = '3D'
    curve_data.bevel_depth = 0.022
    curve_data.bevel_resolution = 4
    
    spline = curve_data.splines.new('BEZIER')
    # Tail points curving around right haunch
    tail_pts = [
        Vector((0.0, -0.28, 0.08)),
        Vector((0.08, -0.32, 0.04)),
        Vector((0.18, -0.26, 0.02)),
        Vector((0.22, -0.10, 0.02)),
        Vector((0.19, 0.05, 0.03)),
        Vector((0.14, 0.15, 0.05))
    ]
    spline.bezier_points.add(len(tail_pts) - 1)
    for i, pt in enumerate(tail_pts):
        bp = spline.bezier_points[i]
        bp.co = pt
        bp.handle_left_type = 'AUTO'
        bp.handle_right_type = 'AUTO'
        # Taper tail toward tip
        bp.radius = 1.0 - 0.5 * (i / (len(tail_pts) - 1))
        
    obj_tail = bpy.data.objects.new("Cat_Tail", curve_data)
    obj_tail.parent = cat_root
    obj_tail.data.materials.append(mat_fur)
    bpy.context.scene.collection.objects.link(obj_tail)
    
    # 7. Whiskers (Curving translucent whiskers projecting from muzzle)
    whisker_curve = bpy.data.curves.new("Cat_Whiskers_Curve", type='CURVE')
    whisker_curve.dimensions = '3D'
    whisker_curve.bevel_depth = 0.0012
    whisker_curve.bevel_resolution = 2
    
    mat_whisker = bpy.data.materials.new(name="Mat_Cat_Whiskers")
    mat_whisker.use_nodes = True
    mat_whisker.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.95, 0.92, 0.85, 1.0)
    mat_whisker.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = 0.4
    mat_whisker.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.2
    
    whisker_angles = [
        # (side, angle_up, angle_back, length)
        (-1, 5, 25, 0.09), (-1, -8, 20, 0.10), (-1, 15, 30, 0.08), (-1, -18, 35, 0.08),
        (1, 5, 25, 0.09), (1, -8, 20, 0.10), (1, 15, 30, 0.08), (1, -18, 35, 0.08)
    ]
    for side, ang_up, ang_back, w_len in whisker_angles:
        sp = whisker_curve.splines.new('BEZIER')
        p0 = Vector((side * 0.035, 0.08, -0.01))
        p1 = p0 + Vector((side * math.cos(math.radians(ang_back)) * 0.5 * w_len,
                          math.sin(math.radians(ang_back)) * -0.3 * w_len,
                          math.sin(math.radians(ang_up)) * 0.5 * w_len))
        p2 = p0 + Vector((side * math.cos(math.radians(ang_back)) * w_len,
                          math.sin(math.radians(ang_back)) * -0.6 * w_len,
                          math.sin(math.radians(ang_up)) * w_len - 0.015))  # droop at tip
        sp.bezier_points.add(2)
        sp.bezier_points[0].co = p0
        sp.bezier_points[1].co = p1
        sp.bezier_points[2].co = p2
        for bp in sp.bezier_points:
            bp.handle_left_type = 'AUTO'
            bp.handle_right_type = 'AUTO'
            
    obj_whiskers = bpy.data.objects.new("Cat_Whiskers", whisker_curve)
    obj_whiskers.parent = obj_head
    obj_whiskers.data.materials.append(mat_whisker)
    bpy.context.scene.collection.objects.link(obj_whiskers)
    
    return cat_root

build_cat()
print("Cat successfully generated!")
