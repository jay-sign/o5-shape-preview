# bpy Gotchas — Common Pitfalls

## 1. Unapplied Scale Breaks Booleans

**Symptom:** Boolean operations produce distorted or incorrect results.

**Cause:** The object has non-uniform scale (e.g., `(2, 1, 3)`) that
hasn't been applied. Booleans operate in object space, so unapplied
scale warps the calculation.

**Fix:** ALWAYS apply scale before any boolean operation:
```python
bpy.ops.object.select_all(action='DESELECT')
obj.select_set(True)
bpy.context.view_layer.objects.active = obj
bpy.ops.object.transform_apply(scale=True)
```

---

## 2. Wrong Active Object

**Symptom:** Modifier applies to wrong object, or operation silently
does nothing.

**Cause:** Many `bpy.ops` functions operate on `context.active_object`,
not on whatever object you think you're working with.

**Fix:** Always select AND make active before operations:
```python
bpy.ops.object.select_all(action='DESELECT')
obj.select_set(True)
bpy.context.view_layer.objects.active = obj
```

---

## 3. Edit/Object Mode Mismatch

**Symptom:** `RuntimeError: Operator bpy.ops.object.modifier_apply.poll() failed`

**Cause:** You're in Edit mode but the operator requires Object mode
(or vice versa).

**Fix:** Always check and set mode:
```python
if bpy.context.active_object and bpy.context.active_object.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')
```

**Pattern:** After ANY edit mode work, always return to object mode:
```python
bpy.ops.object.mode_set(mode='EDIT')
# ... edit operations ...
bpy.ops.object.mode_set(mode='OBJECT')  # ALWAYS return
```

---

## 4. Name Collision / Auto-Renaming

**Symptom:** You create "Box" but it becomes "Box.001".

**Cause:** An object named "Box" already exists.

**Fix:** Use unique names. If you need to find the object you just
created, use `bpy.context.active_object` immediately after creation,
don't rely on the name:
```python
bpy.ops.mesh.primitive_cube_add()
obj = bpy.context.active_object  # ← grab it NOW
obj.name = "Hull_Section_1"       # ← unique name
```

---

## 5. Orphan Data Blocks

**Symptom:** Memory grows endlessly. Old meshes linger.

**Cause:** When you delete an object, its mesh data (`bpy.data.meshes`)
is NOT automatically removed.

**Fix:** Clean up after deleting objects:
```python
# Remove orphan meshes
for mesh in bpy.data.meshes:
    if mesh.users == 0:
        bpy.data.meshes.remove(mesh)
```

---

## 6. depth vs radius vs size

Different primitives use different conventions:

| Primitive  | Parameter | Meaning |
|-----------|-----------|---------|
| Cube       | `size=1`   | Edge length (cube is 1×1×1) |
| Cylinder   | `depth=2`  | TOTAL height (not half) |
| Sphere     | `radius=1` | Standard radius |
| Cone       | `depth=2`  | TOTAL height (not half) |
| Plane      | `size=2`   | Edge length (2×2 plane) |

> All positions are CENTER positions. A cylinder with depth=4 at
> location Z=0 extends from Z=-2 to Z=2.

---

## 7. Rotation is Radians

**Symptom:** Object barely rotates (you passed 90 thinking it's degrees).

**Fix:**
```python
import math
obj.rotation_euler = (math.radians(90), 0, 0)  # ✓ 90 degrees
obj.rotation_euler = (90, 0, 0)                  # ✗ 90 radians (~5156°)
```

---

## 8. Context Must Exist

**Symptom:** `AttributeError: 'Context' object has no attribute 'view_layer'`

**Cause:** Running in background mode without proper context, or
running from a timer callback.

**Fix for background mode:**
```python
bpy.context.view_layer.update()  # Ensure view layer is ready
```

**Fix for context-less operations:** Use `temp_override`:
```python
with bpy.context.temp_override(active_object=obj, selected_objects=[obj]):
    bpy.ops.object.transform_apply(scale=True)
```

---

## 9. Boolean Tool Object Must Overlap

**Symptom:** Boolean operation has no visible effect.

**Cause:** The tool object doesn't actually intersect the target.

**Fix:** Verify positions. Print bounding boxes to confirm overlap:
```python
def print_bounds(obj):
    bbox = [obj.matrix_world @ mathutils.Vector(c) for c in obj.bound_box]
    min_x = min(v.x for v in bbox)
    max_x = max(v.x for v in bbox)
    print(f"{obj.name}: X=[{min_x:.2f}, {max_x:.2f}] ...")
```

---

## 10. Stacking Booleans Without Applying

**Symptom:** Mesh becomes corrupt, faces disappear randomly.

**Cause:** Adding multiple boolean modifiers without applying between them.

**Fix:** Apply each boolean before adding the next:
```python
# WRONG
mod1 = obj.modifiers.new("B1", 'BOOLEAN')
mod2 = obj.modifiers.new("B2", 'BOOLEAN')  # ← corrupts

# RIGHT
mod1 = obj.modifiers.new("B1", 'BOOLEAN')
mod1.object = tool1
mod1.solver = 'EXACT'
bpy.ops.object.modifier_apply(modifier=mod1.name)

mod2 = obj.modifiers.new("B2", 'BOOLEAN')
mod2.object = tool2
mod2.solver = 'EXACT'
bpy.ops.object.modifier_apply(modifier=mod2.name)
```

---

## 11. bmesh.update_edit_mesh() Required

**Symptom:** bmesh changes don't show up.

**Cause:** You modified vertices/faces via bmesh but didn't call
`update_edit_mesh()`.

**Fix:**
```python
import bmesh
bm = bmesh.from_edit_mesh(obj.data)
# ... modifications ...
bmesh.update_edit_mesh(obj.data)  # ← REQUIRED
```

---

## 12. Blender 5.0 Breaking Changes

- `context.temp_override()` is the standard (replaces old `context.copy()`)
- `auto_smooth_angle` is now per-mesh, not per-object
- Some deprecated operators removed — check API docs if operator not found
