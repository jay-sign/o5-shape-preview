# o5 Shape 🪐

> **AI-Powered 3D Procedural Generation Studio**  
> *A prototype desktop application orchestrating multi-agent LLMs and procedural Geometry Nodes in headless Blender to generate production-ready 3D scenes from natural language.*

---

## 🌟 Overview

**o5 Shape** is a desktop studio that bridges autonomous multi-agent reasoning with procedural 3D generation. Rather than generating simple, static polygonal meshes, **o5 Shape** delegates tasks to specialized sub-agents that write and execute procedural Blender (`bpy`) code, tune complex Geometry Node closures, calibrate PBR materials, and compose lighting setups.

```
                  ┌─────────────────────────────────────────────────┐
                  │                 User Prompt                     │
                  │   "A medieval monastery atop a pine-covered     │
                  │              cliff at sunset"                   │
                  └───────────────────────┬─────────────────────────┘
                                          │
                                          ▼
                      ┌───────────────────────────────────────┐
                      │          Coder Agent (Planner)        │
                      └───────┬───────────────────────┬───────┘
                              │                       │
              ┌───────────────┴────────┐     ┌────────┴──────────────┐
              ▼                        ▼     ▼                       ▼
    ┌───────────────────┐    ┌───────────────────┐    ┌───────────────────┐
    │ Tree Specialist   │    │ Building Designer │    │ Lighting & Sky    │
    │ (Albero / Foliage)│    │ (City / Facades)  │    │ (Sun / Atmosphere)│
    └─────────┬─────────┘    └─────────┬─────────┘    └─────────┬─────────┘
              │                        │                        │
              └────────────────────────┼────────────────────────┘
                                       │
                                       ▼
                      ┌───────────────────────────────────────┐
                      │    Headless Blender Engine (bpy)      │
                      │  - Geometry Node Rehydration          │
                      │  - PBR Material Shaders               │
                      │  - Multi-Angle Preview Rendering      │
                      └───────────────────┬───────────────────┘
                                          │
                                          ▼
                      ┌───────────────────────────────────────┐
                      │         Scene Reviewer Agent          │
                      │   - Visual Multimodal Inspection      │
                      │   - Scale & Collision Verification    │
                      └───────────────────┬───────────────────┘
                                          │
                                          ▼
                      ┌───────────────────────────────────────┐
                      │        Final Output Deliverables      │
                      │    [.blend Scene + .glb Previews]     │
                      └───────────────────────────────────────┘
```

---

## ✨ Key Features

### 1. 🤖 Multi-Agent Specialist Pipeline
- **Orchestration**: The lead **Coder Agent** plans the scene layout and commissions asset generation from domain-specific specialists.
- **Visual Feedback Loop**: Every attempt renders multi-angle perspective previews (`perspective`, `ground`, `topdown`) that sub-agents inspect before finalizing parameters.
- **Automated Scene Review**: A dedicated **Reviewer Agent** analyzes scale, composition, lighting balance, and grounding.

### 2. 🌲 Procedural Generation Engines
- **Albero Realistic Vegetation**: 90+ configurable parameters for realistic tree topologies (trunk noise, branch whorls, twig distribution, pine needles, wind simulation).
- **Stylized / Painterly Foliage**: 12 expressive presets with customizable canopy volume and leaf shaders.
- **Architectural Generation**: 29 photographic facade presets, modular floor stacking, and procedural layouts.
- **City & Urban Grids**: Street networks, sidewalks, pedestrian crossings, streetlights, and traffic simulation.
- **Terrain & Geology**: Multi-octave fractal displacement, Poisson-scattered rock fields, and volumetric clouds.

### 3. 🖥️ Interactive Explorer & Desktop Experience
- **Three.js WebGL Viewport**: Orbit, pan, measure, and inspect live 3D models directly within the Electron desktop interface.
- **Cross-Platform Installers**: Native standalone installers for Windows (`.exe`), macOS (`.dmg`), and Linux (`.AppImage`).
- **Zero-Dependency Bundle**: Bundles an optimized Python 3.11 runtime and Blender engine within the application package.

---

## 🏗️ Architecture & Tech Stack

| Layer | Technologies | Description |
| :--- | :--- | :--- |
| **Desktop Shell** | Electron 43, Node.js 22 | Native window management, lifecycle control, and IPC bridge |
| **Frontend UI** | React 19, Vite 6, Tailwind/CSS | Fast responsive UI, event streaming, and asset management |
| **3D Viewport** | Three.js, GLTFLoader | Interactive client-side 3D model rendering and measurement tools |
| **Backend Core** | Python 3.11, Flask, Werkzeug | Subprocess management, live JSON-RPC stdin/stdout IPC, Explorer server |
| **3D Engine** | Blender `bpy` 4.x / 5.x | Headless geometry nodes compilation, mesh evaluation, and Cycles/EEVEE rendering |
| **AI Layer** | Google Gemini 2.5 / LLM APIs | Agent reasoning, function calling, tool execution, and multimodal review |

---

## 📁 Repository Structure

```
o5-shape/
├── ai/                     # LLM Agent orchestration, tools, and context management
├── explorer/               # In-app WebGL explorer and local HTTP server
├── prompts/                # System prompts for coder, designers, and scene reviewer
│   └── generators/         # Domain-specific prompts (tree_albero, building, rock, etc.)
├── shape_tools/            # Procedural generator adapters, scene measurement, and preview tools
│   └── generators/         # Geometry node systems (Albero, Stylized Trees, Buildings, Rocks, etc.)
├── src/
│   ├── main/               # Electron main process & Python bridge
│   ├── preload/            # Electron secure IPC preload scripts
│   └── renderer/           # React 19 frontend UI & Three.js SceneViewer
├── docs/                   # Setup guides and architecture documentation
├── build_backend.py        # Automated standalone Python + bpy packager
├── electron-builder.yml    # Multi-platform distribution configuration
└── requirements.txt        # Python dependencies
```

---

## 🚀 Getting Started

### Prerequisites
- **Node.js** `>= 20.x` (Node 22 recommended)
- **Python** `3.11.x`
- **Blender `bpy` Wheel** (refer to [`docs/BPY_SETUP_GUIDE.md`](docs/BPY_SETUP_GUIDE.md))

### Installation

1. **Clone the repository**:
   ```bash
   git clone https://github.com/jay-sign/o5-shape-speedrun.git
   cd o5-shape-speedrun
   ```

2. **Install Node dependencies**:
   ```bash
   npm install
   ```

3. **Set up Python Virtual Environment**:
   ```bash
   python -m venv .venv
   
   # Windows:
   .\.venv\Scripts\activate
   # macOS / Linux:
   source .venv/bin/activate

   pip install -r requirements.txt
   ```

4. **Install `bpy`**:
   Download the matching `bpy` wheel from [Blender Builder](https://builder.blender.org/download/bpy/) and install:
   ```bash
   pip install path/to/bpy-*.whl
   ```

---

## 💻 Development & Packaging

### Run in Development Mode
```bash
npm run dev
```

### Build Frontend
```bash
npm run build
```

### Assemble Backend Standalone Bundle
```bash
npm run bundle
```

### Create Release Installers
```bash
# Windows (.exe)
npm run dist:win

# macOS (.dmg)
npm run dist:mac

# Linux (.AppImage)
npm run dist:linux
```

---

## 📄 License & Credits

- **Author**: Jay
- **Project**: o5 Shape
- **License**: MIT License
