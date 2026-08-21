# Transforms & Modifiers — bpy Reference

## Transforms

### Set Position (Absolute)
```python
obj.location = (x, y, z)
# or
obj.location = mathutils.Vector((x, y, z))
```

### Translate (Relative)
```python
obj.location.x += dx
obj.location.y += dy
obj.location.z += dz
```

### Rotate
```python
import math
obj.rotation_euler = (
    math.radians(rx),  # X rotation in degrees → radians
    math.radians(ry),
    math.radians(rz),
)
```

> **GOTCHA:** `rotation_euler` expects RADIANS, not degrees.
> Always use `math.radians()` to convert.

### Scale
```python
obj.scale = (sx, sy, sz)
```

### Apply Transforms (Freeze)
```python
# Select and make active first
bpy.ops.object.select_all(action='DESELECT')
obj.select_set(True)
bpy.context.view_layer.objects.active = obj

bpy.ops.object.transform_apply(
    location=False,   # Usually don't apply location
    rotation=True,    # Apply rotation to avoid boolean issues
    scale=True,       # ALWAYS apply scale before booleans
)
```

> **CRITICAL:** You MUST apply scale before doing boolean operations.
> Unapplied scale causes booleans to produce wrong results.

---

## Modifiers

### Array Modifier
```python
mod = obj.modifiers.new(name="Array", type='ARRAY')
mod.count = 5                          # Number of copies (total = count)
mod.use_relative_offset = False
mod.use_constant_offset = True
mod.constant_offset_displace = (dx, dy, dz)  # Spacing between copies

# Apply
bpy.ops.object.select_all(action='DESELECT')
obj.select_set(True)
bpy.context.view_layer.objects.active = obj
bpy.ops.object.modifier_apply(modifier=mod.name)
```

### Mirror Modifier
```python
mod = obj.modifiers.new(name="Mirror", type='MIRROR')
mod.use_axis[0] = True   # Mirror across X
mod.use_axis[1] = False  # Y
mod.use_axis[2] = False  # Z
mod.use_bisect_axis[0] = True  # Cut object at mirror plane

bpy.ops.object.modifier_apply(modifier=mod.name)
```

### Bevel Modifier
```python
mod = obj.modifiers.new(name="Bevel", type='BEVEL')
mod.width = 0.05         # Bevel width
mod.segments = 3         # Smoothness (1 = sharp, 3+ = smooth)
mod.limit_method = 'ANGLE'
mod.angle_limit = math.radians(30)

bpy.ops.object.modifier_apply(modifier=mod.name)
```

### Subdivision Surface
```python
mod = obj.modifiers.new(name="Subsurf", type='SUBSURF')
mod.levels = 2            # Viewport subdivisions
mod.render_levels = 2     # Render subdivisions

bpy.ops.object.modifier_apply(modifier=mod.name)
```

### Solidify (add thickness to a surface)
```python
mod = obj.modifiers.new(name="Solidify", type='SOLIDIFY')
mod.thickness = 0.1       # Wall thickness
mod.offset = -1           # -1 = grow inward, 0 = centered, 1 = outward

bpy.ops.object.modifier_apply(modifier=mod.name)
```

### Displace (noise deformation)
```python
# Create texture for displacement
tex = bpy.data.textures.new("DispTex", type='CLOUDS')
tex.noise_scale = 2.0

mod = obj.modifiers.new(name="Displace", type='DISPLACE')
mod.texture = tex
mod.strength = 0.5
mod.texture_coords = 'LOCAL'

bpy.ops.object.modifier_apply(modifier=mod.name)
```

### Screw (Lathe/Revolve)
```python
mod = obj.modifiers.new(name="Screw", type='SCREW')
mod.axis = 'Z'           # Axis to revolve around
mod.steps = 32            # Number of steps
mod.render_steps = 32
mod.use_merge_vertices = True

bpy.ops.object.modifier_apply(modifier=mod.name)
```

---

## Modifier Application Rules

1. **Select the object and make it active BEFORE applying**
2. **Must be in OBJECT mode**
3. **Apply modifiers in order** — they stack, and earlier modifiers
   affect later ones
4. **Boolean modifiers: apply one at a time** (see boolean_operations.md)

```python
# Standard modifier application pattern
def apply_modifier(obj, mod_name):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    if obj.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.modifier_apply(modifier=mod_name)
```
