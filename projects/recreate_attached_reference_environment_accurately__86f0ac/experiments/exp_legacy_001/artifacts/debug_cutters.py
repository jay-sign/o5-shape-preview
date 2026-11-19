import bpy
import bmesh
import math
from mathutils import Vector

bpy.ops.wm.read_factory_settings(use_empty=True)

# Build a test rock mass
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 2.5, 1.5))
rock_mass = bpy.context.active_object
rock_mass.scale = (16.0, 18.0, 7.0)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

def make_arch_cutter(name, width, height, y_start, y_end, center_x_start, center_x_end,
                     floor_z=-0.35, wall_ratio=0.55, segments=20, steps=12, top_extra_w=0.0):
    bm = bmesh.new()
    hw = width / 2.0
    h_wall = height * wall_ratio
    h_arch = height - h_wall
    
    profile = [Vector((hw, 0, floor_z)), Vector((hw, 0, h_wall))]
    for i in range(segments + 1):
        ang = (i / segments) * math.pi
        px = (hw + top_extra_w) * math.cos(ang)
        pz = h_wall + h_arch * math.sin(ang)
        profile.append(Vector((px, 0, pz)))
    profile.append(Vector((-hw, 0, h_wall)))
    profile.append(Vector((-hw, 0, floor_z)))
    
    ring_verts = []
    for s in range(steps + 1):
        t = s / steps
        y = y_start + t * (y_end - y_start)
        cx = center_x_start + t * (center_x_end - center_x_start)
        verts = [bm.verts.new((p.x + cx, y, p.z)) for p in profile]
        ring_verts.append(verts)
        
    for s in range(steps):
        r1 = ring_verts[s]
        r2 = ring_verts[s + 1]
        n = len(profile)
        for i in range(n - 1):
            bm.faces.new((r1[i], r2[i], r2[i+1], r1[i+1]))
        bm.faces.new((r1[-1], r2[-1], r2[0], r1[0]))
        
    bm.faces.new(ring_verts[0])
    bm.faces.new(list(reversed(ring_verts[-1])))
    
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj

hall = make_arch_cutter("Hall", 8.6, 3.4, -6.0, 1.05, -0.05, -0.05)
portal_a = make_arch_cutter("Portal_A", 1.2, 2.25, 0.8, 4.2, -2.25, -2.55)
portal_b = make_arch_cutter("Portal_B", 1.4, 2.45, 0.8, 3.4, 0.15, 0.15)
portal_c = make_arch_cutter("Portal_C", 1.6, 2.55, 0.8, 3.5, 2.45, 2.75)

cutters = [hall, portal_a, portal_b, portal_c]

for c in cutters:
    mod = rock_mass.modifiers.new("Bool", 'BOOLEAN')
    mod.operation = 'DIFFERENCE'
    mod.object = c
    mod.solver = 'EXACT'
    bpy.context.view_layer.objects.active = rock_mass
    bpy.ops.object.modifier_apply(modifier="Bool")
    print(f"After {c.name}: {len(rock_mass.data.vertices)} vertices, {len(rock_mass.data.polygons)} polygons")
    bpy.data.objects.remove(c)
