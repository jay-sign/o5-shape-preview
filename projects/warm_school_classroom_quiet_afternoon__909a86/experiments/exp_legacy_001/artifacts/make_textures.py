"""
Procedural Texture Generator for School Classroom Scene (Makoto Shinkai / KyoAni Aesthetic)
Generates high-resolution raster textures using PIL, numpy, and system Japanese fonts.
"""

import os
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

def get_japanese_font(size, bold=False):
    for font_name in ["msgothic.ttc", "YuGothB.ttc" if bold else "YuGothM.ttc", "YuGothM.ttc", "meiryo.ttc", "arial.ttf"]:
        try:
            return ImageFont.truetype(font_name, size)
        except Exception:
            pass
    return ImageFont.load_default(size=size)

def get_font(size, bold=False):
    for font_name in ["arialbd.ttf" if bold else "arial.ttf", "segoeui.ttf", "msgothic.ttc"]:
        try:
            return ImageFont.truetype(font_name, size)
        except Exception:
            pass
    return ImageFont.load_default(size=size)


# ==============================================================================
# 1. CHALKBOARD ART TEXTURE (4096 x 1024)
# ==============================================================================
def make_chalkboard_texture(path="chalkboard_art.png", width=4096, height=1024):
    # Deep matte blackboard green base (#1E3F30)
    base_color = (30, 63, 48)
    img = Image.new("RGBA", (width, height), base_color + (255,))
    
    # Surface grain & subtle color modulation
    np_arr = np.array(img, dtype=np.int16)
    np.random.seed(42)
    noise = np.random.randint(-8, 8, (height, width, 4))
    noise[:, :, 3] = 0
    np_arr = np.clip(np_arr + noise, 0, 255).astype(np.uint8)
    img = Image.fromarray(np_arr, "RGBA")
    draw = ImageDraw.Draw(img)
    
    # Chalk dust & eraser streaks across the board
    for _ in range(120):
        y = np.random.randint(60, height - 30)
        x_start = np.random.randint(0, width - 600)
        x_end = x_start + np.random.randint(300, 1200)
        h = np.random.randint(15, 55)
        alpha = np.random.randint(8, 22)
        draw.rounded_rectangle([x_start, y, min(x_end, width), y + h], radius=10, fill=(240, 248, 242, alpha))
    
    # Heavy chalk dust settled along lower tray
    for y in range(height - 160, height):
        prog = (y - (height - 160)) / 160.0
        dust_alpha = int(60 * (prog ** 1.3))
        draw.line([(0, y), (width, y)], fill=(245, 250, 245, dust_alpha))
        
    def chalk_text(x, y, text, size=48, color=(255, 255, 255, 255), use_jp=True, bold=True):
        f = get_japanese_font(size, bold=bold) if use_jp else get_font(size, bold=bold)
        # 5 slight offsets to simulate rough light-scattering chalk particles
        for ox, oy, a_mult in [(-1, 0, 0.45), (1, 0, 0.45), (0, -1, 0.45), (0, 1, 0.45), (0, 0, 1.0)]:
            c = (color[0], color[1], color[2], int(color[3] * a_mult))
            draw.text((x + ox, y + oy), text, fill=c, font=f)

    # ---------------------------------------------------------
    # LEFT SECTION: Cultural Festival Cafe Menu ("喫茶ポッポ")
    # ---------------------------------------------------------
    draw.rounded_rectangle([100, 80, 1300, 940], radius=24, outline=(255, 235, 180, 240), width=5)
    draw.rounded_rectangle([115, 95, 1285, 925], radius=16, outline=(255, 235, 180, 140), width=2)
    
    chalk_text(360, 120, "3-A 喫茶ポッポ", size=68, color=(255, 245, 180, 255), bold=True)
    chalk_text(340, 205, "～ Cafe Poppo Menu ～", size=42, color=(190, 235, 255, 240), bold=True)
    
    items = [
        ("ホットコーヒー (Hot Coffee)", "300円"),
        ("アイスシトラスティー (Iced Citrus Tea)", "250円"),
        ("ふわふわパンケーキ (Honey Pancakes)", "450円"),
        ("ベリーメロンパフェ (Berry Melon Parfait)", "400円"),
        ("抹茶ロールケーキ (Matcha Roll Cake)", "350円"),
    ]
    for i, (dish, price) in enumerate(items):
        y_pos = 285 + i * 85
        chalk_text(150, y_pos, f"◆ {dish}", size=36, color=(255, 255, 255, 255))
        chalk_text(1050, y_pos, price, size=38, color=(255, 225, 120, 255), bold=True)
        draw.line([(680, y_pos + 26), (1030, y_pos + 26)], fill=(220, 230, 220, 130), width=2)
        
    # Food Chalk Illustrations
    # Coffee cup
    cup_x, cup_y = 300, 790
    draw.arc([cup_x - 50, cup_y - 35, cup_x + 50, cup_y + 35], start=0, end=180, fill=(255, 255, 255, 240), width=4)
    draw.line([(cup_x - 50, cup_y - 35), (cup_x + 50, cup_y - 35)], fill=(255, 255, 255, 240), width=4)
    draw.arc([cup_x + 45, cup_y - 25, cup_x + 80, cup_y + 15], start=270, end=90, fill=(255, 255, 255, 240), width=4)
    draw.ellipse([cup_x - 65, cup_y + 32, cup_x + 65, cup_y + 52], outline=(255, 255, 255, 210), width=3)
    for s_ox in [-20, 0, 20]:
        draw.arc([cup_x + s_ox - 12, cup_y - 75, cup_x + s_ox + 12, cup_y - 45], start=180, end=360, fill=(255, 255, 255, 190), width=3)
        
    # Pancakes stack
    pan_x, pan_y = 660, 790
    for pi in range(3):
        py = pan_y + (2 - pi) * 20
        draw.ellipse([pan_x - 70, py - 15, pan_x + 70, py + 15], outline=(255, 230, 130, 255), fill=(255, 215, 110, 100), width=4)
    draw.polygon([(pan_x - 18, pan_y - 32), (pan_x + 14, pan_y - 36), (pan_x + 24, pan_y - 20), (pan_x - 8, pan_y - 16)], outline=(255, 255, 120, 255), fill=(255, 255, 140, 220))
    
    # Parfait glass
    par_x, par_y = 1020, 780
    draw.polygon([(par_x - 38, par_y - 38), (par_x + 38, par_y - 38), (par_x + 14, par_y + 38), (par_x - 14, par_y + 38)], outline=(255, 220, 245, 240), width=4)
    draw.ellipse([par_x - 26, par_y + 38, par_x + 26, par_y + 52], outline=(255, 220, 245, 220), width=3)
    draw.ellipse([par_x - 15, par_y - 56, par_x + 15, par_y - 32], fill=(255, 100, 130, 255))

    # ---------------------------------------------------------
    # CENTER SECTION: Main Title "放課後", "文化祭準備", Cute Chibi Characters
    # ---------------------------------------------------------
    chalk_text(1640, 95, "放 課 後", size=135, color=(255, 255, 255, 255), bold=True)
    chalk_text(1520, 250, "～ 文化祭準備中 ～", size=75, color=(255, 235, 140, 255), bold=True)
    chalk_text(1780, 345, "『 静かに！ 』", size=52, color=(255, 175, 175, 250), bold=True)
    
    # Chibi anime chef girl character in center
    cg_x, cg_y = 1720, 630
    draw.ellipse([cg_x - 80, cg_y - 80, cg_x + 80, cg_y + 80], outline=(255, 255, 255, 255), width=5)
    # Chef hat
    draw.polygon([(cg_x - 48, cg_y - 75), (cg_x + 48, cg_y - 75), (cg_x + 65, cg_y - 135), (cg_x - 65, cg_y - 135)], outline=(255, 255, 255, 255), fill=(255, 255, 255, 50), width=4)
    draw.ellipse([cg_x - 70, cg_y - 160, cg_x + 70, cg_y - 120], outline=(255, 255, 255, 255), fill=(255, 255, 255, 70), width=4)
    # Happy eyes and smile
    draw.arc([cg_x - 48, cg_y - 25, cg_x - 16, cg_y + 8], start=180, end=360, fill=(255, 255, 255, 255), width=5)
    draw.arc([cg_x + 16, cg_y - 25, cg_x + 48, cg_y + 8], start=180, end=360, fill=(255, 255, 255, 255), width=5)
    draw.arc([cg_x - 24, cg_y + 14, cg_x + 24, cg_y + 44], start=0, end=180, fill=(255, 150, 160, 255), width=5)
    # Blush
    draw.ellipse([cg_x - 62, cg_y + 12, cg_x - 36, cg_y + 30], fill=(255, 130, 160, 180))
    draw.ellipse([cg_x + 36, cg_y + 12, cg_x + 62, cg_y + 30], fill=(255, 130, 160, 180))
    # Body with apron
    draw.polygon([(cg_x - 55, cg_y + 80), (cg_x + 55, cg_y + 80), (cg_x + 75, cg_y + 190), (cg_x - 75, cg_y + 190)], outline=(255, 255, 255, 255), width=5)
    draw.line([(cg_x - 38, cg_y + 105), (cg_x + 38, cg_y + 105)], fill=(255, 255, 255, 230), width=3)

    # Chibi Tanuki boy character next to her
    tb_x, tb_y = 2160, 630
    draw.ellipse([tb_x - 75, tb_y - 75, tb_x + 75, tb_y + 75], outline=(255, 255, 255, 255), width=5)
    draw.ellipse([tb_x - 70, tb_y - 92, tb_x - 38, tb_y - 60], outline=(255, 255, 255, 255), width=4)
    draw.ellipse([tb_x + 38, tb_y - 92, tb_x + 70, tb_y - 60], outline=(255, 255, 255, 255), width=4)
    # Tanuki eye patches
    draw.ellipse([tb_x - 60, tb_y - 32, tb_x - 10, tb_y + 18], outline=(255, 220, 140, 220), fill=(255, 190, 110, 80), width=3)
    draw.ellipse([tb_x + 10, tb_y - 32, tb_x + 60, tb_y + 18], outline=(255, 220, 140, 220), fill=(255, 190, 110, 80), width=3)
    # Winking eye & smile
    draw.line([(tb_x - 50, tb_y - 6), (tb_x - 22, tb_y - 6)], fill=(255, 255, 255, 255), width=5)
    draw.ellipse([tb_x + 28, tb_y - 14, tb_x + 44, tb_y + 2], fill=(255, 255, 255, 255))
    draw.arc([tb_x - 22, tb_y + 16, tb_x + 22, tb_y + 46], start=0, end=180, fill=(255, 140, 150, 255), width=5)
    # Holding spatula
    draw.polygon([(tb_x - 50, tb_y + 75), (tb_x + 50, tb_y + 75), (tb_x + 65, tb_y + 185), (tb_x - 65, tb_y + 185)], outline=(255, 255, 255, 255), width=5)
    draw.line([(tb_x + 70, tb_y + 105), (tb_x + 120, tb_y + 45)], fill=(255, 255, 255, 255), width=4)
    draw.rectangle([tb_x + 110, tb_y + 25, tb_x + 140, tb_y + 55], outline=(255, 255, 255, 255), width=3)

    # ---------------------------------------------------------
    # RIGHT SECTION: Countdown Box, Duty Schedule & Rules
    # ---------------------------------------------------------
    draw.rounded_rectangle([2720, 90, 3960, 420], radius=20, outline=(255, 90, 90, 255), width=6)
    draw.rounded_rectangle([2735, 105, 3945, 405], radius=14, outline=(255, 160, 160, 180), width=2)
    chalk_text(2820, 130, "文化祭まで", size=60, color=(255, 255, 255, 255), bold=True)
    chalk_text(3410, 100, "７", size=150, color=(255, 70, 70, 255), bold=True)
    chalk_text(3690, 175, "日 ！", size=75, color=(255, 255, 255, 255), bold=True)
    chalk_text(2870, 310, "～ 最高の思い出をつくろう！ ～", size=40, color=(255, 235, 150, 250), bold=True)

    # Duty Schedule Grid
    draw.rounded_rectangle([2720, 460, 3960, 940], radius=20, outline=(190, 230, 255, 240), width=5)
    chalk_text(3040, 490, "【 本日の作業予定 】", size=48, color=(190, 240, 255, 255), bold=True)
    
    tasks = [
        ("① 外装看板・立て看板作成 (Cardboard Standee)", "装飾係", "進行中"),
        ("② 教室装飾・黒板アート仕上げ (Chalkboard Art)", "美術部", "完了！"),
        ("③ メニュー表印刷・配布準備 (Menu Prints)", "庶務係", "17:00迄"),
        ("④ 備品確認・机の移動・清掃 (Cleanup & Setup)", "全員", "17:30～"),
    ]
    for i, (task, who, stat) in enumerate(tasks):
        y_pos = 580 + i * 82
        chalk_text(2760, y_pos, task, size=34, color=(255, 255, 255, 250))
        chalk_text(3780, y_pos, f"[{stat}]", size=34, color=(255, 225, 110, 255) if "完了" in stat else (170, 240, 255, 255), bold=True)
        draw.line([(2760, y_pos + 46), (3930, y_pos + 46)], fill=(190, 220, 220, 100), width=1)

    img.save(path, "PNG")
    print(f"Generated {path} ({width}x{height})")


# ==============================================================================
# 2. OPEN MATH NOTEBOOK TEXTURE (2048 x 1536)
# ==============================================================================
def make_notebook_texture(path="notebook_math.png", width=2048, height=1536):
    img = Image.new("RGBA", (width, height), (252, 250, 242, 255))
    draw = ImageDraw.Draw(img)
    
    spine_x = width // 2
    for x in range(spine_x - 60, spine_x + 60):
        dist = abs(x - spine_x)
        shadow_a = int(75 * (1.0 - dist / 60.0))
        draw.line([(x, 0), (x, height)], fill=(40, 30, 20, shadow_a))
        
    grid_color = (195, 215, 230, 170)
    for x in range(80, spine_x - 40, 32):
        draw.line([(x, 60), (x, height - 60)], fill=grid_color, width=1)
    for x in range(spine_x + 40, width - 80, 32):
        draw.line([(x, 60), (x, height - 60)], fill=grid_color, width=1)
    for y in range(60, height - 60, 32):
        draw.line([(80, y), (spine_x - 40, y)], fill=grid_color, width=1)
        draw.line([(spine_x + 40, y), (width - 80, y)], fill=grid_color, width=1)
        
    draw.line([(180, 60), (180, height - 60)], fill=(240, 130, 130, 210), width=2)
    draw.line([(spine_x + 140, 60), (spine_x + 140, height - 60)], fill=(240, 130, 130, 210), width=2)
    
    f_title = get_japanese_font(42, bold=True)
    f_text = get_japanese_font(30, bold=True)
    f_math = get_font(34, bold=True)
    f_doodle = get_japanese_font(26, bold=True)
    
    # Left Page: Calculus Proof & Japanese notes
    draw.text((220, 90), "第4章　関数の極限と微分法", fill=(30, 50, 130, 255), font=f_title)
    draw.text((220, 155), "【定理 4.2】 平均値の定理 (Mean Value Theorem)", fill=(35, 35, 35, 240), font=f_text)
    draw.text((220, 210), "関数 f(x) が閉区間 [a, b] で連続、開区間 (a, b) で微分可能なとき、", fill=(45, 45, 45, 230), font=f_text)
    draw.text((260, 270), "f'(c) = [ f(b) - f(a) ] / (b - a)   (a < c < b)", fill=(190, 20, 20, 255), font=f_math)
    draw.text((220, 345), "を満たす実数 c が少なくとも1つ存在する。", fill=(45, 45, 45, 230), font=f_text)
    
    # Geometric curve illustration
    ax_x, ax_y = 300, 720
    draw.line([(ax_x, ax_y + 140), (ax_x, ax_y - 200)], fill=(70, 70, 70, 240), width=3)
    draw.line([(ax_x - 30, ax_y), (ax_x + 500, ax_y)], fill=(70, 70, 70, 240), width=3)
    draw.text((ax_x + 510, ax_y - 20), "x", fill=(70, 70, 70, 240), font=f_math)
    draw.text((ax_x - 20, ax_y - 240), "y", fill=(70, 70, 70, 240), font=f_math)
    
    curve_pts = []
    for cx in range(0, 440, 10):
        t = cx / 420.0
        cy = int(150 * math.sin(t * math.pi) + 35 * math.sin(t * 3 * math.pi))
        curve_pts.append((ax_x + cx, ax_y - cy))
    draw.line(curve_pts, fill=(30, 85, 215, 255), width=4)
    draw.line([(ax_x + 40, ax_y - 45), (ax_x + 380, ax_y - 140)], fill=(220, 40, 40, 240), width=3)
    draw.line([(ax_x + 100, ax_y - 175), (ax_x + 320, ax_y - 110)], fill=(35, 170, 60, 240), width=3)
    
    # Margin Cat Doodle
    cat_x, cat_y = 700, 1200
    draw.ellipse([cat_x - 50, cat_y - 40, cat_x + 50, cat_y + 40], outline=(50, 50, 60, 240), width=3)
    draw.polygon([(cat_x - 40, cat_y - 32), (cat_x - 22, cat_y - 68), (cat_x - 6, cat_y - 35)], outline=(50, 50, 60, 240), width=3)
    draw.polygon([(cat_x + 6, cat_y - 35), (cat_x + 22, cat_y - 68), (cat_x + 40, cat_y - 32)], outline=(50, 50, 60, 240), width=3)
    draw.arc([cat_x - 28, cat_y - 12, cat_x - 6, cat_y + 12], start=0, end=180, fill=(50, 50, 60, 240), width=3)
    draw.arc([cat_x + 6, cat_y - 12, cat_x + 28, cat_y + 12], start=0, end=180, fill=(50, 50, 60, 240), width=3)
    draw.text((cat_x - 50, cat_y + 50), "zzZ... 眠い...", fill=(90, 90, 105, 230), font=f_doodle)

    # Right Page: Cultural Festival Prep Notes & English practice
    draw.text((spine_x + 180, 90), "◆ 文化祭準備 To-Do リスト", fill=(190, 45, 45, 255), font=f_title)
    
    todo = [
        ("[v] 看板用の段ボールカット (完了)", (50, 150, 50, 255)),
        ("[v] ポスカでイラスト着色 (進行中)", (50, 150, 50, 255)),
        ("[ ] カフェメニューの最終確認", (190, 50, 50, 255)),
        ("[ ] BGMプレイリスト作成", (40, 40, 50, 240)),
        ("[ ] エプロンと三角巾の準備", (40, 40, 50, 240)),
    ]
    for i, (t_text, col) in enumerate(todo):
        draw.text((spine_x + 180, 165 + i * 60), t_text, fill=col, font=f_text)
        
    draw.text((spine_x + 180, 510), "English Expression Review:", fill=(30, 60, 140, 255), font=f_title)
    draw.text((spine_x + 180, 575), "\"The golden afternoon sun filled the quiet classroom.\"", fill=(35, 35, 45, 240), font=f_math)
    draw.text((spine_x + 180, 640), "→ 放課後の教室に、黄金色の西日が差し込んでいた。", fill=(50, 50, 65, 230), font=f_text)
    
    draw.text((spine_x + 460, 1200), "文化祭まであと7日！", fill=(210, 50, 50, 255), font=f_title)
    
    img.save(path, "PNG")
    print(f"Generated {path} ({width}x{height})")


# ==============================================================================
# 3. A2 SELF-HEALING CUTTING MAT TEXTURE (1024 x 1024)
# ==============================================================================
def make_cutting_mat_texture(path="cutting_mat.png", width=1024, height=1024):
    base_color = (25, 70, 48)
    img = Image.new("RGBA", (width, height), base_color + (255,))
    draw = ImageDraw.Draw(img)
    
    grid_col = (180, 230, 200, 190)
    major_grid_col = (225, 255, 235, 250)
    
    for x in range(40, width - 40, 20):
        is_major = (x - 40) % 100 == 0
        draw.line([(x, 40), (x, height - 40)], fill=major_grid_col if is_major else grid_col, width=2 if is_major else 1)
        
    for y in range(40, height - 40, 20):
        is_major = (y - 40) % 100 == 0
        draw.line([(40, y), (width - 40, y)], fill=major_grid_col if is_major else grid_col, width=2 if is_major else 1)
        
    draw.line([(40, height - 40), (width - 40, 40)], fill=(225, 255, 210, 160), width=2)
    
    for x in range(40, width - 40, 5):
        h = 12 if (x - 40) % 50 == 0 else (8 if (x - 40) % 10 == 0 else 4)
        draw.line([(x, 40), (x, 40 + h)], fill=major_grid_col, width=1)
        draw.line([(x, height - 40), (x, height - 40 - h)], fill=major_grid_col, width=1)
        
    f_num = get_font(20, bold=True)
    for i, x in enumerate(range(40, width - 40, 100)):
        draw.text((x + 4, 46), f"{i*10}", fill=major_grid_col, font=f_num)
        
    f_logo = get_font(26, bold=True)
    draw.text((width - 270, height - 75), "OLFA CUTTING MAT A2", fill=major_grid_col, font=f_logo)
    
    img.save(path, "PNG")
    print(f"Generated {path} ({width}x{height})")


# ==============================================================================
# 4. SEIKO CLASSROOM CLOCK FACE (1024 x 1024)
# ==============================================================================
def make_clock_texture(path="clock_face.png", width=1024, height=1024):
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    
    cx, cy, r = width // 2, height // 2, width // 2 - 30
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(250, 248, 242, 255), outline=(170, 165, 155, 255), width=16)
    draw.ellipse([cx - r + 18, cy - r + 18, cx + r - 18, cy + r - 18], outline=(205, 200, 190, 255), width=3)
    
    f_num = get_font(70, bold=True)
    f_seiko = get_font(30, bold=True)
    
    draw.text((cx - 55, cy - 145), "SEIKO", fill=(45, 45, 45, 255), font=f_seiko)
    draw.text((cx - 42, cy - 110), "QUARTZ", fill=(110, 110, 110, 220), font=get_font(20))
    
    for i in range(60):
        angle = math.radians(i * 6 - 90)
        cos_a = math.cos(angle)
        sin_a = math.sin(angle)
        
        if i % 5 == 0:
            x1 = cx + (r - 40) * cos_a
            y1 = cy + (r - 40) * sin_a
            x2 = cx + (r - 85) * cos_a
            y2 = cy + (r - 85) * sin_a
            draw.line([(x1, y1), (x2, y2)], fill=(25, 25, 25, 255), width=9)
            
            hour_num = 12 if i == 0 else i // 5
            nx = cx + (r - 135) * cos_a
            ny = cy + (r - 135) * sin_a
            bbox = draw.textbbox((0, 0), str(hour_num), font=f_num)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            draw.text((nx - tw / 2, ny - th / 2), str(hour_num), fill=(20, 20, 20, 255), font=f_num)
        else:
            x1 = cx + (r - 40) * cos_a
            y1 = cy + (r - 40) * sin_a
            x2 = cx + (r - 65) * cos_a
            y2 = cy + (r - 65) * sin_a
            draw.line([(x1, y1), (x2, y2)], fill=(80, 80, 80, 230), width=3)
            
    # Hands pointing to 16:15 (4:15 PM)
    h_ang = math.radians(4.25 * 30 - 90)
    hx = cx + (r - 200) * math.cos(h_ang)
    hy = cy + (r - 200) * math.sin(h_ang)
    draw.line([(cx, cy), (hx, hy)], fill=(20, 20, 20, 255), width=18)
    
    m_ang = math.radians(15.33 * 6 - 90)
    mx = cx + (r - 90) * math.cos(m_ang)
    my = cy + (r - 90) * math.sin(m_ang)
    draw.line([(cx, cy), (mx, my)], fill=(20, 20, 20, 255), width=12)
    
    s_ang = math.radians(20 * 6 - 90)
    sx = cx + (r - 70) * math.cos(s_ang)
    sy = cy + (r - 70) * math.sin(s_ang)
    draw.line([(cx - 40 * math.cos(s_ang), cy - 40 * math.sin(s_ang)), (sx, sy)], fill=(220, 40, 40, 255), width=4)
    draw.ellipse([cx - 15, cy - 15, cx + 15, cy + 15], fill=(220, 40, 40, 255), outline=(20, 20, 20, 255), width=2)
    
    img.save(path, "PNG")
    print(f"Generated {path} ({width}x{height})")


# ==============================================================================
# 5. STUDENT POSTERS & CALLIGRAPHY TEXTURE (2048 x 1024)
# ==============================================================================
def make_student_posters_texture(path="student_posters.png", width=2048, height=1024):
    img = Image.new("RGBA", (width, height), (248, 245, 238, 255))
    draw = ImageDraw.Draw(img)
    
    # POSTER 1: Calligraphy "笑顔" (Smile)
    draw.rectangle([50, 50, 450, 950], fill=(255, 252, 245, 255), outline=(35, 35, 35, 255), width=6)
    f_cal = get_japanese_font(180, bold=True)
    draw.text((130, 190), "笑", fill=(18, 18, 18, 255), font=f_cal)
    draw.text((130, 430), "顔", fill=(18, 18, 18, 255), font=f_cal)
    draw.rectangle([210, 710, 280, 780], outline=(200, 35, 35, 255), width=5)
    draw.text((220, 715), "印", fill=(200, 35, 35, 255), font=get_japanese_font(48, bold=True))
    draw.text((150, 825), "三年Ａ組 佐藤", fill=(35, 35, 35, 250), font=get_japanese_font(30, bold=True))
    
    # POSTER 2: Cultural Festival Sign "文化祭まで ７日"
    draw.rectangle([500, 50, 1050, 450], fill=(255, 255, 255, 255), outline=(220, 45, 45, 255), width=8)
    draw.text((540, 90), "文化祭まで", fill=(25, 25, 25, 255), font=get_japanese_font(64, bold=True))
    draw.text((850, 60), "７", fill=(220, 40, 40, 255), font=get_japanese_font(165, bold=True))
    draw.text((970, 180), "日", fill=(25, 25, 25, 255), font=get_japanese_font(72, bold=True))
    draw.text((560, 325), "〜 各係は進捗報告をお願いします 〜", fill=(55, 55, 65, 250), font=get_japanese_font(32, bold=True))
    
    # POSTER 3: Calligraphy "飛躍" (Leap Forward)
    draw.rectangle([500, 500, 1050, 950], fill=(255, 252, 245, 255), outline=(35, 35, 35, 255), width=6)
    draw.text((680, 535), "飛 躍", fill=(18, 18, 18, 255), font=get_japanese_font(125, bold=True))
    draw.text((560, 740), "目標：全員で創る最高の秋祭り", fill=(35, 35, 45, 240), font=get_japanese_font(34, bold=True))
    draw.rectangle([920, 780, 980, 840], outline=(200, 35, 35, 255), width=4)
    draw.text((930, 785), "印", fill=(200, 35, 35, 255), font=get_japanese_font(40, bold=True))

    # POSTER 4: Watercolor Autumn Landscape Painting
    draw.rectangle([1100, 50, 1600, 450], fill=(230, 240, 250, 255), outline=(170, 150, 130, 255), width=4)
    p_draw = ImageDraw.Draw(img)
    for py in range(55, 300):
        prog = (py - 55) / 245.0
        r_c = int(255 * (1 - prog) + 120 * prog)
        g_c = int(180 * (1 - prog) + 160 * prog)
        b_c = int(120 * (1 - prog) + 220 * prog)
        p_draw.line([(1105, py), (1595, py)], fill=(r_c, g_c, b_c, 255))
    p_draw.ellipse([1400, 120, 1490, 210], fill=(255, 220, 130, 255))
    p_draw.polygon([(1105, 445), (1220, 260), (1350, 340), (1480, 220), (1595, 380), (1595, 445)], fill=(60, 110, 80, 255))
    p_draw.polygon([(1105, 445), (1180, 360), (1320, 420), (1450, 350), (1595, 445)], fill=(180, 120, 50, 255))
    draw.text((1120, 410), "「秋の夕暮れ」 3年 高橋", fill=(255, 255, 255, 255), font=get_japanese_font(26, bold=True))

    # POSTER 5: Classroom Duty & Cleaning Schedule Chart
    draw.rectangle([1100, 500, 1600, 950], fill=(255, 255, 255, 255), outline=(50, 90, 155, 255), width=5)
    draw.text((1180, 525), "【 係・掃除当番表 】", fill=(25, 55, 135, 255), font=get_japanese_font(38, bold=True))
    duties = [
        ("黒板・教卓", "田中・渡辺"),
        ("掃き掃除", "小林・中村"),
        ("ゴミ出し", "加藤・吉田"),
        ("窓・カーテン", "松本・井上"),
    ]
    for di, (d_name, d_who) in enumerate(duties):
        dy_pos = 600 + di * 75
        draw.rectangle([1130, dy_pos, 1320, dy_pos + 50], fill=(230, 240, 255, 255), outline=(110, 150, 215, 255), width=2)
        draw.text((1150, dy_pos + 10), d_name, fill=(20, 40, 90, 255), font=get_japanese_font(28, bold=True))
        draw.text((1350, dy_pos + 10), d_who, fill=(35, 35, 45, 255), font=get_japanese_font(30, bold=True))
        draw.line([(1130, dy_pos + 60), (1570, dy_pos + 60)], fill=(190, 205, 225, 200), width=1)

    # POSTER 6: Watercolor Sunflower Painting
    draw.rectangle([1650, 50, 2000, 450], fill=(255, 250, 245, 255), outline=(170, 150, 130, 255), width=4)
    p_draw.ellipse([1760, 280, 1890, 420], fill=(70, 120, 180, 255))
    for s_angle in range(0, 360, 45):
        s_rad = math.radians(s_angle)
        sx = 1825 + 75 * math.cos(s_rad)
        sy = 200 + 75 * math.sin(s_rad)
        p_draw.ellipse([sx - 20, sy - 20, sx + 20, sy + 20], fill=(255, 200, 40, 255))
    p_draw.ellipse([1795, 170, 1855, 230], fill=(120, 70, 30, 255))
    draw.text((1670, 410), "「向日葵」 3年 渡辺", fill=(35, 35, 35, 250), font=get_japanese_font(24, bold=True))

    img.save(path, "PNG")
    print(f"Generated {path} ({width}x{height})")


# ==============================================================================
# 6. MASCOT CARDBOARD STANDEE TEXTURE (1024 x 1024)
# ==============================================================================
def make_mascot_standee_texture(path="mascot_standee.png", width=1024, height=1024):
    img = Image.new("RGBA", (width, height), (215, 180, 135, 255))
    draw = ImageDraw.Draw(img)
    
    np_arr = np.array(img, dtype=np.int16)
    noise = np.random.randint(-12, 12, (height, width, 4))
    noise[:, :, 3] = 0
    np_arr = np.clip(np_arr + noise, 0, 255).astype(np.uint8)
    img = Image.fromarray(np_arr, "RGBA")
    draw = ImageDraw.Draw(img)
    
    cx, cy = width // 2, height // 2 + 30
    
    # Body
    draw.ellipse([cx - 240, cy - 20, cx + 240, cy + 380], fill=(165, 105, 55, 255), outline=(85, 45, 15, 255), width=8)
    draw.ellipse([cx - 160, cy + 60, cx + 160, cy + 340], fill=(252, 242, 222, 255), outline=(85, 45, 15, 255), width=6)
    
    # Head & ears
    draw.ellipse([cx - 210, cy - 300, cx + 210, cy + 80], fill=(185, 120, 65, 255), outline=(85, 45, 15, 255), width=8)
    draw.ellipse([cx - 220, cy - 360, cx - 110, cy - 230], fill=(145, 85, 38, 255), outline=(85, 45, 15, 255), width=7)
    draw.ellipse([cx - 190, cy - 330, cx - 140, cy - 260], fill=(245, 185, 185, 255))
    draw.ellipse([cx + 110, cy - 360, cx + 220, cy - 230], fill=(145, 85, 38, 255), outline=(85, 45, 15, 255), width=7)
    draw.ellipse([cx + 140, cy - 330, cx + 190, cy - 260], fill=(245, 185, 185, 255))
    
    # Chef hat
    draw.polygon([(cx - 120, cy - 280), (cx + 120, cy - 280), (cx + 160, cy - 420), (cx - 160, cy - 420)], fill=(255, 255, 255, 255), outline=(45, 45, 45, 255), width=7)
    draw.ellipse([cx - 180, cy - 490, cx + 180, cy - 390], fill=(255, 255, 255, 255), outline=(45, 45, 45, 255), width=7)
    
    # Mask & big sparkling eyes
    draw.ellipse([cx - 180, cy - 180, cx - 30, cy - 40], fill=(85, 45, 20, 255))
    draw.ellipse([cx + 30, cy - 180, cx + 180, cy - 40], fill=(85, 45, 20, 255))
    
    draw.ellipse([cx - 140, cy - 150, cx - 70, cy - 70], fill=(25, 15, 15, 255))
    draw.ellipse([cx - 130, cy - 145, cx - 100, cy - 115], fill=(255, 255, 255, 255))
    draw.ellipse([cx + 70, cy - 150, cx + 140, cy - 70], fill=(25, 15, 15, 255))
    draw.ellipse([cx + 80, cy - 145, cx + 110, cy - 115], fill=(255, 255, 255, 255))
    
    draw.ellipse([cx - 50, cy - 60, cx + 50, cy + 20], fill=(255, 245, 230, 255), outline=(85, 45, 15, 255), width=5)
    draw.ellipse([cx - 20, cy - 45, cx + 20, cy - 15], fill=(35, 15, 15, 255))
    draw.arc([cx - 30, cy - 10, cx + 30, cy + 15], start=0, end=180, fill=(35, 15, 15, 255), width=5)
    
    # Apron
    draw.polygon([(cx - 110, cy + 60), (cx + 110, cy + 60), (cx + 140, cy + 280), (cx - 140, cy + 280)], fill=(255, 115, 75, 255), outline=(85, 35, 15, 255), width=6)
    draw.text((cx - 65, cy + 115), "3-A", fill=(255, 255, 255, 255), font=get_font(64, bold=True))
    draw.text((cx - 125, cy + 195), "喫茶ポッポ", fill=(255, 255, 255, 255), font=get_japanese_font(44, bold=True))
    
    img.save(path, "PNG")
    print(f"Generated {path} ({width}x{height})")


# ==============================================================================
# 7. GLICO POCKY BOX TEXTURE (512 x 512)
# ==============================================================================
def make_pocky_box_texture(path="pocky_box.png", width=512, height=512):
    img = Image.new("RGBA", (width, height), (225, 25, 30, 255))
    draw = ImageDraw.Draw(img)
    
    f_logo = get_font(56, bold=True)
    draw.text((width // 2 - 105, 55), "Pocky", fill=(255, 255, 255, 255), font=f_logo)
    draw.text((width // 2 - 95, 128), "CHOCOLATE", fill=(255, 230, 150, 255), font=get_font(28, bold=True))
    
    for i in range(5):
        sx = 135 + i * 52
        draw.line([(sx, 465), (sx + 40, 215)], fill=(240, 195, 135, 255), width=15)
        draw.line([(sx + 15, 375), (sx + 40, 215)], fill=(70, 35, 15, 255), width=17)
        
    draw.text((30, 450), "Glico", fill=(255, 255, 255, 250), font=get_font(30, bold=True))
    draw.text((width - 150, 450), "2 Packs", fill=(255, 255, 255, 250), font=get_font(24, bold=True))
    
    img.save(path, "PNG")
    print(f"Generated {path} ({width}x{height})")


# ==============================================================================
# 8. BOOKSHELF BOOK SPINES TEXTURE (2048 x 1024)
# ==============================================================================
def make_book_spines_texture(path="book_spines.png", width=2048, height=1024):
    img = Image.new("RGBA", (width, height), (242, 238, 228, 255))
    draw = ImageDraw.Draw(img)
    
    book_titles = [
        ("新編 現代文 改訂版", (40, 80, 150), "国語"),
        ("最新 世界史Ｂ", (165, 55, 45), "歴史"),
        ("高等学校 数学 III", (40, 135, 75), "数学"),
        ("物理基礎・物理", (145, 90, 25), "理科"),
        ("CLOVER 総合英語", (115, 45, 135), "英語"),
        ("新詳 政治・経済", (45, 115, 125), "公民"),
        ("国語辞典 第七版", (30, 40, 55), "辞書"),
        ("英和中辞典 COMPASS", (85, 30, 35), "辞書"),
        ("高校生のための情報 I", (25, 105, 170), "情報"),
        ("2023 文化祭記録集", (248, 248, 242), "資料"),
        ("生徒会活動報告 第38号", (242, 242, 238), "資料"),
        ("進路指導の手引き 2024", (248, 248, 242), "資料"),
        ("青春ブタ野郎はバニーガール先輩の夢を見ない", (90, 130, 175), "文庫"),
        ("涼宮ハルヒの憂鬱", (205, 85, 35), "文庫"),
        ("響け！ ユーフォニアム", (215, 165, 45), "文庫"),
    ]
    
    num_books = 32
    bw = width / num_books
    
    for bi in range(num_books):
        bx = int(bi * bw)
        title, col, cat = book_titles[bi % len(book_titles)]
        
        draw.rectangle([bx, 0, int(bx + bw - 2), height], fill=col + (255,))
        draw.line([(bx, 35), (int(bx + bw - 2), 35)], fill=(255, 240, 170, 220), width=3)
        draw.line([(bx, height - 35), (int(bx + bw - 2), height - 35)], fill=(255, 240, 170, 220), width=3)
        
        f_spine = get_japanese_font(int(bw * 0.42), bold=True)
        f_sub = get_japanese_font(int(bw * 0.28), bold=True)
        text_col = (255, 255, 255, 255) if col[0] + col[1] + col[2] < 450 else (25, 25, 35, 255)
        
        y_cur = 75
        for char in title[:14]:
            draw.text((bx + int(bw * 0.25), y_cur), char, fill=text_col, font=f_spine)
            y_cur += int(bw * 0.48)
            if y_cur > height - 110:
                break
                
        draw.text((bx + int(bw * 0.2), height - 80), cat, fill=text_col, font=f_sub)
        
    img.save(path, "PNG")
    print(f"Generated {path} ({width}x{height})")


# ==============================================================================
# 9. POLKA DOT & STRAWBERRY PENCIL CASE TEXTURE (512 x 512)
# ==============================================================================
def make_pencil_case_texture(path="pencil_case_pattern.png", width=512, height=512):
    img = Image.new("RGBA", (width, height), (255, 200, 212, 255))
    draw = ImageDraw.Draw(img)
    
    dot_spacing = 64
    for y in range(0, height + dot_spacing, dot_spacing):
        for x in range(0, width + dot_spacing, dot_spacing):
            ox = (dot_spacing // 2) if (y // dot_spacing) % 2 == 1 else 0
            draw.ellipse([x + ox - 11, y - 11, x + ox + 11, y + 11], fill=(255, 255, 255, 235))
            
    for sy in range(dot_spacing // 2, height, dot_spacing * 2):
        for sx in range(dot_spacing // 2, width, dot_spacing * 2):
            draw.ellipse([sx - 9, sy - 9, sx + 9, sy + 11], fill=(245, 65, 85, 250))
            draw.polygon([(sx - 4, sy - 11), (sx + 4, sy - 11), (sx, sy - 15)], fill=(75, 185, 75, 250))
            
    img.save(path, "PNG")
    print(f"Generated {path} ({width}x{height})")


# ==============================================================================
# 10. SKY ENVIRONMENT DOME BACKDROP (2048 x 1024)
# ==============================================================================
def make_sky_texture(path="exterior_sky.png", width=2048, height=1024):
    img = Image.new("RGBA", (width, height), (130, 195, 245, 255))
    draw = ImageDraw.Draw(img)
    
    for y in range(height):
        prog = y / float(height)
        if prog < 0.45:
            t = prog / 0.45
            r = int(85 * (1 - t) + 130 * t)
            g = int(150 * (1 - t) + 195 * t)
            b = int(230 * (1 - t) + 245 * t)
        else:
            t = (prog - 0.45) / 0.55
            r = int(130 * (1 - t) + 252 * t)
            g = int(195 * (1 - t) + 215 * t)
            b = int(245 * (1 - t) + 135 * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b, 255))
        
    np.random.seed(99)
    for _ in range(35):
        cx = np.random.randint(100, width - 100)
        cy = np.random.randint(150, int(height * 0.65))
        w = np.random.randint(180, 500)
        h = np.random.randint(80, 200)
        for _ in range(8):
            px = cx + np.random.randint(-w // 3, w // 3)
            py = cy + np.random.randint(-h // 3, h // 3)
            pr = np.random.randint(h // 2, h)
            draw.ellipse([px - pr, py - pr // 2, px + pr, py + pr // 2], fill=(255, 252, 245, 210))
            
    img.save(path, "PNG")
    print(f"Generated {path} ({width}x{height})")


def main():
    make_chalkboard_texture()
    make_notebook_texture()
    make_cutting_mat_texture()
    make_clock_texture()
    make_student_posters_texture()
    make_mascot_standee_texture()
    make_pocky_box_texture()
    make_book_spines_texture()
    make_pencil_case_texture()
    make_sky_texture()
    print("All procedural textures successfully generated.")

if __name__ == "__main__":
    main()
