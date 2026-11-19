import sys, os
_p = r"C:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview"
if _p not in sys.path:
    sys.path.insert(0, _p)

import bpy
import math
from mathutils import Vector

def catmull_rom(p0, p1, p2, p3, t):
    t2 = t * t
    t3 = t2 * t
    return 0.5 * (
        (2 * p1) +
        (-p0 + p2) * t +
        (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 +
        (-p0 + 3 * p1 - 3 * p2 + p3) * t3
    )

track_cpts = [
    Vector((-14.0, -70.0, 10.0, 0.0)),
    Vector((-18.0, -52.0, 10.5, 12.0)),   # Turn 4A entry
    Vector((-15.0, -36.0, 11.2, 12.0)),   # Turn 4A apex
    Vector((-7.0,  -26.0, 11.8, 0.0)),    # Transition
    Vector((-1.5,  -18.0, 12.5, -18.0)),  # Turn 4B apex (opposite bunker at X=4.8, Y=-18.2)
    Vector((1.0,   -8.0,  13.0, 0.0)),    # Straight entry
    Vector((2.0,   +4.0,  13.5, 0.0)),    # Hurdles zone
    Vector((1.5,   +18.0, 14.5, -20.0)),  # Bowl entry
    Vector((-1.0,  +32.0, 17.0, -35.0)),  # Compression bowl 35 deg banking
    Vector((-3.0,  +48.0, 21.0, -15.0)),  # Viaduct approach (9% grade)
    Vector((-4.5,  +65.0, 24.8, -5.0)),   # Viaduct Crest (Z=24.8m)
    Vector((-5.0,  +82.0, 23.5, 0.0)),    # Viaduct Exit
    Vector((-3.0,  +100.0, 20.0, 15.0)),  # Turn 5 entry
    Vector((2.0,   +115.0, 17.0, 10.0)),  # Exit
]

# Sample 110 points
samples = []
n_segs = len(track_cpts) - 3
steps_per_seg = 10
for i in range(1, len(track_cpts) - 2):
    p0 = track_cpts[i - 1]
    p1 = track_cpts[i]
    p2 = track_cpts[i + 1]
    p3 = track_cpts[i + 2]
    for s in range(steps_per_seg):
        t = s / float(steps_per_seg)
        pt = catmull_rom(p0, p1, p2, p3, t)
        samples.append(pt)

print(f"Sampled {len(samples)} points along track.")
bunker = Vector((4.8, -18.2, 1.95))
for idx, p in enumerate(samples):
    d = (p.to_3d() - bunker).length
    if d < 15.0:
        print(f"Sample #{idx}: pos=({p.x:.1f}, {p.y:.1f}, {p.z:.1f}), bank={p.w:.1f} deg, dist_to_bunker={d:.1f}m")
