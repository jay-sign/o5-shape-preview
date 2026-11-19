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

# Create cutter with bmesh
def make_arch_cutter(name, width, height, y_start, y_end, center_x_start, center_x_end,
                     floor_z=-0.3, wall_ratio=0.55, segments=18, steps=12, top_extra_w=0.0):
    bm = bmesh.new()
    hw = width / 2.0
    h_wall = height * wall_ratio
    h_arch = height - h_wall
    
    # 2D profile (counter-clockwise in XZ plane when viewed from +Y: bottom-right -> bottom-left -> top-left -> top-right)
    # Let's trace CCW: (hw, -0.3) -> (hw, h_wall) -> arch -> (-hw, h_wall) -> (-hw, -0.3)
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
        
    # Cap 1 (at y_start, normal pointing -Y)
    bm.faces.new(ring_verts[0])
    # Cap 2 (at y_end, normal pointing +Y)
    bm.faces.new(list(reversed(ring_verts[-1])))
    
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj

hall = make_arch_cutter("Hall", 8.2, 3.3, -5.0, 1.1, -0.1, -0.1)

mod = rock_mass.modifiers.new("Bool", 'BOOLEAN')
mod.operation = 'DIFFERENCE'
mod.object = hall
mod.solver = 'EXACT'

bpy.context.view_layer.objects.active = rock_mass
bpy.ops.object.modifier_apply(modifier="Bool")

print(f"Rock mass after boolean: {len(rock_mass.data.vertices)} vertices, {len(rock_mass.data.polygons)} faces")
