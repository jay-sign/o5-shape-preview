import bpy
import bmesh
import math
from mathutils import Vector, Matrix

def make_anime_cumulonimbus(name="Hero_Cumulonimbus_Nyudogumo", center=(220.0, 750.0, 160.0), scale=(1.0, 1.0, 1.0)):
    """
    Creates a majestic Makoto Shinkai style towering Cumulonimbus cloud.
    Constructed with hundreds of nested cauliflower billows, high-resolution smooth topology,
    and multi-frequency fractal displacement.
    """
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm = bmesh.new()

    # Generate a hierarchical convective cloud tower:
    # 1. Base foundation puffs along horizon (Z = 0 to 60m, broad base)
    # 2. Main vertical convective core (Z = 60 to 220m, tapering column with bulging lobes)
    # 3. Massive cauliflower crown / anvil head (Z = 200 to 360m, billowing outwards and upwards)
    # 4. Dense micro-lobes on sunlit contours (right and top)

    billow_specs = []
    
    # 1. Base Horizon Foundation (Y spans -100 to +150, X spans -180 to +220)
    for bx in range(-5, 6):
        x = bx * 32.0 + random.uniform(-10, 10)
        y = random.uniform(-30, 40)
        z = random.uniform(5, 35)
        rad = random.uniform(28, 45)
        billow_specs.append(((x, y, z), rad))

    # 2. Convective Mid-Body Column (X centered around +20, Z from 50 to 200)
    for tz in range(3, 12):
        z = tz * 18.0
        core_rad = 48.0 - (tz - 6) * 1.5
        # Core
        billow_specs.append(((random.uniform(-10, 25), random.uniform(-15, 15), z), core_rad))
        # Side bulges
        for ang in [0, 45, 90, 135, 180, 225, 270, 315]:
            rad_ang = math.radians(ang)
            dist = core_rad * 0.75
            bx = math.cos(rad_ang) * dist + random.uniform(-8, 8)
            by = math.sin(rad_ang) * dist + random.uniform(-8, 8)
            bz = z + random.uniform(-8, 8)
            b_rad = random.uniform(22, 34)
            billow_specs.append(((bx, by, bz), b_rad))

    # 3. Monumental Cauliflower Anvil Top (Z from 200 to 360)
    crown_levels = [
        (220, 55.0, 8),
        (255, 62.0, 10),
        (290, 58.0, 10),
        (325, 48.0, 8),
        (355, 35.0, 6),
        (375, 22.0, 3)
    ]
    for cz, spread, num_lobes in crown_levels:
        # Central dome
        billow_specs.append(((random.uniform(-5, 15), random.uniform(-10, 10), cz), spread * 0.8))
        for li in range(num_lobes):
            ang = li * (2.0 * math.pi / num_lobes) + random.uniform(-0.2, 0.2)
            dist = spread * random.uniform(0.6, 0.95)
            lx = math.cos(ang) * dist + random.uniform(-10, 10)
            ly = math.sin(ang) * dist * 0.8 + random.uniform(-10, 10)
            lz = cz + random.uniform(-10, 12)
            l_rad = random.uniform(25, 38)
            billow_specs.append(((lx, ly, lz), l_rad))

    # 4. Dense Micro Cauliflower Puffs along sunlit crest (right and top faces)
    for _ in range(60):
        # Biased towards positive X (sunlit right) and positive Z (top)
        px = random.uniform(-30, 85)
        py = random.uniform(-40, 40)
        pz = random.uniform(120, 380)
        p_rad = random.uniform(14, 24)
        billow_specs.append(((px, py, pz), p_rad))

    print(f"Generating cloud mesh with {len(billow_specs)} procedural billows...")
    for (pos, rad) in billow_specs:
        bmesh.ops.create_uvsphere(
            bm,
            u_segments=14,
            v_segments=10,
            radius=rad,
            matrix=Matrix.Translation(Vector(pos))
        )

    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.scale = scale
    for poly in mesh.polygons:
        poly.use_smooth = True

    # Multi-frequency Displacement
    tex_macro = bpy.data.textures.new(name=f"{name}_MacroNoise", type='CLOUDS')
    tex_macro.noise_scale = 0.45
    tex_macro.noise_depth = 2

    tex_micro = bpy.data.textures.new(name=f"{name}_MicroNoise", type='VORONOI')
    tex_micro.noise_scale = 0.25
    tex_micro.distance_metric = 'DISTANCE'

    mod_disp1 = obj.modifiers.new(name="MacroBillow", type='DISPLACE')
    mod_disp1.texture = tex_macro
    mod_disp1.strength = 8.0
    mod_disp1.mid_level = 0.5

    mod_disp2 = obj.modifiers.new(name="MicroCauliflower", type='DISPLACE')
    mod_disp2.texture = tex_micro
    mod_disp2.strength = 4.5
    mod_disp2.mid_level = 0.5

    return obj

print("Anime Cumulonimbus generator defined.")
