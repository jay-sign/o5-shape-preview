import os
import random
import math
from PIL import Image, ImageDraw, ImageFont, ImageFilter

os.makedirs('textures', exist_ok=True)

# ---------------------------------------------------------
# Load Fonts
# ---------------------------------------------------------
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

# ---------------------------------------------------------
# 1. Main Station Fascia Sign ("HANA-ZAKA / STATION")
# ---------------------------------------------------------
w, h = 1024, 384
img_fascia = Image.new('RGBA', (w, h), (242, 236, 222, 255))
d = ImageDraw.Draw(img_fascia)

# Subtle wood grain / grunge
for _ in range(400):
    y = random.randint(0, h-1)
    x1 = random.randint(0, w-200)
    x2 = x1 + random.randint(50, 300)
    shade = random.randint(215, 238)
    d.line([(x1, y), (x2, y)], fill=(shade, shade - 8, shade - 18, 120), width=1)

# Outer and inner border
d.rectangle([12, 12, w - 13, h - 13], outline=(55, 40, 30, 255), width=10)
d.rectangle([24, 24, w - 25, h - 25], outline=(140, 105, 80, 255), width=4)

# Text
d.text((w // 2, 130), 'HANA-ZAKA', fill=(35, 25, 20, 255), font=font_roman_large, anchor='mm')
d.text((w // 2, 255), 'S T A T I O N', fill=(55, 40, 30, 255), font=font_roman_mid, anchor='mm')

# Edge weathering & screw heads
for x in [40, w - 40]:
    for y in [40, h - 40]:
        d.ellipse([x-6, y-6, x+6, y+6], fill=(70, 50, 40, 255))
        d.line([(x-5, y), (x+5, y)], fill=(30, 20, 15, 255), width=2)

img_fascia.save('textures/station_fascia.png')

# ---------------------------------------------------------
# 2. Platform Enamel Sign ("花坂駅 / はなざか / 上り | 下り")
# ---------------------------------------------------------
w, h = 1024, 680
img_jnr = Image.new('RGBA', (w, h), (248, 246, 238, 255))
d = ImageDraw.Draw(img_jnr)

# Dark blue/black outer border
d.rectangle([16, 16, w - 17, h - 17], outline=(30, 40, 50, 255), width=12)
d.rectangle([30, 30, w - 31, h - 31], outline=(180, 190, 200, 255), width=2)

# Central bold Kanji
d.text((w // 2, 180), '花坂駅', fill=(25, 30, 35, 255), font=font_kanji_huge, anchor='mm')

# Hiragana below
d.text((w // 2, 330), 'はなざか', fill=(45, 50, 55, 255), font=font_kanji_large, anchor='mm')

# Romanized below
d.text((w // 2, 425), 'HANAZAKA', fill=(75, 80, 85, 255), font=font_roman_small, anchor='mm')

# Divider line
d.line([(60, 475), (w - 60, 475)], fill=(120, 130, 140, 255), width=3)

# Direction arrows: Left -> 上り (Up-line / Tokyo direction), Right -> 下り (Down-line)
d.text((w // 4, 550), '← 上り (山手)', fill=(40, 50, 60, 255), font=font_kanji_mid, anchor='mm')
d.text((3 * w // 4, 550), '下り (海浜) →', fill=(40, 50, 60, 255), font=font_kanji_mid, anchor='mm')

# Heavy Rust & Chipping on edges & corners (Authentic JNR Enamel Aging)
rust_color_dark = (90, 35, 20, 255)
rust_color_mid = (160, 65, 30, 255)
rust_color_light = (205, 110, 45, 220)

for _ in range(35):
    # random perimeter edge spots
    side = random.choice(['top', 'bottom', 'left', 'right', 'corner'])
    if side == 'top':
        rx = random.randint(20, w - 20)
        ry = random.randint(10, 40)
    elif side == 'bottom':
        rx = random.randint(20, w - 20)
        ry = random.randint(h - 45, h - 10)
    elif side == 'left':
        rx = random.randint(10, 40)
        ry = random.randint(20, h - 20)
    elif side == 'right':
        rx = random.randint(w - 45, w - 10)
        ry = random.randint(20, h - 20)
    else:
        rx = random.choice([25, w - 25])
        ry = random.choice([25, h - 25])
    
    rad = random.randint(8, 28)
    d.ellipse([rx - rad, ry - rad, rx + rad, ry + rad], fill=rust_color_mid)
    d.ellipse([rx - rad//2, ry - rad//2, rx + rad//2, ry + rad//2], fill=rust_color_dark)
    # drip
    d.line([(rx, ry), (rx + random.randint(-4, 4), ry + random.randint(10, 40))], fill=rust_color_light, width=random.randint(2, 5))

# Bolt heads
for bx in [60, w - 60]:
    for by in [60, h - 60]:
        d.ellipse([bx - 10, by - 10, bx + 10, by + 10], fill=rust_color_dark)
        d.ellipse([bx - 6, by - 6, bx + 6, by + 6], fill=(180, 180, 180, 255))
        d.line([(bx, by), (bx, by + 35)], fill=rust_color_mid, width=4)

img_jnr.save('textures/platform_sign_jnr.png')

# ---------------------------------------------------------
# 3. Secondary Platform Nameplate ("花坂")
# ---------------------------------------------------------
w, h = 512, 256
img_sign2 = Image.new('RGBA', (w, h), (245, 245, 240, 255))
d = ImageDraw.Draw(img_sign2)
d.rectangle([10, 10, w - 11, h - 11], outline=(40, 45, 50, 255), width=8)
d.text((w // 2, 85), '花 坂', fill=(30, 35, 40, 255), font=font_kanji_large, anchor='mm')
d.text((w // 2, 175), 'HANAZAKA', fill=(70, 75, 80, 255), font=font_roman_small, anchor='mm')

# Edge rust
for _ in range(12):
    rx = random.choice([15, w-15, random.randint(20, w-20)])
    ry = random.choice([15, h-15, random.randint(20, h-20)])
    d.ellipse([rx-8, ry-8, rx+8, ry+8], fill=rust_color_mid)

img_sign2.save('textures/platform_sign_small.png')

# ---------------------------------------------------------
# 4. Glazed Timetable Board (時刻表)
# ---------------------------------------------------------
w, h = 512, 768
img_tt = Image.new('RGBA', (w, h), (242, 235, 215, 255))
d = ImageDraw.Draw(img_tt)

# Header
d.rectangle([16, 16, w - 17, 85], fill=(50, 60, 70, 255))
d.text((w // 2, 50), '花坂駅 発車時刻表', fill=(255, 255, 255, 255), font=font_kanji_mid, anchor='mm')

# Column subheaders
d.rectangle([16, 95, w // 2 - 4, 140], fill=(210, 205, 185, 255))
d.rectangle([w // 2 + 4, 95, w - 17, 140], fill=(210, 205, 185, 255))
d.text((w // 4, 118), '上り (県庁前方面)', fill=(40, 40, 40, 255), font=font_kanji_tiny, anchor='mm')
d.text((3 * w // 4, 118), '下り (奥花坂方面)', fill=(40, 40, 40, 255), font=font_kanji_tiny, anchor='mm')

# Grid rows for hours 6:00 to 21:00
hours = [6, 7, 8, 9, 11, 13, 15, 17, 18, 19, 21]
times_up = ["08 42", "15 50", "22", "10", "45", "30", "12", "05 48", "32", "18", "02"]
times_dn = ["25", "10 55", "38", "50", "20", "15", "40", "18", "05 52", "40", "28"]

y_pos = 155
for i, h_val in enumerate(hours):
    # hour box
    d.rectangle([18, y_pos, 75, y_pos + 42], fill=(225, 220, 200, 255), outline=(180, 175, 155, 255))
    d.text((46, y_pos + 21), f"{h_val:02d}", fill=(30, 30, 30, 255), font=font_roman_small, anchor='mm')
    
    # up departures
    d.text((w // 4 + 30, y_pos + 21), times_up[i], fill=(50, 50, 50, 255), font=font_roman_small, anchor='mm')
    
    # dn departures
    d.text((3 * w // 4 + 10, y_pos + 21), times_dn[i], fill=(50, 50, 50, 255), font=font_roman_small, anchor='mm')
    
    # grid divider line
    d.line([(16, y_pos + 45), (w - 17, y_pos + 45)], fill=(190, 185, 165, 255), width=1)
    y_pos += 48

# Footer notice
d.line([(16, h - 60), (w - 17, h - 60)], fill=(150, 140, 120, 255), width=2)
d.text((w // 2, h - 35), '※ ワンマン列車 ご乗車時に整理券をお取りください', fill=(90, 80, 70, 255), font=font_kanji_tiny, anchor='mm')

# Frame border
d.rectangle([12, 12, w - 13, h - 13], outline=(70, 55, 45, 255), width=6)

img_tt.save('textures/timetable.png')

# ---------------------------------------------------------
# 5. Station Pillar Calligraphy Marker ("花坂駅")
# ---------------------------------------------------------
w, h = 160, 640
img_slat = Image.new('RGBA', (w, h), (225, 215, 195, 255))
d = ImageDraw.Draw(img_slat)
d.rectangle([6, 6, w - 7, h - 7], outline=(60, 45, 35, 255), width=4)

# Vertical calligraphy
chars = ['花', '坂', '駅']
y_centers = [120, 280, 440]
for ch, yc in zip(chars, y_centers):
    d.text((w // 2, yc), ch, fill=(30, 25, 20, 255), font=font_kanji_large, anchor='mm')

img_slat.save('textures/station_pillar_marker.png')

# ---------------------------------------------------------
# 6. Municipal Police / Safety Marker ("防犯連絡所")
# ---------------------------------------------------------
w, h = 140, 480
img_muni = Image.new('RGBA', (w, h), (35, 95, 55, 255))
d = ImageDraw.Draw(img_muni)
d.rectangle([4, 4, w - 5, h - 5], outline=(240, 240, 240, 255), width=3)

chars_m = ['防', '犯', '連', '絡', '所']
y_m = [60, 145, 230, 315, 400]
for ch, yc in zip(chars_m, y_m):
    d.text((w // 2, yc), ch, fill=(255, 255, 255, 255), font=font_kanji_small, anchor='mm')

img_muni.save('textures/municipal_sign.png')

print("All signage textures generated successfully!")
