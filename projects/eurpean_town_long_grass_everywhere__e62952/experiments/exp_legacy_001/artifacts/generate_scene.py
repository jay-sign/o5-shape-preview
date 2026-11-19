"""
Procedural European Anime Town Generator for Blender 5.0
Generates a complete, highly detailed 3D European town with lush long grass,
timber frame houses, terracotta/slate roofs, clock tower, river arch bridge,
water mill, market props, street lamps, and vibrant anime toon shading.
"""

import bpy
import bmesh
import math
import random
from mathutils import Vector, Euler, Matrix, Quaternion

# ==============================================================================
# SECTION 1: UTILITY FUNCTIONS & BMESH HELPERS
# ==============================================================================

def clear_scene():
    """Purge all existing objects, meshes, materials, and textures."""
    if bpy.context.active_object and bpy.context.active_object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)

    for mesh in bpy.data.meshes:
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)
    for mat in bpy.data.materials:
        if mat.users == 0:
            bpy.data.materials.remove(mat)
    for img in bpy.data.images:
        if img.users == 0:
            bpy.data.images.remove(img)

def get_or_create_collection(name, parent_collection=None):
    """Retrieve existing collection or create a new one."""
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    coll = bpy.data.collections.new(name)
    if parent_collection is None:
        parent_collection = bpy.context.scene.collection
    parent_collection.children.link(coll)
    return coll

def select_active(obj):
    """Make object selected and active."""
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

def apply_transforms(obj, location=False, rotation=True, scale=True):
    """Apply transformation matrices to freeze geometry transforms."""
    select_active(obj)
    bpy.ops.object.transform_apply(location=location, rotation=rotation, scale=scale)

def create_object_from_bmesh(bm, name, collection, shade_smooth=False):
    """Convert a BMesh into a Blender Object and link to collection."""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    
    if shade_smooth:
        select_active(obj)
        bpy.ops.object.shade_smooth()
        
    return obj

def bmesh_add_box(bm, center, size, rot_z=0.0):
    """Add a box quad mesh to an existing BMesh instance."""
    hx, hy, hz = size[0] / 2.0, size[1] / 2.0, size[2] / 2.0
    rot = Matrix.Rotation(rot_z, 4, 'Z')
    
    local_verts = [
        Vector((-hx, -hy, -hz)), Vector((hx, -hy, -hz)),
        Vector((hx, hy, -hz)), Vector((-hx, hy, -hz)),
        Vector((-hx, -hy, hz)), Vector((hx, -hy, hz)),
        Vector((hx, hy, hz)), Vector((-hx, hy, hz))
    ]
    
    bm_verts = []
    for v in local_verts:
        world_v = center + rot @ v
        bm_verts.append(bm.verts.new(world_v))
        
    # Create 6 faces
    faces = [
        (bm_verts[0], bm_verts[3], bm_verts[2], bm_verts[1]), # Bottom (-Z)
        (bm_verts[4], bm_verts[5], bm_verts[6], bm_verts[7]), # Top (+Z)
        (bm_verts[0], bm_verts[1], bm_verts[5], bm_verts[4]), # Front (-Y)
        (bm_verts[2], bm_verts[3], bm_verts[7], bm_verts[6]), # Back (+Y)
        (bm_verts[0], bm_verts[4], bm_verts[7], bm_verts[3]), # Left (-X)
        (bm_verts[1], bm_verts[2], bm_verts[6], bm_verts[5])  # Right (+X)
    ]
    
    created_faces = []
    for f_verts in faces:
        try:
            created_faces.append(bm.faces.new(f_verts))
        except ValueError:
            pass # Face already exists
            
    return bm_verts, created_faces

def bmesh_add_cylinder(bm, center, radius, height, segments=12, rot_euler=(0,0,0)):
    """Add a cylinder mesh to BMesh."""
    rot = Euler(rot_euler, 'XYZ').to_matrix().to_4x4()
    bot_verts = []
    top_verts = []
    hz = height / 2.0
    
    for i in range(segments):
        angle = (2.0 * math.pi * i) / segments
        x = math.cos(angle) * radius
        y = math.sin(angle) * radius
        
        v_bot = center + rot @ Vector((x, y, -hz))
        v_top = center + rot @ Vector((x, y, hz))
        bot_verts.append(bm.verts.new(v_bot))
        top_verts.append(bm.verts.new(v_top))
        
    side_faces = []
    for i in range(segments):
        i_next = (i + 1) % segments
        f_verts = [bot_verts[i], bot_verts[i_next], top_verts[i_next], top_verts[i]]
        side_faces.append(bm.faces.new(f_verts))
        
    # Cap faces
    bm.faces.new(reversed(bot_verts))
    bm.faces.new(top_verts)
    
    return bot_verts + top_verts

def bmesh_cleanup(bm, merge_dist=0.0005):
    """Clean up double vertices and recalculate face normals."""
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=merge_dist)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

# ==============================================================================
# SECTION 2: ANIME MATERIAL FACTORY (STYLIZED SHADERS)
# ==============================================================================

class AnimeMaterialFactory:
    """Creates vibrant anime toon materials with soft gradients and stylized shading."""
    
    @staticmethod
    def create_toon_grass_material():
        mat = bpy.data.materials.new("Anime_Grass_Mat")
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        
        # Output & Principled BSDF
        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.inputs['Roughness'].default_value = 0.8
        
        # Color Gradient based on Z position
        geo = nodes.new('ShaderNodeNewGeometry')
        sep_xyz = nodes.new('ShaderNodeSeparateXYZ')
        map_range = nodes.new('ShaderNodeMapRange')
        map_range.inputs['From Min'].default_value = 0.0
        map_range.inputs['From Max'].default_value = 1.8
        
        color_ramp = nodes.new('ShaderNodeValToRGB')
        color_ramp.color_ramp.elements[0].position = 0.0
        color_ramp.color_ramp.elements[0].color = (0.08, 0.28, 0.12, 1.0) # Deep Emerald Base
        
        elem1 = color_ramp.color_ramp.elements.new(0.4)
        elem1.color = (0.22, 0.62, 0.18, 1.0) # Vibrant Meadow Green
        
        elem2 = color_ramp.color_ramp.elements.new(0.8)
        elem2.color = (0.48, 0.78, 0.15, 1.0) # Lime Yellow Mid
        
        color_ramp.color_ramp.elements[1].position = 1.0
        color_ramp.color_ramp.elements[1].color = (0.82, 0.88, 0.22, 1.0) # Warm Sunlit Tip
        
        links.new(geo.outputs['Position'], sep_xyz.inputs['Vector'])
        links.new(sep_xyz.outputs['Z'], map_range.inputs['Value'])
        links.new(map_range.outputs['Result'], color_ramp.inputs['Factor'])
        links.new(color_ramp.outputs['Color'], bsdf.inputs['Base Color'])
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        
        return mat

    @staticmethod
    def create_terracotta_tile_material():
        mat = bpy.data.materials.new("Anime_Terracotta_Mat")
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        
        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.inputs['Base Color'].default_value = (0.75, 0.22, 0.10, 1.0) # Warm Reddish Orange
        bsdf.inputs['Roughness'].default_value = 0.65
        
        # Subtle Noise Texture for clay variance
        noise = nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value = 35.0
        
        ramp = nodes.new('ShaderNodeValToRGB')
        ramp.color_ramp.elements[0].color = (0.65, 0.18, 0.08, 1.0)
        ramp.color_ramp.elements[1].color = (0.85, 0.30, 0.12, 1.0)
        
        links.new(noise.outputs['Factor'], ramp.inputs['Factor'])
        links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat

    @staticmethod
    def create_slate_roof_material():
        mat = bpy.data.materials.new("Anime_Slate_Mat")
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        
        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.inputs['Base Color'].default_value = (0.20, 0.26, 0.32, 1.0) # Anime Slate Blue
        bsdf.inputs['Roughness'].default_value = 0.55
        
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat

    @staticmethod
    def create_timber_material():
        mat = bpy.data.materials.new("Anime_Timber_Mat")
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        
        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.inputs['Base Color'].default_value = (0.24, 0.14, 0.08, 1.0) # Dark Warm Chocolate
        bsdf.inputs['Roughness'].default_value = 0.70
        
        wave = nodes.new('ShaderNodeTexWave')
        wave.inputs['Scale'].default_value = 12.0
        wave.inputs['Distortion'].default_value = 2.0
        
        ramp = nodes.new('ShaderNodeValToRGB')
        ramp.color_ramp.elements[0].color = (0.18, 0.10, 0.05, 1.0)
        ramp.color_ramp.elements[1].color = (0.32, 0.18, 0.10, 1.0)
        
        links.new(wave.outputs['Color'], ramp.inputs['Factor'])
        links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat

    @staticmethod
    def create_stucco_material(name, base_rgba):
        mat = bpy.data.materials.new(name)
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        
        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.inputs['Base Color'].default_value = base_rgba
        bsdf.inputs['Roughness'].default_value = 0.90
        
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat

    @staticmethod
    def create_stone_wall_material():
        mat = bpy.data.materials.new("Anime_StoneWall_Mat")
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        
        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.inputs['Base Color'].default_value = (0.42, 0.40, 0.38, 1.0) # Warm Grey Ashlar
        bsdf.inputs['Roughness'].default_value = 0.85
        
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat

    @staticmethod
    def create_cobblestone_material():
        mat = bpy.data.materials.new("Anime_Cobblestone_Mat")
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        
        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.inputs['Roughness'].default_value = 0.75
        
        voronoi = nodes.new('ShaderNodeTexVoronoi')
        voronoi.inputs['Scale'].default_value = 16.0
        
        ramp = nodes.new('ShaderNodeValToRGB')
        ramp.color_ramp.elements[0].color = (0.25, 0.24, 0.22, 1.0) # Mortar
        ramp.color_ramp.elements[1].color = (0.50, 0.48, 0.44, 1.0) # Cobble Stone
        
        links.new(voronoi.outputs['Distance'], ramp.inputs['Factor'])
        links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat

    @staticmethod
    def create_water_material():
        mat = bpy.data.materials.new("Anime_Water_Mat")
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        
        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.inputs['Base Color'].default_value = (0.05, 0.55, 0.65, 1.0) # Teal Blue
        bsdf.inputs['Roughness'].default_value = 0.05
        bsdf.inputs['IOR'].default_value = 1.333
        bsdf.inputs['Alpha'].default_value = 0.85
        
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat

    @staticmethod
    def create_emissive_lantern_material():
        mat = bpy.data.materials.new("Anime_Lantern_Mat")
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        
        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.inputs['Base Color'].default_value = (1.0, 0.8, 0.3, 1.0)
        bsdf.inputs['Emission Color'].default_value = (1.0, 0.75, 0.2, 1.0)
        bsdf.inputs['Emission Strength'].default_value = 8.0
        
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat

    @staticmethod
    def create_foliage_material():
        mat = bpy.data.materials.new("Anime_Foliage_Mat")
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        
        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.inputs['Base Color'].default_value = (0.18, 0.58, 0.20, 1.0) # Bright Vibrant Leaf Green
        bsdf.inputs['Roughness'].default_value = 0.70
        
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat

print("Part 1: Utility Functions & Anime Material Factory loaded.")


# ==============================================================================
# SECTION 3: TERRAIN & ENVIRONMENT GENERATOR
# ==============================================================================

class TerrainGenerator:
    """Generates rolling anime terrain, river trench, cobblestone plaza, and retaining walls."""
    
    def __init__(self, size_x=140.0, size_y=140.0, resolution=110, collection=None):
        self.size_x = size_x
        self.size_y = size_y
        self.resolution = resolution
        self.collection = collection or bpy.context.scene.collection
        self.building_pads = [
            (Vector((5.0, -5.0, 0.0)), 12.0),   # Clock Tower Plaza Pad
            (Vector((-18.0, 12.0, -1.0)), 10.0), # Watermill Pad
            (Vector((18.0, 10.0, 3.0)), 11.0),   # Alpine Tavern Pad
            (Vector((-22.0, -18.0, 4.0)), 10.0), # Hillside Shop Pad
            (Vector((22.0, -22.0, 2.0)), 9.0),   # Cottage 1 Pad
            (Vector((35.0, 5.0, 6.0)), 10.0),    # Cottage 2 Pad
        ]

    def get_height(self, x, y):
        """Calculate procedural height Z with river trench & building pads."""
        # Base rolling hills
        h_base = math.sin(x * 0.035) * math.cos(y * 0.035) * 6.5
        h_detail = math.sin(x * 0.09 + 1.2) * math.sin(y * 0.07) * 2.8
        h_micro = (math.sin(x * 0.22) + math.cos(y * 0.22)) * 0.4
        
        raw_z = h_base + h_detail + h_micro
        
        # River trench equation: y_river = 0.25*x + 10.0*sin(0.04*x)
        y_river = 0.25 * x + 10.0 * math.sin(0.04 * x)
        dist_river = abs(y - y_river)
        
        trench_depth = 0.0
        if dist_river < 9.0:
            t = dist_river / 9.0
            smooth_t = 3.0 * (t ** 2) - 2.0 * (t ** 3)
            trench_depth = (1.0 - smooth_t) * 3.6
            
        z = raw_z - trench_depth
        
        # Flatten for building pads
        for pad_pos, radius in self.building_pads:
            dx = x - pad_pos.x
            dy = y - pad_pos.y
            dist = math.sqrt(dx*dx + dy*dy)
            if dist < radius:
                factor = dist / radius
                smooth_factor = 3.0 * (factor ** 2) - 2.0 * (factor ** 3)
                z = pad_pos.z * (1.0 - smooth_factor) + z * smooth_factor
                
        return z

    def generate_terrain(self, grass_mat, cobble_mat):
        """Construct terrain mesh grid via BMesh."""
        bm = bmesh.new()
        
        hx = self.size_x / 2.0
        hy = self.size_y / 2.0
        step_x = self.size_x / (self.resolution - 1)
        step_y = self.size_y / (self.resolution - 1)
        
        grid_verts = []
        for j in range(self.resolution):
            row = []
            y = -hy + j * step_y
            for i in range(self.resolution):
                x = -hx + i * step_x
                z = self.get_height(x, y)
                v = bm.verts.new(Vector((x, y, z)))
                row.append(v)
            grid_verts.append(row)
            
        bm.verts.ensure_lookup_table()
        
        # Create quad faces
        cobble_faces = []
        grass_faces = []
        
        for j in range(self.resolution - 1):
            for i in range(self.resolution - 1):
                v1 = grid_verts[j][i]
                v2 = grid_verts[j][i+1]
                v3 = grid_verts[j+1][i+1]
                v4 = grid_verts[j+1][i]
                
                f = bm.faces.new((v1, v2, v3, v4))
                
                # Check if face is in plaza area
                fx = (v1.co.x + v2.co.x + v3.co.x + v4.co.x) / 4.0
                fy = (v1.co.y + v2.co.y + v3.co.y + v4.co.y) / 4.0
                dist_plaza = math.sqrt((fx - 3.0)**2 + (fy - (-7.0))**2)
                
                if dist_plaza < 16.0:
                    cobble_faces.append(f)
                else:
                    grass_faces.append(f)
                    
        bmesh_cleanup(bm)
        
        obj = create_object_from_bmesh(bm, "Terrain_Landscape", self.collection, shade_smooth=True)
        
        # Assign materials
        obj.data.materials.append(grass_mat)
        obj.data.materials.append(cobble_mat)
        
        # Set face material indices
        for f in obj.data.polygons:
            center = f.center
            dist_plaza = math.sqrt((center.x - 3.0)**2 + (center.y - (-7.0))**2)
            if dist_plaza < 16.0:
                f.material_index = 1 # Cobblestone
            else:
                f.material_index = 0 # Grass
                
        return obj

    def generate_river_water(self, water_mat):
        """Construct liquid water surface mesh conforming to river trench."""
        bm = bmesh.new()
        hx = self.size_x / 2.0
        res = 40
        step_x = self.size_x / (res - 1)
        
        water_z = -2.2
        top_verts = []
        bot_verts = []
        
        for i in range(res):
            x = -hx + i * step_x
            y_river = 0.25 * x + 10.0 * math.sin(0.04 * x)
            w_left = y_river - 6.0
            w_right = y_river + 6.0
            
            v_l = bm.verts.new(Vector((x, w_left, water_z)))
            v_r = bm.verts.new(Vector((x, w_right, water_z)))
            top_verts.append(v_r)
            bot_verts.append(v_l)
            
        for i in range(res - 1):
            v1 = bot_verts[i]
            v2 = bot_verts[i+1]
            v3 = top_verts[i+1]
            v4 = top_verts[i]
            bm.faces.new((v1, v2, v3, v4))
            
        bmesh_cleanup(bm)
        obj = create_object_from_bmesh(bm, "River_Water_Mesh", self.collection, shade_smooth=True)
        obj.data.materials.append(water_mat)
        return obj

    def generate_retaining_walls(self, stone_mat):
        """Generate stone terracing walls along slope steps."""
        bm = bmesh.new()
        
        # Terrace wall 1: Plaza eastern edge
        wall_pts = [
            (Vector((14.0, -18.0, 0.5)), Vector((14.0, 5.0, 2.5)), 2.2),
            (Vector((-10.0, -14.0, 1.0)), Vector((-10.0, -25.0, 3.5)), 2.5),
        ]
        
        for start, end, height in wall_pts:
            dir_vec = (end - start).normalized()
            length = (end - start).length
            perp = Vector((-dir_vec.y, dir_vec.x, 0.0)) * 0.4
            
            p1 = start - perp
            p2 = start + perp
            p3 = end + perp
            p4 = end - perp
            
            # Base and top verts
            v_b1 = bm.verts.new(p1)
            v_b2 = bm.verts.new(p2)
            v_b3 = bm.verts.new(p3)
            v_b4 = bm.verts.new(p4)
            
            v_t1 = bm.verts.new(p1 + Vector((0, 0, height)))
            v_t2 = bm.verts.new(p2 + Vector((0, 0, height)))
            v_t3 = bm.verts.new(p3 + Vector((0, 0, height)))
            v_t4 = bm.verts.new(p4 + Vector((0, 0, height)))
            
            # 6 box faces
            bm.faces.new((v_b1, v_b4, v_b3, v_b2)) # Bottom
            bm.faces.new((v_t1, v_t2, v_t3, v_t4)) # Top
            bm.faces.new((v_b1, v_b2, v_t2, v_t1)) # Front
            bm.faces.new((v_b3, v_b4, v_t4, v_t3)) # Back
            bm.faces.new((v_b1, v_t1, v_t4, v_b4)) # Left
            bm.faces.new((v_b2, v_b3, v_t3, v_t2)) # Right
            
        bmesh_cleanup(bm)
        obj = create_object_from_bmesh(bm, "Retaining_Walls", self.collection)
        obj.data.materials.append(stone_mat)
        return obj

print("Part 2: Terrain Generator loaded.")


# ==============================================================================
# SECTION 4: ARCHITECTURAL GENERATORS & BUILDING BUILDERS
# ==============================================================================

class ArchitecturalHelpers:
    """Generates timber framing, roof tiles, windows, doors, and dormers."""
    
    @staticmethod
    def add_timber_beam(bm, start, end, width=0.22, thickness=0.22):
        """Extrude a wooden timber beam between two points."""
        dir_vec = (end - start)
        length = dir_vec.length
        if length < 0.001:
            return
        dir_norm = dir_vec.normalized()
        
        # Arbitrary orthogonal vector
        if abs(dir_norm.z) < 0.99:
            up = Vector((0, 0, 1))
        else:
            up = Vector((1, 0, 0))
            
        right = dir_norm.cross(up).normalized() * (width / 2.0)
        up_vec = right.cross(dir_norm).normalized() * (thickness / 2.0)
        
        p0 = start - right - up_vec
        p1 = start + right - up_vec
        p2 = start + right + up_vec
        p3 = start - right + up_vec
        
        v0 = bm.verts.new(p0)
        v1 = bm.verts.new(p1)
        v2 = bm.verts.new(p2)
        v3 = bm.verts.new(p3)
        
        v4 = bm.verts.new(p0 + dir_vec)
        v5 = bm.verts.new(p1 + dir_vec)
        v6 = bm.verts.new(p2 + dir_vec)
        v7 = bm.verts.new(p3 + dir_vec)
        
        # Faces
        bm.faces.new((v0, v3, v2, v1))
        bm.faces.new((v4, v5, v6, v7))
        bm.faces.new((v0, v1, v5, v4))
        bm.faces.new((v1, v2, v6, v5))
        bm.faces.new((v2, v3, v7, v6))
        bm.faces.new((v3, v0, v4, v7))

    @staticmethod
    def add_facade_timber_grid(bm, corner_min, corner_max, rot_z=0.0):
        """Construct half-timber (Fachwerk) post-and-beam framing on a wall plane."""
        w = abs(corner_max.x - corner_min.x)
        h = abs(corner_max.z - corner_min.z)
        rot = Matrix.Rotation(rot_z, 4, 'Z')
        
        # Outer frame beams
        ArchitecturalHelpers.add_timber_beam(
            bm, corner_min, corner_min + rot @ Vector((w, 0, 0))
        )
        ArchitecturalHelpers.add_timber_beam(
            bm, corner_min + rot @ Vector((0, 0, h)), corner_max
        )
        ArchitecturalHelpers.add_timber_beam(
            bm, corner_min, corner_min + rot @ Vector((0, 0, h))
        )
        ArchitecturalHelpers.add_timber_beam(
            bm, corner_min + rot @ Vector((w, 0, 0)), corner_max
        )
        
        # Intermediate vertical studs
        num_studs = max(1, int(w / 1.4))
        for i in range(1, num_studs):
            x_off = (w / num_studs) * i
            b_start = corner_min + rot @ Vector((x_off, 0, 0))
            b_end = corner_min + rot @ Vector((x_off, 0, h))
            ArchitecturalHelpers.add_timber_beam(bm, b_start, b_end)
            
            # Diagonal braces
            if i % 2 == 1:
                b_diag_start = corner_min + rot @ Vector((x_off - (w / num_studs), 0, 0))
                b_diag_end = corner_min + rot @ Vector((x_off, 0, h * 0.75))
                ArchitecturalHelpers.add_timber_beam(bm, b_diag_start, b_diag_end, width=0.18, thickness=0.18)

    @staticmethod
    def add_corbel(bm, position, projection=0.45, rot_z=0.0):
        """Add carved wooden corbel bracket under upper floor overhangs."""
        rot = Matrix.Rotation(rot_z, 4, 'Z')
        w = 0.22
        
        # Custom profile verts
        local_verts = [
            Vector((-w/2, 0, 0)), Vector((w/2, 0, 0)),
            Vector((w/2, projection, 0)), Vector((-w/2, projection, 0)),
            Vector((-w/2, 0, -projection*1.2)), Vector((w/2, 0, -projection*1.2)),
        ]
        
        bm_verts = [bm.verts.new(position + rot @ v) for v in local_verts]
        
        bm.faces.new((bm_verts[0], bm_verts[3], bm_verts[2], bm_verts[1])) # Top
        bm.faces.new((bm_verts[0], bm_verts[1], bm_verts[5], bm_verts[4])) # Back
        bm.faces.new((bm_verts[2], bm_verts[3], bm_verts[4], bm_verts[5])) # Curved front slant
        bm.faces.new((bm_verts[0], bm_verts[4], bm_verts[3]))              # Left side
        bm.faces.new((bm_verts[1], bm_verts[2], bm_verts[5]))              # Right side


class RoofGenerator:
    """Generates gabled roofs, curved terracotta tiles, slate shingles, and chimneys."""
    
    @staticmethod
    def build_gabled_roof_mesh(bm, width, depth, height, overhang=0.45, rot_z=0.0):
        """Construct main gabled roof prism."""
        rot = Matrix.Rotation(rot_z, 4, 'Z')
        hw = (width / 2.0) + overhang
        hd = (depth / 2.0) + overhang
        
        v_fl = rot @ Vector((-hw, -hd, 0.0))
        v_fr = rot @ Vector((hw, -hd, 0.0))
        v_br = rot @ Vector((hw, hd, 0.0))
        v_bl = rot @ Vector((-hw, hd, 0.0))
        
        v_peak_f = rot @ Vector((0.0, -hd, height))
        v_peak_b = rot @ Vector((0.0, hd, height))
        
        bm_v = [
            bm.verts.new(v_fl), bm.verts.new(v_fr),
            bm.verts.new(v_br), bm.verts.new(v_bl),
            bm.verts.new(v_peak_f), bm.verts.new(v_peak_b)
        ]
        
        # Roof sloped faces & triangles
        bm.faces.new((bm_v[0], bm_v[1], bm_v[4])) # Front triangle
        bm.faces.new((bm_v[2], bm_v[3], bm_v[5])) # Back triangle
        bm.faces.new((bm_v[0], bm_v[4], bm_v[5], bm_v[3])) # Left slope
        bm.faces.new((bm_v[1], bm_v[2], bm_v[5], bm_v[4])) # Right slope
        bm.faces.new((bm_v[0], bm_v[3], bm_v[2], bm_v[1])) # Bottom cap

    @staticmethod
    def populate_terracotta_tiles(bm, width, depth, height, overhang=0.45, rot_z=0.0):
        """Instantiate rows of curved terracotta S-tiles over roof slopes."""
        rot = Matrix.Rotation(rot_z, 4, 'Z')
        hw = (width / 2.0) + overhang
        hd = (depth / 2.0) + overhang
        
        tile_w = 0.35
        tile_l = 0.45
        
        num_rows_y = max(2, int((hd * 2.0) / (tile_l * 0.75)))
        num_tiles_x = max(2, int(hw / tile_w))
        
        slope_angle = math.atan2(height, hw)
        rot_slope_left = Matrix.Rotation(slope_angle, 4, 'Y')
        rot_slope_right = Matrix.Rotation(-slope_angle, 4, 'Y')
        
        for side in [-1, 1]: # Left slope (-1), Right slope (+1)
            slope_rot = rot_slope_left if side == -1 else rot_slope_right
            for ry in range(num_rows_y):
                y_pos = -hd + (ry * tile_l * 0.75)
                for tx in range(num_tiles_x):
                    x_dist = (tx * tile_w) + 0.1
                    z_pos = (1.0 - (x_dist / hw)) * height
                    x_pos = side * x_dist
                    
                    center = rot @ Vector((x_pos, y_pos, z_pos))
                    
                    # Individual curved S-tile mini box
                    bmesh_add_box(bm, center, (tile_w * 0.9, tile_l, 0.08), rot_z=rot_z)

    @staticmethod
    def add_brick_chimney(bm, position, height=3.2, rot_z=0.0):
        """Construct brick chimney with terracotta flue pots."""
        bmesh_add_box(bm, position + Vector((0, 0, height / 2.0)), (0.9, 0.9, height), rot_z=rot_z)
        # Top crown molding
        bmesh_add_box(bm, position + Vector((0, 0, height + 0.1)), (1.1, 1.1, 0.2), rot_z=rot_z)
        # Terracotta pot flues
        pot_center1 = position + Vector((-0.2, 0, height + 0.45))
        pot_center2 = position + Vector((0.2, 0, height + 0.45))
        bmesh_add_cylinder(bm, pot_center1, radius=0.18, height=0.5, segments=10)
        bmesh_add_cylinder(bm, pot_center2, radius=0.18, height=0.5, segments=10)


class TownhouseBuilder:
    """Parametric European Townhouse generator."""
    
    def __init__(self, name, location, rotation_z, dimensions, stucco_mat, timber_mat, roof_mat, stone_mat, collection=None):
        self.name = name
        self.location = Vector(location)
        self.rot_z = math.radians(rotation_z)
        self.dimensions = Vector(dimensions) # (width, depth, story_height)
        self.stucco_mat = stucco_mat
        self.timber_mat = timber_mat
        self.roof_mat = roof_mat
        self.stone_mat = stone_mat
        self.collection = collection or bpy.context.scene.collection

    def build(self):
        """Assemble main building components into objects."""
        w, d, sh = self.dimensions.x, self.dimensions.y, self.dimensions.z
        rot = Matrix.Rotation(self.rot_z, 4, 'Z')
        
        # --- 1. Stone Foundation & Stucco Walls Mesh ---
        bm_wall = bmesh.new()
        
        # Ground floor stone base (height 2.5m)
        bmesh_add_box(bm_wall, self.location + Vector((0, 0, 1.25)), (w, d, 2.5), rot_z=self.rot_z)
        
        # 1st Floor Cantilever (Overhang projection 0.4m)
        w2, d2 = w + 0.6, d + 0.6
        pos_f1 = self.location + Vector((0, 0, 2.5 + (sh / 2.0)))
        bmesh_add_box(bm_wall, pos_f1, (w2, d2, sh), rot_z=self.rot_z)
        
        # 2nd Floor Attic Level
        pos_f2 = self.location + Vector((0, 0, 2.5 + sh + (sh * 0.4)))
        bmesh_add_box(bm_wall, pos_f2, (w, d, sh * 0.8), rot_z=self.rot_z)
        
        bmesh_cleanup(bm_wall)
        wall_obj = create_object_from_bmesh(bm_wall, self.name + "_Walls", self.collection)
        wall_obj.data.materials.append(self.stucco_mat)
        
        # --- 2. Timber Framing Mesh ---
        bm_timber = bmesh.new()
        
        # Add corbel support brackets under 1st floor cantilever
        num_corbels_x = max(2, int(w / 1.5))
        for i in range(num_corbels_x + 1):
            x_off = -w/2.0 + (w / num_corbels_x) * i
            c_pos1 = self.location + rot @ Vector((x_off, -d/2.0, 2.5))
            c_pos2 = self.location + rot @ Vector((x_off, d/2.0, 2.5))
            ArchitecturalHelpers.add_corbel(bm_timber, c_pos1, projection=0.35, rot_z=self.rot_z)
            ArchitecturalHelpers.add_corbel(bm_timber, c_pos2, projection=0.35, rot_z=self.rot_z + math.pi)
            
        # Timber framing grids on upper walls
        c_min1 = self.location + rot @ Vector((-w2/2, -d2/2, 2.5))
        c_max1 = self.location + rot @ Vector((w2/2, -d2/2, 2.5 + sh))
        ArchitecturalHelpers.add_facade_timber_grid(bm_timber, c_min1, c_max1, rot_z=self.rot_z)
        
        bmesh_cleanup(bm_timber)
        timber_obj = create_object_from_bmesh(bm_timber, self.name + "_Timber", self.collection)
        timber_obj.data.materials.append(self.timber_mat)
        
        # --- 3. Roof System ---
        bm_roof = bmesh.new()
        roof_base_pos = self.location + Vector((0, 0, 2.5 + sh*1.8))
        roof_h = w * 0.75
        
        RoofGenerator.build_gabled_roof_mesh(bm_roof, w2, d2, roof_h, overhang=0.5, rot_z=self.rot_z)
        RoofGenerator.populate_terracotta_tiles(bm_roof, w2, d2, roof_h, overhang=0.5, rot_z=self.rot_z)
        
        # Chimney stack
        chimney_pos = self.location + rot @ Vector((w2*0.3, d2*0.25, 2.5 + sh*1.8))
        RoofGenerator.add_brick_chimney(bm_roof, chimney_pos, height=roof_h + 1.2, rot_z=self.rot_z)
        
        bmesh_cleanup(bm_roof)
        roof_obj = create_object_from_bmesh(bm_roof, self.name + "_Roof", self.collection)
        roof_obj.data.materials.append(self.roof_mat)
        
        # --- 4. Windows, Doors & Window Boxes ---
        bm_props = bmesh.new()
        
        # Arched Main Entrance Door
        door_pos = self.location + rot @ Vector((0, -d/2.0 - 0.05, 1.1))
        bmesh_add_box(bm_props, door_pos, (1.2, 0.15, 2.2), rot_z=self.rot_z)
        
        # Windows on 1st Floor
        win_positions = [
            Vector((-w2*0.28, -d2/2.0 - 0.05, 2.5 + sh*0.5)),
            Vector((w2*0.28, -d2/2.0 - 0.05, 2.5 + sh*0.5)),
            Vector((-w2*0.28, d2/2.0 + 0.05, 2.5 + sh*0.5)),
            Vector((w2*0.28, d2/2.0 + 0.05, 2.5 + sh*0.5)),
        ]
        
        for wp in win_positions:
            world_wp = self.location + rot @ wp
            # Window Frame
            bmesh_add_box(bm_props, world_wp, (0.9, 0.12, 1.3), rot_z=self.rot_z)
            # Window Flower Box
            box_pos = world_wp + rot @ Vector((0, -0.15, -0.7))
            bmesh_add_box(bm_props, box_pos, (1.1, 0.35, 0.35), rot_z=self.rot_z)
            # Stylized Flower / Leaf Blobs
            bmesh_add_cylinder(bm_props, box_pos + Vector((0,0,0.25)), radius=0.45, height=0.25, segments=8)
            
        bmesh_cleanup(bm_props)
        props_obj = create_object_from_bmesh(bm_props, self.name + "_WindowProps", self.collection)
        props_obj.data.materials.append(self.timber_mat)

        return wall_obj, timber_obj, roof_obj, props_obj


class ClockTowerBuilder:
    """Generates the landmark central European Clock Tower."""
    
    def __init__(self, location=(5.0, -5.0, 0.0), collection=None):
        self.location = Vector(location)
        self.collection = collection or bpy.context.scene.collection

    def build(self, stone_mat, timber_mat, stucco_mat, roof_mat, lantern_mat):
        """Construct 3-tiered clock tower with octagonal copper spire."""
        # --- Tier 1: Rustic Heavy Stone Base (6m x 6m x 8m) ---
        bm_base = bmesh.new()
        bmesh_add_box(bm_base, self.location + Vector((0, 0, 4.0)), (6.2, 6.2, 8.0))
        # Entrance Portal Cutout Accent
        bmesh_add_box(bm_base, self.location + Vector((0, -3.1, 2.0)), (2.2, 0.4, 3.8))
        bmesh_cleanup(bm_base)
        base_obj = create_object_from_bmesh(bm_base, "ClockTower_StoneBase", self.collection)
        base_obj.data.materials.append(stone_mat)
        
        # --- Tier 2: Timber Gallery Mid-Section (5m x 5m x 7m) ---
        bm_mid = bmesh.new()
        pos_mid = self.location + Vector((0, 0, 8.0 + 3.5))
        bmesh_add_box(bm_mid, pos_mid, (5.2, 5.2, 7.0))
        
        # Balcony Balustrade Railing around perimeter
        bmesh_add_box(bm_mid, self.location + Vector((0, 0, 8.1)), (5.8, 5.8, 0.6))
        
        # Timber framing braces
        c_min = self.location + Vector((-2.6, -2.6, 8.0))
        c_max = self.location + Vector((2.6, -2.6, 15.0))
        ArchitecturalHelpers.add_facade_timber_grid(bm_mid, c_min, c_max, rot_z=0.0)
        
        bmesh_cleanup(bm_mid)
        mid_obj = create_object_from_bmesh(bm_mid, "ClockTower_MidSection", self.collection)
        mid_obj.data.materials.append(stucco_mat)
        mid_obj.data.materials.append(timber_mat)
        
        # --- Tier 3: Clock Dial Housing (4.2m x 4.2m x 4.5m) ---
        bm_clock = bmesh.new()
        pos_clock = self.location + Vector((0, 0, 15.0 + 2.25))
        bmesh_add_box(bm_clock, pos_clock, (4.4, 4.4, 4.5))
        
        # 4 Clock Faces (Circular brass dials)
        dial_offsets = [
            (Vector((0, -2.25, 17.25)), (math.pi/2, 0, 0)),  # Front
            (Vector((0, 2.25, 17.25)), (-math.pi/2, 0, 0)),  # Back
            (Vector((-2.25, 0, 17.25)), (0, math.pi/2, 0)),  # Left
            (Vector((2.25, 0, 17.25)), (0, -math.pi/2, 0)),  # Right
        ]
        for dial_pos, dial_rot in dial_offsets:
            bmesh_add_cylinder(bm_clock, dial_pos, radius=1.35, height=0.15, segments=24, rot_euler=dial_rot)
            
        bmesh_cleanup(bm_clock)
        clock_obj = create_object_from_bmesh(bm_clock, "ClockTower_ClockSection", self.collection)
        clock_obj.data.materials.append(timber_mat)
        clock_obj.data.materials.append(lantern_mat)
        
        # --- Tier 4: Octagonal Copper Spire ---
        bm_spire = bmesh.new()
        spire_base = self.location + Vector((0, 0, 19.5))
        spire_h = 7.5
        segments = 8
        radius = 2.6
        
        top_v = bm_spire.verts.new(spire_base + Vector((0, 0, spire_h)))
        bot_verts = []
        for i in range(segments):
            angle = (2.0 * math.pi * i) / segments
            x = math.cos(angle) * radius
            y = math.sin(angle) * radius
            v = bm_spire.verts.new(spire_base + Vector((x, y, 0)))
            bot_verts.append(v)
            
        for i in range(segments):
            i_next = (i + 1) % segments
            bm_spire.faces.new((bot_verts[i], bot_verts[i_next], top_v))
        bm_spire.faces.new(reversed(bot_verts))
        
        # Weather Vane Rod & Arrow top
        vane_pos = spire_base + Vector((0, 0, spire_h + 1.2))
        bmesh_add_cylinder(bm_spire, vane_pos, radius=0.06, height=2.4, segments=8)
        bmesh_add_box(bm_spire, vane_pos + Vector((0, 0, 0.8)), (0.9, 0.04, 0.25))
        
        bmesh_cleanup(bm_spire)
        spire_obj = create_object_from_bmesh(bm_spire, "ClockTower_Spire", self.collection, shade_smooth=True)
        spire_obj.data.materials.append(roof_mat)

        return base_obj, mid_obj, clock_obj, spire_obj

print("Part 3: Architectural Generators & Building Builders loaded.")


# ==============================================================================
# SECTION 5: INFRASTRUCTURE & PROPS GENERATOR
# ==============================================================================

class BridgeBuilder:
    """Generates a stone arch bridge across the river."""
    
    @staticmethod
    def build_stone_arch_bridge(location=(0.0, 15.0, -0.5), span=14.0, width=5.0, height=3.2, stone_mat=None, collection=None):
        collection = collection or bpy.context.scene.collection
        bm = bmesh.new()
        loc = Vector(location)
        
        # Arch vault curve (semi-circular arc)
        segments = 16
        rad_x = span / 2.0
        
        top_arch_verts = []
        bot_arch_verts = []
        
        for i in range(segments + 1):
            angle = (math.pi * i) / segments
            x = -rad_x + rad_x * math.cos(angle)
            z_arch = math.sin(angle) * (height * 0.85)
            
            v_bot = loc + Vector((x, -width/2.0, z_arch))
            v_top = loc + Vector((x, -width/2.0, z_arch + 0.8))
            bot_arch_verts.append(bm.verts.new(v_bot))
            top_arch_verts.append(bm.verts.new(v_top))
            
        # Extrude bridge across Y width
        for i in range(segments):
            # Front face
            bm.faces.new((bot_arch_verts[i], bot_arch_verts[i+1], top_arch_verts[i+1], top_arch_verts[i]))
            
        # Bridge Deck Slab (Roadway surface)
        bmesh_add_box(bm, loc + Vector((0, 0, height + 0.4)), (span + 1.5, width, 0.4))
        
        # Parapet Balustrades (Left & Right side walls)
        bmesh_add_box(bm, loc + Vector((0, -width/2.0 - 0.2, height + 1.1)), (span + 1.5, 0.35, 1.0))
        bmesh_add_box(bm, loc + Vector((0, width/2.0 + 0.2, height + 1.1)), (span + 1.5, 0.35, 1.0))
        
        # 4 End Pillar Lantern Pedestals
        ped_offsets = [
            Vector((-rad_x - 0.5, -width/2.0 - 0.2, height + 1.1)),
            Vector((rad_x + 0.5, -width/2.0 - 0.2, height + 1.1)),
            Vector((-rad_x - 0.5, width/2.0 + 0.2, height + 1.1)),
            Vector((rad_x + 0.5, width/2.0 + 0.2, height + 1.1)),
        ]
        for p_pos in ped_offsets:
            bmesh_add_box(bm, loc + p_pos, (0.7, 0.7, 1.4))
            
        bmesh_cleanup(bm)
        bridge_obj = create_object_from_bmesh(bm, "Stone_Arch_Bridge", collection)
        if stone_mat:
            bridge_obj.data.materials.append(stone_mat)
        return bridge_obj


class PropGenerator:
    """Generates street furniture: lampposts, water wheel, market carts, barrels."""
    
    @staticmethod
    def create_lamppost(location, iron_mat, lantern_mat, collection=None):
        collection = collection or bpy.context.scene.collection
        bm = bmesh.new()
        loc = Vector(location)
        
        # Post Base & Shaft
        bmesh_add_cylinder(bm, loc + Vector((0, 0, 0.25)), radius=0.25, height=0.5, segments=10)
        bmesh_add_cylinder(bm, loc + Vector((0, 0, 1.8)), radius=0.08, height=2.6, segments=10)
        
        # Ornate Lantern Cage
        cage_center = loc + Vector((0, 0, 3.25))
        bmesh_add_box(bm, cage_center, (0.45, 0.45, 0.65))
        
        # Emissive Light Bulb Sphere inside
        bmesh_add_cylinder(bm, cage_center, radius=0.16, height=0.35, segments=8)
        
        bmesh_cleanup(bm)
        lamp_obj = create_object_from_bmesh(bm, "Lamppost", collection)
        lamp_obj.data.materials.append(iron_mat)
        lamp_obj.data.materials.append(lantern_mat)
        return lamp_obj

    @staticmethod
    def create_water_wheel(location, radius=2.25, timber_mat=None, collection=None):
        collection = collection or bpy.context.scene.collection
        bm = bmesh.new()
        loc = Vector(location)
        rot_x = math.pi / 2.0
        
        # Central Hub Axle
        bmesh_add_cylinder(bm, loc, radius=0.35, height=1.2, segments=12, rot_euler=(rot_x, 0, 0))
        
        # Dual Outer Rim Rings
        bmesh_add_cylinder(bm, loc + Vector((0, -0.4, 0)), radius=radius, height=0.12, segments=16, rot_euler=(rot_x, 0, 0))
        bmesh_add_cylinder(bm, loc + Vector((0, 0.4, 0)), radius=radius, height=0.12, segments=16, rot_euler=(rot_x, 0, 0))
        
        # 12 Wooden Paddles / Buckets
        num_paddles = 12
        for i in range(num_paddles):
            angle = (2.0 * math.pi * i) / num_paddles
            px = math.cos(angle) * (radius - 0.2)
            pz = math.sin(angle) * (radius - 0.2)
            pad_pos = loc + Vector((px, 0, pz))
            bmesh_add_box(bm, pad_pos, (0.5, 0.95, 0.08), rot_z=0.0)
            
        bmesh_cleanup(bm)
        wheel_obj = create_object_from_bmesh(bm, "Water_Mill_Wheel", collection)
        if timber_mat:
            wheel_obj.data.materials.append(timber_mat)
        return wheel_obj

    @staticmethod
    def create_market_cart(location, rot_z=0.0, timber_mat=None, collection=None):
        collection = collection or bpy.context.scene.collection
        bm = bmesh.new()
        loc = Vector(location)
        
        # Cart Box Body
        bmesh_add_box(bm, loc + Vector((0, 0, 0.7)), (1.6, 1.1, 0.5), rot_z=rot_z)
        # 2 Spoked Wheels
        rot = Matrix.Rotation(rot_z, 4, 'Z')
        w1_pos = loc + rot @ Vector((-0.7, -0.6, 0.45))
        w2_pos = loc + rot @ Vector((-0.7, 0.6, 0.45))
        bmesh_add_cylinder(bm, w1_pos, radius=0.45, height=0.1, segments=12, rot_euler=(math.pi/2, 0, rot_z))
        bmesh_add_cylinder(bm, w2_pos, radius=0.45, height=0.1, segments=12, rot_euler=(math.pi/2, 0, rot_z))
        
        bmesh_cleanup(bm)
        cart_obj = create_object_from_bmesh(bm, "Market_Cart", collection)
        if timber_mat:
            cart_obj.data.materials.append(timber_mat)
        return cart_obj

    @staticmethod
    def create_barrel_stack(location, count=4, timber_mat=None, collection=None):
        collection = collection or bpy.context.scene.collection
        bm = bmesh.new()
        loc = Vector(location)
        
        offsets = [
            Vector((0, 0, 0.45)),
            Vector((0.65, 0.1, 0.45)),
            Vector((-0.55, 0.3, 0.45)),
            Vector((0.3, 0.15, 1.25)), # Top barrel
        ]
        
        for i in range(min(count, len(offsets))):
            bmesh_add_cylinder(bm, loc + offsets[i], radius=0.32, height=0.85, segments=12)
            
        bmesh_cleanup(bm)
        barrel_obj = create_object_from_bmesh(bm, "Barrel_Stack", collection)
        if timber_mat:
            barrel_obj.data.materials.append(timber_mat)
        return barrel_obj

# ==============================================================================
# SECTION 6: VEGETATION ENGINE (LONG GRASS & ANIME TREES)
# ==============================================================================

class VegetationEngine:
    """Generates lush long grass blade instances, flower fields, and anime cloud trees."""
    
    def __init__(self, terrain_gen, collection=None):
        self.terrain_gen = terrain_gen
        self.collection = collection or bpy.context.scene.collection

    def create_grass_blade_mesh(self, name="Grass_Blade_Master", height=1.5, width=0.045, curve=0.25):
        """Create a 5-segment tapered ribbon mesh for a single grass blade."""
        bm = bmesh.new()
        segments = 5
        
        verts_left = []
        verts_right = []
        
        for i in range(segments + 1):
            t = i / float(segments)
            z = t * height
            # Taper width from base to tip
            curr_w = (1.0 - t) * (width / 2.0) + 0.002
            # Quadratic wind/gravity curve bending
            offset_x = (t ** 2) * curve
            
            v_l = bm.verts.new(Vector((-curr_w + offset_x, 0, z)))
            v_r = bm.verts.new(Vector((curr_w + offset_x, 0, z)))
            verts_left.append(v_l)
            verts_right.append(v_r)
            
        for i in range(segments):
            bm.faces.new((verts_left[i], verts_right[i], verts_right[i+1], verts_left[i+1]))
            
        bmesh_cleanup(bm)
        mesh = bpy.data.meshes.new(name + "_Mesh")
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        return mesh

    def scatter_long_grass(self, grass_mat, total_clusters=2800):
        """Scatter long grass blade bundles across the terrain landscape."""
        random.seed(1337)
        
        # Create master blade mesh template
        master_mesh = self.create_grass_blade_mesh("Master_Grass", height=1.4, width=0.045, curve=0.30)
        
        bm_combined = bmesh.new()
        
        # Scatter loop
        placed = 0
        attempts = 0
        max_attempts = total_clusters * 4
        
        hx = self.terrain_gen.size_x / 2.0 - 2.0
        hy = self.terrain_gen.size_y / 2.0 - 2.0
        
        while placed < total_clusters and attempts < max_attempts:
            attempts += 1
            rx = random.uniform(-hx, hx)
            ry = random.uniform(-hy, hy)
            
            # Check density mask: exclude river center & building pads
            y_river = 0.25 * rx + 10.0 * math.sin(0.04 * rx)
            if abs(ry - y_river) < 6.5:
                continue # Inside river channel
                
            # Exclude plaza core
            if math.sqrt((rx - 3.0)**2 + (ry - (-7.0))**2) < 14.0:
                continue
                
            rz = self.terrain_gen.get_height(rx, ry)
            
            # Create a cluster of 5-8 blades at this location
            num_blades = random.randint(5, 9)
            cluster_rot_z = random.uniform(0, math.pi * 2.0)
            
            for b in range(num_blades):
                b_off_x = random.uniform(-0.25, 0.25)
                b_off_y = random.uniform(-0.25, 0.25)
                b_rot = cluster_rot_z + random.uniform(-0.5, 0.5)
                b_scale = random.uniform(0.75, 1.25)
                
                # Transform matrix for blade
                mat_trans = Matrix.Translation(Vector((rx + b_off_x, ry + b_off_y, rz)))
                mat_rot = Matrix.Rotation(b_rot, 4, 'Z')
                mat_scale = Matrix.Scale(b_scale, 4)
                mat_final = mat_trans @ mat_rot @ mat_scale
                
                # Add blade geometry
                bm_temp = bmesh.new()
                bm_temp.from_mesh(master_mesh)
                bm_temp.transform(mat_final)
                
                # Merge into combined bmesh
                for v in bm_temp.verts:
                    bm_combined.verts.new(v.co)
                bm_temp.verts.ensure_lookup_table()
                
                # Add faces
                for f in bm_temp.faces:
                    v_coords = [v.co for v in f.verts]
                    # Find matching verts in combined
                    c_verts = [bm_combined.verts.new(co) for co in v_coords]
                    try:
                        bm_combined.faces.new(c_verts)
                    except ValueError:
                        pass
                bm_temp.free()
                
            placed += 1
            
        bmesh_cleanup(bm_combined, merge_dist=0.001)
        grass_obj = create_object_from_bmesh(bm_combined, "Lush_Long_Grass_Field", self.collection, shade_smooth=True)
        grass_obj.data.materials.append(grass_mat)
        
        # Clean up master mesh data
        bpy.data.meshes.remove(master_mesh)
        return grass_obj

    def scatter_flowers(self, lantern_mat, count=350):
        """Scatter stylized anime flower tufts on grassy hills."""
        random.seed(42)
        bm = bmesh.new()
        
        hx = self.terrain_gen.size_x / 2.0 - 5.0
        hy = self.terrain_gen.size_y / 2.0 - 5.0
        
        for _ in range(count):
            rx = random.uniform(-hx, hx)
            ry = random.uniform(-hy, hy)
            
            y_river = 0.25 * rx + 10.0 * math.sin(0.04 * rx)
            if abs(ry - y_river) < 7.0:
                continue
            rz = self.terrain_gen.get_height(rx, ry)
            
            # Stem cylinder + colorful flower head sphere
            bmesh_add_cylinder(bm, Vector((rx, ry, rz + 0.4)), radius=0.03, height=0.8, segments=6)
            bmesh_add_cylinder(bm, Vector((rx, ry, rz + 0.85)), radius=0.18, height=0.12, segments=8)
            
        bmesh_cleanup(bm)
        flower_obj = create_object_from_bmesh(bm, "Wildflower_Fields", self.collection)
        flower_obj.data.materials.append(lantern_mat)
        return flower_obj

    def create_cloud_tree(self, location, scale=1.0, timber_mat=None, foliage_mat=None):
        """Generates stylized anime tree with cloud-like blob foliage clusters."""
        bm_trunk = bmesh.new()
        loc = Vector(location)
        
        # Twisted Trunk Base & Branching
        bmesh_add_cylinder(bm_trunk, loc + Vector((0, 0, 2.5 * scale)), radius=0.55 * scale, height=5.0 * scale, segments=10)
        bmesh_add_cylinder(bm_trunk, loc + Vector((0.8 * scale, 0, 4.5 * scale)), radius=0.35 * scale, height=3.0 * scale, segments=8, rot_euler=(0, 0.4, 0))
        bmesh_add_cylinder(bm_trunk, loc + Vector((-0.8 * scale, 0, 4.5 * scale)), radius=0.35 * scale, height=3.0 * scale, segments=8, rot_euler=(0, -0.4, 0))
        
        bmesh_cleanup(bm_trunk)
        trunk_obj = create_object_from_bmesh(bm_trunk, "Tree_Trunk", self.collection)
        if timber_mat:
            trunk_obj.data.materials.append(timber_mat)
            
        # Cloud Canopy Foliage (Cluster of ico-spheres)
        bm_foliage = bmesh.new()
        canopy_centers = [
            loc + Vector((0, 0, 6.5 * scale)),
            loc + Vector((1.6 * scale, 0.8 * scale, 6.0 * scale)),
            loc + Vector((-1.6 * scale, -0.8 * scale, 5.8 * scale)),
            loc + Vector((0.8 * scale, -1.6 * scale, 7.2 * scale)),
        ]
        
        for c in canopy_centers:
            bmesh_add_cylinder(bm_foliage, c, radius=2.2 * scale, height=3.2 * scale, segments=12)
            
        bmesh_cleanup(bm_foliage)
        foliage_obj = create_object_from_bmesh(bm_foliage, "Tree_Canopy", self.collection, shade_smooth=True)
        if foliage_mat:
            foliage_obj.data.materials.append(foliage_mat)
            
        return trunk_obj, foliage_obj

print("Part 4: Infrastructure, Props & Vegetation Engine loaded.")


# ==============================================================================
# SECTION 7: SCENE ASSEMBLY, LIGHTING & EXPORT PIPELINE
# ==============================================================================

def setup_lighting_and_atmosphere():
    """Create key sun light, sky fill light, rim light, and world sky gradient."""
    coll_light = get_or_create_collection("Lighting_Camera")
    
    # 1. Key Sun Light (Golden Hour / Mid-Morning Anime Sun)
    sun_data = bpy.data.lights.new(name="Key_Anime_Sun", type='SUN')
    sun_data.energy = 4.5
    sun_data.color = (1.0, 0.94, 0.82) # Warm 5400K Cream Gold
    sun_data.angle = math.radians(2.0)
    
    sun_obj = bpy.data.objects.new("Key_Anime_Sun", sun_data)
    coll_light.objects.link(sun_obj)
    sun_obj.rotation_euler = (math.radians(42.0), math.radians(15.0), math.radians(-135.0))
    
    # 2. Sky Fill Light (Hemispheric Zenith Area Light)
    fill_data = bpy.data.lights.new(name="Sky_Fill_Light", type='AREA')
    fill_data.energy = 2.5
    fill_data.color = (0.35, 0.72, 0.95) # Vibrant Anime Sky Blue
    fill_data.shape = 'DISK'
    fill_data.size = 35.0
    
    fill_obj = bpy.data.objects.new("Sky_Fill_Light", fill_data)
    coll_light.objects.link(fill_obj)
    fill_obj.location = Vector((0, 0, 30.0))
    fill_obj.rotation_euler = (0, 0, 0)
    
    # 3. Grass Backlight Rim Sun
    rim_data = bpy.data.lights.new(name="Rim_Grass_Sun", type='SUN')
    rim_data.energy = 3.0
    rim_data.color = (1.0, 0.98, 0.85)
    
    rim_obj = bpy.data.objects.new("Rim_Grass_Sun", rim_data)
    coll_light.objects.link(rim_obj)
    rim_obj.rotation_euler = (math.radians(-30.0), math.radians(0.0), math.radians(45.0))
    
    # World Sky Background Setup
    world = bpy.context.scene.world
    if not world:
        world = bpy.data.worlds.new("Anime_World")
        bpy.context.scene.world = world
        
    world_nodes = world.node_tree.nodes
    world_links = world.node_tree.links
    world_nodes.clear()
    
    out = world_nodes.new('ShaderNodeOutputWorld')
    background = world_nodes.new('ShaderNodeBackground')
    background.inputs['Color'].default_value = (0.35, 0.68, 0.92, 1.0) # Sky Blue
    background.inputs['Strength'].default_value = 1.2
    
    world_links.new(background.outputs['Background'], out.inputs['Surface'])


def setup_camera(target_loc=(5.0, -5.0, 6.0)):
    """Setup Hero Cinematographic Camera."""
    coll_cam = get_or_create_collection("Lighting_Camera")
    
    cam_data = bpy.data.cameras.new("Hero_Anime_Camera")
    cam_data.lens = 50.0 # 50mm Lens
    cam_data.clip_start = 0.1
    cam_data.clip_end = 500.0
    
    cam_obj = bpy.data.objects.new("Hero_Anime_Camera", cam_data)
    coll_cam.objects.link(cam_obj)
    
    cam_loc = Vector((42.0, -48.0, 16.0))
    cam_obj.location = cam_loc
    
    # Point camera towards clock tower target
    direction = Vector(target_loc) - cam_loc
    rot_quat = direction.to_track_quat('-Z', 'Y')
    cam_obj.rotation_euler = rot_quat.to_euler()
    
    bpy.context.scene.camera = cam_obj
    return cam_obj


def build_european_anime_town():
    """Main Orchestrator function constructing the full 3D scene."""
    print("==================================================")
    print("STARTING PROCEDURAL EUROPEAN ANIME TOWN GENERATION")
    print("==================================================")
    
    # Step 1: Clear Scene & Setup Collections
    clear_scene()
    coll_terrain = get_or_create_collection("Terrain")
    coll_bldg = get_or_create_collection("Buildings")
    coll_veg = get_or_create_collection("Vegetation")
    coll_props = get_or_create_collection("Props")
    
    # Step 2: Initialize Anime Materials
    mat_grass = AnimeMaterialFactory.create_toon_grass_material()
    mat_cobble = AnimeMaterialFactory.create_cobblestone_material()
    mat_water = AnimeMaterialFactory.create_water_material()
    mat_stone = AnimeMaterialFactory.create_stone_wall_material()
    mat_timber = AnimeMaterialFactory.create_timber_material()
    mat_roof_terra = AnimeMaterialFactory.create_terracotta_tile_material()
    mat_roof_slate = AnimeMaterialFactory.create_slate_roof_material()
    mat_lantern = AnimeMaterialFactory.create_emissive_lantern_material()
    mat_foliage = AnimeMaterialFactory.create_foliage_material()
    
    # Wall Stucco Colors (Pastel Palette)
    mat_stucco_cream = AnimeMaterialFactory.create_stucco_material("Stucco_Cream", (0.95, 0.92, 0.85, 1.0))
    mat_stucco_ochre = AnimeMaterialFactory.create_stucco_material("Stucco_Ochre", (0.92, 0.82, 0.65, 1.0))
    mat_stucco_blue = AnimeMaterialFactory.create_stucco_material("Stucco_SkyBlue", (0.75, 0.88, 0.95, 1.0))
    mat_stucco_rose = AnimeMaterialFactory.create_stucco_material("Stucco_Rose", (0.92, 0.78, 0.78, 1.0))
    
    # Step 3: Terrain & Environment Generation
    print("[1/6] Generating Terrain Landscape & River Trench...")
    terrain_gen = TerrainGenerator(collection=coll_terrain)
    terrain_gen.generate_terrain(mat_grass, mat_cobble)
    terrain_gen.generate_river_water(mat_water)
    terrain_gen.generate_retaining_walls(mat_stone)
    
    # Step 4: Landmark Clock Tower & Townhouse Buildings
    print("[2/6] Building Landmark Clock Tower & Townhouses...")
    clock_tower = ClockTowerBuilder(location=(5.0, -5.0, 0.0), collection=coll_bldg)
    clock_tower.build(mat_stone, mat_timber, mat_stucco_cream, mat_roof_slate, mat_lantern)
    
    # Townhouse 02 — Riverside Bakery & Watermill
    th2 = TownhouseBuilder("Riverside_Bakery", (-18.0, 12.0, -1.0), -15.0, (7.5, 6.0, 3.2),
                           mat_stucco_ochre, mat_timber, mat_roof_terra, mat_stone, collection=coll_bldg)
    th2.build()
    
    # Townhouse 03 — Grand Alpine Tavern
    th3 = TownhouseBuilder("Alpine_Tavern", (18.0, 10.0, 3.0), 30.0, (8.5, 7.0, 3.5),
                           mat_stucco_cream, mat_timber, mat_roof_slate, mat_stone, collection=coll_bldg)
    th3.build()
    
    # Townhouse 04 — Hillside Merchant Shop
    th4 = TownhouseBuilder("Hillside_Shop", (-22.0, -18.0, 4.0), 45.0, (7.0, 5.5, 3.0),
                           mat_stucco_blue, mat_timber, mat_roof_terra, mat_stone, collection=coll_bldg)
    th4.build()
    
    # Townhouse 05 & 06 — Residential Cottages
    th5 = TownhouseBuilder("Cottage_East", (22.0, -22.0, 2.0), -40.0, (6.5, 5.2, 3.0),
                           mat_stucco_rose, mat_timber, mat_roof_terra, mat_stone, collection=coll_bldg)
    th5.build()
    
    th6 = TownhouseBuilder("Cottage_NorthHill", (35.0, 5.0, 6.0), 10.0, (6.8, 5.5, 3.0),
                           mat_stucco_cream, mat_timber, mat_roof_slate, mat_stone, collection=coll_bldg)
    th6.build()
    
    # Step 5: Infrastructure & Props
    print("[3/6] Generating Bridge, Water Wheel & Street Furniture...")
    BridgeBuilder.build_stone_arch_bridge(location=(0.0, 15.0, -0.5), span=14.0, width=5.0, height=3.2,
                                         stone_mat=mat_stone, collection=coll_props)
    PropGenerator.create_water_wheel(location=(-18.0, 8.5, -0.5), radius=2.25, timber_mat=mat_timber, collection=coll_props)
    
    # Lampposts along plaza & paths
    lamp_locations = [
        Vector((3.0, -14.0, 0.0)), Vector((10.0, -8.0, 0.5)), Vector((-5.0, -7.0, 0.0)),
        Vector((0.0, 11.5, 2.8)), Vector((16.0, 6.0, 3.2)), Vector((-16.0, -14.0, 4.0))
    ]
    for lp in lamp_locations:
        PropGenerator.create_lamppost(lp, mat_timber, mat_lantern, collection=coll_props)
        
    # Carts & Barrels
    PropGenerator.create_market_cart((8.0, -12.0, 0.0), rot_z=0.4, timber_mat=mat_timber, collection=coll_props)
    PropGenerator.create_barrel_stack((-15.0, 15.0, -1.0), count=4, timber_mat=mat_timber, collection=coll_props)
    PropGenerator.create_barrel_stack((14.0, 7.0, 3.0), count=3, timber_mat=mat_timber, collection=coll_props)
    
    # Step 6: Lush Long Grass & Vegetation System
    print("[4/6] Instancing Dense Long Grass Fields & Wildflowers...")
    veg_engine = VegetationEngine(terrain_gen, collection=coll_veg)
    veg_engine.scatter_long_grass(mat_grass, total_clusters=2800)
    veg_engine.scatter_flowers(mat_lantern, count=350)
    
    # Background Cloud Trees on hills
    tree_locs = [
        (Vector((-45.0, 35.0, 8.0)), 1.3),
        (Vector((48.0, 38.0, 10.0)), 1.4),
        (Vector((-50.0, -35.0, 12.0)), 1.2),
        (Vector((52.0, -30.0, 14.0)), 1.5),
        (Vector((0.0, 55.0, 15.0)), 1.6),
    ]
    for t_loc, t_scale in tree_locs:
        veg_engine.create_cloud_tree(t_loc, scale=t_scale, timber_mat=mat_timber, foliage_mat=mat_foliage)
        
    # Step 7: Lighting, Camera & Save Scene
    print("[5/6] Setting up Lighting Rig & Hero Camera...")
    setup_lighting_and_atmosphere()
    setup_camera()
    
    blend_filepath = "european_anime_town.blend"
    print(f"[6/6] Saving Blender File to {blend_filepath}...")
    bpy.ops.wm.save_as_mainfile(filepath=blend_filepath)
    
    print("==================================================")
    print("PROCEDURAL SCENE GENERATION COMPLETE!")
    print(f"File exported successfully: {blend_filepath}")
    print("==================================================")

if __name__ == "__main__":
    build_european_anime_town()
