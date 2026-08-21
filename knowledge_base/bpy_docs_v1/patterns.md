# Working Patterns — Tested Code Examples

Each pattern is a complete, working bpy script.

---

## Pattern 1: Create and Boolean-Subtract a Window

```python
import bpy
import math

def clear_scene():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)

def select_active(obj):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

def apply_scale(obj):
    select_active(obj)
    bpy.ops.object.transform_apply(scale=True)

def boolean_subtract(target, cutter, delete_cutter=True):
    select_active(target)
    mod = target.modifiers.new("Bool", 'BOOLEAN')
    mod.operation = 'DIFFERENCE'
    mod.solver = 'EXACT'
    mod.object = cutter
    bpy.ops.object.modifier_apply(modifier=mod.name)
    if delete_cutter:
        bpy.data.objects.remove(cutter, do_unlink=True)

# --- Build ---
clear_scene()

# Wall
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 1.5))
wall = bpy.context.active_object
wall.name = "Wall"
wall.scale = (6, 0.3, 3)
apply_scale(wall)

# Window cutout
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 1.8))
window = bpy.context.active_object
window.name = "Window_Cut"
window.scale = (1.2, 0.5, 1.0)
apply_scale(window)

# Cut window hole
boolean_subtract(wall, window)

print(f"Done: {wall.name} with window hole")
```

---

## Pattern 2: Array of Objects

```python
import bpy
import math

def create_fence_post(x, y, z):
    bpy.ops.mesh.primitive_cylinder_add(
        radius=0.05, depth=1.2,
        location=(x, y, z + 0.6)
    )
    post = bpy.context.active_object
    return post

# Clear
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)

# Create fence posts along X axis
posts = []
for i in range(10):
    post = create_fence_post(i * 0.5, 0, 0)
    post.name = f"Post_{i:02d}"
    posts.append(post)

# Create horizontal rail
bpy.ops.mesh.primitive_cube_add(size=1, location=(2.25, 0, 0.9))
rail = bpy.context.active_object
rail.name = "Rail"
rail.scale = (4.5, 0.03, 0.03)

bpy.ops.object.select_all(action='DESELECT')
rail.select_set(True)
bpy.context.view_layer.objects.active = rail
bpy.ops.object.transform_apply(scale=True)
```

---

## Pattern 3: Building with Roof (Prism)

```python
import bpy
import math

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)

# House body
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 1.5))
body = bpy.context.active_object
body.name = "House_Body"
body.scale = (4, 3, 3)
bpy.ops.object.transform_apply(scale=True)

# Roof (triangular prism from custom mesh)
mesh = bpy.data.meshes.new("Roof_Mesh")
obj = bpy.data.objects.new("Roof", mesh)
bpy.context.collection.objects.link(obj)

w, d, h = 4.4, 3.4, 1.5  # Slightly wider than house for overhang
hw, hd = w/2, d/2

verts = [
    (-hw, -hd, 3), (hw, -hd, 3),    # front bottom
    (hw, hd, 3),   (-hw, hd, 3),     # back bottom
    (0, -hd, 3+h), (0, hd, 3+h),    # ridge
]
faces = [
    (0, 1, 4),     # front triangle
    (2, 3, 5),     # back triangle
    (0, 3, 5, 4),  # left slope
    (1, 2, 5, 4),  # right slope
    (0, 1, 2, 3),  # bottom (optional, hidden)
]
mesh.from_pydata(verts, [], faces)
mesh.update()

# Shade smooth for the roof slopes
bpy.ops.object.select_all(action='DESELECT')
obj.select_set(True)
bpy.context.view_layer.objects.active = obj
bpy.ops.object.shade_flat()
```

---

## Pattern 4: Pipe Along a Path (Sweep)

```python
import bpy

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)

# Path curve
path_data = bpy.data.curves.new("PipePath", type='CURVE')
path_data.dimensions = '3D'
path_data.resolution_u = 24

spline = path_data.splines.new('NURBS')
points = [(0,0,0), (2,0,1), (4,1,2), (6,2,1), (8,2,0)]
spline.points.add(len(points)-1)
for i, (x,y,z) in enumerate(points):
    spline.points[i].co = (x, y, z, 1)
spline.use_endpoint_u = True
spline.order_u = 3

# Set bevel (pipe radius)
path_data.bevel_depth = 0.15
path_data.bevel_resolution = 6
path_data.fill_mode = 'FULL'

path_obj = bpy.data.objects.new("Pipe", path_data)
bpy.context.collection.objects.link(path_obj)

# Convert to mesh
bpy.ops.object.select_all(action='DESELECT')
path_obj.select_set(True)
bpy.context.view_layer.objects.active = path_obj
bpy.ops.object.convert(target='MESH')
bpy.ops.object.shade_smooth()
```

---

## Pattern 5: Scatter / Random Placement

```python
import bpy
import random
import math

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)

random.seed(42)

# Create a template object
bpy.ops.mesh.primitive_ico_sphere_add(radius=0.3, subdivisions=2)
template = bpy.context.active_object
template.name = "Rock_Template"

# Scatter copies
rocks = []
for i in range(20):
    mesh_copy = template.data.copy()
    rock = bpy.data.objects.new(f"Rock_{i:02d}", mesh_copy)
    bpy.context.collection.objects.link(rock)

    rock.location = (
        random.uniform(-10, 10),
        random.uniform(-10, 10),
        0,
    )
    rock.rotation_euler = (
        random.uniform(0, math.pi),
        random.uniform(0, math.pi),
        random.uniform(0, 2*math.pi),
    )
    s = random.uniform(0.5, 1.5)
    rock.scale = (s, s * random.uniform(0.8, 1.2), s * random.uniform(0.8, 1.2))
    rocks.append(rock)

# Remove template
bpy.data.objects.remove(template, do_unlink=True)
```

---

## Pattern 6: Helper Functions (reusable)

```python
import bpy
import math
import mathutils

def clear_scene():
    """Delete everything."""
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    for mesh in bpy.data.meshes:
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)

def select_active(obj):
    """Select object and make active."""
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

def ensure_object_mode():
    """Switch to object mode if not already."""
    if bpy.context.active_object and bpy.context.active_object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

def create_box(name, size, location=(0,0,0), rotation=(0,0,0)):
    """Create a box with specific dimensions."""
    ensure_object_mode()
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size if isinstance(size, tuple) else (size, size, size)
    obj.rotation_euler = tuple(math.radians(a) for a in rotation)
    select_active(obj)
    bpy.ops.object.transform_apply(scale=True, rotation=True)
    return obj

def boolean_op(target, tool, operation='DIFFERENCE', cleanup=True):
    """Perform boolean and clean up."""
    ensure_object_mode()
    select_active(target)
    mod = target.modifiers.new(f"Bool_{operation}", 'BOOLEAN')
    mod.operation = operation
    mod.solver = 'EXACT'
    mod.object = tool
    bpy.ops.object.modifier_apply(modifier=mod.name)
    if cleanup:
        bpy.data.objects.remove(tool, do_unlink=True)

    # Post-cleanup
    select_active(target)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.remove_doubles(threshold=0.0001)
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode='OBJECT')
    return target
```
