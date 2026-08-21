# Boolean Operations — bpy Reference

Booleans combine or cut meshes. They are the most important
operation for shape building and the most error-prone.

## Method: Modifier (Recommended)

```python
import bpy

target = bpy.data.objects["MainShape"]
cutter = bpy.data.objects["CutterShape"]

# 1. Select target and make it active
bpy.ops.object.select_all(action='DESELECT')
target.select_set(True)
bpy.context.view_layer.objects.active = target

# 2. Add boolean modifier
mod = target.modifiers.new(name="Boolean", type='BOOLEAN')
mod.operation = 'DIFFERENCE'  # 'UNION', 'DIFFERENCE', or 'INTERSECT'
mod.solver = 'EXACT'          # ALWAYS use EXACT, never FAST
mod.object = cutter

# 3. Apply the modifier
bpy.ops.object.modifier_apply(modifier=mod.name)

# 4. Delete the cutter (optional)
bpy.ops.object.select_all(action='DESELECT')
cutter.select_set(True)
bpy.ops.object.delete(use_global=False)
```

## Operations

| Operation    | What it does                          |
|-------------|---------------------------------------|
| `UNION`      | Merge two objects into one solid      |
| `DIFFERENCE` | Cut tool shape OUT of target          |
| `INTERSECT`  | Keep ONLY the overlapping volume      |

## Critical Rules

### 1. ALWAYS use EXACT solver
```python
mod.solver = 'EXACT'   # ✓ Correct, reliable
mod.solver = 'FAST'    # ✗ Corrupts mesh, creates holes
```

### 2. MUST be in OBJECT mode
```python
# If you were in edit mode, switch back first
if bpy.context.active_object and bpy.context.active_object.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')
```

### 3. Apply BEFORE adding another boolean
```python
# WRONG — stacking unapplied booleans corrupts geometry
mod1 = obj.modifiers.new("Bool1", 'BOOLEAN')
mod2 = obj.modifiers.new("Bool2", 'BOOLEAN')  # ← will fail

# RIGHT — apply each one before adding the next
mod1 = obj.modifiers.new("Bool1", 'BOOLEAN')
mod1.operation = 'DIFFERENCE'
mod1.solver = 'EXACT'
mod1.object = cutter1
bpy.ops.object.modifier_apply(modifier=mod1.name)

mod2 = obj.modifiers.new("Bool2", 'BOOLEAN')
mod2.operation = 'DIFFERENCE'
mod2.solver = 'EXACT'
mod2.object = cutter2
bpy.ops.object.modifier_apply(modifier=mod2.name)
```

### 4. Apply transforms BEFORE booleans
```python
# If either object has unapplied scale, boolean results will be wrong
for obj in [target, cutter]:
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(scale=True, rotation=True)
```

### 5. Clean up after booleans
```python
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.mesh.remove_doubles(threshold=0.0001)
bpy.ops.mesh.normals_make_consistent(inside=False)
bpy.ops.object.mode_set(mode='OBJECT')
```

## Utility Function

```python
def boolean_op(target, tool, operation='UNION', cleanup=True):
    """Apply a boolean operation. Handles all boilerplate."""
    import bpy

    # Ensure object mode
    if bpy.context.active_object and bpy.context.active_object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    # Select target
    bpy.ops.object.select_all(action='DESELECT')
    target.select_set(True)
    bpy.context.view_layer.objects.active = target

    # Add and configure modifier
    mod = target.modifiers.new(name=f"Bool_{operation}", type='BOOLEAN')
    mod.operation = operation  # 'UNION', 'DIFFERENCE', 'INTERSECT'
    mod.solver = 'EXACT'
    mod.object = tool

    # Apply
    bpy.ops.object.modifier_apply(modifier=mod.name)

    # Delete tool object
    if cleanup:
        bpy.ops.object.select_all(action='DESELECT')
        tool.select_set(True)
        bpy.ops.object.delete(use_global=False)

    # Select target again
    bpy.ops.object.select_all(action='DESELECT')
    target.select_set(True)
    bpy.context.view_layer.objects.active = target

    # Post-boolean cleanup
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.remove_doubles(threshold=0.0001)
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode='OBJECT')

    return target
```

## Debugging Boolean Failures

| Symptom | Cause | Fix |
|---|---|---|
| Missing faces | Non-manifold mesh | Check for open edges, duplicate verts |
| Inverted faces | Wrong normals | `bpy.ops.mesh.normals_make_consistent()` |
| No visible change | Objects don't overlap | Check positions, ensure actual intersection |
| Crash | FAST solver | Switch to EXACT |
| Modifier won't apply | Wrong context | Select object, ensure OBJECT mode |
