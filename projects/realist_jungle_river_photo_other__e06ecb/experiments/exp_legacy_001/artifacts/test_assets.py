import bpy
import bmesh
import math
from mathutils import Vector, Matrix, Euler
import random

def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)

def create_alocasia_leaf(bm, base_pos, length=1.5, width=0.7, curl=0.25):
    """Generate a high-detail sagittate Alocasia broadleaf with central vein and lobes."""
    segments_len = 14
    segments_width = 8
    
    verts_grid = []
    for i in range(segments_len + 1):
        t = i / segments_len
        # Sagittate shape profile
        if t < 0.2:
            # Basal sinus / lobes
            w = width * (t / 0.2) * 0.9
            z_offset = -math.sin(t * math.pi) * 0.1
        elif t < 0.7:
            # Main wide blade
            w = width * (1.0 - 0.2 * ((t - 0.2) / 0.5) ** 2)
            z_offset = math.sin((t - 0.2) / 0.5 * math.pi) * 0.08
        else:
            # Tapering tip (acuminate)
            w = width * 0.8 * (1.0 - (t - 0.7) / 0.3) ** 1.5
            z_offset = -math.sin((t - 0.7) / 0.3 * math.pi * 0.5) * curl
            
        row = []
        y = t * length
        for j in range(segments_width + 1):
            u = (j / segments_width) * 2.0 - 1.0 # -1 to +1
            x = u * w * 0.5
            
            # V-shaped cross section (raised central vein)
            v_depth = -abs(u) * 0.08 + (0.02 if abs(u) < 0.1 else 0.0)
            z = z_offset + v_depth
            
            # Slight downward curl on outer edges
            z -= (u ** 2) * 0.06
            
            v = bm.verts.new(base_pos + Vector((x, y, z)))
            row.append(v)
        verts_grid.append(row)
        
    for i in range(segments_len):
        for j in range(segments_width):
            v1 = verts_grid[i][j]
            v2 = verts_grid[i+1][j]
            v3 = verts_grid[i+1][j+1]
            v4 = verts_grid[i][j+1]
            bm.faces.new((v1, v2, v3, v4))

def test_run():
    clear_scene()
    bm = bmesh.new()
    create_alocasia_leaf(bm, Vector((0, 0, 0)))
    mesh = bpy.data.meshes.new("TestLeaf")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("TestLeafObj", mesh)
    bpy.context.scene.collection.objects.link(obj)
    print("Test leaf created successfully:", len(mesh.vertices), "verts,", len(mesh.polygons), "faces")

if __name__ == "__main__":
    test_run()
