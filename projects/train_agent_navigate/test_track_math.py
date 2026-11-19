import math
import numpy as np

# Let's test the spline math and cross-section generation
track_points = [
    # (x, y, z, bank_deg)
    (-15.0, -65.0, 10.0, 0.0),      # 0: Approach
    (-18.0, -50.0, 10.5, 12.0),     # 1: Turn 4A entry (camber right)
    (-15.0, -36.0, 11.2, 12.0),     # 2: Turn 4A apex
    (-7.0,  -26.0, 11.8, 0.0),      # 3: Chicane transition
    (-1.5,  -18.0, 12.5, -18.0),    # 4: Turn 4B apex (reverse camber left)
    (1.0,   -8.0,  13.0, 0.0),      # 5: Straight entry
    (2.0,   +4.0,  13.5, 0.0),      # 6: Straight with Hurdles
    (1.5,   +18.0, 14.5, -20.0),    # 7: Compression bowl entry
    (-1.0,  +32.0, 17.0, -35.0),    # 8: Compression bowl lowest/steepest 35 deg banking
    (-3.0,  +48.0, 21.0, -15.0),    # 9: Viaduct ramp approach 9%
    (-4.5,  +65.0, 24.8, -5.0),     # 10: Viaduct Bridge Crest (Z = 24.8m)
    (-5.0,  +82.0, 23.5, 0.0),      # 11: Viaduct Bridge Exit
    (-3.0,  +100.0, 20.0, 15.0),    # 12: Turn 5
]

print("Track points defined:", len(track_points))
