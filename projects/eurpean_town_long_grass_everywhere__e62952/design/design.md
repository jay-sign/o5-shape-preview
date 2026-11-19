# DESIGN PLAN: European Anime Town with Lush Long Grass

## 1. Macro Silhouette & Scale

### Spatial Layout & Bounding Volume
- **Target Scene Bounding Box:** 140m (X) x 140m (Y) x 35m (Z).
- **Core Village Footprint:** 80m x 80m centered around a winding river valley and cobblestone plaza.
- **Topographical Hierarchy:**
  - **River Channel:** Bisects the village from North-West (-60m, 40m) to South-East (50m, -50m), width 8m-12m, depth 2.5m below village grade.
  - **Central Cobblestone Plaza:** Positioned at (0, -10m, 0m), dimensions 25m x 20m, surrounding the landmark clock tower.
  - **Elevated Terraces:** Western bank (+4m elevation) and Eastern slope (+8m elevation), connected via terraced stone steps and retaining walls.
  - **Background Hills:** Rolling perimeter terrain rising to +18m elevation, encircling the town to frame camera view angles.

### Architectural Silhouette & Landmark Distribution
- **Central Landmark — Clock Tower / Town Hall (Building 01):**
  - Position: (5m, -5m, 0m). Height: 24m.
  - Geometry Structure: 3-tiered vertical progression. Base tier (6m x 6m x 7m) rustic heavy stone ashlar; middle tier (4.8m x 4.8m x 8m) white stucco with dark timber framing and balcony gallery; top clock tier (4m x 4m x 4m) housing 4 illuminated brass clock dials; crowned by an 8-sided copper-green steep spire with weather vane (5m height).
- **Townhouse 02 — The Riverside Watermill & Bakery:**
  - Position: (-18m, 12m, -1m). Height: 12m.
  - Features: Attached 4.5m diameter wooden water wheel submerged in river stream; stone base; half-timber upper story with overhanging corbels; 55° pitch terracotta roof with dual gable dormers.
- **Townhouse 03 — The Grand Alpine Tavern:**
  - Position: (18m, 10m, 3m). Height: 15m.
  - Features: L-shaped footprint (12m x 10m); timber balconies with carved balusters; dual stone chimneys emitting stylized smoke spheres; slate roof with steep dormer windows and flower boxes on every window sill.
- **Townhouse 04 — The Hillside Merchant Shop:**
  - Position: (-22m, -18m, 4m). Height: 11m.
  - Features: Bay windows extending over street level; canvas awning shop front; curved terracotta roof tiles with steep decorative gables.
- **Townhouse 05 & 06 — Residential Cottages:**
  - Position 05: (22m, -22m, 2m); Position 06: (35m, 5m, 6m). Height: 8.5m - 9.5m.
  - Features: Asymmetrical rooflines, cozy wood-shingle dormers, climbing ivy vines, attached wood sheds.

---

## 2. Micro-Component Breakdown

### A. Environment & Vegetation Systems
- **Long Grass Engine (Procedural Density & Variograms):**
  - **Blade Cluster Alpha (Tall Swaying Field Grass):** Height 1.4m - 1.8m, blade width 0.04m base taper to 0.002m tip, 5-segment quadratic curve arching with wind vector bias. Density: 120 blades/m².
  - **Blade Cluster Beta (Plaza & Path Encroachment Grass):** Height 0.4m - 0.7m, stiff upright blades growing in crack clusters along cobblestones and stone walls.
  - **Blade Cluster Gamma (Wildflower Field Tufts):** Height 0.8m - 1.2m mixed with procedural flowers (daisies with white petals/yellow centers, purple lavender spikes, red poppy caps).
- **Trees & Shrubs (Anime Stylized):**
  - **Cloud Foliage Trees (x5 scattered on hills):** Stylized volumetric sphere-cluster canopy tops (4m-6m diameter) with toon-shaded leaf mesh clusters over twisted procedural bark trunks.
  - **Hedge Bushes:** Round blobby shrub clusters hugging house foundations and retaining walls.

### B. Architectural Detailing Inventory
- **Timber Frames (Fachwerk Patterning):**
  - Post sizes: 0.22m x 0.22m square cross-section with subtle edge chamfering (0.015m).
  - Wall patterns: Vertical studs (0.8m spacing), diagonal tension braces (45°), horizontal girt beams, carved oak corbel brackets under floor overhangs (0.4m projection).
- **Windows & Doors:**
  - Windows: 6-pane grid casement frames (0.9m x 1.4m), leaded glass tinting, wooden shutters with iron hinges, window sills with wooden flower planter boxes overflowing with petunias and grass strands.
  - Doors: Heavy arched plank doors (1.2m x 2.3m) with iron ring handles, strap hinges, stone arch surrounds.
- **Roof Infrastructure:**
  - Terracotta S-Tiles: Procedural rows of 0.4m x 0.25m interlocking curved tiles. Red-orange glaze tone with per-tile hue variation (±8%).
  - Slate Shingles: Overlapping flat rectangular slate tiles (0.35m x 0.2m) with chipped anime edge wear.
  - Chimneys & Ridge Caps: Brick/stone masonry chimneys (1.0m x 1.0m x 3.5m) crowned with terracotta flue pots. Curved ridge tiles lining roof peaks.

### C. Props, Infrastructure & Street Furniture
- **Stone Arch River Bridge:**
  - Span: 14m across river at (0m, 15m, 0m). Semi-circular arch vault, rusticated stone voussoirs, carved stone parapet balustrade, integrated wrought-iron lanterns on end piers.
- **Street Furniture:**
  - Wrought-Iron Lampposts: 3.5m tall ornate iron posts with glass lantern cages containing glowing warm emissive light spheres.
  - Market Carts & Barrels: Wooden market carts with spoked wheels (1.2m radius), stacked wine barrels (0.8m height x 0.6m radius), market stalls with striped cloth canopies.
  - Wooden Fencing: Split-rail wood fences along hill paths with rope bindings.

---

## 3. Algorithmic Detailing Strategy

### Terrain & Heightmap Generation
- **Mathematical Function:**
  $$Z(x, y) = \text{Perlin}_{scale=0.02}(x, y) \times 8.0 + \text{Perlin}_{scale=0.08}(x, y) \times 2.0 - \text{RiverTrench}(x, y)$$
- **River Trench Curve Function:**
  $$\text{RiverTrench}(x,y) = \text{Smoothstep}\left(6.0, 0.0, |y - (0.3x + 12 \sin(0.05x))|\right) \times 3.0$$
- **Building Pad Flattening:** Radial falloff masking around building locations to enforce solid horizontal foundations.

### Grass Instancing & Vector Displacement Algorithm
- **Poisson Disk Density Masking:**
  - Density map generated using vertex attribute paint / noise blending: High density (1.0) on raw hillside terrain, medium density (0.6) along path edges and wall bases, low density (0.15) between cobblestone cracks, zero density inside building footprints and river center.
- **Blade Geometry Deformation:**
  - Sine-wave wind offset applied via vertex position along height:
    $$\Delta X = \sin(\text{Time} \times 2.0 + X \cdot 0.5 + Y \cdot 0.5) \times (Z / H)^2 \times 0.25$$

### Parametric Roof Tiling & Timber Framing Generator
- **Timber Grid Solver:** Evaluates rectangular face regions of building facades, creates perimeter frames, subdivides vertically into 1.2m bays, and inserts alternating 'X' and 'K' diagonal bracing beams using BMesh extrusion and matrix rotation.
- **Tile Row Sweep:** Curves roof pitch lines, calculates row step index, offsets each tile by half-width on alternating rows, applies slight random rotation (±2°) for hand-crafted anime charm.

---

## 4. Exhaustive Material Node Blueprints

### Blueprint 1: Anime Grass Material (Toon Gradient & Rim Light)
- **Node Graph Pipeline:**
  - `Geometry (Position Z)` -> `Map Range (0.0 to 1.8 -> 0.0 to 1.0)` -> `ColorRamp [Stop 0: Deep Emerald #1B4D2E, Stop 0.4: Vibrant Meadow Green #4CAF50, Stop 0.8: Lime Yellow #8BC34A, Stop 1.0: Warm Sunlight Gold #CDDC39]`.
  - `Shader-to-RGB / Toon BSDF` -> `ColorRamp (High Contrast Shadow Threshold)` -> `Multiply with Base Color`.
  - `Fresnel (IOR 1.33)` -> `ColorRamp (Sharp edge mask)` -> `Add Light Cyan Rim Light (#E0F7FA)` into final output.

### Blueprint 2: Terracotta Tile Material (Painterly Clay)
- **Node Graph Pipeline:**
  - `Object Info (Random)` -> `ColorRamp [Terracotta Orange #D35400, Burnt Sienna #E67E22, Warm Clay #C0392B]`.
  - `Noise Texture (Scale 45, Detail 4)` -> `ColorRamp (Soft brush streak filter)` -> `Mix Color (Overlay 0.15)`.
  - `Principled BSDF [Roughness 0.75, Subsurface 0.1, Subsurface Color #E74C3C]`.

### Blueprint 3: Anime Timber Frame Wood
- **Node Graph Pipeline:**
  - `Wave Texture (Bands, Scale 12.0, Distortion 2.5, Detail 2)` -> `ColorRamp [Dark Chocolate #3E2723, Warm Mahogany #5D4037, Aged Bark #4E342E]`.
  - `Normal Map (Strength 0.35)` generated from bevel highlights and crevice AO mask.
  - `Principled BSDF [Roughness 0.65, Metallic 0.0]`.

### Blueprint 4: Pastel Stucco Wall Material
- **Node Graph Pipeline:**
  - Base Tint per building (Cream `#FFF8E7`, Warm Pale Ochre `#FBE9E7`, Soft Sky Pastel `#E0F7FA`).
  - `Musgrave/Noise Texture (Scale 85)` -> Subtle brush stroke variance in diffuse roughness.
  - `Ambient Occlusion Node` -> `ColorRamp [Purple-Blue Shadow Tint #3F51B5 to White]` -> `Multiply` onto base wall color to create rich painterly shadow corners.

### Blueprint 5: Cobblestone Path Material
- **Node Graph Pipeline:**
  - `Voronoi Texture (Distance to Edge, Scale 18)` -> `ColorRamp` to isolate dark stone mortar grooves.
  - `Voronoi Texture (Color)` -> `ColorRamp [Slate Grey #607D8B, Warm Sandstone #8D6E63, Mossy Grey #546E7A]`.
  - `Bump Map` generated from Voronoi height output (Strength 0.45).

### Blueprint 6: Stylized Anime Water Shader
- **Node Graph Pipeline:**
  - `Principled BSDF [Base Color #00ACC1 (Teal/Turquoise), Transmission 0.85, Roughness 0.05, IOR 1.333]`.
  - Dual `Wave Textures (Scale 6.0 & 18.0)` scrolling in opposite directions -> Combined into `Normal Map` for animated ripples.
  - `Camera Data (Depth)` / `Object Distance` -> White foam line mask along stone river banks (`ColorRamp` -> `Emission White #FFFFFF`, Strength 2.0).

---

## 7. Lighting & Atmosphere Setup

### Light Rig Configuration
1. **Key Sun Light (Anime Golden Hour / Mid-Morning Sun):**
   - Type: `SUN`, Energy: `4.5`, Color Temperature: `5400K` (Warm Cream Gold `#FFF4E0`).
   - Rotation: Euler `(42°, 15°, -135°)` — casts long dramatic shadows across the grass and river.
   - Shadow Angle: `2.0°` (Soft stylized shadow edges).
2. **Sky Fill Light (Hemispheric Zenith Light):**
   - Type: `AREA` (Disk shape, 30m diameter overhead), Energy: `2.5`, Color: Vibrant Sky Blue (`#4FC3F7`).
   - Function: Lifts dark shadows with anime-style cool blue ambient bounce.
3. **Backlight / Grass Rim Light:**
   - Type: `SUN`, Energy: `3.0`, Color: Warm Sunlight (`#FFFDE7`).
   - Rotation: Euler `(-30°, 0°, 45°)` — creates glowing translucent backlighting on long grass blades.

### Atmosphere & World Settings
- **World Shader:** Dynamic 2-tone sky gradient node graph.
  - Zenith Color: Rich Azure Blue (`#0288D1`).
  - Horizon Color: Warm Peach Gold (`#FFE0B2`).
- **Stylized Procedural Clouds:** Spherical volumetric/flat cloud billboards in background sky with bright white highlights and soft lavender undersides.
- **Color Management:** View Transform `Standard` / `AgX` with `Medium High Contrast`, Look `Punchy Toon`.


---

## 6. Scene Integration & Camera Composition Rules

### Framing & Focal Strategy
- **Hero View Camera:** Positioned at (42m, -48m, 16m), targeting central plaza clock tower at (5m, -5m, 6m).
- **Focal Length:** 50mm (Anime cinematographic lens feel), producing mild compression between foreground grass fields, village rooftops, and background hills.
- **Foreground Element:** Frame bottom 25% composed of tall long grass blades swaying towards the village center, backlit by key sun.
- **Midground Element:** River channel with stone arch bridge, active water wheel, cobblestone plaza with market stalls, and half-timbered townhouses.
- **Background Element:** Clock tower rising above house ridge lines, flanked by rolling green hills and fluffy anime cloud clusters.

### Render & Composite Post-Processing
- **NPR Line-Art / Edge Pass:** Subtle silhouette emphasis on timber beams and roof ridge contours using Blender Line Art / Freestyle or Shader Normal Cavity detection.
- **Bloom & Soft Glare:** Soft glow filter on lantern light sources and sun-kissed grass tips.
