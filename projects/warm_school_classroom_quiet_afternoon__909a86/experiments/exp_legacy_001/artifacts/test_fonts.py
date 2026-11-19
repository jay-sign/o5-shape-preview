from PIL import ImageFont

for name in ["msgothic.ttc", "meiryo.ttc", "yumin.ttf", "YuGothM.ttc", "arial.ttf", "segoeui.ttf"]:
    try:
        f = ImageFont.truetype(name, 40)
        print(f"Success loading {name}")
    except Exception as e:
        print(f"Failed {name}: {e}")
