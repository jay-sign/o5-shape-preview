import sys
from pathlib import Path
preview_dir = Path(__file__).resolve().parents[2]
if str(preview_dir) not in sys.path:
    sys.path.insert(0, str(preview_dir))
import bpy
import shape_tools as st

st.reset()
m_stone = st.material('stone')
m_grey = st.material('stone_grey')
m_grass = st.material('grass')
m_sand = st.material('sand')
m_snow = st.material('snow')
m_wood = st.material('wood')

print("Materials loaded successfully:")
for m in [m_stone, m_grey, m_grass, m_sand, m_snow, m_wood]:
    print(f"  {m.name}: {[n.name for n in m.node_tree.nodes]}")
