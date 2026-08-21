# Mesh Primitives — bpy Reference

## Box (Cube)

```python
bpy.ops.mesh.primitive_cube_add(
    size=1,              # Edge length (DIAMETER, not radius). size=1 → 1×1×1 cube
    location=(0, 0, 0),  # Center position
    rotation=(0, 0, 0),  # Rotation in radians
    scale=(1, 1, 1),     # Scale applied at creation
)
obj = bpy.context.active_object
```

**To create a box with specific dimensions (e.g., 10m × 5m × 3m):**
```python
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
obj = bpy.context.active_object
obj.name = "MyBox"
obj.scale = (10, 5, 3)  # width-X, depth-Y, height-Z
bpy.ops.object.transform_apply(scale=True)  # ALWAYS apply scale
```

> **GOTCHA:** `size=1` creates a cube with edge length 1 (from -0.5 to +0.5).
> After scaling, you MUST call `transform_apply(scale=True)` or booleans
> will produce incorrect results.

---

## Cylinder

```python
bpy.ops.mesh.primitive_cylinder_add(
    vertices=32,         # Number of sides (32 is smooth, 6 is hexagonal)
    radius=1.0,          # Cross-section radius
    depth=2.0,           # TOTAL height (not half-height)
    location=(0, 0, 0),
    rotation=(0, 0, 0),
    end_fill_type='NGON',  # 'NGON', 'TRIFAN', or 'NOTHING' (open ends)
)
```

> **GOTCHA:** `depth` is the TOTAL height. A cylinder with depth=3 extends
> from Z=-1.5 to Z=+1.5. If you want the base at Z=0, set
> `location=(0, 0, depth/2)`.

---

## UV Sphere

```python
bpy.ops.mesh.primitive_uv_sphere_add(
    segments=32,         # Longitude divisions
    ring_count=16,       # Latitude divisions
    radius=1.0,
    location=(0, 0, 0),
)
```

For an **ellipsoid** (non-uniform sphere):
```python
bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0, location=(0, 0, 0))
obj = bpy.context.active_object
obj.scale = (rx, ry, rz)
bpy.ops.object.transform_apply(scale=True)
```

---

## Ico Sphere

```python
bpy.ops.mesh.primitive_ico_sphere_add(
    subdivisions=2,      # 1-10, higher = smoother (2 is good default)
    radius=1.0,
    location=(0, 0, 0),
)
```

---

## Cone

```python
bpy.ops.mesh.primitive_cone_add(
    vertices=32,         # Number of sides
    radius1=1.0,         # BOTTOM radius
    radius2=0.0,         # TOP radius (0 = pointed, >0 = truncated cone)
    depth=2.0,           # Total height
    location=(0, 0, 0),
    end_fill_type='NGON',
)
```

> **GOTCHA:** `radius1` is the BOTTOM, `radius2` is the TOP.
> For a truncated cone (frustum), set `radius2 > 0`.

---

## Plane

```python
bpy.ops.mesh.primitive_plane_add(
    size=2.0,            # Edge length (size=2 → 2×2 plane from -1 to +1)
    location=(0, 0, 0),
)
```

To subdivide a plane for sculpting/deformation:
```python
bpy.ops.mesh.primitive_plane_add(size=100, location=(0, 0, 0))
obj = bpy.context.active_object
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.mesh.subdivide(number_cuts=10)  # 10 cuts = 11×11 grid
bpy.ops.object.mode_set(mode='OBJECT')
```

---

## Torus

```python
bpy.ops.mesh.primitive_torus_add(
    major_radius=1.0,    # Ring center to tube center
    minor_radius=0.25,   # Tube cross-section radius
    major_segments=48,   # Ring segments
    minor_segments=12,   # Tube cross-section segments
    location=(0, 0, 0),
)
```

---

## Circle (Edge Loop, no fill)

```python
bpy.ops.mesh.primitive_circle_add(
    vertices=32,
    radius=1.0,
    fill_type='NOTHING',  # 'NOTHING', 'NGON', 'TRIFAN'
    location=(0, 0, 0),
)
```

---

## Common Patterns

### Hemisphere (upper half of sphere)
```python
bpy.ops.mesh.primitive_uv_sphere_add(radius=5.0, location=(0, 0, 0))
obj = bpy.context.active_object

bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='DESELECT')

import bmesh
bm = bmesh.from_edit_mesh(obj.data)
bm.verts.ensure_lookup_table()
for v in bm.verts:
    if v.co.z < -0.001:
        v.select = True
bmesh.update_edit_mesh(obj.data)

bpy.ops.mesh.delete(type='VERT')
bpy.ops.object.mode_set(mode='OBJECT')
```

### Triangular Prism (roof shape)
No built-in primitive. Create from vertices:
```python
import bpy
mesh = bpy.data.meshes.new("Roof")
obj = bpy.data.objects.new("Roof", mesh)
bpy.context.collection.objects.link(obj)

w, d, h = 10, 8, 4  # width, depth, peak height
hw, hd = w/2, d/2

verts = [
    (-hw, -hd, 0), (hw, -hd, 0),
    (hw, hd, 0),   (-hw, hd, 0),
    (0, -hd, h),   (0, hd, h),
]
faces = [
    (0, 1, 2, 3),  # bottom
    (0, 1, 4),     # front triangle
    (2, 3, 5),     # back triangle
    (0, 3, 5, 4),  # left slope
    (1, 2, 5, 4),  # right slope
]
mesh.from_pydata(verts, [], faces)
mesh.update()
```
