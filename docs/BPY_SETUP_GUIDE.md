# Using bpy as a Python Module

## 1. Check Python Version

Blender 5.x / 4.x requires **Python 3.11 (64-bit)**.

```bash
python --version
python -c "import platform; print(platform.architecture())"
```

Must show:
- `Python 3.11.x`
- `('64bit', 'WindowsPE')` (or `64bit` on macOS / Linux)

---

## 2. Download `.whl`

- **Stable Builds**: [https://builder.blender.org/download/bpy/](https://builder.blender.org/download/bpy/)
- **Daily Builds (Unstable)**: [https://builder.blender.org/download/daily/](https://builder.blender.org/download/daily/)
- **Archived / Official PyPI Index**: [https://download.blender.org/pypi/](https://download.blender.org/pypi/)

### Choose your platform build:
- **Architecture**: `x64` / `arm64` (Apple Silicon) / `win_amd64`
- **Python tag**: `cp311` (for Python 3.11)

**Example Windows Wheel:**
```
bpy-5.0.1-cp311-cp311-win_amd64.whl
```

---

## 3. Create & Activate Virtual Environment

```bash
# Windows
py -3.11 -m venv .venv
.venv\Scripts\activate

# macOS / Linux
python3.11 -m venv .venv
source .venv/bin/activate
```

---

## 4. Install Wheel & Dependencies

```bash
# Install the downloaded bpy wheel directly
pip install path/to/bpy-5.0.1-cp311-cp311-win_amd64.whl

# Install remaining project dependencies
pip install -r requirements.txt
```

---

## 5. Verify Installation

```python
import bpy
print("Blender version:", bpy.app.version)
```

If it prints `(5, 0, 1)` or `(4, 2, x)`, your environment is ready!
