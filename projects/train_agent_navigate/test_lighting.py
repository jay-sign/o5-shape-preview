import sys, os
_p = r"C:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview"
if _p not in sys.path:
    sys.path.insert(0, _p)

import shape_tools as st
print("st.lighting attributes:", dir(st.lighting))
