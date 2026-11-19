import bpy
import bmesh
import math
import mathutils

print("Starting test_setup...")

# Clean scene
bpy.ops.wm.read_homefile(use_empty=True)

# Test creating grass blade
blade_mesh = bpy.data.meshes.new("GrassBlade_01")
bm = bmesh.new()

# Create a 4-segment curved blade with V-fold
segments = 4
width = 0.0022  # 2.2mm
height = 0.14   # 140mm

# V-channel angle: central vertex pushed backward slightly
verts_left = []
verts_mid = []
verts_right = []

for i in range(segments + 1):
    t = i / segments
    # Curvature arc
    y_curl = 0.025 * (t ** 2)
    z_pos = height * t * (1.0 - 0.05 * t)
    w = width * (1.0 - 0.9 * (t ** 1.5))
    
    # Midrib is slightly indented along Y for V-channel fold
    v_l = bm.verts.new((-w * 0.5, y_curl + 0.0003, z_pos))
    v_m = bm.verts.new((0.0, y_curl - 0.0003, z_pos))
    v_r = bm.verts.new((w * 0.5, y_curl + 0.0003, z_pos))
    
    verts_left.append(v_l)
    verts_mid.append(v_m)
    verts_right.append(v_r)

# Connect quads
for i in range(segments):
    bm.faces.new([verts_left[i], verts_mid[i], verts_mid[i+1], verts_left[i+1]])
    bm.faces.new([verts_mid[i], verts_right[i], verts_right[i+1], verts_mid[i+1]])

bm.to_mesh(blade_mesh)
bm.free()

blade_obj = bpy.data.objects.new("GrassBlade_01", blade_mesh)
bpy.context.collection.objects.link(blade_obj)

print("Grass blade created successfully, verts:", len(blade_mesh.vertices), "faces:", len(blade_mesh.polygons))
