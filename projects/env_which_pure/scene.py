"""
The Archival Chiaroscuro Master — Floating Ludo & Ivory Resin Die in Void
A minimalist classic Ludo game setup floating in a pure pitch-black void.
Target: Blender 5.0 / Cycles.
Exports: scene.blend
"""

import os
import sys
import math
from pathlib import Path
from PIL import Image, ImageDraw

# Ensure shape_tools can be imported from project root or parent directories
current_dir = Path(__file__).resolve().parent
for candidate in [current_dir, current_dir.parent, current_dir.parent.parent]:
    if (candidate / "shape_tools").is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import bpy
import bmesh
from mathutils import Vector, Matrix
import shape_tools as st


# ==============================================================================
# 1. PROCEDURAL TEXTURE GENERATION (HIGH RESOLUTION LUDO BOARD & INK MASK)
# ==============================================================================

def generate_ludo_textures(output_dir: Path):
    """
    Generates 2048x2048 albedo and ink-relief mask textures for the Ludo board.
    Calibrated with archival screen-printing inks and rich classic color density.
    """
    W, H = 2048, 2048
    N = 15
    C = W / N  # Cell width in pixels (~136.53 px for 16.0 mm)

    # Physical Color Palette (from design.md)
    col_paper = (244, 239, 230, 255)        # Soft warm archival rag paper
    col_track_paper = (248, 245, 238, 255)  # Clean track squares
    col_red = (200, 28, 28, 255)            # Rich classic vermilion (#C81C1C)
    col_green = (18, 120, 58, 255)          # Deep emerald (#12783A)
    col_yellow = (238, 152, 16, 255)        # Golden cadmium yellow (#EE9810)
    col_blue = (22, 72, 175, 255)           # Royal cobalt (#1648AF)
    col_dark = (20, 20, 24, 255)            # Deep charcoal borders (#141418)
    col_gold = (225, 156, 22, 255)          # Star gold facets (#E19C16)
    col_white = (255, 255, 255, 255)        # Pure white star/base facets

    img = Image.new("RGBA", (W, H), col_paper)
    mask = Image.new("L", (W, H), 0)

    draw = ImageDraw.Draw(img)
    mask_draw = ImageDraw.Draw(mask)

    def grid_to_px(c, r):
        # c in 0..15, r in 0..15; r=0 is bottom (Y=H), r=15 is top (Y=0)
        return c * C, H - r * C

    def fill_cell(c, r, col):
        x1, y2 = grid_to_px(c, r)
        x2, y1 = grid_to_px(c + 1, r + 1)
        draw.rectangle([x1, y1, x2, y2], fill=col)
        mask_draw.rectangle([x1, y1, x2, y2], fill=255)

    # Fill unprinted track circuit squares with clean off-white cardstock
    for c in range(15):
        for r in range(15):
            in_cross = (6 <= c <= 8) or (6 <= r <= 8)
            in_center = (6 <= c <= 8) and (6 <= r <= 8)
            if in_cross and not in_center:
                x1, y2 = grid_to_px(c, r)
                x2, y1 = grid_to_px(c + 1, r + 1)
                draw.rectangle([x1, y1, x2, y2], fill=col_track_paper)

    # --- 1.1 Four Corner Starting Yards (6x6 units each) ---
    yards = [
        (0, 9, col_red, "Red NW"),
        (9, 9, col_green, "Green NE"),
        (9, 0, col_yellow, "Yellow SE"),
        (0, 0, col_blue, "Blue SW"),
    ]

    for c0, r0, col, name in yards:
        x1, y2 = grid_to_px(c0, r0)
        x2, y1 = grid_to_px(c0 + 6, r0 + 6)
        border_px = 12
        draw.rectangle([x1 + border_px, y1 + border_px, x2 - border_px, y2 - border_px], fill=col)
        mask_draw.rectangle([x1 + border_px, y1 + border_px, x2 - border_px, y2 - border_px], fill=255)

        # 4 circular token waiting bases (diameter 18.0 mm)
        r_base = (18.0 / 240.0 * W) / 2.0
        centers = [
            (c0 + 1.65, r0 + 1.65),
            (c0 + 1.65, r0 + 4.35),
            (c0 + 4.35, r0 + 1.65),
            (c0 + 4.35, r0 + 4.35),
        ]
        for cu, ru in centers:
            cx, cy = grid_to_px(cu, ru)
            draw.ellipse([cx - r_base, cy - r_base, cx + r_base, cy + r_base], fill=col_white, outline=col_dark, width=3)
            mask_draw.ellipse([cx - r_base, cy - r_base, cx + r_base, cy + r_base], fill=255)
            # Concentric colored ring
            r_inner = r_base * 0.68
            draw.ellipse([cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner], outline=col, width=4)
            # Center target pip
            r_dot = r_base * 0.22
            draw.ellipse([cx - r_dot, cy - r_dot, cx + r_dot, cy + r_dot], fill=col)

    # --- 1.2 Four Straight Home Run Tracks (5 contiguous squares) ---
    for r in range(9, 14):
        fill_cell(7, r, col_green)
    for c in range(9, 14):
        fill_cell(c, 7, col_yellow)
    for r in range(1, 6):
        fill_cell(7, r, col_blue)
    for c in range(1, 6):
        fill_cell(c, 7, col_red)

    # --- 1.3 Starting Entry Squares (Outer track with colored disc indicator) ---
    start_squares = [
        (1, 8, col_red),
        (8, 13, col_green),
        (13, 6, col_yellow),
        (6, 1, col_blue),
    ]
    for sc, sr, scol in start_squares:
        scx, scy = grid_to_px(sc + 0.5, sr + 0.5)
        r_outer = C * 0.38
        r_inner = C * 0.22
        draw.ellipse([scx - r_outer, scy - r_outer, scx + r_outer, scy + r_outer], fill=scol, outline=col_dark, width=2)
        mask_draw.ellipse([scx - r_outer, scy - r_outer, scx + r_outer, scy + r_outer], fill=255)
        draw.ellipse([scx - r_inner, scy - r_inner, scx + r_inner, scy + r_inner], fill=col_white)
        mask_draw.ellipse([scx - r_inner, scy - r_inner, scx + r_inner, scy + r_inner], fill=255)

    # --- 1.4 Safe Squares (4 Rosette / Star Squares on outer track) ---
    safe_squares = [(2, 6), (6, 12), (12, 8), (8, 2)]
    for sc, sr in safe_squares:
        scx, scy = grid_to_px(sc + 0.5, sr + 0.5)
        r_safe = C * 0.34
        r_in = C * 0.14
        for i in range(8):
            ang = i * (math.pi / 4.0)
            ang_n = ang + (math.pi / 8.0)
            p1 = (scx + r_safe * math.cos(ang), scy - r_safe * math.sin(ang))
            p2 = (scx + r_in * math.cos(ang_n), scy - r_in * math.sin(ang_n))
            draw.polygon([(scx, scy), p1, p2], fill=col_gold)
            mask_draw.polygon([(scx, scy), p1, p2], fill=255)
        draw.ellipse([scx - 4, scy - 4, scx + 4, scy + 4], fill=col_dark)

    # --- 1.5 Center 3x3 Finish Sanctuary (Triangular Nexus) ---
    cx, cy = grid_to_px(7.5, 7.5)

    # North triangle (Green)
    draw.polygon([grid_to_px(6, 9), grid_to_px(9, 9), (cx, cy)], fill=col_green)
    mask_draw.polygon([grid_to_px(6, 9), grid_to_px(9, 9), (cx, cy)], fill=255)

    # East triangle (Yellow)
    draw.polygon([grid_to_px(9, 9), grid_to_px(9, 6), (cx, cy)], fill=col_yellow)
    mask_draw.polygon([grid_to_px(9, 9), grid_to_px(9, 6), (cx, cy)], fill=255)

    # South triangle (Blue)
    draw.polygon([grid_to_px(9, 6), grid_to_px(6, 6), (cx, cy)], fill=col_blue)
    mask_draw.polygon([grid_to_px(9, 6), grid_to_px(6, 6), (cx, cy)], fill=255)

    # West triangle (Red)
    draw.polygon([grid_to_px(6, 6), grid_to_px(6, 9), (cx, cy)], fill=col_red)
    mask_draw.polygon([grid_to_px(6, 6), grid_to_px(6, 9), (cx, cy)], fill=255)

    # Center nexus diagonal separation lines
    for p_corner in [grid_to_px(6, 6), grid_to_px(6, 9), grid_to_px(9, 9), grid_to_px(9, 6)]:
        draw.line([(cx, cy), p_corner], fill=col_dark, width=2)
        mask_draw.line([(cx, cy), p_corner], fill=255, width=2)

    # --- 1.6 Center Eight-Pointed Lithographic Star Emblem ---
    r_star_out = 94.0
    r_star_in = 40.0
    for i in range(8):
        ang = i * (math.pi / 4.0)
        al = ang - (math.pi / 8.0)
        ar = ang + (math.pi / 8.0)

        po = (cx + r_star_out * math.cos(ang), cy - r_star_out * math.sin(ang))
        pl = (cx + r_star_in * math.cos(al), cy - r_star_in * math.sin(al))
        pr = (cx + r_star_in * math.cos(ar), cy - r_star_in * math.sin(ar))

        # Gold facet
        draw.polygon([(cx, cy), po, pl], fill=col_gold)
        mask_draw.polygon([(cx, cy), po, pl], fill=255)
        # White facet
        draw.polygon([(cx, cy), po, pr], fill=col_white)
        mask_draw.polygon([(cx, cy), po, pr], fill=255)
        # Facet outline
        draw.line([pl, po, pr], fill=col_dark, width=1)
        mask_draw.line([pl, po, pr], fill=255, width=1)

    # Star center hub
    draw.ellipse([cx - 15, cy - 15, cx + 15, cy + 15], fill=col_gold, outline=col_dark, width=2)
    mask_draw.ellipse([cx - 15, cy - 15, cx + 15, cy + 15], fill=255)
    draw.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=col_white)
    mask_draw.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=255)

    # --- 1.7 Outer Track Grid Lines ---
    line_w = 2
    for c in range(16):
        if 6 <= c <= 9:
            x, _ = grid_to_px(c, 0)
            draw.line([(x, 0), (x, H)], fill=col_dark, width=line_w)
            mask_draw.line([(x, 0), (x, H)], fill=255, width=line_w)
        else:
            x, _ = grid_to_px(c, 0)
            yt, _ = grid_to_px(0, 9)
            yb, _ = grid_to_px(0, 6)
            draw.line([(x, yt), (x, yb)], fill=col_dark, width=line_w)
            mask_draw.line([(x, yt), (x, yb)], fill=255, width=line_w)

    for r in range(16):
        if 6 <= r <= 9:
            _, y = grid_to_px(0, r)
            draw.line([(0, y), (W, y)], fill=col_dark, width=line_w)
            mask_draw.line([(0, y), (W, y)], fill=255, width=line_w)
        else:
            _, y = grid_to_px(0, r)
            xl, _ = grid_to_px(6, 0)
            xr, _ = grid_to_px(9, 0)
            draw.line([(xl, y), (xr, y)], fill=col_dark, width=line_w)
            mask_draw.line([(xl, y), (xr, y)], fill=255, width=line_w)

    # Outer perimeter double border
    draw.rectangle([0, 0, W - 1, H - 1], outline=col_dark, width=6)
    mask_draw.rectangle([0, 0, W - 1, H - 1], outline=255, width=6)
    draw.rectangle([8, 8, W - 9, H - 9], outline=col_dark, width=2)
    mask_draw.rectangle([8, 8, W - 9, H - 9], outline=255, width=2)

    albedo_path = output_dir / "ludo_board_albedo.png"
    mask_path = output_dir / "ludo_board_ink_mask.png"
    img.save(albedo_path)
    mask.save(mask_path)
    print(f"Generated Ludo board textures: {albedo_path}, {mask_path}")
    return albedo_path, mask_path


# ==============================================================================
# 2. SHADER CREATION (PHYSICAL MATERIALS)
# ==============================================================================

def create_board_material(albedo_path: Path, mask_path: Path) -> bpy.types.Material:
    """Creates the composite linen cardstock and lithographic ink shader (M_LudoBoard)."""
    mat = bpy.data.materials.new("M_LudoBoard")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    output = nodes.new("ShaderNodeOutputMaterial")
    output.location = (600, 0)

    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (300, 0)

    tex_coord = nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-900, 0)

    # Albedo Image Texture
    tex_albedo = nodes.new("ShaderNodeTexImage")
    tex_albedo.location = (-300, 200)
    tex_albedo.image = bpy.data.images.load(str(albedo_path))
    tex_albedo.image.colorspace_settings.name = "sRGB"
    try:
        tex_albedo.image.pack()
    except Exception:
        pass
    links.new(tex_coord.outputs["UV"], tex_albedo.inputs["Vector"])
    links.new(tex_albedo.outputs["Color"], bsdf.inputs["Base Color"])

    # Ink Mask Image Texture
    tex_mask = nodes.new("ShaderNodeTexImage")
    tex_mask.location = (-300, -150)
    tex_mask.image = bpy.data.images.load(str(mask_path))
    tex_mask.image.colorspace_settings.name = "Non-Color"
    try:
        tex_mask.image.pack()
    except Exception:
        pass
    links.new(tex_coord.outputs["UV"], tex_mask.inputs["Vector"])

    # Paper linen weave micro-bump (two orthogonal Wave textures)
    wave_x = nodes.new("ShaderNodeTexWave")
    wave_x.location = (-600, -450)
    wave_x.wave_type = "BANDS"
    wave_x.bands_direction = "X"
    wave_x.inputs["Scale"].default_value = 920.0
    wave_x.inputs["Distortion"].default_value = 1.2

    wave_y = nodes.new("ShaderNodeTexWave")
    wave_y.location = (-600, -700)
    wave_y.wave_type = "BANDS"
    wave_y.bands_direction = "Y"
    wave_y.inputs["Scale"].default_value = 920.0
    wave_y.inputs["Distortion"].default_value = 1.2

    add_waves = nodes.new("ShaderNodeMath")
    add_waves.location = (-380, -550)
    add_waves.operation = "ADD"
    links.new(tex_coord.outputs["UV"], wave_x.inputs["Vector"])
    links.new(tex_coord.outputs["UV"], wave_y.inputs["Vector"])
    links.new(wave_x.outputs["Color"], add_waves.inputs[0])
    links.new(wave_y.outputs["Color"], add_waves.inputs[1])

    # Paper linen bump
    bump_paper = nodes.new("ShaderNodeBump")
    bump_paper.location = (-150, -550)
    bump_paper.inputs["Strength"].default_value = 0.15
    bump_paper.inputs["Distance"].default_value = 0.000025  # 0.025 mm
    links.new(add_waves.outputs["Value"], bump_paper.inputs["Height"])

    # Ink ridge step bump (2.2 µm raised ink boundary)
    bump_ink = nodes.new("ShaderNodeBump")
    bump_ink.location = (80, -450)
    bump_ink.inputs["Strength"].default_value = 0.40
    bump_ink.inputs["Distance"].default_value = 0.0000022  # 2.2 µm
    links.new(tex_mask.outputs["Color"], bump_ink.inputs["Height"])
    links.new(bump_paper.outputs["Normal"], bump_ink.inputs["Normal"])
    links.new(bump_ink.outputs["Normal"], bsdf.inputs["Normal"])

    # Roughness modulation: Paper 0.750 (soft matte rag paper), Ink 0.440 (satin print varnish)
    mix_rough = nodes.new("ShaderNodeMix")
    mix_rough.location = (80, -100)
    mix_rough.data_type = "FLOAT"
    mix_rough.inputs["A"].default_value = 0.750
    mix_rough.inputs["B"].default_value = 0.440
    links.new(tex_mask.outputs["Color"], mix_rough.inputs["Factor"])
    links.new(mix_rough.outputs["Result"], bsdf.inputs["Roughness"])

    # Specular modulation: Paper 0.320, Ink 0.400
    mix_spec = nodes.new("ShaderNodeMix")
    mix_spec.location = (80, 50)
    mix_spec.data_type = "FLOAT"
    mix_spec.inputs["A"].default_value = 0.320
    mix_spec.inputs["B"].default_value = 0.400
    links.new(tex_mask.outputs["Color"], mix_spec.inputs["Factor"])
    links.new(mix_spec.outputs["Result"], bsdf.inputs["Specular IOR Level"])

    links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
    return mat


def create_bookcloth_material() -> bpy.types.Material:
    """Perimeter edge banding tape: dark buckram bookcloth (#141416)."""
    mat = bpy.data.materials.new("M_BookclothTape")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    output = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.078, 0.078, 0.086, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.840
    bsdf.inputs["Specular IOR Level"].default_value = 0.350

    tex_coord = nodes.new("ShaderNodeTexCoord")
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 850.0
    noise.inputs["Detail"].default_value = 4.0
    noise.inputs["Roughness"].default_value = 0.7

    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.20
    bump.inputs["Distance"].default_value = 0.00005

    links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
    return mat


def create_plinth_backing_material() -> bpy.types.Material:
    """Plinth underside: dark charcoal backing paper (#18181A)."""
    mat = bpy.data.materials.new("M_PlinthBacking")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    output = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.094, 0.094, 0.102, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.900
    bsdf.inputs["Specular IOR Level"].default_value = 0.250

    links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
    return mat


def create_ivory_resin_material() -> bpy.types.Material:
    """Hero Ivory Phenolic Resin Die Material (#F8F3E8) with Random Walk SSS."""
    mat = bpy.data.materials.new("M_IvoryResin")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    output = nodes.new("ShaderNodeOutputMaterial")
    output.location = (500, 0)

    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (200, 0)

    # Core optical constants: warm aged ivory with translucent amber scatter
    bsdf.inputs["Base Color"].default_value = (0.965, 0.942, 0.895, 1.0)
    bsdf.subsurface_method = "RANDOM_WALK"
    bsdf.inputs["Subsurface Weight"].default_value = 0.320
    bsdf.inputs["Subsurface Radius"].default_value = (0.0042, 0.0026, 0.0013)
    bsdf.inputs["Subsurface Scale"].default_value = 1.000
    bsdf.inputs["Subsurface Anisotropy"].default_value = 0.050
    bsdf.inputs["Metallic"].default_value = 0.000
    bsdf.inputs["IOR"].default_value = 1.535
    bsdf.inputs["Specular IOR Level"].default_value = 0.500
    bsdf.inputs["Coat Weight"].default_value = 0.200
    bsdf.inputs["Coat Roughness"].default_value = 0.012

    # Procedural micro-buffing swirl noise (0.035 - 0.065 roughness)
    tex_coord = nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-600, -100)

    mapping = nodes.new("ShaderNodeMapping")
    mapping.location = (-400, -100)
    mapping.inputs["Scale"].default_value = (650.0, 650.0, 150.0)

    noise = nodes.new("ShaderNodeTexNoise")
    noise.location = (-200, -100)
    noise.inputs["Scale"].default_value = 650.0
    noise.inputs["Detail"].default_value = 4.0
    noise.inputs["Roughness"].default_value = 0.6

    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.location = (0, -100)
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.035, 0.035, 0.035, 1.0)
    ramp.color_ramp.elements[1].position = 1.0
    ramp.color_ramp.elements[1].color = (0.065, 0.065, 0.065, 1.0)

    links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])
    links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Roughness"])

    links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
    return mat


def create_pip_enamel_material() -> bpy.types.Material:
    """Pip liquid enamel shader: high-gloss carbon black (#0A0A0C) with meniscus sheen."""
    mat = bpy.data.materials.new("M_PipEnamel")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    output = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")

    bsdf.inputs["Base Color"].default_value = (0.015, 0.015, 0.020, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.000
    bsdf.inputs["Roughness"].default_value = 0.012
    bsdf.inputs["IOR"].default_value = 1.600
    bsdf.inputs["Specular IOR Level"].default_value = 0.600
    bsdf.inputs["Coat Weight"].default_value = 1.000
    bsdf.inputs["Coat Roughness"].default_value = 0.005

    links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
    return mat


# ==============================================================================
# 3. GEOMETRY MODELING (PLINTH & HERO DIE)
# ==============================================================================

def build_ludo_board_plinth(albedo_path: Path, mask_path: Path) -> bpy.types.Object:
    """
    Constructs the 240x240x5 mm plinth with:
    - 1.0 mm rounded top fillet (4 segments)
    - 1.5 mm reverse 45° undercut bevel on bottom
    - 0.05 mm cellulose compression depression beneath the die footprint
    - Precise UV unwrapping and multi-material assignment
    """
    bm = bmesh.new()

    seg_edge = 48
    half_w = 0.119  # Inset by 1.0 mm for top rounded chamfer
    x_coords = [-half_w + (2.0 * half_w * i / seg_edge) for i in range(seg_edge + 1)]
    y_coords = [-half_w + (2.0 * half_w * j / seg_edge) for j in range(seg_edge + 1)]

    # Die seat local coordinates (X: +0.014 m, Y: -0.008 m) with +18.5° yaw
    x0, y0 = 0.014, -0.008
    rot_rad = math.radians(18.5)
    cos_a = math.cos(-rot_rad)
    sin_a = math.sin(-rot_rad)

    # 1. Top grid vertices with compression depression
    grid_verts = []
    for j, y in enumerate(y_coords):
        row = []
        for i, x in enumerate(x_coords):
            dx = x - x0
            dy = y - y0
            rx = dx * cos_a - dy * sin_a
            ry = dx * sin_a + dy * cos_a
            ex = max(abs(rx) - 0.010, 0.0)
            ey = max(abs(ry) - 0.010, 0.0)
            dist = math.sqrt(ex * ex + ey * ey)

            z = 0.0025  # Board top surface at +2.5 mm
            if dist < 0.0018:
                t = 0.5 * (1.0 + math.cos(math.pi * dist / 0.0018))
                z -= 0.00005 * t  # 0.05 mm compression bed

            row.append(bm.verts.new((x, y, z)))
        grid_verts.append(row)

    # 2. Top grid faces
    top_faces = []
    for j in range(seg_edge):
        for i in range(seg_edge):
            f = bm.faces.new((grid_verts[j][i], grid_verts[j][i + 1], grid_verts[j + 1][i + 1], grid_verts[j + 1][i]))
            f.material_index = 0  # M_LudoBoard
            top_faces.append(f)

    # 3. Extract perimeter ring 0 (counter-clockwise looking down)
    ring0 = []
    for i in range(seg_edge):
        ring0.append(grid_verts[0][i])
    for j in range(seg_edge):
        ring0.append(grid_verts[j][seg_edge])
    for i in range(seg_edge, 0, -1):
        ring0.append(grid_verts[seg_edge][i])
    for j in range(seg_edge, 0, -1):
        ring0.append(grid_verts[j][0])

    def make_profile_verts(w_half, z_val):
        coords = []
        for i in range(seg_edge):
            t = i / seg_edge
            coords.append((-w_half + 2.0 * w_half * t, -w_half, z_val))
        for i in range(seg_edge):
            t = i / seg_edge
            coords.append((w_half, -w_half + 2.0 * w_half * t, z_val))
        for i in range(seg_edge):
            t = i / seg_edge
            coords.append((w_half - 2.0 * w_half * t, w_half, z_val))
        for i in range(seg_edge):
            t = i / seg_edge
            coords.append((-w_half, w_half - 2.0 * w_half * t, z_val))
        return [bm.verts.new(pt) for pt in coords]

    def bridge_rings(r_top, r_bot, mat_idx):
        n = len(r_top)
        for i in range(n):
            i_next = (i + 1) % n
            f = bm.faces.new((r_top[i], r_top[i_next], r_bot[i_next], r_bot[i]))
            f.material_index = mat_idx

    # 4. Top rounded fillet rings (1.0 mm fillet)
    fillet_steps = 3
    prev_ring = ring0
    for s in range(1, fillet_steps + 1):
        angle = (math.pi / 2.0) * (s / (fillet_steps + 1))
        w_s = 0.119 + 0.001 * math.sin(angle)
        z_s = 0.0025 - 0.001 * (1.0 - math.cos(angle))
        r_s = make_profile_verts(w_s, z_s)
        bridge_rings(prev_ring, r_s, 1)  # M_BookclothTape
        prev_ring = r_s

    # 5. Vertical sides
    r_side_top = make_profile_verts(0.120, 0.0015)
    bridge_rings(prev_ring, r_side_top, 1)

    r_side_bot = make_profile_verts(0.120, -0.0010)
    bridge_rings(r_side_top, r_side_bot, 1)

    # 6. Reverse under-bevel (1.5 mm 45° inward undercut to trap spill light)
    r_bot_rim = make_profile_verts(0.1185, -0.0025)
    bridge_rings(r_side_bot, r_bot_rim, 2)  # M_PlinthBacking

    # 7. Bottom face cap
    edge_list = [bm.edges.get((r_bot_rim[i], r_bot_rim[(i + 1) % len(r_bot_rim)])) for i in range(len(r_bot_rim))]
    bmesh.ops.triangle_fill(bm, use_beauty=True, edges=edge_list)
    for f in bm.faces:
        if f.material_index not in (0, 1):
            f.material_index = 2

    # 8. UV unwrapping for top face
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for f in top_faces:
        for loop in f.loops:
            v = loop.vert
            u = (v.co.x + 0.120) / 0.240
            v_coord = (v.co.y + 0.120) / 0.240
            loop[uv_layer].uv = (u, v_coord)

    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    mesh = bpy.data.meshes.new("Ludo_Board_Plinth_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))

    obj = bpy.data.objects.new("Ludo_Board_Plinth", mesh)
    obj.location = (0.0, 0.0, 0.0)
    obj.rotation_euler = (0.0, 0.0, 0.0)  # Dynamic diamond presentation relative to -135° camera

    mat_board = create_board_material(albedo_path, mask_path)
    mat_tape = create_bookcloth_material()
    mat_backing = create_plinth_backing_material()
    obj.data.materials.append(mat_board)
    obj.data.materials.append(mat_tape)
    obj.data.materials.append(mat_backing)

    wn = obj.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
    wn.weight = 50
    wn.keep_sharp = True

    return obj


def build_hero_die() -> bpy.types.Object:
    """
    Constructs the 20x20x20 mm Ivory Resin Die with:
    - 1.15 mm G2-continuous rounded bevel across all 12 edges
    - 21 concave spherical pips with liquid enamel material assignment
    - Standard 7-sum numeric layout (Zenith Face 6)
    - Posed at (+14.0 mm, -8.0 mm, +12.45 mm) with +18.5° yaw
    """
    bpy.ops.mesh.primitive_cube_add(size=0.020, location=(0.0, 0.0, 0.0))
    die_obj = bpy.context.active_object
    die_obj.name = "Hero_Die_Ivory_Resin"

    mat_resin = create_ivory_resin_material()
    mat_enamel = create_pip_enamel_material()
    die_obj.data.materials.append(mat_resin)   # Slot 0
    die_obj.data.materials.append(mat_enamel)  # Slot 1

    # Apply 1.15 mm Bevel modifier (5 segments for smooth G2 curvature)
    bev = die_obj.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.00115
    bev.segments = 5
    bev.profile = 0.50
    bev.limit_method = "ANGLE"
    bev.angle_limit = math.radians(30.0)
    bev.miter_outer = "MITER_SHARP"
    bev.miter_inner = "MITER_SHARP"

    bpy.context.view_layer.objects.active = die_obj
    bpy.ops.object.modifier_apply(modifier="Bevel")

    # Generate 21 Pip Cutters
    R_pip = 0.0018906
    offset = 0.0012706

    cutter_mesh = bpy.data.meshes.new("PipCuttersMesh")
    bm_cutters = bmesh.new()

    pips_per_face = {
        # Face 6: +Z (Zenith, 2 columns of 3)
        "+Z": [
            (-0.003, -0.0062), (-0.003, 0.0), (-0.003, 0.0062),
            (0.003, -0.0062), (0.003, 0.0), (0.003, 0.0062),
        ],
        # Face 1: -Z (Nadir, 1 center)
        "-Z": [(0.0, 0.0)],
        # Face 2: +Y (North, 2 diagonal)
        "+Y": [(0.003, 0.003), (-0.003, -0.003)],
        # Face 5: -Y (South, 4 corners + 1 center)
        "-Y": [(-0.003, -0.003), (-0.003, 0.003), (0.003, -0.003), (0.003, 0.003), (0.0, 0.0)],
        # Face 3: +X (East, 3 diagonal)
        "+X": [(-0.003, -0.003), (0.0, 0.0), (0.003, 0.003)],
        # Face 4: -X (West, 4 corners)
        "-X": [(-0.003, -0.003), (-0.003, 0.003), (0.003, -0.003), (0.003, 0.003)],
    }

    face_axes = {
        "+Z": (Vector((0, 0, 1)), Vector((1, 0, 0)), Vector((0, 1, 0))),
        "-Z": (Vector((0, 0, -1)), Vector((1, 0, 0)), Vector((0, -1, 0))),
        "+Y": (Vector((0, 1, 0)), Vector((1, 0, 0)), Vector((0, 0, 1))),
        "-Y": (Vector((0, -1, 0)), Vector((-1, 0, 0)), Vector((0, 0, 1))),
        "+X": (Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))),
        "-X": (Vector((-1, 0, 0)), Vector((0, -1, 0)), Vector((0, 0, 1))),
    }

    for face, coords in pips_per_face.items():
        normal, u_axis, v_axis = face_axes[face]
        face_center = normal * 0.010
        for u, v in coords:
            sphere_center = face_center + u_axis * u + v_axis * v + normal * offset
            bmesh.ops.create_uvsphere(
                bm_cutters,
                u_segments=24,
                v_segments=16,
                radius=R_pip,
                matrix=Matrix.Translation(sphere_center),
            )

    bm_cutters.to_mesh(cutter_mesh)
    bm_cutters.free()

    cutter_obj = bpy.data.objects.new("PipCutters", cutter_mesh)
    bpy.context.scene.collection.objects.link(cutter_obj)
    cutter_obj.data.materials.append(mat_enamel)

    bool_mod = die_obj.modifiers.new("PipDifference", "BOOLEAN")
    bool_mod.operation = "DIFFERENCE"
    bool_mod.object = cutter_obj
    bool_mod.solver = "EXACT"

    bpy.context.view_layer.objects.active = die_obj
    bpy.ops.object.modifier_apply(modifier="PipDifference")

    bpy.data.objects.remove(cutter_obj)
    bpy.data.meshes.remove(cutter_mesh)

    die_obj.data.polygons.foreach_set("use_smooth", [True] * len(die_obj.data.polygons))
    wn = die_obj.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
    wn.weight = 50
    wn.keep_sharp = True

    # Posed at (+14.0 mm, -8.0 mm, +12.45 mm) with +18.5° yaw
    die_obj.location = (0.014, -0.008, 0.0025 - 0.00005 + 0.010)
    die_obj.rotation_euler = (0.0, 0.0, math.radians(18.5))

    return die_obj


# ==============================================================================
# 4. LIGHTING & CAMERA SETUP
# ==============================================================================

def setup_chiaroscuro_lighting():
    """Sets up the theatrical dual-spotlight system against pure pitch-black void."""
    world = bpy.context.scene.world
    if world is None:
        world = bpy.data.worlds.new("Void_World")
        bpy.context.scene.world = world
    world.use_nodes = True
    wnodes = world.node_tree.nodes
    wnodes.clear()
    w_out = wnodes.new("ShaderNodeOutputWorld")
    w_bg = wnodes.new("ShaderNodeBackground")
    w_bg.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    w_bg.inputs["Strength"].default_value = 0.0
    world.node_tree.links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    # 4.1 Master Key Spotlight (Theatrical Snoot)
    # Balanced intensity (70W) with crisp contact shadow and smooth falloff
    key_data = bpy.data.lights.new("LGT_Key_Snoot_Data", "SPOT")
    key_data.energy = 70.0
    key_data.color = (1.0, 0.945, 0.882)  # ~4600K warm neutral
    key_data.spot_size = math.radians(38.0)
    key_data.spot_blend = 0.40
    key_data.shadow_soft_size = 0.009  # 9 mm emitter radius for crisp contact shadow

    key_obj = bpy.data.objects.new("LGT_Key_Snoot", key_data)
    key_obj.location = (-0.24, -0.36, 0.54)
    key_tgt = Vector((0.014, -0.008, 0.025))
    key_dir = key_tgt - key_obj.location
    key_obj.rotation_euler = key_dir.to_track_quat("-Z", "Y").to_euler()

    # 4.2 Secondary Grazing Rim Spotlight (Kicker)
    # Coordinates: (+0.32, +0.38, 0.22), Target: (+0.014, -0.008, +0.035)
    rim_data = bpy.data.lights.new("LGT_Rim_Kicker_Data", "SPOT")
    rim_data.energy = 18.0
    rim_data.color = (0.850, 0.910, 1.000)  # ~6800K cool daylight blue
    rim_data.spot_size = math.radians(22.0)
    rim_data.spot_blend = 0.35
    rim_data.shadow_soft_size = 0.005  # 5 mm emitter radius

    rim_obj = bpy.data.objects.new("LGT_Rim_Kicker", rim_data)
    rim_obj.location = (0.32, 0.38, 0.22)
    rim_tgt = Vector((0.014, -0.008, 0.035))
    rim_dir = rim_tgt - rim_obj.location
    rim_obj.rotation_euler = rim_dir.to_track_quat("-Z", "Y").to_euler()

    return key_obj, rim_obj


def setup_cinematic_camera(focus_target: bpy.types.Object) -> bpy.types.Object:
    """
    Sets up the 85mm Macro Prime camera on 35mm full-frame sensor.
    Positioned to create a balanced diamond perspective occupying ~68% of vertical frame.
    """
    cam_data = bpy.data.cameras.new("Camera_Hero_85mm_Data")
    cam_data.lens = 85.0
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0

    cam_data.dof.use_dof = True
    cam_data.dof.focus_object = focus_target
    cam_data.dof.focus_distance = 0.822
    cam_data.dof.aperture_fstop = 5.6

    cam_obj = bpy.data.objects.new("Camera_Hero_85mm", cam_data)
    # Balanced diamond azimuth (-135° in world space)
    cam_obj.location = (-0.550, -0.550, 0.480)

    # Aimed toward the die / central star nexus
    cam_tgt = Vector((0.008, -0.004, 0.012))
    cam_dir = cam_tgt - cam_obj.location
    cam_obj.rotation_euler = cam_dir.to_track_quat("-Z", "Y").to_euler()

    bpy.context.scene.camera = cam_obj
    return cam_obj


# ==============================================================================
# 5. RENDER SETTINGS & SCENE BUILD
# ==============================================================================

def configure_render_settings():
    """Configures Cycles, AgX color management, bounces, and widescreen resolution."""
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"

    # Cycles Light Paths & Clamping
    scene.cycles.max_bounces = 24
    scene.cycles.diffuse_bounces = 16
    scene.cycles.glossy_bounces = 16
    scene.cycles.transmission_bounces = 12
    scene.cycles.volume_bounces = 4
    scene.cycles.transparent_max_bounces = 8
    scene.cycles.sample_clamp_indirect = 10.0

    # Sampling & Denoising
    scene.cycles.samples = 128
    scene.cycles.preview_samples = 32
    scene.cycles.use_denoising = True

    # Color Management (AgX High Dynamic Range)
    scene.display_settings.display_device = "sRGB"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.15

    # Widescreen 16:9 format
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100


def build_scene():
    """Master build routine creating the complete 3D environment."""
    print("Building The Archival Chiaroscuro Master...")
    st.reset()

    # 1. Output textures directory
    output_dir = Path(__file__).resolve().parent
    albedo_path, mask_path = generate_ludo_textures(output_dir)

    # 2. Scene Collections
    col_board = st.ensure_collection("ENV_ARCHITECTURE")
    col_props = st.ensure_collection("ENV_PROPS")
    col_lighting = st.ensure_collection("ENV_LIGHTING")
    col_cameras = st.ensure_collection("ENV_CAMERAS")

    # 3. Build Plinth
    plinth_obj = build_ludo_board_plinth(albedo_path, mask_path)
    col_board.objects.link(plinth_obj)

    # 4. Build Hero Die
    die_obj = build_hero_die()
    col_props.objects.link(die_obj)

    # 5. Lighting
    key_light, rim_light = setup_chiaroscuro_lighting()
    col_lighting.objects.link(key_light)
    col_lighting.objects.link(rim_light)

    # 6. Camera
    cam_obj = setup_cinematic_camera(focus_target=die_obj)
    col_cameras.objects.link(cam_obj)

    # 7. Render Settings
    configure_render_settings()

    # 8. Export scene.blend with all packed resources
    blend_path = st.export_blend("scene.blend", pack=True)
    print(f"Scene successfully created and exported to: {blend_path}")


if __name__ == "__main__":
    build_scene()
