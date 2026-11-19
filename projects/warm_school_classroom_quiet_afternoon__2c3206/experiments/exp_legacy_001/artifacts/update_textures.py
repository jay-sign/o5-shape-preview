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

def create_wood_texture():
    # Pristine Anime-Grade Japanese Beech / Birch Wood (Luminous Honey Amber)
    width, height = 2048, 2048
    img = Image.new("RGBA", (width, height), (242, 192, 128, 255))
    draw = ImageDraw.Draw(img)

    # Soft subtle tonal wood plank variations
    for y in range(height):
        v = math.sin(y / 280.0) * 8.0 + math.cos(y / 70.0) * 4.0
        r = int(min(255, max(0, 242 + v * 1.0)))
        g = int(min(255, max(0, 192 + v * 0.8)))
        b = int(min(255, max(0, 128 + v * 0.6)))
        draw.line([(0, y), (width, y)], fill=(r, g, b, 255))

    # Gentle, soft, natural wood grain waves
    for i in range(120):
        base_y = int(i * (height / 120.0) + random.uniform(-3, 3))
        grain_alpha = random.randint(12, 30) # Very soft and subtle
        g_col = (205, 148, 85, grain_alpha)
        thick = random.choice([1, 2, 2])
        
        freq = random.uniform(0.002, 0.004)
        amp = random.uniform(6, 18)
        phase = random.uniform(0, 6.28)
        
        pts = []
        for x in range(0, width + 16, 16):
            y_off = math.sin(x * freq + phase) * amp
            pts.append((x, base_y + y_off))
        draw.line(pts, fill=g_col, width=thick)

    # Soft satin medullary rays
    for _ in range(180):
        rx = random.randint(0, width - 100)
        ry = random.randint(0, height - 1)
        rlen = random.randint(30, 100)
        rcol = (255, 235, 185, random.randint(15, 35))
        draw.line([(rx, ry), (rx + rlen, ry)], fill=rcol, width=1)

    img = img.filter(ImageFilter.GaussianBlur(radius=1.2))
    img.save(os.path.join(TEXTURES_DIR, "wood_beech.png"))
    print("Saved wood_beech.png (luminous honey amber)")

def create_hinoki_wainscot_texture():
    # Vertical Hinoki / Cedar slats for perimeter wainscoting
    width, height = 2048, 1024
    img = Image.new("RGBA", (width, height), (225, 170, 110, 255))
    draw = ImageDraw.Draw(img)
    
    slat_w = 128
    tones = [
        (230, 178, 118),
        (222, 168, 108),
        (235, 182, 124),
        (218, 162, 102),
        (228, 174, 114)
    ]
    for i in range(16):
        sx = i * slat_w
        col = random.choice(tones)
        draw.rectangle([sx, 0, sx + slat_w, height], fill=(*col, 255))
        for _ in range(20):
            gx = sx + random.randint(4, slat_w - 4)
            gcol = (col[0] - 18, col[1] - 16, col[2] - 14, random.randint(20, 50))
            draw.line([(gx, 0), (gx + random.randint(-2, 2), height)], fill=gcol, width=1)
        # Slat beveled joint groove
        draw.line([sx, 0, sx, height], fill=(140, 90, 50, 255), width=2)
        draw.line([sx + 1, 0, sx + 1, height], fill=(255, 215, 160, 180), width=1)
        
    img = img.filter(ImageFilter.GaussianBlur(radius=0.6))
    img.save(os.path.join(TEXTURES_DIR, "wood_hinoki.png"))
    print("Saved wood_hinoki.png")

def create_blackboard_texture():
    width, height = 2048, 1024
    # Rich deep chromatic forest green porcelain
    img = Image.new("RGBA", (width, height), (20, 48, 30, 255))
    draw = ImageDraw.Draw(img)

    # Eraser swipe arcs & chalk dust haze (Hakuun effect)
    for _ in range(20):
        cx = random.randint(150, width - 150)
        cy = random.randint(150, height - 150)
        r = random.randint(120, 380)
        start_a = random.randint(0, 180)
        end_a = start_a + random.randint(60, 140)
        draw.arc([cx - r, cy - r, cx + r, cy + r], start=start_a, end=end_a, fill=(230, 245, 230, random.randint(8, 22)), width=random.randint(25, 60))

    # Chalk tray sediment along bottom
    for y in range(height - 50, height):
        fade = (y - (height - 50)) / 50.0
        alpha = int(45 * fade)
        draw.line([(0, y), (width, y)], fill=(240, 245, 235, alpha))

    # Fonts
    f_title_hero = get_font("msgothic.ttc", 150)
    f_sub_hero = get_font("msgothic.ttc", 66)
    f_cd_num = get_font("msgothic.ttc", 140)
    f_cd_label = get_font("msgothic.ttc", 44)
    f_sec_title = get_font("msgothic.ttc", 30)
    f_body = get_font("msgothic.ttc", 22)
    f_notes = get_font("msgothic.ttc", 20)

    # 1. Left Section: Duty Schedule Box (【 今週の当番 】)
    bx, by = 50, 90
    draw.rectangle([bx, by, bx + 320, by + 350], outline=(240, 250, 240, 240), width=3)
    draw.rectangle([bx + 4, by + 4, bx + 316, by + 48], fill=(35, 80, 50, 220))
    draw.text((bx + 62, by + 8), "【 今週の当番 】", fill=(255, 255, 255, 255), font=f_sec_title)
    
    duties = [
        ("日　直", "佐藤・鈴木"),
        ("黒板消し", "高橋・田中"),
        ("ゴミ出し", "渡辺・伊藤"),
        ("花　壇", "山本・中村"),
        ("施　錠", "小林・加藤")
    ]
    for i, (role, names) in enumerate(duties):
        ry = by + 52 + i * 58
        draw.line([bx, ry + 50, bx + 320, ry + 50], fill=(220, 240, 220, 180), width=1)
        draw.line([bx + 110, by + 52, bx + 110, by + 350], fill=(220, 240, 220, 180), width=1)
        draw.text((bx + 14, ry + 12), role, fill=(255, 240, 180, 255), font=f_body)
        draw.text((bx + 130, ry + 12), names, fill=(255, 255, 255, 255), font=f_body)

    # Classroom Announcements below Duty Box
    draw.rectangle([bx, by + 380, bx + 320, by + 780], outline=(230, 240, 230, 200), width=2)
    draw.rectangle([bx + 4, by + 384, bx + 316, by + 428], fill=(35, 80, 50, 220))
    draw.text((bx + 70, by + 388), "【 連絡事項 】", fill=(255, 240, 140, 255), font=f_sec_title)
    announcements = [
        "・文化祭準備は17:30完全下校",
        "・ゴミの分別を徹底すること！",
        "・机・椅子の移動は静かに",
        "・買い出し班は領収書を提出",
        "・明日は午前中リハーサル",
        "・看板制作は今日中に完了！",
        "　　　3年A組 担任 & 実行委員"
    ]
    for i, note in enumerate(announcements):
        draw.text((bx + 12, by + 440 + i * 46), note, fill=(250, 255, 250, 250), font=f_notes)

    # 2. Center Section: Hero Title "放課後" with cloud bubble
    cx, cy = 1040, 230
    
    bubble_w, bubble_h = 440, 120
    draw.ellipse([cx - bubble_w, cy - bubble_h, cx + bubble_w, cy + bubble_h], outline=(255, 250, 220, 255), width=5)
    for ang in range(0, 360, 45):
        rad = math.radians(ang)
        bx_c = cx + int((bubble_w - 10) * math.cos(rad))
        by_c = cy + int((bubble_h - 10) * math.sin(rad))
        draw.ellipse([bx_c - 45, by_c - 35, bx_c + 45, by_c + 35], outline=(255, 250, 220, 230), width=4)

    # Chalk title "放課後" (glowing layered text)
    draw.text((cx - 230, cy - 92), "放課後", fill=(255, 215, 100, 255), font=f_title_hero)
    draw.text((cx - 234, cy - 96), "放課後", fill=(255, 255, 255, 255), font=f_title_hero)

    # Subtitle: 文化祭準備
    draw.text((cx - 220, cy + 140), "～ 文化祭準備中！ ～", fill=(255, 235, 130, 255), font=f_sub_hero)

    # Mascot Art: Chibi Maid Mascot + Decorative Chalk Food
    mx, my = 920, 670
    draw.ellipse([mx - 72, my - 112, mx + 72, my + 18], outline=(255, 255, 255, 255), width=4)
    draw.polygon([(mx - 62, my - 96), (mx - 88, my - 155), (mx - 28, my - 118)], outline=(255, 185, 210, 255), width=4)
    draw.polygon([(mx + 62, my - 96), (mx + 88, my - 155), (mx + 28, my - 118)], outline=(255, 185, 210, 255), width=4)
    draw.arc([mx - 56, my - 138, mx + 56, my - 96], start=0, end=180, fill=(255, 255, 255, 255), width=4)
    
    draw.arc([mx - 44, my - 68, mx - 15, my - 40], start=180, end=360, fill=(255, 255, 255, 255), width=4)
    draw.arc([mx + 15, my - 68, mx + 44, my - 40], start=180, end=360, fill=(255, 255, 255, 255), width=4)
    draw.ellipse([mx - 60, my - 40, mx - 36, my - 22], fill=(255, 150, 175, 220))
    draw.ellipse([mx + 36, my - 40, mx + 60, my - 22], fill=(255, 150, 175, 220))
    draw.arc([mx - 18, my - 44, mx + 18, my - 16], start=0, end=180, fill=(255, 255, 255, 255), width=4)
    
    draw.polygon([(mx - 50, my + 20), (mx + 50, my + 20), (mx + 68, my + 118), (mx - 68, my + 118)], outline=(255, 255, 255, 255), width=4)
    draw.text((mx - 65, my + 128), "『極楽メイド』", fill=(255, 240, 140, 255), font=get_font("msgothic.ttc", 26))

    # Chalk drawings: Tea cup & cake
    tx, ty = mx - 200, my + 40
    draw.arc([tx - 44, ty - 24, tx + 44, ty + 34], start=0, end=180, fill=(255, 230, 170, 255), width=4)
    draw.line([tx - 44, ty, tx + 44, ty], fill=(255, 230, 170, 255), width=4)
    draw.arc([tx + 34, ty - 18, tx + 68, ty + 18], start=270, end=90, fill=(255, 230, 170, 255), width=4)
    draw.text((tx - 34, ty + 44), "紅茶 300円", fill=(255, 245, 210, 240), font=get_font("msgothic.ttc", 22))

    kx, ky = mx + 200, my + 40
    draw.polygon([(kx - 44, ky + 28), (kx + 44, ky + 28), (kx + 10, ky - 28)], outline=(255, 255, 250, 255), width=4)
    draw.ellipse([kx + 5, ky - 44, kx + 24, ky - 22], fill=(255, 60, 60, 255))
    draw.text((kx - 40, ky + 44), "ケーキ 400円", fill=(255, 245, 210, 240), font=get_font("msgothic.ttc", 22))

    # Sparkling chalk stars
    stars = [(cx - 300, cy + 90), (cx + 300, cy + 90), (cx - 380, cy - 25), (cx + 380, cy - 25), (mx - 260, my - 90), (mx + 260, my - 90)]
    for sx, sy in stars:
        draw.line([sx - 20, sy, sx + 20, sy], fill=(255, 245, 130, 255), width=4)
        draw.line([sx, sy - 20, sx, sy + 20], fill=(255, 245, 130, 255), width=4)

    # 3. Right Section: Countdown Box (★ 文化祭まで あと 7 日！ ★)
    rx, ry = 1570, 90
    draw.rectangle([rx, ry, rx + 420, ry + 290], outline=(255, 230, 120, 255), width=4)
    draw.rectangle([rx + 4, ry + 4, rx + 416, ry + 60], fill=(45, 95, 65, 240))
    draw.text((rx + 62, ry + 10), "★ 文化祭まで ★", fill=(255, 245, 120, 255), font=f_cd_label)
    
    draw.text((rx + 30, ry + 100), "あと", fill=(255, 255, 255, 255), font=get_font("msgothic.ttc", 58))
    # Big bright red chalk '7' with yellow outline
    draw.text((rx + 182, ry + 58), "7", fill=(255, 235, 90, 255), font=f_cd_num)
    draw.text((rx + 176, ry + 54), "7", fill=(255, 40, 40, 255), font=f_cd_num)
    draw.text((rx + 300, ry + 100), "日！", fill=(255, 255, 255, 255), font=get_font("msgothic.ttc", 58))
    
    draw.text((rx + 75, ry + 238), "目指せ！ 最優秀賞！！", fill=(255, 240, 135, 255), font=get_font("msgothic.ttc", 28))

    # Right Bottom: Festival Prep Task Checklist
    draw.rectangle([rx, ry + 320, rx + 420, ry + 780], outline=(220, 240, 220, 200), width=2)
    draw.rectangle([rx + 4, ry + 324, rx + 416, ry + 368], fill=(35, 80, 50, 220))
    draw.text((rx + 85, ry + 328), "【 準備スケジュール 】", fill=(255, 240, 140, 255), font=f_sec_title)
    
    tasks = [
        ("✓ 看板デザイン決定", (200, 255, 200)),
        ("✓ メニュー表・価格設定", (200, 255, 200)),
        ("・衣装・エプロン制作中", (255, 240, 160)),
        ("・教室装飾用ガーランド作り", (255, 240, 160)),
        ("・調理器具・備品の確認", (255, 200, 200)),
        ("・BGM選定・プレイリスト", (200, 240, 255)),
        ("・シフト表作成（各自確認）", (255, 240, 160)),
        ("・試作会 17:00～ 調理室にて", (255, 180, 180))
    ]
    for i, (task, t_col) in enumerate(tasks):
        draw.text((rx + 16, ry + 388 + i * 48), task, fill=(*t_col, 250), font=f_notes)

    img.save(os.path.join(TEXTURES_DIR, "blackboard_art.png"))
    print("Saved blackboard_art.png")

if __name__ == "__main__":
    create_wood_texture()
    create_hinoki_wainscot_texture()
    create_blackboard_texture()
    print("Texture upgrades complete!")
