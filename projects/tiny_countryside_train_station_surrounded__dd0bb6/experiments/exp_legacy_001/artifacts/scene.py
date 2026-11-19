"""
Hana-Zaka Countryside Train Station (花坂駅)
Procedural 3D Environment Generator for Blender 5.0
Author: Senior Procedural Environment Artist & Art Director
Target: scene.blend
"""

import bpy
import bmesh
import math
import os
import random
from mathutils import Vector, Matrix, Euler
import shape_tools as st

# Ensure deterministic procedural generation
random.seed(42)

# ==============================================================================
# 1. MATHEMATICAL REASONING: TERRAIN ELEVATION & TRACK SPLINE
# ==============================================================================

def get_track_point(t):
    """
    Parametric clothoid-like S-curve for the railway track.
    t is along the track from y = -12.0 to y = 90.0.
    Returns Vector((x, y, z)) in world space.
    """
    y = t
    x = 0.38 + 0.046 * y + 0.0046 * (y ** 2) - 0.000024 * (y ** 3)
    z = get_terrain_z(x, y)
    return Vector((x, y, z))

def get_track_tangent(t, delta=0.1):
    p1 = get_track_point(t - delta)
    p2 = get_track_point(t + delta)
    tangent = (p2 - p1).normalized()
    normal = Vector((-tangent.y, tangent.x, 0.0)).normalized()
    return tangent, normal

def get_terrain_z(x, y):
    """
    SINGLE-SOURCE TERRAIN ELEVATION AUTHORITY.
    Every object, prop, tree, fence post, rail, and flower anchors to this function.
    """
    # 1. Station & Platform Footing Area (Flat baseline 0.0m)
    if -4.5 <= x <= -0.4 and -4.2 <= y <= 8.5:
        return 0.0

    # 2. Track center x at y
    track_x = 0.38 + 0.046 * y + 0.0046 * (y ** 2) - 0.000024 * (y ** 3)
    dist_track = abs(x - track_x)

    base_z = 0.0

    # Foreground Left Grassy Bank (gently framing the shot)
    if x < -1.5 and y < 0.5:
        base_z += 0.20 * math.exp(-((x + 3.2)**2) / 5.0) * math.exp(-((y + 3.0)**2) / 6.0)

    # Foreground Right Meadow (sloping gently towards the tracks)
    if x > 1.0 and y < 8.0:
        base_z += 0.08 + 0.03 * math.sin(x * 0.7) + 0.015 * math.cos(y * 0.5)

    # Midground Rolling Hills & Stepped Terraces (y >= 6.0) - Gentle anime rolling slopes
    if y >= 6.0:
        dy = y - 6.0
        hill_rise = 0.030 * dy + 0.00035 * (dy ** 2)
        step_wave = 0.20 * math.sin(dy * 0.30 + x * 0.10)
        undulation = 0.28 * math.sin(x * 0.08) * math.cos(dy * 0.10) + 0.10 * math.sin((x + dy) * 0.05)
        base_z += hill_rise + step_wave + undulation

    # Far Background Mountain Ridges (y >= 70.0) - Low distant mountain silhouette
    if y >= 70.0:
        my = y - 70.0
        r1 = 6.0 * math.exp(-((x - 25.0)**2) / 800.0) * (my / 40.0)
        r2 = 10.0 * math.exp(-((x + 30.0)**2) / 1000.0) * ((my + 10.0) / 40.0)
        r3 = 14.0 * (1.0 + 0.25 * math.sin(x * 0.03)) * (my / 60.0)
        base_z += min(r1 + r2 + r3, 24.0)

    # Track cutting excavation (flattens terrain directly under track)
    if dist_track < 2.0 and y < 50.0:
        factor = min(1.0, dist_track / 1.8)
        track_level = 0.0 + 0.020 * y + 0.00020 * (y ** 2)
        base_z = base_z * factor + track_level * (1.0 - factor)

    # Micro-variation for natural organic soil feel
    if not (-3.8 <= x <= -0.4 and -3.2 <= y <= 8.0):
        base_z += 0.012 * math.sin(x * 2.5 + y * 1.8) + 0.008 * math.cos(x * 4.5 - y * 3.0)

    return float(base_z)

# ==============================================================================
# 2. SIGNAGE TEXTURE GENERATION (PIL)
# ==============================================================================

def ensure_signage_textures():
    """Generates and verifies all Japanese signage and timetable textures."""
    os.makedirs('textures', exist_ok=True)
    from PIL import Image, ImageDraw, ImageFont

    win = os.environ.get('WINDIR', 'C:\\Windows')
    fdir = os.path.join(win, 'Fonts')

    def get_font(size, bold=False):
        names = ['msgothic.ttc', 'meiryo.ttc', 'yugothm.ttc', 'arialbd.ttf' if bold else 'arial.ttf']
        for fn in names:
            fp = os.path.join(fdir, fn)
            if os.path.exists(fp):
                try:
                    return ImageFont.truetype(fp, size)
                except Exception:
                    pass
        return ImageFont.load_default()

    font_kanji_huge = get_font(140, bold=True)
    font_kanji_large = get_font(90, bold=True)
    font_kanji_mid = get_font(48, bold=True)
    font_kanji_small = get_font(32, bold=False)
    font_kanji_tiny = get_font(20, bold=False)
    font_roman_large = get_font(72, bold=True)
    font_roman_mid = get_font(44, bold=True)
    font_roman_small = get_font(28, bold=False)

    # 1. Main Station Fascia Sign ("HANA-ZAKA / STATION")
    p_fascia = 'textures/station_fascia.png'
    w, h = 1024, 384
    img = Image.new('RGBA', (w, h), (244, 238, 224, 255))
    d = ImageDraw.Draw(img)
    for _ in range(400):
        y = random.randint(0, h-1)
        x1 = random.randint(0, w-200)
        x2 = x1 + random.randint(50, 300)
        shade = random.randint(215, 238)
        d.line([(x1, y), (x2, y)], fill=(shade, shade - 8, shade - 18, 120), width=1)
    d.rectangle([12, 12, w - 13, h - 13], outline=(55, 40, 30, 255), width=10)
    d.rectangle([24, 24, w - 25, h - 25], outline=(140, 105, 80, 255), width=4)
    d.text((w // 2, 130), 'HANA-ZAKA', fill=(35, 25, 20, 255), font=font_roman_large, anchor='mm')
    d.text((w // 2, 255), 'S T A T I O N', fill=(55, 40, 30, 255), font=font_roman_mid, anchor='mm')
    for x in [40, w - 40]:
        for y in [40, h - 40]:
            d.ellipse([x-6, y-6, x+6, y+6], fill=(70, 50, 40, 255))
            d.line([(x-5, y), (x+5, y)], fill=(30, 20, 15, 255), width=2)
    img.save(p_fascia)

    # 2. Platform Enamel Sign ("花坂駅 / はなざか / 上り | 下り")
    p_jnr = 'textures/platform_sign_jnr.png'
    w, h = 1024, 680
    img = Image.new('RGBA', (w, h), (248, 246, 238, 255))
    d = ImageDraw.Draw(img)
    d.rectangle([16, 16, w - 17, h - 17], outline=(30, 40, 50, 255), width=12)
    d.rectangle([30, 30, w - 31, h - 31], outline=(180, 190, 200, 255), width=2)
    d.text((w // 2, 180), '花坂駅', fill=(25, 30, 35, 255), font=font_kanji_huge, anchor='mm')
    d.text((w // 2, 330), 'はなざか', fill=(45, 50, 55, 255), font=font_kanji_large, anchor='mm')
    d.text((w // 2, 425), 'HANAZAKA', fill=(75, 80, 85, 255), font=font_roman_small, anchor='mm')
    d.line([(60, 475), (w - 60, 475)], fill=(120, 130, 140, 255), width=3)
    d.text((w // 4, 550), '← 上り (山手)', fill=(40, 50, 60, 255), font=font_kanji_mid, anchor='mm')
    d.text((3 * w // 4, 550), '下り (海浜) →', fill=(40, 50, 60, 255), font=font_kanji_mid, anchor='mm')

    rust_color_dark = (90, 35, 20, 255)
    rust_color_mid = (160, 65, 30, 255)
    for _ in range(40):
        rx = random.choice([random.randint(10, 50), random.randint(w - 50, w - 10), random.randint(20, w - 20)])
        ry = random.choice([random.randint(10, 50), random.randint(h - 50, h - 10), random.randint(20, h - 20)])
        rad = random.randint(8, 25)
        d.ellipse([rx - rad, ry - rad, rx + rad, ry + rad], fill=rust_color_mid)
        d.ellipse([rx - rad//2, ry - rad//2, rx + rad//2, ry + rad//2], fill=rust_color_dark)
    img.save(p_jnr)

    # 3. Secondary Platform Nameplate ("花坂")
    p_sign2 = 'textures/platform_sign_small.png'
    w, h = 512, 256
    img = Image.new('RGBA', (w, h), (245, 245, 240, 255))
    d = ImageDraw.Draw(img)
    d.rectangle([10, 10, w - 11, h - 11], outline=(40, 45, 50, 255), width=8)
    d.text((w // 2, 85), '花 坂', fill=(30, 35, 40, 255), font=font_kanji_large, anchor='mm')
    d.text((w // 2, 175), 'HANAZAKA', fill=(70, 75, 80, 255), font=font_roman_small, anchor='mm')
    img.save(p_sign2)

    # 4. Glazed Timetable Board (時刻表)
    p_tt = 'textures/timetable.png'
    w, h = 512, 768
    img = Image.new('RGBA', (w, h), (242, 235, 215, 255))
    d = ImageDraw.Draw(img)
    d.rectangle([16, 16, w - 17, 85], fill=(50, 60, 70, 255))
    d.text((w // 2, 50), '花坂駅 発車時刻表', fill=(255, 255, 255, 255), font=font_kanji_mid, anchor='mm')
    d.rectangle([16, 95, w // 2 - 4, 140], fill=(210, 205, 185, 255))
    d.rectangle([w // 2 + 4, 95, w - 17, 140], fill=(210, 205, 185, 255))
    d.text((w // 4, 118), '上り (山手)', fill=(40, 40, 40, 255), font=font_kanji_tiny, anchor='mm')
    d.text((3 * w // 4, 118), '下り (海浜)', fill=(40, 40, 40, 255), font=font_kanji_tiny, anchor='mm')
    hours = [6, 7, 8, 9, 11, 13, 15, 17, 18, 19, 21]
    times_up = ["08 42", "15 50", "22", "10", "45", "30", "12", "05 48", "32", "18", "02"]
    times_dn = ["25", "10 55", "38", "50", "20", "15", "40", "18", "05 52", "40", "28"]
    y_pos = 155
    for i, h_val in enumerate(hours):
        d.rectangle([18, y_pos, 75, y_pos + 42], fill=(225, 220, 200, 255), outline=(180, 175, 155, 255))
        d.text((46, y_pos + 21), f"{h_val:02d}", fill=(30, 30, 30, 255), font=font_roman_small, anchor='mm')
        d.text((w // 4 + 30, y_pos + 21), times_up[i], fill=(50, 50, 50, 255), font=font_roman_small, anchor='mm')
        d.text((3 * w // 4 + 10, y_pos + 21), times_dn[i], fill=(50, 50, 50, 255), font=font_roman_small, anchor='mm')
        d.line([(16, y_pos + 45), (w - 17, y_pos + 45)], fill=(190, 185, 165, 255), width=1)
        y_pos += 48
    d.rectangle([12, 12, w - 13, h - 13], outline=(70, 55, 45, 255), width=6)
    img.save(p_tt)

    # 5. Station Pillar Marker ("花坂駅")
    p_slat = 'textures/station_pillar_marker.png'
    w, h = 160, 640
    img = Image.new('RGBA', (w, h), (225, 215, 195, 255))
    d = ImageDraw.Draw(img)
    d.rectangle([6, 6, w - 7, h - 7], outline=(55, 45, 35, 255), width=4)
    for i, char in enumerate(['花', '坂', '駅']):
        d.text((w // 2, 140 + i * 160), char, fill=(35, 25, 15, 255), font=font_kanji_large, anchor='mm')
    img.save(p_slat)

    # 6. Municipal Sign ("通学定期発売所")
    p_muni = 'textures/municipal_sign.png'
    w, h = 160, 512
    img = Image.new('RGBA', (w, h), (235, 230, 215, 255))
    d = ImageDraw.Draw(img)
    d.rectangle([6, 6, w - 7, h - 7], outline=(40, 40, 40, 255), width=4)
    for i, char in enumerate(['通', '学', '定', '期']):
        d.text((w // 2, 80 + i * 110), char, fill=(30, 30, 30, 255), font=font_kanji_mid, anchor='mm')
    img.save(p_muni)

# ==============================================================================
# 3. RICH PROCEDURAL SHADER NETWORK BUILDERS
# ==============================================================================

def create_weathered_cedar_material():
    """Japanese cedar wood with rich warm grain, plank variation, and aged tone."""
    mat = bpy.data.materials.new(name="Mat_Cedar_Weathered")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex_coord = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (1.5, 1.5, 6.0)

    noise_grain = nodes.new('ShaderNodeTexNoise')
    noise_grain.inputs['Scale'].default_value = 16.0
    noise_grain.inputs['Detail'].default_value = 5.0
    noise_grain.inputs['Roughness'].default_value = 0.65

    ramp_wood = nodes.new('ShaderNodeValToRGB')
    ramp_wood.color_ramp.elements[0].position = 0.2
    ramp_wood.color_ramp.elements[0].color = (0.24, 0.16, 0.10, 1.0)
    ramp_wood.color_ramp.elements[1].position = 0.8
    ramp_wood.color_ramp.elements[1].color = (0.48, 0.36, 0.26, 1.0)

    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.25
    bump.inputs['Distance'].default_value = 0.04

    links.new(tex_coord.outputs['Object'], mapping.inputs['Vector'])
    links.new(mapping.outputs['Vector'], noise_grain.inputs['Vector'])
    links.new(noise_grain.outputs['Fac'], ramp_wood.inputs['Fac'])
    links.new(noise_grain.outputs['Fac'], bump.inputs['Height'])
    links.new(ramp_wood.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])

    bsdf.inputs['Roughness'].default_value = 0.75
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

def create_rusted_tin_roof_material():
    """Red-ochre corrugated sheet tin with ferric rust wash."""
    mat = bpy.data.materials.new(name="Mat_Rusted_Tin_Roof")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex_coord = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 12.0
    noise.inputs['Detail'].default_value = 6.0

    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (0.30, 0.08, 0.05, 1.0)
    ramp.color_ramp.elements[1].position = 0.75
    ramp.color_ramp.elements[1].color = (0.52, 0.18, 0.11, 1.0)

    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.25
    bump.inputs['Distance'].default_value = 0.02

    links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(noise.outputs['Fac'], bump.inputs['Height'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])

    bsdf.inputs['Roughness'].default_value = 0.58
    bsdf.inputs['Metallic'].default_value = 0.20
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

def create_image_sign_material(image_path, name="Mat_Sign_Image", roughness=0.25):
    """Creates a material using a high-res packed image texture with UV mapping."""
    mat = bpy.data.materials.new(name=name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex_img = nodes.new('ShaderNodeTexImage')

    abs_path = os.path.abspath(image_path)
    if os.path.exists(abs_path):
        img = bpy.data.images.load(abs_path)
        img.pack()
        tex_img.image = img

    bsdf.inputs['Roughness'].default_value = roughness
    bsdf.inputs['Specular IOR Level'].default_value = 0.5
    links.new(tex_img.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

def create_rail_steel_material():
    """Dual-zoned rail steel: polished crown top, rusted oxidised web/base."""
    mat = bpy.data.materials.new(name="Mat_Rail_Steel")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex_coord = nodes.new('ShaderNodeTexCoord')
    sep_xyz = nodes.new('ShaderNodeSeparateXYZ')

    ramp_crown = nodes.new('ShaderNodeValToRGB')
    ramp_crown.color_ramp.elements[0].position = 0.70
    ramp_crown.color_ramp.elements[0].color = (0.35, 0.16, 0.08, 1.0)
    ramp_crown.color_ramp.elements[1].position = 0.88
    ramp_crown.color_ramp.elements[1].color = (0.82, 0.85, 0.88, 1.0)

    links.new(tex_coord.outputs['Object'], sep_xyz.inputs['Vector'])
    links.new(sep_xyz.outputs['Z'], ramp_crown.inputs['Fac'])
    links.new(ramp_crown.outputs['Color'], bsdf.inputs['Base Color'])

    bsdf.inputs['Metallic'].default_value = 0.90
    bsdf.inputs['Roughness'].default_value = 0.25
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

def create_creosote_sleeper_material():
    """Dark weathered creosote timber for railway ties."""
    mat = bpy.data.materials.new(name="Mat_Creosote_Sleeper")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex_coord = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 18.0
    noise.inputs['Detail'].default_value = 5.0

    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = (0.14, 0.10, 0.08, 1.0)
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (0.30, 0.22, 0.16, 1.0)

    links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])

    bsdf.inputs['Roughness'].default_value = 0.82
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

def create_ballast_gravel_material():
    """Warm crushed basalt & sandy aggregate ballast gravel bed."""
    mat = bpy.data.materials.new(name="Mat_Ballast_Gravel")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex_coord = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 28.0
    noise.inputs['Detail'].default_value = 8.0

    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.20
    ramp.color_ramp.elements[0].color = (0.30, 0.26, 0.22, 1.0)
    ramp.color_ramp.elements[1].position = 0.80
    ramp.color_ramp.elements[1].color = (0.50, 0.44, 0.36, 1.0)

    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.40
    bump.inputs['Distance'].default_value = 0.03

    links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(noise.outputs['Fac'], bump.inputs['Height'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])

    bsdf.inputs['Roughness'].default_value = 0.88
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

def create_anime_meadow_material():
    """Lush saturated Studio Ghibli style anime meadow terrain shader."""
    mat = bpy.data.materials.new(name="Mat_Anime_Meadow")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex_coord = nodes.new('ShaderNodeTexCoord')

    noise_macro = nodes.new('ShaderNodeTexNoise')
    noise_macro.inputs['Scale'].default_value = 2.5
    noise_macro.inputs['Detail'].default_value = 4.0

    ramp_grass = nodes.new('ShaderNodeValToRGB')
    ramp_grass.color_ramp.elements[0].position = 0.25
    ramp_grass.color_ramp.elements[0].color = (0.12, 0.32, 0.06, 1.0)
    ramp_grass.color_ramp.elements[1].position = 0.75
    ramp_grass.color_ramp.elements[1].color = (0.35, 0.58, 0.12, 1.0)

    links.new(tex_coord.outputs['Object'], noise_macro.inputs['Vector'])
    links.new(noise_macro.outputs['Fac'], ramp_grass.inputs['Fac'])
    links.new(ramp_grass.outputs['Color'], bsdf.inputs['Base Color'])

    bsdf.inputs['Roughness'].default_value = 0.72
    bsdf.inputs['Subsurface Weight'].default_value = 0.25
    bsdf.inputs['Subsurface Radius'].default_value = (0.8, 1.0, 0.2)
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

def create_poppy_petal_material():
    """Saturated vermilion red poppy petal with warm translucent SSS."""
    mat = bpy.data.materials.new(name="Mat_Poppy_Petal")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.92, 0.10, 0.05, 1.0)
    bsdf.inputs['Subsurface Weight'].default_value = 0.70
    bsdf.inputs['Subsurface Radius'].default_value = (1.0, 0.3, 0.08)
    bsdf.inputs['Roughness'].default_value = 0.35
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

def create_daisy_petal_material():
    """Pure white daisy petals with delicate translucency."""
    mat = bpy.data.materials.new(name="Mat_Daisy_Petal")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.98, 0.98, 0.95, 1.0)
    bsdf.inputs['Subsurface Weight'].default_value = 0.50
    bsdf.inputs['Roughness'].default_value = 0.30
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

def create_flower_core_material(color=(0.98, 0.78, 0.10, 1.0)):
    """Cadmium yellow flower disc core."""
    mat = bpy.data.materials.new(name="Mat_Flower_Core")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = color
    bsdf.inputs['Roughness'].default_value = 0.55
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

def create_cornflower_petal_material():
    """Cobalt / ultramarine blue cornflower petals."""
    mat = bpy.data.materials.new(name="Mat_Cornflower_Petal")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.08, 0.30, 0.88, 1.0)
    bsdf.inputs['Subsurface Weight'].default_value = 0.55
    bsdf.inputs['Roughness'].default_value = 0.40
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

def create_calico_cat_material():
    """Procedural tri-color calico cat fur (white, ginger orange, charcoal black)."""
    mat = bpy.data.materials.new(name="Mat_Calico_Cat")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex_coord = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 6.0
    noise.inputs['Detail'].default_value = 3.0

    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.interpolation = 'CONSTANT'
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.95, 0.95, 0.94, 1.0)
    e1 = ramp.color_ramp.elements.new(0.48)
    e1.color = (0.88, 0.42, 0.10, 1.0)
    e2 = ramp.color_ramp.elements.new(0.72)
    e2.color = (0.08, 0.08, 0.09, 1.0)

    links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])

    bsdf.inputs['Roughness'].default_value = 0.80
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

def create_bike_paint_material():
    """Vintage terracotta red enamel bike frame paint."""
    mat = bpy.data.materials.new(name="Mat_Bike_Paint")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.55, 0.16, 0.08, 1.0)
    bsdf.inputs['Metallic'].default_value = 0.35
    bsdf.inputs['Roughness'].default_value = 0.30
    bsdf.inputs['Coat Weight'].default_value = 0.40
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

def create_chrome_metal_material():
    """Shiny chrome metal for handlebars, wheel rims, and seat springs."""
    mat = bpy.data.materials.new(name="Mat_Chrome_Metal")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.92, 0.94, 0.96, 1.0)
    bsdf.inputs['Metallic'].default_value = 0.98
    bsdf.inputs['Roughness'].default_value = 0.12
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

def create_black_rubber_material():
    """Matte dark rubber for bike tires and pedal blocks."""
    mat = bpy.data.materials.new(name="Mat_Black_Rubber")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.05, 0.05, 0.06, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.85
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

def create_terracotta_pot_material():
    """Unglazed baked clay pottery."""
    mat = bpy.data.materials.new(name="Mat_Terracotta_Pot")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.68, 0.30, 0.16, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.80
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

def create_anime_cloud_material():
    """Luminous Studio Ghibli style cloud shader with warm sunlit crests and lavender shading."""
    mat = bpy.data.materials.new(name="Mat_Anime_Cloud")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex_coord = nodes.new('ShaderNodeTexCoord')
    sep_xyz = nodes.new('ShaderNodeSeparateXYZ')

    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.18
    ramp.color_ramp.elements[0].color = (0.45, 0.52, 0.68, 1.0)
    ramp.color_ramp.elements[1].position = 0.58
    ramp.color_ramp.elements[1].color = (0.98, 0.88, 0.80, 1.0)
    e_top = ramp.color_ramp.elements.new(0.85)
    e_top.color = (1.0, 0.99, 0.96, 1.0)

    links.new(tex_coord.outputs['Object'], sep_xyz.inputs['Vector'])
    links.new(sep_xyz.outputs['Z'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])

    bsdf.inputs['Roughness'].default_value = 0.90
    bsdf.inputs['Subsurface Weight'].default_value = 0.40
    bsdf.inputs['Subsurface Radius'].default_value = (1.0, 0.7, 0.5)
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

# ==============================================================================
# 4. GEOMETRY GENERATORS: TERRAIN & MOUNTAINS
# ==============================================================================

def build_terrain_mesh():
    """Generates the master continuous terrain mesh covering foreground, terraces, and background."""
    col = st.ensure_collection("ENV_TERRAIN")
    mat_meadow = create_anime_meadow_material()

    bm = bmesh.new()

    xs = [-25.0, -18.0, -12.0, -8.0, -5.0, -3.5, -2.5, -1.8, -1.2, -0.6, 0.0, 0.6, 1.2, 1.8, 2.5, 3.5, 5.0, 8.0, 12.0, 18.0, 26.0, 36.0, 50.0, 70.0]
    ys = [-12.0, -9.0, -7.0, -5.0, -3.5, -2.0, -0.5, 1.0, 2.5, 4.5, 7.0, 10.0, 14.0, 19.0, 26.0, 35.0, 48.0, 65.0, 85.0, 110.0, 145.0]

    grid_verts = {}
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            z = get_terrain_z(x, y)
            v = bm.verts.new((x, y, z))
            grid_verts[(i, j)] = v

    bm.verts.ensure_lookup_table()

    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            v1 = grid_verts[(i, j)]
            v2 = grid_verts[(i + 1, j)]
            v3 = grid_verts[(i + 1, j + 1)]
            v4 = grid_verts[(i, j + 1)]
            bm.faces.new([v1, v2, v3, v4])

    mesh = bpy.data.meshes.new("Mesh_Master_Terrain")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("Master_Terrain_Meadow", mesh)
    col.objects.link(obj)
    for poly in mesh.polygons:
        poly.use_smooth = True
    obj.data.materials.append(mat_meadow)

# ==============================================================================
# 5. GEOMETRY GENERATORS: CAPE GAUGE RAILWAY (1067mm)
# ==============================================================================

def build_railway_tracks():
    """Generates Cape-gauge rails, creosoted wooden ties, tie plates, and ballast bed."""
    col = st.ensure_collection("ENV_INFRASTRUCTURE")

    mat_rail = create_rail_steel_material()
    mat_sleeper = create_creosote_sleeper_material()
    mat_ballast = create_ballast_gravel_material()

    bm_rails = bmesh.new()
    bm_sleepers = bmesh.new()
    bm_ballast = bmesh.new()

    gauge_half = 1.067 * 0.5 # 0.5335m

    # 1. Extrude Smooth Dual Rails
    rail_samples = [ -12.0 + 0.35 * k for k in range(145) ]
    for left_right in [-1.0, 1.0]:
        prev_verts = None
        for y_cur in rail_samples:
            tan, nrm = get_track_tangent(y_cur)
            center_pt = get_track_point(y_cur)
            rail_pt = center_pt + nrm * (gauge_half * left_right)
            
            rz = rail_pt.z + 0.06
            v_tl = bm_rails.verts.new(rail_pt + nrm * (-0.025) + Vector((0, 0, 0.12)))
            v_tr = bm_rails.verts.new(rail_pt + nrm * (0.025) + Vector((0, 0, 0.12)))
            v_br = bm_rails.verts.new(rail_pt + nrm * (0.035) + Vector((0, 0, 0.01)))
            v_bl = bm_rails.verts.new(rail_pt + nrm * (-0.035) + Vector((0, 0, 0.01)))
            
            cur_verts = [v_tl, v_tr, v_br, v_bl]
            if prev_verts:
                bm_rails.faces.new([prev_verts[0], cur_verts[0], cur_verts[1], prev_verts[1]])
                bm_rails.faces.new([prev_verts[1], cur_verts[1], cur_verts[2], prev_verts[2]])
                bm_rails.faces.new([prev_verts[2], cur_verts[2], cur_verts[3], prev_verts[3]])
                bm_rails.faces.new([prev_verts[3], cur_verts[3], cur_verts[0], prev_verts[0]])
            prev_verts = cur_verts

    # 2. Creosoted Sleepers (Ties) Spaced at 0.58m
    sleeper_samples = [ -11.5 + 0.58 * k for k in range(85) ]
    sleeper_w = 0.20
    sleeper_h = 0.13
    sleeper_len = 2.05

    for y_cur in sleeper_samples:
        tan, nrm = get_track_tangent(y_cur)
        pt = get_track_point(y_cur)
        rot_ang = math.atan2(tan.y, tan.x) - math.pi*0.5
        rot_mat = Euler((0, 0, rot_ang)).to_matrix().to_4x4()
        
        bmesh.ops.create_cube(
            bm_sleepers,
            size=1.0,
            matrix=Matrix.Translation(pt + Vector((0, 0, 0.02))) @ rot_mat @ Matrix.Diagonal((sleeper_len, sleeper_w, sleeper_h, 1.0))
        )
        for side in [-1.0, 1.0]:
            plate_pos = pt + nrm * (gauge_half * side) + Vector((0, 0, 0.075))
            bmesh.ops.create_cube(
                bm_rails,
                size=1.0,
                matrix=Matrix.Translation(plate_pos) @ rot_mat @ Matrix.Diagonal((0.18, 0.16, 0.02, 1.0))
            )

    # 3. Continuous Ballast Gravel Bed
    prev_b_verts = None
    for y_cur in rail_samples:
        tan, nrm = get_track_tangent(y_cur)
        center_pt = get_track_point(y_cur)
        bv_tl = bm_ballast.verts.new(center_pt + nrm * (-1.35) + Vector((0, 0, 0.02)))
        bv_tr = bm_ballast.verts.new(center_pt + nrm * (1.35) + Vector((0, 0, 0.02)))
        bv_br = bm_ballast.verts.new(center_pt + nrm * (1.75) + Vector((0, 0, -0.06)))
        bv_bl = bm_ballast.verts.new(center_pt + nrm * (-1.75) + Vector((0, 0, -0.06)))
        
        cur_b_verts = [bv_tl, bv_tr, bv_br, bv_bl]
        if prev_b_verts:
            bm_ballast.faces.new([prev_b_verts[0], cur_b_verts[0], cur_b_verts[1], prev_b_verts[1]])
            bm_ballast.faces.new([prev_b_verts[1], cur_b_verts[1], cur_b_verts[2], prev_b_verts[2]])
            bm_ballast.faces.new([prev_b_verts[3], cur_b_verts[3], cur_b_verts[0], prev_b_verts[0]])
        prev_b_verts = cur_b_verts

    m_r = bpy.data.meshes.new("Mesh_Rails")
    bm_rails.to_mesh(m_r)
    bm_rails.free()
    o_r = bpy.data.objects.new("Cape_Gauge_Rails", m_r)
    col.objects.link(o_r)
    for poly in m_r.polygons:
        poly.use_smooth = True
    o_r.data.materials.append(mat_rail)

    m_s = bpy.data.meshes.new("Mesh_Sleepers")
    bm_sleepers.to_mesh(m_s)
    bm_sleepers.free()
    o_s = bpy.data.objects.new("Creosote_Sleepers", m_s)
    col.objects.link(o_s)
    o_s.data.materials.append(mat_sleeper)

    m_b = bpy.data.meshes.new("Mesh_Ballast_Bed")
    bm_ballast.to_mesh(m_b)
    bm_ballast.free()
    o_b = bpy.data.objects.new("Track_Ballast_Bed", m_b)
    col.objects.link(o_b)
    for poly in m_b.polygons:
        poly.use_smooth = True
    o_b.data.materials.append(mat_ballast)

# ==============================================================================
# 6. GEOMETRY GENERATORS: HANA-ZAKA STATION ARCHITECTURE
# ==============================================================================

def build_station_shelter():
    """Generates the Hana-Zaka station platform, wooden booth, waiting canopy, bench, signs, and lighting."""
    col = st.ensure_collection("ENV_STATION")

    mat_cedar = create_weathered_cedar_material()
    mat_roof = create_rusted_tin_roof_material()
    mat_rail = create_rail_steel_material()
    mat_sign_fascia = create_image_sign_material('textures/station_fascia.png', 'Mat_Station_Fascia')
    mat_sign_jnr = create_image_sign_material('textures/platform_sign_jnr.png', 'Mat_Sign_JNR', roughness=0.18)
    mat_sign_small = create_image_sign_material('textures/platform_sign_small.png', 'Mat_Sign_Small')
    mat_timetable = create_image_sign_material('textures/timetable.png', 'Mat_Timetable')
    mat_slat_marker = create_image_sign_material('textures/station_pillar_marker.png', 'Mat_Slat_Marker')
    mat_muni = create_image_sign_material('textures/municipal_sign.png', 'Mat_Muni_Sign')

    mat_glass = bpy.data.materials.new("Mat_Window_Glass")
    mat_glass.node_tree.nodes["Principled BSDF"].inputs['Roughness'].default_value = 0.05
    mat_glass.node_tree.nodes["Principled BSDF"].inputs['Transmission Weight'].default_value = 0.92
    mat_glass.node_tree.nodes["Principled BSDF"].inputs['IOR'].default_value = 1.52

    # -------------------------------------------------------------
    # 1. PLATFORM DECK & FOUNDATION SKIRTS
    # -------------------------------------------------------------
    bm_plat = bmesh.new()

    bmesh.ops.create_cube(
        bm_plat,
        size=1.0,
        matrix=Matrix.Translation(Vector((-1.50, 2.40, -0.15))) @ Matrix.Diagonal((2.10, 9.6, 1.2, 1.0))
    )

    plank_w = 0.18
    plank_gap = 0.012
    y_start = -2.0
    y_end = 6.6
    cur_y = y_start
    while cur_y <= y_end:
        z_jit = random.uniform(-0.002, 0.002)
        bmesh.ops.create_cube(
            bm_plat,
            size=1.0,
            matrix=Matrix.Translation(Vector((-1.50, cur_y, 0.42 + z_jit))) @ Matrix.Diagonal((2.05, plank_w, 0.05, 1.0))
        )
        cur_y += plank_w + plank_gap

    # Access Ramp steps at front (y from -2.0 down to -3.2)
    for step_i in range(4):
        sy = -2.0 - (step_i + 1) * 0.28
        sz = 0.42 - (step_i + 1) * 0.10
        bmesh.ops.create_cube(
            bm_plat,
            size=1.0,
            matrix=Matrix.Translation(Vector((-1.60, sy, sz))) @ Matrix.Diagonal((1.75, 0.30, 0.11, 1.0))
        )

    mesh_plat = bpy.data.meshes.new("Mesh_Station_Platform")
    bm_plat.to_mesh(mesh_plat)
    bm_plat.free()
    obj_plat = bpy.data.objects.new("Station_Platform", mesh_plat)
    col.objects.link(obj_plat)
    obj_plat.data.materials.append(mat_cedar)

    # -------------------------------------------------------------
    # 2. ENCLOSED TICKET BOOTH (Left section: x in [-3.3, -1.5], y in [-1.0, 1.2])
    # -------------------------------------------------------------
    bm_booth = bmesh.new()
    bm_roof = bmesh.new()

    booth_x_min, booth_x_max = -3.3, -1.5
    booth_y_min, booth_y_max = -1.0, 1.2
    booth_cx = (booth_x_min + booth_x_max) * 0.5
    booth_cy = (booth_y_min + booth_y_max) * 0.5
    booth_w = booth_x_max - booth_x_min
    booth_d = booth_y_max - booth_y_min
    eave_z = 0.42 + 2.25
    ridge_z = 0.42 + 3.10

    # Corner Posts
    post_thick = 0.12
    for px in [booth_x_min + post_thick*0.5, booth_x_max - post_thick*0.5]:
        for py in [booth_y_min + post_thick*0.5, booth_y_max - post_thick*0.5]:
            bmesh.ops.create_cube(
                bm_booth,
                size=1.0,
                matrix=Matrix.Translation(Vector((px, py, 0.42 + 1.125))) @ Matrix.Diagonal((post_thick, post_thick, 2.25, 1.0))
            )

    # Horizontal Cedar Siding Planks
    siding_h = 0.135
    siding_t = 0.025
    z_cur = 0.42 + siding_h * 0.5
    while z_cur < eave_z:
        bmesh.ops.create_cube(
            bm_booth,
            size=1.0,
            matrix=Matrix.Translation(Vector((booth_x_min + siding_t*0.5, booth_cy, z_cur))) @ Matrix.Diagonal((siding_t, booth_d - 0.1, siding_h - 0.008, 1.0))
        )
        bmesh.ops.create_cube(
            bm_booth,
            size=1.0,
            matrix=Matrix.Translation(Vector((booth_cx, booth_y_max - siding_t*0.5, z_cur))) @ Matrix.Diagonal((booth_w - 0.1, siding_t, siding_h - 0.008, 1.0))
        )
        bmesh.ops.create_cube(
            bm_booth,
            size=1.0,
            matrix=Matrix.Translation(Vector((booth_cx, booth_y_min + siding_t*0.5, z_cur))) @ Matrix.Diagonal((booth_w - 0.1, siding_t, siding_h - 0.008, 1.0))
        )
        bmesh.ops.create_cube(
            bm_booth,
            size=1.0,
            matrix=Matrix.Translation(Vector((booth_x_max - siding_t*0.5, booth_cy, z_cur))) @ Matrix.Diagonal((siding_t, booth_d - 0.1, siding_h - 0.008, 1.0))
        )
        z_cur += siding_h

    # Front Gable Triangle Cladding
    bmesh.ops.create_cone(
        bm_booth,
        segments=3,
        radius1=booth_w * 0.65,
        radius2=0.0,
        depth=ridge_z - eave_z,
        matrix=Matrix.Translation(Vector((booth_cx, booth_y_min + 0.03, eave_z + (ridge_z - eave_z)*0.5))) @ Euler((0, 0, 0)).to_matrix().to_4x4()
    )

    # Front Gable Louvered Ventilation Vent
    bmesh.ops.create_cube(
        bm_booth,
        size=1.0,
        matrix=Matrix.Translation(Vector((booth_cx, booth_y_min - 0.02, eave_z + 0.45))) @ Matrix.Diagonal((0.32, 0.04, 0.32, 1.0))
    )

    # Ticket Window Frame & Sill (Right Side Wing facing platform / track)
    win_cx = booth_x_max + 0.12
    win_cy = 0.25
    win_cz = 1.50
    bmesh.ops.create_cube(
        bm_booth,
        size=1.0,
        matrix=Matrix.Translation(Vector((win_cx, win_cy, win_cz))) @ Matrix.Diagonal((0.24, 0.70, 0.80, 1.0))
    )
    bmesh.ops.create_cube(
        bm_booth,
        size=1.0,
        matrix=Matrix.Translation(Vector((win_cx + 0.08, win_cy, 1.10))) @ Matrix.Diagonal((0.20, 0.85, 0.06, 1.0))
    )
    # Small Tin Awning above ticket window
    bmesh.ops.create_cube(
        bm_roof,
        size=1.0,
        matrix=Matrix.Translation(Vector((win_cx + 0.12, win_cy, 1.98))) @ Euler((0, math.radians(25), 0)).to_matrix().to_4x4() @ Matrix.Diagonal((0.35, 0.90, 0.025, 1.0))
    )

    # SEAMLESS CORRUGATED GABLE ROOF PLANES
    overhang_front = 0.35
    overhang_side = 0.30
    roof_y_min = booth_y_min - overhang_front
    roof_y_max = booth_y_max + 0.20
    
    # Left slope quad plane
    v_l_ridge_f = bm_roof.verts.new((booth_cx, roof_y_min, ridge_z + 0.03))
    v_l_ridge_b = bm_roof.verts.new((booth_cx, roof_y_max, ridge_z + 0.03))
    v_l_eave_b = bm_roof.verts.new((booth_x_min - overhang_side, roof_y_max, eave_z - 0.05))
    v_l_eave_f = bm_roof.verts.new((booth_x_min - overhang_side, roof_y_min, eave_z - 0.05))
    bm_roof.faces.new([v_l_ridge_f, v_l_ridge_b, v_l_eave_b, v_l_eave_f])

    # Right slope quad plane
    v_r_ridge_f = bm_roof.verts.new((booth_cx, roof_y_min, ridge_z + 0.03))
    v_r_ridge_b = bm_roof.verts.new((booth_cx, roof_y_max, ridge_z + 0.03))
    v_r_eave_b = bm_roof.verts.new((booth_x_max + overhang_side, roof_y_max, eave_z - 0.05))
    v_r_eave_f = bm_roof.verts.new((booth_x_max + overhang_side, roof_y_min, eave_z - 0.05))
    bm_roof.faces.new([v_r_ridge_b, v_r_ridge_f, v_r_eave_f, v_r_eave_b])

    # Ridge cap box
    bmesh.ops.create_cube(
        bm_roof,
        size=1.0,
        matrix=Matrix.Translation(Vector((booth_cx, (roof_y_min + roof_y_max)*0.5, ridge_z + 0.05))) @ Matrix.Diagonal((0.16, (roof_y_max - roof_y_min) + 0.05, 0.04, 1.0))
    )

    # -------------------------------------------------------------
    # 3. COVERED WAITING CANOPY (Right section: y in [1.2, 4.6], x in [-2.0, -0.6])
    # -------------------------------------------------------------
    canopy_posts_y = [1.2, 2.9, 4.6]
    for py in canopy_posts_y:
        bmesh.ops.create_cube(
            bm_booth,
            size=1.0,
            matrix=Matrix.Translation(Vector((-0.75, py, 0.42 + 1.15))) @ Matrix.Diagonal((0.12, 0.12, 2.30, 1.0))
        )
        bmesh.ops.create_cube(
            bm_booth,
            size=1.0,
            matrix=Matrix.Translation(Vector((-2.05, py, 0.42 + 1.25))) @ Matrix.Diagonal((0.12, 0.12, 2.50, 1.0))
        )
        bmesh.ops.create_cube(
            bm_booth,
            size=1.0,
            matrix=Matrix.Translation(Vector((-1.40, py, 0.42 + 2.35))) @ Matrix.Diagonal((1.55, 0.10, 0.14, 1.0))
        )
        rot_brace_front = Euler((0, math.radians(45), 0)).to_matrix().to_4x4()
        bmesh.ops.create_cube(
            bm_booth,
            size=1.0,
            matrix=Matrix.Translation(Vector((-0.95, py, 0.42 + 2.15))) @ rot_brace_front @ Matrix.Diagonal((0.42, 0.08, 0.08, 1.0))
        )
        rot_brace_rear = Euler((0, math.radians(-45), 0)).to_matrix().to_4x4()
        bmesh.ops.create_cube(
            bm_booth,
            size=1.0,
            matrix=Matrix.Translation(Vector((-1.85, py, 0.42 + 2.25))) @ rot_brace_rear @ Matrix.Diagonal((0.42, 0.08, 0.08, 1.0))
        )

    for px in [-0.75, -1.40, -2.05]:
        bmesh.ops.create_cube(
            bm_booth,
            size=1.0,
            matrix=Matrix.Translation(Vector((px, 2.9, 0.42 + 2.40))) @ Matrix.Diagonal((0.10, 3.6, 0.10, 1.0))
        )

    rot_canopy_roof = Euler((0, math.radians(-10), 0)).to_matrix().to_4x4()
    bmesh.ops.create_cube(
        bm_roof,
        size=1.0,
        matrix=Matrix.Translation(Vector((-1.40, 2.9, 0.42 + 2.52))) @ rot_canopy_roof @ Matrix.Diagonal((1.65, 3.7, 0.035, 1.0))
    )

    # -------------------------------------------------------------
    # 4. WAITING BENCH (Under Canopy at y = 2.9, x = -1.40)
    # -------------------------------------------------------------
    bench_cx = -1.40
    bench_cy = 2.90
    bench_z = 0.42 + 0.42
    for bx in [bench_cx - 0.22, bench_cx + 0.22]:
        for by in [bench_cy - 0.65, bench_cy + 0.65]:
            bmesh.ops.create_cube(
                bm_booth,
                size=1.0,
                matrix=Matrix.Translation(Vector((bx, by, 0.42 + 0.21))) @ Matrix.Diagonal((0.06, 0.06, 0.42, 1.0))
            )
    for si in range(4):
        sx = bench_cx - 0.20 + si * 0.13
        bmesh.ops.create_cube(
            bm_booth,
            size=1.0,
            matrix=Matrix.Translation(Vector((sx, bench_cy, bench_z))) @ Matrix.Diagonal((0.11, 1.50, 0.03, 1.0))
        )
    for by in [bench_cy - 0.65, bench_cy + 0.65]:
        bmesh.ops.create_cube(
            bm_booth,
            size=1.0,
            matrix=Matrix.Translation(Vector((bench_cx - 0.24, by, bench_z + 0.28))) @ Euler((0, math.radians(12), 0)).to_matrix().to_4x4() @ Matrix.Diagonal((0.05, 0.06, 0.58, 1.0))
        )
    for bi in range(3):
        bz = bench_z + 0.20 + bi * 0.14
        bx = bench_cx - 0.25 - bi * 0.03
        bmesh.ops.create_cube(
            bm_booth,
            size=1.0,
            matrix=Matrix.Translation(Vector((bx, bench_cy, bz))) @ Matrix.Diagonal((0.025, 1.50, 0.10, 1.0))
        )

    mesh_booth = bpy.data.meshes.new("Mesh_Station_Framing")
    bm_booth.to_mesh(mesh_booth)
    bm_booth.free()
    obj_booth = bpy.data.objects.new("Station_Booth_Framing", mesh_booth)
    col.objects.link(obj_booth)
    obj_booth.data.materials.append(mat_cedar)

    mesh_roof = bpy.data.meshes.new("Mesh_Station_Tin_Roof")
    bm_roof.to_mesh(mesh_roof)
    bm_roof.free()
    obj_roof = bpy.data.objects.new("Station_Tin_Roof", mesh_roof)
    col.objects.link(obj_roof)
    obj_roof.data.materials.append(mat_roof)

    # -------------------------------------------------------------
    # 5. AUTHENTIC SIGNAGE & BOARDS (UV-mapped quads)
    # -------------------------------------------------------------
    def create_uv_sign_quad(name, size_w, size_h, pos, rot, material):
        bm_s = bmesh.new()
        hw, hh = size_w * 0.5, size_h * 0.5
        v1 = bm_s.verts.new((-hw, 0, -hh))
        v2 = bm_s.verts.new((hw, 0, -hh))
        v3 = bm_s.verts.new((hw, 0, hh))
        v4 = bm_s.verts.new((-hw, 0, hh))
        face = bm_s.faces.new([v1, v2, v3, v4])
        
        uv_layer = bm_s.loops.layers.uv.new("UVMap")
        uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
        for loop, uv in zip(face.loops, uvs):
            loop[uv_layer].uv = uv
            
        m = bpy.data.meshes.new(f"Mesh_{name}")
        bm_s.to_mesh(m)
        bm_s.free()
        o = bpy.data.objects.new(name, m)
        o.location = pos
        o.rotation_euler = rot
        col.objects.link(o)
        o.data.materials.append(material)
        return o

    # A. Station Fascia Sign ("HANA-ZAKA / STATION") on front gable facade
    create_uv_sign_quad(
        "Sign_Fascia_HanaZaka",
        size_w=1.15, size_h=0.42,
        pos=Vector((booth_cx, booth_y_min - 0.02, eave_z - 0.12)),
        rot=Euler((0, 0, 0)),
        material=mat_sign_fascia
    )

    # B. Free-Standing JNR Platform Enamel Sign ("花坂駅 / はなざか")
    # Positioned in front left (x = -1.45, y = -3.80)
    sign_jnr_pos = Vector((-1.45, -3.80, get_terrain_z(-1.45, -3.80) + 1.05))
    create_uv_sign_quad(
        "Sign_Platform_JNR",
        size_w=0.92, size_h=0.60,
        pos=sign_jnr_pos,
        rot=Euler((0, 0, math.radians(-8))),
        material=mat_sign_jnr
    )
    bm_legs = bmesh.new()
    for leg_x in [sign_jnr_pos.x - 0.36, sign_jnr_pos.x + 0.36]:
        lz = get_terrain_z(leg_x, sign_jnr_pos.y)
        lh = (sign_jnr_pos.z + 0.25) - lz
        bmesh.ops.create_cone(
            bm_legs,
            segments=8,
            radius1=0.025,
            radius2=0.025,
            depth=lh,
            matrix=Matrix.Translation(Vector((leg_x, sign_jnr_pos.y, lz + lh * 0.5)))
        )
    m_legs = bpy.data.meshes.new("Mesh_JNR_Sign_Legs")
    bm_legs.to_mesh(m_legs)
    bm_legs.free()
    o_legs = bpy.data.objects.new("Sign_JNR_Legs", m_legs)
    col.objects.link(o_legs)
    o_legs.data.materials.append(mat_rail)

    # C. Glazed Timetable Board (時刻表) standing next to JNR sign
    tt_pos = Vector((-0.95, -3.55, get_terrain_z(-0.95, -3.55) + 0.98))
    create_uv_sign_quad(
        "Sign_Timetable_Board",
        size_w=0.46, size_h=0.68,
        pos=tt_pos,
        rot=Euler((0, 0, math.radians(-6))),
        material=mat_timetable
    )
    bm_tt_legs = bmesh.new()
    for leg_x in [tt_pos.x - 0.17, tt_pos.x + 0.17]:
        lz = get_terrain_z(leg_x, tt_pos.y)
        lh = (tt_pos.z + 0.28) - lz
        bmesh.ops.create_cone(
            bm_tt_legs,
            segments=8,
            radius1=0.020,
            radius2=0.020,
            depth=lh,
            matrix=Matrix.Translation(Vector((leg_x, tt_pos.y, lz + lh * 0.5)))
        )
    m_tt_legs = bpy.data.meshes.new("Mesh_TT_Sign_Legs")
    bm_tt_legs.to_mesh(m_tt_legs)
    bm_tt_legs.free()
    o_tt_legs = bpy.data.objects.new("Sign_TT_Legs", m_tt_legs)
    col.objects.link(o_tt_legs)
    o_tt_legs.data.materials.append(mat_rail)

    # D. Secondary Platform Sign ("花坂") at far end of platform
    sign2_pos = Vector((-0.70, 5.80, 0.42 + 0.85))
    create_uv_sign_quad(
        "Sign_Platform_End",
        size_w=0.65, size_h=0.35,
        pos=sign2_pos,
        rot=Euler((0, 0, math.radians(-15))),
        material=mat_sign_small
    )
    bm_s2_legs = bmesh.new()
    for leg_x in [sign2_pos.x - 0.22, sign2_pos.x + 0.22]:
        bmesh.ops.create_cone(
            bm_s2_legs,
            segments=8,
            radius1=0.018,
            radius2=0.018,
            depth=0.95,
            matrix=Matrix.Translation(Vector((leg_x, sign2_pos.y, 0.42 + 0.45)))
        )
    m_s2_legs = bpy.data.meshes.new("Mesh_Sign2_Legs")
    bm_s2_legs.to_mesh(m_s2_legs)
    bm_s2_legs.free()
    o_s2_legs = bpy.data.objects.new("Sign_Platform_End_Legs", m_s2_legs)
    col.objects.link(o_s2_legs)
    o_s2_legs.data.materials.append(mat_rail)

    # E. Vertical Pillar Slat Marker ("花坂駅") on waiting canopy post
    create_uv_sign_quad(
        "Sign_Pillar_Marker",
        size_w=0.14, size_h=0.58,
        pos=Vector((-0.67, 1.20, 0.42 + 1.45)),
        rot=Euler((0, 0, math.radians(90))),
        material=mat_slat_marker
    )

    # F. Municipal Sign ("通学定期") next to ticket wicket
    create_uv_sign_quad(
        "Sign_Municipal_Marker",
        size_w=0.12, size_h=0.42,
        pos=Vector((booth_x_max + 0.01, -0.35, 0.42 + 1.45)),
        rot=Euler((0, 0, math.radians(90))),
        material=mat_muni
    )

    # -------------------------------------------------------------
    # 6. GOOSE-NECK INDUSTRIAL BRACKET LAMP
    # -------------------------------------------------------------
    lamp_pos = Vector((booth_x_max + 0.18, 0.25, 2.25))
    bm_lamp = bmesh.new()
    bmesh.ops.create_cone(
        bm_lamp,
        segments=16,
        radius1=0.15,
        radius2=0.04,
        depth=0.08,
        matrix=Matrix.Translation(lamp_pos)
    )
    bmesh.ops.create_cube(
        bm_lamp,
        size=1.0,
        matrix=Matrix.Translation(Vector((booth_x_max + 0.09, 0.25, 2.29))) @ Matrix.Diagonal((0.18, 0.03, 0.03, 1.0))
    )
    bmesh.ops.create_icosphere(
        bm_lamp,
        subdivisions=2,
        radius=0.04,
        matrix=Matrix.Translation(lamp_pos - Vector((0, 0, 0.02)))
    )
    m_lamp = bpy.data.meshes.new("Mesh_Bracket_Lamp")
    bm_lamp.to_mesh(m_lamp)
    bm_lamp.free()
    o_lamp = bpy.data.objects.new("Station_Bracket_Lamp", m_lamp)
    col.objects.link(o_lamp)
    mat_bronze = bpy.data.materials.new("Mat_Lamp_Bronze")
    mat_bronze.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.15, 0.12, 0.08, 1.0)
    mat_bronze.node_tree.nodes["Principled BSDF"].inputs['Metallic'].default_value = 0.8
    o_lamp.data.materials.append(mat_bronze)

    light_data = bpy.data.lights.new(name="Light_Station_Bulb", type='POINT')
    light_data.energy = 16.0
    light_data.color = (1.0, 0.84, 0.58)
    light_data.shadow_soft_size = 0.08
    light_obj = bpy.data.objects.new(name="Station_Bulb_PointLight", object_data=light_data)
    light_obj.location = lamp_pos - Vector((0, 0, 0.05))
    col.objects.link(light_obj)

    # -------------------------------------------------------------
    # 7. TELEGRAPH UTILITY POLE BEHIND STATION
    # -------------------------------------------------------------
    pole_pos = Vector((-3.60, 0.60, get_terrain_z(-3.60, 0.60)))
    pole_h = 7.2
    bm_pole = bmesh.new()
    bmesh.ops.create_cone(
        bm_pole,
        segments=16,
        radius1=0.13,
        radius2=0.09,
        depth=pole_h,
        matrix=Matrix.Translation(pole_pos + Vector((0, 0, pole_h * 0.5)))
    )
    for ca_z in [pole_pos.z + 6.4, pole_pos.z + 5.7]:
        bmesh.ops.create_cube(
            bm_pole,
            size=1.0,
            matrix=Matrix.Translation(Vector((pole_pos.x, pole_pos.y, ca_z))) @ Matrix.Diagonal((0.10, 1.80, 0.10, 1.0))
        )
        for ins_y in [-0.75, -0.40, 0.40, 0.75]:
            bmesh.ops.create_cone(
                bm_pole,
                segments=8,
                radius1=0.035,
                radius2=0.02,
                depth=0.08,
                matrix=Matrix.Translation(Vector((pole_pos.x, pole_pos.y + ins_y, ca_z + 0.08)))
            )
    bmesh.ops.create_cone(
        bm_pole,
        segments=12,
        radius1=0.18,
        radius2=0.18,
        depth=0.65,
        matrix=Matrix.Translation(Vector((pole_pos.x + 0.18, pole_pos.y, pole_pos.z + 4.8)))
    )
    m_pole = bpy.data.meshes.new("Mesh_Telegraph_Pole")
    bm_pole.to_mesh(m_pole)
    bm_pole.free()
    o_pole = bpy.data.objects.new("Utility_Telegraph_Pole", m_pole)
    col.objects.link(o_pole)
    o_pole.data.materials.append(mat_cedar)

    # Overhead Wires
    bm_wires = bmesh.new()
    wire_targets = [
        (Vector((pole_pos.x, pole_pos.y - 0.75, pole_pos.z + 6.48)), Vector((15.0, 50.0, 18.0))),
        (Vector((pole_pos.x, pole_pos.y + 0.75, pole_pos.z + 6.48)), Vector((12.0, 55.0, 17.5))),
        (Vector((pole_pos.x, pole_pos.y - 0.40, pole_pos.z + 5.78)), Vector((18.0, 45.0, 16.0)))
    ]
    for w_start, w_end in wire_targets:
        w_prev = None
        for wi in range(25):
            u = wi / 24.0
            wx = w_start.x * (1 - u) + w_end.x * u
            wy = w_start.y * (1 - u) + w_end.y * u
            wz = w_start.z * (1 - u) + w_end.z * u - 4.0 * u * (1 - u) * 1.8
            wv = bm_wires.verts.new((wx, wy, wz))
            if w_prev:
                bm_wires.edges.new([w_prev, wv])
            w_prev = wv

    m_wires = bpy.data.meshes.new("Mesh_Overhead_Wires")
    bm_wires.to_mesh(m_wires)
    bm_wires.free()
    o_wires = bpy.data.objects.new("Overhead_Wires", m_wires)
    col.objects.link(o_wires)
    mat_wire = bpy.data.materials.new("Mat_Wire_Black")
    mat_wire.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.05, 0.05, 0.05, 1.0)
    o_wires.data.materials.append(mat_wire)

    # -------------------------------------------------------------
    # 8. TERRACOTTA FLOWER PLANTER POTS
    # -------------------------------------------------------------
    mat_pot = create_terracotta_pot_material()
    pot_coords = [
        Vector((-2.20, -3.20, get_terrain_z(-2.20, -3.20))), # near ramp base
        Vector((-0.65, 0.40, 0.42)),                          # on platform near ticket window
        Vector((-0.65, 4.20, 0.42))                           # on platform near bench
    ]
    bm_pots = bmesh.new()
    for ppos in pot_coords:
        bmesh.ops.create_cone(
            bm_pots,
            segments=16,
            radius1=0.16,
            radius2=0.11,
            depth=0.28,
            matrix=Matrix.Translation(ppos + Vector((0, 0, 0.14)))
        )
        bmesh.ops.create_cone(
            bm_pots,
            segments=16,
            radius1=0.18,
            radius2=0.17,
            depth=0.05,
            matrix=Matrix.Translation(ppos + Vector((0, 0, 0.27)))
        )
    m_pots = bpy.data.meshes.new("Mesh_Planter_Pots")
    bm_pots.to_mesh(m_pots)
    bm_pots.free()
    o_pots = bpy.data.objects.new("Station_Planter_Pots", m_pots)
    col.objects.link(o_pots)
    o_pots.data.materials.append(mat_pot)

# ==============================================================================
# 7. HERO PROP: SLEEPING CALICO CAT (MI-KE)
# ==============================================================================

def build_sleeping_calico_cat():
    """Generates the peaceful sleeping calico cat curled up on the wooden platform bench."""
    col = st.ensure_collection("ENV_HERO_PROPS")
    mat_cat = create_calico_cat_material()

    cat_center = Vector((-1.36, 2.90, 0.42 + 0.435 + 0.065))
    bm = bmesh.new()

    bmesh.ops.create_icosphere(
        bm,
        subdivisions=3,
        radius=0.11,
        matrix=Matrix.Translation(cat_center) @ Matrix.Diagonal((1.35, 0.95, 0.70, 1.0))
    )
    head_pos = cat_center + Vector((0.08, -0.09, -0.01))
    bmesh.ops.create_icosphere(
        bm,
        subdivisions=3,
        radius=0.07,
        matrix=Matrix.Translation(head_pos) @ Matrix.Diagonal((0.95, 1.05, 0.90, 1.0))
    )
    for ear_offset, rot_ear in [
        (Vector((0.02, -0.03, 0.055)), Euler((0, math.radians(20), math.radians(30)))),
        (Vector((-0.03, -0.02, 0.055)), Euler((0, math.radians(-20), math.radians(-30))))
    ]:
        bmesh.ops.create_cone(
            bm,
            segments=4,
            radius1=0.025,
            radius2=0.0,
            depth=0.045,
            matrix=Matrix.Translation(head_pos + ear_offset) @ rot_ear.to_matrix().to_4x4()
        )
    tail_pts = [
        cat_center + Vector((-0.12, 0.06, -0.03)),
        cat_center + Vector((-0.16, -0.02, -0.05)),
        cat_center + Vector((-0.12, -0.10, -0.055)),
        cat_center + Vector((-0.04, -0.13, -0.055))
    ]
    for tp in tail_pts:
        bmesh.ops.create_icosphere(
            bm,
            subdivisions=2,
            radius=0.022,
            matrix=Matrix.Translation(tp)
        )

    mesh = bpy.data.meshes.new("Mesh_Sleeping_Calico_Cat")
    bm.to_mesh(mesh)
    bm_free = bm.free()

    obj = bpy.data.objects.new("Hero_Sleeping_Cat_Mike", mesh)
    col.objects.link(obj)
    for poly in mesh.polygons:
        poly.use_smooth = True
    obj.data.materials.append(mat_cat)
    return obj

# ==============================================================================
# 8. HERO PROP: VINTAGE MAMACHARI BICYCLE & FENCE
# ==============================================================================

def build_mamachari_bicycle_and_fence():
    """Generates the Japanese split-rail fence and the vintage commuter bicycle leaning against it."""
    col_infra = st.ensure_collection("ENV_INFRASTRUCTURE")
    col_hero = st.ensure_collection("ENV_HERO_PROPS")

    mat_wood = create_weathered_cedar_material()
    mat_bike_paint = create_bike_paint_material()
    mat_chrome = create_chrome_metal_material()
    mat_rubber = create_black_rubber_material()
    mat_leather = bpy.data.materials.new("Mat_Saddle_Leather")
    mat_leather.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.35, 0.18, 0.10, 1.0)
    mat_leather.node_tree.nodes["Principled BSDF"].inputs['Roughness'].default_value = 0.50

    mat_tote = bpy.data.materials.new("Mat_Tote_Canvas")
    mat_tote.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.92, 0.88, 0.80, 1.0)
    mat_tote.node_tree.nodes["Principled BSDF"].inputs['Roughness'].default_value = 0.85

    # -------------------------------------------------------------
    # 1. RUSTIC SPLIT-RAIL LOG FENCE (Right side of track)
    # -------------------------------------------------------------
    bm_fence = bmesh.new()
    post_y_samples = [ -7.5 + 1.6 * k for k in range(19) ]
    
    fence_posts = []
    for py in post_y_samples:
        tan, nrm = get_track_tangent(py)
        pt = get_track_point(py)
        px = pt.x + nrm.x * 1.65
        pz = get_terrain_z(px, py)
        fence_posts.append(Vector((px, py, pz)))
        
        bmesh.ops.create_cone(
            bm_fence,
            segments=10,
            radius1=0.065,
            radius2=0.060,
            depth=1.15,
            matrix=Matrix.Translation(Vector((px, py, pz + 0.45)))
        )

    for idx in range(len(fence_posts) - 1):
        pA = fence_posts[idx]
        pB = fence_posts[idx+1]
        mid = (pA + pB) * 0.5
        dir_vec = (pB - pA).normalized()
        dist = (pB - pA).length
        rot = Vector((0, 0, 1)).rotation_difference(dir_vec).to_matrix().to_4x4()
        
        bmesh.ops.create_cone(
            bm_fence,
            segments=8,
            radius1=0.04,
            radius2=0.04,
            depth=dist + 0.08,
            matrix=Matrix.Translation(mid + Vector((0, 0, 0.35))) @ rot
        )
        bmesh.ops.create_cone(
            bm_fence,
            segments=8,
            radius1=0.04,
            radius2=0.04,
            depth=dist + 0.08,
            matrix=Matrix.Translation(mid + Vector((0, 0, 0.75))) @ rot
        )

    mesh_fence = bpy.data.meshes.new("Mesh_Rustic_Fence")
    bm_fence.to_mesh(mesh_fence)
    bm_fence.free()
    obj_fence = bpy.data.objects.new("Rustic_SplitRail_Fence", mesh_fence)
    col_infra.objects.link(obj_fence)
    obj_fence.data.materials.append(mat_wood)

    # -------------------------------------------------------------
    # 2. VINTAGE MAMACHARI BICYCLE (Foreground Right)
    # -------------------------------------------------------------
    # Leaning against fence near y = -4.5, x = 1.25
    bike_loc = Vector((1.25, -4.50, get_terrain_z(1.25, -4.50) + 0.38))
    bike_rot = Euler((math.radians(6), math.radians(-12), math.radians(20)))
    mat_bike_world = Matrix.Translation(bike_loc) @ bike_rot.to_matrix().to_4x4()

    bm_frame = bmesh.new()
    bm_metal = bmesh.new()
    bm_rubber = bmesh.new()
    bm_basket = bmesh.new()

    wheel_radius = 0.33
    wheelbase = 1.05
    fw_pos = Vector((0, wheelbase * 0.5, 0))
    rw_pos = Vector((0, -wheelbase * 0.5, 0))

    # Wheels
    for w_pos in [fw_pos, rw_pos]:
        bmesh.ops.create_cone(
            bm_rubber,
            segments=24,
            radius1=wheel_radius,
            radius2=wheel_radius,
            depth=0.04,
            matrix=mat_bike_world @ Matrix.Translation(w_pos) @ Euler((math.radians(90), 0, 0)).to_matrix().to_4x4()
        )
        bmesh.ops.create_cone(
            bm_metal,
            segments=24,
            radius1=wheel_radius - 0.03,
            radius2=wheel_radius - 0.03,
            depth=0.025,
            matrix=mat_bike_world @ Matrix.Translation(w_pos) @ Euler((math.radians(90), 0, 0)).to_matrix().to_4x4()
        )
        bmesh.ops.create_cone(
            bm_metal,
            segments=8,
            radius1=0.03,
            radius2=0.03,
            depth=0.08,
            matrix=mat_bike_world @ Matrix.Translation(w_pos) @ Euler((math.radians(90), 0, 0)).to_matrix().to_4x4()
        )
        for spk_i in range(16):
            ang = spk_i * (math.pi / 8.0)
            spk_dir = Vector((math.cos(ang), 0, math.sin(ang))) * (wheel_radius - 0.03) * 0.5
            bmesh.ops.create_cone(
                bm_metal,
                segments=4,
                radius1=0.0025,
                radius2=0.0025,
                depth=wheel_radius - 0.03,
                matrix=mat_bike_world @ Matrix.Translation(w_pos + spk_dir) @ Euler((math.radians(90), 0, ang)).to_matrix().to_4x4()
            )

    # Frame Tubes
    bb_pos = Vector((0, -0.05, -0.08))
    head_pos = Vector((0, 0.38, 0.46))
    seat_pos = Vector((0, -0.32, 0.42))

    bmesh.ops.create_cone(
        bm_frame,
        segments=8,
        radius1=0.022,
        radius2=0.022,
        depth=0.65,
        matrix=mat_bike_world @ Matrix.Translation((head_pos + bb_pos)*0.5 - Vector((0, 0, 0.06))) @ Euler((math.radians(45), 0, 0)).to_matrix().to_4x4()
    )
    bmesh.ops.create_cone(
        bm_frame,
        segments=8,
        radius1=0.02,
        radius2=0.02,
        depth=0.55,
        matrix=mat_bike_world @ Matrix.Translation((seat_pos + bb_pos)*0.5) @ Euler((math.radians(-22), 0, 0)).to_matrix().to_4x4()
    )
    bmesh.ops.create_cone(
        bm_frame,
        segments=6,
        radius1=0.015,
        radius2=0.015,
        depth=0.52,
        matrix=mat_bike_world @ Matrix.Translation((rw_pos + bb_pos)*0.5) @ Euler((math.radians(10), 0, 0)).to_matrix().to_4x4()
    )
    bmesh.ops.create_cone(
        bm_frame,
        segments=6,
        radius1=0.015,
        radius2=0.015,
        depth=0.56,
        matrix=mat_bike_world @ Matrix.Translation((rw_pos + seat_pos)*0.5) @ Euler((math.radians(48), 0, 0)).to_matrix().to_4x4()
    )

    # Front Fork
    bmesh.ops.create_cone(
        bm_metal,
        segments=6,
        radius1=0.018,
        radius2=0.015,
        depth=0.48,
        matrix=mat_bike_world @ Matrix.Translation((fw_pos + head_pos)*0.5) @ Euler((math.radians(-18), 0, 0)).to_matrix().to_4x4()
    )

    # Handlebars
    hb_center = head_pos + Vector((0, 0.05, 0.14))
    bmesh.ops.create_cone(
        bm_metal,
        segments=8,
        radius1=0.014,
        radius2=0.014,
        depth=0.48,
        matrix=mat_bike_world @ Matrix.Translation(hb_center) @ Euler((0, math.radians(90), math.radians(15))).to_matrix().to_4x4()
    )
    for gx in [-0.22, 0.22]:
        bmesh.ops.create_cone(
            bm_rubber,
            segments=8,
            radius1=0.018,
            radius2=0.018,
            depth=0.10,
            matrix=mat_bike_world @ Matrix.Translation(hb_center + Vector((gx, -0.04, 0))) @ Euler((0, math.radians(90), 0)).to_matrix().to_4x4()
        )

    # Front Woven Wire Basket - detailed wire grid with tote bag
    basket_pos = head_pos + Vector((0, 0.20, 0.02))
    # Top rim
    bmesh.ops.create_cube(
        bm_metal,
        size=1.0,
        matrix=mat_bike_world @ Matrix.Translation(basket_pos + Vector((0, 0, 0.08))) @ Matrix.Diagonal((0.32, 0.22, 0.015, 1.0))
    )
    # Bottom plate
    bmesh.ops.create_cube(
        bm_metal,
        size=1.0,
        matrix=mat_bike_world @ Matrix.Translation(basket_pos - Vector((0, 0, 0.08))) @ Matrix.Diagonal((0.30, 0.20, 0.015, 1.0))
    )
    # Vertical wire struts
    for wx in [-0.15, -0.075, 0.0, 0.075, 0.15]:
        for wy in [-0.10, 0.10]:
            bmesh.ops.create_cone(
                bm_metal,
                segments=4,
                radius1=0.002,
                radius2=0.002,
                depth=0.16,
                matrix=mat_bike_world @ Matrix.Translation(basket_pos + Vector((wx, wy, 0)))
            )
    # Folded canvas tote bag inside basket
    bmesh.ops.create_cube(
        bm_basket,
        size=1.0,
        matrix=mat_bike_world @ Matrix.Translation(basket_pos - Vector((0, 0, 0.01))) @ Matrix.Diagonal((0.26, 0.16, 0.12, 1.0))
    )

    # Sprung Leather Saddle
    saddle_pos = seat_pos + Vector((0, -0.02, 0.08))
    bmesh.ops.create_cone(
        bm_metal,
        segments=8,
        radius1=0.12,
        radius2=0.04,
        depth=0.24,
        matrix=mat_bike_world @ Matrix.Translation(saddle_pos) @ Euler((math.radians(90), 0, 0)).to_matrix().to_4x4()
    )

    # Dynamo bottle light on front fork
    bmesh.ops.create_cone(
        bm_metal,
        segments=8,
        radius1=0.025,
        radius2=0.025,
        depth=0.08,
        matrix=mat_bike_world @ Matrix.Translation(fw_pos + Vector((0.08, 0.08, 0.18)))
    )

    # Chain guard
    bmesh.ops.create_cube(
        bm_frame,
        size=1.0,
        matrix=mat_bike_world @ Matrix.Translation(Vector((0.06, -0.22, -0.08))) @ Matrix.Diagonal((0.03, 0.42, 0.12, 1.0))
    )

    # Build objects
    m_frame = bpy.data.meshes.new("Mesh_Bike_Frame")
    bm_frame.to_mesh(m_frame)
    bm_frame.free()
    o_frame = bpy.data.objects.new("Hero_Bike_Frame", m_frame)
    col_hero.objects.link(o_frame)
    o_frame.data.materials.append(mat_bike_paint)

    m_metal = bpy.data.meshes.new("Mesh_Bike_Chrome")
    bm_metal.to_mesh(m_metal)
    bm_metal.free()
    o_metal = bpy.data.objects.new("Hero_Bike_Chrome", m_metal)
    col_hero.objects.link(o_metal)
    o_metal.data.materials.append(mat_chrome)

    m_rub = bpy.data.meshes.new("Mesh_Bike_Rubber")
    bm_rubber.to_mesh(m_rub)
    bm_rubber.free()
    o_rub = bpy.data.objects.new("Hero_Bike_Rubber", m_rub)
    col_hero.objects.link(o_rub)
    o_rub.data.materials.append(mat_rubber)

    m_bsk = bpy.data.meshes.new("Mesh_Bike_Tote")
    bm_basket.to_mesh(m_bsk)
    bm_basket.free()
    o_bsk = bpy.data.objects.new("Hero_Bike_Tote", m_bsk)
    col_hero.objects.link(o_bsk)
    o_bsk.data.materials.append(mat_tote)

# ==============================================================================
# 9. GEOMETRY GENERATORS: MIDGROUND FARMHOUSE
# ==============================================================================

def build_midground_farmhouse():
    """Generates the Showa-era traditional farmhouse on the midground terraced hillside."""
    col = st.ensure_collection("ENV_ARCHITECTURE")

    mat_plaster = bpy.data.materials.new("Mat_House_Plaster")
    mat_plaster.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.88, 0.86, 0.82, 1.0)

    mat_roof_tile = bpy.data.materials.new("Mat_House_Roof_Tile")
    mat_roof_tile.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.20, 0.24, 0.30, 1.0)
    mat_roof_tile.node_tree.nodes["Principled BSDF"].inputs['Roughness'].default_value = 0.50

    house_pos = Vector((14.0, 35.0, get_terrain_z(14.0, 35.0)))
    bm_house = bmesh.new()
    bm_roof = bmesh.new()

    bmesh.ops.create_cube(
        bm_house,
        size=1.0,
        matrix=Matrix.Translation(house_pos + Vector((0, 0, 1.6))) @ Matrix.Diagonal((5.5, 7.5, 3.2, 1.0))
    )
    bmesh.ops.create_cone(
        bm_roof,
        segments=4,
        radius1=5.2,
        radius2=1.8,
        depth=2.2,
        matrix=Matrix.Translation(house_pos + Vector((0, 0, 3.2 + 1.1))) @ Euler((0, 0, math.radians(45))).to_matrix().to_4x4()
    )

    m_h = bpy.data.meshes.new("Mesh_Farmhouse_Body")
    bm_house.to_mesh(m_h)
    bm_house.free()
    o_h = bpy.data.objects.new("Farmhouse_Body", m_h)
    col.objects.link(o_h)
    o_h.data.materials.append(mat_plaster)

    m_r = bpy.data.meshes.new("Mesh_Farmhouse_Roof")
    bm_roof.to_mesh(m_r)
    bm_roof.free()
    o_r = bpy.data.objects.new("Farmhouse_Roof", m_r)
    col.objects.link(o_r)
    o_r.data.materials.append(mat_roof_tile)

# ==============================================================================
# 10. BOTANICAL ECOSYSTEM: WILDFLOWERS, GRASS, & TREES
# ==============================================================================

def build_wildflowers_and_foliage():
    """Generates and scatters poppies, daisies, cornflowers, susuki grass, and anime trees."""
    col_veg = st.ensure_collection("ENV_VEGETATION")

    mat_poppy = create_poppy_petal_material()
    mat_daisy = create_daisy_petal_material()
    mat_cornflower = create_cornflower_petal_material()
    mat_core = create_flower_core_material((0.98, 0.78, 0.10, 1.0))
    mat_stem = bpy.data.materials.new("Mat_Flower_Stem")
    mat_stem.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.24, 0.52, 0.12, 1.0)

    # -------------------------------------------------------------
    # 1. CORN POPPIES (Papaver rhoeas) - Hero Foreground Flowers
    # -------------------------------------------------------------
    bm_poppy_petals = bmesh.new()
    bm_poppy_stems = bmesh.new()

    poppy_coords = []
    for _ in range(140):
        px = random.uniform(-4.5, -1.0)
        py = random.uniform(-6.5, -1.5)
        # Exclude platform deck & stairs
        if not (-2.6 <= px <= -0.5 and -2.2 <= py <= 6.8):
            pz = get_terrain_z(px, py)
            poppy_coords.append(Vector((px, py, pz)))
    for _ in range(80):
        px = random.uniform(0.6, 3.8)
        py = random.uniform(-6.0, -1.0)
        pz = get_terrain_z(px, py)
        poppy_coords.append(Vector((px, py, pz)))

    for pt in poppy_coords:
        stem_h = random.uniform(0.45, 0.75)
        stem_tilt = Euler((random.uniform(-0.15, 0.15), random.uniform(-0.15, 0.15), random.uniform(0, 6.28)))
        flower_top = pt + stem_tilt.to_matrix() @ Vector((0, 0, stem_h))
        
        bmesh.ops.create_cone(
            bm_poppy_stems,
            segments=4,
            radius1=0.008,
            radius2=0.005,
            depth=stem_h,
            matrix=Matrix.Translation((pt + flower_top)*0.5) @ stem_tilt.to_matrix().to_4x4()
        )
        for pi in range(4):
            ang = pi * (math.pi / 2.0) + random.uniform(-0.1, 0.1)
            p_rot = Euler((math.radians(35), 0, ang))
            bmesh.ops.create_cone(
                bm_poppy_petals,
                segments=6,
                radius1=0.06,
                radius2=0.015,
                depth=0.085,
                matrix=Matrix.Translation(flower_top + Vector((0, 0, 0.02))) @ p_rot.to_matrix().to_4x4()
            )
        bmesh.ops.create_icosphere(
            bm_poppy_petals,
            subdivisions=1,
            radius=0.016,
            matrix=Matrix.Translation(flower_top + Vector((0, 0, 0.025)))
        )

    m_pop_pet = bpy.data.meshes.new("Mesh_Poppy_Petals")
    bm_poppy_petals.to_mesh(m_pop_pet)
    bm_poppy_petals.free()
    o_pop_pet = bpy.data.objects.new("Foliage_Poppy_Petals", m_pop_pet)
    col_veg.objects.link(o_pop_pet)
    o_pop_pet.data.materials.append(mat_poppy)

    m_pop_stm = bpy.data.meshes.new("Mesh_Poppy_Stems")
    bm_poppy_stems.to_mesh(m_pop_stm)
    bm_poppy_stems.free()
    o_pop_stm = bpy.data.objects.new("Foliage_Poppy_Stems", m_pop_stm)
    col_veg.objects.link(o_pop_stm)
    o_pop_stm.data.materials.append(mat_stem)

    # -------------------------------------------------------------
    # 2. OXEYE DAISIES (Leucanthemum vulgare) & CORNFLOWERS
    # -------------------------------------------------------------
    bm_daisies = bmesh.new()
    bm_daisy_cores = bmesh.new()
    bm_cornflowers = bmesh.new()

    for _ in range(280):
        dx = random.uniform(-4.5, 4.5)
        dy = random.uniform(-7.0, 14.0)
        if not (-2.6 <= dx <= -0.5 and -2.2 <= dy <= 6.8):
            dz = get_terrain_z(dx, dy)
            dh = random.uniform(0.25, 0.48)
            d_pos = Vector((dx, dy, dz + dh))
            
            for di in range(8):
                ang = di * (math.pi / 4.0)
                bmesh.ops.create_cone(
                    bm_daisies,
                    segments=4,
                    radius1=0.022,
                    radius2=0.005,
                    depth=0.055,
                    matrix=Matrix.Translation(d_pos) @ Euler((0, math.radians(75), ang)).to_matrix().to_4x4()
                )
            bmesh.ops.create_cone(
                bm_daisy_cores,
                segments=8,
                radius1=0.018,
                radius2=0.015,
                depth=0.015,
                matrix=Matrix.Translation(d_pos + Vector((0, 0, 0.008)))
            )

    # Cobalt blue cornflowers near bicycle (foreground right)
    for _ in range(120):
        cx = random.uniform(0.6, 3.8)
        cy = random.uniform(-5.8, -1.2)
        cz = get_terrain_z(cx, cy)
        ch = random.uniform(0.35, 0.58)
        c_pos = Vector((cx, cy, cz + ch))
        for ci in range(10):
            ang = ci * (math.pi / 5.0)
            bmesh.ops.create_cone(
                bm_cornflowers,
                segments=4,
                radius1=0.028,
                radius2=0.006,
                depth=0.065,
                matrix=Matrix.Translation(c_pos) @ Euler((math.radians(20), math.radians(65), ang)).to_matrix().to_4x4()
            )

    m_dai = bpy.data.meshes.new("Mesh_Daisy_Petals")
    bm_daisies.to_mesh(m_dai)
    bm_daisies.free()
    o_dai = bpy.data.objects.new("Foliage_Daisy_Petals", m_dai)
    col_veg.objects.link(o_dai)
    o_dai.data.materials.append(mat_daisy)

    m_core = bpy.data.meshes.new("Mesh_Daisy_Cores")
    bm_daisy_cores.to_mesh(m_core)
    bm_daisy_cores.free()
    o_core = bpy.data.objects.new("Foliage_Daisy_Cores", m_core)
    col_veg.objects.link(o_core)
    o_core.data.materials.append(mat_core)

    m_cf = bpy.data.meshes.new("Mesh_Cornflowers")
    bm_cornflowers.to_mesh(m_cf)
    bm_cornflowers.free()
    o_cf = bpy.data.objects.new("Foliage_Cornflowers", m_cf)
    col_veg.objects.link(o_cf)
    o_cf.data.materials.append(mat_cornflower)

    # -------------------------------------------------------------
    # 3. JAPANESE SILVER GRASS (Miscanthus sinensis / Susuki)
    # -------------------------------------------------------------
    bm_susuki = bmesh.new()
    mat_susuki = bpy.data.materials.new("Mat_Susuki_Plume")
    mat_susuki.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.92, 0.88, 0.72, 1.0)
    mat_susuki.node_tree.nodes["Principled BSDF"].inputs['Subsurface Weight'].default_value = 0.60

    susuki_locs = [
        (-4.5, -6.0), (-4.2, -4.2), (-3.8, -2.6), (-4.0, -0.5), (-3.8, 2.5),
        (3.0, -6.0), (3.5, -4.0), (3.8, -1.5), (4.2, 2.5), (4.6, 6.0)
    ]
    for sx, sy in susuki_locs:
        sz = get_terrain_z(sx, sy)
        for _ in range(8):
            sh = random.uniform(0.9, 1.4)
            stilt = Euler((random.uniform(-0.18, 0.18), random.uniform(-0.18, 0.18), random.uniform(0, 6.28)))
            bmesh.ops.create_cone(
                bm_susuki,
                segments=4,
                radius1=0.035,
                radius2=0.005,
                depth=0.35,
                matrix=Matrix.Translation(Vector((sx, sy, sz + sh - 0.15))) @ stilt.to_matrix().to_4x4()
            )

    m_sus = bpy.data.meshes.new("Mesh_Susuki_Plumes")
    bm_susuki.to_mesh(m_sus)
    bm_susuki.free()
    o_sus = bpy.data.objects.new("Foliage_Susuki_Plumes", m_sus)
    col_veg.objects.link(o_sus)
    o_sus.data.materials.append(mat_susuki)

    # -------------------------------------------------------------
    # 4. LUSH RYDEGRASS TUFTS & GROUND CARPET
    # -------------------------------------------------------------
    bm_grass_tufts = bmesh.new()
    for _ in range(900):
        gx = random.uniform(-7.0, 8.5)
        gy = random.uniform(-7.5, 25.0)
        if not (-2.6 <= gx <= -0.5 and -2.2 <= gy <= 6.8):
            gz = get_terrain_z(gx, gy)
            for _ in range(4):
                blade_h = random.uniform(0.20, 0.42)
                b_rot = Euler((random.uniform(-0.35, 0.35), random.uniform(-0.35, 0.35), random.uniform(0, 6.28)))
                bmesh.ops.create_cone(
                    bm_grass_tufts,
                    segments=3,
                    radius1=0.014,
                    radius2=0.001,
                    depth=blade_h,
                    matrix=Matrix.Translation(Vector((gx, gy, gz + blade_h * 0.5))) @ b_rot.to_matrix().to_4x4()
                )

    m_gt = bpy.data.meshes.new("Mesh_Grass_Tufts")
    bm_grass_tufts.to_mesh(m_gt)
    bm_grass_tufts.free()
    o_gt = bpy.data.objects.new("Foliage_Grass_Tufts", m_gt)
    col_veg.objects.link(o_gt)
    o_gt.data.materials.append(mat_stem)

    # -------------------------------------------------------------
    # 5. STYLIZED ANIME TREES & BUSHES (Midground & Hillside)
    # -------------------------------------------------------------
    tree_locations = [
        # Behind station & left slope
        (-5.5, 2.5, 1.2), (-7.5, 8.0, 1.4), (-9.5, 15.0, 1.6),
        # Midground right & farmhouse grove
        (14.0, 34.0, 1.3), (24.0, 48.0, 1.5), (28.0, 42.0, 1.4), (8.0, 28.0, 1.1),
        # Distant hillside groves
        (-18.0, 42.0, 1.8), (-25.0, 65.0, 2.2), (42.0, 60.0, 2.5), (14.0, 70.0, 2.4)
    ]

    mat_leaves_anime = bpy.data.materials.new("Mat_Anime_Tree_Leaves")
    mat_leaves_anime.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.20, 0.50, 0.08, 1.0)
    mat_leaves_anime.node_tree.nodes["Principled BSDF"].inputs['Roughness'].default_value = 0.65
    mat_leaves_anime.node_tree.nodes["Principled BSDF"].inputs['Subsurface Weight'].default_value = 0.45

    for i, (tx, ty, tscale) in enumerate(tree_locations):
        tz = get_terrain_z(tx, ty)
        bm_t = bmesh.new()
        
        trunk_h = 3.5 * tscale
        bmesh.ops.create_cone(
            bm_t,
            segments=10,
            radius1=0.35 * tscale,
            radius2=0.22 * tscale,
            depth=trunk_h,
            matrix=Matrix.Translation(Vector((tx, ty, tz + trunk_h * 0.5 - 0.2)))
        )
        
        canopy_center = Vector((tx, ty, tz + trunk_h + 1.2 * tscale))
        for lobe_offset, lobe_r in [
            (Vector((0, 0, 0)), 2.2 * tscale),
            (Vector((0.8, 0.6, 0.5)), 1.7 * tscale),
            (Vector((-0.7, 0.5, 0.4)), 1.6 * tscale),
            (Vector((0.2, -0.8, 0.6)), 1.8 * tscale),
            (Vector((0.0, 0.0, 1.2)), 1.5 * tscale)
        ]:
            bmesh.ops.create_icosphere(
                bm_t,
                subdivisions=2,
                radius=lobe_r,
                matrix=Matrix.Translation(canopy_center + lobe_offset * tscale)
            )
            
        m_tree = bpy.data.meshes.new(f"Mesh_Anime_Tree_{i}")
        bm_t.to_mesh(m_tree)
        bm_t.free()
        o_tree = bpy.data.objects.new(f"Tree_Zelkova_{i}", m_tree)
        col_veg.objects.link(o_tree)
        for poly in m_tree.polygons:
            poly.use_smooth = True
        o_tree.data.materials.append(mat_leaves_anime)

# ==============================================================================
# 11. CELESTIAL HORIZON: TOWERING NYŪDOUGUMO CUMULONIMBUS CLOUDS & SKY
# ==============================================================================

def build_clouds_and_sky():
    """Generates the towering Nyūdougumo cumulonimbus cloud bank and stylized sky dome."""
    col_sky = st.ensure_collection("ENV_SKY_ATMOSPHERE")
    mat_cloud = create_anime_cloud_material()

    cloud_bank_center = Vector((18.0, 65.0, 18.0))
    bm_cloud = bmesh.new()

    cloud_lobes = [
        (Vector((0, 0, 0)), 16.0),
        (Vector((5.0, 3.0, 10.0)), 12.0),
        (Vector((-4.0, 2.0, 8.0)), 11.0),
        (Vector((2.0, -3.0, 18.0)), 9.0),
        (Vector((6.0, 1.0, 24.0)), 8.0),
        (Vector((14.0, -6.0, -2.0)), 13.0),
        (Vector((-12.0, -5.0, -3.0)), 12.0),
        (Vector((18.0, -3.0, 6.0)), 10.0),
        (Vector((-16.0, 1.0, 5.0)), 9.0),
        (Vector((0, 0, -10.0)), 20.0),
        (Vector((10.0, 0, -8.0)), 16.0),
        (Vector((-10.0, 0, -8.0)), 15.0)
    ]

    for offset, radius in cloud_lobes:
        pos = cloud_bank_center + offset
        bmesh.ops.create_icosphere(
            bm_cloud,
            subdivisions=3,
            radius=radius,
            matrix=Matrix.Translation(pos)
        )

    mesh_cloud = bpy.data.meshes.new("Mesh_Nyudougumo_Clouds")
    bm_cloud.to_mesh(mesh_cloud)
    bm_cloud.free()

    obj_cloud = bpy.data.objects.new("Cloud_Nyudougumo_Tower", mesh_cloud)
    col_sky.objects.link(obj_cloud)
    for poly in mesh_cloud.polygons:
        poly.use_smooth = True
    obj_cloud.data.materials.append(mat_cloud)

    # Anime Sky Dome Shader
    world = bpy.context.scene.world
    if not world:
        world = bpy.data.worlds.new("World_Anime_Sky")
        bpy.context.scene.world = world

    w_nodes = world.node_tree.nodes
    w_links = world.node_tree.links
    w_nodes.clear()

    w_out = w_nodes.new('ShaderNodeOutputWorld')
    w_bg = w_nodes.new('ShaderNodeBackground')
    w_tex_coord = w_nodes.new('ShaderNodeTexCoord')
    w_sep_xyz = w_nodes.new('ShaderNodeSeparateXYZ')
    w_ramp = w_nodes.new('ShaderNodeValToRGB')

    w_ramp.color_ramp.elements[0].position = 0.0
    w_ramp.color_ramp.elements[0].color = (0.96, 0.90, 0.78, 1.0)
    w_ramp.color_ramp.elements[1].position = 0.28
    w_ramp.color_ramp.elements[1].color = (0.38, 0.68, 0.92, 1.0)
    e_zenith = w_ramp.color_ramp.elements.new(0.85)
    e_zenith.color = (0.14, 0.42, 0.78, 1.0)

    w_links.new(w_tex_coord.outputs['Generated'], w_sep_xyz.inputs['Vector'])
    w_links.new(w_sep_xyz.outputs['Z'], w_ramp.inputs['Fac'])
    w_links.new(w_ramp.outputs['Color'], w_bg.inputs['Color'])
    w_bg.inputs['Strength'].default_value = 0.85
    w_links.new(w_bg.outputs['Background'], w_out.inputs['Surface'])

# ==============================================================================
# 12. LIGHTING SETUP & CINEMATIC CAMERA STAGING
# ==============================================================================

def setup_lighting_and_camera():
    """Sets up midsummer anime golden hour key sunlight, ambient fill, and reference-matched camera."""
    col_light = st.ensure_collection("ENV_LIGHTING")
    col_cam = st.ensure_collection("ENV_CAMERA")

    # 1. Primary Solar Key Light (Azimuth 295° WNW, Elevation 38°, 5200K Warm Gold)
    sun_data = bpy.data.lights.new(name="Light_Sun_Key", type='SUN')
    sun_data.energy = 3.2
    sun_data.color = (1.0, 0.92, 0.80)
    sun_data.angle = math.radians(1.6)

    sun_obj = bpy.data.objects.new(name="Sun_Key_Light", object_data=sun_data)
    sun_obj.rotation_euler = Euler((math.radians(52.0), math.radians(-12.0), math.radians(115.0)))
    col_light.objects.link(sun_obj)

    # 2. Ambient Sky / Fill Light
    fill_data = bpy.data.lights.new(name="Light_Ambient_Fill", type='SUN')
    fill_data.energy = 0.45
    fill_data.color = (0.45, 0.70, 0.95)
    fill_obj = bpy.data.objects.new(name="Ambient_Sky_Fill", object_data=fill_data)
    fill_obj.rotation_euler = Euler((math.radians(-55.0), 0, 0))
    col_light.objects.link(fill_obj)

    # 3. Main Cinematic Camera (Matched to reference image composition)
    cam_data = bpy.data.cameras.new(name="Camera_HanaZaka_Main")
    cam_data.sensor_fit = 'HORIZONTAL'
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    cam_data.lens = 35.0
    cam_data.shift_y = 0.08

    # Camera placed in foreground looking diagonally across track towards station and hills
    cam_pos = Vector((0.20, -7.50, 1.45))
    target_pos = Vector((-0.35, 2.50, 1.65))
    cam_dir = (target_pos - cam_pos).normalized()
    
    yaw = math.atan2(cam_dir.x, cam_dir.y)
    pitch = math.atan2(cam_dir.z, math.sqrt(cam_dir.x**2 + cam_dir.y**2))
    
    cam_rot = Euler((math.radians(90.0) - pitch, 0.0, -yaw))

    cam_obj = bpy.data.objects.new(name="Camera_Main_Shot", object_data=cam_data)
    cam_obj.location = cam_pos
    cam_obj.rotation_euler = cam_rot
    col_cam.objects.link(cam_obj)

    bpy.context.scene.camera = cam_obj

    # Render settings
    bpy.context.scene.render.resolution_x = 1920
    bpy.context.scene.render.resolution_y = 1080
    bpy.context.scene.render.film_transparent = False

    # Color Management (Rich anime vibrance)
    bpy.context.scene.view_settings.view_transform = 'Filmic' if 'Filmic' in [t.name for t in bpy.types.ColorManagedViewSettings.bl_rna.properties['view_transform'].enum_items] else 'Standard'
    bpy.context.scene.view_settings.look = 'Medium High Contrast'

# ==============================================================================
# 13. MASTER ASSEMBLY & VALIDATION PIPELINE
# ==============================================================================

def generate_scene():
    """Master entry point for building the complete Hana-Zaka station environment."""
    print("=== STARTING HANA-ZAKA STATION PROCEDURAL BUILD ===")

    # Reset existing scene
    st.reset()

    # Ensure signage textures
    ensure_signage_textures()

    # 1. Terrain & Topography
    print("Generating Master Terrain & Terraced Hills...")
    build_terrain_mesh()

    # 2. Railway Infrastructure
    print("Generating Cape-Gauge Rails, Sleepers & Ballast...")
    build_railway_tracks()

    # 3. Hana-Zaka Station Architecture
    print("Generating Station Platform, Booth, Waiting Canopy & Signs...")
    build_station_shelter()

    # 4. Hero Props: Sleeping Cat & Bicycle & Fence
    print("Generating Hero Sleeping Calico Cat & Mamachari Bicycle...")
    build_sleeping_calico_cat()
    build_mamachari_bicycle_and_fence()

    # 5. Midground Farmhouse
    print("Generating Traditional Midground Farmhouse...")
    build_midground_farmhouse()

    # 6. Botanical Ecosystem: Wildflowers, Grass & Trees
    print("Generating Poppies, Daisies, Cornflowers, Susuki Grass & Anime Trees...")
    build_wildflowers_and_foliage()

    # 7. Celestial Horizon: Nyudougumo Clouds & Sky
    print("Generating Towering Nyudougumo Clouds & Sky Dome...")
    build_clouds_and_sky()

    # 8. Lighting & Cinematic Staging
    print("Setting up Lighting & Camera...")
    setup_lighting_and_camera()

    # 9. Pack all assets and export lossless .blend
    print("Exporting complete scene to scene.blend...")
    st.export_blend("scene.blend")
    print("=== BUILD COMPLETE: scene.blend successfully generated! ===")

if __name__ == "__main__":
    generate_scene()
