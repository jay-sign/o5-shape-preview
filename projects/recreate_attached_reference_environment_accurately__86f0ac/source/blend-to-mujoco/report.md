# world.blend -> MuJoCo

blend2mujoco 0.1.1 | quality `fast` | 25.5 s | unit scale 1.0

**2 objects**: 1 static, 0 dynamic, 1 terrain, 0 visual-only. 2 collision geoms from 1 unique shapes. 2 materials, 9 lights, 1 cameras.

## Validation
Result: **CHECK**

- Collision surface vs original: 97.8% of 1013 samples within 0.05 m (mean 0.0066 m, p95 0.016 m, max 0.9821 m)
- Collision missing where the original has surface: 0; extra: 587
- Drop test: 12 spheres (r=0.05 m), 5 fell through, NaN=False, end speed 27.797 m/s

## Warnings
- terrain 'GEO_Subterranean_Shell': 38% of the grid is outside the mesh (filled by extending the nearest surface)
- validation: only 98% of sampled surface points are within 0.05 m (p95 error 0.016 m)

## Objects

| object | role | collision | geoms | notes |
|---|---|---|---|---|
| GEO_Subterranean_Shell | terrain | heightfield | 1 | 793300 triangles; heightfield 96x128 cells of 0.13 m, elevation 1.01..2.90 m |
| GEO_Tirhaz_Millstone | static | hull | 1 | 2048 triangles; seconds=0.15 |

To override a decision, add a custom property on the object in Blender: `mj_collision` (auto/none/box/sphere/cylinder/hull/decompose/heightfield), `mj_dynamic`, `mj_mass`, `mj_friction`.
