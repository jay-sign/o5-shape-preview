# o5 Shape — Build Guide

## Quick Start

Open PowerShell in the project folder and run:

```powershell
npm run pack
```

That's it. Your installer will appear at:

```
dist/o5 Shape Setup 1.0.0.exe
```

---

## What The Build Does (3 Steps)

The `npm run pack` command runs 3 things in order:

| Step | What it does | Time |
|:-----|:------------|:-----|
| `npm run bundle` | Copies Python runtime + backend code into `backend-bundle/` | ~3-5 min |
| `npm run build` | Compiles the Electron UI (React → production JS/CSS) | ~5 sec |
| `electron-builder --win` | Packages everything into an NSIS `.exe` installer | ~5-8 min |

Total build time: **~10-15 minutes**

---

## Available Commands

| Command | When to use |
|:--------|:------------|
| `npm run pack` | **Full build from scratch** — bundles Python backend + builds UI + creates installer |
| `npm run pack:quick` | **UI-only changes** — skips Python bundling, just rebuilds UI and creates installer. Use when you only changed React/CSS code. |
| `npm run bundle` | **Backend only** — just assembles `backend-bundle/` without building the installer. Good for testing. |
| `npm run dev` | **Development mode** — runs the app with hot reload (no installer needed). |

---

## What Gets Included vs Excluded

### Included Automatically (Required)

| Component | Size | Why |
|:----------|:-----|:----|
| `bpy` (Blender 5.0 engine) | ~605 MB | Core 3D generation engine |
| Python 3.11 runtime | ~45 MB | Runs the backend |
| Python standard library | ~90 MB | Required by Python |
| `aiohttp`, `requests`, `pydantic` | ~30 MB | API communication |
| `llama_cpp` | ~20 MB | Local LLM inference engine |
| `ai/` module | ~50 MB | Your AI framework code |
| `prompts/` | ~0.1 MB | Prompt templates |
| `knowledge_base/` | ~0.04 MB | Blender docs reference |

### Excluded Automatically (Saves ~10 GB)

| Component | Size Saved | Why excluded |
|:----------|:-----------|:-------------|
| Local LLM model weights (`ai/local_llms/models/`) | **~9.3 GB** | Huge `.gguf` files. Users download these on first use. |
| Chromium browser (`ai/tools/thirdparty/browsers/`) | **~393 MB** | Only needed for web scraping features |
| `torch` / PyTorch | **~436 MB** | Not used at runtime |
| `playwright` | **~100 MB** | Browser automation, not needed |
| `transformers` | **~45 MB** | HuggingFace lib, not needed |
| `matplotlib`, `scipy`, `pandas` | **~50 MB** | Data science libs, not needed |
| Various dev tools | **~100 MB** | `pip`, `setuptools`, `PyInstaller`, etc. |

---

## Including Local LLM Models (Optional)

> [!IMPORTANT]
> Including models makes the installer **MUCH** bigger (up to +9.3 GB).
> Only do this if you want a fully offline installer.

### Your Available Models

| Model | Size | File |
|:------|:-----|:-----|
| LFM2-8B-A1B | 4.8 GB | `LFM2-8B-A1B-Q4_K_M.gguf` |
| Qwen3-4B | 2.4 GB | `Qwen_Qwen3-4B-Q4_K_M.gguf` |
| Qwen3-1.7B | 1.2 GB | `Qwen_Qwen3-1.7B-Q4_K_M.gguf` |

### How to Include Models

Open [`build_backend.py`](file:///c:/Users/91907/Desktop/Job%20Stuff/o5%20Shape%20Presentation/build_backend.py) and find this line (~line 89):

```python
if item.name in ("__pycache__", "models", "browsers") or item.name in skip or item.suffix in (".pyc", ".pyo"):
```

Remove `"models"` from that list:

```python
if item.name in ("__pycache__", "browsers") or item.name in skip or item.suffix in (".pyc", ".pyo"):
```

Then rebuild: `npm run pack`

### Include Only Specific Models

If you only want one model (e.g. the smallest Qwen3-1.7B), keep the `"models"` exclusion, and add this after line 126 in `build_backend.py`:

```python
    # Copy specific local LLM model
    models_dst = BUNDLE / "ai" / "local_llms" / "models"
    models_dst.mkdir(parents=True, exist_ok=True)
    model_file = ROOT / "ai" / "local_llms" / "models" / "Qwen_Qwen3-1.7B-Q4_K_M.gguf"
    if model_file.exists():
        print("  Copying Qwen3-1.7B model...")
        shutil.copy2(model_file, models_dst / model_file.name)
```

---

## Including Browser Binaries (Optional)

> [!NOTE]
> The browser is only needed for web scraping / page snapshot tools.
> Most users don't need this. Adds ~393 MB.

Open [`build_backend.py`](file:///c:/Users/91907/Desktop/Job%20Stuff/o5%20Shape%20Presentation/build_backend.py) and find this line (~line 89):

```python
if item.name in ("__pycache__", "models", "browsers") or item.name in skip or item.suffix in (".pyc", ".pyo"):
```

Remove `"browsers"` from that list:

```python
if item.name in ("__pycache__", "models") or item.name in skip or item.suffix in (".pyc", ".pyo"):
```

---

## Bumping the Version Number

Before a new release, update the version in [`package.json`](file:///c:/Users/91907/Desktop/Job%20Stuff/o5%20Shape%20Presentation/package.json):

```json
"version": "1.1.0",
```

The installer filename will automatically become `o5 Shape Setup 1.1.0.exe`.

---

## Build Output Reference

After a successful build, you'll find these in `dist/`:

| File | What it is |
|:-----|:-----------|
| `o5 Shape Setup X.X.X.exe` | **The installer** — share this file. Double-click installs instantly. |
| `win-unpacked/` | **Portable version** — run `o5 Shape.exe` directly without installing. |
| `builder-debug.yml` | Build log (ignore) |
| `*.blockmap` | Auto-update metadata (ignore) |

---

## Installer Behavior

The installer is configured as a **one-click install** (like Discord, VS Code, Slack):

- Installs to `%LOCALAPPDATA%\Programs\o5-shape\` (no admin needed)
- Creates Desktop shortcut + Start Menu entry
- Auto-launches the app after install
- Clean uninstaller available in Windows Settings → Apps

---

## Troubleshooting

### Build fails with `npm run bundle`
Make sure your Python venv is set up:
```powershell
.venv\Scripts\python.exe --version   # should show Python 3.11.x
```

### Build fails with `electron-builder`
Make sure node_modules are installed:
```powershell
npm install
```

### App launches but backend doesn't start
Check that `backend-bundle/python/python.exe` exists and all site-packages are there:
```powershell
backend-bundle\python\python.exe -c "import bpy; print(bpy.app.version_string)"
```

### Need to completely rebuild
Delete the old bundle and dist, then rebuild:
```powershell
Remove-Item backend-bundle -Recurse -Force
Remove-Item dist -Recurse -Force
npm run pack
```

---

## Key Files

| File | Purpose |
|:-----|:--------|
| [`build_backend.py`](file:///c:/Users/91907/Desktop/Job%20Stuff/o5%20Shape%20Presentation/build_backend.py) | Assembles the Python backend bundle (what to include/exclude) |
| [`electron-builder.yml`](file:///c:/Users/91907/Desktop/Job%20Stuff/o5%20Shape%20Presentation/electron-builder.yml) | Installer configuration (icon, shortcuts, install behavior) |
| [`package.json`](file:///c:/Users/91907/Desktop/Job%20Stuff/o5%20Shape%20Presentation/package.json) | Version number and build scripts |
| [`src/main/pythonBridge.js`](file:///c:/Users/91907/Desktop/Job%20Stuff/o5%20Shape%20Presentation/src/main/pythonBridge.js) | How Electron launches Python in dev vs production |
