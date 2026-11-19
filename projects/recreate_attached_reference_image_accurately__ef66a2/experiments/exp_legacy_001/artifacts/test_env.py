import bpy
import bmesh
import math
import os
from mathutils import Vector, Matrix, Euler

def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)

print("Testing script environment setup...")
clear_scene()
print("Scene cleared.")
