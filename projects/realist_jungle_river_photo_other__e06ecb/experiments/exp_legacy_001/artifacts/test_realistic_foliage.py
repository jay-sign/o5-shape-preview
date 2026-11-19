import bpy
import bmesh
import math
from mathutils import Vector, Matrix, Euler
import random
import materials_lib

def create_foliage_cloud(bm, center_pos, size=(3.0, 3.0, 1.5), leaf_count=60, leaf_scale=0.5):
    """Generate realistic organic clusters of planar leaf cards with realistic normals."""
    for _ in range(leaf_count):
        # Position within ellipsoid
        theta = random.uniform(0, 2.0 * math.pi)
        phi = random.uniform(-0.5 * math.pi, 0.5 * math.pi)
        r = (random.random() ** 0.5)
        
        px = center_pos.x + math.cos(theta) * math.cos(phi) * size[0] * r
        py = center_pos.y + math.sin(theta) * math.cos(phi) * size[1] * r
        pz = center_pos.z + math.sin(phi) * size[2] * r
        pos = Vector((px, py, pz))
        
        # Outward pointing direction + random pitch/yaw
        outward = (pos - center_pos).normalized()
        yaw = math.atan2(outward.y, outward.x) + random.uniform(-0.5, 0.5)
        pitch = random.uniform(-0.4, 0.6)
        roll = random.uniform(-0.8, 0.8)
        
        rot = Euler((pitch, roll, yaw), 'XYZ').to_matrix()
        
        # Leaf dimensions
        ll = leaf_scale * random.uniform(0.7, 1.3)
        lw = ll * 0.45
        
        # Curved leaf quad (2 quads: base to mid, mid to tip)
        p0 = pos
        p1 = pos + rot @ Vector((ll * 0.5, 0, 0.05 * ll))
        p2 = pos + rot @ Vector((ll, 0, -0.08 * ll))
        
        side_0 = rot @ Vector((0, lw * 0.2, 0))
        side_1 = rot @ Vector((0, lw * 0.5, 0))
        side_2 = rot @ Vector((0, lw * 0.05, 0))
        
        v0a = bm.verts.new(p0 - side_0)
        v0b = bm.verts.new(p0 + side_0)
        v1a = bm.verts.new(p1 - side_1)
        v1b = bm.verts.new(p1 + side_1)
        v2 = bm.verts.new(p2)
        
        bm.faces.new((v0a, v0b, v1b, v1a))
        bm.faces.new((v1a, v1b, v2))

def test_foliage():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bm = bmesh.new()
    create_foliage_cloud(bm, Vector((0, 0, 2)), size=(2.0, 2.0, 1.0), leaf_count=80)
    mesh = bpy.data.meshes.new("TestFoliage")
    bm.to_mesh(mesh)
    bm.free()
    
    obj = bpy.data.objects.new("TestFoliageObj", mesh)
    bpy.context.scene.collection.objects.link(obj)
    mat = materials_lib.create_broadleaf_shader()
    obj.data.materials.append(mat)
    print("Test foliage cloud created:", len(mesh.vertices), "verts,", len(mesh.polygons), "faces")

if __name__ == "__main__":
    test_foliage()
