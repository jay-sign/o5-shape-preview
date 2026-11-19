# world.blend -> MuJoCo

blend2mujoco 0.1.1 | quality `fast` | 130.2 s | unit scale 1.0

**24 objects**: 17 static, 0 dynamic, 1 terrain, 6 visual-only. 111 collision geoms from 17 unique shapes. 17 materials, 1 lights, 1 cameras.

## Validation
Result: **PASS**

- Collision surface vs original: 92.7% of 1600 samples within 0.2 m (mean 0.0486 m, p95 0.3403 m, max 5.4027 m)
- Collision missing where the original has surface: 0; extra: 0
- Drop test: 12 spheres (r=0.2 m), 0 fell through, NaN=False, end speed 5.371 m/s

## Objects

| object | role | collision | geoms | notes |
|---|---|---|---|---|
| Terrain_Midsummer_Knoll | terrain | heightfield | 1 | 44402 triangles; heightfield 128x128 cells of 0.79 m, elevation -2.97..4.17 m |
| Hero_Tree_Trunk | static | compound | 19 | 1212 triangles; seconds=28.73 |
| Canopy_Clump_A_Apex | static | box | 1 | 17280 triangles; seconds=0.15 |
| Canopy_Clump_B_MidEast | static | box | 1 | 17280 triangles; seconds=0.13 |
| Canopy_Clump_C_MidWest | static | box | 1 | 17280 triangles; seconds=0.17 |
| Canopy_Clump_D_LowWest | static | box | 1 | 17280 triangles; seconds=0.17 |
| Canopy_Clump_E_LowEast | static | box | 1 | 17280 triangles; seconds=0.17 |
| Canopy_Clump_F_BackNorth | static | box | 1 | 17280 triangles; seconds=0.16 |
| Canopy_Clump_G_FrontSouth | static | box | 1 | 17280 triangles; seconds=0.13 |
| Flora_Turf_Field | static | compound | 0 | 220344 triangles; seconds=35.12 |
| Flora_Tall_Fescue | static | compound | 0 | 54774 triangles; seconds=20.09 |
| Flora_Flower_Stems | decor | none (visual only) | 0 | 4194 triangles |
| Flora_Scarlet_Poppies | decor | none (visual only) | 0 | 7552 triangles |
| Flora_Poppy_Centers | decor | none (visual only) | 0 | 5664 triangles |
| Flora_Golden_Dandelions | static | hull | 1 | 8700 triangles; seconds=0.19 |
| Flora_Seed_Clocks | static | hull | 1 | 3424 triangles; seconds=0.14 |
| Flora_Clover_Leaves | decor | none (visual only) | 0 | 2544 triangles |
| Flora_Clover_Blooms | decor | none (visual only) | 0 | 3392 triangles |
| Rock_RootAnchor_Boulder | static | hull | 1 | 320 triangles; seconds=0.09 |
| Prop_Weathered_Bench | static | compound | 15 | 180 triangles; seconds=0.37 |
| Prop_Straw_Boater_Hat | static | compound | 2 | 216 triangles; seconds=0.13 |
| Prop_Crimson_Ribbon | static | compound | 2 | 62 triangles; seconds=0.18 |
| Sky_Anime_Cumulus_Tower | decor | none (visual only) | 0 | 42240 triangles |
| Env_Drifting_Pollen_Motes | static | compound | 62 | 2200 triangles; seconds=2.91 |

To override a decision, add a custom property on the object in Blender: `mj_collision` (auto/none/box/sphere/cylinder/hull/decompose/heightfield), `mj_dynamic`, `mj_mass`, `mj_friction`.
