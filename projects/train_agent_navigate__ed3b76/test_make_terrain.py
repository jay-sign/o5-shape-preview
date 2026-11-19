import sys
from pathlib import Path
preview_dir = Path(__file__).resolve().parents[2]
if str(preview_dir) not in sys.path:
    sys.path.insert(0, str(preview_dir))
import bpy
import shape_tools as st

st.reset()
t = st.make('terrain', seed=42, vertices_x=256, vertices_y=256, size_x=2000.0, size_y=2000.0, scale=0.35, mountain_height=4.0, rocky_surface=0.04)
print("Terrain created:", t.name, "dimensions:", t.dimensions)
print("Materials:", [m.name for m in t.data.materials if m])
