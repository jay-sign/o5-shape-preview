# Materials — bpy Reference

## Create and Assign a Material

```python
import bpy

def create_material(name, color=(0.8, 0.2, 0.2, 1.0)):
    """Create a simple Principled BSDF material.
    color: (R, G, B, A) with values 0-1
    """
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = color
    return mat

def assign_material(obj, material):
    """Assign a material to an object."""
    if obj.data.materials:
        obj.data.materials[0] = material  # Replace first slot
    else:
        obj.data.materials.append(material)  # Add new slot

# Usage
mat = create_material("Red_Brick", (0.6, 0.15, 0.1, 1.0))
assign_material(wall, mat)
```

---

## Common Material Properties

```python
mat = bpy.data.materials.new("Metal")
mat.use_nodes = True
bsdf = mat.node_tree.nodes["Principled BSDF"]

# Base Color (R, G, B, A)
bsdf.inputs["Base Color"].default_value = (0.8, 0.8, 0.8, 1.0)

# Metallic (0 = dielectric, 1 = full metal)
bsdf.inputs["Metallic"].default_value = 1.0

# Roughness (0 = mirror, 1 = fully diffuse)
bsdf.inputs["Roughness"].default_value = 0.3

# IOR (Index of Refraction, default 1.5 for glass)
bsdf.inputs["IOR"].default_value = 1.5

# Alpha / Transparency (0 = invisible, 1 = opaque)
bsdf.inputs["Alpha"].default_value = 0.5
mat.blend_method = 'BLEND'  # Required for transparency in EEVEE

# Emission (glowing)
bsdf.inputs["Emission Color"].default_value = (1, 0.5, 0, 1)
bsdf.inputs["Emission Strength"].default_value = 5.0
```

---

## Material Presets for Shape Building

```python
def mat_wood(name="Wood"):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.36, 0.2, 0.09, 1)
    bsdf.inputs["Roughness"].default_value = 0.7
    return mat

def mat_stone(name="Stone"):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.5, 0.48, 0.45, 1)
    bsdf.inputs["Roughness"].default_value = 0.85
    return mat

def mat_metal(name="Metal", color=(0.7, 0.7, 0.75, 1)):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Metallic"].default_value = 0.95
    bsdf.inputs["Roughness"].default_value = 0.25
    return mat

def mat_glass(name="Glass"):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.8, 0.9, 1.0, 1)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.05
    bsdf.inputs["IOR"].default_value = 1.52
    bsdf.inputs["Alpha"].default_value = 0.3
    mat.blend_method = 'BLEND'
    return mat

def mat_concrete(name="Concrete"):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.6, 0.58, 0.55, 1)
    bsdf.inputs["Roughness"].default_value = 0.9
    return mat
```

---

## Multiple Materials on One Object

```python
# Assign different materials to different faces
obj.data.materials.append(mat_wall)   # index 0
obj.data.materials.append(mat_roof)   # index 1

# In edit mode, select faces and assign material index
bpy.ops.object.mode_set(mode='EDIT')
import bmesh
bm = bmesh.from_edit_mesh(obj.data)
bm.faces.ensure_lookup_table()

for face in bm.faces:
    if face.normal.z > 0.5:
        face.material_index = 1  # Roof material
    else:
        face.material_index = 0  # Wall material

bmesh.update_edit_mesh(obj.data)
bpy.ops.object.mode_set(mode='OBJECT')
```
