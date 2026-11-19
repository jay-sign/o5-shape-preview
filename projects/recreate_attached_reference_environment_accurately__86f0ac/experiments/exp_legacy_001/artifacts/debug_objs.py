import bpy
import bmesh
import math
import os
from mathutils import Vector, Euler

def test_geometry_and_placement():
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))
    
    millstone = bpy.data.objects.get("GEO_Tirhaz_Millstone")
    cave = bpy.data.objects.get("GEO_Subterranean_Shell")
    
    if millstone and cave:
        # Check world bounds
        mw = millstone.matrix_world
        verts_world = [mw @ v.co for v in millstone.data.vertices]
        min_z = min(v.z for v in verts_world)
        max_z = max(v.z for v in verts_world)
        min_x = min(v.x for v in verts_world)
        max_x = max(v.x for v in verts_world)
        min_y = min(v.y for v in verts_world)
        max_y = max(v.y for v in verts_world)
        
        print(f"Millstone Bounds: X=({min_x:.3f}, {max_x:.3f}), Y=({min_y:.3f}, {max_y:.3f}), Z=({min_z:.3f}, {max_z:.3f})")
        
        # Check floor height under millstone
        cw = cave.matrix_world
        cave_floor_verts = [cw @ v.co for v in cave.data.vertices if abs(v.co.x - millstone.location.x) < 0.8 and abs(v.co.y - millstone.location.y) < 0.8 and v.co.z < 0.5]
        if cave_floor_verts:
            avg_floor_z = sum(v.z for v in cave_floor_verts) / len(cave_floor_verts)
            min_floor_z = min(v.z for v in cave_floor_verts)
            print(f"Cave floor under millstone: min_z={min_floor_z:.3f}, avg_z={avg_floor_z:.3f}")
            print(f"Gap: min_z_millstone - min_floor_z = {min_z - min_floor_z:.3f}")

test_geometry_and_placement()
