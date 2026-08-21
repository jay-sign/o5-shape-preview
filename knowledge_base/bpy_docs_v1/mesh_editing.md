# Mesh Editing — bpy Reference

## Edit Mode Protocol

ALL mesh editing requires entering Edit Mode:
```python
# Enter edit mode
bpy.ops.object.select_all(action='DESELECT')
obj.select_set(True)
bpy.context.view_layer.objects.active = obj
bpy.ops.object.mode_set(mode='EDIT')

# ... do mesh operations ...

# Return to object mode
bpy.ops.object.mode_set(mode='OBJECT')
```

> **GOTCHA:** Forgetting to return to OBJECT mode will cause subsequent
> operations on other objects to fail silently or crash.

---

## Selection

```python
bpy.ops.mesh.select_all(action='SELECT')      # Select everything
bpy.ops.mesh.select_all(action='DESELECT')     # Deselect everything
bpy.ops.mesh.select_all(action='INVERT')       # Flip selection
```

### Select specific elements by position (bmesh)
```python
import bmesh

bpy.ops.object.mode_set(mode='EDIT')
bm = bmesh.from_edit_mesh(obj.data)
bm.verts.ensure_lookup_table()

# Deselect all
for v in bm.verts:
    v.select = False

# Select vertices above z=2
for v in bm.verts:
    if v.co.z > 2.0:
        v.select = True

bmesh.update_edit_mesh(obj.data)
```

### Select faces by normal direction
```python
import bmesh
from mathutils import Vector

bpy.ops.object.mode_set(mode='EDIT')
bm = bmesh.from_edit_mesh(obj.data)
bm.faces.ensure_lookup_table()

# Select top faces (facing up)
up = Vector((0, 0, 1))
for f in bm.faces:
    f.select = False
    if f.normal.dot(up) > 0.9:
        f.select = True

bmesh.update_edit_mesh(obj.data)
```

---

## Extrude

### Extrude faces (outward)
```python
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')

# Extrude all faces along Z
bpy.ops.mesh.extrude_region_move(
    TRANSFORM_OT_translate={"value": (0, 0, 2)}
)

bpy.ops.object.mode_set(mode='OBJECT')
```

### Extrude selected top face only (bmesh)
```python
import bmesh
from mathutils import Vector

bpy.ops.object.mode_set(mode='EDIT')
bm = bmesh.from_edit_mesh(obj.data)
bm.faces.ensure_lookup_table()

# Select only top faces
up = Vector((0, 0, 1))
for f in bm.faces:
    f.select = f.normal.dot(up) > 0.9

bmesh.update_edit_mesh(obj.data)

# Extrude selected
bpy.ops.mesh.extrude_region_move(
    TRANSFORM_OT_translate={"value": (0, 0, 1.5)}
)

bpy.ops.object.mode_set(mode='OBJECT')
```

---

## Inset

```python
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')

bpy.ops.mesh.inset(
    thickness=0.2,    # Inset distance
    depth=0,          # Push in/out (0 = flat inset)
)

bpy.ops.object.mode_set(mode='OBJECT')
```

---

## Bevel (Edge Level via bmesh)

```python
import bmesh

bpy.ops.object.mode_set(mode='EDIT')
bm = bmesh.from_edit_mesh(obj.data)

# Select edges to bevel (e.g., top edges)
for e in bm.edges:
    e.select = any(v.co.z > 0.9 for v in e.verts)

bmesh.update_edit_mesh(obj.data)

bpy.ops.mesh.bevel(
    offset=0.1,
    offset_pct=0,
    segments=3,
    affect='EDGES',
)

bpy.ops.object.mode_set(mode='OBJECT')
```

---

## Subdivide

```python
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')

bpy.ops.mesh.subdivide(
    number_cuts=2,      # Number of cuts
    smoothness=0,       # 0-1 smoothing factor
)

bpy.ops.object.mode_set(mode='OBJECT')
```

---

## Loop Cut

```python
bpy.ops.object.mode_set(mode='EDIT')

bpy.ops.mesh.loopcut_slide(
    MESH_OT_loopcut={
        "number_cuts": 3,
        "smoothness": 0,
        "falloff": 'INVERSE_SQUARE',
        "object_index": 0,
        "edge_index": 0,      # Edge index to determine loop direction
    }
)

bpy.ops.object.mode_set(mode='OBJECT')
```

> **GOTCHA:** `edge_index` determines which loop direction. This is
> fragile — the edge index depends on mesh topology. For reliable
> loop cuts, use the Modifier approach or bmesh.

---

## Normals

### Recalculate normals (outside)
```python
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.mesh.normals_make_consistent(inside=False)
bpy.ops.object.mode_set(mode='OBJECT')
```

### Flip normals
```python
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.mesh.flip_normals()
bpy.ops.object.mode_set(mode='OBJECT')
```

### Smooth shading
```python
bpy.ops.object.shade_smooth()
```

### Flat shading
```python
bpy.ops.object.shade_flat()
```

### Auto smooth (angle-based)
```python
obj.data.use_auto_smooth = True
obj.data.auto_smooth_angle = math.radians(30)
```

---

## Remove Doubles (Merge by Distance)

```python
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.mesh.remove_doubles(threshold=0.0001)
bpy.ops.object.mode_set(mode='OBJECT')
```

---

## Delete

```python
bpy.ops.object.mode_set(mode='EDIT')
# Select what to delete first
bpy.ops.mesh.delete(type='VERT')      # Delete selected vertices
bpy.ops.mesh.delete(type='EDGE')      # Delete selected edges
bpy.ops.mesh.delete(type='FACE')      # Delete selected faces
bpy.ops.mesh.delete(type='ONLY_FACE') # Delete faces but keep edges/verts
bpy.ops.object.mode_set(mode='OBJECT')
```

---

## Create Mesh from Vertices (bmesh)

For complex/custom shapes that can't be made from primitives:

```python
import bpy
import bmesh

mesh = bpy.data.meshes.new("CustomShape")
obj = bpy.data.objects.new("CustomShape", mesh)
bpy.context.collection.objects.link(obj)

bm = bmesh.new()

# Add vertices
v0 = bm.verts.new((0, 0, 0))
v1 = bm.verts.new((1, 0, 0))
v2 = bm.verts.new((1, 1, 0))
v3 = bm.verts.new((0, 1, 0))
v4 = bm.verts.new((0.5, 0.5, 1))

# Add faces
bm.faces.new((v0, v1, v2, v3))  # Base quad
bm.faces.new((v0, v1, v4))       # Triangle
bm.faces.new((v1, v2, v4))
bm.faces.new((v2, v3, v4))
bm.faces.new((v3, v0, v4))

bm.to_mesh(mesh)
bm.free()
mesh.update()
```
