# world.blend -> MuJoCo

blend2mujoco 0.1.1 | quality `fast` | 98.6 s | unit scale 1.0

**68 objects**: 47 static, 0 dynamic, 2 terrain, 19 visual-only. 479 collision geoms from 47 unique shapes. 38 materials, 4 lights, 1 cameras.

## Validation
Result: **CHECK**

- Collision surface vs original: 77.0% of 1381 samples within 0.214 m (mean 0.8747 m, p95 6.4912 m, max 16.2453 m)
- Collision missing where the original has surface: 0; extra: 131
- Drop test: 12 spheres (r=0.214 m), 0 fell through, NaN=False, end speed 9.024 m/s

## Warnings
- terrain 'Distant_Mountain_Ridge': 64% of the grid is outside the mesh (filled by extending the nearest surface)
- validation: only 77% of sampled surface points are within 0.214 m (p95 error 6.4912 m)

## Objects

| object | role | collision | geoms | notes |
|---|---|---|---|---|
| Village_Terrain_Base | terrain | heightfield | 1 | 10952 triangles; heightfield 118x93 cells of 0.82 m, elevation 0.02..26.88 m |
| Cobblestone_Street_Surface | static | hull | 1 | 3706 triangles; seconds=0.1 |
| Roadside_Curbs | static | hull | 1 | 1560 triangles; seconds=0.09 |
| Boulangerie_Stone | static | compound | 11 | 228 triangles; seconds=0.22 |
| Boulangerie_Plaster | static | box | 1 | 12 triangles; seconds=0.01 |
| Boulangerie_OakTimbers | static | compound | 56 | 672 triangles; seconds=0.59 |
| Boulangerie_Roof | static | compound | 19 | 512 triangles; seconds=0.52 |
| Boulangerie_Glass | static | compound | 4 | 48 triangles; seconds=0.09 |
| Boulangerie_Boxes | static | compound | 5 | 108 triangles; seconds=0.1 |
| Boulangerie_Blooms | decor | none (visual only) | 0 | 3648 triangles |
| Boulangerie_SignsAndBread | static | compound | 21 | 892 triangles; seconds=0.51 |
| Boulangerie_InteriorGlow | decor | none (visual only) | 0 | 12 triangles |
| Cafe_Walls | static | compound | 8 | 192 triangles; seconds=0.09 |
| Cafe_Oak | static | compound | 13 | 156 triangles; seconds=0.14 |
| Cafe_Roof | static | compound | 18 | 484 triangles; seconds=0.23 |
| Cafe_Glass | static | hull | 1 | 24 triangles; seconds=0.02 |
| Cafe_Boxes | static | compound | 2 | 24 triangles; seconds=0.03 |
| Cafe_Blooms | decor | none (visual only) | 0 | 1920 triangles |
| Cafe_Sign | static | compound | 2 | 72 triangles; seconds=0.05 |
| Cafe_Iron | static | box | 1 | 12 triangles; seconds=0.01 |
| Cottage_Left_Stone | static | box | 1 | 12 triangles; seconds=0.01 |
| Cottage_Left_Roof | static | compound | 16 | 428 triangles; seconds=0.21 |
| Cottage_Left_Oak | static | compound | 12 | 144 triangles; seconds=0.12 |
| Cottage_Left_Glass | static | hull | 1 | 24 triangles; seconds=0.01 |
| Cottage_Left_Boxes | static | compound | 2 | 24 triangles; seconds=0.03 |
| Cottage_Left_Blooms | decor | none (visual only) | 0 | 1920 triangles |
| East_Cottage_Stone | static | compound | 19 | 420 triangles; seconds=0.21 |
| East_Cottage_Oak | static | box | 1 | 12 triangles; seconds=0.01 |
| East_Cottage_Shutters | static | compound | 40 | 480 triangles; seconds=0.36 |
| East_Cottage_Roof | static | compound | 30 | 820 triangles; seconds=0.4 |
| East_Cottage_Glass | static | compound | 5 | 60 triangles; seconds=0.06 |
| East_Cottage_Boxes | static | compound | 7 | 148 triangles; seconds=0.09 |
| East_Cottage_BloomsRed | decor | none (visual only) | 0 | 3840 triangles |
| East_Cottage_BloomsPurple | decor | none (visual only) | 0 | 1440 triangles |
| East_Cottage_Iron | static | hull | 1 | 24 triangles; seconds=0.01 |
| East_Cottage_LanternGlow | decor | none (visual only) | 0 | 12 triangles |
| Chapel_Stone | static | compound | 13 | 184 triangles; seconds=0.15 |
| Chapel_Roof | static | compound | 23 | 624 triangles; seconds=0.3 |
| Chapel_Bell | static | hull | 1 | 72 triangles; seconds=0.02 |
| Chapel_Cross | static | compound | 2 | 24 triangles; seconds=0.03 |
| Chapel_PerimeterWall | static | compound | 16 | 192 triangles; seconds=0.17 |
| Climbing_Ivy_Foliage | decor | none (visual only) | 0 | 2304 triangles |
| Climbing_Wisteria_Blooms | decor | none (visual only) | 0 | 300 triangles |
| Wildflowers_Poppies | decor | none (visual only) | 0 | 14304 triangles |
| Wildflowers_PoppyCenters | decor | none (visual only) | 0 | 7152 triangles |
| Wildflowers_Daisies | decor | none (visual only) | 0 | 3248 triangles |
| Wildflowers_DaisyCenters | decor | none (visual only) | 0 | 5568 triangles |
| Wildflowers_Buttercups | decor | none (visual only) | 0 | 6540 triangles |
| Wildflowers_Clovers | decor | none (visual only) | 0 | 4560 triangles |
| Wildflowers_GrassTufts | decor | none (visual only) | 0 | 16200 triangles |
| Anime_Trees_Broadleaf | decor | none (visual only) | 0 | 6624 triangles |
| Anime_Trees_Pine | static | compound | 24 | 672 triangles; seconds=0.36 |
| Anime_Trees_Trunks | static | compound | 15 | 420 triangles; seconds=0.21 |
| Bicycle_Frame | static | compound | 6 | 168 triangles; seconds=0.07 |
| Bicycle_Chrome | static | compound | 3 | 148 triangles; seconds=0.07 |
| Bicycle_Leather | static | box | 1 | 12 triangles; seconds=0.02 |
| Bicycle_Basket | static | box | 1 | 12 triangles; seconds=0.01 |
| Bicycle_Basket_Goods | static | compound | 13 | 316 triangles; seconds=0.21 |
| Sleeping_Tabby_Cat | static | compound | 28 | 664 triangles; seconds=25.62 |
| Chalkboard_Wood | static | compound | 2 | 24 triangles; seconds=0.04 |
| Chalkboard_Black | static | box | 1 | 12 triangles; seconds=0.01 |
| Villager_SkinAndBlouse | static | compound | 15 | 276 triangles; seconds=26.76 |
| Villager_Skirt | static | compound | 3 | 68 triangles; seconds=0.08 |
| Villager_Basket | static | cylinder | 1 | 36 triangles; seconds=0.02 |
| Villager_Hair | static | compound | 10 | 160 triangles; seconds=33.29 |
| Distant_Mountain_Ridge | terrain | heightfield | 1 | 1120 triangles; heightfield 19x8 cells of 6.01 m, elevation 6.94..23.98 m |
| Anime_Cumulus_Clouds | decor | none (visual only) | 0 | 6800 triangles |
| Barn_Swallows | decor | none (visual only) | 0 | 96 triangles |

To override a decision, add a custom property on the object in Blender: `mj_collision` (auto/none/box/sphere/cylinder/hull/decompose/heightfield), `mj_dynamic`, `mj_mass`, `mj_friction`.
