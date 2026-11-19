"""
Gable Roof Geometry Test
"""
import bpy
import bmesh
import math

def test_roof():
    bm = bmesh.new()
    # Test triangular gable roof builder
    w, d, z, h = 5.0, 6.0, 7.5, 3.2
    # Front triangle
    v0 = bm.verts.new((-w*0.5, -d*0.5, z))
    v1 = bm.verts.new((w*0.5, -d*0.5, z))
    v2 = bm.verts.new((0.0, -d*0.5, z + h))
    bm.faces.new((v0, v1, v2))
    
    # Back triangle
    v3 = bm.verts.new((-w*0.5, d*0.5, z))
    v4 = bm.verts.new((w*0.5, d*0.5, z))
    v5 = bm.verts.new((0.0, d*0.5, z + h))
    bm.faces.new((v3, v5, v4))
    
    # Left slope
    bm.faces.new((v0, v2, v5, v3))
    # Right slope
    bm.faces.new((v1, v4, v5, v2))
    
    print("Gable roof faces:", len(bm.faces))
    bm.free()

test_roof()
