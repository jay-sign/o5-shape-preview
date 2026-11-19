import bpy
import bmesh
import math
import mathutils

bpy.ops.wm.read_factory_settings(use_empty=True)

# Test creating basic shapes and voxel remeshing
bpy.ops.mesh.primitive_cube_add(size=10, location=(0, 0, 0))
block = bpy.context.active_object
block.name = "Block"

bpy.ops.mesh.primitive_cylinder_add(radius=1.5, depth=8, location=(0, 0, 0))
cyl = bpy.context.active_object
cyl.name = "Cutter"

mod_bool = block.modifiers.new("Bool", 'BOOLEAN')
mod_bool.operation = 'DIFFERENCE'
mod_bool.object = cyl
mod_bool.solver = 'EXACT'

bpy.context.view_layer.objects.active = block
bpy.ops.object.modifier_apply(modifier="Bool")
bpy.data.objects.remove(cyl)

mod_remesh = block.modifiers.new("Remesh", 'REMESH')
mod_remesh.mode = 'VOXEL'
mod_remesh.voxel_size = 0.08
mod_remesh.adaptivity = 0
bpy.ops.object.modifier_apply(modifier="Remesh")

mod_smooth = block.modifiers.new("Smooth", 'SMOOTH')
mod_smooth.factor = 0.5
mod_smooth.iterations = 4
bpy.ops.object.modifier_apply(modifier="Smooth")

print(f"Result vertices: {len(block.data.vertices)}, polygons: {len(block.data.polygons)}")
