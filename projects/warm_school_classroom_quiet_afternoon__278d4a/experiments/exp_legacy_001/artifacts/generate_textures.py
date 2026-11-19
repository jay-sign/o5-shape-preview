"""
generate_textures.py
Generates rich, high-resolution AAA textures for the Japanese Golden Hour Classroom.
"""

import os
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

TEXTURES_DIR = os.path.join(os.path.dirname(__file__), "textures")
os.makedirs(TEXTURES_DIR, exist_ok=True)


def create_chalkboard_texture():
    """Create rich, high-contrast chalkboard texture matching the reference art."""
    width, height = 4096, 1365  # 3:1 aspect ratio matching 3.6m x 1.2m board
    
    # 1. Base deep forest-green slate
    img = Image.new("RGBA", (width, height), (20, 42, 30, 255))
    draw = ImageDraw.Draw(img)
    
    # Subtle slate texture / grain
    np.random.seed(42)
    noise = np.random.randint(-6, 7, (height, width, 3), dtype=np.int16)
    arr = np.array(img, dtype=np.int16)
    arr[:, :, :3] = np.clip(arr[:, :, :3] + noise, 0, 255)
    img = Image.fromarray(arr.astype(np.uint8))
    draw = ImageDraw.Draw(img)
    
    # 2. Ghosted erased chalk smudges
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ol_draw = ImageDraw.Draw(overlay)
    
    for _ in range(75):
        y = np.random.randint(50, height - 80)
        x1 = np.random.randint(30, width - 900)
        x2 = x1 + np.random.randint(400, 1300)
        h = np.random.randint(35, 150)
        alpha = np.random.randint(8, 25)
        ol_draw.ellipse([x1, y, x2, y + h], fill=(245, 246, 240, alpha))
        
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=22))
    img = Image.alpha_composite(img, overlay)
    draw = ImageDraw.Draw(img)
    
    # Helper to draw chalk text/strokes with rich opacity and powdery bloom
    def draw_chalk_line(points, color=(255, 255, 255, 255), width=12):
        # Outer soft powder glow
        p_color = (color[0], color[1], color[2], max(40, int(color[3] * 0.35)))
        draw.line(points, fill=p_color, width=width + 10, joint="curve")
        # Core solid chalk stroke
        draw.line(points, fill=color, width=width, joint="curve")

    def draw_chalk_rect(bbox, color=(255, 235, 130, 245), width=7, corner=18):
        x1, y1, x2, y2 = bbox
        draw.rounded_rectangle(bbox, radius=corner, outline=color, width=width)
        draw.rounded_rectangle([x1 - 2, y1 - 2, x2 + 2, y2 + 2], radius=corner, outline=(color[0], color[1], color[2], 70), width=width + 5)

    # 3. Main Chalkboard Art & Typography
    # -------------------------------------------------------------
    # Left Section: "放課後" (After School)
    draw_chalk_rect([140, 100, 800, 740], color=(255, 240, 150, 240), width=8, corner=22)
    
    # Large Kanji strokes for 放課後
    # 放
    f_x, f_y = 210, 160
    draw_chalk_line([(f_x+25, f_y), (f_x+115, f_y)], (255, 255, 255, 255), 18)
    draw_chalk_line([(f_x+70, f_y-25), (f_x+70, f_y+140)], (255, 255, 255, 255), 18)
    draw_chalk_line([(f_x+25, f_y+70), (f_x+105, f_y+70), (f_x+90, f_y+160), (f_x+35, f_y+150)], (255, 255, 255, 255), 18)
    draw_chalk_line([(f_x+145, f_y+20), (f_x+225, f_y)], (255, 255, 255, 255), 18)
    draw_chalk_line([(f_x+185, f_y+10), (f_x+130, f_y+160)], (255, 255, 255, 255), 18)
    draw_chalk_line([(f_x+160, f_y+70), (f_x+235, f_y+160)], (255, 255, 255, 255), 18)
    
    # 課
    k_x, k_y = 490, 160
    draw_chalk_line([(k_x+10, k_y), (k_x+80, k_y)], (255, 255, 255, 255), 16)
    draw_chalk_line([(k_x+15, k_y+32), (k_x+75, k_y+32)], (255, 255, 255, 255), 16)
    draw_chalk_line([(k_x+15, k_y+62), (k_x+75, k_y+62)], (255, 255, 255, 255), 16)
    draw_chalk_line([(k_x+15, k_y+90), (k_x+75, k_y+90), (k_x+75, k_y+140), (k_x+15, k_y+140), (k_x+15, k_y+90)], (255, 255, 255, 255), 16)
    draw_chalk_line([(k_x+105, k_y+15), (k_x+205, k_y+15), (k_x+205, k_y+80), (k_x+105, k_y+80), (k_x+105, k_y+15)], (255, 255, 255, 255), 16)
    draw_chalk_line([(k_x+155, k_y+15), (k_x+155, k_y+165)], (255, 255, 255, 255), 16)
    draw_chalk_line([(k_x+100, k_y+95), (k_x+210, k_y+95)], (255, 255, 255, 255), 16)
    draw_chalk_line([(k_x+120, k_y+105), (k_x+95, k_y+170)], (255, 255, 255, 255), 16)
    draw_chalk_line([(k_x+185, k_y+105), (k_x+210, k_y+170)], (255, 255, 255, 255), 16)

    # 後
    h_x, h_y = 350, 360
    draw_chalk_line([(h_x+32, h_y), (h_x+10, h_y+40)], (255, 255, 255, 255), 16)
    draw_chalk_line([(h_x+45, h_y+35), (h_x+10, h_y+135)], (255, 255, 255, 255), 16)
    draw_chalk_line([(h_x+75, h_y+25), (h_x+155, h_y+25), (h_x+110, h_y+70), (h_x+160, h_y+70), (h_x+135, h_y+135)], (255, 255, 255, 255), 16)
    draw_chalk_line([(h_x+80, h_y+60), (h_x+60, h_y+150), (h_x+175, h_y+150)], (255, 255, 255, 255), 16)

    # Sub-text in box: "静かに！" (Quietly!)
    draw_chalk_line([(230, 590), (300, 570), (290, 665), (240, 655)], (255, 230, 120, 250), 12)
    draw_chalk_line([(340, 580), (410, 580), (380, 675)], (255, 230, 120, 250), 12)
    draw_chalk_line([(450, 590), (475, 665)], (255, 230, 120, 250), 12)
    draw_chalk_line([(525, 575), (525, 640)], (255, 130, 130, 250), 14)
    draw_chalk_line([(525, 655), (525, 668)], (255, 130, 130, 250), 14)
    
    draw.ellipse([600, 625, 628, 652], fill=(140, 225, 255, 250))
    draw_chalk_line([(620, 630), (620, 570), (660, 560), (660, 620)], (140, 225, 255, 250), 8)
    draw.ellipse([645, 610, 672, 638], fill=(140, 225, 255, 250))

    # -------------------------------------------------------------
    # Center Section: Big Main Header "文化祭準備"
    bx, by = 1350, 100
    # Decorative Ribbon Banner
    draw_chalk_line([(bx-200, by+40), (bx+1240, by+40)], (255, 235, 140, 255), 14)
    draw_chalk_line([(bx-180, by+175), (bx+1220, by+175)], (255, 235, 140, 255), 14)
    draw_chalk_line([(bx-200, by+40), (bx-260, by+105), (bx-180, by+175)], (255, 235, 140, 255), 12)
    draw_chalk_line([(bx+1240, by+40), (bx+1300, by+105), (bx+1220, by+175)], (255, 235, 140, 255), 12)
    
    # Characters "文 化 祭 準 備"
    # 文
    draw_chalk_line([(bx-30, by+72), (bx+90, by+72)], (255, 255, 255, 255), 18)
    draw_chalk_line([(bx+30, by+50), (bx+30, by+88)], (255, 255, 255, 255), 18)
    draw_chalk_line([(bx+48, by+82), (bx-15, by+160)], (255, 255, 255, 255), 18)
    draw_chalk_line([(bx+20, by+88), (bx+90, by+160)], (255, 255, 255, 255), 18)

    # 化
    draw_chalk_line([(bx+160, by+78), (bx+125, by+158)], (255, 255, 255, 255), 18)
    draw_chalk_line([(bx+138, by+100), (bx+138, by+165)], (255, 255, 255, 255), 18)
    draw_chalk_line([(bx+180, by+82), (bx+240, by+82), (bx+215, by+165), (bx+255, by+160)], (255, 255, 255, 255), 18)

    # 祭
    draw_chalk_line([(bx+325, by+68), (bx+282, by+96)], (255, 255, 255, 255), 16)
    draw_chalk_line([(bx+348, by+68), (bx+380, by+96)], (255, 255, 255, 255), 16)
    draw_chalk_line([(bx+280, by+102), (bx+390, by+102)], (255, 255, 255, 255), 16)
    draw_chalk_line([(bx+330, by+102), (bx+292, by+165)], (255, 255, 255, 255), 16)
    draw_chalk_line([(bx+342, by+112), (bx+385, by+165)], (255, 255, 255, 255), 16)

    # 準
    draw_chalk_line([(bx+450, by+78), (bx+478, by+72)], (255, 255, 255, 255), 16)
    draw_chalk_line([(bx+445, by+106), (bx+474, by+98)], (255, 255, 255, 255), 16)
    draw_chalk_line([(bx+438, by+150), (bx+478, by+126)], (255, 255, 255, 255), 16)
    draw_chalk_line([(bx+502, by+72), (bx+600, by+72)], (255, 255, 255, 255), 16)
    draw_chalk_line([(bx+550, by+65), (bx+550, by+165)], (255, 255, 255, 255), 16)
    draw_chalk_line([(bx+508, by+102), (bx+595, by+102)], (255, 255, 255, 255), 16)
    draw_chalk_line([(bx+496, by+130), (bx+606, by+130)], (255, 255, 255, 255), 16)
    draw_chalk_line([(bx+490, by+165), (bx+612, by+165)], (255, 255, 255, 255), 16)

    # 備
    draw_chalk_line([(bx+675, by+72), (bx+645, by+158)], (255, 255, 255, 255), 16)
    draw_chalk_line([(bx+662, by+102), (bx+662, by+165)], (255, 255, 255, 255), 16)
    draw_chalk_line([(bx+695, by+72), (bx+770, by+72), (bx+752, by+106), (bx+702, by+106)], (255, 255, 255, 255), 16)
    draw_chalk_line([(bx+692, by+116), (bx+776, by+116)], (255, 255, 255, 255), 16)
    draw_chalk_line([(bx+696, by+135), (bx+770, by+135)], (255, 255, 255, 255), 16)
    draw_chalk_line([(bx+715, by+116), (bx+702, by+165)], (255, 255, 255, 255), 16)
    draw_chalk_line([(bx+748, by+116), (bx+762, by+165)], (255, 255, 255, 255), 16)

    # -------------------------------------------------------------
    # Center Artwork: Chibi Anime Schoolgirl Mascot & Cafe Theme!
    cx, cy = 1880, 480
    draw.arc([cx-120, cy-120, cx+120, cy+120], start=25, end=335, fill=(255, 255, 255, 255), width=10)
    draw_chalk_line([(cx-95, cy-70), (cx-52, cy-20), (cx-12, cy-65), (cx+38, cy-25), (cx+75, cy-65), (cx+98, cy-42)], (255, 235, 160, 255), 9)
    draw_chalk_line([(cx-90, cy-105), (cx+90, cy-105)], (255, 185, 215, 255), 10)
    draw.arc([cx-95, cy-195, cx+95, cy-85], start=180, end=0, fill=(255, 255, 255, 255), width=10)
    
    # Eyes
    draw.ellipse([cx-60, cy-10, cx-28, cy+38], fill=(255, 255, 255, 255))
    draw.ellipse([cx+28, cy-10, cx+60, cy+38], fill=(255, 255, 255, 255))
    draw.ellipse([cx-50, cy-2, cx-36, cy+24], fill=(20, 42, 30, 255))
    draw.ellipse([cx+36, cy-2, cx+50, cy+24], fill=(20, 42, 30, 255))
    
    draw_chalk_line([(cx-85, cy+38), (cx-65, cy+46)], (255, 150, 180, 250), 8)
    draw_chalk_line([(cx+65, cy+46), (cx+85, cy+38)], (255, 150, 180, 250), 8)
    draw.arc([cx-25, cy+32, cx+25, cy+70], start=0, end=180, fill=(255, 255, 255, 255), width=9)
    draw_chalk_line([(cx-55, cy+102), (cx-85, cy+230), (cx+85, cy+230), (cx+55, cy+102)], (255, 255, 255, 250), 9)
    draw_chalk_line([(cx-45, cy+145), (cx+45, cy+145)], (255, 215, 235, 250), 8)

    # 1. Pancakes stack (Left of Mascot)
    px, py = 1380, 510
    for i in range(3):
        draw.ellipse([px-95, py+i*30, px+95, py+48+i*30], outline=(255, 235, 150, 255), width=9)
    draw_chalk_rect([px-24, py-20, px+24, py+22], color=(255, 255, 130, 255), width=7, corner=4)
    draw_chalk_line([(px+8, py+22), (px+22, py+56), (px+15, py+88)], (255, 215, 90, 250), 8)
    draw.ellipse([px-135, py+88, px+135, py+148], outline=(255, 255, 255, 250), width=8)

    # 2. Parfait glass (Right of Mascot)
    fx, fy = 2360, 470
    draw_chalk_line([(fx-55, fy), (fx+55, fy), (fx+35, fy+145), (fx+15, fy+185), (fx-15, fy+185), (fx-35, fy+145), (fx-55, fy)], (150, 235, 255, 255), 9)
    draw.ellipse([fx-50, fy+180, fx+50, fy+210], outline=(150, 235, 255, 255), width=8)
    draw.arc([fx-50, fy-50, fx+50, fy+15], start=180, end=0, fill=(255, 255, 255, 255), width=9)
    draw.ellipse([fx-20, cy-75, fx+20, cy-40], fill=(255, 85, 110, 255))
    draw_chalk_line([(fx, cy-75), (fx+22, cy-105)], (130, 235, 110, 255), 7)
    draw_chalk_line([(fx+22, fy-55), (fx+60, fy-125)], (255, 165, 215, 255), 8)

    # 3. Steaming Tea Cup (Far Left)
    tx, ty = 980, 510
    draw.arc([tx-60, ty-10, tx+60, ty+60], start=0, end=180, fill=(255, 255, 255, 255), width=8)
    draw_chalk_line([(tx-60, ty+10), (tx+60, ty+10)], (255, 255, 255, 255), 8)
    draw.arc([tx+50, ty, tx+88, ty+46], start=-90, end=90, fill=(255, 255, 255, 255), width=7)
    draw.ellipse([tx-82, ty+55, tx+82, ty+88], outline=(255, 255, 255, 250), width=7)
    draw_chalk_line([(tx-22, ty-22), (tx-28, ty-50), (tx-15, ty-78)], (240, 240, 240, 230), 6)
    draw_chalk_line([(tx+15, ty-22), (tx+26, ty-50), (tx+14, ty-78)], (240, 240, 240, 230), 6)

    # -------------------------------------------------------------
    # Right Box 1: "文化祭まで" & Giant Red "7" & "日"
    rx, ry = 2850, 110
    draw_chalk_rect([rx, ry, rx+560, ry+580], color=(255, 225, 130, 250), width=9, corner=22)
    draw_chalk_line([(rx+50, ry+75), (rx+510, ry+75)], (255, 255, 255, 250), 10)
    n7_x, n7_y = rx+175, ry+160
    draw_chalk_line([(n7_x, n7_y), (n7_x+220, n7_y), (n7_x+95, n7_y+290)], (255, 55, 55, 255), 40)
    draw_chalk_line([(n7_x, n7_y), (n7_x+220, n7_y), (n7_x+95, n7_y+290)], (255, 240, 100, 255), 24)
    d_x, d_y = rx+415, ry+305
    draw_chalk_rect([d_x, d_y, d_x+105, d_y+130], color=(255, 255, 255, 255), width=12, corner=4)
    draw_chalk_line([(d_x+8, d_y+65), (d_x+97, d_y+65)], (255, 255, 255, 255), 12)

    # Sub-box: "班分け表" (Team Roster)
    draw_chalk_rect([rx+30, ry+460, rx+530, ry+550], color=(150, 235, 255, 230), width=7, corner=12)
    draw_chalk_line([(rx+60, ry+505), (rx+500, ry+505)], (255, 255, 255, 230), 8)

    # Far Right Schedule Table
    sx, sy = 3480, 110
    draw_chalk_rect([sx, sy, sx+560, sy+700], color=(210, 245, 230, 230), width=8, corner=18)
    for row in range(1, 6):
        draw_chalk_line([(sx+20, sy+row*115), (sx+540, sy+row*115)], (255, 255, 255, 220), 5)
    draw_chalk_line([(sx+190, sy+20), (sx+190, sy+680)], (255, 255, 255, 220), 5)

    # Sparkles and stars
    sparkles = [(1100, 250), (1250, 360), (2120, 290), (2540, 250), (2780, 400), (1660, 230), (2440, 600), (1450, 690)]
    for sp_x, sp_y in sparkles:
        draw_chalk_line([(sp_x-22, sp_y), (sp_x+22, sp_y)], (255, 255, 170, 250), 7)
        draw_chalk_line([(sp_x, sp_y-22), (sp_x, sp_y+22)], (255, 255, 170, 250), 7)
        draw.ellipse([sp_x-7, sp_y-7, sp_x+7, sp_y+7], fill=(255, 255, 255, 255))

    # Bottom Area: Pinned Paper Notices
    nx, ny = 910, 720
    draw_chalk_rect([nx, ny, nx+320, ny+420], color=(255, 255, 255, 255), width=6, corner=4)
    draw.ellipse([nx+150, ny+12, nx+170, ny+32], fill=(255, 50, 50, 255))
    for line in range(1, 7):
        draw_chalk_line([(nx+25, ny+50+line*50), (nx+295, ny+50+line*50)], (210, 230, 255, 230), 5)

    nx2, ny2 = 2500, 720
    draw_chalk_rect([nx2, ny2, nx2+340, ny2+420], color=(255, 255, 255, 255), width=6, corner=4)
    draw.ellipse([nx2+160, ny2+12, nx2+180, ny2+32], fill=(50, 130, 255, 255))
    for line in range(1, 7):
        draw_chalk_line([(nx2+25, ny+50+line*50), (nx2+315, ny+50+line*50)], (255, 230, 190, 230), 5)

    # 4. Chalk dust accumulation along bottom
    dust_overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d_draw = ImageDraw.Draw(dust_overlay)
    dust_colors = [(255, 255, 255), (255, 240, 180), (180, 230, 255), (255, 200, 210)]
    for _ in range(4500):
        dx = np.random.randint(0, width)
        dy = height - int(abs(np.random.normal(0, 48)))
        if 0 <= dy < height:
            c = dust_colors[np.random.randint(len(dust_colors))]
            alpha = np.random.randint(60, 220)
            d_draw.point((dx, dy), fill=(c[0], c[1], c[2], alpha))
            
    dust_overlay = dust_overlay.filter(ImageFilter.GaussianBlur(radius=3))
    img = Image.alpha_composite(img, dust_overlay)
    
    out_path = os.path.join(TEXTURES_DIR, "chalkboard.png")
    img.save(out_path, quality=95)
    print(f"Saved {out_path}")
    return out_path


def create_parquet_texture():
    """Create rich warm Japanese birch parquet plank texture with amber-honey tones."""
    width, height = 2048, 2048
    img = Image.new("RGBA", (width, height), (210, 135, 60, 255))
    draw = ImageDraw.Draw(img)
    
    plank_h = height // 16
    np.random.seed(123)
    
    for row in range(16):
        y1 = row * plank_h
        y2 = (row + 1) * plank_h
        
        x_offset = (row * 370) % 512
        x_cuts = [0]
        curr_x = x_offset
        while curr_x < width:
            if curr_x > 0:
                x_cuts.append(curr_x)
            curr_x += np.random.randint(380, 580)
        x_cuts.append(width)
        
        for i in range(len(x_cuts) - 1):
            px1, px2 = x_cuts[i], x_cuts[i+1]
            base_r = int(np.clip(220 + np.random.normal(0, 14), 180, 250))
            base_g = int(np.clip(142 + np.random.normal(0, 12), 105, 180))
            base_b = int(np.clip(68 + np.random.normal(0, 10), 40, 100))
            
            draw.rectangle([px1, y1, px2, y2], fill=(base_r, base_g, base_b, 255))
            
            for _ in range(np.random.randint(20, 35)):
                gy = np.random.randint(y1+2, y2-2)
                g_col = (max(0, base_r - 22), max(0, base_g - 18), max(0, base_b - 14), 95)
                draw.line([(px1, gy), (px2, gy)], fill=g_col, width=np.random.choice([1, 2]))
                
            draw.rectangle([px1, y1, px2, y2], outline=(95, 48, 22, 220), width=2)
            
    out_path = os.path.join(TEXTURES_DIR, "parquet_birch.png")
    img.save(out_path, quality=95)
    print(f"Saved {out_path}")
    return out_path


def create_wall_posters():
    """Create individual wall poster textures."""
    # 1. Calligraphy Banner "笑顔" (Smile)
    img_egao = Image.new("RGBA", (800, 1200), (250, 246, 235, 255))
    draw = ImageDraw.Draw(img_egao)
    draw.rectangle([20, 20, 780, 1180], outline=(35, 25, 20, 255), width=18)
    draw.rectangle([42, 42, 758, 1158], outline=(190, 170, 140, 255), width=4)
    
    # "笑"
    draw.line([(240, 240), (360, 210)], fill=(20, 20, 20, 255), width=32, joint="curve")
    draw.line([(310, 180), (280, 280)], fill=(20, 20, 20, 255), width=28, joint="curve")
    draw.line([(440, 230), (560, 200)], fill=(20, 20, 20, 255), width=32, joint="curve")
    draw.line([(500, 170), (480, 270)], fill=(20, 20, 20, 255), width=28, joint="curve")
    draw.line([(220, 350), (580, 340)], fill=(20, 20, 20, 255), width=36, joint="curve")
    draw.line([(260, 430), (540, 430)], fill=(20, 20, 20, 255), width=32, joint="curve")
    draw.line([(400, 340), (400, 520)], fill=(20, 20, 20, 255), width=38, joint="curve")
    draw.line([(400, 450), (260, 570)], fill=(20, 20, 20, 255), width=34, joint="curve")
    draw.line([(380, 460), (540, 570), (570, 540)], fill=(20, 20, 20, 255), width=36, joint="curve")

    # "顔"
    draw.line([(220, 670), (380, 670)], fill=(20, 20, 20, 255), width=26, joint="curve")
    draw.line([(300, 640), (240, 750)], fill=(20, 20, 20, 255), width=26, joint="curve")
    draw.line([(240, 780), (370, 780), (360, 860), (240, 860), (240, 780)], fill=(20, 20, 20, 255), width=24, joint="curve")
    draw.line([(250, 890), (360, 960)], fill=(20, 20, 20, 255), width=26, joint="curve")
    draw.line([(420, 670), (570, 670)], fill=(20, 20, 20, 255), width=26, joint="curve")
    draw.line([(490, 640), (490, 700)], fill=(20, 20, 20, 255), width=24, joint="curve")
    draw.rectangle([430, 720, 560, 880], outline=(20, 20, 20, 255), width=24)
    draw.line([(430, 770), (560, 770)], fill=(20, 20, 20, 255), width=22)
    draw.line([(430, 825), (560, 825)], fill=(20, 20, 20, 255), width=22)
    draw.line([(460, 900), (430, 970)], fill=(20, 20, 20, 255), width=26, joint="curve")
    draw.line([(520, 900), (560, 970)], fill=(20, 20, 20, 255), width=26, joint="curve")

    draw.rectangle([540, 1020, 620, 1100], fill=(210, 35, 35, 255))
    draw.rectangle([548, 1028, 612, 1092], outline=(250, 246, 235, 255), width=3)
    img_egao.save(os.path.join(TEXTURES_DIR, "poster_egao.png"))

    # 2. Countdown Poster "文化祭まで 7日"
    img_cd = Image.new("RGBA", (600, 800), (252, 250, 244, 255))
    d_cd = ImageDraw.Draw(img_cd)
    d_cd.rectangle([40, 40, 560, 180], outline=(45, 45, 45, 255), width=6)
    d_cd.line([(60, 100), (540, 100)], fill=(30, 30, 30, 255), width=12)
    d_cd.line([(60, 140), (540, 140)], fill=(30, 30, 30, 255), width=10)
    # Giant Red "7"
    d_cd.line([(180, 270), (430, 270), (260, 680)], fill=(230, 25, 25, 255), width=56, joint="curve")
    # "日"
    d_cd.rectangle([390, 530, 520, 690], outline=(30, 30, 30, 255), width=18)
    d_cd.line([(390, 610), (520, 610)], fill=(30, 30, 30, 255), width=16)
    for tx, ty in [(30, 30), (530, 30), (30, 750), (530, 750)]:
        d_cd.polygon([(tx-15, ty+10), (tx+35, ty-25), (tx+45, ty-10), (tx-5, ty+25)], fill=(225, 205, 130, 220))
    img_cd.save(os.path.join(TEXTURES_DIR, "poster_countdown.png"))

    # 3. Duty Roster Table "当番表"
    img_duty = Image.new("RGBA", (700, 500), (252, 250, 244, 255))
    d_du = ImageDraw.Draw(img_duty)
    d_du.rectangle([20, 20, 680, 480], outline=(40, 40, 40, 255), width=5)
    d_du.rectangle([25, 25, 675, 90], fill=(215, 235, 250, 255))
    d_du.line([(220, 55), (480, 55)], fill=(20, 40, 80, 255), width=14)
    for c in range(1, 6):
        d_du.line([(25 + c * 108, 90), (25 + c * 108, 475)], fill=(60, 60, 60, 255), width=3)
    for r in range(1, 6):
        d_du.line([(25, 90 + r * 64), (675, 90 + r * 64)], fill=(60, 60, 60, 255), width=3)
    for c in range(5):
        for r in range(5):
            d_du.line([(45 + c * 108, 120 + r * 64), (115 + c * 108, 120 + r * 64)], fill=(40, 40, 40, 220), width=6)
    d_du.polygon([(10, 15), (45, -5), (55, 10), (20, 30)], fill=(225, 205, 130, 220))
    d_du.polygon([(650, 15), (685, -5), (695, 10), (660, 30)], fill=(225, 205, 130, 220))
    img_duty.save(os.path.join(TEXTURES_DIR, "poster_duty.png"))

    # 4. Student Watercolor Artworks
    img_art1 = Image.new("RGBA", (600, 800), (255, 255, 255, 255))
    d_a1 = ImageDraw.Draw(img_art1)
    for y in range(400):
        b = int(220 + y * 0.08)
        g = int(240 + y * 0.03)
        d_a1.line([(0, y), (600, y)], fill=(210, g, b, 255))
    d_a1.chord([-100, 350, 700, 950], start=180, end=0, fill=(120, 195, 100, 255))
    d_a1.chord([100, 420, 800, 980], start=180, end=0, fill=(90, 165, 75, 255))
    d_a1.line([(280, 550), (280, 320)], fill=(120, 80, 50, 255), width=26)
    d_a1.ellipse([160, 160, 400, 380], fill=(245, 165, 50, 235))
    d_a1.ellipse([220, 120, 440, 340], fill=(235, 95, 40, 225))
    d_a1.ellipse([140, 220, 320, 390], fill=(255, 215, 60, 225))
    for tx, ty in [(20, 20), (560, 20), (20, 760), (560, 760)]:
        d_a1.polygon([(tx-10, ty+15), (tx+35, ty-15), (tx+45, ty-5), (tx, ty+25)], fill=(225, 205, 130, 220))
    img_art1.save(os.path.join(TEXTURES_DIR, "art_watercolor_1.png"))

    img_art2 = Image.new("RGBA", (700, 500), (255, 255, 255, 255))
    d_a2 = ImageDraw.Draw(img_art2)
    for y in range(500):
        r = int(255 - y * 0.15)
        g = int(150 + y * 0.14)
        b = int(90 + y * 0.28)
        d_a2.line([(0, y), (700, y)], fill=(r, g, b, 255))
    for _ in range(15):
        cx = np.random.randint(50, 650)
        cy = np.random.randint(100, 350)
        rw = np.random.randint(80, 200)
        rh = np.random.randint(30, 70)
        d_a2.ellipse([cx-rw, cy-rh, cx+rw, cy+rh], fill=(255, 245, 220, 170))
    for tx, ty in [(20, 20), (660, 20), (20, 460), (660, 460)]:
        d_a2.polygon([(tx-10, ty+15), (tx+35, ty-15), (tx+45, ty-5), (tx, ty+25)], fill=(225, 205, 130, 220))
    img_art2.save(os.path.join(TEXTURES_DIR, "art_watercolor_2.png"))
    print("Saved posters and student artworks.")


def create_clock_face():
    """Create crisp analog clock dial texture."""
    size = 1024
    img = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    draw = ImageDraw.Draw(img)
    
    cx, cy = size // 2, size // 2
    r = size // 2 - 30
    
    draw.ellipse([cx-r, cy-r, cx+r, cy+r], fill=(252, 251, 248, 255), outline=(210, 208, 202, 255), width=14)
    
    for h in range(12):
        angle = math.radians(h * 30 - 90)
        x1 = cx + (r - 40) * math.cos(angle)
        y1 = cy + (r - 40) * math.sin(angle)
        x2 = cx + (r - 90) * math.cos(angle)
        y2 = cy + (r - 90) * math.sin(angle)
        draw.line([(x1, y1), (x2, y2)], fill=(30, 30, 30, 255), width=16)
        
        num_r = r - 150
        nx = cx + num_r * math.cos(angle)
        ny = cy + num_r * math.sin(angle)
        num = 12 if h == 0 else h
        if num == 12:
            draw.line([(nx-25, ny-30), (nx-25, ny+30)], fill=(30, 30, 30, 255), width=12)
            draw.line([(nx+5, ny-30), (nx+35, ny-30), (nx+35, ny), (nx+5, ny), (nx+5, ny+30), (nx+35, ny+30)], fill=(30, 30, 30, 255), width=12)
        elif num == 3:
            draw.line([(nx-15, ny-30), (nx+20, ny-30), (nx+20, ny+30), (nx-15, ny+30)], fill=(30, 30, 30, 255), width=12)
            draw.line([(nx-5, ny), (nx+20, ny)], fill=(30, 30, 30, 255), width=12)
        elif num == 6:
            draw.rectangle([nx-15, ny-30, nx+20, ny+30], outline=(30, 30, 30, 255), width=12)
            draw.line([(nx-15, ny), (nx+20, ny)], fill=(30, 30, 30, 255), width=12)
        elif num == 9:
            draw.rectangle([nx-15, ny-30, nx+20, ny+30], outline=(30, 30, 30, 255), width=12)
            draw.line([(nx-15, ny), (nx+20, ny)], fill=(30, 30, 30, 255), width=12)

    for m in range(60):
        if m % 5 != 0:
            angle = math.radians(m * 6 - 90)
            x1 = cx + (r - 40) * math.cos(angle)
            y1 = cy + (r - 40) * math.sin(angle)
            x2 = cx + (r - 65) * math.cos(angle)
            y2 = cy + (r - 65) * math.sin(angle)
            draw.line([(x1, y1), (x2, y2)], fill=(80, 80, 80, 255), width=6)

    # 4:10 PM:
    h_angle = math.radians(125 - 90)
    hx = cx + (r * 0.52) * math.cos(h_angle)
    hy = cy + (r * 0.52) * math.sin(h_angle)
    draw.line([(cx, cy), (hx, hy)], fill=(20, 20, 20, 255), width=26)

    m_angle = math.radians(60 - 90)
    mx = cx + (r * 0.78) * math.cos(m_angle)
    my = cy + (r * 0.78) * math.sin(m_angle)
    draw.line([(cx, cy), (mx, my)], fill=(20, 20, 20, 255), width=18)

    s_angle = math.radians(144 - 90)
    sx = cx + (r * 0.84) * math.cos(s_angle)
    sy = cy + (r * 0.84) * math.sin(s_angle)
    draw.line([(cx - 40 * math.cos(s_angle), cy - 40 * math.sin(s_angle)), (sx, sy)], fill=(225, 35, 35, 255), width=6)

    draw.ellipse([cx-24, cy-24, cx+24, cy+24], fill=(20, 20, 20, 255))
    draw.ellipse([cx-10, cy-10, cx+10, cy+10], fill=(225, 35, 35, 255))

    out_path = os.path.join(TEXTURES_DIR, "clock_face.png")
    img.save(out_path)
    print(f"Saved {out_path}")
    return out_path


def create_stationery_textures():
    """Create textures for open sketchbooks, notebook covers, cutting mat, etc."""
    # 1. Open Sketchbook
    img_sb = Image.new("RGBA", (2048, 1400), (252, 249, 242, 255))
    d_sb = ImageDraw.Draw(img_sb)
    for i in range(40):
        alpha = int(70 * (1 - i / 40.0))
        d_sb.line([(1024 - i, 0), (1024 - i, 1400)], fill=(80, 60, 40, alpha))
        d_sb.line([(1024 + i, 0), (1024 + i, 1400)], fill=(80, 60, 40, alpha))
        
    for r in range(16):
        y = 180 + r * 65
        d_sb.line([(140, y), (940, y)], fill=(190, 215, 235, 180), width=2)
        d_sb.line([(160, y-12), (160 + np.random.randint(250, 680), y-12)], fill=(30, 45, 90, 230), width=4)
        if r in [2, 6, 11]:
            d_sb.line([(155, y-12), (520, y-12)], fill=(255, 170, 190, 110), width=24)

    d_sb.line([(140, 120), (500, 120)], fill=(20, 30, 70, 255), width=8)

    # Right Page: Manga Character Sketch
    rx, ry = 1520, 520
    d_sb.arc([rx-140, ry-140, rx+140, ry+140], start=20, end=340, fill=(70, 60, 55, 240), width=6)
    hair_lines = [
        [(rx-120, ry-70), (rx-80, ry+20), (rx-40, ry-60)],
        [(rx-50, ry-80), (rx, ry+40), (rx+40, ry-70)],
        [(rx+30, ry-70), (rx+80, ry+20), (rx+120, ry-60)],
        [(rx-140, ry-30), (rx-160, ry+150), (rx-100, ry+240)],
        [(rx+140, ry-30), (rx+160, ry+150), (rx+100, ry+240)]
    ]
    for pts in hair_lines:
        d_sb.line(pts, fill=(60, 50, 45, 240), width=6, joint="curve")
    d_sb.ellipse([rx-80, ry, rx-30, ry+50], outline=(60, 50, 45, 240), width=6)
    d_sb.ellipse([rx+30, ry, rx+80, ry+50], outline=(60, 50, 45, 240), width=6)
    d_sb.ellipse([rx-65, ry+10, rx-45, ry+35], fill=(70, 60, 55, 255))
    d_sb.ellipse([rx+45, ry+10, rx+65, ry+35], fill=(70, 60, 55, 255))
    d_sb.arc([rx-25, ry+65, rx+25, ry+105], start=0, end=180, fill=(60, 50, 45, 240), width=6)
    d_sb.arc([rx+120, ry-220, rx+380, ry-60], start=0, end=360, fill=(80, 70, 65, 220), width=4)
    d_sb.line([(rx+120, ry-140), (rx+380, ry-140)], fill=(80, 70, 65, 200), width=6)
    
    d_sb.rectangle([1140, 880, 1460, 1220], outline=(100, 120, 140, 220), width=4)
    d_sb.rectangle([1540, 880, 1860, 1220], outline=(100, 120, 140, 220), width=4)
    for i in range(4):
        d_sb.line([(1160, 920+i*70), (1440, 920+i*70)], fill=(120, 140, 160, 180), width=3)
        d_sb.line([(1560, 920+i*70), (1840, 920+i*70)], fill=(120, 140, 160, 180), width=3)

    img_sb.save(os.path.join(TEXTURES_DIR, "hero_notebook.png"))

    # 2. Craft Cutting Mat
    img_cm = Image.new("RGBA", (1024, 1024), (32, 90, 62, 255))
    d_cm = ImageDraw.Draw(img_cm)
    for x in range(0, 1024, 32):
        w = 3 if x % 160 == 0 else 1
        alpha = 240 if x % 160 == 0 else 140
        d_cm.line([(x, 0), (x, 1024)], fill=(230, 245, 235, alpha), width=w)
    for y in range(0, 1024, 32):
        w = 3 if y % 160 == 0 else 1
        alpha = 240 if y % 160 == 0 else 140
        d_cm.line([(0, y), (1024, y)], fill=(230, 245, 235, alpha), width=w)
    d_cm.line([(0, 0), (1024, 1024)], fill=(255, 255, 255, 180), width=2)
    d_cm.line([(0, 1024), (1024, 0)], fill=(255, 255, 255, 180), width=2)
    img_cm.save(os.path.join(TEXTURES_DIR, "cutting_mat.png"))

    # 3. Japanese Notebook Covers
    colors = {
        "blue": ((45, 95, 165), "国語"),
        "green": ((45, 135, 80), "数学"),
        "orange": ((215, 110, 35), "世界史"),
        "pink": ((215, 75, 110), "英語"),
    }
    for name, (col, title) in colors.items():
        img_nb = Image.new("RGBA", (800, 1100), (col[0], col[1], col[2], 255))
        d_nb = ImageDraw.Draw(img_nb)
        d_nb.rectangle([0, 0, 70, 1100], fill=(30, 30, 35, 255))
        d_nb.rectangle([140, 280, 680, 520], fill=(250, 250, 250, 255), outline=(20, 20, 20, 255), width=4)
        d_nb.line([(180, 380), (640, 380)], fill=(40, 40, 40, 255), width=8)
        d_nb.line([(180, 450), (640, 450)], fill=(120, 120, 120, 255), width=4)
        for y in range(600, 1000, 40):
            d_nb.line([(140, y), (680, y)], fill=(255, 255, 255, 60), width=2)
        img_nb.save(os.path.join(TEXTURES_DIR, f"notebook_{name}.png"))

    # 4. Exterior Sky Backdrop
    img_sky = Image.new("RGBA", (2048, 1024), (255, 255, 255, 255))
    d_sky = ImageDraw.Draw(img_sky)
    for y in range(1024):
        t = y / 1023.0
        r = int(95 * (1 - t) + 255 * t)
        g = int(160 * (1 - t) + 225 * t)
        b = int(235 * (1 - t) + 155 * t)
        d_sky.line([(0, y), (2048, y)], fill=(r, g, b, 255))
    
    np.random.seed(99)
    for _ in range(40):
        cx = np.random.randint(100, 1950)
        cy = np.random.randint(150, 600)
        rw = np.random.randint(120, 350)
        rh = np.random.randint(60, 150)
        d_sky.ellipse([cx-rw, cy-rh, cx+rw, cy+rh], fill=(255, 255, 255, 230))
        d_sky.ellipse([cx-int(rw*0.8), cy-int(rh*0.7), cx+int(rw*0.8), cy+int(rh*0.5)], fill=(255, 250, 240, 245))
        
    img_sky = img_sky.filter(ImageFilter.GaussianBlur(radius=6))
    img_sky.save(os.path.join(TEXTURES_DIR, "exterior_sky_backdrop.png"))
    print("Saved all textures.")


if __name__ == "__main__":
    create_chalkboard_texture()
    create_parquet_texture()
    create_wall_posters()
    create_clock_face()
    create_stationery_textures()
    print("All textures successfully generated!")
