import bpy
import bmesh
import math
from mathutils import Vector, Euler, Matrix

def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)

def build_hypogeum_blockout():
    clear_scene()
    
    # Create main solid rock bounding volume
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 2, 1.5))
    rock_mass = bpy.context.active_object
    rock_mass.name = "Rock_Mass"
    rock_mass.scale = (14.0, 16.0, 6.0)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    
    # Create cutters list
    cutters = []
    
    # 1. Main Transit Hall Cutter
    # An arched hall: cylinder + box or custom bmesh
    # Width ~ 8m, Length ~ 7m (Y: -4 to 1.5), Height ~ 3.2m
    bm = bmesh.new()
    # Create arched profile extruded along Y
    pts = []
    w = 4.2 # half width
    h_wall = 1.6
    h_vault = 3.2
    segments = 16
    
    # Bottom left to top arch to bottom right
    profile = []
    profile.append(Vector((-w, 0, -0.5)))
    profile.append(Vector((-w, 0, h_wall)))
    for i in range(segments + 1):
        angle = math.pi - (i / segments) * math.pi
        px = (w) * math.cos(angle)
        pz = h_wall + (h_vault - h_wall) * math.sin(angle)
        profile.append(Vector((px, 0, pz)))
    profile.append(Vector((w, 0, h_wall)))
    profile.append(Vector((w, 0, -0.5)))
    
    # Extrude along Y from -5.0 to 1.5
    y_start = -5.0
    y_end = 1.5
    
    mesh = bpy.data.meshes.new("Hall_Cutter")
    bm = bmesh.new()
    v_start = [bm.verts.new((p.x, y_start, p.z)) for p in profile]
    v_end = [bm.verts.new((p.x, y_end, p.z)) for p in profile]
    
    # Connect side faces
    n = len(profile)
    for i in range(n - 1):
        bm.faces.new((v_start[i], v_start[i+1], v_end[i+1], v_end[i]))
    # Bottom face
    bm.faces.new((v_start[-1], v_start[0], v_end[0], v_end[-1]))
    # Caps
    bm.faces.new(v_start)
    bm.faces.new(list(reversed(v_end)))
    
    bm.to_mesh(mesh)
    bm.free()
    
    hall_obj = bpy.data.objects.new("Hall_Cutter", mesh)
    bpy.context.collection.objects.link(hall_obj)
    cutters.append(hall_obj)
    
    # Apply booleans
    for cutter in cutters:
        mod = rock_mass.modifiers.new("Bool", 'BOOLEAN')
        mod.operation = 'DIFFERENCE'
        mod.object = cutter
        mod.solver = 'EXACT'
        bpy.context.view_layer.objects.active = rock_mass
        bpy.ops.object.modifier_apply(modifier="Bool")
        bpy.data.objects.remove(cutter)

    print("Hypogeum blockout built successfully.")

build_hypogeum_blockout()
