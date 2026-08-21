# Scene Management — bpy Reference

## Selecting Objects

```python
import bpy

# Deselect all
bpy.ops.object.select_all(action='DESELECT')

# Select by reference
obj.select_set(True)

# Make active (required for most operations)
bpy.context.view_layer.objects.active = obj

# Full select-and-activate pattern
def select_active(obj):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
```

## Getting Objects

```python
# By name
obj = bpy.data.objects["MyBox"]

# Active object
obj = bpy.context.active_object

# All objects
for obj in bpy.data.objects:
    print(obj.name)

# All mesh objects
for obj in bpy.data.objects:
    if obj.type == 'MESH':
        print(obj.name)
```

---

## Naming

```python
obj.name = "Hull_Main"
obj.data.name = "Hull_Main_Mesh"  # Also rename the mesh data
```

> **GOTCHA:** Blender auto-renames to avoid duplicates.
> If "Box" already exists and you set `obj.name = "Box"`,
> it becomes "Box.001". Use unique names.

---

## Duplicate

```python
# Duplicate (linked data)
bpy.ops.object.duplicate(linked=False)  # False = independent copy
new_obj = bpy.context.active_object

# Duplicate with full control
import bpy

def duplicate_object(source, new_name, location=None, rotation=None, scale=None):
    mesh_copy = source.data.copy()
    new_obj = bpy.data.objects.new(new_name, mesh_copy)
    bpy.context.collection.objects.link(new_obj)

    new_obj.location = location or source.location.copy()
    new_obj.rotation_euler = rotation or source.rotation_euler.copy()
    new_obj.scale = scale or source.scale.copy()

    return new_obj
```

---

## Delete

```python
# Delete single object
bpy.data.objects.remove(obj, do_unlink=True)

# Delete selected objects
bpy.ops.object.select_all(action='DESELECT')
obj.select_set(True)
bpy.ops.object.delete(use_global=False)

# Delete ALL objects (clear scene)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
```

---

## Collections

```python
# Create a collection
coll = bpy.data.collections.new("Buildings")
bpy.context.scene.collection.children.link(coll)

# Move object to collection
coll.objects.link(obj)
# Remove from default collection if needed
bpy.context.scene.collection.objects.unlink(obj)

# Create sub-collection
sub = bpy.data.collections.new("Walls")
coll.children.link(sub)
```

---

## Parenting

```python
# Set parent
child_obj.parent = parent_obj

# Set parent with transform preservation
child_obj.parent = parent_obj
child_obj.matrix_parent_inverse = parent_obj.matrix_world.inverted()

# Clear parent
child_obj.parent = None
```

---

## Join Objects

```python
# Join selected objects into the active object
bpy.ops.object.select_all(action='DESELECT')
for obj in objects_to_join:
    obj.select_set(True)

# The active object is the one that absorbs others
bpy.context.view_layer.objects.active = objects_to_join[0]
bpy.ops.object.join()

# Result: only the active object remains, containing all geometry
```

---

## Scene Cleanup

```python
def clear_scene():
    """Remove ALL objects, meshes, materials, etc."""
    # Delete all objects
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)

    # Clean up orphan data
    for mesh in bpy.data.meshes:
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)
    for mat in bpy.data.materials:
        if mat.users == 0:
            bpy.data.materials.remove(mat)
    for img in bpy.data.images:
        if img.users == 0:
            bpy.data.images.remove(img)
```

---

## Context Override (when operators need specific context)

Some operators fail because the wrong area/region is active:

```python
# For viewport operators (e.g. view_selected)
for area in bpy.context.screen.areas:
    if area.type == 'VIEW_3D':
        for region in area.regions:
            if region.type == 'WINDOW':
                with bpy.context.temp_override(area=area, region=region):
                    bpy.ops.view3d.view_selected()
                break
        break
```

> **GOTCHA in Blender 5.0:** `context.temp_override()` replaces the
> old `override = context.copy()` pattern. Always use temp_override.

---

## Origin Point

```python
# Set origin to geometry center
bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY', center='MEDIAN')

# Set origin to 3D cursor position
bpy.context.scene.cursor.location = (0, 0, 0)
bpy.ops.object.origin_set(type='ORIGIN_CURSOR')

# Set origin to bottom of object
# (Move cursor to bottom, then set origin to cursor)
bbox = [obj.matrix_world @ mathutils.Vector(corner) for corner in obj.bound_box]
min_z = min(v.z for v in bbox)
bpy.context.scene.cursor.location = (obj.location.x, obj.location.y, min_z)
bpy.ops.object.origin_set(type='ORIGIN_CURSOR')
```
