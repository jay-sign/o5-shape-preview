"""
DEEP SPACE VESSEL INTERIOR - MASTER AAA PRODUCTION PROCEDURAL GENERATOR
Target: Blender 5.0 / bpy / shape_tools
Faithfully reproduces all 5 reference images in one unified, seamlessly connected 3D environment:
- Module A: Arterial Bulkhead Corridor (Reference 1 Match)
- Module B: Avionics & Operations Bay (Reference 2 Match)
- Module C: Security Airlock & Utility Portal (Reference 3 Match)
- Module D: Crew Habitation & Stasis Niche (Reference 4 Match)
- Module E: Tactical Briefing & Mess Lounge (Reference 5 Match)
"""

import bpy
import bmesh
import math
import os
import random
import shape_tools as st
from mathutils import Vector, Matrix, Euler

def build_scene():
    st.reset()
    
    # -------------------------------------------------------------------------
    # 1. SCENE COLLECTIONS
    # -------------------------------------------------------------------------
    col_struct   = st.ensure_collection("ENV_STRUCTURE")
    col_avionics = st.ensure_collection("ENV_AVIONICS")
    col_doors    = st.ensure_collection("ENV_DOORS")
    col_hab      = st.ensure_collection("ENV_HABITATION")
    col_briefing = st.ensure_collection("ENV_BRIEFING")
    col_conduits = st.ensure_collection("ENV_CONDUITS")
    col_lighting = st.ensure_collection("ENV_LIGHTING")
    col_cameras  = st.ensure_collection("ENV_CAMERAS")
    col_space    = st.ensure_collection("ENV_SPACE_VISTA")

    # -------------------------------------------------------------------------
    # 2. ULTRA HIGH-DENSITY PROCEDURAL SCI-FI TEXTURES
    # -------------------------------------------------------------------------
    def generate_avionics_upper_hud_texture():
        name = "Tex_HUD_Avionics_Upper"
        w, h = 2048, 1024
        img = bpy.data.images.get(name)
        if not img:
            img = bpy.data.images.new(name, width=w, height=h, alpha=True)
        pixels = [0.0] * (w * h * 4)
        
        for y in range(h):
            grid_y = 1 if (y % 32 == 0 or y % 128 == 0) else 0
            row_idx = y * w * 4
            for x in range(w):
                grid_x = 1 if (x % 32 == 0 or x % 128 == 0) else 0
                idx = row_idx + x * 4
                if grid_x or grid_y:
                    pixels[idx]   = 0.015
                    pixels[idx+1] = 0.025
                    pixels[idx+2] = 0.040
                else:
                    pixels[idx]   = 0.008
                    pixels[idx+1] = 0.012
                    pixels[idx+2] = 0.018
                pixels[idx+3] = 1.0
                
        def fill_box(x1, y1, x2, y2, r, g, b, a=1.0):
            x1_c = max(0, min(w, int(x1)))
            x2_c = max(0, min(w, int(x2)))
            y1_c = max(0, min(h, int(y1)))
            y2_c = max(0, min(h, int(y2)))
            for py in range(y1_c, y2_c):
                row_idx = py * w * 4
                for px in range(x1_c, x2_c):
                    i = row_idx + px * 4
                    pixels[i]   = r
                    pixels[i+1] = g
                    pixels[i+2] = b
                    pixels[i+3] = a

        def stroke_box(x1, y1, x2, y2, thick, r, g, b):
            fill_box(x1, y1, x2, y1 + thick, r, g, b)
            fill_box(x1, y2 - thick, x2, y2, r, g, b)
            fill_box(x1, y1, x1 + thick, y2, r, g, b)
            fill_box(x2 - thick, y1, x2, y2, r, g, b)

        def stroke_circle(cx, cy, r_rad, thick, r, g, b):
            r_in_sq = (r_rad - thick)**2
            r_out_sq = (r_rad + thick)**2
            min_y = max(0, int(cy - r_rad - thick - 1))
            max_y = min(h, int(cy + r_rad + thick + 1))
            min_x = max(0, int(cx - r_rad - thick - 1))
            max_x = min(w, int(cx + r_rad + thick + 1))
            for py in range(min_y, max_y):
                dy_sq = (py - cy)**2
                row_idx = py * w * 4
                for px in range(min_x, max_x):
                    d_sq = (px - cx)**2 + dy_sq
                    if r_in_sq <= d_sq <= r_out_sq:
                        i = row_idx + px * 4
                        pixels[i]   = r
                        pixels[i+1] = g
                        pixels[i+2] = b
                        pixels[i+3] = 1.0

        # Left Radar / Target Sweep
        stroke_box(40, 40, 680, 984, 4, 0.0, 0.75, 0.95)
        fill_box(50, 930, 320, 970, 0.0, 0.85, 1.0)
        rcx, rcy = 360, 520
        stroke_circle(rcx, rcy, 320, 3, 0.0, 0.85, 1.0)
        stroke_circle(rcx, rcy, 240, 2, 0.0, 0.70, 0.90)
        stroke_circle(rcx, rcy, 160, 2, 0.0, 0.80, 0.95)
        stroke_circle(rcx, rcy, 80,  2, 0.0, 0.90, 1.0)
        stroke_circle(rcx, rcy, 15,  3, 0.9, 0.95, 1.0)
        fill_box(rcx - 320, rcy - 1, rcx + 320, rcy + 2, 0.0, 0.80, 1.0)
        fill_box(rcx - 1, rcy - 320, rcx + 2, rcy + 320, 0.0, 0.80, 1.0)
        for deg in range(0, 360, 15):
            rad = math.radians(deg)
            tx1 = int(rcx + 310 * math.cos(rad))
            ty1 = int(rcy + 310 * math.sin(rad))
            tx2 = int(rcx + 320 * math.cos(rad))
            ty2 = int(rcy + 320 * math.sin(rad))
            fill_box(min(tx1, tx2)-1, min(ty1, ty2)-1, max(tx1, tx2)+2, max(ty1, ty2)+2, 0.9, 0.95, 1.0)
        for i in range(5):
            ang = 0.8 + i * 1.1
            tx = int(rcx + 180 * math.cos(ang))
            ty = int(rcy + 180 * math.sin(ang))
            stroke_circle(tx, ty, 18, 2, 1.0, 0.15, 0.35)
            fill_box(tx - 3, ty - 3, tx + 3, ty + 3, 1.0, 0.2, 0.4)

        # Center Reactor Thermals & Spectrum Heat Bars
        stroke_box(720, 40, 1360, 984, 4, 0.85, 0.05, 0.35)
        fill_box(730, 930, 1020, 970, 1.0, 0.05, 0.40)
        for i in range(36):
            bx = 750 + i * 16
            bh = int(80 + 260 * abs(math.sin(i * 0.35 + 0.8)))
            fill_box(bx, 280, bx + 11, 280 + bh, 1.0, 0.05, 0.38)
            fill_box(bx, 280 + bh + 4, bx + 11, 280 + bh + 10, 1.0, 0.85, 0.95)
        for px in range(750, 1330):
            y1 = int(720 + 75 * math.sin(px * 0.025) * math.cos(px * 0.008))
            y2 = int(720 + 45 * math.sin(px * 0.045 + 1.2))
            for dy in range(-2, 3):
                if 0 <= y1 + dy < h:
                    i = (y1 + dy) * w * 4 + px * 4
                    pixels[i] = 1.0; pixels[i+1] = 0.1; pixels[i+2] = 0.45; pixels[i+3] = 1.0
                if 0 <= y2 + dy < h:
                    i = (y2 + dy) * w * 4 + px * 4
                    pixels[i] = 0.0; pixels[i+1] = 0.85; pixels[i+2] = 1.0; pixels[i+3] = 1.0
        for row in range(4):
            for col in range(10):
                hx = 755 + col * 56
                hy = 100 + row * 34
                stroke_box(hx, hy, hx + 48, hy + 26, 2, 0.9, 0.15, 0.45)
                if (row * 3 + col) % 4 == 0:
                    fill_box(hx + 4, hy + 4, hx + 44, hy + 22, 1.0, 0.8, 0.9)
                elif (row * 3 + col) % 3 == 0:
                    fill_box(hx + 4, hy + 4, hx + 44, hy + 22, 0.0, 0.8, 1.0)

        # Right Alphanumeric & Telemetry Hex Logs
        stroke_box(1400, 40, 2008, 984, 4, 0.0, 0.75, 0.95)
        fill_box(1410, 930, 1720, 970, 0.0, 0.85, 1.0)
        for row in range(24):
            for col in range(8):
                gx = 1430 + col * 68
                gy = 100 + row * 32
                if (row + col * 3) % 5 == 0:
                    fill_box(gx, gy, gx + 52, gy + 18, 0.95, 0.98, 1.0)
                elif (row + col * 3) % 2 == 0:
                    fill_box(gx, gy, gx + 52, gy + 18, 0.0, 0.80, 0.95)
                else:
                    fill_box(gx, gy, gx + 52, gy + 18, 0.05, 0.35, 0.50)

        stroke_box(16, 16, w - 16, h - 16, 6, 0.0, 0.85, 1.0)
        img.pixels = pixels
        img.pack()
        return img

    def generate_avionics_lower_hud_texture():
        name = "Tex_HUD_Avionics_Lower"
        w, h = 2048, 512
        img = bpy.data.images.get(name)
        if not img:
            img = bpy.data.images.new(name, width=w, height=h, alpha=True)
        pixels = [0.0] * (w * h * 4)
        
        for y in range(h):
            row_idx = y * w * 4
            for x in range(w):
                idx = row_idx + x * 4
                pixels[idx]   = 0.008
                pixels[idx+1] = 0.012
                pixels[idx+2] = 0.020
                pixels[idx+3] = 1.0

        def fill_box(x1, y1, x2, y2, r, g, b):
            x1_c = max(0, min(w, int(x1)))
            x2_c = max(0, min(w, int(x2)))
            y1_c = max(0, min(h, int(y1)))
            y2_c = max(0, min(h, int(y2)))
            for py in range(y1_c, y2_c):
                row_idx = py * w * 4
                for px in range(x1_c, x2_c):
                    i = row_idx + px * 4
                    pixels[i]   = r
                    pixels[i+1] = g
                    pixels[i+2] = b
                    pixels[i+3] = 1.0

        for px in range(60, w - 60):
            y1 = int(256 + 70 * math.sin(px * 0.03) * math.cos(px * 0.007))
            y2 = int(256 + 40 * math.sin(px * 0.065 + 0.8))
            for dy in range(-2, 3):
                if 0 <= y1 + dy < h:
                    i = (y1 + dy) * w * 4 + px * 4
                    pixels[i] = 0.0; pixels[i+1] = 0.90; pixels[i+2] = 1.0; pixels[i+3] = 1.0
                if 0 <= y2 + dy < h:
                    i = (y2 + dy) * w * 4 + px * 4
                    pixels[i] = 1.0; pixels[i+1] = 0.15; pixels[i+2] = 0.40; pixels[i+3] = 1.0

        for col in range(24):
            bx = 60 + col * 80
            fill_box(bx, 40, bx + 65, 80, 0.0, 0.75, 0.95)
            fill_box(bx, 430, bx + 65, 470, 0.95, 0.98, 1.0)
            if col % 3 == 0:
                fill_box(bx, 90, bx + 65, 120, 1.0, 0.1, 0.35)

        img.pixels = pixels
        img.pack()
        return img

    def generate_micro_grid_texture():
        name = "Tex_MicroGrid_Ceiling"
        w, h = 1024, 1024
        img = bpy.data.images.get(name)
        if not img:
            img = bpy.data.images.new(name, width=w, height=h, alpha=True)
        pixels = [0.0] * (w * h * 4)
        
        cell_size = 16
        for y in range(h):
            cy = (y // cell_size) % 2
            row_idx = y * w * 4
            for x in range(w):
                cx = (x // cell_size) % 2
                idx = row_idx + x * 4
                if cx == cy:
                    pixels[idx]   = 0.98
                    pixels[idx+1] = 0.99
                    pixels[idx+2] = 1.00
                else:
                    pixels[idx]   = 0.18
                    pixels[idx+1] = 0.22
                    pixels[idx+2] = 0.28
                pixels[idx+3] = 1.0

        img.pixels = pixels
        img.pack()
        return img

    def generate_tactical_holo_texture():
        name = "Tex_Tactical_Table_Holo"
        w, h = 1024, 1024
        img = bpy.data.images.get(name)
        if not img:
            img = bpy.data.images.new(name, width=w, height=h, alpha=True)
        pixels = [0.0] * (w * h * 4)
        
        for y in range(h):
            grid_y = 1 if y % 64 == 0 else 0
            row_idx = y * w * 4
            for x in range(w):
                grid_x = 1 if x % 64 == 0 else 0
                idx = row_idx + x * 4
                if grid_x or grid_y:
                    pixels[idx]   = 0.03
                    pixels[idx+1] = 0.08
                    pixels[idx+2] = 0.12
                else:
                    pixels[idx]   = 0.008
                    pixels[idx+1] = 0.012
                    pixels[idx+2] = 0.018
                pixels[idx+3] = 1.0

        def stroke_circle(cx, cy, r_rad, thick, r, g, b):
            r_in_sq = (r_rad - thick)**2
            r_out_sq = (r_rad + thick)**2
            for py in range(max(0, int(cy - r_rad - thick - 1)), min(h, int(cy + r_rad + thick + 1))):
                dy_sq = (py - cy)**2
                row_idx = py * w * 4
                for px in range(max(0, int(cx - r_rad - thick - 1)), min(w, int(cx + r_rad + thick + 1))):
                    d_sq = (px - cx)**2 + dy_sq
                    if r_in_sq <= d_sq <= r_out_sq:
                        i = row_idx + px * 4
                        pixels[i] = r; pixels[i+1] = g; pixels[i+2] = b; pixels[i+3] = 1.0

        cx, cy = 512, 512
        stroke_circle(cx, cy, 420, 3, 0.0, 0.85, 1.0)
        stroke_circle(cx, cy, 320, 2, 0.0, 0.70, 0.90)
        stroke_circle(cx, cy, 210, 2, 1.0, 0.15, 0.40)
        stroke_circle(cx, cy, 110, 2, 0.0, 0.90, 1.0)
        stroke_circle(cx, cy, 25,  3, 0.95, 0.98, 1.0)
        
        for deg in range(0, 360, 30):
            rad = math.radians(deg)
            for dist in range(30, 420, 4):
                px = int(cx + dist * math.cos(rad))
                py = int(cy + dist * math.sin(rad))
                if 0 <= px < w and 0 <= py < h:
                    i = py * w * 4 + px * 4
                    pixels[i] = 0.0; pixels[i+1] = 0.85; pixels[i+2] = 1.0; pixels[i+3] = 1.0

        img.pixels = pixels
        img.pack()
        return img

    def generate_starfield_texture():
        name = "Tex_DeepSpace_Stars"
        w, h = 2048, 2048
        img = bpy.data.images.get(name)
        if not img:
            img = bpy.data.images.new(name, width=w, height=h, alpha=True)
        rnd = random.Random(42)
        pixels = [0.0] * (w * h * 4)
        
        for y in range(h):
            row_idx = y * w * 4
            ny = (y / h - 0.5) * 2.0
            for x in range(w):
                nx = (x / w - 0.5) * 2.0
                neb = 0.040 * math.exp(-(nx**2 + ny**2)*1.2)
                idx = row_idx + x * 4
                pixels[idx]   = neb * 0.4
                pixels[idx+1] = neb * 0.8
                pixels[idx+2] = neb * 1.5
                pixels[idx+3] = 1.0
                
        for _ in range(12000):
            sx = rnd.randint(2, w - 3)
            sy = rnd.randint(2, h - 3)
            bright = rnd.uniform(0.7, 1.0)
            if rnd.random() < 0.12:
                bright = rnd.uniform(2.5, 5.0)
            r_col = bright * rnd.uniform(0.85, 1.0)
            g_col = bright * rnd.uniform(0.90, 1.0)
            b_col = bright * 1.0
            
            i = (sy * w + sx) * 4
            pixels[i]   = min(1.0, pixels[i] + r_col)
            pixels[i+1] = min(1.0, pixels[i+1] + g_col)
            pixels[i+2] = min(1.0, pixels[i+2] + b_col)
            
            if bright > 0.8:
                for dx, dy in [(-1,0),(1,0),(0,-1),(0,1)]:
                    ni = ((sy+dy)*w + (sx+dx)) * 4
                    pixels[ni]   = min(1.0, pixels[ni] + r_col * 0.45)
                    pixels[ni+1] = min(1.0, pixels[ni+1] + g_col * 0.45)
                    pixels[ni+2] = min(1.0, pixels[ni+2] + b_col * 0.45)

        img.pixels = pixels
        img.pack()
        return img

    tex_hud_upper   = generate_avionics_upper_hud_texture()
    tex_hud_lower   = generate_avionics_lower_hud_texture()
    tex_microgrid   = generate_micro_grid_texture()
    tex_table_holo  = generate_tactical_holo_texture()
    tex_stars       = generate_starfield_texture()

    # -------------------------------------------------------------------------
    # 3. ADVANCED AAA PBR MATERIALS
    # -------------------------------------------------------------------------
    def get_or_create_mat(name):
        mat = bpy.data.materials.get(name)
        if not mat:
            mat = bpy.data.materials.new(name)
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        return mat, nodes, links

    # M01: Gunmetal Matte Industrial Hull (#1B1E22, Met 0.85, Rough 0.44)
    mat_hull, n, l = get_or_create_mat("M01_Gunmetal_Hull")
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.085, 0.095, 0.108, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.85
    bsdf.inputs["Roughness"].default_value = 0.44
    bump = n.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.012
    noise_bump = n.new("ShaderNodeTexNoise")
    noise_bump.inputs["Scale"].default_value = 180.0
    tex_coord = n.new("ShaderNodeTexCoord")
    l.new(tex_coord.outputs["Object"], noise_bump.inputs["Vector"])
    l.new(noise_bump.outputs["Fac"], bump.inputs["Height"])
    l.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # M01_Dark: Darker Structural Accent (#101215, Met 0.90, Rough 0.48)
    mat_hull_dark, n, l = get_or_create_mat("M01_Hull_Dark")
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.045, 0.052, 0.060, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.90
    bsdf.inputs["Roughness"].default_value = 0.48
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # M02: Deck Plate (#141618, Met 0.75, Rough 0.38)
    mat_deck, n, l = get_or_create_mat("M02_Deck_Plate")
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.065, 0.075, 0.085, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.75
    bsdf.inputs["Roughness"].default_value = 0.38
    bump_d = n.new("ShaderNodeBump")
    bump_d.inputs["Strength"].default_value = 0.020
    noise_deck = n.new("ShaderNodeTexNoise")
    noise_deck.inputs["Scale"].default_value = 220.0
    l.new(tex_coord.outputs["Object"], noise_deck.inputs["Vector"])
    l.new(noise_deck.outputs["Fac"], bump_d.inputs["Height"])
    l.new(bump_d.outputs["Normal"], bsdf.inputs["Normal"])
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # M03: Crimson Blast Armor Enamel (#541014, Met 0.18, Rough 0.32)
    mat_crimson, n, l = get_or_create_mat("M03_Crimson_Blast_Enamel")
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.38, 0.048, 0.065, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.18
    bsdf.inputs["Roughness"].default_value = 0.32
    bsdf.inputs["Specular IOR Level"].default_value = 0.75
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # M04: Dark Anodized Crimson Aluminum (#68141A, Met 1.0, Rough 0.26, Aniso 0.65)
    mat_anodized, n, l = get_or_create_mat("M04_Crimson_Anodized_Rail")
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.42, 0.060, 0.088, 1.0)
    bsdf.inputs["Metallic"].default_value = 1.0
    bsdf.inputs["Roughness"].default_value = 0.26
    bsdf.inputs["Anisotropic"].default_value = 0.65
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # M05_Upper: HUD Displays (Multi-Spectrum Holographic HUD)
    mat_hud_upper, n, l = get_or_create_mat("M05_HUD_Upper_Display")
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.010, 0.015, 0.025, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.06
    tex_node = n.new("ShaderNodeTexImage")
    tex_node.image = tex_hud_upper
    l.new(tex_node.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 8.5
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # M05_Lower: HUD Displays (Lower Telemetry)
    mat_hud_lower, n, l = get_or_create_mat("M05_HUD_Lower_Display")
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.010, 0.015, 0.025, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.06
    tex_node = n.new("ShaderNodeTexImage")
    tex_node.image = tex_hud_lower
    l.new(tex_node.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 7.0
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # M05_Table: Tactical Holo Display for Table
    mat_table_holo, n, l = get_or_create_mat("M05_Table_Holo_Display")
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.010, 0.015, 0.025, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.08
    tex_node = n.new("ShaderNodeTexImage")
    tex_node.image = tex_table_holo
    l.new(tex_node.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 8.0
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # M06: Overhead Troffer Diffusers (5700K Daylight White)
    mat_troffer, n, l = get_or_create_mat("M06_Troffer_Diffuser")
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.92, 0.96, 1.0, 1.0)
    bsdf.inputs["Emission Color"].default_value = (0.92, 0.96, 1.0, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 18.0
    bsdf.inputs["Roughness"].default_value = 0.18
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # M07: Cyan Navigation Kick-Plates (#00D4FF, 470nm)
    mat_cyan_led, n, l = get_or_create_mat("M07_Cyan_KickLED")
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.0, 0.84, 1.0, 1.0)
    bsdf.inputs["Emission Color"].default_value = (0.0, 0.84, 1.0, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 28.0
    bsdf.inputs["Roughness"].default_value = 0.08
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # M07_Red: Hazard Warning Beacon (#FF1515, 630nm)
    mat_red_beacon, n, l = get_or_create_mat("M07_Red_Hazard_Beacon")
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (1.0, 0.03, 0.03, 1.0)
    bsdf.inputs["Emission Color"].default_value = (1.0, 0.03, 0.03, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 38.0
    bsdf.inputs["Roughness"].default_value = 0.12
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # M08: Micro-Grid Acoustic Ceiling Diffuser
    mat_micro_grid, n, l = get_or_create_mat("M08_Micro_Grid_Diffuser")
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    tex_node = n.new("ShaderNodeTexImage")
    tex_node.image = tex_microgrid
    l.new(tex_node.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 12.0
    bsdf.inputs["Base Color"].default_value = (0.85, 0.88, 0.92, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.25
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # M09: Deep Space Observation Glass (Crystal clear with subtle 8% specular sheen)
    mat_space_glass, n, l = get_or_create_mat("M09_Space_Glazing")
    out = n.new("ShaderNodeOutputMaterial")
    mix_node = n.new("ShaderNodeMixShader")
    trans_node = n.new("ShaderNodeBsdfTransparent")
    gloss_node = n.new("ShaderNodeBsdfGlossy")
    gloss_node.inputs["Roughness"].default_value = 0.02
    gloss_node.inputs["Color"].default_value = (0.90, 0.95, 1.0, 1.0)
    mix_node.inputs["Fac"].default_value = 0.08
    l.new(trans_node.outputs["BSDF"], mix_node.inputs[1])
    l.new(gloss_node.outputs["BSDF"], mix_node.inputs[2])
    l.new(mix_node.outputs["Shader"], out.inputs["Surface"])

    # M10: Space Starfield Backdrop
    mat_starfield, n, l = get_or_create_mat("M10_Starfield_Backdrop")
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    tex_node = n.new("ShaderNodeTexImage")
    tex_node.image = tex_stars
    l.new(tex_node.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 3.5
    bsdf.inputs["Base Color"].default_value = (0.001, 0.0015, 0.003, 1.0)
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # M11: Satin Aluminum for Chair Skeleton (#A0A5AA, Met 0.92, Rough 0.22)
    mat_chair_metal, n, l = get_or_create_mat("M11_Chair_Metal")
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.70, 0.72, 0.74, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.92
    bsdf.inputs["Roughness"].default_value = 0.22
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # M12: Ballistic Charcoal Fabric Cushion
    mat_cushion, n, l = get_or_create_mat("M12_Chair_Cushion")
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.075, 0.082, 0.092, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.04
    bsdf.inputs["Roughness"].default_value = 0.75
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # M13: Insulated Coolant Pipe
    mat_pipe_coolant, n, l = get_or_create_mat("M13_Pipe_Coolant")
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.11, 0.12, 0.14, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.80
    bsdf.inputs["Roughness"].default_value = 0.38
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # -------------------------------------------------------------------------
    # 4. HARD-SURFACE GEOMETRY & ARCHITECTURE BUILDERS
    # -------------------------------------------------------------------------
    def create_mesh_obj(name, bm, collection, material=None):
        mesh = bpy.data.meshes.new(name + "_Mesh")
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        collection.objects.link(obj)
        if material:
            obj.data.materials.append(material)
        return obj

    # --- BULKHEAD RING GENERATOR (Reference 1 Match) ---
    def build_bulkhead_ring(name, y_pos, collection, has_kick_lights=True, has_red_beacon=False):
        """Constructs ultra-detailed stadium-aperture bulkhead ring frame with concentric collars and kick lights."""
        bm = bmesh.new()
        
        outer_w = 2.80
        outer_h = 2.80
        chamfer = 0.35
        inner_r = 1.225
        inner_cz = 1.35
        depth = 0.20
        half_d = depth / 2.0
        
        hw = outer_w / 2.0
        outer_pts = [
            (-hw, 0.0),
            (-hw, outer_h - chamfer),
            (-hw + chamfer, outer_h),
            (hw - chamfer, outer_h),
            (hw, outer_h - chamfer),
            (hw, 0.0),
        ]
        
        num_arc = 32
        inner_pts = []
        for i in range(num_arc + 1):
            theta = math.pi * (i / num_arc)
            px = inner_r * math.cos(theta)
            pz = inner_cz + inner_r * math.sin(theta)
            inner_pts.append((px, pz))
            
        inner_pts.append((-0.675, 0.0))
        inner_pts.insert(0, (0.675, 0.0))
        
        vf_out = [bm.verts.new((x, y_pos - half_d, z)) for x, z in outer_pts]
        vb_out = [bm.verts.new((x, y_pos + half_d, z)) for x, z in outer_pts]
        vf_in  = [bm.verts.new((x, y_pos - half_d, z)) for x, z in inner_pts]
        vb_in  = [bm.verts.new((x, y_pos + half_d, z)) for x, z in inner_pts]
        
        for i in range(len(outer_pts) - 1):
            bm.faces.new([vf_out[i], vf_out[i+1], vb_out[i+1], vb_out[i]])
            
        for i in range(len(inner_pts) - 1):
            bm.faces.new([vf_in[i+1], vf_in[i], vb_in[i], vb_in[i+1]])
            
        bm.faces.new([vf_out[0], vf_out[1], vf_in[-2], vf_in[-1]])
        bm.faces.new([vf_out[5], vf_in[0], vf_in[1], vf_out[4]])
        bm.faces.new([vf_out[1], vf_out[2], vf_in[len(inner_pts)//2 + 7], vf_in[-2]])
        bm.faces.new([vf_out[2], vf_out[3], vf_in[len(inner_pts)//2 - 7], vf_in[len(inner_pts)//2 + 7]])
        bm.faces.new([vf_out[3], vf_out[4], vf_in[1], vf_in[len(inner_pts)//2 - 7]])
        
        bm.faces.new([vb_out[1], vb_out[0], vb_in[-1], vb_in[-2]])
        bm.faces.new([vb_out[4], vb_out[5], vb_in[0], vb_in[1]])
        bm.faces.new([vb_out[2], vb_out[1], vb_in[-2], vb_in[len(inner_pts)//2 + 7]])
        bm.faces.new([vb_out[3], vb_out[2], vb_in[len(inner_pts)//2 + 7], vb_in[len(inner_pts)//2 - 7]])
        bm.faces.new([vb_out[4], vb_out[3], vb_in[len(inner_pts)//2 - 7], vb_in[1]])
        
        ring_obj = create_mesh_obj(name, bm, collection, mat_hull)
        
        # Concentric Stepped Outer Collar Ring
        bm_col = bmesh.new()
        c_depth = 0.24
        c_r_out = inner_r + 0.10
        c_r_in  = inner_r + 0.02
        num_c = 32
        vcf1, vcf2, vcb1, vcb2 = [], [], [], []
        for i in range(num_c + 1):
            theta = math.pi * (i / num_c)
            px_out = c_r_out * math.cos(theta)
            pz_out = inner_cz + c_r_out * math.sin(theta)
            px_in  = c_r_in * math.cos(theta)
            pz_in  = inner_cz + c_r_in * math.sin(theta)
            vcf1.append(bm_col.verts.new((px_out, y_pos - c_depth/2, pz_out)))
            vcf2.append(bm_col.verts.new((px_in,  y_pos - c_depth/2, pz_in)))
            vcb1.append(bm_col.verts.new((px_out, y_pos + c_depth/2, pz_out)))
            vcb2.append(bm_col.verts.new((px_in,  y_pos + c_depth/2, pz_in)))
            
        for i in range(num_c):
            bm_col.faces.new([vcf1[i], vcf1[i+1], vcf2[i+1], vcf2[i]])
            bm_col.faces.new([vcb2[i], vcb2[i+1], vcb1[i+1], vcb1[i]])
            bm_col.faces.new([vcf1[i], vcb1[i], vcb1[i+1], vcf1[i+1]])
            bm_col.faces.new([vcf2[i+1], vcb2[i+1], vcb2[i], vcf2[i]])
            
        create_mesh_obj(name + "_Collar", bm_col, collection, mat_hull_dark)
        
        # Inset Cyan Baseboard Kick-Lights
        if has_kick_lights:
            for side in [-1, 1]:
                hx = side * 0.95
                hz = 0.16
                bpy.ops.mesh.primitive_cube_add(size=1.0, location=(hx, y_pos, hz))
                box = bpy.context.active_object
                box.name = f"{name}_KickHousing_{'L' if side < 0 else 'R'}"
                box.scale = (0.16, 0.09, 0.14)
                collection.objects.link(box)
                bpy.context.scene.collection.objects.unlink(box)
                box.data.materials.append(mat_hull_dark)
                
                bpy.ops.mesh.primitive_cube_add(size=1.0, location=(hx - side * 0.02, y_pos - 0.05, hz))
                led = bpy.context.active_object
                led.name = f"{name}_KickLED_{'L' if side < 0 else 'R'}"
                led.scale = (0.12, 0.025, 0.09)
                collection.objects.link(led)
                bpy.context.scene.collection.objects.unlink(led)
                led.data.materials.append(mat_cyan_led)
                
                light_data = bpy.data.lights.new(name=f"{name}_CyanLight_{'L' if side < 0 else 'R'}", type='POINT')
                light_data.color = (0.0, 0.84, 1.0)
                light_data.energy = 16.0
                light_data.shadow_soft_size = 0.04
                light_obj = bpy.data.objects.new(name=f"{name}_CyanLightObj_{'L' if side < 0 else 'R'}", object_data=light_data)
                light_obj.location = (hx - side * 0.08, y_pos, hz + 0.02)
                col_lighting.objects.link(light_obj)

        # Hazard Warning Beacon (Right arch flank, Reference 1 Match)
        if has_red_beacon:
            bx = 1.06
            bz = 1.28
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(bx, y_pos - 0.06, bz))
            beacon_box = bpy.context.active_object
            beacon_box.name = f"{name}_HazardBeaconHousing"
            beacon_box.scale = (0.14, 0.12, 0.22)
            collection.objects.link(beacon_box)
            bpy.context.scene.collection.objects.unlink(beacon_box)
            beacon_box.data.materials.append(mat_hull_dark)
            
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(bx - 0.05, y_pos - 0.12, bz))
            red_lens = bpy.context.active_object
            red_lens.name = f"{name}_HazardBeaconLens"
            red_lens.scale = (0.08, 0.04, 0.16)
            collection.objects.link(red_lens)
            bpy.context.scene.collection.objects.unlink(red_lens)
            red_lens.data.materials.append(mat_red_beacon)
            
            red_light_data = bpy.data.lights.new(name=f"{name}_RedBeaconLight", type='POINT')
            red_light_data.color = (1.0, 0.03, 0.03)
            red_light_data.energy = 50.0
            red_light_data.shadow_soft_size = 0.06
            red_light_obj = bpy.data.objects.new(name=f"{name}_RedBeaconLightObj", object_data=red_light_data)
            red_light_obj.location = (bx - 0.18, y_pos - 0.20, bz)
            col_lighting.objects.link(red_light_obj)

        # Vertical grab handles on inner jambs
        for side in [-1, 1]:
            bpy.ops.mesh.primitive_cylinder_add(radius=0.016, depth=0.95, location=(side * 1.14, y_pos - 0.08, 1.25))
            handle = bpy.context.active_object
            handle.name = f"{name}_GrabHandle_{'L' if side < 0 else 'R'}"
            collection.objects.link(handle)
            bpy.context.scene.collection.objects.unlink(handle)
            handle.data.materials.append(mat_hull_dark)

        return ring_obj

    # --- MODULAR DECK FLOOR ---
    def build_deck_floor(name, y_start, y_end, collection):
        """Constructs segmented non-slip floor panels with perimeter channels and bevels."""
        bm = bmesh.new()
        slab_len = 1.20
        slab_w = 1.35
        curb_w = 0.70
        y_curr = y_start
        
        while y_curr < y_end - 0.01:
            y1 = y_curr + 0.02
            y2 = min(y_curr + slab_len - 0.02, y_end - 0.02)
            hw = slab_w / 2.0 - 0.01
            
            v1 = bm.verts.new((-hw, y1, 0.0))
            v2 = bm.verts.new((hw, y1, 0.0))
            v3 = bm.verts.new((hw, y2, 0.0))
            v4 = bm.verts.new((-hw, y2, 0.0))
            bm.faces.new([v1, v2, v3, v4])
            
            vl1 = bm.verts.new((-hw - curb_w, y1, 0.035))
            vl2 = bm.verts.new((-hw, y1, 0.035))
            vl3 = bm.verts.new((-hw, y2, 0.035))
            vl4 = bm.verts.new((-hw - curb_w, y2, 0.035))
            bm.faces.new([vl1, vl2, vl3, vl4])
            bm.faces.new([vl2, v1, v4, vl3])
            
            vr1 = bm.verts.new((hw, y1, 0.035))
            vr2 = bm.verts.new((hw + curb_w, y1, 0.035))
            vr3 = bm.verts.new((hw + curb_w, y2, 0.035))
            vr4 = bm.verts.new((hw, y2, 0.035))
            bm.faces.new([vr1, vr2, vr3, vr4])
            bm.faces.new([vr1, vr4, v3, v2])
            
            y_curr += slab_len
            
        floor_obj = create_mesh_obj(name, bm, collection, mat_deck)
        return floor_obj

    # --- CEILING & CONDUIT INFRASTRUCTURE ---
    def build_ceiling_infrastructure(y_start, y_end):
        """Constructs ceiling utility tray, dual 80mm coolant pipes, quad conduits, and linear troffer lights."""
        bm_ceil = bmesh.new()
        cw = 0.85
        ch = 2.68
        v1 = bm_ceil.verts.new((-cw, y_start, ch))
        v2 = bm_ceil.verts.new((cw, y_start, ch))
        v3 = bm_ceil.verts.new((cw, y_end, ch))
        v4 = bm_ceil.verts.new((-cw, y_end, ch))
        bm_ceil.faces.new([v1, v2, v3, v4])
        
        v_fl1 = bm_ceil.verts.new((-1.40, y_start, 2.42))
        v_fl2 = bm_ceil.verts.new((-1.40, y_end, 2.42))
        bm_ceil.faces.new([v_fl1, v1, v4, v_fl2])
        
        v_fr1 = bm_ceil.verts.new((1.40, y_start, 2.42))
        v_fr2 = bm_ceil.verts.new((1.40, y_end, 2.42))
        bm_ceil.faces.new([v2, v_fr1, v_fr2, v3])
        
        create_mesh_obj("Ceiling_Tray_Base", bm_ceil, col_struct, mat_hull)
        
        for side in [-1, 1]:
            px = side * 0.45
            pz = 2.52
            bpy.ops.mesh.primitive_cylinder_add(radius=0.042, depth=(y_end - y_start), location=(px, (y_start + y_end)/2.0, pz), rotation=(math.pi/2, 0, 0))
            pipe = bpy.context.active_object
            pipe.name = f"CoolantPipe80_{'L' if side < 0 else 'R'}"
            col_conduits.objects.link(pipe)
            bpy.context.scene.collection.objects.unlink(pipe)
            pipe.data.materials.append(mat_pipe_coolant)
            
            y_flange = y_start + 1.20
            while y_flange < y_end:
                bpy.ops.mesh.primitive_cylinder_add(radius=0.054, depth=0.04, location=(px, y_flange, pz), rotation=(math.pi/2, 0, 0))
                flange = bpy.context.active_object
                flange.name = f"PipeFlange_{'L' if side < 0 else 'R'}_{y_flange:.1f}"
                col_conduits.objects.link(flange)
                bpy.context.scene.collection.objects.unlink(flange)
                flange.data.materials.append(mat_hull_dark)
                y_flange += 2.40
                
        for side in [-1, 1]:
            for offset_x in [0.65, 0.78]:
                cx = side * offset_x
                cz = 2.44
                bpy.ops.mesh.primitive_cylinder_add(radius=0.022, depth=(y_end - y_start), location=(cx, (y_start + y_end)/2.0, cz), rotation=(math.pi/2, 0, 0))
                conduit = bpy.context.active_object
                conduit.name = f"Conduit40_{'L' if side < 0 else 'R'}_{offset_x:.2f}"
                col_conduits.objects.link(conduit)
                bpy.context.scene.collection.objects.unlink(conduit)
                conduit.data.materials.append(mat_hull_dark)

        y_troffer = y_start + 1.20
        while y_troffer < y_end:
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, y_troffer, 2.60))
            troffer_box = bpy.context.active_object
            troffer_box.name = f"LightTroffer_Housing_{y_troffer:.1f}"
            troffer_box.scale = (0.26, 1.20, 0.08)
            col_lighting.objects.link(troffer_box)
            bpy.context.scene.collection.objects.unlink(troffer_box)
            troffer_box.data.materials.append(mat_hull_dark)
            
            for side_diff in [-0.06, 0.06]:
                bpy.ops.mesh.primitive_cube_add(size=1.0, location=(side_diff, y_troffer, 2.56))
                diff = bpy.context.active_object
                diff.name = f"LightTroffer_Diffuser_{side_diff:+.3f}_{y_troffer:.1f}"
                diff.scale = (0.045, 1.05, 0.02)
                col_lighting.objects.link(diff)
                bpy.context.scene.collection.objects.unlink(diff)
                diff.data.materials.append(mat_troffer)
                
            light_data = bpy.data.lights.new(name=f"KeyAreaLight_{y_troffer:.1f}", type='AREA')
            light_data.shape = 'RECTANGLE'
            light_data.size = 0.22
            light_data.size_y = 1.10
            light_data.color = (0.92, 0.96, 1.0)
            light_data.energy = 75.0
            light_obj = bpy.data.objects.new(name=f"KeyAreaLightObj_{y_troffer:.1f}", object_data=light_data)
            light_obj.location = (0.0, y_troffer, 2.53)
            col_lighting.objects.link(light_obj)
            
            y_troffer += 2.40

    # --- MODULAR CORRIDOR WALL CASSETTES (Reference 1 Match) ---
    def build_wall_cassettes(name, y_start, y_end, side="LEFT", has_observation_window=False):
        """Constructs modular segmented industrial wall enclosures with lockers, louvers, breakers, and grab bars."""
        bm = bmesh.new()
        x_sign = -1.0 if side == "LEFT" else 1.0
        wx = x_sign * 1.35
        
        y_curr = y_start
        panel_len = 1.20
        
        while y_curr < y_end - 0.01:
            y1 = y_curr + 0.02
            y2 = min(y_curr + panel_len - 0.02, y_end - 0.02)
            
            lx = x_sign * 1.30
            v1 = bm.verts.new((lx, y1, 0.05))
            v2 = bm.verts.new((lx, y2, 0.05))
            v3 = bm.verts.new((lx, y2, 1.05))
            v4 = bm.verts.new((lx, y1, 1.05))
            if side == "LEFT":
                bm.faces.new([v1, v2, v3, v4])
            else:
                bm.faces.new([v4, v3, v2, v1])
                
            vx1 = bm.verts.new((wx, y1, 1.05))
            vx2 = bm.verts.new((wx, y2, 1.05))
            if side == "LEFT":
                bm.faces.new([v4, v3, vx2, vx1])
            else:
                bm.faces.new([vx1, vx2, v3, v4])
                
            vm1 = bm.verts.new((wx, y1, 1.95))
            vm2 = bm.verts.new((wx, y2, 1.95))
            if side == "LEFT":
                bm.faces.new([vx1, vx2, vm2, vm1])
            else:
                bm.faces.new([vm1, vm2, vx2, vx1])
                
            ux = x_sign * 1.00
            vu1 = bm.verts.new((ux, y1, 2.42))
            vu2 = bm.verts.new((ux, y2, 2.42))
            if side == "LEFT":
                bm.faces.new([vm1, vm2, vu2, vu1])
            else:
                bm.faces.new([vu1, vu2, vm2, vm1])
                
            y_curr += panel_len
            
        wall_obj = create_mesh_obj(name, bm, col_struct, mat_hull)
        
        y_prop = y_start + 0.60
        while y_prop < y_end:
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x_sign * 1.28, y_prop, 0.45))
            louver = bpy.context.active_object
            louver.name = f"LouverVent_{side}_{y_prop:.1f}"
            louver.scale = (0.02, 0.35, 0.18)
            col_struct.objects.link(louver)
            bpy.context.scene.collection.objects.unlink(louver)
            louver.data.materials.append(mat_hull_dark)
            
            if has_observation_window and y_prop > y_start + 0.5 and y_prop < y_end - 0.5:
                bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x_sign * 1.34, y_prop, 1.50))
                win_bay = bpy.context.active_object
                win_bay.name = f"ObsWindowBay_{side}_{y_prop:.1f}"
                win_bay.scale = (0.04, 0.85, 0.65)
                col_struct.objects.link(win_bay)
                bpy.context.scene.collection.objects.unlink(win_bay)
                win_bay.data.materials.append(mat_space_glass)
            else:
                bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x_sign * 1.32, y_prop, 1.50))
                breaker = bpy.context.active_object
                breaker.name = f"WallBreaker_{side}_{y_prop:.1f}"
                breaker.scale = (0.04, 0.42, 0.55)
                col_struct.objects.link(breaker)
                bpy.context.scene.collection.objects.unlink(breaker)
                breaker.data.materials.append(mat_hull_dark)
            
            bpy.ops.mesh.primitive_cylinder_add(radius=0.018, depth=1.15, location=(x_sign * 1.31, y_prop, 1.85), rotation=(math.pi/2, 0, 0))
            wall_conduit = bpy.context.active_object
            wall_conduit.name = f"WallConduit_{side}_{y_prop:.1f}"
            col_conduits.objects.link(wall_conduit)
            bpy.context.scene.collection.objects.unlink(wall_conduit)
            wall_conduit.data.materials.append(mat_pipe_coolant)
            
            y_prop += 1.20
            
        return wall_obj

    # --- MODULE B: AVIONICS & OPERATIONS BAY WORKSTATIONS (Reference 2 Match) ---
    def build_avionics_workstations(y_start, y_end):
        """Constructs dual symmetrical angled workstations with burgundy rails, HUD screens, and rack cabinets."""
        desk_y_len = y_end - y_start
        for side in [-1, 1]:
            x_sign = -1.0 if side == -1 else 1.0
            side_str = "Port" if side == -1 else "Starboard"
            
            x_back = x_sign * 1.35
            x_front = x_sign * 0.85
            
            bm_base = bmesh.new()
            v1 = bm_base.verts.new((x_front, y_start, 0.0))
            v2 = bm_base.verts.new((x_front, y_end, 0.0))
            v3 = bm_base.verts.new((x_front, y_end, 0.88))
            v4 = bm_base.verts.new((x_front, y_start, 0.88))
            
            v5 = bm_base.verts.new((x_back, y_start, 0.0))
            v6 = bm_base.verts.new((x_back, y_end, 0.0))
            v7 = bm_base.verts.new((x_back, y_end, 0.88))
            v8 = bm_base.verts.new((x_back, y_start, 0.88))
            
            if x_sign < 0:
                bm_base.faces.new([v1, v2, v3, v4])
                bm_base.faces.new([v4, v3, v7, v8])
                bm_base.faces.new([v1, v4, v8, v5])
                bm_base.faces.new([v2, v6, v7, v3])
            else:
                bm_base.faces.new([v4, v3, v2, v1])
                bm_base.faces.new([v8, v7, v3, v4])
                bm_base.faces.new([v5, v8, v4, v1])
                bm_base.faces.new([v3, v7, v6, v2])
                
            create_mesh_obj(f"Avionics_{side_str}_BaseRacks", bm_base, col_avionics, mat_hull)
            
            y_r = y_start + 0.35
            while y_r < y_end - 0.2:
                bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x_front - x_sign * 0.015, y_r, 0.44))
                lvr = bpy.context.active_object
                lvr.name = f"Avionics_{side_str}_RackLouver_{y_r:.1f}"
                lvr.scale = (0.02, 0.28, 0.65)
                col_avionics.objects.link(lvr)
                bpy.context.scene.collection.objects.unlink(lvr)
                lvr.data.materials.append(mat_hull_dark)
                y_r += 0.55
                
            # Distinctive Crimson/Burgundy Anodized Aluminum Safety Rail (M04)
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x_front, (y_start + y_end)/2.0, 0.88), rotation=(0, -x_sign * math.pi/4, 0))
            rail = bpy.context.active_object
            rail.name = f"Avionics_{side_str}_BurgundyRail"
            rail.scale = (0.045, desk_y_len, 0.045)
            col_avionics.objects.link(rail)
            bpy.context.scene.collection.objects.unlink(rail)
            rail.data.materials.append(mat_anodized)
            
            # Lower Control Deck (15 deg slope)
            desk_angle = math.radians(15) * x_sign
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x_front - x_sign * 0.16, (y_start + y_end)/2.0, 0.94), rotation=(0, -desk_angle, 0))
            desk_surf = bpy.context.active_object
            desk_surf.name = f"Avionics_{side_str}_DeskSurface"
            desk_surf.scale = (0.32, desk_y_len, 0.04)
            col_avionics.objects.link(desk_surf)
            bpy.context.scene.collection.objects.unlink(desk_surf)
            desk_surf.data.materials.append(mat_hull_dark)
            
            y_btn = y_start + 0.35
            while y_btn < y_end - 0.2:
                bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x_front - x_sign * 0.12, y_btn, 0.97), rotation=(0, -desk_angle, 0))
                keypad = bpy.context.active_object
                keypad.name = f"KeypadCluster_{side_str}_{y_btn:.1f}"
                keypad.scale = (0.18, 0.28, 0.02)
                col_avionics.objects.link(keypad)
                bpy.context.scene.collection.objects.unlink(keypad)
                keypad.data.materials.append(mat_hull)
                y_btn += 0.55
                
            # Lower Telemetry Displays with UV Mapping (M05_Lower)
            bm_low = bmesh.new()
            uv_layer = bm_low.loops.layers.uv.verify()
            low_hy = (desk_y_len - 0.10) / 2.0
            low_hz = 0.35 / 2.0
            v1 = bm_low.verts.new((0.0, -low_hy, -low_hz))
            v2 = bm_low.verts.new((0.0,  low_hy, -low_hz))
            v3 = bm_low.verts.new((0.0,  low_hy,  low_hz))
            v4 = bm_low.verts.new((0.0, -low_hy,  low_hz))
            f_low = bm_low.faces.new([v1, v2, v3, v4] if x_sign < 0 else [v4, v3, v2, v1])
            f_low.loops[0][uv_layer].uv = (0.0, 0.0)
            f_low.loops[1][uv_layer].uv = (1.0, 0.0)
            f_low.loops[2][uv_layer].uv = (1.0, 1.0)
            f_low.loops[3][uv_layer].uv = (0.0, 1.0)
            low_scr_obj = create_mesh_obj(f"Avionics_{side_str}_LowerHUD", bm_low, col_avionics, mat_hud_lower)
            low_scr_obj.location = (x_front - x_sign * 0.28, (y_start + y_end)/2.0, 1.18)
            low_scr_obj.rotation_euler = (0, -desk_angle, 0)
            
            # Upper Cantilevered Monitor Hood (Angled 22 deg downward)
            hood_angle = math.radians(22) * x_sign
            hood_x = x_front - x_sign * 0.22
            hood_z = 1.78
            
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(hood_x, (y_start + y_end)/2.0, hood_z), rotation=(0, hood_angle, 0))
            hood_frame = bpy.context.active_object
            hood_frame.name = f"Avionics_{side_str}_UpperHoodFrame"
            hood_frame.scale = (0.06, desk_y_len - 0.08, 0.62)
            col_avionics.objects.link(hood_frame)
            bpy.context.scene.collection.objects.unlink(hood_frame)
            hood_frame.data.materials.append(mat_hull_dark)
            
            # Upper Ultrawide Multi-Spectrum HUD Display with Quad UV Mapping (M05_Upper)
            bm_up = bmesh.new()
            uv_layer = bm_up.loops.layers.uv.verify()
            up_hy = (desk_y_len - 0.14) / 2.0
            up_hz = 0.55 / 2.0
            v1 = bm_up.verts.new((0.0, -up_hy, -up_hz))
            v2 = bm_up.verts.new((0.0,  up_hy, -up_hz))
            v3 = bm_up.verts.new((0.0,  up_hy,  up_hz))
            v4 = bm_up.verts.new((0.0, -up_hy,  up_hz))
            f_up = bm_up.faces.new([v1, v2, v3, v4] if x_sign < 0 else [v4, v3, v2, v1])
            f_up.loops[0][uv_layer].uv = (0.0, 0.0)
            f_up.loops[1][uv_layer].uv = (1.0, 0.0)
            f_up.loops[2][uv_layer].uv = (1.0, 1.0)
            f_up.loops[3][uv_layer].uv = (0.0, 1.0)
            up_scr_obj = create_mesh_obj(f"Avionics_{side_str}_UpperHUD_Display", bm_up, col_avionics, mat_hud_upper)
            up_scr_obj.location = (hood_x - x_sign * 0.035, (y_start + y_end)/2.0, hood_z)
            up_scr_obj.rotation_euler = (0, hood_angle, 0)

    # --- MODULE C: SECURITY AIRLOCK & UTILITY PORTAL (Reference 3 Match) ---
    def build_security_airlock_portal(y_pos):
        """Constructs the pressurized crimson blast hatch, biometric keypads, square rung ladder, and breakers."""
        dw = 1.15
        dh = 2.15
        hw = dw / 2.0
        
        # Surrounding Wall (with opening for door)
        bm_wall = bmesh.new()
        v1 = bm_wall.verts.new((-1.40, y_pos, 0.0))
        v2 = bm_wall.verts.new((-hw, y_pos, 0.0))
        v3 = bm_wall.verts.new((-hw, y_pos, 2.70))
        v4 = bm_wall.verts.new((-1.40, y_pos, 2.70))
        bm_wall.faces.new([v1, v2, v3, v4])
        
        v5 = bm_wall.verts.new((hw, y_pos, 0.0))
        v6 = bm_wall.verts.new((1.40, y_pos, 0.0))
        v7 = bm_wall.verts.new((1.40, y_pos, 2.70))
        v8 = bm_wall.verts.new((hw, y_pos, 2.70))
        bm_wall.faces.new([v5, v6, v7, v8])
        
        v9 = bm_wall.verts.new((-hw, y_pos, dh))
        v10 = bm_wall.verts.new((hw, y_pos, dh))
        bm_wall.faces.new([v9, v10, v8, v3])
        
        create_mesh_obj("Airlock_Terminus_Wall", bm_wall, col_doors, mat_hull)
        
        # Hollow Stepped Pressurized Door Jamb Frame
        bm_frame = bmesh.new()
        fw = 0.08
        fh = 0.08
        fd = 0.12
        v1 = bm_frame.verts.new((-hw - fw, y_pos - fd/2, 0.0))
        v2 = bm_frame.verts.new((-hw,      y_pos - fd/2, 0.0))
        v3 = bm_frame.verts.new((-hw,      y_pos - fd/2, dh + fh))
        v4 = bm_frame.verts.new((-hw - fw, y_pos - fd/2, dh + fh))
        v5 = bm_frame.verts.new((-hw - fw, y_pos + fd/2, 0.0))
        v6 = bm_frame.verts.new((-hw,      y_pos + fd/2, 0.0))
        v7 = bm_frame.verts.new((-hw,      y_pos + fd/2, dh + fh))
        v8 = bm_frame.verts.new((-hw - fw, y_pos + fd/2, dh + fh))
        bm_frame.faces.new([v1, v2, v3, v4])
        bm_frame.faces.new([v8, v7, v6, v5])
        bm_frame.faces.new([v1, v5, v8, v4])
        bm_frame.faces.new([v2, v3, v7, v6])
        
        vr1 = bm_frame.verts.new((hw,      y_pos - fd/2, 0.0))
        vr2 = bm_frame.verts.new((hw + fw, y_pos - fd/2, 0.0))
        vr3 = bm_frame.verts.new((hw + fw, y_pos - fd/2, dh + fh))
        vr4 = bm_frame.verts.new((hw,      y_pos - fd/2, dh + fh))
        vr5 = bm_frame.verts.new((hw,      y_pos + fd/2, 0.0))
        vr6 = bm_frame.verts.new((hw + fw, y_pos + fd/2, 0.0))
        vr7 = bm_frame.verts.new((hw + fw, y_pos + fd/2, dh + fh))
        vr8 = bm_frame.verts.new((hw,      y_pos + fd/2, dh + fh))
        bm_frame.faces.new([vr1, vr2, vr3, vr4])
        bm_frame.faces.new([vr8, vr7, vr6, vr5])
        bm_frame.faces.new([vr1, vr5, vr8, vr4])
        bm_frame.faces.new([vr2, vr3, vr7, vr6])
        
        vt1 = bm_frame.verts.new((-hw - fw, y_pos - fd/2, dh))
        vt2 = bm_frame.verts.new(( hw + fw, y_pos - fd/2, dh))
        vt3 = bm_frame.verts.new(( hw + fw, y_pos - fd/2, dh + fh))
        vt4 = bm_frame.verts.new((-hw - fw, y_pos - fd/2, dh + fh))
        vt5 = bm_frame.verts.new((-hw - fw, y_pos + fd/2, dh))
        vt6 = bm_frame.verts.new(( hw + fw, y_pos + fd/2, dh))
        vt7 = bm_frame.verts.new(( hw + fw, y_pos + fd/2, dh + fh))
        vt8 = bm_frame.verts.new((-hw - fw, y_pos + fd/2, dh + fh))
        bm_frame.faces.new([vt1, vt2, vt3, vt4])
        bm_frame.faces.new([vt8, vt7, vt6, vt5])
        bm_frame.faces.new([vt4, vt3, vt7, vt8])
        bm_frame.faces.new([vt1, vt5, vt6, vt2])
        
        create_mesh_obj("Airlock_PressurizedDoorFrame", bm_frame, col_doors, mat_hull_dark)
        
        # 4-Quadrant Segmented Crimson Blast Door Leaf (M03 Cadmium Crimson Enamel)
        bm_door = bmesh.new()
        dw_leaf = dw - 0.04
        dh_leaf = dh - 0.04
        hw_l = dw_leaf / 2.0
        hz_l = dh_leaf / 2.0
        thick = 0.06
        seam = 0.018
        
        for qx, qz in [(-1, -1), (1, -1), (-1, 1), (1, 1)]:
            x1 = -hw_l if qx < 0 else seam/2.0
            x2 = -seam/2.0 if qx < 0 else hw_l
            z1 = -hz_l if qz < 0 else seam/2.0
            z2 = -seam/2.0 if qz < 0 else hz_l
            
            v1 = bm_door.verts.new((x1, -thick/2.0, z1))
            v2 = bm_door.verts.new((x2, -thick/2.0, z1))
            v3 = bm_door.verts.new((x2, -thick/2.0, z2))
            v4 = bm_door.verts.new((x1, -thick/2.0, z2))
            
            v5 = bm_door.verts.new((x1, thick/2.0, z1))
            v6 = bm_door.verts.new((x2, thick/2.0, z1))
            v7 = bm_door.verts.new((x2, thick/2.0, z2))
            v8 = bm_door.verts.new((x1, thick/2.0, z2))
            
            bm_door.faces.new([v1, v2, v3, v4])
            bm_door.faces.new([v8, v7, v6, v5])
            bm_door.faces.new([v1, v5, v6, v2])
            bm_door.faces.new([v4, v3, v7, v8])
            bm_door.faces.new([v1, v4, v8, v5])
            bm_door.faces.new([v2, v6, v7, v3])
            
        door_obj = create_mesh_obj("Airlock_CrimsonBlastDoor", bm_door, col_doors, mat_crimson)
        door_obj.location = (0.0, y_pos, dh/2.0)
        
        # Heavy-Duty Vertical Manual Override Grab Bar
        bpy.ops.mesh.primitive_cylinder_add(radius=0.022, depth=0.75, location=(-0.08, y_pos - 0.07, 1.15))
        handle = bpy.context.active_object
        handle.name = "Airlock_ManualOverrideHandle"
        col_doors.objects.link(handle)
        bpy.context.scene.collection.objects.unlink(handle)
        handle.data.materials.append(mat_hull_dark)
        
        # Biometric Access Keypad (Right jamb at Z=1.25m)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(hw + 0.14, y_pos - 0.04, 1.25))
        keypad = bpy.context.active_object
        keypad.name = "Biometric_AccessKeypad"
        keypad.scale = (0.12, 0.04, 0.28)
        col_doors.objects.link(keypad)
        bpy.context.scene.collection.objects.unlink(keypad)
        keypad.data.materials.append(mat_hull_dark)
        
        # Illuminated Optical Thumb Scanner
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(hw + 0.14, y_pos - 0.062, 1.32))
        scanner = bpy.context.active_object
        scanner.name = "Biometric_ThumbScanner"
        scanner.scale = (0.06, 0.01, 0.06)
        col_doors.objects.link(scanner)
        bpy.context.scene.collection.objects.unlink(scanner)
        scanner.data.materials.append(mat_cyan_led)
        
        # Status LED
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(hw + 0.14, y_pos - 0.062, 1.18))
        led_status = bpy.context.active_object
        led_status.name = "Keypad_StatusLED"
        led_status.scale = (0.05, 0.01, 0.025)
        col_doors.objects.link(led_status)
        bpy.context.scene.collection.objects.unlink(led_status)
        led_status.data.materials.append(mat_red_beacon)
        
        # Vertical Cable Ladder (Left jamb)
        ladder_x = -hw - 0.20
        for lx in [ladder_x - 0.12, ladder_x + 0.12]:
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(lx, y_pos - 0.05, 1.35))
            rail = bpy.context.active_object
            rail.name = f"LadderRail_{lx:.2f}"
            rail.scale = (0.025, 0.03, 2.70)
            col_doors.objects.link(rail)
            bpy.context.scene.collection.objects.unlink(rail)
            rail.data.materials.append(mat_hull_dark)
            
        z_rung = 0.25
        while z_rung < 2.60:
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(ladder_x, y_pos - 0.05, z_rung))
            rung = bpy.context.active_object
            rung.name = f"LadderRung_{z_rung:.2f}"
            rung.scale = (0.24, 0.02, 0.02)
            col_doors.objects.link(rung)
            bpy.context.scene.collection.objects.unlink(rung)
            rung.data.materials.append(mat_hull_dark)
            z_rung += 0.25
            
        # Vertical Stanchion Pole in Foreground Right (Reference 3 Match)
        bpy.ops.mesh.primitive_cylinder_add(radius=0.035, depth=2.70, location=(0.42, y_pos - 1.05, 1.35))
        stanchion = bpy.context.active_object
        stanchion.name = "Airlock_ForegroundStanchion"
        col_doors.objects.link(stanchion)
        bpy.context.scene.collection.objects.unlink(stanchion)
        stanchion.data.materials.append(mat_hull_dark)

        # Sidewall Breakers
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(hw + 0.38, y_pos - 0.04, 1.55))
        breaker = bpy.context.active_object
        breaker.name = "Airlock_SidewallBreakers"
        breaker.scale = (0.22, 0.05, 0.65)
        col_doors.objects.link(breaker)
        bpy.context.scene.collection.objects.unlink(breaker)
        breaker.data.materials.append(mat_hull_dark)

        # Dedicated Overhead Troffer for Airlock
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, y_pos - 0.35, 2.60))
        troffer_airlock = bpy.context.active_object
        troffer_airlock.name = "LightTroffer_Airlock"
        troffer_airlock.scale = (0.26, 0.70, 0.08)
        col_lighting.objects.link(troffer_airlock)
        bpy.context.scene.collection.objects.unlink(troffer_airlock)
        troffer_airlock.data.materials.append(mat_hull_dark)
        
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, y_pos - 0.35, 2.56))
        diff_airlock = bpy.context.active_object
        diff_airlock.name = "LightTroffer_Airlock_Diffuser"
        diff_airlock.scale = (0.12, 0.60, 0.02)
        col_lighting.objects.link(diff_airlock)
        bpy.context.scene.collection.objects.unlink(diff_airlock)
        diff_airlock.data.materials.append(mat_troffer)
        
        light_data = bpy.data.lights.new(name="Airlock_KeyAreaLight", type='AREA')
        light_data.shape = 'RECTANGLE'
        light_data.size = 0.30
        light_data.size_y = 0.70
        light_data.color = (0.94, 0.97, 1.0)
        light_data.energy = 85.0
        light_obj = bpy.data.objects.new(name="Airlock_KeyAreaLightObj", object_data=light_data)
        light_obj.location = (0.0, y_pos - 0.35, 2.53)
        col_lighting.objects.link(light_obj)

    # --- MODULE D: CREW HABITATION & STASIS NICHE (Reference 4 Match) ---
    def build_crew_habitation_bay():
        """Constructs Crew Habitation room (Module D) with dedicated circular portal, sleep pod, micro-grid ceiling, and starry viewport."""
        hab_y_start = 10.0
        hab_y_end   = 15.5
        
        # Floor & Ceiling
        bm_floor = bmesh.new()
        v1 = bm_floor.verts.new((-1.6, hab_y_start, 0.0))
        v2 = bm_floor.verts.new(( 1.6, hab_y_start, 0.0))
        v3 = bm_floor.verts.new(( 1.6, hab_y_end, 0.0))
        v4 = bm_floor.verts.new((-1.6, hab_y_end, 0.0))
        bm_floor.faces.new([v1, v2, v3, v4])
        create_mesh_obj("Habitation_Floor", bm_floor, col_hab, mat_deck)
        
        bm_ceil = bmesh.new()
        v1 = bm_ceil.verts.new((-1.6, hab_y_start, 2.70))
        v2 = bm_ceil.verts.new(( 1.6, hab_y_start, 2.70))
        v3 = bm_ceil.verts.new(( 1.6, hab_y_end, 2.70))
        v4 = bm_ceil.verts.new((-1.6, hab_y_end, 2.70))
        bm_ceil.faces.new([v1, v2, v3, v4])
        create_mesh_obj("Habitation_Ceiling", bm_ceil, col_hab, mat_hull)
        
        # Circular Midground Arch (Reference 4 Match - positioned at Y = 12.0m)
        build_bulkhead_ring("Habitation_Midground_Arch", 12.0, col_hab, has_kick_lights=True, has_red_beacon=False)
        
        # Micro-Grid Luminous Ceiling Panel (spanning foreground to midground)
        bm_grid_hab = bmesh.new()
        uv_layer = bm_grid_hab.loops.layers.uv.verify()
        v1 = bm_grid_hab.verts.new((-1.1, 10.2, 2.67))
        v2 = bm_grid_hab.verts.new(( 1.1, 10.2, 2.67))
        v3 = bm_grid_hab.verts.new(( 1.1, 14.8, 2.67))
        v4 = bm_grid_hab.verts.new((-1.1, 14.8, 2.67))
        f_grid = bm_grid_hab.faces.new([v1, v2, v3, v4])
        f_grid.loops[0][uv_layer].uv = (0.0, 0.0)
        f_grid.loops[1][uv_layer].uv = (1.0, 0.0)
        f_grid.loops[2][uv_layer].uv = (1.0, 1.0)
        f_grid.loops[3][uv_layer].uv = (0.0, 1.0)
        create_mesh_obj("Habitation_MicroGridLight", bm_grid_hab, col_hab, mat_micro_grid)
        
        light_data = bpy.data.lights.new(name="Habitation_CeilingAreaLight", type='AREA')
        light_data.shape = 'RECTANGLE'
        light_data.size = 2.00
        light_data.size_y = 3.60
        light_data.color = (0.94, 0.97, 1.0)
        light_data.energy = 95.0
        light_obj = bpy.data.objects.new(name="Habitation_CeilingAreaLightObj", object_data=light_data)
        light_obj.location = (0.0, 12.5, 2.63)
        col_lighting.objects.link(light_obj)
        
        # Ceiling pipes running under ceiling (Reference 4 Match)
        for offset_x in [-0.5, -0.2, 0.2, 0.5]:
            bpy.ops.mesh.primitive_cylinder_add(radius=0.025, depth=5.5, location=(offset_x, 12.75, 2.50), rotation=(math.pi/2, 0, 0))
            hab_pipe = bpy.context.active_object
            hab_pipe.name = f"Hab_CeilingPipe_{offset_x:+.2f}"
            col_hab.objects.link(hab_pipe)
            bpy.context.scene.collection.objects.unlink(hab_pipe)
            hab_pipe.data.materials.append(mat_pipe_coolant)

        # North Wall (Y = 15.5) WITH OPEN APERTURE FOR SLEEP POD
        pod_w = 1.90
        pod_h = 0.85
        pod_cx = -0.45
        pod_cz = 1.10
        hw_p = pod_w / 2.0
        hz_p = pod_h / 2.0
        
        bm_nwall = bmesh.new()
        v1 = bm_nwall.verts.new((-1.6, hab_y_end, 0.0))
        v2 = bm_nwall.verts.new((pod_cx - hw_p, hab_y_end, 0.0))
        v3 = bm_nwall.verts.new((pod_cx - hw_p, hab_y_end, 2.70))
        v4 = bm_nwall.verts.new((-1.6, hab_y_end, 2.70))
        bm_nwall.faces.new([v4, v3, v2, v1])
        
        v5 = bm_nwall.verts.new((pod_cx + hw_p, hab_y_end, 0.0))
        v6 = bm_nwall.verts.new(( 1.6, hab_y_end, 0.0))
        v7 = bm_nwall.verts.new(( 1.6, hab_y_end, 2.70))
        v8 = bm_nwall.verts.new((pod_cx + hw_p, hab_y_end, 2.70))
        bm_nwall.faces.new([v8, v7, v6, v5])
        
        v9 = bm_nwall.verts.new((pod_cx - hw_p, hab_y_end, pod_cz - hz_p))
        v10 = bm_nwall.verts.new((pod_cx + hw_p, hab_y_end, pod_cz - hz_p))
        bm_nwall.faces.new([v9, v10, v5, v2])
        
        v11 = bm_nwall.verts.new((pod_cx - hw_p, hab_y_end, pod_cz + hz_p))
        v12 = bm_nwall.verts.new((pod_cx + hw_p, hab_y_end, pod_cz + hz_p))
        bm_nwall.faces.new([v3, v8, v12, v11])
        create_mesh_obj("Habitation_NorthWall", bm_nwall, col_hab, mat_hull)
        
        # Open Recessed Sleep Pod Cavity
        pod_cy = hab_y_end
        pod_d = 0.85
        bm_cavity = bmesh.new()
        v_f1 = bm_cavity.verts.new((-hw_p, 0.0, -hz_p))
        v_f2 = bm_cavity.verts.new(( hw_p, 0.0, -hz_p))
        v_f3 = bm_cavity.verts.new(( hw_p, 0.0,  hz_p))
        v_f4 = bm_cavity.verts.new((-hw_p, 0.0,  hz_p))
        v_b1 = bm_cavity.verts.new((-hw_p, pod_d, -hz_p))
        v_b2 = bm_cavity.verts.new(( hw_p, pod_d, -hz_p))
        v_b3 = bm_cavity.verts.new(( hw_p, pod_d,  hz_p))
        v_b4 = bm_cavity.verts.new((-hw_p, pod_d,  hz_p))
        bm_cavity.faces.new([v_b1, v_b2, v_b3, v_b4])
        bm_cavity.faces.new([v_f1, v_b1, v_b4, v_f4])
        bm_cavity.faces.new([v_b2, v_f2, v_f3, v_b3])
        bm_cavity.faces.new([v_f1, v_f2, v_b2, v_b1])
        bm_cavity.faces.new([v_b4, v_b3, v_f3, v_f4])
        cavity_obj = create_mesh_obj("SleepPod_Cavity", bm_cavity, col_hab, mat_hull_dark)
        cavity_obj.location = (pod_cx, pod_cy, pod_cz)
        
        # Padded Mattress inside Pod
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(pod_cx, pod_cy + 0.40, pod_cz - 0.32))
        mattress = bpy.context.active_object
        mattress.name = "SleepPod_Mattress"
        mattress.scale = (1.80, 0.75, 0.14)
        col_hab.objects.link(mattress)
        bpy.context.scene.collection.objects.unlink(mattress)
        mattress.data.materials.append(mat_cushion)
        
        # Glowing Circadian Strip Light inside Pod
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(pod_cx, pod_cy + 0.40, pod_cz + 0.36))
        pod_strip = bpy.context.active_object
        pod_strip.name = "SleepPod_CircadianStrip"
        pod_strip.scale = (1.70, 0.06, 0.03)
        col_hab.objects.link(pod_strip)
        bpy.context.scene.collection.objects.unlink(pod_strip)
        pod_strip.data.materials.append(mat_cyan_led)
        
        pod_light_data = bpy.data.lights.new(name="SleepPod_GlowLight", type='POINT')
        pod_light_data.color = (0.0, 0.85, 1.0)
        pod_light_data.energy = 25.0
        pod_light_obj = bpy.data.objects.new(name="SleepPod_GlowLightObj", object_data=pod_light_data)
        pod_light_obj.location = (pod_cx, pod_cy + 0.30, pod_cz + 0.15)
        col_lighting.objects.link(pod_light_obj)
        
        # Red Door Next to Sleep Pod (Reference 4 Match)
        door_x_hab = 0.95
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(door_x_hab, hab_y_end - 0.02, 1.10))
        red_door_hab = bpy.context.active_object
        red_door_hab.name = "Habitation_SecondaryRedDoor"
        red_door_hab.scale = (0.75, 0.04, 2.05)
        col_hab.objects.link(red_door_hab)
        bpy.context.scene.collection.objects.unlink(red_door_hab)
        red_door_hab.data.materials.append(mat_crimson)

        # Slanted Viewport Window (West Wall, X = -1.6, angled 65 deg) - Clear Glass
        bm_glass = bmesh.new()
        v1 = bm_glass.verts.new((-1.62, hab_y_start + 0.05, 0.05))
        v2 = bm_glass.verts.new((-1.62, hab_y_end - 0.05, 0.05))
        v3 = bm_glass.verts.new((-0.92, hab_y_end - 0.05, 2.65))
        v4 = bm_glass.verts.new((-0.92, hab_y_start + 0.05, 2.65))
        bm_glass.faces.new([v1, v2, v3, v4])
        create_mesh_obj("Habitation_Viewport_Glass", bm_glass, col_hab, mat_space_glass)
        
        bm_star = bmesh.new()
        uv_layer_star = bm_star.loops.layers.uv.verify()
        v1 = bm_star.verts.new((-2.40, hab_y_start - 0.5, -0.2))
        v2 = bm_star.verts.new((-2.40, hab_y_end + 0.5, -0.2))
        v3 = bm_star.verts.new((-1.60, hab_y_end + 0.5, 3.00))
        v4 = bm_star.verts.new((-1.60, hab_y_start - 0.5, 3.00))
        f_star = bm_star.faces.new([v1, v2, v3, v4])
        f_star.loops[0][uv_layer_star].uv = (0.0, 0.0)
        f_star.loops[1][uv_layer_star].uv = (1.0, 0.0)
        f_star.loops[2][uv_layer_star].uv = (1.0, 1.0)
        f_star.loops[3][uv_layer_star].uv = (0.0, 1.0)
        create_mesh_obj("DeepSpace_Starfield_West", bm_star, col_space, mat_starfield)
        
        # Right Wall (X = 1.6)
        bm_rwall = bmesh.new()
        v1 = bm_rwall.verts.new((1.6, hab_y_start, 0.0))
        v2 = bm_rwall.verts.new((1.6, hab_y_end, 0.0))
        v3 = bm_rwall.verts.new((1.6, hab_y_end, 2.70))
        v4 = bm_rwall.verts.new((1.6, hab_y_start, 2.70))
        bm_rwall.faces.new([v4, v3, v2, v1])
        create_mesh_obj("Habitation_RightWall", bm_rwall, col_hab, mat_hull)

        # Crew Lounge Armchair (Reference 4 Match)
        chair_x = 0.75
        chair_y = 11.20
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(chair_x, chair_y, 0.22))
        c_base = bpy.context.active_object
        c_base.name = "CrewArmchair_Base"
        c_base.scale = (0.75, 0.70, 0.38)
        col_hab.objects.link(c_base)
        bpy.context.scene.collection.objects.unlink(c_base)
        c_base.data.materials.append(mat_hull_dark)
        
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(chair_x, chair_y, 0.44))
        c_seat = bpy.context.active_object
        c_seat.name = "CrewArmchair_Cushion"
        c_seat.scale = (0.65, 0.60, 0.14)
        col_hab.objects.link(c_seat)
        bpy.context.scene.collection.objects.unlink(c_seat)
        c_seat.data.materials.append(mat_cushion)
        
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(chair_x - 0.28, chair_y, 0.68), rotation=(0, math.radians(12), 0))
        c_back = bpy.context.active_object
        c_back.name = "CrewArmchair_Backrest"
        c_back.scale = (0.12, 0.60, 0.42)
        col_hab.objects.link(c_back)
        bpy.context.scene.collection.objects.unlink(c_back)
        c_back.data.materials.append(mat_cushion)

        # Wall breaker and conduits on right wall (Reference 4 Match)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(1.55, 11.60, 1.45))
        wbox = bpy.context.active_object
        wbox.name = "Hab_WallControlBox"
        wbox.scale = (0.05, 0.35, 0.55)
        col_hab.objects.link(wbox)
        bpy.context.scene.collection.objects.unlink(wbox)
        wbox.data.materials.append(mat_hull_dark)
        
        bpy.ops.mesh.primitive_cylinder_add(radius=0.016, depth=2.70, location=(1.55, 11.45, 1.35))
        cpipe = bpy.context.active_object
        cpipe.name = "Hab_WallConduitPipe"
        col_hab.objects.link(cpipe)
        bpy.context.scene.collection.objects.unlink(cpipe)
        cpipe.data.materials.append(mat_pipe_coolant)

    # --- MODULE E: TACTICAL BRIEFING & MESS LOUNGE (Reference 5 Match) ---
    def build_tactical_briefing_lounge():
        """Constructs Tactical Briefing room (Module E) with dedicated circular portal, briefing table, command chairs, starry vista, and red door."""
        brf_y_start = 20.0
        brf_y_end   = 25.5
        
        # Floor & Ceiling
        bm_floor = bmesh.new()
        v1 = bm_floor.verts.new((-1.8, brf_y_start, 0.0))
        v2 = bm_floor.verts.new(( 2.2, brf_y_start, 0.0))
        v3 = bm_floor.verts.new(( 2.2, brf_y_end, 0.0))
        v4 = bm_floor.verts.new((-1.8, brf_y_end, 0.0))
        bm_floor.faces.new([v1, v2, v3, v4])
        create_mesh_obj("Briefing_Floor", bm_floor, col_briefing, mat_deck)
        
        bm_ceil = bmesh.new()
        v1 = bm_ceil.verts.new((-1.8, brf_y_start, 2.70))
        v2 = bm_ceil.verts.new(( 2.2, brf_y_start, 2.70))
        v3 = bm_ceil.verts.new(( 2.2, brf_y_end, 2.70))
        v4 = bm_ceil.verts.new((-1.8, brf_y_end, 2.70))
        bm_ceil.faces.new([v1, v2, v3, v4])
        create_mesh_obj("Briefing_Ceiling", bm_ceil, col_briefing, mat_hull)
        
        # Monumental Circular Entrance Portal (Reference 5 Match - positioned at Y = 20.8m)
        build_bulkhead_ring("Briefing_Entrance_Arch", 20.8, col_briefing, has_kick_lights=True, has_red_beacon=False)
        
        # Micro-Grid Luminous Ceiling Panel
        bm_grid_brf = bmesh.new()
        uv_layer = bm_grid_brf.loops.layers.uv.verify()
        v1 = bm_grid_brf.verts.new((-1.2, 20.5, 2.67))
        v2 = bm_grid_brf.verts.new(( 1.5, 20.5, 2.67))
        v3 = bm_grid_brf.verts.new(( 1.5, 24.8, 2.67))
        v4 = bm_grid_brf.verts.new((-1.2, 24.8, 2.67))
        f_grid = bm_grid_brf.faces.new([v1, v2, v3, v4])
        f_grid.loops[0][uv_layer].uv = (0.0, 0.0)
        f_grid.loops[1][uv_layer].uv = (1.0, 0.0)
        f_grid.loops[2][uv_layer].uv = (1.0, 1.0)
        f_grid.loops[3][uv_layer].uv = (0.0, 1.0)
        create_mesh_obj("Briefing_MicroGridLight", bm_grid_brf, col_briefing, mat_micro_grid)
        
        light_data = bpy.data.lights.new(name="Briefing_CeilingAreaLight", type='AREA')
        light_data.shape = 'RECTANGLE'
        light_data.size = 2.40
        light_data.size_y = 3.60
        light_data.color = (0.94, 0.97, 1.0)
        light_data.energy = 95.0
        light_obj = bpy.data.objects.new(name="Briefing_CeilingAreaLightObj", object_data=light_data)
        light_obj.location = (0.15, 22.8, 2.63)
        col_lighting.objects.link(light_obj)
        
        # Ceiling pipes running under ceiling (Reference 5 Match)
        for offset_x in [-0.6, -0.2, 0.2, 0.6]:
            bpy.ops.mesh.primitive_cylinder_add(radius=0.025, depth=5.5, location=(offset_x, 22.75, 2.50), rotation=(math.pi/2, 0, 0))
            brf_pipe = bpy.context.active_object
            brf_pipe.name = f"Briefing_CeilingPipe_{offset_x:+.2f}"
            col_briefing.objects.link(brf_pipe)
            bpy.context.scene.collection.objects.unlink(brf_pipe)
            brf_pipe.data.materials.append(mat_pipe_coolant)

        # Panoramic Slanted Viewport (East Wall, X = 2.2, angled 65 deg) - Clear Glass
        bm_glass = bmesh.new()
        v1 = bm_glass.verts.new((2.22, brf_y_start + 0.05, 0.05))
        v2 = bm_glass.verts.new((2.22, brf_y_end - 0.05, 0.05))
        v3 = bm_glass.verts.new((1.52, brf_y_end - 0.05, 2.65))
        v4 = bm_glass.verts.new((1.52, brf_y_start + 0.05, 2.65))
        bm_glass.faces.new([v1, v2, v3, v4])
        create_mesh_obj("Briefing_Viewport_Glass", bm_glass, col_briefing, mat_space_glass)
        
        bm_star = bmesh.new()
        uv_layer_star = bm_star.loops.layers.uv.verify()
        v1 = bm_star.verts.new((2.35, brf_y_start - 0.5, -0.2))
        v2 = bm_star.verts.new((2.35, brf_y_end + 0.5, -0.2))
        v3 = bm_star.verts.new((1.65, brf_y_end + 0.5, 3.00))
        v4 = bm_star.verts.new((1.65, brf_y_start - 0.5, 3.00))
        f_star = bm_star.faces.new([v4, v3, v2, v1])
        f_star.loops[0][uv_layer_star].uv = (0.0, 0.0)
        f_star.loops[1][uv_layer_star].uv = (1.0, 0.0)
        f_star.loops[2][uv_layer_star].uv = (1.0, 1.0)
        f_star.loops[3][uv_layer_star].uv = (0.0, 1.0)
        create_mesh_obj("DeepSpace_Starfield_East", bm_star, col_space, mat_starfield)
        
        # Left Wall (X = -1.8) with Secondary Red Crew Door & Window Opening
        bm_lwall = bmesh.new()
        v1 = bm_lwall.verts.new((-1.8, brf_y_start, 0.0))
        v2 = bm_lwall.verts.new((-1.8, brf_y_end, 0.0))
        v3 = bm_lwall.verts.new((-1.8, brf_y_end, 2.70))
        v4 = bm_lwall.verts.new((-1.8, brf_y_start, 2.70))
        bm_lwall.faces.new([v1, v2, v3, v4])
        create_mesh_obj("Briefing_LeftWall", bm_lwall, col_briefing, mat_hull)
        
        # Secondary Red Crew Door Leaf on Left Wall
        door_y_brf = 24.2
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-1.76, door_y_brf, 1.10))
        red_door = bpy.context.active_object
        red_door.name = "Briefing_SecondaryRedDoor"
        red_door.scale = (0.04, 0.95, 2.05)
        col_briefing.objects.link(red_door)
        bpy.context.scene.collection.objects.unlink(red_door)
        red_door.data.materials.append(mat_crimson)
        
        # Oval Inspection Window
        bpy.ops.mesh.primitive_cylinder_add(radius=0.18, depth=0.07, location=(-1.76, door_y_brf, 1.45), rotation=(0, math.pi/2, 0))
        oval_win = bpy.context.active_object
        oval_win.name = "Briefing_DoorOvalWindow"
        oval_win.scale = (1.0, 1.0, 1.4)
        col_briefing.objects.link(oval_win)
        bpy.context.scene.collection.objects.unlink(oval_win)
        oval_win.data.materials.append(mat_space_glass)
        
        # Window opening next to door (Reference 5 Match)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-1.76, 22.4, 1.45))
        win_obs = bpy.context.active_object
        win_obs.name = "Briefing_LeftWallObsWindow"
        win_obs.scale = (0.04, 1.10, 0.75)
        col_briefing.objects.link(win_obs)
        bpy.context.scene.collection.objects.unlink(win_obs)
        win_obs.data.materials.append(mat_space_glass)

        # Back Wall (Y = 25.5)
        bm_bwall = bmesh.new()
        v1 = bm_bwall.verts.new((-1.8, brf_y_end, 0.0))
        v2 = bm_bwall.verts.new(( 2.2, brf_y_end, 0.0))
        v3 = bm_bwall.verts.new(( 2.2, brf_y_end, 2.70))
        v4 = bm_bwall.verts.new((-1.8, brf_y_end, 2.70))
        bm_bwall.faces.new([v4, v3, v2, v1])
        create_mesh_obj("Briefing_BackWall", bm_bwall, col_briefing, mat_hull)
        
        for bx in [-0.6, 0.6]:
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(bx, brf_y_end - 0.05, 1.45))
            b_box = bpy.context.active_object
            b_box.name = f"Briefing_Breaker_{bx:+.1f}"
            b_box.scale = (0.35, 0.06, 0.65)
            col_briefing.objects.link(b_box)
            bpy.context.scene.collection.objects.unlink(b_box)
            b_box.data.materials.append(mat_hull_dark)

        # Tactical Briefing Conference Table (Oriented horizontally across room, Reference 5 Match)
        tbl_x = 0.20
        tbl_y = 23.2
        for px in [tbl_x - 0.45, tbl_x + 0.45]:
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(px, tbl_y, 0.38))
            ped = bpy.context.active_object
            ped.name = f"BriefingTable_Pedestal_{px:+.2f}"
            ped.scale = (0.24, 0.45, 0.76)
            col_briefing.objects.link(ped)
            bpy.context.scene.collection.objects.unlink(ped)
            ped.data.materials.append(mat_hull_dark)
            
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(tbl_x, tbl_y, 0.78))
        tbl_top = bpy.context.active_object
        tbl_top.name = "BriefingTable_Chassis"
        tbl_top.scale = (1.60, 0.95, 0.08)
        col_briefing.objects.link(tbl_top)
        bpy.context.scene.collection.objects.unlink(tbl_top)
        tbl_top.data.materials.append(mat_hull_dark)
        
        bm_disp = bmesh.new()
        uv_layer = bm_disp.loops.layers.uv.verify()
        v1 = bm_disp.verts.new((-0.68, -0.37, 0.0))
        v2 = bm_disp.verts.new(( 0.68, -0.37, 0.0))
        v3 = bm_disp.verts.new(( 0.68,  0.37, 0.0))
        v4 = bm_disp.verts.new((-0.68,  0.37, 0.0))
        f_disp = bm_disp.faces.new([v1, v2, v3, v4])
        f_disp.loops[0][uv_layer].uv = (0.0, 0.0)
        f_disp.loops[1][uv_layer].uv = (1.0, 0.0)
        f_disp.loops[2][uv_layer].uv = (1.0, 1.0)
        f_disp.loops[3][uv_layer].uv = (0.0, 1.0)
        disp_obj = create_mesh_obj("BriefingTable_HoloDisplay", bm_disp, col_briefing, mat_table_holo)
        disp_obj.location = (tbl_x, tbl_y, 0.83)
        
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(tbl_x, tbl_y, 0.81))
        tbl_lip = bpy.context.active_object
        tbl_lip.name = "BriefingTable_CrimsonLip"
        tbl_lip.scale = (1.62, 0.97, 0.025)
        col_briefing.objects.link(tbl_lip)
        bpy.context.scene.collection.objects.unlink(tbl_lip)
        tbl_lip.data.materials.append(mat_anodized)

        # Ergonomic Swivel Command Chairs (Reference 5 Match)
        def create_command_chair(chair_name, loc, rot_z_deg):
            rot_z = math.radians(rot_z_deg)
            bpy.ops.mesh.primitive_cylinder_add(radius=0.30, depth=0.08, location=(loc[0], loc[1], 0.08))
            c_base = bpy.context.active_object
            c_base.name = f"{chair_name}_Base"
            col_briefing.objects.link(c_base)
            bpy.context.scene.collection.objects.unlink(c_base)
            c_base.data.materials.append(mat_chair_metal)
            
            bpy.ops.mesh.primitive_cylinder_add(radius=0.038, depth=0.32, location=(loc[0], loc[1], 0.24))
            col_obj = bpy.context.active_object
            col_obj.name = f"{chair_name}_Column"
            col_briefing.objects.link(col_obj)
            bpy.context.scene.collection.objects.unlink(col_obj)
            col_obj.data.materials.append(mat_chair_metal)
            
            # Curved Horseshoe / Oval Skeletal Backrest Frame
            bpy.ops.mesh.primitive_torus_add(major_radius=0.22, minor_radius=0.025, major_segments=24, minor_segments=12, location=(loc[0] - 0.08 * math.sin(rot_z), loc[1] + 0.08 * math.cos(rot_z), 0.72), rotation=(math.pi/2, 0, rot_z))
            exo = bpy.context.active_object
            exo.name = f"{chair_name}_CurvedExoFrame"
            exo.scale = (1.0, 1.0, 1.4)
            col_briefing.objects.link(exo)
            bpy.context.scene.collection.objects.unlink(exo)
            exo.data.materials.append(mat_chair_metal)
            
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(loc[0], loc[1], 0.46), rotation=(0, 0, rot_z))
            seat = bpy.context.active_object
            seat.name = f"{chair_name}_SeatCushion"
            seat.scale = (0.42, 0.42, 0.10)
            col_briefing.objects.link(seat)
            bpy.context.scene.collection.objects.unlink(seat)
            seat.data.materials.append(mat_cushion)
            
            bx = loc[0] - 0.08 * math.sin(rot_z)
            by = loc[1] + 0.08 * math.cos(rot_z)
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(bx, by, 0.74), rotation=(0, 0, rot_z))
            back = bpy.context.active_object
            back.name = f"{chair_name}_BackCushion"
            back.scale = (0.30, 0.08, 0.42)
            col_briefing.objects.link(back)
            bpy.context.scene.collection.objects.unlink(back)
            back.data.materials.append(mat_cushion)

        create_command_chair("CommandChair_Foreground", (0.05, 22.1, 0.0), -25)
        create_command_chair("CommandChair_Background", (0.35, 24.3, 0.0), 160)

        # Foreground Wall Service Box (Reference 5 Match)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-1.35, 20.35, 1.45))
        wbox = bpy.context.active_object
        wbox.name = "Briefing_ForegroundWallControlBox"
        wbox.scale = (0.05, 0.35, 0.55)
        col_briefing.objects.link(wbox)
        bpy.context.scene.collection.objects.unlink(wbox)
        wbox.data.materials.append(mat_hull_dark)

    # -------------------------------------------------------------------------
    # 5. SPINAL ENVIRONMENT ASSEMBLY
    # -------------------------------------------------------------------------
    # Module A: Master Spinal Corridor (Reference 1 Match)
    y_m1_start = -12.0
    y_m1_end   =  -4.8
    build_deck_floor("Deck_Corridor_M1", y_m1_start, y_m1_end, col_struct)
    build_ceiling_infrastructure(y_m1_start, y_m1_end)
    build_bulkhead_ring("BulkheadRing_M1_0", -12.0, col_struct, has_kick_lights=True, has_red_beacon=False)
    build_wall_cassettes("WallCassettes_M1_0_L", -12.0, -9.6, side="LEFT", has_observation_window=False)
    build_wall_cassettes("WallCassettes_M1_0_R", -12.0, -9.6, side="RIGHT", has_observation_window=True)
    build_bulkhead_ring("BulkheadRing_M1_1_Beacon", -9.6, col_struct, has_kick_lights=True, has_red_beacon=True)
    build_wall_cassettes("WallCassettes_M1_1_L", -9.6, -7.2, side="LEFT", has_observation_window=False)
    build_wall_cassettes("WallCassettes_M1_1_R", -9.6, -7.2, side="RIGHT", has_observation_window=False)
    build_bulkhead_ring("BulkheadRing_M1_2", -7.2, col_struct, has_kick_lights=True, has_red_beacon=False)
    build_wall_cassettes("WallCassettes_M1_2_L", -7.2, -4.8, side="LEFT", has_observation_window=False)
    build_wall_cassettes("WallCassettes_M1_2_R", -7.2, -4.8, side="RIGHT", has_observation_window=False)
    build_bulkhead_ring("BulkheadRing_M1_Terminus", -4.8, col_struct, has_kick_lights=True, has_red_beacon=False)
    build_security_airlock_portal(-4.75)

    # Module B & C: Avionics Operations Bay & Airlock (Reference 2 & 3 Match)
    y_m2_start = -4.0
    y_m2_end   =  3.0
    build_deck_floor("Deck_Corridor_M2", y_m2_start, y_m2_end, col_struct)
    build_ceiling_infrastructure(y_m2_start, y_m2_end)
    build_bulkhead_ring("BulkheadRing_M2_0", -4.0, col_struct, has_kick_lights=True, has_red_beacon=False)
    build_avionics_workstations(-4.0, -1.6)
    build_bulkhead_ring("BulkheadRing_M2_1", -1.6, col_struct, has_kick_lights=True, has_red_beacon=False)
    build_wall_cassettes("WallCassettes_M2_1_L", -1.6, 0.8, side="LEFT", has_observation_window=False)
    build_wall_cassettes("WallCassettes_M2_1_R", -1.6, 0.8, side="RIGHT", has_observation_window=False)
    build_bulkhead_ring("BulkheadRing_M2_2", 0.8, col_struct, has_kick_lights=True, has_red_beacon=False)
    build_wall_cassettes("WallCassettes_M2_2_L", 0.8, 2.8, side="LEFT", has_observation_window=False)
    build_wall_cassettes("WallCassettes_M2_2_R", 0.8, 2.8, side="RIGHT", has_observation_window=False)
    build_bulkhead_ring("BulkheadRing_M2_Terminus", 2.8, col_struct, has_kick_lights=True, has_red_beacon=False)
    build_security_airlock_portal(2.85)

    # Module D: Crew Habitation & Stasis Bunk (Reference 4 Match)
    build_crew_habitation_bay()
    
    # Module E: Tactical Briefing Lounge (Reference 5 Match)
    build_tactical_briefing_lounge()

    # Smooth shading across meshes
    for obj in bpy.data.objects:
        if obj.type == 'MESH':
            for f in obj.data.polygons:
                f.use_smooth = True

    # -------------------------------------------------------------------------
    # 6. CINEMATIC PRODUCTION CAMERAS (EXACT MATCH TO 5 REFERENCE IMAGES)
    # -------------------------------------------------------------------------
    def setup_camera(name, loc, rot_deg, lens, is_active=False):
        cam_data = bpy.data.cameras.new(name + "_Data")
        cam_data.lens = lens
        cam_data.clip_start = 0.05
        cam_data.clip_end = 250.0
        cam_obj = bpy.data.objects.new(name, cam_data)
        cam_obj.location = Vector(loc)
        cam_obj.rotation_euler = Euler((math.radians(rot_deg[0]), math.radians(rot_deg[1]), math.radians(rot_deg[2])), 'XYZ')
        col_cameras.objects.link(cam_obj)
        if is_active:
            bpy.context.scene.camera = cam_obj
        return cam_obj

    # Camera 1: Master Arterial Corridor (Reference 1 Match - One-Point Perspective down corridor)
    cam1 = setup_camera("Cam_Shot1_ArterialCorridor", (0.0, -12.40, 1.38), (90.0, 0.0, 0.0), 32.0, is_active=True)
    
    # Camera 2: Avionics Operations Bay (Reference 2 Match - Dual Workstations & Glowing HUDs)
    cam2 = setup_camera("Cam_Shot2_AvionicsBay", (0.0, -3.75, 1.15), (89.5, 0.0, 0.0), 22.0)
    
    # Camera 3: Crimson Airlock Portal (Reference 3 Match - 45° Medium Focus on Blast Door & Ladder)
    cam3 = setup_camera("Cam_Shot3_CrimsonAirlock", (-0.80, 0.60, 1.32), (86.5, 0.0, -20.0), 30.0)
    
    # Camera 4: Crew Habitation & Stasis Niche (Reference 4 Match - Sleep Pod, Viewport & Lounge Chair)
    cam4 = setup_camera("Cam_Shot4_CrewHabitation", (0.0, 9.80, 1.35), (88.0, 0.0, 0.0), 20.0)
    
    # Camera 5: Command Briefing Lounge (Reference 5 Match - Circular Portal, Table, Chairs & Deep Space)
    cam5 = setup_camera("Cam_Shot5_BriefingLounge", (-0.15, 19.80, 1.35), (87.5, 0.0, 6.0), 20.0)

    # -------------------------------------------------------------------------
    # 7. WORLD & RENDER SETTINGS (DARK INDUSTRIAL CINEMATIC GRADING)
    # -------------------------------------------------------------------------
    world = bpy.context.scene.world
    if not world:
        world = bpy.data.worlds.new("DeepSpace_World")
        bpy.context.scene.world = world
    wnodes = world.node_tree.nodes
    wlinks = world.node_tree.links
    wnodes.clear()
    
    w_out = wnodes.new("ShaderNodeOutputWorld")
    w_bg = wnodes.new("ShaderNodeBackground")
    w_bg.inputs["Color"].default_value = (0.001, 0.0015, 0.0025, 1.0)
    w_bg.inputs["Strength"].default_value = 0.4
    wlinks.new(w_bg.outputs["Background"], w_out.inputs["Surface"])
    
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 1200
    scene.render.resolution_y = 1200
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - High Contrast'
    
    try:
        scene.eevee.use_raytracing = True
        scene.eevee.use_fast_gi = True
        scene.eevee.gi_diffuse_bounces = 3
        scene.eevee.taa_render_samples = 64
    except Exception as e:
        print("EEVEE setting note:", e)

    print("Deep space vessel interior generated successfully!")
    
    st.export_blend("scene.blend")
    print("Exported scene.blend successfully.")

    # -------------------------------------------------------------------------
    # 8. RENDER ALL 5 REFERENCE TARGET SHOTS (SQUARE 1:1 FORMAT)
    # -------------------------------------------------------------------------
    cams = [
        ("shot_1.png", cam1),
        ("shot_2.png", cam2),
        ("shot_3.png", cam3),
        ("shot_4.png", cam4),
        ("shot_5.png", cam5)
    ]
    
    for filename, cam_obj in cams:
        scene.camera = cam_obj
        scene.render.filepath = os.path.abspath(filename)
        bpy.ops.render.render(write_still=True)
        print(f"Rendered {filename}")

if __name__ == "__main__":
    build_scene()
