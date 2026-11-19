import bpy
import math
from mathutils import Vector

track_cpts = [
    Vector((-14.0, -65.0, 1.2, 0.0)),
    Vector((-18.0, -48.0, 1.3, 12.0)),    # Turn 4A Entry
    Vector((-15.0, -34.0, 1.4, 12.0)),    # Turn 4A Apex
    Vector((-7.0,  -24.0, 1.4, 0.0)),     # Chicane roll transition
    Vector((-1.5,  -16.0, 1.4, -18.0)),   # Turn 4B Apex (near bunker at X=4.8, Y=-18.2)
    Vector((1.0,   -6.0,  1.5, 0.0)),     # Straight entry
    Vector((2.0,   +6.0,  1.8, 0.0)),     # Straight with hurdles
    Vector((1.0,   +18.0, 2.2, -20.0)),   # Bowl entry
    Vector((-1.0,  +32.0, 2.5, -35.0)),   # Compression bowl 35 deg banking
    Vector((-3.0,  +48.0, 4.8, -15.0)),   # Viaduct ramp approach (9% grade)
    Vector((-5.0,  +65.0, 7.5, -5.0)),    # Viaduct Crest Apex (Z = +7.5m)
    Vector((-9.0,  +80.0, 6.2, 5.0)),     # Viaduct Landing curving left
    Vector((-18.0, +90.0, 4.0, 15.0)),    # Turn 5 curve
    Vector((-32.0, +92.0, 2.5, 10.0)),    # Turn 5 exit
]

print("Track spline points count:", len(track_cpts))
for i in range(len(track_cpts) - 1):
    pA = track_cpts[i]
    pB = track_cpts[i+1]
    dx = pB.x - pA.x
    dy = pB.y - pA.y
    dz = pB.z - pA.z
    h_dist = math.hypot(dx, dy)
    slope = dz / h_dist if h_dist > 0 else 0
    print(f"Seg {i}->{i+1}: horiz={h_dist:.1f}m, dz={dz:.2f}m, grade={slope*100:.1f}%")
