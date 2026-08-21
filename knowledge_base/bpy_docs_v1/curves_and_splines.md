# Curves & Splines — bpy Reference

## Creating Curves

### NURBS/Poly Curve from Points
```python
import bpy

def create_curve(name, points, curve_type='POLY'):
    """
    Create a curve from a list of points.
    curve_type: 'POLY', 'NURBS', or 'BEZIER'
    points: list of (x, y, z)
    """
    curve_data = bpy.data.curves.new(name, type='CURVE')
    curve_data.dimensions = '3D'
    curve_data.resolution_u = 12  # Smoothness

    spline = curve_data.splines.new(curve_type)

    if curve_type == 'BEZIER':
        spline.bezier_points.add(len(points) - 1)
        for i, (x, y, z) in enumerate(points):
            bp = spline.bezier_points[i]
            bp.co = (x, y, z)
            bp.handle_left_type = 'AUTO'
            bp.handle_right_type = 'AUTO'
    else:
        spline.points.add(len(points) - 1)
        for i, (x, y, z) in enumerate(points):
            spline.points[i].co = (x, y, z, 1)  # w=1 for NURBS

    obj = bpy.data.objects.new(name, curve_data)
    bpy.context.collection.objects.link(obj)
    return obj
```

> **GOTCHA:** NURBS/POLY points use 4D coordinates (x, y, z, w).
> The weight `w` should almost always be `1`.

---

## Curve to Mesh

```python
# Convert curve to mesh for further editing
bpy.ops.object.select_all(action='DESELECT')
curve_obj.select_set(True)
bpy.context.view_layer.objects.active = curve_obj
bpy.ops.object.convert(target='MESH')
```

---

## Sweep / Loft (Bevel Object)

This is how you create pipes, railings, moldings, etc.

```python
import bpy

# 1. Create the PATH (the curve the profile follows)
path_data = bpy.data.curves.new("Path", type='CURVE')
path_data.dimensions = '3D'
path_data.resolution_u = 24

spline = path_data.splines.new('NURBS')
path_points = [(0, 0, 0), (5, 0, 0), (5, 5, 0), (5, 5, 5)]
spline.points.add(len(path_points) - 1)
for i, (x, y, z) in enumerate(path_points):
    spline.points[i].co = (x, y, z, 1)

path_obj = bpy.data.objects.new("Path", path_data)
bpy.context.collection.objects.link(path_obj)

# 2. Create the PROFILE (cross-section shape)
profile_data = bpy.data.curves.new("Profile", type='CURVE')
profile_data.dimensions = '2D'

spline = profile_data.splines.new('POLY')
# Square profile
profile_points = [(-0.5, -0.5, 0), (0.5, -0.5, 0),
                  (0.5, 0.5, 0), (-0.5, 0.5, 0)]
spline.points.add(len(profile_points) - 1)
for i, (x, y, z) in enumerate(profile_points):
    spline.points[i].co = (x, y, z, 1)
spline.use_cyclic_u = True  # Close the profile

profile_obj = bpy.data.objects.new("Profile", profile_data)
bpy.context.collection.objects.link(profile_obj)

# 3. Assign profile as bevel object of path
path_data.bevel_object = profile_obj

# 4. Optionally convert to mesh
bpy.ops.object.select_all(action='DESELECT')
path_obj.select_set(True)
bpy.context.view_layer.objects.active = path_obj
bpy.ops.object.convert(target='MESH')

# Clean up profile (no longer needed)
bpy.data.objects.remove(profile_obj)
```

### Quick Round Pipe (without separate profile)
```python
curve_data = bpy.data.curves.new("Pipe", type='CURVE')
curve_data.dimensions = '3D'
curve_data.bevel_depth = 0.1   # Radius of the circular profile
curve_data.bevel_resolution = 8 # Smoothness of circular profile
curve_data.fill_mode = 'FULL'

spline = curve_data.splines.new('POLY')
points = [(0, 0, 0), (5, 0, 2), (10, 0, 0)]
spline.points.add(len(points) - 1)
for i, (x, y, z) in enumerate(points):
    spline.points[i].co = (x, y, z, 1)

obj = bpy.data.objects.new("Pipe", curve_data)
bpy.context.collection.objects.link(obj)
```

---

## Profile Shapes for Sweep

### Circular profile
```python
import math
n = 16
radius = 0.3
profile_points = []
for i in range(n):
    angle = 2 * math.pi * i / n
    profile_points.append((math.cos(angle) * radius, math.sin(angle) * radius, 0))
```

### L-shaped profile
```python
profile_points = [(0, 0, 0), (1, 0, 0), (1, 0.2, 0),
                  (0.2, 0.2, 0), (0.2, 1, 0), (0, 1, 0)]
```

### I-beam profile
```python
w, h, t = 1, 2, 0.15  # width, height, thickness
hw, hh = w/2, h/2
profile_points = [
    (-hw, -hh, 0), (hw, -hh, 0), (hw, -hh+t, 0),
    (t/2, -hh+t, 0), (t/2, hh-t, 0), (hw, hh-t, 0),
    (hw, hh, 0), (-hw, hh, 0), (-hw, hh-t, 0),
    (-t/2, hh-t, 0), (-t/2, -hh+t, 0), (-hw, -hh+t, 0),
]
```

---

## Taper

Apply a taper curve to make a shape get thinner/wider along its length:

```python
# Create taper curve (controls width along path)
taper_data = bpy.data.curves.new("Taper", type='CURVE')
taper_data.dimensions = '2D'
spline = taper_data.splines.new('POLY')
# Start at full width, end at half width
taper_points = [(0, 1, 0), (1, 0.5, 0)]
spline.points.add(len(taper_points) - 1)
for i, (x, y, z) in enumerate(taper_points):
    spline.points[i].co = (x, y, z, 1)

taper_obj = bpy.data.objects.new("Taper", taper_data)
bpy.context.collection.objects.link(taper_obj)

# Assign taper to the path curve
path_curve_data.taper_object = taper_obj
```
