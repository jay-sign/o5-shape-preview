"""
o5 Shape — Backend Bundle Builder (Complete & Standalone)

Assembles a 100% self-contained, portable backend-bundle/ directory:
1. Server entry points (server.py, shape.py)
2. AI framework & tools (ai/, prompts/, knowledge_base/)
3. True Standalone Python 3.11 Runtime:
   - Base Python EXEs & DLLs (python.exe, python311.dll, etc.)
   - Standard Library (Lib/)
   - C Extension DLLs (DLLs/)
   - Lean site-packages with bpy 5.0 and runtime dependencies
"""

import os
import sys
import shutil
import re
from pathlib import Path

ROOT = Path(__file__).parent.resolve()
BUNDLE = ROOT / "backend-bundle"
VENV = ROOT / ".venv"
SYS_PYTHON = Path(sys.base_prefix)
IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")

if IS_WIN:
    SP_SRC = VENV / "Lib" / "site-packages"
    if not SP_SRC.exists():
        SP_SRC = VENV / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages"
else:
    SP_SRC = VENV / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages"
    if not SP_SRC.exists():
        SP_SRC = VENV / "Lib" / "site-packages"

# Packages to ALWAYS SKIP from site-packages (heavy, unused at runtime)
BLACKLIST = {
    "torch", "torchvision", "torchaudio", "torchgen",
    "nvidia", "triton", "functorch",
    "transformers", "tokenizers", "safetensors", "sentencepiece",
    "tensorflow", "keras", "jax", "flax",
    "matplotlib", "mpl_toolkits", "kiwisolver", "contourpy", "cycler",
    "sympy", "mpmath",
    "scipy",
    "sklearn", "scikit_learn",
    "pandas",
    "playwright",
    "botocore", "boto3", "s3transfer", "aiobotocore",
    "Cython",
    "thinc", "blis", "srsly", "spacy", "cymem", "preshed", "murmurhash",
    "fontTools",
    "setuptools", "pip", "wheel", "_distutils_hack", "pkg_resources",
    "distutils-precedence.pth",
    "pyinstaller", "PyInstaller", "pyinstaller_hooks_contrib",
    "altgraph", "pefile", "pywin32_ctypes",
    "test", "tests", "testing",
    "telethon",
    "hf_xet",
    "cv2", "opencv",
    "IPython", "ipykernel", "ipywidgets", "jupyter",
    "docutils",
    "google_cloud",
}

STDLIB_SKIP = {
    "site-packages",
    "test",
    "tests",
    "idlelib",
    "tkinter",
    "turtledemo",
    "distutils",
    "ensurepip",
    "venv",
    "__pycache__",
}


def should_copy_sp(name):
    """Decide if a site-packages item should be copied."""
    low = name.lower()
    if low == "__pycache__" or low.endswith((".pyc", ".pyo")):
        return False
    # Extract base package name (e.g. 'trafilatura-2.1.0.dist-info' -> 'trafilatura')
    clean_name = re.split(r'[-_.]', low)[0]
    for bl in BLACKLIST:
        bl_low = bl.lower()
        if low == bl_low or low.startswith(bl_low + "-") or low.startswith(bl_low + "_") or clean_name == bl_low:
            return False
    return True


def copy_tree_no_cache(src, dst, skip_names=None):
    """Copy directory tree, skipping __pycache__, .pyc files, models, browsers, etc."""
    src = Path(src)
    dst = Path(dst)
    dst.mkdir(parents=True, exist_ok=True)
    skip = set(skip_names or [])
    for item in src.iterdir():
        if item.name in ("__pycache__", "models", "browsers") or item.name in skip or item.suffix in (".pyc", ".pyo"):
            continue
        target = dst / item.name
        if item.is_dir():
            copy_tree_no_cache(item, target, skip_names=skip_names)
        else:
            try:
                shutil.copy2(item, target)
            except Exception:
                pass


def main():
    print("=" * 60)
    print(f"o5 Shape — Assembling Standalone backend-bundle/ ({sys.platform})")
    print("=" * 60)

    # 1. Clean previous bundle
    if BUNDLE.exists():
        print(f"Cleaning previous bundle...")
        shutil.rmtree(BUNDLE)
    BUNDLE.mkdir()

    # 2. Copy Python source files
    NOT_BACKEND = {"build_backend.py"}
    for f in sorted(ROOT.glob("*.py")):
        if f.name in NOT_BACKEND or f.name.startswith("_"):
            continue
        shutil.copy2(f, BUNDLE / f.name)
        print(f"  Copied {f.name}")

    # 3. Copy ai/ module
    print("  Copying ai/ module...")
    copy_tree_no_cache(ROOT / "ai", BUNDLE / "ai")

    # 4. Copy shape_tools/
    print("  Copying shape_tools/...")
    copy_tree_no_cache(ROOT / "shape_tools", BUNDLE / "shape_tools")

    # 5. Copy reasoning_tools/
    print("  Copying reasoning_tools/...")
    copy_tree_no_cache(ROOT / "reasoning_tools", BUNDLE / "reasoning_tools")

    # 6. Copy prompts/
    print("  Copying prompts/...")
    copy_tree_no_cache(ROOT / "prompts", BUNDLE / "prompts")

    # 7. Copy knowledge_base/
    if (ROOT / "knowledge_base").exists():
        print("  Copying knowledge_base/...")
        copy_tree_no_cache(ROOT / "knowledge_base", BUNDLE / "knowledge_base")

    # 8. Copy explorer/
    if (ROOT / "explorer").exists():
        print("  Copying explorer/ module & web assets...")
        copy_tree_no_cache(ROOT / "explorer", BUNDLE / "explorer")

    # 9. Copy Standalone Python Runtime
    print(f"  Copying Python Runtime ({sys.platform})...")
    python_dst = BUNDLE / "python"
    python_dst.mkdir(parents=True, exist_ok=True)

    py_ver = f"python{sys.version_info.major}.{sys.version_info.minor}"

    if IS_WIN:
        # Windows Runtime Copy
        for item in SYS_PYTHON.iterdir():
            low = item.name.lower()
            if low in ("python.exe", "pythonw.exe", "python3.dll", "python311.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
                shutil.copy2(item, python_dst / item.name)

        scripts_dst = python_dst / "Scripts"
        scripts_dst.mkdir(parents=True, exist_ok=True)
        for item in python_dst.iterdir():
            if item.is_file():
                shutil.copy2(item, scripts_dst / item.name)

        stdlib_src = SYS_PYTHON / "Lib"
        stdlib_dst = python_dst / "Lib"
        copy_tree_no_cache(stdlib_src, stdlib_dst, skip_names=STDLIB_SKIP)

        dlls_src = SYS_PYTHON / "DLLs"
        if dlls_src.exists():
            copy_tree_no_cache(dlls_src, python_dst / "DLLs")

        sp_dst = python_dst / "Lib" / "site-packages"
    else:
        # macOS / Linux Runtime Copy
        bin_src = VENV / "bin" if (VENV / "bin").exists() else SYS_PYTHON / "bin"
        bin_dst = python_dst / "bin"
        bin_dst.mkdir(parents=True, exist_ok=True)
        if bin_src.exists():
            for item in bin_src.iterdir():
                if item.name.startswith("python") or item.name in ("python", "python3", f"python{sys.version_info.major}.{sys.version_info.minor}"):
                    shutil.copy2(item, bin_dst / item.name)
                    try:
                        os.chmod(bin_dst / item.name, 0o755)
                    except Exception:
                        pass

        lib_src = SYS_PYTHON / "lib" / py_ver if (SYS_PYTHON / "lib" / py_ver).exists() else SYS_PYTHON / "lib"
        lib_dst = python_dst / "lib" / py_ver
        if lib_src.exists():
            copy_tree_no_cache(lib_src, lib_dst, skip_names=STDLIB_SKIP)

        sp_dst = python_dst / "lib" / py_ver / "site-packages"

    # Filtered site-packages with bpy
    print("  Copying site-packages (bpy + dependencies)...")
    sp_dst.mkdir(parents=True, exist_ok=True)

    copied_count = 0
    skipped = []

    if SP_SRC.exists():
        for item in sorted(SP_SRC.iterdir()):
            if not should_copy_sp(item.name):
                skipped.append(item.name)
                continue

            target = sp_dst / item.name
            if item.is_dir():
                copy_tree_no_cache(item, target)
            else:
                shutil.copy2(item, target)
            copied_count += 1

    print(f"    Copied {copied_count} packages")
    print(f"    Skipped {len(skipped)} packages")

    # Ensure numpy is included for bpy
    if SP_SRC.exists():
        for np_name in ("numpy", "numpy.libs"):
            src_np = SP_SRC / np_name
            dst_np = sp_dst / np_name
            if src_np.exists() and not dst_np.exists():
                print(f"  Copying {np_name}...")
                copy_tree_no_cache(src_np, dst_np)

    # Standalone pyvenv.cfg
    cfg_content = f"""home = .
include-system-site-packages = false
version = {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}
executable = python.exe if IS_WIN else python3
command = python
"""
    with open(python_dst / "pyvenv.cfg", "w", encoding="utf-8") as f:
        f.write(cfg_content)

    # 7. Final Report
    total_size = 0
    file_count = 0
    for root_dir, dirs, files in os.walk(BUNDLE):
        for f in files:
            total_size += os.path.getsize(os.path.join(root_dir, f))
            file_count += 1

    print()
    print(f"Standalone Bundle assembled: {BUNDLE}")
    print(f"  Files: {file_count:,}")
    print(f"  Size:  {total_size / (1024*1024):.1f} MB")
    print("=" * 60)


if __name__ == "__main__":
    main()
