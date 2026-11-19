# Cosmic Hairy Ball 3D Subject Design Specification (design.md)

## 1. Macro Silhouette & Scale

### 1.1 Bounding Box Targets and Core Dimensions
- **Overall Bounding Box Target:** $6.5 \, \text{m} \times 6.5 \, \text{m} \times 6.5 \, \text{m}$ (including outer extended guard hairs, flowing tendrils, and scattered cosmic orbital particles).
- **Core Sphere Radius:** $1.80 \, \text{m}$ (Diameter $3.60 \, \text{m}$).
- **Inner Dense Under-Fur Radius Layer:** Spans from $1.80 \, \text{m}$ to $2.40 \, \text{m}$ ($0.60 \, \text{m}$ length under-fur layer).
- **Primary Outer Hair Tendril Layer:** Spans from $1.80 \, \text{m}$ to $4.20 \, \text{m}$ ($2.40 \, \text{m}$ extended maximum length with natural organic curl and spiral turbulence).
- **Cosmic Orbital Floating Particles System:** Bounding radial shell from $3.20 \, \text{m}$ to $6.00 \, \text{m}$ surrounding the core sphere.
- **Center of Mass & Coordinate Origin:** The geometric centroid of the primary core sphere is located exactly at world space origin $(0.0, 0.0, 0.0)$, with the ground grid plane sitting at $Z = -3.5 \, \text{m}$.

### 1.2 Spatial Layout Rules & Geometric Hierarchies
- **Core Spherical Foundation:** High-density icosphere baseline (Level 6 subdivision, $10,242$ base vertices) distorted via multi-frequency 3D procedural noise functions to establish organic, non-uniform planetary/alien flesh topography.
- **Primary Strand Flow Directions:** Surface normals dictate base growth direction $\vec{N}(v)$, combined with a continuous vector velocity field $\vec{V}_{flow}(p) = \text{Curl}(\text{Perlin3D}(p)) + k_{spiral} \cdot (\vec{Z} \times \vec{N})$. This introduces rhythmic, flowing fur currents reminiscent of galactic spiraling nebulae.
- **Radial Micro-Variation:** Strand root positioning generated via Fibonacci spiral point distribution (Golden Ratio mapping $\phi = \frac{1 + \sqrt{5}}{2}$) across the sphere surface to ensure perfectly uniform, clump-free coverage while permitting organic density modulations.
- **Scale Hierarchy:**
  1. Base Core Mesh: Anchor structure ($r = 1.80 \, \text{m}$).
  2. Sub-surface Pore & Follicle Receptacles: $1,200+$ procedural extruded hexic/circular follicle indents.
  3. Under-Fur Coat: $4,500$ short, highly curled geometry strands ($0.4 - 0.7 \, \text{m}$ length).
  4. Primary Flowing Fur Coat: $2,800$ long, sweeping bevelled curve tendrils ($1.8 - 2.5 \, \text{m}$ length).
  5. Fiber-Optic Glowing Tips: Spherical micro-emitters instantiated at the apex of $40\%$ of primary strands ($r_{tip} = 0.02 - 0.04 \, \text{m}$).
  6. Cosmic Stardust Orbs & Floating Crystals: $250$ orbiting dodecahedrons and glowing icospheres scattered in a spherical halo around the hairy ball.

---

## 2. Micro-Component Breakdown

### 2.1 Core Sphere & Follicle Anchor Network
- **Deformed Base Core:** A 3D icosphere modulated by a 2-stage fractional Brownian motion (fBm) displacement. Surface height fluctuates by $\pm 0.12 \, \text{m}$.
- **Follicle Nodes:** Individual vertex/face-center anchor points configured with local coordinate frames (Tangent, Bitangent, Normal) to align strand roots seamlessly with core curvature.
- **Surface Pore Micro-Structure:** Sub-divided surface quad facets extruded inward by $-0.03 \, \text{m}$ with beveled rims ($0.008 \, \text{m}$) to form realistic hair root sockets.

### 2.2 Dual-Layer Procedural Hair System
- **Layer A: Short Under-Fur Coat**
  - **Count:** $4,500$ geometry hair strands.
  - **Taper Profile:** Quadratic taper starting at root radius $R_{root} = 0.018 \, \text{m}$ down to tip radius $R_{tip} = 0.002 \, \text{m}$.
  - **Segmentation:** $8$ control points per strand curve.
  - **Curling Turbulence:** High-frequency sinusoidal micro-waves ($\lambda = 0.15 \, \text{m}$, Amplitude $A = 0.08 \, \text{m}$) simulating woolly cosmic under-coat texture.
- **Layer B: Long Primary Cosmic Tendrils**
  - **Count:** $2,800$ primary sweeping tendrils.
  - **Taper Profile:** Custom cubic Bézier taper starting at root radius $R_{root} = 0.028 \, \text{m}$, swelling slightly to $0.032 \, \text{m}$ at mid-length ($30\%$ along length), then tapering smoothly to an ultra-sharp point $R_{tip} = 0.001 \, \text{m}$.
  - **Segmentation:** $16$ control points per strand curve to capture complex 3D helical spirals, gravitational droop, and cosmic vector field deflection.
  - **Clumping Behavior:** Clusters of $5$ to $12$ strands gravitate toward local focal points defined by Voronoi cell centers on the core sphere, forming distinct, stylized fur locks.

### 2.3 Tip Emitters & Orbital Cosmic Elements
- **Fiber-Optic Tip Bulbs:** Teardrop and spherical geometry instantiated on strand tips, glowing with high-intensity cosmic pink/magenta and electric blue emission.
- **Cosmic Orbital Dust Shell:**
  - $150$ Small Glowing Spheres (Diameter $0.03 \, \text{m} - 0.08 \, \text{m}$).
  - $100$ Geometric Cosmic Crystals (Facet-beveled Dodecahedrons, scale $0.05 \, \text{m} - 0.15 \, \text{m}$).
  - Orbital paths aligned along major cosmic tilt angles ($23.5^\circ$ and $-45^\circ$).

---

## 3. Algorithmic Detailing Strategy

### 3.1 Mathematical Formulations for Strand Generation
- **Fibonacci Sphere Node Distribution:**
  For index $i \in [0, N-1]$:
  $$\theta_i = \arccos\left(1 - \frac{2(i + 0.5)}{N}\right)$$
  $$\phi_i = \pi (1 + \sqrt{5}) \cdot i$$
  $$\mathbf{P}_{root}(i) = R_{core} \cdot \left( \sin\theta_i \cos\phi_i, \, \sin\theta_i \sin\phi_i, \, \cos\theta_i \right)$$

- **Strand Trajectory Integration:**
  Each control point $k \in [0, K-1]$ along a strand starting at $\mathbf{P}_0 = \mathbf{P}_{root}$ is computed iteratively:
  $$\mathbf{V}_{normal}(k) = \frac{\mathbf{P}_0}{\|\mathbf{P}_0\|}$$
  $$\mathbf{V}_{curl}(k) = \nabla \times \mathbf{F}_{Perlin3D}(\mathbf{P}_{k-1} \cdot s_{scale})$$
  $$\mathbf{V}_{spiral}(k) = \mathbf{Z}_{axis} \times \mathbf{V}_{normal}(k)$$
  $$\mathbf{D}_k = \alpha \cdot \mathbf{V}_{normal}(k) + \beta \cdot \mathbf{V}_{curl}(k) + \gamma \cdot \mathbf{V}_{spiral}(k) + \delta \cdot \mathbf{G}_{gravity}$$
  $$\mathbf{P}_k = \mathbf{P}_{k-1} + \frac{L_{strand}}{K} \cdot \frac{\mathbf{D}_k}{\|\mathbf{D}_k\|}$$
  where $\alpha = 0.6$, $\beta = 0.35$, $\gamma = 0.25$, and $\delta = -0.15$ control normal growth, turbulence curl, cosmic swirl, and soft gravitational sag respectively.

- **Strand Radius Taper Function:**
  $$r(t) = R_{root} \cdot (1 - t)^{1.4} + R_{tip} \cdot t$$
  where $t \in [0.0, 1.0]$ represents normalized distance along the strand curve length.

### 3.2 Noise & Displacement Mathematics
- **Dual-Stage Noise Core Displacement:**
  $$\mathbf{D}_{core}(\mathbf{P}) = \mathbf{P} + \mathbf{N}(\mathbf{P}) \cdot \Big[ A_1 \cdot \text{Noise}_{Perlin}(f_1 \mathbf{P}) + A_2 \cdot \text{Voronoi}_{F1}(f_2 \mathbf{P}) \Big]$$
  with $A_1 = 0.10 \, \text{m}, f_1 = 0.8$, $A_2 = -0.05 \, \text{m}, f_2 = 3.5$.

---

## 4. Exhaustive Material Node Blueprints

### 4.1 Cosmic Hair Gradient Material ("Mat_CosmicHair")
This material governs the primary flowing fur tendrils and under-fur coat. It uses strand length coordinates and vector attributes to transition seamlessly between cosmic blue, deep indigo, magenta, and hot pink with iridescent highlights.

- **Node Graph Blueprint Structure:**
  1. **Input Stage:**
     - `Geometry Node`: Output `Position` and `Parametric Length` ($t \in [0, 1]$ from root to tip).
     - `Hair Info Node` (or Custom UV / Vector Coordinate attribute): Intercept factor along hair length.
     - `Object Info Node`: `Random` value output per strand for subtle color variation.
  2. **Coordinate & Color Mapping:**
     - `Mapping Node`: Scale coordinate $t$ by noise parameters.
     - `Noise Texture Node` (Scale: $4.0$, Detail: $3.0$, Roughness: $0.5$): Adds subtle hue variations along strand bundles.
  3. **Color Ramp 1: Primary Cosmic Gradient ("Cosmic_Color_Ramp"):**
     - Pos $0.00$ (Root): Deep Cosmic Indigo/Navy `RGB(0.02, 0.01, 0.08, 1.0)`
     - Pos $0.25$ (Lower-Mid): Electric Royal Blue `RGB(0.03, 0.20, 0.85, 1.0)`
     - Pos $0.55$ (Mid-Length): Vibrant Cyan / Neon Turquoise `RGB(0.00, 0.85, 0.95, 1.0)`
     - Pos $0.80$ (Upper-Mid): Electric Magenta / Hot Pink `RGB(0.95, 0.05, 0.55, 1.0)`
     - Pos $1.00$ (Tip): Neon Cotton-Candy Pink / Glowing White-Pink `RGB(1.00, 0.40, 0.85, 1.0)`
  4. **Color Ramp 2: Emission Mask & Strength Ramp:**
     - Pos $0.00 - 0.70$: Black `RGB(0, 0, 0)` (No emission at lower/mid body).
     - Pos $0.70 - 1.00$: White `RGB(1, 1, 1)` ramping to Emission Strength multiplier ($8.5 \times$).
  5. **Principled BSDF Connections:**
     - `Base Color` $\leftarrow$ Color Ramp 1 result modulated by Noise Texture.
     - `Metallic` $\leftarrow$ $0.15$ (Subtle metallic sheen for cosmic fiber look).
     - `Roughness` $\leftarrow$ Ramped from $0.45$ at root down to $0.18$ at tip (glossy tips).
     - `Subsurface Weight` $\leftarrow$ $0.35$ (Translucent organic hair scatter).
     - `Subsurface Radius` $\leftarrow$ `(0.8, 0.2, 0.6)` (Pinkish internal light diffusion).
     - `Sheen Weight` $\leftarrow$ $0.85$ (High velvet edge sheen).
     - `Sheen Tint` $\leftarrow$ Bright Hot Pink `RGB(1.0, 0.2, 0.7)`.
     - `Coat Weight` $\leftarrow$ $0.50$ (Clear coat shine layer).
     - `Emission Color` $\leftarrow$ Ramped Hot Pink / Neon Cyan output.
     - `Emission Strength` $\leftarrow$ $4.5$ at hair tips.

### 4.2 Core Sphere Bio-Cosmic Surface Material ("Mat_CoreCosmicSurface")
- **Base Color Graph:** Deep purple-black galaxy texture with Voronoi cellular glowing veins.
  - Base Color: Dark Cosmic Navy `RGB(0.01, 0.015, 0.05, 1.0)`.
  - Secondary Vein Color (Voronoi Distance ColorRamp): Glowing Electric Cyan `RGB(0.0, 0.75, 0.95, 1.0)` and Magenta `RGB(0.85, 0.05, 0.6, 1.0)`.
  - Bump Node: Connected to Voronoi & Musgrave texture output (Distance $0.015 \, \text{m}$) for micro-leather/alien pore bumpiness.
  - Metallic: $0.20$, Roughness: $0.55$.

### 4.3 Fiber-Optic Tip Bulbs Material ("Mat_GlowingTipBulbs")
- **Principled BSDF + Emission Blend:**
  - Base Color: Pure Hot Pink `RGB(1.0, 0.1, 0.6, 1.0)` and Electric Cyan `RGB(0.0, 0.9, 1.0, 1.0)`.
  - Emission Color: Ramped Magenta-Cyan gradient.
  - Emission Strength: $15.0$ (High brightness bulb bloom).
  - Roughness: $0.10$.

### 4.4 Orbital Cosmic Dust & Crystal Material ("Mat_CosmicStardust")
- High-refraction, semi-metallic crystal shader with dual-tone iridescence (Blue/Pink shift).
  - Base Color: Electric Cyan `RGB(0.1, 0.8, 1.0, 1.0)`.
  - Metallic: $0.85$, Roughness: $0.12$.
  - IOR: $1.45$.
  - Emission Strength: $6.0$.

---

## 5. Lighting & Atmosphere Setup

### 5.1 Multi-Key Cosmic Light Rig
- **Key Light (Primary Celestial Blue Spot/Sun):**
  - Type: `SUN` / Large `SPOT` light.
  - Location: $(5.5, -4.5, 6.0)$, pointing at origin.
  - Color: Electric Cosmic Cyan-Blue `RGB(0.15, 0.55, 1.0)`.
  - Energy / Strength: $12.0$ (Sun intensity) or $1200 \, \text{W}$ (Spot).
  - Angle / Softness: $0.15 \, \text{rad}$ ($8.5^\circ$ soft shadows for hair strand definition).
- **Rim Light 1 (Neon Hot Pink Backlight):**
  - Type: `AREA` light (Disk shape, Radius $2.5 \, \text{m}$).
  - Location: $(-4.5, 5.0, 3.5)$, pointing toward back-side of hairy sphere.
  - Color: Vibrant Magenta / Hot Pink `RGB(1.0, 0.05, 0.65)`.
  - Energy: $2500 \, \text{W}$.
  - Purpose: Casts ultra-vibrant hot pink outline halos through the hair tips and tendril silhouettes.
- **Rim Light 2 (Violet / Indigo Lower Rim):**
  - Type: `POINT` light with custom falloff.
  - Location: $(0.0, -6.0, -3.0)$.
  - Color: Deep Cosmic Violet `RGB(0.5, 0.1, 1.0)`.
  - Energy: $1800 \, \text{W}$.
- **Fill Light (Soft Cyan Front Fill):**
  - Type: `AREA` light (Square $4.0 \times 4.0 \, \text{m}$).
  - Location: $(2.0, -5.5, 1.0)$.
  - Color: Soft Sky Cyan `RGB(0.3, 0.85, 1.0)`.
  - Energy: $600 \, \text{W}$.

### 5.2 World Environment & Cosmic Atmosphere
- **World Background Node:**
  - Color: Extremely deep space indigo `RGB(0.003, 0.004, 0.012, 1.0)`.
  - Surface Node: Background strength $0.35$.
- **Volumetric Atmospheric Volume (Cosmic Nebula Fog):**
  - Geometry: Enclosing bounding box cube ($20 \, \text{m} \times 20 \, \text{m} \times 20 \, \text{m}$).
  - Shader: `Volume Principled`.
  - Density: $0.008$ (Subtle ethereal cosmic dust bloom).
  - Emission Color: Deep Violet `RGB(0.1, 0.02, 0.2)`.
  - Emission Density: $0.001$.

### 5.3 Camera & Composition Framing
- **Camera Focal Length:** $85 \, \text{mm}$ (Telephoto perspective for high fidelity hero focal point and portrait distortion control).
- **Camera Position:** $(7.5, -8.0, 4.2)$.
- **Camera Target / Focus:** Pointed directly at $(0.0, 0.0, 0.2)$.
- **Depth of Field:** Enabled. Focus Object: Core Hairy Ball. F-stop: $f/2.8$ (creates dreamy bokeh for floating background cosmic dust particles while keeping central fur pin-sharp).
