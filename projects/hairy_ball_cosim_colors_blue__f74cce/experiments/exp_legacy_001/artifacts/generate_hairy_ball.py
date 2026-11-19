"""
Cosmic Hairy Ball Generator - Blender 5.0 Compatible Python Script
Procedurally generates an organic core sphere with micro-pores, dual-layer cosmic fur tendrils,
glowing fiber-optic tip bulbs, floating cosmic orbital crystals, multi-stop cyan-pink hair materials,
and cinematic lighting rig.
"""

import bpy
import bmesh
import math
import random
import time
from mathutils import Vector, Matrix, Euler, Quaternion


# ==========================================
# 1. SCENE CLEANUP & HELPER UTILITIES
# ==========================================

def clear_scene():
    """Removes all objects, meshes, materials, textures, and curves to start fresh."""
    if bpy.context.active_object and bpy.context.active_object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)

    for collection in [bpy.data.meshes, bpy.data.curves, bpy.data.materials, bpy.data.textures, bpy.data.lights, bpy.data.cameras]:
        for block in collection:
            if block.users == 0:
                collection.remove(block)


def ensure_object_mode():
    """Ensures Blender is currently in OBJECT mode."""
    if bpy.context.active_object and bpy.context.active_object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')


def select_active(obj):
    """Deselects all objects, selects target obj, and sets it as active."""
    ensure_object_mode()
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def apply_transforms(obj, location=False, rotation=True, scale=True):
    """Applies rotation and scale transforms to freeze matrix calculations."""
    select_active(obj)
    bpy.ops.object.transform_apply(location=location, rotation=rotation, scale=scale)


# ==========================================
# 2. MATHEMATICAL & VECTOR FIELD ENGINE
# ==========================================

class VectorFieldEngine:
    """Procedural math engine providing coherent 3D noise, curl vector fields, and spherical distributions."""

    @staticmethod
    def noise_3d(p: Vector, scale: float = 1.0) -> float:
        """Computes multi-harmonic trigonometric 3D noise in range [-1.0, 1.0]."""
        x, y, z = p.x * scale, p.y * scale, p.z * scale
        val = (
            math.sin(1.3 * x + 0.7 * y) +
            math.sin(1.7 * y + 1.1 * z) +
            math.sin(2.1 * z + 1.5 * x) +
            math.cos(0.8 * x + 2.3 * z) +
            0.5 * math.sin(3.5 * x - 2.1 * y + 1.8 * z)
        )
        return val / 4.5

    @staticmethod
    def curl_noise(p: Vector, scale: float = 0.8) -> Vector:
        """Calculates 3D curl velocity field for swirling cosmic hair motion."""
        eps = 0.01

        nx1 = VectorFieldEngine.noise_3d(p + Vector((eps, 0, 0)), scale)
        nx2 = VectorFieldEngine.noise_3d(p - Vector((eps, 0, 0)), scale)
        ny1 = VectorFieldEngine.noise_3d(p + Vector((0, eps, 0)), scale)
        ny2 = VectorFieldEngine.noise_3d(p - Vector((0, eps, 0)), scale)
        nz1 = VectorFieldEngine.noise_3d(p + Vector((0, 0, eps)), scale)
        nz2 = VectorFieldEngine.noise_3d(p - Vector((0, 0, eps)), scale)

        grad_x = (nx1 - nx2) / (2 * eps)
        grad_y = (ny1 - ny2) / (2 * eps)
        grad_z = (nz1 - nz2) / (2 * eps)

        curl_v = Vector((
            grad_y - grad_z,
            grad_z - grad_x,
            grad_x - grad_y
        ))
        if curl_v.length > 0.0001:
            return curl_v.normalized()
        return Vector((0, 0, 1))

    @staticmethod
    def fibonacci_sphere(count: int, radius: float) -> list:
        """Generates uniformly distributed points across a sphere surface using Golden Ratio mapping."""
        points = []
        phi = math.pi * (1.0 + math.sqrt(5.0))

        for i in range(count):
            y = 1.0 - (i / float(count - 1)) * 2.0
            radius_at_y = math.sqrt(max(0.0, 1.0 - y * y))
            theta = phi * i

            x = math.cos(theta) * radius_at_y
            z = math.sin(theta) * radius_at_y

            pos = Vector((x * radius, y * radius, z * radius))
            points.append(pos)

        return points


# ==========================================
# 3. CORE GEOMETRY BUILDER (BMESH)
# ==========================================

class CoreMeshBuilder:
    """Procedurally creates the central deformed organic sphere and follicle socket network using BMesh."""

    def __init__(self, radius: float = 1.8, subdivisions: int = 4):
        self.radius = radius
        self.subdivisions = subdivisions

    def build(self) -> bpy.types.Object:
        """Builds deformed icosphere mesh with embedded micro-pores using bmesh operations."""
        ensure_object_mode()
        mesh = bpy.data.meshes.new("Core_Sphere_Mesh")
        obj = bpy.data.objects.new("Core_Sphere", mesh)
        bpy.context.collection.objects.link(obj)

        bm = bmesh.new()

        # 1. Create base high-density icosphere
        bmesh.ops.create_icosphere(
            bm,
            subdivisions=self.subdivisions,
            radius=self.radius
        )
        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

        # 2. Deform core vertices using 3D noise field for organic topology
        for v in bm.verts:
            n = v.co.normalized()
            disp = VectorFieldEngine.noise_3d(v.co, scale=0.75) * 0.12
            v.co += n * disp

        # 3. Select random faces for follicle pore insets
        random.seed(101)
        pore_faces = [f for f in bm.faces if random.random() < 0.25]
        if pore_faces:
            bmesh.ops.inset_individual(
                bm,
                faces=pore_faces,
                thickness=0.035,
                depth=-0.025,
                use_even_offset=True
            )

        # 4. Smooth shading & normal recalculation
        for f in bm.faces:
            f.smooth = True

        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

        bm.to_mesh(mesh)
        bm.free()
        mesh.update()

        select_active(obj)
        bpy.ops.object.shade_smooth()

        return obj


# ==========================================
# 4. PROCEDURAL HAIR & STRAND SYSTEM ENGINE (BMESH HIGH PERFORMANCE)
# ==========================================

class ProceduralHairEngine:
    """Generates multi-layered cosmic hair strands directly using BMesh geometry for ultra-high performance."""

    def __init__(self, core_obj: bpy.types.Object):
        self.core_obj = core_obj

    def generate_strand_points(
        self,
        root_pos: Vector,
        length: float,
        num_points: int = 10,
        curl_factor: float = 0.35,
        swirl_factor: float = 0.25
    ) -> list:
        """Integrates 3D spatial points along strand trajectory using radial vector field, curl noise, and spiral math."""
        points = [root_pos.copy()]
        normal = root_pos.normalized()
        dt = length / float(num_points - 1)

        up = Vector((0, 0, 1)) if abs(normal.z) < 0.9 else Vector((1, 0, 0))
        tangent = normal.cross(up).normalized()
        bitangent = normal.cross(tangent).normalized()

        current_p = root_pos.copy()

        for k in range(1, num_points):
            t = k / float(num_points - 1)

            vec_normal = normal.copy()
            vec_curl = VectorFieldEngine.curl_noise(current_p, scale=0.6)

            spiral_angle = t * math.pi * 3.0
            vec_spiral = (math.cos(spiral_angle) * tangent + math.sin(spiral_angle) * bitangent)
            vec_gravity = Vector((0, 0, -0.12 * t))

            dir_vec = (
                0.65 * vec_normal +
                curl_factor * vec_curl +
                swirl_factor * vec_spiral +
                vec_gravity
            ).normalized()

            current_p = current_p + dir_vec * dt
            points.append(current_p.copy())

        return points

    def build_hair_layer_bmesh(
        self,
        layer_name: str,
        roots: list,
        length_range: tuple,
        num_points: int,
        base_radius: float,
        curl_factor: float,
        swirl_factor: float,
        sides: int = 5
    ) -> tuple:
        """Constructs high-density hair tube meshes directly inside a single BMesh datablock."""
        ensure_object_mode()
        mesh = bpy.data.meshes.new(layer_name + "_Mesh")
        hair_obj = bpy.data.objects.new(layer_name, mesh)
        bpy.context.collection.objects.link(hair_obj)

        bm = bmesh.new()

        strand_tips = []
        strand_tip_radii = []

        for root in roots:
            strand_len = random.uniform(length_range[0], length_range[1])
            pts = self.generate_strand_points(root, strand_len, num_points, curl_factor, swirl_factor)

            strand_tips.append(pts[-1].copy())
            strand_tip_radii.append(base_radius * 0.15)

            # Build tube geometry along points
            ring_verts = []

            for k, p in enumerate(pts):
                t = k / float(len(pts) - 1)
                # Taper radius profile: root full -> mid slight swell -> tip taper
                if t < 0.2:
                    r = base_radius * (1.0 + t * 0.5)
                else:
                    r = base_radius * (1.1 - 1.05 * (t - 0.2) / 0.8)
                r = max(0.001, r)

                # Compute tangent vector
                if k < len(pts) - 1:
                    tangent = (pts[k+1] - p).normalized()
                else:
                    tangent = (p - pts[k-1]).normalized()

                up = Vector((0, 0, 1)) if abs(tangent.z) < 0.9 else Vector((1, 0, 0))
                u = tangent.cross(up).normalized()
                v = tangent.cross(u).normalized()

                # Generate circle vertices at this node ring
                current_ring = []
                for s in range(sides):
                    angle = (2.0 * math.pi * s) / sides
                    offset = r * (math.cos(angle) * u + math.sin(angle) * v)
                    vert = bm.verts.new(p + offset)
                    current_ring.append(vert)

                ring_verts.append(current_ring)

            # Create faces connecting rings along the strand
            for k in range(len(pts) - 1):
                r1 = ring_verts[k]
                r2 = ring_verts[k+1]
                for s in range(sides):
                    s_next = (s + 1) % sides
                    v1 = r1[s]
                    v2 = r1[s_next]
                    v3 = r2[s_next]
                    v4 = r2[s]
                    face = bm.faces.new((v1, v2, v3, v4))
                    face.smooth = True

            # Add tip cap face
            tip_face = bm.faces.new(ring_verts[-1][::-1])
            tip_face.smooth = True

        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

        bm.to_mesh(mesh)
        bm.free()
        mesh.update()

        select_active(hair_obj)
        bpy.ops.object.shade_smooth()

        return hair_obj, strand_tips, strand_tip_radii

    def create_glowing_tip_bulbs(self, tips: list, radii: list, ratio: float = 0.40) -> bpy.types.Object:
        """Instantiates glowing fiber-optic tip bulbs on a fraction of strand tips using BMesh."""
        ensure_object_mode()
        mesh = bpy.data.meshes.new("GlowingTipBulbs_Mesh")
        obj = bpy.data.objects.new("GlowingTipBulbs", mesh)
        bpy.context.collection.objects.link(obj)

        bm = bmesh.new()

        random.seed(202)
        chosen_indices = [i for i in range(len(tips)) if random.random() < ratio]

        for idx in chosen_indices:
            p = tips[idx]
            r = max(0.025, radii[idx] * 4.0)

            bmesh.ops.create_icosphere(
                bm,
                subdivisions=1,
                radius=r,
                matrix=Matrix.Translation(p)
            )

        for f in bm.faces:
            f.smooth = True

        bm.to_mesh(mesh)
        bm.free()
        mesh.update()

        select_active(obj)
        bpy.ops.object.shade_smooth()

        return obj


# ==========================================
# 5. COSMIC ORBITAL DUST BUILDER
# ==========================================

class CosmicOrbitalDustBuilder:
    """Generates orbiting cosmic crystals and glowing stardust particles around the central hairy ball."""

    @staticmethod
    def build_orbital_halo(count: int = 150, min_radius: float = 3.2, max_radius: float = 5.8) -> tuple:
        """Builds floating geometric crystals (dodecahedrons) and stardust spheres using BMesh."""
        ensure_object_mode()

        c_mesh = bpy.data.meshes.new("CosmicCrystals_Mesh")
        c_obj = bpy.data.objects.new("CosmicCrystals", c_mesh)
        bpy.context.collection.objects.link(c_obj)

        s_mesh = bpy.data.meshes.new("CosmicStardust_Mesh")
        s_obj = bpy.data.objects.new("CosmicStardust", s_mesh)
        bpy.context.collection.objects.link(s_obj)

        bm_c = bmesh.new()
        bm_s = bmesh.new()

        random.seed(303)

        for _ in range(count):
            r = random.uniform(min_radius, max_radius)
            theta = random.uniform(0, 2.0 * math.pi)
            phi = math.acos(random.uniform(-1.0, 1.0))

            x = r * math.sin(phi) * math.cos(theta)
            y = r * math.sin(phi) * math.sin(theta)
            z = r * math.cos(phi)

            pos = Vector((x, y, z))
            rot = Euler((
                random.uniform(0, math.pi),
                random.uniform(0, math.pi),
                random.uniform(0, 2 * math.pi)
            )).to_matrix().to_4x4()

            scale_val = random.uniform(0.04, 0.14)
            scale_mat = Matrix.Scale(scale_val, 4)
            transform_mat = Matrix.Translation(pos) @ rot @ scale_mat

            if random.random() < 0.55:
                bmesh.ops.create_ico_sphere(
                    bm_c,
                    subdivisions=1,
                    radius=1.0,
                    matrix=transform_mat
                )
            else:
                bmesh.ops.create_icosphere(
                    bm_s,
                    subdivisions=1,
                    radius=0.7,
                    matrix=transform_mat
                )

        bm_c.to_mesh(c_mesh)
        bm_c.free()
        c_mesh.update()

        bm_s.to_mesh(s_mesh)
        bm_s.free()
        s_mesh.update()

        select_active(c_obj)
        bpy.ops.object.shade_flat()

        select_active(s_obj)
        bpy.ops.object.shade_smooth()

        return c_obj, s_obj


# ==========================================
# 6. EXHAUSTIVE MATERIAL NODE FACTORY (BLENDER 5.0)
# ==========================================

class CosmicMaterialFactory:
    """Constructs multi-node procedural material graphs compatible with Blender 5.0."""

    @staticmethod
    def create_cosmic_hair_material(name: str = "Mat_CosmicHair") -> bpy.types.Material:
        """Generates multi-stop cyan, electric blue, magenta, and hot pink gradient hair material."""
        mat = bpy.data.materials.new(name)
        tree = mat.node_tree
        tree.nodes.clear()

        output_node = tree.nodes.new("ShaderNodeOutputMaterial")
        principled = tree.nodes.new("ShaderNodeBsdfPrincipled")
        output_node.location = (800, 0)
        principled.location = (400, 0)

        tex_coord = tree.nodes.new("ShaderNodeTexCoord")
        tex_coord.location = (-800, 0)

        noise_tex = tree.nodes.new("ShaderNodeNoiseTexture")
        noise_tex.inputs["Scale"].default_value = 3.5
        noise_tex.inputs["Detail"].default_value = 2.0
        noise_tex.location = (-600, -200)

        mapping = tree.nodes.new("ShaderNodeMapping")
        mapping.location = (-600, 100)

        tree.links.new(tex_coord.outputs["Generated"], mapping.inputs["Vector"])
        tree.links.new(mapping.outputs["Vector"], noise_tex.inputs["Vector"])

        ramp_color = tree.nodes.new("ShaderNodeValToRGB")
        ramp_color.location = (-250, 200)
        ramp_color.color_ramp.interpolation = 'EASE'

        elements = ramp_color.color_ramp.elements
        elements[0].position = 0.00
        elements[0].color = (0.02, 0.01, 0.08, 1.0)  # Deep Cosmic Indigo

        el_blue = elements.new(0.25)
        el_blue.color = (0.03, 0.20, 0.85, 1.0)       # Electric Royal Blue

        el_cyan = elements.new(0.50)
        el_cyan.color = (0.00, 0.85, 0.95, 1.0)       # Neon Cyan / Turquoise

        el_magenta = elements.new(0.75)
        el_magenta.color = (0.95, 0.05, 0.55, 1.0)    # Vibrant Magenta

        elements[1].position = 1.00
        elements[1].color = (1.00, 0.40, 0.85, 1.0)   # Cotton-Candy Hot Pink

        tree.links.new(mapping.outputs["Vector"], ramp_color.inputs["Fac"])

        ramp_emission = tree.nodes.new("ShaderNodeValToRGB")
        ramp_emission.location = (-250, -150)
        ramp_emission.color_ramp.elements[0].position = 0.65
        ramp_emission.color_ramp.elements[0].color = (0, 0, 0, 1)
        ramp_emission.color_ramp.elements[1].position = 1.00
        ramp_emission.color_ramp.elements[1].color = (1, 1, 1, 1)

        tree.links.new(mapping.outputs["Vector"], ramp_emission.inputs["Fac"])

        math_emit = tree.nodes.new("ShaderNodeMath")
        math_emit.operation = 'MULTIPLY'
        math_emit.inputs[1].default_value = 5.5
        math_emit.location = (100, -250)

        tree.links.new(ramp_emission.outputs["Color"], math_emit.inputs[0])

        tree.links.new(ramp_color.outputs["Color"], principled.inputs["Base Color"])
        tree.links.new(ramp_color.outputs["Color"], principled.inputs["Emission Color"])
        tree.links.new(math_emit.outputs["Value"], principled.inputs["Emission Strength"])

        principled.inputs["Metallic"].default_value = 0.15
        principled.inputs["Roughness"].default_value = 0.35
        principled.inputs["Subsurface Weight"].default_value = 0.30
        principled.inputs["Subsurface Radius"].default_value = (0.8, 0.2, 0.6)
        principled.inputs["Sheen Weight"].default_value = 0.85
        principled.inputs["Sheen Tint"].default_value = (1.0, 0.2, 0.7, 1.0)
        principled.inputs["Coat Weight"].default_value = 0.40

        tree.links.new(principled.outputs["BSDF"], output_node.inputs["Surface"])

        return mat

    @staticmethod
    def create_core_surface_material(name: str = "Mat_CoreSurface") -> bpy.types.Material:
        """Generates deep cosmic surface shader with Voronoi glowing veins and micro-bump topology."""
        mat = bpy.data.materials.new(name)
        tree = mat.node_tree
        tree.nodes.clear()

        output_node = tree.nodes.new("ShaderNodeOutputMaterial")
        principled = tree.nodes.new("ShaderNodeBsdfPrincipled")
        output_node.location = (600, 0)
        principled.location = (200, 0)

        tex_coord = tree.nodes.new("ShaderNodeTexCoord")
        voronoi = tree.nodes.new("ShaderNodeTexVoronoi")
        voronoi.inputs["Scale"].default_value = 8.0
        voronoi.location = (-400, 0)

        ramp_v = tree.nodes.new("ShaderNodeValToRGB")
        ramp_v.location = (-150, 100)
        ramp_v.color_ramp.elements[0].position = 0.0
        ramp_v.color_ramp.elements[0].color = (0.01, 0.015, 0.05, 1.0) # Deep Navy
        ramp_v.color_ramp.elements[1].position = 0.85
        ramp_v.color_ramp.elements[1].color = (0.0, 0.80, 0.95, 1.0)  # Glowing Cyan

        bump = tree.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.25
        bump.location = (-150, -200)

        tree.links.new(tex_coord.outputs["Object"], voronoi.inputs["Vector"])
        tree.links.new(voronoi.outputs["Distance"], ramp_v.inputs["Fac"])
        tree.links.new(voronoi.outputs["Distance"], bump.inputs["Height"])

        tree.links.new(ramp_v.outputs["Color"], principled.inputs["Base Color"])
        tree.links.new(bump.outputs["Normal"], principled.inputs["Normal"])

        principled.inputs["Metallic"].default_value = 0.20
        principled.inputs["Roughness"].default_value = 0.50

        tree.links.new(principled.outputs["BSDF"], output_node.inputs["Surface"])

        return mat

    @staticmethod
    def create_glowing_bulb_material(name: str = "Mat_GlowingBulb") -> bpy.types.Material:
        """Generates intense glowing fiber-optic tip bulb material."""
        mat = bpy.data.materials.new(name)
        tree = mat.node_tree
        tree.nodes.clear()

        output_node = tree.nodes.new("ShaderNodeOutputMaterial")
        principled = tree.nodes.new("ShaderNodeBsdfPrincipled")
        output_node.location = (400, 0)
        principled.location = (0, 0)

        principled.inputs["Base Color"].default_value = (1.0, 0.1, 0.65, 1.0)
        principled.inputs["Emission Color"].default_value = (1.0, 0.25, 0.85, 1.0)
        principled.inputs["Emission Strength"].default_value = 16.0
        principled.inputs["Roughness"].default_value = 0.10

        tree.links.new(principled.outputs["BSDF"], output_node.inputs["Surface"])

        return mat

    @staticmethod
    def create_cosmic_crystal_material(name: str = "Mat_CosmicCrystal") -> bpy.types.Material:
        """Generates metallic iridescent refractive crystal shader for orbital space dust."""
        mat = bpy.data.materials.new(name)
        tree = mat.node_tree
        tree.nodes.clear()

        output_node = tree.nodes.new("ShaderNodeOutputMaterial")
        principled = tree.nodes.new("ShaderNodeBsdfPrincipled")
        output_node.location = (400, 0)
        principled.location = (0, 0)

        principled.inputs["Base Color"].default_value = (0.2, 0.85, 1.0, 1.0)
        principled.inputs["Metallic"].default_value = 0.88
        principled.inputs["Roughness"].default_value = 0.12
        principled.inputs["IOR"].default_value = 1.45
        principled.inputs["Emission Color"].default_value = (0.0, 0.70, 0.95, 1.0)
        principled.inputs["Emission Strength"].default_value = 3.5

        tree.links.new(principled.outputs["BSDF"], output_node.inputs["Surface"])

        return mat


def assign_material(obj: bpy.types.Object, mat: bpy.types.Material):
    """Assigns material to object target."""
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)


# ==========================================
# 7. CINEMATIC LIGHTING & ATMOSPHERE RIG
# ==========================================

class SceneLightingAndCameraManager:
    """Sets up multi-key cosmic lighting rig, atmosphere, and camera framing."""

    @staticmethod
    def setup_lighting_rig():
        """Creates Sun/Spot Key (Cyan-Blue), Area Rim (Hot Pink), Area Fill (Soft Cyan), and Point Rim (Violet)."""
        ensure_object_mode()

        key_data = bpy.data.lights.new(name="Key_CyanSun", type='SUN')
        key_data.color = (0.15, 0.60, 1.0)
        key_data.energy = 10.0
        key_obj = bpy.data.objects.new("Key_CyanSun", key_data)
        bpy.context.collection.objects.link(key_obj)
        key_obj.location = Vector((5.5, -4.5, 6.0))
        key_obj.rotation_euler = Euler((math.radians(35), math.radians(20), math.radians(-25)))

        rim_data = bpy.data.lights.new(name="Rim_HotPinkArea", type='AREA')
        rim_data.shape = 'DISK'
        rim_data.size = 3.5
        rim_data.color = (1.0, 0.05, 0.65)
        rim_data.energy = 2200.0
        rim_obj = bpy.data.objects.new("Rim_HotPinkArea", rim_data)
        bpy.context.collection.objects.link(rim_obj)
        rim_obj.location = Vector((-5.0, 5.5, 3.5))
        rim_obj.rotation_euler = Euler((math.radians(115), math.radians(-30), math.radians(135)))

        vrim_data = bpy.data.lights.new(name="Rim_VioletPoint", type='POINT')
        vrim_data.color = (0.55, 0.10, 1.0)
        vrim_data.energy = 1600.0
        vrim_obj = bpy.data.objects.new("Rim_VioletPoint", vrim_data)
        bpy.context.collection.objects.link(vrim_obj)
        vrim_obj.location = Vector((0.0, -6.5, -3.2))

        fill_data = bpy.data.lights.new(name="Fill_SoftCyanArea", type='AREA')
        fill_data.shape = 'RECTANGLE'
        fill_data.size_x = 4.5
        fill_data.size_y = 4.5
        fill_data.color = (0.30, 0.85, 1.0)
        fill_data.energy = 550.0
        fill_obj = bpy.data.objects.new("Fill_SoftCyanArea", fill_data)
        bpy.context.collection.objects.link(fill_obj)
        fill_obj.location = Vector((2.5, -5.5, 1.2))
        fill_obj.rotation_euler = Euler((math.radians(70), math.radians(0), math.radians(25)))

    @staticmethod
    def setup_world_and_atmosphere():
        """Configures deep indigo cosmic world space environment."""
        world = bpy.context.scene.world
        if not world:
            world = bpy.data.worlds.new("CosmicWorld")
            bpy.context.scene.world = world

        world_tree = world.node_tree
        world_tree.nodes.clear()

        output_node = world_tree.nodes.new("ShaderNodeOutputWorld")
        background_node = world_tree.nodes.new("ShaderNodeBackground")

        background_node.inputs["Color"].default_value = (0.003, 0.004, 0.015, 1.0)
        background_node.inputs["Strength"].default_value = 0.30

        world_tree.links.new(background_node.outputs["Background"], output_node.inputs["Surface"])

    @staticmethod
    def setup_camera(target_obj: bpy.types.Object) -> bpy.types.Object:
        """Positions telephoto camera framing the hero cosmic hairy ball with depth of field."""
        cam_data = bpy.data.cameras.new("HeroCamera")
        cam_data.lens = 85.0
        cam_data.dof.use_dof = True
        cam_data.dof.focus_object = target_obj
        cam_data.dof.aperture_fstop = 2.8

        cam_obj = bpy.data.objects.new("HeroCamera", cam_data)
        bpy.context.collection.objects.link(cam_obj)

        cam_obj.location = Vector((7.2, -8.2, 4.5))

        direction = Vector((0.0, 0.0, 0.2)) - cam_obj.location
        rot_quat = direction.to_track_quat('-Z', 'Y')
        cam_obj.rotation_euler = rot_quat.to_euler()

        bpy.context.scene.camera = cam_obj
        return cam_obj


# ==========================================
# 8. MASTER SCENE ASSEMBLY & EXECUTION
# ==========================================

def build_cosmic_hairy_ball_scene():
    """Master pipeline executing full scene creation, material assignment, lighting rig, and export."""
    t0 = time.time()
    print("=" * 60)
    print("Starting Cosmic Hairy Ball Procedural Generation Pipeline...")
    print("=" * 60)

    # 1. Clear existing scene data
    clear_scene()

    # 2. Construct materials via factory
    print("[1/6] Generating Blender 5.0 Material Node Graphs...")
    mat_hair = CosmicMaterialFactory.create_cosmic_hair_material("Mat_CosmicHair")
    mat_core = CosmicMaterialFactory.create_core_surface_material("Mat_CoreSurface")
    mat_bulb = CosmicMaterialFactory.create_glowing_bulb_material("Mat_GlowingBulb")
    mat_crystal = CosmicMaterialFactory.create_cosmic_crystal_material("Mat_CosmicCrystal")

    # 3. Build central organic core sphere
    print("[2/6] Generating Central Deformed Core Sphere with Micro-Pores...")
    core_builder = CoreMeshBuilder(radius=1.8, subdivisions=4)
    core_obj = core_builder.build()
    assign_material(core_obj, mat_core)

    # 4. Generate Hair Strand System via High-Performance BMesh
    print("[3/6] Generating Dual-Layer Cosmic Fur System (Under-Fur & Tendrils)...")
    hair_engine = ProceduralHairEngine(core_obj)

    # Layer A: Under-Fur Coat (1200 dense short strands)
    under_roots = VectorFieldEngine.fibonacci_sphere(count=1200, radius=1.8)
    under_obj, _, _ = hair_engine.build_hair_layer_bmesh(
        layer_name="CosmicUnderFur",
        roots=under_roots,
        length_range=(0.4, 0.7),
        num_points=8,
        base_radius=0.016,
        curl_factor=0.45,
        swirl_factor=0.35,
        sides=4
    )
    assign_material(under_obj, mat_hair)

    # Layer B: Primary Extended Tendrils (850 sweeping long tendrils)
    primary_roots = VectorFieldEngine.fibonacci_sphere(count=850, radius=1.8)
    primary_obj, strand_tips, strand_radii = hair_engine.build_hair_layer_bmesh(
        layer_name="CosmicPrimaryTendrils",
        roots=primary_roots,
        length_range=(1.8, 2.5),
        num_points=12,
        base_radius=0.026,
        curl_factor=0.30,
        swirl_factor=0.22,
        sides=5
    )
    assign_material(primary_obj, mat_hair)

    # Layer C: Fiber-Optic Tip Bulbs
    print("[4/6] Instantiating Fiber-Optic Tip Emitters...")
    bulbs_obj = hair_engine.create_glowing_tip_bulbs(strand_tips, strand_radii, ratio=0.40)
    assign_material(bulbs_obj, mat_bulb)

    # 5. Build Cosmic Orbital Stardust & Crystals
    print("[5/6] Spawning Floating Orbital Crystals and Stardust Particles...")
    crystals_obj, stardust_obj = CosmicOrbitalDustBuilder.build_orbital_halo(
        count=180,
        min_radius=3.2,
        max_radius=5.8
    )
    assign_material(crystals_obj, mat_crystal)
    assign_material(stardust_obj, mat_bulb)

    # 6. Lighting, Atmosphere & Camera setup
    print("[6/6] Setting up Multi-Key Lighting Rig, Cosmic Atmosphere, and Hero Camera...")
    SceneLightingAndCameraManager.setup_lighting_rig()
    SceneLightingAndCameraManager.setup_world_and_atmosphere()
    SceneLightingAndCameraManager.setup_camera(core_obj)

    # 7. Save production file
    output_filename = "hairy_ball_cosmic.blend"
    print(f"Exporting final scene to '{output_filename}'...")
    bpy.ops.wm.save_as_mainfile(filepath=output_filename)
    t1 = time.time()
    print("=" * 60)
    print(f"Cosmic Hairy Ball Procedural Generation Complete in {t1 - t0:.2f} seconds!")
    print("=" * 60)


if __name__ == "__main__":
    build_cosmic_hairy_ball_scene()
