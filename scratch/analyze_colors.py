import re
from collections import Counter

def analyze_css(path):
    with open(path, 'r', encoding='utf-8') as f:
        text = f.read()
    
    hex_colors = re.findall(r'#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\b', text)
    counts = Counter(c.lower() for c in hex_colors)
    print(f"=== {path} (Total hex matches: {len(hex_colors)}, Unique: {len(counts)}) ===")
    for color, count in counts.most_common(35):
        print(f"  {color}: {count}")

analyze_css(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\App.css")
print()
analyze_css(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\experiment-page.css")
