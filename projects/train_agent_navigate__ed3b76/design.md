# Environment Design Document: Caelum's Divide
**Stratified Highland Escarpment & Glacial Cirque Basin**

---

## 1. Executive Summary & High Concept

*Caelum's Divide* is an expansive, photorealistic outdoor highland environment set across an ancient, tectonically uplifted plateau and deep glacial cirque basin. Designed to AAA cinematic and production standards, the scene captures the rugged grandeur of subalpine wilderness subjected to millions of years of tectonic tilting, hydraulic incision, and cryogenic frost-shattering.

The visual hook centers on a breathtaking composition: from a rugged, fractured limestone-granite promontory in the foreground, the terrain drops precipitously into a vast amphitheater basin carpeted in dynamic talus aprons, braided dry river washes, and wind-sculpted krummholz conifers. Across the canyon, massive stratified cliff buttresses catch low-angle golden-hour sunlight, casting dramatic kilometer-long shadows across the basin floor, where a thermal inversion mist deck creates luminous forward-scattering crepuscular light shafts.

### Core Creative Decisions
* **Unified Tectonic Stratification:** Rather than generic, isotropic noise-displaced hills, the entire landscape adheres to a unified $12^\circ$ SSW tectonic bedding dip vector. Cliffs, boulders, and terrain share continuous sediment strata lines, establishing genuine geological authenticity.
* **Kinematically Sorted Rock Systems:** Rocks are not uniformly scattered. Scree and talus aprons rest precisely at the critical physical angle of repose ($34^\circ$), with fine gravel near the headwalls and massive fallen capstones rolling deep into the canyon floor.
* **3-Tier Seam Gasketing:** To bridge procedurally generated terrain and instanced cliff meshes seamlessly, a multi-tier contact gasket utilizes Ambient Occlusion silt darkening, roughness gradient shifts, and procedural micro-gravel skirts.
* **Rigorous Optical Geometry:** Hyperfocal calibration at a $32\text{mm}$ focal length, $f/9.0$ aperture, and $-3.5^\circ$ downward pitch guarantees razor-sharp depth from foreground trail stones ($1.9\text{m}$) to distant mountain horns ($10\text{km}+$).

---

## 2. Spatial Layout & Macro Topography

```
+-------------------------------------------------------------------------+
| [Zone 5] Distant Horns & Jagged Alpine Ridges (2,800m - 3,400m)         |
|         Snow patches, extreme atmospheric haze, rim-lit horizons         |
+-------------------------------------------------------------------------+
                                   \
   [Zone 2] Stratified Cliff Buttresses (2,180m - 2,420m)                  |
   Sheer 200m vertical drop, 12° SSW bedding dip, deep fissure chasms     |
                                   \
+-------------------------------------------------------------------------+
| [Zone 3] Kinematic Talus Aprons (2,050m - 2,240m)                       |
|         Scree chutes resting at 34° angle of repose                     |
+-------------------------------------------------------------------------+
                                   |
+-------------------------------------------------------------------------+
| [Zone 4] Cirque Basin Floor & Braided Wash (1,980m - 2,050m)            |
|         Thermal inversion mist deck, braided alluvial gravels, megaliths |
+-------------------------------------------------------------------------+
                                   ^
               [Zone 1] FOREGROUND PROMONTORY (2,420m - 2,460m)
               Camera Station, 0.7m Trail Cairn, Weathered Juniper,
               Deflation Pavement, Fractured Bedrock Shelf
```

### Elevation Zones & Topographical Hierarchy

| Zone | Feature | Elevation Range | Slope / Angle | Primary Surfaces / Features |
| :--- | :--- | :--- | :--- | :--- |
| **Zone 1** | **Foreground Promontory Shelf** | $2,420\text{m} - 2,460\text{m}$ | $2^\circ - 14^\circ$ (gentle) | Frost-wedged slab bedrock, wind-deflated grus, low alpine cushion turf, stone trail cairn ($0.7\text{m}$ height). |
| **Zone 2** | **Stratified Cliff Buttresses & Fault Scarps** | $2,180\text{m} - 2,420\text{m}$ | $75^\circ - 90^\circ$ (vertical) | Tectonically dipping limestone/sandstone strata ($12^\circ$ SSW), deep vertical freeze-thaw expansion joints, hanging alcoves. |
| **Zone 3** | **Kinematic Talus Aprons & Scree Chutes** | $2,050\text{m} - 2,240\text{m}$ | $32^\circ - 36^\circ$ ($34^\circ$ mean) | Gravity-sorted loose angular rock fragments ($10\text{cm} - 45\text{cm}$), runout chutes channeling between buttress pillars. |
| **Zone 4** | **Cirque Basin Floor & Alluvial Wash** | $1,980\text{m} - 2,050\text{m}$ | $1^\circ - 6^\circ$ (flat/undulating) | Ephemeral dry braided stream channels, fine silt, capillary moisture beds, low inversion fog deck, run-out megalith boulders ($2\text{m}-4\text{m}$). |
| **Zone 5** | **Distant Tectonic Ridges & Horns** | $2,800\text{m} - 3,400\text{m}$ | $45^\circ - 70^\circ$ (steep) | Glacially sculpted arêtes, horns, cirque headwalls, lingering nivation hollow snowfields, heavy atmospheric perspective. |

### Geological Mechanics
* **Tectonic Dip Vector:** $\vec{D} = (\cos(200^\circ)\cos(12^\circ), \sin(200^\circ)\cos(12^\circ), -\sin(12^\circ))$. This vector dictates the angle of sedimentary banding across both the procedural terrain heightfield and all placed cliff meshes.
* **Orthogonal Jointing:** Two dominant joint sets cut perpendicular to the bedding planes:
  * Set 1: Vertical strikes trending $020^\circ$ (NNE-SSW) forming main cliff faces and cleavage scarps.
  * Set 2: Cross-joints trending $110^\circ$ (ESE-WNW) responsible for talus couloirs and scree chutes.

---

## 3. Camera, Composition & Optical Calibration

The camera framing is designed as a cinematic establishing wide shot that leads the viewer's eye along a spiraling visual journey from immediate tactile foreground micro-details to vast geological horizons.

```
+-------------------------------------------------------------------------+
| [30% Sky & Horns] Distant alpine horns silhouette, pale golden sky     |
|                   Warm rim-lit ridge contours                           |
|-------------------------------------------------------------------------|
| [40% Midground]   Sunlit cliff buttress (Right Third Key)               |
|                   Inversion mist deck in basin (Left/Center)            |
|                   Deep cast shadows crossing valley wash               |
|-------------------------------------------------------------------------|
| [30% Foreground]  Fractured bedrock shelf, trail cairn (Left Third)     |
|                   Wind-sheared juniper branch pointing into canyon      |
+-------------------------------------------------------------------------+
```

### Optical Parameters
* **Sensor Size:** Full Frame ($36.0\text{mm} \times 24.0\text{mm}$).
* **Focal Length:** $32\text{mm}$ (Moderate wide-angle, horizontal FOV $\approx 65.5^\circ$). Avoids ultra-wide fisheye barrel distortion while delivering immersive peripheral expanse.
* **Camera Position:**
  * Coordinates: $X = -12.4\text{m}$, $Y = -34.8\text{m}$, $Z = 2,421.65\text{m}$ (Placed on the Zone 1 promontory shelf).
  * Eye Height: $1.65\text{m}$ above the local ground surface mesh.
* **Camera Orientation:**
  * Pitch: $-3.5^\circ$ (slight downward tilt to balance foreground rocky shelf with distant sky).
  * Yaw: $032^\circ$ (aimed North-Northeast toward the sunlit cliff wall and distant horns).
  * Roll: $0.0^\circ$ (strictly level horizon to emphasize stability and monumental scale).
* **Depth of Field Calibration:**
  * Aperture: $f/9.0$ (Deep cinematic depth of field with realistic aperture diffraction limits).
  * Focus Distance: $3.80\text{m}$ (Hyperfocal distance).
  * Near Sharpness Limit: $1.90\text{m}$ (Foreground trail stones and cairn base are tack-sharp).
  * Far Sharpness Limit: $\infty$ (Distant peaks at $10\text{km}$ remain optically crisp, softened only by atmospheric scattering).
* **Frame Allocation:**
  * **Top 30%:** Atmospheric sky, warm sunlit high cirrus, distant jagged alpine arêtes.
  * **Middle 40%:** Monumental stratified cliffs, mist-veiled cirque basin, light shafts.
  * **Bottom 30%:** Fractured foreground rock shelf, trail cairn, loose scree, hardy alpine bunchgrass.

---

## 4. Surface Materials & Shader Architecture

The material system relies on physically calibrated textures blended through vertex attributes, slope angles, and world-space procedural vectors.

### Material Palette & Specification

| Material Token | Real-world Analogue | Base Color / Albedo | Roughness | Normal / Bump Behavior | Distribution Logic |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `stone` | Sandstone / Dolomite Bedrock | Warm ochre to pale buff (`#8D7860` to `#A89980`) with fine mineral banding | $0.62 - 0.88$ | Layered horizontal micro-ridges ($12^\circ$ tilt), fine granular pitting | Vertical cliffs, exposed structural ribs, large fractured capstones. |
| `stone_grey` | Weathered Granite / Diorite | Neutral cool grey with feldspar specks (`#585856` to `#6E6D68`) | $0.55 - 0.75$ | High-frequency crystalline fracture chips, sharp planar facets | Frost-shattered scree, talus fields, shaded cliff overhangs, cairn stones. |
| `dirt` | Alpine Silt & Decomposed Granite | Dark umber to dry dusty brown (`#4A3B2C` to `#635342`) | $0.85 - 0.95$ | Low-frequency earth clods, trampled trail depressions | Soil pockets, crevices between rocks, deflation hollows, footpath tread. |
| `sand` | Alluvial Wash Sediments | Pale buff-tan (`#9E8C72`) with fine sorting | $0.70 - 0.85$ | Fine hydraulic ripples, dried micro-mud cracks in basin | Canyon dry wash beds, braided run-off ribbons, base of scree aprons. |
| `grass` | Subalpine Tufted Bunchgrass | Desaturated golden-olive (`#5B613A` to `#7A6A32`) | $0.45 - 0.60$ | Fiber anisotropic sheen, translucent subsurface scattering | Sheltered lee pockets, slope $<25^\circ$, elevation $<2,350\text{m}$, crevice tufts. |
| `wood` | Wind-Bleached Juniper Post | Pale driftwood silver-grey (`#8A8985`) with dark interior splits | $0.78 - 0.92$ | Deep longitudinal weather grooves, splintered grain | Trail cairn apex marker post, dead krummholz branches. |
| `water` | Ephemeral Wash Pool / Capillary Seep | Transmissive clear with sky-reflection tint (`#1B262C`) | $0.05 - 0.12$ | Subtle micro-current normal perturbation | Low depressions in basin floor, damp sand fringe ($5\text{cm}$ halo). |

```
                       WORLD-SPACE SHADER LOGIC
                       
      World Z Normal Dot Product                 Slope Angle Threshold
             |                                              |
      [Top-Facing Surfaces]                         [Vertical Faces]
             |                                              |
     +-------+-------+                              +-------+-------+
     |               |                              |               |
Slope < 22°     Slope 22°-35°                   Slope > 48°    Slope 35°-48°
     |               |                              |               |
 Alpine Silt/    Talus Scree/                   Sheer Rock/    Exposed Crags/
 Bunchgrass      Coarse Grus                    Stone Grey     Stone Bedrock
     |               |                              |               |
     +-------+-------+                              +-------+-------+
             \                                              /
              \-------- World Bedding Vector -------------/
                           (12° SSW Dip)
```

### Unified World-Space Bedding Normal Shader
To eliminate texture stretching and disconnects between modular cliff meshes and procedural terrain, all rock surfaces evaluate a world-space procedural triplanar coordinate system modulated by the geological dip vector:
$$\vec{P}_{\text{geol}} = \mathbf{R}_{\text{dip}}(12^\circ, \text{SSW}) \cdot \vec{P}_{\text{world}}$$
* **Stratification Frequencies:**
  * Macro-bands ($1.5\text{m} - 3.0\text{m}$ thickness): Alternating warm sandstone buff and darker manganese-stained grey dolomite.
  * Meso-laminae ($5\text{cm} - 15\text{cm}$ thickness): High-frequency chisel lines driving displacement and roughness variations.
  * Chert nodules and mineral inclusions: Subtle dark protruding nodules distributed along discrete bedding planes.

### 3-Tier Contact Seam Gasketing Architecture
When intersecting modular cliff meshes with the base terrain mesh, unsightly hard polygon edges are eliminated through a three-stage contact gasket:
1. **Tier 1 (Ambient Occlusion & Silt Darkening):** A shader-level vertex/mesh ambient occlusion node calculates proximity within $0.0\text{m} - 0.45\text{m}$ of intersections, multiplying base color by $0.62$ and elevating roughness to $0.95$ to simulate damp, wind-blown organic silt pooling in crevices.
2. **Tier 2 (Roughness & Bump Masking):** At the contact interface, a procedural Voronoi noise texture overrides normal map directionality, breaking up specular edge highlights that reveal polygonal seams.
3. **Tier 3 (Procedural Micro-Gravel Gasket Skirt):** A Geometry Nodes raycast scatter spawns dense micro-gravel ($2\text{cm} - 8\text{cm}$ angular pebbles) along the intersection line with a density of $120\text{ stones/m}^2$, mechanically covering any residual geometry penetration.

---

## 5. Kinematic Rock & Boulder Distribution

Rock distribution strictly respects gravitational kinematics, weathering source zones, and physical angles of repose.

```
       CLIFF HEADWALL (Zone 2)
       [Freeze-thaw detachment: frost wedging along 110° cross-joints]
                |
                v
       TALUS CONE APEX (36° - 38° slope)
       [High kinetic energy: continuous sliding of angular scree]
                |
                v
       MAIN TALUS SLOPE (Zone 3) [Angle of Repose: 34°]
       [Mid-sized scree 10cm - 35cm, interlocking angular facets]
                |
                v
       TALUS APRON BASE / WASH (Zone 4) [Slope 5° - 15°]
       [Run-out megaliths: 2.0m - 4.5m boulders rolling to rest]
```

### Rock Size Classifications

| Class | Type | Diameter Range | Geometry Nodes Generation / Call | Placement Logic |
| :--- | :--- | :--- | :--- | :--- |
| **Class A** | Megaliths & Fallen Capstones | $2.5\text{m} - 4.5\text{m}$ | `rockgen.rock(size=3.5, slice_strength=3.8, cut_radius=2.5, material='stone')` | Exclusively in Zone 4 canyon floor at the foot of scree chutes; individual fallen blocks resting on gentle slopes ($<12^\circ$). |
| **Class B** | Angular Mid-Boulders | $0.8\text{m} - 2.0\text{m}$ | `rockgen.rock(size=1.4, slice_strength=3.0, cut_radius=1.8, material='stone_grey')` | Embedded into talus skirts, foreground promontory clusters, trail boundaries. |
| **Class C** | Talus Scree & Shist Flakes | $0.10\text{m} - 0.45\text{m}$ | Poisson-scattered field via `rockgen` on $30^\circ - 38^\circ$ slopes | Dense overlapping blankets ($8 - 25\text{ stones/m}^2$) forming scree couloirs. |
| **Class D** | Grus & Micro-Pebbles | $0.01\text{m} - 0.08\text{m}$ | Procedural instancing along seam gaskets, trail edges, wash ribbons | High-density contact fill ($60 - 150\text{ pebbles/m}^2$) in silt beds and rock margins. |

### Physical Scattering Constraints
* **Slope Gating ($34^\circ$ Rule):** Loose Class C scree cannot stably adhere to slopes $>42^\circ$ (which remain scoured bedrock) or slopes $<20^\circ$ (where rocks disperse into isolated floaters). Scree density peaks at exactly $34.0^\circ \pm 2.5^\circ$.
* **Deflation Pavement on Promontory:** The flat foreground shelf (Zone 1) features a classic wind-deflation lag pavement: fine silt has been winnowed away by prevailing mountain winds, leaving a locked mosaic of embedded flat Class C and D stones.
* **Frost-Shatter Wedging Clones:** Several Class B boulders in the foreground display "in-situ split" storytelling—a single $1.8\text{m}$ boulder fractured cleanly into two matching pieces separated by a $6\text{cm}$ frost-ice fissure with dirt and saxicolous lichen in the crack.

---

## 6. Vegetation, Flora & Ecological Zonation

All flora conforms to the harsh alpine/subalpine transition zone (elevation $2,000\text{m} - 2,450\text{m}$), characterized by short growing seasons, heavy wind shear, and moisture scarcity.

```
+-------------------------------------------------------------------------+
| ZONE 1 (2,420m - 2,460m): Wind-Scoured Alpine Tundra                    |
| - Prostrate Dwarf Juniper (Krummholz cushion, height < 0.4m)            |
| - Silene acaulis (Moss campion cushion pads)                            |
| - Dry bunchgrass tufts (Festuca) emerging from rock crevices            |
+-------------------------------------------------------------------------+
                                   |
+-------------------------------------------------------------------------+
| ZONE 2 & 3 (2,050m - 2,420m): Extreme Cliff & Talus Chutes             |
| - Saxicolous Lichens: Xanthoria elegans (orange), Rhizocarpon (green)   |
| - Crevice-rooted Ferns & alpine saxifrage in sheltered fissures         |
| - Scree slopes are 92% devoid of vascular plants (active shifting)      |
+-------------------------------------------------------------------------+
                                   |
+-------------------------------------------------------------------------+
| ZONE 4 (1,980m - 2,050m): Protected Basin & Alluvial Margins           |
| - Albero Subalpine Conifers (Pinus mugo / Abies lasiocarpa)             |
|   Stunted, multi-stem, flag-form crowns shaped by down-valley wind      |
| - Dwarf mountain willow scrub (height 0.8m - 1.2m) along dry wash      |
+-------------------------------------------------------------------------+
```

### Vegetation Parameters & Generator Calls

#### 1. Basin Conifers (Krummholz & Flagged Pines)
* **Generator Call:** `albero_api.create_tree(name='AlpineConifer', height=4.2, preset='Tree_01', parameters={'trunk_twist': 1.8, 'branch_droop': 0.65, 'foliage_density': 0.85, 'wind_influence': 0.75}, bark_material='bark', leaf_material='leaf')`
* **Morphology:** Height restricted to $3.5\text{m} - 5.5\text{m}$. Trunks show pronounced basal sweep (sabering) from snow creep, with foliage flagged predominantly to the East (away from dominant westerly storm winds).
* **Placement:** Clustered exclusively in the sheltered depressions of Zone 4 and leeward alcoves at the base of Zone 2 buttresses.

#### 2. Subalpine Dwarf Shrubs & Alpine Heath
* **Generator Call:** `stgtree.bush(**{'leaves_block.scale': 0.75, 'stem_density': 1.6, 'radius': 0.6})` with material set to desaturated olive-green.
* **Morphology:** Dense, low-profile cushion mounds hugging bedrock fissures to escape wind dessication.

#### 3. Saxicolous Lichen Colonies (Surface Detailing)
* **Species 1:** *Xanthoria elegans* (Vibrant burnt-orange crustose lichen). Appears on high-sun, exposed stable boulder facets and cliff crests.
* **Species 2:** *Rhizocarpon geographicum* (Map lichen, chartreuse-yellow with black borders). Appears in shaded, moisture-retentive cavities and north-facing rock clefts.
* **Implementation:** Triplanar shader overlay masked by rock age/stability vertex weights and Ambient Occlusion cavity inversions.

---

## 7. Environmental Storytelling & Human-Scale Anchors

To ground the vast, inhuman scale of the mountain landscape and provide emotional resonance, subtle storytelling details communicate the presence of wilderness travel and geological history.

```
         TRAIL CAIRN & WAYMARKER DETAIL (Zone 1 Foreground)
         
                     /\
                    /  \  <- Split weathered juniper post (0.95m total)
                   / || \    Bleached wood grain, pointed into canyon
                  |  ||  |
                 /   ||   \
             +--+----+----+--+ <- Keystone capstone (flat 35cm slate)
            /   |    ||   |   \
           +----+----+----+----+ <- Carefully stacked angular granite slabs
          /  Xanthoria Lichen   \   (Dry-stone construction, 0.70m height)
         +------+--------+-------+
        /   Interlocking base    \
       +--------------------------+
       //////////////////////////// <- Deflation grus & embedded pebbles
```

### Storytelling Elements
1. **The High Pass Trail Cairn (Foreground Left Anchor):**
   * Located at $X = -10.8\text{m}$, $Y = -32.5\text{m}$, $Z = 2,421.7\text{m}$ (within the immediate left-third foreground).
   * **Structure:** A conical dry-stone trail marker constructed from 14 individual flat-fractured Class C stones ($25\text{cm} - 45\text{cm}$ width). Stands $0.70\text{m}$ tall with a base diameter of $0.85\text{m}$.
   * **Waymarker Post:** An ancient, split branch of subalpine juniper (`wood`) driven through the center core, protruding $25\text{cm}$ above the capstone, bleached silver-grey with visible wind-scoured grain, pointing Northeast down toward the cirque descent route.
   * **Lichen Growth:** Old crustose lichen spans across stone seams on the southern face, indicating the cairn has stood undisturbed for decades.
2. **The Faint Alpine Footpath:**
   * A subtle, $40\text{cm}$-wide single-track path scuffed into the deflation pavement, characterized by slightly reduced rock density, compacted dark dirt (`dirt`), and fragmented gravel.
   * The path winds from behind the camera position, passes immediately to the right of the cairn, and disappears down a narrow notch at the escarpment edge.
3. **Cryogenic Frost Wedge Fracture:**
   * Just $4.2\text{m}$ from the camera station on the right side, a $1.9\text{m}$ granite boulder has been split in two by ice expansion. The two halves match identically along a jagged cleavage plane, separated by an $8\text{cm}$ gap filled with blown silt and a solitary blooming alpine campion.
4. **Alluvial Dry Wash Braiding:**
   * In the basin floor $400\text{m}$ below, interconnected ribbons of fine sand and gravel illustrate intermittent flash-flood and snowmelt drainage, with small stranded driftwood debris snared against the upstream faces of Class A megaliths.

---

## 8. Atmosphere, Lighting & Sky Setup

The lighting scheme is configured around the **Golden Hour Transition**, creating a powerful emotional mood, highlighting rugged surface topography through glancing cross-light, and establishing dramatic aerial depth.

```
                                      SUN POSITION
                             Azimuth: 215° (South-Southwest)
                             Elevation: 21.5° (Low raking angle)
                                        \
                                         \  Direct Golden Key Light (~3200K)
                                          \  Warm specular highlights on crags
                                           v
+-------------------------------------------------------------------------+
| SKY DOME: Warm golden horizon (SSW) transitioning to deep cobalt zenith |
+-------------------------------------------------------------------------+
       |                                          |
       | Cold Skylight Fill (~8500K)              | Volumetric Shafts (Mie g=0.68)
       v                                          v
[Shadowed Northern Faces]               [SUNLIT BUTTRESSES (Zone 2)]
Cool violet-blue ambient bounce         Blazing ochre-gold rim light
Dark tone value, deep form read         High contrast, micro-texture pop
       |                                          |
       +--------------------+---------------------+
                            |
                            v
+-------------------------------------------------------------------------+
| THERMAL INVERSION MIST LAYER (Cirque Basin: 1,980m - 2,120m)             |
| Dense forward-scattering volume, god rays penetrating cliff notches     |
+-------------------------------------------------------------------------+
```

### Lighting Parameters & Rigging
* **Lighting Preset:** `golden_hour` with customized sun azimuth and elevation.
* **Sun Direction Vector:**
  * Azimuth: $215.0^\circ$ (South-Southwest, providing raking cross-light on the main north-facing cliffs).
  * Solar Elevation: $21.5^\circ$ above the astronomical horizon.
* **Key Sun Light:**
  * Irradiance: $65,000\text{ Lux}$ (warm golden sunlight, color temperature $\approx 3,250\text{K}$, RGB: `[1.00, 0.78, 0.54]`).
  * Sun Angle (Softness): $1.2^\circ$ (slightly expanded solar disc yielding crisp but physically natural contact shadow falloff).
* **Sky Hemisphere / Ambient Fill:**
  * HDRI / Sky Texture: Clear alpine sky with warm horizon haze and deep cyan-cobalt zenith ($\approx 8,500\text{K}$, RGB: `[0.45, 0.62, 0.95]`).
  * Shadow Areas: Deep, clean ambient fill preventing shadows from collapsing into total black, accentuating cool blue/warm gold color harmony.
* **Basin Thermal Inversion Volume (Mist Deck):**
  * **Mesh Container:** A bounded box geometry spanning $X \in [-1200\text{m}, +1200\text{m}]$, $Y \in [-800\text{m}, +1600\text{m}]$, $Z \in [1,980\text{m}, 2,130\text{m}]$.
  * **Material / Modifier:** Principled Volume using displaced noise density via `cloud_generator` logic.
  * **Density:** Base density $\rho = 0.012\text{ m}^{-1}$ with an exponential height falloff $\exp(-z / 45\text{m})$.
  * **Scattering Asymmetry (Henyey-Greenstein $g$):** $0.68$ (Strong forward Mie scattering). When looking toward the canyon floor, sunlight piercing cliff notches creates dramatic, cinematic crepuscular rays (god rays).
  * **Volume Albedo:** Clean water droplet white-silver (`#F2F5F8`).

---

## 9. Technical Implementation Plan & Performance Budget

### Step-by-Step Production Workflow

```
[Phase 1: Foundation]
  1. Initialize scene units (Metric, 1 Unit = 1.0 Meter).
  2. Call `terrain_generator.create_terrain_object(...)` to create 2.5km x 2.5km base terrain.
  3. Carve the escarpment drop and cirque amphitheater using displaced heightfield noise.

[Phase 2: Stratified Cliffs & Geometry]
  4. Instance high-resolution stratified cliff buttresses along Zone 2 scarps.
  5. Align cliff normal displacement vectors to the 12° SSW tectonic dip.
  6. Apply 3-tier contact gasket shader to cliff-terrain intersection boundaries.

[Phase 3: Kinematic Rock Scatter]
  7. Generate Class A, B, and C procedural rocks using `rockgen.rock(...)`.
  8. Deploy Geometry Nodes scattering system with slope, altitude, and proximity masks.
  9. Assemble the Zone 1 foreground trail cairn and split boulder props.

[Phase 4: Vegetation & Detailing]
  10. Generate alpine flagged conifers in Zone 4 basin using `albero_api.create_tree(...)`.
  11. Scatter dwarf krummholz shrubs and bunchgrass clumps via `stgtree.bush(...)`.
  12. Project saxicolous lichen textures onto rock crags and static boulders.

[Phase 5: Atmosphere & Camera Framing]
  13. Position camera at X=-12.4m, Y=-34.8m, Z=2421.65m; 32mm prime, f/9.0, pitch -3.5°.
  14. Configure `golden_hour` lighting rig (Azimuth 215°, Elevation 21.5°).
  15. Add bounded inversion fog box over basin with forward Mie scattering (g=0.68).
  16. Deploy high cirrus clouds using `cloud_generator.add_cloud_modifier(...)`.
```

### Resource & Performance Budget

| Category | Budget Limit | Estimated Consumption | Optimization Strategy |
| :--- | :--- | :--- | :--- |
| **Geometry (Total Polygons)** | $\le 4,500,000$ | $\approx 2,850,000$ tris | Procedural instancing for all rocks and foliage; base terrain quad-reduced outside camera frustum. |
| **VRAM Footprint** | $\le 6.0\text{ GB}$ | $\approx 1.75\text{ GB}$ | Shared procedural triplanar materials; 4K textures limited to foreground promontory assets. |
| **Viewport Performance** | $\ge 30\text{ FPS}$ | $45 - 55\text{ FPS}$ (Solid / Material) | Camera frustum culling on Geometry Nodes scatter; bounding box proxy display for distant trees. |
| **Cycles Render Time (4K)** | $\le 120\text{ s}$ | $\approx 65\text{ s}$ (RTX 4090 / 256 samples + OIDN) | Adaptive sampling threshold $0.015$; bounded volume container avoids full-world volume traversal. |

---

## 10. Anticipated Production Issues & Hardening Strategies

### 1. Seam Intersection Artifacts Between Cliff Meshes and Terrain
* **Risk:** Hard polygonal clipping lines where modular rock cliffs penetrate the terrain heightfield ruin the illusion of solid monolithic rock.
* **Hardening Strategy:**
  * Implement the 3-tier gasket defined in Section 4.
  * Use a Geometry Nodes proximity raycast that extrudes a $30\text{cm}$ blending skirt along cliff bases, projecting terrain UVs and normals onto the skirt mesh.
  * Scatter high-density Class D gravel ($2\text{cm} - 8\text{cm}$) precisely along the vertex group intersection boundary.

### 2. Volumetric Noise & Render Times in Deep Basin Shadows
* **Risk:** Large-scale participating media (inversion fog) can introduce severe fireflies and slow down render convergence in deeply shadowed canyon corners.
* **Hardening Strategy:**
  * Strictly restrict the volumetric domain to a bounded box covering elevations $1,980\text{m} - 2,130\text{m}$, ensuring camera station (Zone 1 at $2,421\text{m}$) remains outside the volume volume boundary.
  * Set Volume Step Rate to $1.0$ and Max Steps to $256$.
  * Use OpenImageDenoise (OIDN) with Prefilter set to *Accurate* and albedo/normal auxiliary passes.

### 3. Slope-Dependent Rock Scattering Leaking Onto Flat Paths
* **Risk:** Procedural rock scattering placing unnatural loose boulders across the walking path or perched precariously on vertical cliff walls.
* **Hardening Strategy:**
  * Gate rock scattering through a compound Geometry Nodes selection mask:
    $$\text{Selection} = (\text{Slope} \ge 28^\circ) \land (\text{Slope} \le 40^\circ) \land (\text{VertexGroup}_{\text{path}} < 0.05) \land (\text{Z} \le 2,380\text{m})$$
  * A dedicated manual vertex-color mask (`path_exclusion`) guarantees that the foreground trail and cairn zone remain clear of impassable boulder clutter.

### 4. glTF / Real-Time Export Constraints
* **Risk:** Advanced Blender procedural shaders (world-space triplanar bedding vectors, volumetric inversion decks) do not survive standard glTF/USD export intact.
* **Hardening Strategy:**
  * Provide bake workflows: bake macro-strata and contact ambient occlusion directly into 4K albedo, roughness, and normal maps for the base terrain and primary cliff buttresses.
  * Realize all Geometry Nodes instanced rocks and foliage before export using standard LOD hierarchies.
  * Replace volumetric container with a series of layered semi-transparent mist alpha cards for real-time raster engines.

---

## 11. Complete Scene Asset Specification

```
================================================================================
MASTER SCENE MANIFEST: CAELUM'S DIVIDE
================================================================================
[CAMERAS]
  - MainCinematicCamera: 32mm prime, f/9.0, Pos: (-12.4, -34.8, 2421.65), Rot: (86.5°, 0.0°, 32.0°)

[LIGHTING]
  - SunLight_GoldenHour: Sun type, Strength: 65,000 Lux, Angle: 1.2°, Rot: (21.5° elev, 215.0° azim), Color: (1.00, 0.78, 0.54)
  - SkyEnvironment_Alpine: Nishita / HDRI, Strength: 1.0, Color Temp: 8500K

[TERRAIN & STRUCTURES]
  - BaseTerrain_Mesh: 2500m x 2500m, Height range: 1980m - 2460m (terrain generator)
  - CliffButtress_Set_01-06: Modular stratified limestone pillars, 12° SSW dip alignment
  - BasinWash_Mesh: Braided alluvial plane with capillary moisture and dry mud ribs

[PROPS & STORYTELLING]
  - TrailCairn_Master: 14 dry-stacked granite slabs, 0.70m height, lichen-encrusted
  - JuniperWaymarker_Post: Bleached split branch, 0.95m length, pointing 032°
  - FrostSplit_Megalith_Pair: 1.9m split boulder with 8cm cryogenic fissure

[INSTANCED SCATTERS (Geometry Nodes)]
  - Scatter_TalusScree: Class C rocks, 30°-38° slopes, density: 18/m²
  - Scatter_BasinMegaliths: Class A boulders, canyon floor, density: 0.02/m²
  - Scatter_MicroGravelGasket: Class D stones, cliff contact seams, density: 120/m²
  - Scatter_AlpinePines: Albero Tree_01 presets, flagged krummholz morphology, basin only
  - Scatter_CushionTurf: Dwarf heath & bunchgrass patches, crevices & sheltered turf

[ATMOSPHERE]
  - Volume_InversionMist: Bounded box (Z: 1980m-2130m), Density: 0.012, Mie g: 0.68
  - Cloud_HighCirrus: Displaced volumetric cloud deck, altitude 3800m
================================================================================
```
