import os
import math
import random
from PIL import Image, ImageDraw, ImageFont, ImageFilter

TEXTURES_DIR = "textures"
os.makedirs(TEXTURES_DIR, exist_ok=True)

def get_font(name, size):
    try:
        return ImageFont.truetype(name, size)
    except Exception:
        try:
            return ImageFont.truetype("msgothic.ttc", size)
        except Exception:
            try:
                return ImageFont.truetype("arial.ttf", size)
            except Exception:
                return ImageFont.load_default()

def create_blackboard_texture():
    width, height = 2048, 1024
    img = Image.new("RGBA", (width, height), (28, 52, 38, 255))
    draw = ImageDraw.Draw(img)

    # Chalk dust haze / eraser arcs
    for _ in range(12):
        cx = random.randint(200, width - 200)
        cy = random.randint(200, height - 200)
        r = random.randint(150, 400)
        start_a = random.randint(0, 180)
        end_a = start_a + random.randint(60, 150)
        draw.arc([cx - r, cy - r, cx + r, cy + r], start=start_a, end=end_a, fill=(230, 240, 230, 18), width=random.randint(20, 60))

    # Blackboard framing lines / subtle boundary
    draw.rectangle([10, 10, width - 10, height - 10], outline=(40, 70, 50, 120), width=2)

    # Left Section: Duty Schedule Table (当番 / 掃除)
    f_table_title = get_font("msgothic.ttc", 28)
    f_table_text = get_font("msgothic.ttc", 20)
    
    table_x, table_y = 60, 120
    draw.rectangle([table_x, table_y, table_x + 320, table_y + 360], outline=(230, 230, 230, 180), width=3)
    draw.line([table_x, table_y + 50, table_x + 320, table_y + 50], fill=(230, 230, 230, 180), width=2)
    draw.text((table_x + 80, table_y + 12), "【 今週の当番 】", fill=(255, 255, 255, 220), font=f_table_title)
    
    duties = [
        ("日　直", "佐藤・鈴木"),
        ("黒板消し", "高橋・田中"),
        ("ゴミ出し", "渡辺・伊藤"),
        ("花　壇", "山本・中村"),
        ("施　錠", "小林・加藤")
    ]
    for i, (role, names) in enumerate(duties):
        row_y = table_y + 60 + i * 58
        draw.line([table_x, row_y + 48, table_x + 320, row_y + 48], fill=(210, 220, 210, 120), width=1)
        draw.line([table_x + 110, table_y + 50, table_x + 110, table_y + 360], fill=(210, 220, 210, 120), width=1)
        draw.text((table_x + 15, row_y + 12), role, fill=(240, 240, 200, 200), font=f_table_text)
        draw.text((table_x + 130, row_y + 12), names, fill=(240, 240, 240, 200), font=f_table_text)

    # Announcements notes on left bottom
    f_note = get_font("msgothic.ttc", 22)
    draw.rectangle([table_x, table_y + 400, table_x + 320, table_y + 780], outline=(220, 220, 200, 140), width=2)
    draw.text((table_x + 20, table_y + 420), "【 連絡事項 】", fill=(255, 230, 150, 220), font=f_table_title)
    draw.text((table_x + 20, table_y + 470), "・文化祭準備は17:30まで", fill=(240, 240, 240, 200), font=f_note)
    draw.text((table_x + 20, table_y + 515), "・ゴミの分別を徹底すること", fill=(240, 240, 240, 200), font=f_note)
    draw.text((table_x + 20, table_y + 560), "・机の移動は静かに！", fill=(255, 200, 200, 220), font=f_note)
    draw.text((table_x + 20, table_y + 605), "・買い出し担当は職員室へ", fill=(240, 240, 240, 200), font=f_note)
    draw.text((table_x + 20, table_y + 650), "・明日は午前中リハーサル", fill=(200, 240, 255, 220), font=f_note)
    draw.text((table_x + 20, table_y + 700), "　3年A組 担任", fill=(220, 220, 220, 180), font=f_note)

    # Center Section: Hero Title "放課後" and "文化祭準備"
    f_hero_large = get_font("msgothic.ttc", 130)
    f_hero_sub = get_font("msgothic.ttc", 64)
    f_deco = get_font("msgothic.ttc", 36)

    # Large speech bubble / cloud outline
    cx, cy = 1050, 280
    draw.ellipse([cx - 400, cy - 140, cx + 400, cy + 140], outline=(255, 245, 220, 220), width=5)
    # Cloud bumps
    draw.arc([cx - 420, cy - 80, cx - 340, cy + 80], start=90, end=270, fill=(255, 245, 220, 220), width=5)
    draw.arc([cx + 340, cy - 80, cx + 420, cy + 80], start=270, end=90, fill=(255, 245, 220, 220), width=5)
    
    # Shadow text / Chalk effect
    draw.text((cx - 215, cy - 75), "放課後", fill=(255, 230, 160, 240), font=f_hero_large)
    draw.text((cx - 220, cy - 80), "放課後", fill=(255, 255, 255, 255), font=f_hero_large)

    # Subtitle: 文化祭準備中！
    draw.text((cx - 240, cy + 170), "～ 文化祭準備中！ ～", fill=(255, 220, 140, 230), font=f_hero_sub)

    # Mascot Drawing: Chibi Maid Character Doodle
    mx, my = 950, 680
    # Head & hair
    draw.ellipse([mx - 70, my - 120, mx + 70, my + 10], outline=(255, 255, 255, 220), width=4)
    # Cat ears / maid headband
    draw.polygon([(mx - 60, my - 100), (mx - 80, my - 150), (mx - 30, my - 120)], outline=(255, 200, 220, 220), width=3)
    draw.polygon([(mx + 60, my - 100), (mx + 80, my - 150), (mx + 30, my - 120)], outline=(255, 200, 220, 220), width=3)
    # Maid frill
    draw.arc([mx - 55, my - 135, mx + 55, my - 95], start=0, end=180, fill=(255, 255, 255, 220), width=3)
    # Eyes & smile
    draw.arc([mx - 40, my - 70, mx - 20, my - 50], start=180, end=360, fill=(255, 255, 255, 220), width=3)
    draw.arc([mx + 20, my - 70, mx + 40, my - 50], start=180, end=360, fill=(255, 255, 255, 220), width=3)
    draw.arc([mx - 15, my - 45, mx + 15, my - 25], start=0, end=180, fill=(255, 180, 180, 220), width=3)
    # Blush
    draw.ellipse([mx - 55, my - 45, mx - 35, my - 30], fill=(255, 160, 180, 140))
    draw.ellipse([mx + 35, my - 45, mx + 55, my - 30], fill=(255, 160, 180, 140))
    # Body & Apron
    draw.polygon([(mx - 40, my + 10), (mx + 40, my + 10), (mx + 70, my + 130), (mx - 70, my + 130)], outline=(255, 255, 255, 220), width=4)
    draw.line([mx - 25, my + 15, mx - 25, my + 130], fill=(255, 220, 220, 180), width=2)
    draw.line([mx + 25, my + 15, mx + 25, my + 130], fill=(255, 220, 220, 180), width=2)
    draw.text((mx - 50, my + 145), "『喫茶メイド』", fill=(255, 240, 180, 220), font=f_deco)

    # Food & Tea Doodles around mascot
    # Teacup
    tx, ty = 720, 720
    draw.arc([tx - 40, ty - 20, tx + 40, ty + 30], start=0, end=180, fill=(200, 240, 255, 220), width=3)
    draw.line([tx - 40, ty, tx + 40, ty], fill=(200, 240, 255, 220), width=3)
    draw.arc([tx + 30, ty - 10, tx + 55, ty + 15], start=270, end=90, fill=(200, 240, 255, 220), width=3)
    # Steam
    draw.arc([tx - 15, ty - 50, tx, ty - 25], start=90, end=270, fill=(255, 255, 255, 160), width=2)
    draw.arc([tx + 5, ty - 50, tx + 20, ty - 25], start=270, end=90, fill=(255, 255, 255, 160), width=2)
    draw.text((tx - 30, ty + 40), "紅茶 ¥200", fill=(200, 240, 255, 200), font=f_table_text)

    # Cake slice
    kx, ky = 1200, 720
    draw.polygon([(kx - 40, ky + 25), (kx + 40, ky + 25), (kx + 20, ky - 30), (kx - 40, ky - 10)], outline=(255, 210, 220, 220), width=3)
    draw.ellipse([kx + 10, ky - 45, kx + 30, ky - 25], fill=(255, 120, 140, 220)) # Cherry
    draw.text((kx - 35, ky + 40), "ケーキ ¥350", fill=(255, 210, 220, 200), font=f_table_text)

    # Stars & sparkles
    for sx, sy in [(650, 200), (1450, 180), (750, 480), (1350, 480), (900, 150), (1200, 150)]:
        draw.line([sx - 15, sy, sx + 15, sy], fill=(255, 255, 200, 220), width=2)
        draw.line([sx, sy - 15, sx, sy + 15], fill=(255, 255, 200, 220), width=2)
        draw.line([sx - 8, sy - 8, sx + 8, sy + 8], fill=(255, 255, 200, 180), width=1)
        draw.line([sx - 8, sy + 8, sx + 8, sy - 8], fill=(255, 255, 200, 180), width=1)

    # Right Section: Countdown Box "文化祭まで あと 7 日"
    rx, ry = 1560, 120
    draw.rectangle([rx, ry, rx + 420, ry + 420], outline=(255, 230, 100, 220), width=4)
    # Double outline
    draw.rectangle([rx + 8, ry + 8, rx + 412, ry + 412], outline=(255, 200, 150, 160), width=2)
    
    f_count_title = get_font("msgothic.ttc", 36)
    f_count_num = get_font("msgothic.ttc", 160)
    f_count_days = get_font("msgothic.ttc", 50)
    
    draw.text((rx + 50, ry + 25), "★ 文化祭まで ★", fill=(255, 240, 160, 240), font=f_count_title)
    draw.text((rx + 40, ry + 160), "あと", fill=(255, 255, 255, 240), font=f_count_days)
    draw.text((rx + 155, ry + 90), "7", fill=(255, 100, 100, 255), font=f_count_num)
    draw.text((rx + 290, ry + 160), "日！", fill=(255, 255, 255, 240), font=f_count_days)
    draw.text((rx + 45, ry + 320), "目指せ！最優秀賞！！", fill=(255, 220, 140, 230), font=f_count_title)

    # Right Bottom: Cheerful message / music notes
    f_msg = get_font("msgothic.ttc", 28)
    draw.text((rx + 20, ry + 470), "♪ BGM選曲リスト作成中", fill=(200, 230, 255, 220), font=f_msg)
    draw.text((rx + 20, ry + 520), "♪ 衣装合わせ 16:30～", fill=(255, 220, 230, 220), font=f_msg)
    draw.text((rx + 20, ry + 570), "♪ 看板制作・小道具完成間近！", fill=(255, 255, 180, 220), font=f_msg)
    draw.text((rx + 20, ry + 640), "みんなで最高の思い出を", fill=(255, 255, 255, 240), font=f_msg)
    draw.text((rx + 60, ry + 690), "作ろう！！ (≧▽≦)ノ", fill=(255, 255, 255, 240), font=f_msg)

    # Chalk dust texture blur overlay
    dust = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d_draw = ImageDraw.Draw(dust)
    for _ in range(3000):
        dx = random.randint(0, width - 1)
        dy = random.randint(0, height - 1)
        d_draw.point((dx, dy), fill=(255, 255, 255, random.randint(10, 40)))
    img = Image.alpha_composite(img, dust)

    img.save(os.path.join(TEXTURES_DIR, "blackboard_art.png"))
    print("Saved blackboard_art.png")

def create_clock_texture():
    size = 1024
    img = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    draw = ImageDraw.Draw(img)
    
    cx, cy, r = size // 2, size // 2, size // 2 - 40
    # Outer frame
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(245, 245, 245, 255), outline=(50, 50, 50, 255), width=24)
    draw.ellipse([cx - r + 16, cy - r + 16, cx + r - 16, cy + r - 16], fill=(250, 250, 248, 255), outline=(180, 180, 180, 255), width=6)
    
    # Minute & Hour ticks
    for i in range(60):
        angle = math.radians(i * 6 - 90)
        if i % 5 == 0:
            l_in = r - 70
            l_out = r - 35
            w = 8
            color = (30, 30, 30, 255)
        else:
            l_in = r - 50
            l_out = r - 35
            w = 3
            color = (120, 120, 120, 255)
        x1 = cx + l_in * math.cos(angle)
        y1 = cy + l_in * math.sin(angle)
        x2 = cx + l_out * math.cos(angle)
        y2 = cy + l_out * math.sin(angle)
        draw.line([x1, y1, x2, y2], fill=color, width=w)
        
    # Numerals 1 to 12
    f_num = get_font("arial.ttf", 72)
    for num in range(1, 13):
        angle = math.radians(num * 30 - 90)
        dist = r - 120
        nx = cx + dist * math.cos(angle)
        ny = cy + dist * math.sin(angle)
        txt = str(num)
        bbox = draw.textbbox((0, 0), txt, font=f_num)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        draw.text((nx - tw / 2, ny - th / 2 - 5), txt, fill=(25, 25, 25, 255), font=f_num)
        
    # Brand logo text
    f_brand = get_font("arial.ttf", 28)
    draw.text((cx - 40, cy - 90), "SEIKO", fill=(80, 80, 80, 255), font=f_brand)
    
    # Time: 16:42 (Hour: 4.70 -> ~141 deg, Minute: 42 -> 252 deg)
    # Hour hand
    hour_ang = math.radians((4 + 42/60) * 30 - 90)
    hx = cx + (r - 210) * math.cos(hour_ang)
    hy = cy + (r - 210) * math.sin(hour_ang)
    draw.line([cx, cy, hx, hy], fill=(20, 20, 20, 255), width=18)
    
    # Minute hand
    min_ang = math.radians(42 * 6 - 90)
    mx = cx + (r - 100) * math.cos(min_ang)
    my = cy + (r - 100) * math.sin(min_ang)
    draw.line([cx, cy, mx, my], fill=(20, 20, 20, 255), width=12)
    
    # Second hand (red)
    sec_ang = math.radians(18 * 6 - 90)
    sx = cx + (r - 80) * math.cos(sec_ang)
    sy = cy + (r - 80) * math.sin(sec_ang)
    draw.line([cx - 30 * math.cos(sec_ang), cy - 30 * math.sin(sec_ang), sx, sy], fill=(210, 40, 40, 255), width=4)
    
    # Center pin
    draw.ellipse([cx - 16, cy - 16, cx + 16, cy + 16], fill=(30, 30, 30, 255))
    draw.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=(180, 180, 180, 255))

    img.save(os.path.join(TEXTURES_DIR, "clock_face.png"))
    print("Saved clock_face.png")

def create_calligraphy_texture():
    width, height = 1024, 512
    img = Image.new("RGBA", (width, height), (242, 238, 228, 255))
    draw = ImageDraw.Draw(img)
    
    # Subtle washi fiber flecks
    for _ in range(500):
        fx = random.randint(0, width - 1)
        fy = random.randint(0, height - 1)
        draw.line([fx, fy, fx + random.randint(2, 6), fy + random.randint(-2, 2)], fill=(210, 200, 190, 120), width=1)
        
    # Dark brown wooden frame border
    draw.rectangle([12, 12, width - 12, height - 12], outline=(65, 45, 30, 255), width=16)
    draw.rectangle([24, 24, width - 24, height - 24], outline=(200, 185, 160, 255), width=4)
    
    f_cal = get_font("msgothic.ttc", 130)
    # Sumi ink calligraphy: 日進月歩
    draw.text((120, 170), "日進月歩", fill=(20, 20, 25, 245), font=f_cal)
    
    # Red square artist seal (Hanko)
    hx, hy = 840, 260
    draw.rectangle([hx, hy, hx + 70, hy + 70], fill=(200, 45, 40, 240))
    f_seal = get_font("msgothic.ttc", 26)
    draw.text((hx + 10, hy + 8), "生徒", fill=(245, 235, 230, 255), font=f_seal)
    draw.text((hx + 10, hy + 36), "之印", fill=(245, 235, 230, 255), font=f_seal)
    
    img.save(os.path.join(TEXTURES_DIR, "calligraphy_banner.png"))
    print("Saved calligraphy_banner.png")

def create_cardboard_banner_texture():
    width, height = 1024, 512
    # Kraft cardboard base
    img = Image.new("RGBA", (width, height), (195, 155, 105, 255))
    draw = ImageDraw.Draw(img)
    
    # Corrugated grain lines
    for y in range(0, height, 6):
        draw.line([0, y, width, y], fill=(175, 138, 92, 90), width=2)
        
    # Cardboard tape strips on corners
    draw.polygon([(0, 0), (120, 0), (0, 120)], fill=(215, 185, 135, 210))
    draw.polygon([(width, 0), (width - 120, 0), (width, 120)], fill=(215, 185, 135, 210))
    
    # Hand-painted poster paint: 3-B 喫茶店
    f_main = get_font("msgothic.ttc", 100)
    f_sub = get_font("msgothic.ttc", 56)
    
    # Drop shadow / outline
    draw.text((88, 78), "3-B 喫茶店", fill=(180, 30, 30, 255), font=f_main)
    draw.text((80, 70), "3-B 喫茶店", fill=(255, 220, 40, 255), font=f_main)
    
    draw.text((125, 225), "『めいど・いん・ヘブン』", fill=(180, 30, 30, 255), font=f_sub)
    draw.text((120, 220), "『めいど・いん・ヘブン』", fill=(255, 245, 240, 255), font=f_sub)
    
    # Paint splatters & decorations
    draw.ellipse([820, 90, 880, 150], fill=(255, 80, 80, 230))
    draw.ellipse([835, 105, 865, 135], fill=(255, 230, 50, 240))
    draw.text((70, 340), "～ 美味しい紅茶と手作りスイーツ ～", fill=(240, 235, 220, 240), font=get_font("msgothic.ttc", 36))
    
    # Yellow and red paint drips
    for dx, dy, r in [(150, 300, 12), (320, 320, 8), (680, 290, 14), (880, 330, 10)]:
        draw.ellipse([dx - r, dy - r, dx + r, dy + r], fill=(255, 210, 30, 230))
        draw.line([dx, dy, dx, dy + r * 3], fill=(255, 210, 30, 230), width=4)

    img.save(os.path.join(TEXTURES_DIR, "cardboard_banner.png"))
    print("Saved cardboard_banner.png")

def create_cutting_mat_texture():
    width, height = 1024, 1024
    img = Image.new("RGBA", (width, height), (24, 92, 122, 255))
    draw = ImageDraw.Draw(img)
    
    # Grid lines (1cm = 20px, 5cm = 100px)
    for x in range(40, width - 40, 20):
        is_major = (x - 40) % 100 == 0
        w = 2 if is_major else 1
        alpha = 200 if is_major else 90
        draw.line([x, 40, x, height - 40], fill=(255, 255, 255, alpha), width=w)
        
    for y in range(40, height - 40, 20):
        is_major = (y - 40) % 100 == 0
        w = 2 if is_major else 1
        alpha = 200 if is_major else 90
        draw.line([40, y, width - 40, y], fill=(255, 255, 255, alpha), width=w)
        
    # Angle guide lines (45 deg, 60 deg, 30 deg)
    draw.line([40, 40, width - 40, height - 40], fill=(255, 255, 255, 120), width=1)
    draw.line([40, height - 40, width - 40, 40], fill=(255, 255, 255, 120), width=1)
    
    # Brand logo & markings
    f_olfa = get_font("arial.ttf", 32)
    f_small = get_font("arial.ttf", 16)
    draw.text((60, 55), "OLFA", fill=(255, 220, 50, 255), font=f_olfa)
    draw.text((170, 68), "CUTTING MAT A3", fill=(255, 255, 255, 200), font=f_small)
    
    # Knife scratches
    for _ in range(40):
        sx = random.randint(100, width - 100)
        sy = random.randint(100, height - 100)
        ex = sx + random.randint(-120, 120)
        ey = sy + random.randint(-120, 120)
        draw.line([sx, sy, ex, ey], fill=(255, 255, 255, random.randint(25, 70)), width=1)

    img.save(os.path.join(TEXTURES_DIR, "cutting_mat.png"))
    print("Saved cutting_mat.png")

def create_sketchbook_texture():
    width, height = 1024, 1024
    img = Image.new("RGBA", (width, height), (252, 250, 245, 255))
    draw = ImageDraw.Draw(img)
    
    # Center spiral binding line
    cx = width // 2
    draw.line([cx, 0, cx, height], fill=(180, 180, 180, 255), width=6)
    for y in range(40, height - 40, 40):
        draw.ellipse([cx - 15, y - 8, cx + 15, y + 8], fill=(100, 100, 100, 255), outline=(50, 50, 50, 255), width=2)
        
    # Left page: Chibi character art notes
    f_title = get_font("msgothic.ttc", 28)
    f_text = get_font("msgothic.ttc", 20)
    
    draw.text((60, 60), "【 看板マスコット案 】", fill=(60, 60, 60, 255), font=f_title)
    
    # Colored sketch of chibi maid
    mx, my = 240, 360
    # Head & hair
    draw.ellipse([mx - 80, my - 100, mx + 80, my + 40], outline=(70, 70, 70, 255), width=3)
    draw.ellipse([mx - 75, my - 95, mx + 75, my + 35], fill=(255, 220, 180, 255)) # Skin
    # Hair (amber brown)
    draw.arc([mx - 85, my - 110, mx + 85, my + 10], start=180, end=360, fill=(180, 110, 60, 255), width=18)
    # Cat ears
    draw.polygon([(mx - 70, my - 90), (mx - 95, my - 145), (mx - 35, my - 110)], fill=(180, 110, 60, 255), outline=(70, 70, 70, 255))
    draw.polygon([(mx + 70, my - 90), (mx + 95, my - 145), (mx + 35, my - 110)], fill=(180, 110, 60, 255), outline=(70, 70, 70, 255))
    # Eyes
    draw.ellipse([mx - 45, my - 40, mx - 20, my - 10], fill=(60, 140, 200, 255))
    draw.ellipse([mx + 20, my - 40, mx + 45, my - 10], fill=(60, 140, 200, 255))
    draw.ellipse([mx - 38, my - 35, mx - 28, my - 25], fill=(255, 255, 255, 255))
    draw.ellipse([mx + 28, my - 35, mx + 38, my - 25], fill=(255, 255, 255, 255))
    # Smile
    draw.arc([mx - 15, my - 10, mx + 15, my + 10], start=0, end=180, fill=(210, 60, 60, 255), width=3)
    
    # Dress & Apron
    draw.polygon([(mx - 50, my + 40), (mx + 50, my + 40), (mx + 80, my + 180), (mx - 80, my + 180)], fill=(60, 60, 90, 255))
    draw.polygon([(mx - 35, my + 45), (mx + 35, my + 45), (mx + 55, my + 175), (mx - 55, my + 175)], fill=(255, 255, 255, 255))
    
    # Notes around sketch
    draw.text((60, 600), "・リボンは赤色にする？", fill=(180, 50, 50, 255), font=f_text)
    draw.text((60, 640), "・エプロンのフリル大きめ", fill=(80, 80, 80, 255), font=f_text)
    draw.text((60, 680), "・看板の両端に配置！", fill=(50, 120, 180, 255), font=f_text)
    draw.text((60, 720), "・カチューシャ制作：佐藤担当", fill=(80, 80, 80, 255), font=f_text)

    # Right page: Menu Draft
    rx = cx + 50
    draw.text((rx + 20, 60), "【 カフェメニュー表 】", fill=(60, 60, 60, 255), font=f_title)
    
    menu_items = [
        ("◆ ドリンク", ""),
        ("　ブレンドコーヒー", "¥250"),
        ("　ロイヤルミルクティー", "¥300"),
        ("　自家製レモネード", "¥280"),
        ("　アイス抹茶ラテ", "¥320"),
        ("◆ スイーツ", ""),
        ("　手作りイチゴパフェ", "¥450"),
        ("　特製ふわふわホットケーキ", "¥400"),
        ("　濃厚ガトーショコラ", "¥380"),
        ("◆ フード", ""),
        ("　オムライス（ケチャップ文字入）", "¥550"),
        ("　ミックスサンドイッチ", "¥420")
    ]
    for i, (item, price) in enumerate(menu_items):
        iy = 130 + i * 48
        if "◆" in item:
            draw.text((rx + 20, iy), item, fill=(180, 60, 60, 255), font=f_text)
        else:
            draw.text((rx + 30, iy), item, fill=(50, 50, 50, 255), font=f_text)
            draw.text((rx + 340, iy), price, fill=(60, 120, 60, 255), font=f_text)
            draw.line([rx + 30, iy + 34, rx + 420, iy + 34], fill=(220, 220, 220, 150), width=1)

    # Color test swatches at bottom
    sw_y = 800
    for j, col in enumerate([(255, 100, 100), (255, 200, 80), (100, 180, 255), (140, 220, 140), (200, 120, 220)]):
        draw.rectangle([rx + 40 + j * 75, sw_y, rx + 95 + j * 75, sw_y + 45], fill=(*col, 255), outline=(100, 100, 100, 255), width=2)

    img.save(os.path.join(TEXTURES_DIR, "sketchbook_pages.png"))
    print("Saved sketchbook_pages.png")

def create_notebook_texture():
    width, height = 1024, 1024
    img = Image.new("RGBA", (width, height), (250, 250, 246, 255))
    draw = ImageDraw.Draw(img)
    
    # Campus header bar
    draw.rectangle([40, 40, width - 40, 100], fill=(235, 240, 245, 255))
    draw.text((60, 55), "Campus B5", fill=(100, 120, 150, 255), font=get_font("arial.ttf", 32))
    draw.text((width - 320, 58), "DATE: 10/18  NO. 24", fill=(120, 120, 120, 255), font=get_font("arial.ttf", 24))
    
    # Horizontal notebook ruled lines
    for y in range(120, height - 40, 28):
        draw.line([40, y, width - 40, y], fill=(180, 210, 235, 180), width=1)
        
    # Vertical red margin line
    draw.line([140, 100, 140, height - 40], fill=(240, 160, 160, 160), width=2)
    
    # Math notes & formulas
    f_math = get_font("arial.ttf", 22)
    f_jp = get_font("msgothic.ttc", 20)
    
    notes = [
        (135, "【 数学II：三角関数の加法定理 】"),
        (191, "sin(α + β) = sin α cos β + cos α sin β"),
        (219, "cos(α + β) = cos α cos β - sin α sin β"),
        (247, "tan(α + β) = (tan α + tan β) / (1 - tan α tan β)"),
        (303, "【 応用例題 3 】"),
        (331, "sin 75° = sin(45° + 30°)"),
        (359, "        = sin 45° cos 30° + cos 45° sin 30°"),
        (387, "        = (√2/2)(√3/2) + (√2/2)(1/2)"),
        (415, "        = (√6 + √2) / 4"),
        (471, "【 2倍角の公式 】"),
        (499, "sin 2θ = 2 sin θ cos θ"),
        (527, "cos 2θ = cos²θ - sin²θ = 2cos²θ - 1 = 1 - 2sin²θ"),
        (583, "※ 文化祭後の実力テスト範囲！要復習！")
    ]
    for y, line in notes:
        if "【" in line or "※" in line:
            draw.text((160, y), line, fill=(180, 40, 40, 255) if "※" in line else (40, 80, 160, 255), font=f_jp)
        else:
            draw.text((160, y), line, fill=(35, 35, 35, 255), font=f_math)

    # Small coordinate graph doodle on right
    gx, gy = 720, 680
    draw.line([gx - 120, gy, gx + 120, gy], fill=(80, 80, 80, 255), width=2) # X axis
    draw.line([gx, gy - 100, gx, gy + 100], fill=(80, 80, 80, 255), width=2) # Y axis
    # Sine wave curve
    pts = []
    for px in range(-100, 101, 2):
        py = -int(60 * math.sin(px * 0.05))
        pts.append((gx + px, gy + py))
    draw.line(pts, fill=(220, 50, 50, 255), width=3)
    draw.text((gx + 125, gy - 12), "x", fill=(80, 80, 80, 255), font=f_math)
    draw.text((gx - 15, gy - 125), "y = sin x", fill=(200, 40, 40, 255), font=f_math)

    img.save(os.path.join(TEXTURES_DIR, "notebook_math.png"))
    print("Saved notebook_math.png")

def create_bulletin_posters_texture():
    width, height = 2048, 1024
    # Cork board base
    img = Image.new("RGBA", (width, height), (198, 150, 105, 255))
    draw = ImageDraw.Draw(img)
    
    # Cork texture noise
    for _ in range(8000):
        cx = random.randint(0, width - 1)
        cy = random.randint(0, height - 1)
        draw.point((cx, cy), fill=(160 + random.randint(-30, 30), 120 + random.randint(-20, 20), 80 + random.randint(-20, 20), 180))

    # Poster 1: Autumn Cultural Festival Poster
    p1 = (80, 80, 620, 920)
    draw.rectangle(p1, fill=(255, 250, 240, 255), outline=(210, 200, 180, 255), width=4)
    draw.rectangle([p1[0] + 20, p1[1] + 20, p1[2] - 20, p1[1] + 240], fill=(245, 140, 60, 255))
    draw.text((p1[0] + 40, p1[1] + 50), "第48回 輝緑祭", fill=(255, 255, 255, 255), font=get_font("msgothic.ttc", 56))
    draw.text((p1[0] + 60, p1[1] + 130), "～ 新たな一歩、広がる未来 ～", fill=(255, 240, 200, 255), font=get_font("msgothic.ttc", 28))
    draw.text((p1[0] + 50, p1[1] + 280), "日時: 10月25日(土)・26日(日)", fill=(50, 50, 50, 255), font=get_font("msgothic.ttc", 28))
    draw.text((p1[0] + 50, p1[1] + 340), "場所: 県立北高等学校", fill=(50, 50, 50, 255), font=get_font("msgothic.ttc", 28))
    # Festival graphics / colorful balloons
    for bx, by, col in [(200, 540, (255, 100, 100)), (320, 480, (255, 220, 50)), (440, 530, (80, 180, 255))]:
        draw.ellipse([p1[0] + bx - 40, p1[1] + by - 55, p1[0] + bx + 40, p1[1] + by + 55], fill=(*col, 255))
        draw.line([p1[0] + bx, p1[1] + by + 55, p1[0] + bx + 5, p1[1] + by + 160], fill=(120, 120, 120, 255), width=2)
    # Push pins
    draw.ellipse([p1[0] + 25, p1[1] + 25, p1[0] + 45, p1[1] + 45], fill=(220, 40, 40, 255), outline=(100, 20, 20, 255), width=2)
    draw.ellipse([p1[2] - 45, p1[1] + 25, p1[2] - 25, p1[1] + 45], fill=(40, 120, 220, 255), outline=(20, 60, 100, 255), width=2)

    # Poster 2: Student Watercolor Art Landscape
    p2 = (700, 80, 1340, 520)
    draw.rectangle(p2, fill=(255, 255, 255, 255), outline=(200, 190, 180, 255), width=4)
    # Sky & Sunset hills
    for y_grad in range(p2[1] + 15, p2[3] - 15):
        t = (y_grad - p2[1]) / (p2[3] - p2[1])
        r = int(140 + 110 * t)
        g = int(180 + 40 * (1 - t))
        b = int(240 * (1 - t) + 120 * t)
        draw.line([p2[0] + 15, y_grad, p2[2] - 15, y_grad], fill=(r, g, b, 255), width=1)
    # Rolling green/golden hills
    draw.polygon([(p2[0] + 15, p2[3] - 15), (p2[0] + 15, p2[1] + 240), (p2[0] + 280, p2[1] + 200), (p2[2] - 15, p2[1] + 270), (p2[2] - 15, p2[3] - 15)], fill=(120, 165, 80, 255))
    draw.polygon([(p2[0] + 15, p2[3] - 15), (p2[0] + 180, p2[1] + 310), (p2[0] + 440, p2[1] + 260), (p2[2] - 15, p2[1] + 320), (p2[2] - 15, p2[3] - 15)], fill=(195, 145, 60, 255))
    draw.text((p2[0] + 40, p2[3] - 50), "『秋の放課後』 3年A組 美術部", fill=(50, 50, 50, 255), font=get_font("msgothic.ttc", 22))
    # Push pins
    draw.ellipse([p2[0] + 25, p2[1] + 25, p2[0] + 45, p2[1] + 45], fill=(240, 200, 30, 255), outline=(120, 100, 20, 255), width=2)
    draw.ellipse([p2[2] - 45, p2[1] + 25, p2[2] - 25, p2[1] + 45], fill=(40, 180, 80, 255), outline=(20, 90, 40, 255), width=2)

    # Poster 3: Club Activities Flyer / Schedule
    p3 = (700, 560, 1340, 920)
    draw.rectangle(p3, fill=(255, 252, 245, 255), outline=(200, 190, 180, 255), width=3)
    draw.text((p3[0] + 30, p3[1] + 30), "【 10月 月間行事予定 】", fill=(40, 70, 140, 255), font=get_font("msgothic.ttc", 32))
    draw.text((p3[0] + 40, p3[1] + 90), "・10/01 (水) 全校朝会・衣替え", fill=(60, 60, 60, 255), font=get_font("msgothic.ttc", 22))
    draw.text((p3[0] + 40, p3[1] + 135), "・10/10 (金) 文化祭準備期間開始", fill=(60, 60, 60, 255), font=get_font("msgothic.ttc", 22))
    draw.text((p3[0] + 40, p3[1] + 180), "・10/18 (土) PTA環境整備作業", fill=(60, 60, 60, 255), font=get_font("msgothic.ttc", 22))
    draw.text((p3[0] + 40, p3[1] + 225), "・10/25 (土) 文化祭 第1日（校内発表）", fill=(180, 50, 50, 255), font=get_font("msgothic.ttc", 22))
    draw.text((p3[0] + 40, p3[1] + 270), "・10/26 (日) 文化祭 第2日（一般公開）", fill=(180, 50, 50, 255), font=get_font("msgothic.ttc", 22))

    # Poster 4: Calligraphy "笑顔" (Smile)
    p4 = (1420, 80, 1960, 920)
    draw.rectangle(p4, fill=(248, 245, 238, 255), outline=(120, 80, 50, 255), width=8)
    draw.rectangle([p4[0] + 12, p4[1] + 12, p4[2] - 12, p4[3] - 12], outline=(210, 195, 175, 255), width=3)
    f_smile = get_font("msgothic.ttc", 220)
    draw.text((p4[0] + 60, p4[1] + 220), "笑顔", fill=(25, 25, 30, 255), font=f_smile)
    # Red Hanko seal
    draw.rectangle([p4[0] + 380, p4[1] + 620, p4[0] + 460, p4[1] + 700], fill=(210, 45, 40, 255))
    draw.text((p4[0] + 395, p4[1] + 630), "書道", fill=(255, 255, 255, 255), font=get_font("msgothic.ttc", 26))

    img.save(os.path.join(TEXTURES_DIR, "bulletin_posters.png"))
    print("Saved bulletin_posters.png")

def create_snack_and_bottle_textures():
    # Pocky Box Texture
    w, h = 512, 1024
    pocky = Image.new("RGBA", (w, h), (210, 30, 30, 255))
    p_draw = ImageDraw.Draw(pocky)
    
    # White logo band
    p_draw.text((60, 120), "Glico", fill=(255, 255, 255, 255), font=get_font("arial.ttf", 48))
    p_draw.text((60, 220), "Pocky", fill=(255, 255, 255, 255), font=get_font("arial.ttf", 96))
    p_draw.text((60, 340), "CHOCOLATE", fill=(255, 230, 100, 255), font=get_font("arial.ttf", 36))
    
    # Biscuit sticks illustration
    for bx, by in [(220, 620), (280, 580), (340, 650)]:
        # Biscuit stick bottom
        p_draw.line([bx, by + 120, bx - 60, by + 260], fill=(230, 185, 120, 255), width=18)
        # Chocolate coating top
        p_draw.line([bx + 60, by - 60, bx, by + 120], fill=(60, 30, 20, 255), width=20)
        
    p_draw.text((80, 880), "ポッキー チョコレート", fill=(255, 255, 255, 230), font=get_font("msgothic.ttc", 28))
    pocky.save(os.path.join(TEXTURES_DIR, "pocky_box.png"))
    print("Saved pocky_box.png")
    
    # Mugicha Tea Bottle Label
    tw, th = 1024, 512
    tea = Image.new("RGBA", (tw, th), (235, 145, 45, 255))
    t_draw = ImageDraw.Draw(tea)
    
    # Green borders
    t_draw.rectangle([0, 0, tw, 40], fill=(45, 125, 60, 255))
    t_draw.rectangle([0, th - 40, tw, th], fill=(45, 125, 60, 255))
    
    t_draw.text((60, 80), "香ばしい", fill=(255, 255, 255, 255), font=get_font("msgothic.ttc", 48))
    t_draw.text((60, 160), "六条 麦茶", fill=(255, 245, 180, 255), font=get_font("msgothic.ttc", 100))
    t_draw.text((60, 320), "焙煎大麦100% カフェインゼロ", fill=(255, 255, 255, 240), font=get_font("msgothic.ttc", 36))
    t_draw.text((tw - 260, th - 100), "500 mL", fill=(255, 255, 255, 255), font=get_font("arial.ttf", 48))
    
    tea.save(os.path.join(TEXTURES_DIR, "tea_label.png"))
    print("Saved tea_label.png")

def create_book_spines_texture():
    width, height = 2048, 1024
    img = Image.new("RGBA", (width, height), (240, 240, 240, 255))
    draw = ImageDraw.Draw(img)
    
    # King Jim Lever-Arch Binders (top half: y from 0 to 512)
    binder_colors = [(180, 40, 40), (40, 120, 190), (40, 160, 80), (220, 160, 30), (120, 70, 160)]
    for i in range(16):
        bx = i * 128
        # White binder spine
        draw.rectangle([bx + 4, 20, bx + 124, 490], fill=(248, 248, 246, 255), outline=(200, 200, 200, 255), width=2)
        # Colored category tab at top
        c = binder_colors[i % len(binder_colors)]
        draw.rectangle([bx + 14, 40, bx + 114, 120], fill=(*c, 255))
        # Finger hole ring
        draw.ellipse([bx + 48, 380, bx + 80, 412], fill=(210, 210, 210, 255), outline=(140, 140, 140, 255), width=3)
        # Spine title
        f_b = get_font("msgothic.ttc", 22)
        titles = ["進路指導", "学級名簿", "指導要録", "生徒指導", "文化祭資料", "PTA名簿", "学年会計", "年間計画"]
        t = titles[i % len(titles)]
        for ci, char in enumerate(t):
            draw.text((bx + 50, 150 + ci * 28), char, fill=(40, 40, 40, 255), font=f_b)
        draw.text((bx + 54, 300), f"VOL.{i+1}", fill=(80, 80, 80, 255), font=get_font("arial.ttf", 18))

    # Books & Textbooks (bottom half: y from 512 to 1024)
    book_colors = [
        ((35, 55, 85), "現代文 B", "三省堂"),
        ((120, 40, 45), "数学 II+B", "数研出版"),
        ((45, 95, 65), "物理基礎", "東京書籍"),
        ((160, 110, 35), "世界史 B", "山川出版社"),
        ((25, 25, 30), "新明解国語辞典", "三省堂"),
        ((85, 35, 95), "ジーニアス英和辞典", "大修館"),
        ((30, 80, 100), "化学基礎", "実教出版"),
        ((140, 50, 35), "日本史 B", "山川出版社"),
        ((50, 50, 50), "広辞苑 第七版", "岩波書店"),
        ((40, 110, 130), "Vision Quest English", "新興出版社"),
        ((110, 75, 45), "古語辞典", "角川学芸"),
        ((60, 85, 45), "地理 B", "帝国書院"),
        ((135, 45, 75), "倫理・政治経済", "清水書院"),
        ((45, 45, 80), "チャート式 数学", "数研出版"),
        ((90, 90, 90), "英単語 Target 1900", "旺文社"),
        ((150, 95, 35), "漢文必携", "いいずな書店")
    ]
    for i, (col, title, pub) in enumerate(book_colors):
        bx = i * 128
        draw.rectangle([bx + 6, 530, bx + 122, 1000], fill=(*col, 255), outline=(30, 30, 30, 255), width=2)
        # Gold / White spine text
        is_gold = "辞典" in title or "広辞苑" in title
        text_col = (255, 220, 100, 255) if is_gold else (245, 245, 245, 255)
        f_bt = get_font("msgothic.ttc", 22)
        for ci, char in enumerate(title):
            draw.text((bx + 52, 570 + ci * 26), char, fill=text_col, font=f_bt)
        draw.text((bx + 40, 930), pub, fill=(200, 200, 200, 200), font=get_font("msgothic.ttc", 16))

    img.save(os.path.join(TEXTURES_DIR, "book_spines.png"))
    print("Saved book_spines.png")

if __name__ == "__main__":
    create_blackboard_texture()
    create_clock_texture()
    create_calligraphy_texture()
    create_cardboard_banner_texture()
    create_cutting_mat_texture()
    create_sketchbook_texture()
    create_notebook_texture()
    create_bulletin_posters_texture()
    create_snack_and_bottle_textures()
    create_book_spines_texture()
    print("All textures successfully generated!")

def create_parquet_texture():
    size = 2048
    img = Image.new("RGBA", (size, size), (195, 135, 75, 255))
    draw = ImageDraw.Draw(img)
    
    # 4x4 blocks in 2048x2048 -> each block is 512x512
    # In each block: 5 slats -> each slat is 512 x (512/5 = ~102.4px)
    block_size = 512
    num_slats = 5
    slat_w = block_size / num_slats
    
    tones = [
        (205, 142, 80),
        (218, 158, 92),
        (190, 128, 68),
        (210, 148, 85),
        (182, 120, 62),
        (225, 165, 100),
        (198, 134, 74)
    ]
    
    for bx in range(4):
        for by in range(4):
            is_horizontal = (bx + by) % 2 == 0
            ox = bx * block_size
            oy = by * block_size
            
            for s in range(num_slats):
                col = random.choice(tones)
                if is_horizontal:
                    sy1 = oy + int(s * slat_w)
                    sy2 = oy + int((s + 1) * slat_w)
                    draw.rectangle([ox, sy1, ox + block_size, sy2], fill=(*col, 255))
                    # Fine wood grain streaks
                    for _ in range(30):
                        gy = random.randint(sy1 + 2, sy2 - 2)
                        g_alpha = random.randint(20, 50)
                        g_col = (col[0] - 25, col[1] - 25, col[2] - 20, g_alpha)
                        draw.line([ox, gy, ox + block_size, gy], fill=g_col, width=random.randint(1, 2))
                    # Slat groove
                    draw.line([ox, sy2 - 1, ox + block_size, sy2 - 1], fill=(110, 70, 35, 255), width=2)
                else:
                    sx1 = ox + int(s * slat_w)
                    sx2 = ox + int((s + 1) * slat_w)
                    draw.rectangle([sx1, oy, sx2, oy + block_size], fill=(*col, 255))
                    # Fine wood grain streaks
                    for _ in range(30):
                        gx = random.randint(sx1 + 2, sx2 - 2)
                        g_alpha = random.randint(20, 50)
                        g_col = (col[0] - 25, col[1] - 25, col[2] - 20, g_alpha)
                        draw.line([gx, oy, gx, oy + block_size], fill=g_col, width=random.randint(1, 2))
                    # Slat groove
                    draw.line([sx2 - 1, oy, sx2 - 1, oy + block_size], fill=(110, 70, 35, 255), width=2)
                    
            # Block border groove
            draw.rectangle([ox, oy, ox + block_size, oy + block_size], outline=(95, 60, 30, 255), width=3)
            
    img.save(os.path.join(TEXTURES_DIR, "parquet_floor.png"))
    print("Saved parquet_floor.png")

def create_ceiling_tile_texture():
    size = 1024
    img = Image.new("RGBA", (size, size), (238, 235, 230, 255))
    draw = ImageDraw.Draw(img)
    
    # Acoustic pinhole texture
    for _ in range(6000):
        px = random.randint(8, size - 8)
        py = random.randint(8, size - 8)
        r = random.choice([1, 1, 2])
        alpha = random.randint(50, 160)
        draw.ellipse([px - r, py - r, px + r, py + r], fill=(160, 155, 145, alpha))
        
    # Faint acoustic worm-like fissures
    for _ in range(120):
        fx = random.randint(20, size - 20)
        fy = random.randint(20, size - 20)
        length = random.randint(10, 35)
        angle = random.uniform(0, 6.28)
        pts = [(fx, fy)]
        for seg in range(4):
            nx = fx + (seg + 1) * (length / 4) * math.cos(angle) + random.randint(-3, 3)
            ny = fy + (seg + 1) * (length / 4) * math.sin(angle) + random.randint(-3, 3)
            pts.append((nx, ny))
        draw.line(pts, fill=(150, 145, 135, 180), width=random.randint(1, 2))
        
    # Metal T-bar grid frame border
    draw.rectangle([0, 0, size - 1, size - 1], outline=(200, 200, 200, 255), width=8)
    draw.rectangle([3, 3, size - 4, size - 4], outline=(140, 140, 140, 255), width=2)
    
    img.save(os.path.join(TEXTURES_DIR, "ceiling_tile.png"))
    print("Saved ceiling_tile.png")

if __name__ == "__main__":
    create_parquet_texture()
    create_ceiling_tile_texture()
