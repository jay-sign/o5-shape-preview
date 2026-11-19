import bpy
import bmesh
import math
from mathutils import Vector, Euler, Matrix

def create_arch_mesh(name, width, height, length, segments=16, y_offset=0.0, curve_dx=0.0):
    """Creates an arched tunnel segment."""
    bm = bmesh.new()
    hw = width / 2.0
    h_wall = height * 0.55
    h_arch = height - h_wall
    
    # 2D profile
    profile = [Vector((-hw, 0, -0.4))]
    profile.append(Vector((-hw, 0, h_wall)))
    for i in range(segments + 1):
        ang = math.pi - (i / segments) * math.pi
        px = hw * math.cos(ang)
        pz = h_wall + h_arch * math.sin(ang)
        profile.append(Vector((px, 0, pz)))
    profile.append(Vector((hw, 0, h_wall)))
    profile.append(Vector((hw, 0, -0.4)))
    
    # Extrude along Y with optional curve
    num_steps = 10
    ring_verts = []
    for step in range(num_steps + 1):
        t = step / num_steps
        y = y_offset + t * length
        dx = (t ** 1.5) * curve_dx
        verts = [bm.verts.new((p.x + dx, y, p.z)) for p in profile]
        ring_verts.append(verts)
        
    for step in range(num_steps):
        r1 = ring_verts[step]
        r2 = ring_verts[step + 1]
        n = len(profile)
        for i in range(n - 1):
            bm.faces.new((r1[i], r1[i+1], r2[i+1], r2[i]))
        bm.faces.new((r1[-1], r1[0], r2[0], r2[-1]))
        
    # Caps
    bm.faces.new(ring_verts[0])
    bm.faces.new(list(reversed(ring_verts[-1])))
    
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj

print("Arch mesh helper ready")
