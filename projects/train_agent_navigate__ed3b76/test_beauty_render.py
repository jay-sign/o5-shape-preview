import sys
from pathlib import Path
preview_dir = Path(__file__).resolve().parents[2]
if str(preview_dir) not in sys.path:
    sys.path.insert(0, str(preview_dir))

import bpy
import bmesh
import math
from mathutils import Vector, Euler

# Test shading and mesh creation
print("Testing beauty enhancements...")
