# Cinematic 3D Environment Design Document
## Project: The Archival Chiaroscuro Master — Floating Ludo & Ivory Resin Die in Void

---

## 1. Executive Summary & Creative Vision

### 1.1 Core Artistic Concept
"The Archival Chiaroscuro Master" transforms the familiar classic tabletop game of Ludo into a contemplative, museum-grade sculptural monument suspended in an absolute vacuum. By stripping away all surrounding domestic clutter—tables, chairs, walls, carpet, and daylight—the scene elevates the pristine geometry of the game into a pure aesthetic confrontation between **three-dimensional mass** (a precision-beveled ivory resin die) and **two-dimensional graphic space** (a screen-printed four-color linen plinth), isolated within an infinite, light-swallowing `#000000` void.

The visual direction draws inspiration from fine-art macro photography, archival museum display cases, and classical Dutch chiaroscuro painting (specifically Caravaggio and Georges de La Tour). Saturated primary colors punch out against pitch darkness, while grazing theatrical spotlights carve razor-sharp specular highlights and warm subsurface scattering across the chamfered facets of the resin die.

### 1.2 Aesthetic Pillars
1. **Absolute Void (Phenomenological Isolation):** The background is not merely dark; it is a zero-radiance abyss where unlit surfaces dissolve completely into blackness, emphasizing the board as an impossible floating monolith.
2. **Archival Tactility & Material Truth:** Every surface exhibits authentic macro-scale physical properties—calendered linen paper fibers, micro-relief lithographic ink ridges, hand-polished resin buffing swirls, and liquid enamel meniscus curves inside the pips.
3. **Theatrical Chiaroscuro:** Precise directional lighting with high-contrast roll-off, crisp contact shadows, delicate penumbras, and cool grazing rim accents that trace geometric contours without lifting the black level of the void.
4. **Calculated Asymmetry & Dynamic Tension:** While the board maintains strict 15×15 geometric symmetry, the plinth is presented in an isometric diamond orientation (45°), and the hero die is posed with a deliberate +18.5° rotational offset, creating a kinetic dialogue across the surface.

---

## 2. Spatial Architecture & Environment Layout

```
                                  [PURE BLACK VOID #000000]
                                              |
                                              v
                              +-------------------------------+
                              |    Primary Key Spotlight      |  (53.5° elevation, 4600K warm-neutral)
                              |  [-0.26m, -0.34m, +0.52m]     |
                              +-------------------------------+
                                            \
                                             \   Focused beam (32° cone)
                                              v
      [Cool Grazing Rim Light] --------->  +------+
   (26.5° elevation, 6800K, 12W)          /| Die  |\  (20mm Ivory Resin Cube, Face 6 zenith)
  [+0.32m, +0.38m, +0.22m]               /_|______|_\  (0.05mm paper compression seat)
                                        /            \
                                       /  Ludo Board  \
                                      /     Plinth     \  (240mm x 240mm x 5mm, Diamond Orientation)
                                     /  [45° Rotation]  \
                                    +--------------------+
                                     \  Reverse Bevel   /  (1.5mm 45° undercut traps spill light)
                                      +----------------+
                                              |
                                              v
                                  [PURE BLACK VOID #000000]
```

### 2.1 The Void Environment (The Infinite Abyss)
* **World Space Definition:** An unconstrained, boundless 3D coordinate space devoid of horizon lines, ground planes, or ambient bounce.
* **Ambient Lighting Factor:** `0.000` lux / `0.000` W/m². No ambient occlusion dome, no sky texture, no HDRI fill.
* **Optical Isolation:** All light paths that miss the physical geometry of the board plinth or die travel infinitely into blackness, terminating with zero radiance contribution. The boundary between the lit edge of the board and the background is instantaneous, creating a silhouette etched directly into the abyss.

### 2.2 The Floating Game Board Plinth
* **Physical Dimensions:**
  * **Width & Depth:** 240.0 mm × 240.0 mm (compact tournament/archival travel scale).
  * **Total Thickness:** 5.0 mm.
* **Spatial Placement:**
  * Centered at world origin `(0.0, 0.0, 0.0)`.
  * **Yaw Rotation:** 45.0° relative to world axes, presenting a dynamic diamond configuration to the camera rather than a static rectangular alignment.
* **Edge Profile & Architectural Detailing:**
  * **Top Surface Edge:** 1.0 mm radius rounded chamfer (4-segment smooth fillet), simulating calendered cardstock wrapped tightly over structural millboard.
  * **Bottom Underside Edge (The Light-Trap Under-Bevel):** 1.5 mm reverse 45° undercut bevel along the bottom perimeter. This reverse taper creates a sharp optical shadow beneath the lower rim, preventing stray bounce light from illuminating the underside and preserving the illusion of effortless levitation.
  * **Substrate Core:** 5-ply ultra-dense greyboard core (5.0 mm thickness) wrapped along the vertical perimeter band in dark matte bookcloth buckram tape.

### 2.3 Graphic Layout of the Classic Ludo Board
The top surface of the plinth is mapped with a mathematically precise classic 15×15 cross matrix:

* **Board Grid System:**
  * Total grid size: 15 units × 15 units (each unit square measures exactly 16.0 mm × 16.0 mm).
  * 4 Corner Starting Yards (6×6 units each): Located at the cardinal corners (Red at Top-Left/North-West, Green at Top-Right/North-East, Yellow at Bottom-Right/South-East, Blue at Bottom-Left/South-West).
  * 4 Home Run Tracks: Six contiguous colored squares marching from the outer rim directly toward the central finish area.
  * Outer Circuit: 52 track squares circumscribing the cross arms.
* **Central Finish Sanctuary (The Star Convergence):**
  * Center 3×3 square zone where the four home paths converge into a four-quadrant triangular nexus.
  * Center emblem: A classic eight-pointed lithographic star emblem positioned at the exact Cartesian center `(0.0, 0.0, +2.5mm)`, rendered with sharp geometric gold-yellow and white facets.
* **Corner Starting Yards Details:**
  * Each corner yard features a solid field of its quadrant color bounded by a 1.2 mm cream-white track border.
  * Inside each yard are 4 circular token waiting bases (diameter 18.0 mm), rendered with subtle concentric debossed ring graphics where player tokens would traditionally rest.

---

## 3. Hero Asset Specification: The Chamfered Ivory Die

```
              +---------------------------+
             /                           /|
            /       (●)         (●)     / |
           /                           /  |
          /       (●)         (●)     /   |   Face 6 (Zenith)
         /                           /    |   - 6 Concave Enamel Pips
        /       (●)         (●)     /     |   - 2.8mm Diameter, 0.62mm Depth
       +---------------------------+      |   - 1.15mm G2 Continuous Bevel
       |                           |      +
       |                           |     /
       |                           |    /     Face 2 / 3 (Lateral Faces)
       |          Face 4           |   /      - Warm Translucent Amber SSS
       |                           |  /       - Micro Buffing Swirls (0.045 Ra)
       |                           | /
       +---------------------------+/
       [0.05mm Paper Compression Base]
```

### 3.1 Form Factor & Chamfer Geometry
* **Cubic Dimensions:** 20.0 mm × 20.0 mm × 20.0 mm (heavy, tactile casino-grade proportion).
* **Chamfer/Bevel Treatment:**
  * 1.15 mm G2-continuous rounded bevel across all 12 edges.
  * 3-face corner vertices blended into smooth spherical fillets (0.85 mm radius).
  * Eliminates harsh CG polygonal lines, allowing specular highlights to wrap seamlessly around edge transitions.
* **Placement & Attitude:**
  * Location: `(+14.0 mm, -8.0 mm, +2.5 mm)`, resting just off the exact center of the board directly over the junction of the central star and the red/yellow track boundary.
  * Posing: Resting perfectly flat on its bottom face; rotated **+18.5°** around the Z-axis. This intentional angle breaks the rigid parallel lines of the board grid, catching the overhead spotlight across multiple faces simultaneously.
* **Physical Contact Physics:**
  * **Cellulose Compression Bed:** A microscopic 0.05 mm indentation modeled directly into the board surface beneath the die contact footprint. This replicates the real-world weight of a dense resin die resting on fibrous cardstock, eliminating the "floating gap" artifact common in 3D renders and producing a dead-flat, 100% light-occluded contact shadow boundary.

### 3.2 Pip (Dot) Precision Architecture
* **Numeric Layout (Western Standard 7-Sum):**
  * **Zenith Face (Top):** Number **6** (The iconic threshold roll required to enter a pawn into play).
  * **Nadir Face (Bottom Contact):** Number **1**.
  * **Lateral North Face:** Number **2**.
  * **Lateral South Face:** Number **5**.
  * **Lateral East Face:** Number **3**.
  * **Lateral West Face:** Number **4**.
* **Pip Profile Geometry:**
  * **Diameter:** 2.8 mm per pip.
  * **Depth:** 0.62 mm concave spherical recession.
  * **Rim Lip:** 0.12 mm parabolic fillet smoothing the transition from the die facet into the pip well.
* **Liquid Enamel Pooling:**
  * The interior of each pip is filled with glossy carbon-black liquid enamel.
  * Due to physical surface tension during curing, the enamel forms a concave meniscus: thicker at the walls, slightly shallower in the center, producing a signature ring-like specular highlight under direct spotlighting.

---

## 4. Materials, Shaders & Surface Physics

### 4.1 Ivory Phenolic Resin Die (Hero Shader)
* **Shader Architecture:** Multi-layered dielectric with deep Random Walk Subsurface Scattering.
* **Base Color:** `#F8F3E8` (rich, slightly aged warm ivory with an imperceptible golden undertone).
* **Index of Refraction (IOR):** `1.535` (calibrated to dense cured phenolic/melamine resin).
* **Subsurface Scattering (SSS):**
  * Method: Random Walk (Dielectric / Skin Preservation).
  * SSS Weight: `0.220`.
  * SSS Radius (Scatter Falloff): `RGB [3.8 mm, 2.4 mm, 1.2 mm]`.
  * Visual Effect: When grazing light strikes the 1.15 mm chamfered edges, the thin geometry glows with a warm, translucent amber-orange luminosity, contrasting sharply with the opaque bulk of the cube.
* **Surface Roughness & Micro-Detail:**
  * Base Roughness: `0.038` (high-gloss polished resin).
  * Micro-Buffing Modulator: Procedural dual-frequency anisotropic noise (Scale: 650, Detail: 4.0, Roughness range: `0.035 - 0.065`) mapping subtle directional swirl lines left by industrial tumbling barrels and chamois polishing wheels.
  * Specular Tint: Pure `#FFFFFF`, Specular IOR Level: `0.500`.

### 4.2 Pip Infill Enamel
* **Shader Architecture:** Dielectric high-gloss liquid lacquer.
* **Base Color:** `#0A0A0C` (ultra-deep carbon black).
* **Roughness:** Radial gradient from `0.015` at the center meniscus pool to `0.045` along the exterior curved rim.
* **Clearcoat:** `1.000` weight, `0.010` roughness, delivering a mirror-like specular ping that registers crisply even in the small 2.8 mm wells.

### 4.3 Ludo Game Board (Calendered Linen Cardstock & Lithographic Inks)
The board material utilizes a composite shader structure separating the unprinted paper substrate from the screen-printed color areas:

```
+-------------------------------------------------------------------------+
| LUDO BOARD COMPOSITE SURFACE                                           |
|                                                                         |
|  [Semi-Gloss Litho Inks]                [Unprinted Linen Stock]         |
|  Roughness: 0.20                        Roughness: 0.60                 |
|  Height: +0.0022mm (Raised Ink Step)    Height: 0.0000mm                |
|  Specular: 0.520                        Specular: 0.450                 |
|  + Satin Overprint Varnish              + Micro Linen Weave Bump        |
+-------------------------------------------------------------------------+
```

* **Paper Substrate (Unprinted Cream Cardstock):**
  * Base Color: `#F4EFE6` (unbleached archival cellulose rag stock).
  * Base Roughness: `0.620` (soft matte paper feel).
  * Micro-Bump Texture: Two orthogonal procedural Wave Texture nodes (Scale: 920.0, Distortion: 1.2) creating the subtle, tactile cross-hatch texture of embossed linen-finish tournament game boards (bump amplitude: 0.0025 mm).
* **Lithographic Primary Color Inks:**
  * **Vermilion Red (NW Quadrant):** `#D82626` (sRGB: `[0.847, 0.149, 0.149]`).
  * **Emerald Green (NE Quadrant):** `#168448` (sRGB: `[0.086, 0.518, 0.282]`).
  * **Golden Cadmium Yellow (SE Quadrant):** `#F3A71A` (sRGB: `[0.953, 0.655, 0.102]`).
  * **Cobalt Royal Blue (SW Quadrant):** `#1A4EB8` (sRGB: `[0.102, 0.306, 0.722]`).
* **Ink Layer Physics (Physical Thickness & Specular Differential):**
  * **Ink Relief (Height Map):** A `0.0022 mm` physical height step at all ink boundaries. Screen-printed ink sits atop the paper fibers; grazing light catches this microscopic ridge, creating an authentic tactile rim along every colored track line.
  * **Ink Roughness:** `0.210` (smooth semi-gloss satin print varnish), creating a distinct contrast against the `0.620` roughness of the unprinted cream paper.

### 4.4 Plinth Perimeter & Underside Materials
* **Perimeter Edge Banding:** Textured black buckram bookcloth binding tape (`#141416`, Roughness `0.840`, woven cross-hatch micro-normal).
* **Plinth Underside:** Dark charcoal uncalendered backing paper (`#18181A`, Roughness `0.900`, random noise displacement). Completely starved of direct light by the reverse under-bevel.

---

## 5. Cinematic Lighting & Optical Architecture

```
                                  [ZENITH +Z]
                                       |
                   [Key Spotlight: 180W / 4600K]
                          (-0.26, -0.34, +0.52)
                                   \
                                    \  Angle: 53.5°
                                     \ Cone: 32° / Blend: 0.28
                                      \
                                       v
                                   [Hero Die]  <----- [Rim Kicker: 12W / 6800K]
                                   /    |              (+0.32, +0.38, +0.22)
                 [Crisp Contact Shadow] |               Angle: 26.5° grazing
                                        v
                                 [Ludo Plinth]
```

### 5.1 The Master Key Spotlight (Theatrical Snoot)
* **Light Type:** High-intensity focused Spot Luminaire (simulating an ellipsoidal theatrical fixture / profile snoot).
* **Coordinates:** `X: -0.26 m, Y: -0.34 m, Z: +0.52 m` (positioned high South-West of the die).
* **Target Vector:** Tracking directly to the die center `(+0.014 m, -0.008 m, +0.025 m)`.
* **Elevation Rake:** **53.5°** above the board horizon.
* **Radiant Power:** **180 Watts** (equivalent to ~14,000 lumens in a narrow beam).
* **Color Temperature:** **4600 Kelvin** (warm-neutral museum exhibition grade; avoids harsh clinical blue while keeping whites crisp and reds rich).
* **Beam Geometry:**
  * Cone Spot Size: `32.0°`.
  * Edge Blend (Feather): `0.28`.
  * Emitter Radius: `14.0 mm` (compact physical size yielding razor-sharp umbra shadows at contact, graduating smoothly to a soft 1.2 mm penumbra at the shadow tip).
* **Projected Illumination Field:** The key spotlight is tightly dialed so its 50% falloff envelope covers the 240 mm board plinth completely, while falling to absolute zero intensity well before reaching camera frustum bounds, ensuring the surrounding void remains 100% black.

### 5.2 The Secondary Grazing Rim / Kicker Spotlight
* **Light Type:** Precision grazing accent Spot Luminaire.
* **Coordinates:** `X: +0.32 m, Y: +0.38 m, Z: +0.22 m` (low North-East position, directly opposing the key light).
* **Target Vector:** Aimed at the upper rear chamfer corner of the die.
* **Elevation Rake:** **26.5°** low grazing angle.
* **Radiant Power:** **12 Watts** (ultra-low intensity, subtle hairline filigree accent).
* **Color Temperature:** **6800 Kelvin** (cool daylight silver-blue).
* **Beam Geometry:**
  * Cone Spot Size: `18.0°`.
  * Edge Blend: `0.35`.
  * Emitter Radius: `6.0 mm`.
* **Artistic Purpose:** Skims horizontally across the top-rear beveled edges of the ivory die, catching the G2-continuous chamfer in a clean, luminous silver rim highlight. This guarantees that the die’s rear facets separate crisply from the dark void without raising the ambient floor of the scene.

### 5.3 Indirect Radiance & Chromatic Bounce GI
* **Diffuse Bounces:** Set to `16` max indirect ray bounces in Cycles.
* **Chromatic Bounce Phenomenon:** Because the key light delivers 180W directly onto the saturated vermilion red and golden yellow track squares adjacent to the die, secondary diffuse rays bounce upward off the board and illuminate the underbelly and chamfered lower facets of the ivory die with a subtle, warm amber-red glow. This physical bounce reinforces the material connection between board and die.

---

## 6. Camera, Composition & Framing

```
+-------------------------------------------------------------------------+
| [PURE BLACK VOID]                                                       |
|                        /\                                               |
|                       /  \     Green Quadrant                           |
|                      /    \                                             |
|        Red          /      \                                            |
|      Quadrant      /   /\   \                                           |
|                   /   /  \   \                                          |
|                  /   +----+   \                                         |
|                 /    |[6] |    \  Yellow Quadrant                       |
|                /     +----+     \                                       |
|               /   (Contact Shadow)                                      |
|              /                     \                                    |
|             /      Blue Quadrant    \                                   |
|            /                         \                                  |
|            \                         /                                  |
|             \                       /                                   |
|              \                     /                                    |
|               \                   /                                     |
| [PURE BLACK VOID] \             /                   [PURE BLACK VOID]   |
|                    \           /                                        |
|                     \         /                                         |
|                      \       /                                          |
|                       \     /                                           |
|                        \   /                                            |
|                         \ /                                             |
+-------------------------------------------------------------------------+
```

### 6.1 Photographic Rig & Lens Configuration
* **Sensor Profile:** 35mm Full-Frame Digital Cinema Sensor (`36.0 mm × 24.0 mm`).
* **Focal Length:** **85.0 mm** (medium-telephoto macro prime lens).
  * Minimizes wide-angle perspective distortion.
  * Flattens the geometry gracefully, imparting an authoritative, architectural quality to the board and die.
* **Camera Transform:**
  * Camera Location: `X: -0.420 m, Y: -0.560 m, Z: +0.460 m`.
  * Distance to Target: `0.845 m`.
  * Pitch / Tilt Angle: **34.0°** downward depression.
  * Roll / Cant: `0.00°` (perfectly level optical horizon).
  * Yaw / Azimuth: Tracking towards world origin with a `-37.0°` offset to create an isometric three-quarter perspective on the diamond plinth.

### 6.2 Depth of Field (DoF) & Focus Plane
* **Aperture:** `f/5.6`.
  * Deliberately chosen over wide-open apertures (`f/1.4` or `f/2.8`) to ensure that the entire 20 mm cubic die and the central star graphics remain in tack-sharp, critical focus.
  * Extreme distant corners of the 240 mm plinth soften gently into a very subtle, creamy optical defocus, directing 100% of the viewer's attention to the hero die and its razor-sharp contact shadow.
* **Focus Distance Target:** Locked to the leading top pip of Face 6 on the die (`Distance: 0.822 m`).

### 6.3 Frame Composition & Negative Space Balance
* **Framing Ratio:** Standard 16:9 cinematic widescreen (`1920 × 1080` or `3840 × 2160`).
* **Screen Real Estate Allocation:**
  * The lit Ludo board plinth occupies approximately **65% to 70%** of the vertical frame height.
  * Generous margins of pure, impenetrable black abyss wrap the board on all four sides.
* **The Asymmetric Focal Anchor:**
  * The center of the board rests slightly below the optical center of the frame (lower third intersection).
  * The hero die rests slightly north of center, with its crisp, elongated diagonal contact shadow stretching across the golden yellow and emerald green tracks, creating a strong dynamic vector leading the viewer’s eye across the quadrants.

---

## 7. Environmental Storytelling & Micro-Detail Hierarchy

Even within a strict minimalist vacuum, a scene requires subtle, authentic storytelling clues to feel physical rather than synthetic:

```
+-------------------------------------------------------------------------+
| MICRO-DETAIL HIERARCHY                                                  |
|                                                                         |
|  1. THE SUSPENDED DIE (Face 6)      -> Ultimate triumph; token release  |
|  2. CONTACT BED INDENTATION (0.05mm)-> Heavy physical mass on cardstock |
|  3. BARREL POLISH SWIRLS (Ra 0.045) -> Industrial craft manufacturing   |
|  4. ENAMEL MENISCUS IN PIPS         -> Surface tension fluid physics    |
|  5. 2.2µm LITHOGRAPHIC INK RIDGES   -> Screen-print plate craftsmanship |
|  6. EMBOSSED LINEN CARD WEAVE       -> Archival tournament materiality  |
|  7. REVERSE LIGHT-TRAP BEVEL        -> Levitation in zero-radiance void |
+-------------------------------------------------------------------------+
```

### 7.1 Narrative Tension: "The Threshold Roll"
The die displays the number **6** facing the heavens. In the universal rules of Ludo, a player cannot leave their home yard and enter the active track until rolling a six. Posing the solitary die with Face 6 triumphant directly above the center sanctuary creates a frozen moment of pure kinetic potential—a game that has just been won, or an epic journey about to commence.

### 7.2 Micro-Detail Breakdown Table

| Component | Physical Feature | Scale / Value | Visual & Storytelling Impact |
| :--- | :--- | :--- | :--- |
| **Resin Die** | Barrel Tumbling Swirls | 0.045 µm Ra variation | Subtle microscopic circular micro-scratches seen only in specular reflections; proves the die was tumble-polished with pumice and walnut shells. |
| **Resin Die** | G2 Continuous Chamfer | 1.15 mm radius | Highlights curl continuously around corners without flat polygon pinching; communicates luxury tactile feel. |
| **Resin Die** | Warm Amber SSS Glow | RGB [3.8, 2.4, 1.2] mm | Eliminates fake chalky plastic appearance; gives authentic organic resin translucency along edges. |
| **Die Pips** | Parabolic Well Meniscus | 0.62 mm depth, 2.8 mm dia | Enamel surface tension creates curved reflective pools that catch miniature specular dots inside each pip. |
| **Board Paper** | Calendered Linen Texture | 0.0025 mm height / 920 scale | Prevents the board from looking like a flat digital texture; replicates luxury linen-finish game boards. |
| **Board Inks** | Lithographic Print Ridges | 2.2 µm raised border | Microscopic step where ink meets paper; produces a delicate specular rim under 53.5° raking light. |
| **Board Base** | Paper Compression Seat | 0.05 mm -Z displacement | Grounds the die into the board; produces a razor-sharp, zero-gap contact umbra shadow. |
| **Plinth Edge** | Reverse Under-Bevel | 1.5 mm × 45° taper | Optical light trap that swallows grazing light, ensuring the underside is black and the board floats. |

---

## 8. Technical Implementation Guide for Blender Cycles

This section provides direct, actionable instructions for 3D artists, technical directors, and procedural environment coders implementing this scene in Blender 4.x / Cycles.

### 8.1 Geometry Generation & Modeling Pipeline

#### A. The Ivory Resin Die
1. **Base Primitive:** Spawn a default cube with dimensions `0.020 m × 0.020 m × 0.020 m`.
2. **Bevel Modifier:**
   * Amount: `0.00115 m` (1.15 mm).
   * Segments: `5`.
   * Profile: `0.50` (circular G2 approximation).
   * Limit Method: `Angle` (30°).
   * Miter Outer: `Sharp`, Miter Inner: `Sharp`.
3. **Pip Modeling (Boolean or Direct Sub-D Mesh):**
   * Pips are modeled using 21 UV Spheres (`diameter 0.0028 m`, subdivided) positioned at standard Western dice coordinates:
     * Face 6 (Top, +Z): 2 columns of 3 pips spaced 6.2 mm apart along Y, 6.0 mm apart along X.
     * Face 1 (Bottom, -Z): 1 centered pip.
     * Face 2 (North, +Y): 2 diagonal pips.
     * Face 5 (South, -Y): 4 corner pips + 1 centered pip.
     * Face 3 (East, +X): 3 diagonal pips.
     * Face 4 (West, -X): 4 corner pips.
   * Apply a smooth `0.12 mm` fillet around each pip intersection rim.
4. **Normal Preservation:**
   * Add a `WeightedNormal` modifier (Weight: `50`, Threshold: `10`, Keep Sharp: `Enabled`). This completely eliminates any shading distortion or shading pinching across the flat cubic faces adjacent to the chamfers.

#### B. The Ludo Board Plinth
1. **Base Mesh:** Extrude a plane `0.240 m × 0.240 m` to a height of `0.005 m` (+Z from 0.0 to 0.005 m).
2. **Top Edge Bevel:** Add a top perimeter bevel of `0.001 m` with `4 segments`.
3. **Bottom Reverse Under-Bevel:** Select the bottom perimeter edge loop and apply a chamfer of `0.0015 m` at `45°` tapering inward.
4. **Compression Depression:**
   * Add a subdivision surface or dense grid topology across the center 60 mm × 60 mm of the board.
   * Add a vertex group `Die_Seat` directly beneath the die footprint `(0.020 m × 0.020 m)` with a smooth 1.5 mm falloff.
   * Apply a subtle `Displace` modifier set to `-0.00005 m` (-0.05 mm) weighted by `Die_Seat`.

### 8.2 Cycles Material Node Setups

#### A. Die Resin Material (`M_IvoryResin`)
```python
# Shader Tree Logic
Principled BSDF:
  Base Color:           RGB(0.972, 0.953, 0.910)  # #F8F3E8
  Subsurface Method:    Random Walk (Dielectric)
  Subsurface Weight:    0.220
  Subsurface Radius:    Vector(0.0038, 0.0024, 0.0012)
  Subsurface Scale:     1.000
  Subsurface IOR:       1.535
  Subsurface Anisotropy:0.050
  Metallic:             0.000
  Roughness:            ColorRamp(Noise Texture(Scale=650, Detail=4.0, Roughness=0.6))
                        Mapped to Range: [0.035, 0.065]
  IOR:                  1.535
  Specular IOR Level:   0.500
  Clearcoat Weight:     0.150
  Clearcoat Roughness:  0.010
```

#### B. Pip Black Enamel (`M_PipEnamel`)
```python
# Shader Tree Logic
Principled BSDF:
  Base Color:           RGB(0.039, 0.039, 0.047)  # #0A0A0C
  Metallic:             0.000
  Roughness:            0.015
  IOR:                  1.600
  Specular IOR Level:   0.600
  Clearcoat Weight:     1.000
  Clearcoat Roughness:  0.010
```

#### C. Ludo Board Composite Shader (`M_LudoBoard`)
```python
# Shader Tree Logic
# 1. Texture Coordinate (UV) -> Image Texture / Procedural Vector Mask:
#    Outputs:
#      - Col_Graphic: 4-color Ludo artwork (Red, Green, Yellow, Blue, White, Star)
#      - Mask_Ink:    0.0 on unprinted paper, 1.0 on printed inks

# 2. Procedural Paper Micro-Bump:
#    Wave Texture (Bands, X-axis, Scale=920, Distortion=1.2) -> Math (Add) -> Wave Texture (Bands, Y-axis, Scale=920)
#    Output -> Bump Node (Strength=0.15, Distance=0.000025)

# 3. Ink Ridge Bump:
#    Mask_Ink -> Bump Node (Strength=0.40, Distance=0.0000022)

# 4. Roughness Mapping:
#    Mix Float (A=0.620 [Paper], B=0.210 [Ink], Factor=Mask_Ink) -> Roughness

# 5. Combined Principled BSDF:
#    Base Color: Col_Graphic
#    Roughness:  Connected from Step 4
#    Normal:     Chained Normal from Steps 2 & 3
#    Specular:   Mix Float (A=0.450, B=0.520, Factor=Mask_Ink)
```

#### D. The Pure Void World Shader (`World`)
```python
# Shader Tree Logic
Background Node:
  Color:    RGB(0.000, 0.000, 0.000)  # Pure Hex #000000
  Strength: 0.000
# Output directly to World Output Surface
```

### 8.3 Light Setup Specifications
1. **Key Spot (`LGT_Key_Snoot`):**
   * Type: `SPOT`
   * Location: `(-0.26, -0.34, 0.52)` meters
   * Rotation: Aimed at `(+0.014, -0.008, +0.025)`
   * Power: `180.0 W`
   * Color: `RGB(1.0, 0.945, 0.882)` (approx 4600K)
   * Spot Size: `32.0 deg`
   * Blend: `0.28`
   * Shadow Radius: `0.014 m`
2. **Rim Kicker (`LGT_Rim_Kicker`):**
   * Type: `SPOT`
   * Location: `(+0.32, +0.38, +0.22)` meters
   * Rotation: Aimed at `(+0.014, -0.008, +0.035)`
   * Power: `12.0 W`
   * Color: `RGB(0.850, 0.910, 1.000)` (approx 6800K)
   * Spot Size: `18.0 deg`
   * Blend: `0.35`
   * Shadow Radius: `0.006 m`

### 8.4 Render Settings & Color Management
* **Render Engine:** Cycles (Device: GPU Compute).
* **Sampling:**
  * Render Samples: `2048` (to cleanly resolve Random Walk SSS without noise).
  * Denoising: OpenImageDenoise (Prefilter: Accurate) or OptiX with Albedo and Normal passes.
  * Adaptive Sampling: Threshold `0.005`, Min Samples `64`.
* **Light Paths:**
  * Total Max Bounces: `24`.
  * Diffuse: `16`.
  * Glossy: `16`.
  * Transmission: `12`.
  * Volume: `4`.
  * Transparent: `8`.
  * Clamping: Indirect Clamping set to `10.0` to eliminate potential SSS fireflies on grazing chamfers.
* **Color Management:**
  * Display Device: `sRGB`.
  * View Transform: **AgX** (essential for handling high-dynamic-range spotlight falloffs and preventing saturated reds/yellows from blowing out into harsh clipped clipping zones).
  * Look: **High Contrast**.
  * Exposure: `+0.15 EV`.

---

## 9. Anticipated Technical Risks & Mitigation Strategies

| Risk / Failure Mode | Root Cause | Visible Symptom | Production Mitigation |
| :--- | :--- | :--- | :--- |
| **Grazing Fireflies on Die Chamfers** | SSS rays terminating at acute angles along the 1.15 mm chamfer. | Bright white single-pixel specks along beveled edges. | Set Cycles `Indirect Clamping` to `10.0`; ensure SSS method is `Random Walk (Dielectric)`; enable OpenImageDenoise with normal pass guide. |
| **Void Light Contamination** | Key spotlight cone too broad or blend feather spilling past the board edge. | Faint grey haze or illuminated dust in the "void" background. | Set World Strength strictly to `0.0`; tighten Key Spot cone to `32°` with `0.28` blend; verify no objects or background backdrops exist in world space. |
| **Moiré Patterns on Linen Weave** | Telephoto 85mm lens resolving dense procedural wave bump at oblique angles. | Shimmering banding artifacts across unprinted cardstock during pan/zoom. | Set Wave Texture scale to a calibrated `920`; clamp bump distance to `0.000025 m`; ensure adaptive sampling antialiasing threshold is at least `0.005`. |
| **Floating Die Shadow Leak** | Perfect geometric plane contact leaving microscopic light leak under acute rake. | A hairline sliver of bright light appearing directly under the die base. | Apply the `0.05 mm` negative displacement compression bed directly under the die contact patch; activate contact shadows in raster previews or trace min 16 diffuse bounces. |
| **Color Gamut Clipping on Saturated Inks** | High-intensity key spotlight shifting primary red/yellow into neon orange/white. | Loss of graphic texture and washed-out highlights in the red quadrant. | Use **AgX High Contrast** view transform instead of legacy Filmic/Standard; calibrate key spotlight exposure so peak board reflectance never exceeds 92% sRGB before tone-mapping. |

---

## 10. Summary Specification Sheet

* **Project Title:** The Archival Chiaroscuro Master
* **Environment Type:** Pure Zero-Radiance Pitch-Black Void (`#000000`, 0.0 lux)
* **Hero Assets:**
  * 1× Authentic 6-Sided Ivory Phenolic Resin Die (20mm × 20mm × 20mm, 1.15mm G2 chamfer, 21 indented enamel pips, Face 6 zenith, +18.5° yaw).
  * 1× Classic 4-Color Floating Ludo Board Plinth (240mm × 240mm × 5mm, 45° diamond orientation, 1.5mm reverse under-bevel, linen cardstock texture with 2.2µm lithographic ink relief).
* **Lighting Strategy:** Chiaroscuro dual-spotlight system (180W 4600K Key Snoot at 53.5° elevation; 12W 6800K Rim Kicker at 26.5° elevation).
* **Camera Configuration:** 85mm Macro Prime on 35mm full-frame sensor, 34° downward pitch, f/5.6 aperture, critical focus locked to Face 6 leading pip.
* **Intended Atmosphere:** Monastic, tense, tactile, and cinematic.
