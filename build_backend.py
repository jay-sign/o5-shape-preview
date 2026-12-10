"""
o5 Shape — Backend Bundle Builder (Complete & Standalone)

Assembles a 100% self-contained, portable backend-bundle/ directory:
1. Server entry points and runtime modules (server.py, world.py, shape/, tools/, kernel/, utils/)
2. AI framework, generators, reasoning modules, and prompt files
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
import zlib
import base64
import compileall
import subprocess
import tempfile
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
    # matplotlib (+ kiwisolver, contourpy, cycler, fontTools) is NOT skipped: the lab workflows, chart tools and
    # artifact fonts import it. Skipping it silently dropped every figure from the packaged app.
    "sympy", "mpmath",
    "playwright",
    "botocore", "boto3", "s3transfer", "aiobotocore",
    "Cython",
    "thinc", "blis", "srsly", "spacy", "cymem", "preshed", "murmurhash",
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

# development-only folders inside libs/ (tests, examples, generated outputs) that the app never imports
LIB_DEV_DIRS = ["tests", "examples", "outputs", "showcase", "docs", ".pytest_cache", ".github", "build", "dist"]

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
    clean_name = re.split(r'[-_.]', low)[0]
    for bl in BLACKLIST:
        bl_low = bl.lower()
        if low == bl_low or low.startswith(bl_low + "-") or low.startswith(bl_low + "_") or clean_name == bl_low:
            return False
    return True


def copy_tree_no_cache(src, dst, skip_names=None, skip_extensions=None, include_names=None):
    """Copy directory tree, skipping __pycache__, dev artifacts, etc."""
    src = Path(src)
    dst = Path(dst)
    dst.mkdir(parents=True, exist_ok=True)
    skip = set(skip_names or [])
    skip_exts = set(skip_extensions or [])
    include = set(include_names or [])
    for item in src.iterdir():
        if (
            (item.name in ("__pycache__", "models", "browsers", "_inspect", "reports", ".pytest_cache", ".idea", ".vscode", "server", ".credentials", "credentials", ".snapshots", "snapshots") and item.name not in include)
            or item.name in skip
            or item.suffix in (".pyc", ".pyo")
            or item.suffix in skip_exts
        ):
            continue
        target = dst / item.name
        if item.is_dir():
            copy_tree_no_cache(
                item,
                target,
                skip_names=skip_names,
                skip_extensions=skip_extensions,
                include_names=include_names,
            )
        else:
            try:
                shutil.copy2(item, target)
            except Exception:
                pass


def generate_prompts_data(bundle_dir: Path):
    """Embed all system prompts, knowledge docs, and generator docs into a compiled module."""
    prompts_dict = {}
    prompts_dir = ROOT / "prompts"
    if prompts_dir.exists():
        for f in prompts_dir.rglob("*.txt"):
            rel = f.relative_to(prompts_dir).as_posix()
            content = f.read_text(encoding="utf-8")
            compressed = base64.b64encode(zlib.compress(content.encode("utf-8"), 9)).decode("ascii")
            prompts_dict[rel] = compressed
            if rel.endswith(".txt"):
                prompts_dict[rel[:-4]] = compressed

    docs_dict = {}
    gen_dir = ROOT / "shape_tools" / "generators"
    if gen_dir.exists():
        for f in gen_dir.rglob("*.md"):
            rel = f.relative_to(gen_dir).as_posix()
            content = f.read_text(encoding="utf-8")
            compressed = base64.b64encode(zlib.compress(content.encode("utf-8"), 9)).decode("ascii")
            docs_dict[rel] = compressed

    code = f'''"""Embedded & compressed system prompts and documentation (auto-generated)."""
import zlib
import base64

_PROMPTS = {repr(prompts_dict)}
_DOCS = {repr(docs_dict)}

def _decompress(b64_str: str) -> str:
    return zlib.decompress(base64.b64decode(b64_str)).decode("utf-8")

def get_prompt(name: str) -> str | None:
    if not name:
        return None
    name_clean = name.replace("\\\\", "/").strip("/")
    if name_clean in _PROMPTS:
        return _decompress(_PROMPTS[name_clean])
    if name_clean.endswith(".txt") and name_clean[:-4] in _PROMPTS:
        return _decompress(_PROMPTS[name_clean[:-4]])
    if f"{{name_clean}}.txt" in _PROMPTS:
        return _decompress(_PROMPTS[f"{{name_clean}}.txt"])
    return None

def get_doc(name: str) -> str | None:
    if not name:
        return None
    name_clean = name.replace("\\\\", "/").strip("/")
    if name_clean in _DOCS:
        return _decompress(_DOCS[name_clean])
    return None

def has_prompt(name: str) -> bool:
    return get_prompt(name) is not None

def has_doc(name: str) -> bool:
    return get_doc(name) is not None
'''
    target = bundle_dir / "prompts_data.py"
    target.write_text(code, encoding="utf-8")
    print(f"  Generated {target.name} ({len(prompts_dict)} prompt keys, {len(docs_dict)} doc keys)")


def bundle_remote_runtime(bundle_dir: Path):
    """Archive lightweight pure-.py worker modules before stripping .py files so Kaggle execution works from packaged apps."""
    from tools.compute.safe_zip import DEFAULT_EXCLUDES, pack_job_bundle

    dirs = {}
    for sub in ("tools/compute", "shape_tools", "kernel", "kits"):
        p = bundle_dir / sub
        if p.is_dir():
            dirs[sub] = p
    for lib in ("agentforge", "cityflow", "evolab", "o5_studio"):
        p = bundle_dir / "libs" / lib / lib
        if p.is_dir():
            dirs[f"libs/{lib}/{lib}"] = p
    files = {}
    for f in ("tools/script_guard.py", "tools/tool_scope.py", "tools/fs_policy.py", "atomic_io.py", "libs_path.py"):
        fp = bundle_dir / f
        if fp.is_file():
            files[f] = fp

    out_zip = bundle_dir / "tools" / "compute" / "remote_runtime.zip"
    tmp_zip = out_zip.with_suffix(".tmp.zip")
    pack_job_bundle(
        tmp_zip,
        dirs=dirs,
        files=files,
        excludes=(
            *DEFAULT_EXCLUDES,
            "generators",
            "remote_runtime.zip",
            "remote_runtime.tmp.zip",
            "*.glb",
            "*.hdr",
            "*.blend",
            "ferrari_scan.npz",
            "three.min.js",
            "*.dll",
            "*.so",
            "*.dylib",
        ),
    )
    tmp_zip.replace(out_zip)
    print(f"  Packaged pure-Python Kaggle runtime archive: {out_zip.name} ({out_zip.stat().st_size / 1024:.0f} KB)")


def compile_and_strip_project_source(bundle_dir: Path):
    """Compile all project Python files to legacy .pyc and delete .py source. Docstrings are kept (optimize=1): tool descriptions are read from them."""
    print("  Compiling project modules to bytecode (.pyc; docstrings kept because tool descriptions come from them)...")

    project_subdirs = [
        "ai", "shape_tools", "reasoning_tools", "explorer",
        "shape", "tools", "kernel", "utils", "workflows", "kits",
    ]

    # 1. Compile root python files
    for f in list(bundle_dir.glob("*.py")):
        compileall.compile_file(str(f), legacy=True, optimize=1, force=True, quiet=1)
        f.unlink()

    # 2. Compile project subdirectories
    for sdir in project_subdirs:
        target_path = bundle_dir / sdir
        if target_path.exists():
            compileall.compile_dir(str(target_path), maxlevels=20, legacy=True, optimize=1, force=True, quiet=1)
            # Remove all original .py files
            for py_file in target_path.rglob("*.py"):
                py_file.unlink()
            # Clean any leftover __pycache__ dirs
            for pycache in target_path.rglob("__pycache__"):
                shutil.rmtree(pycache, ignore_errors=True)


def assemble_sources(bundle: Path) -> None:
    """Copy every Python package and data folder the backend imports at run time into ``bundle`` (steps 2 to 7).

    Kept separate from ``main`` so a test can lay the bundle out exactly as the build does and run a workflow from it.
    """
    # 2. Copy Python source files (to be compiled)
    NOT_BACKEND = {"build_backend.py"}
    for f in sorted(ROOT.glob("*.py")):
        if f.name in NOT_BACKEND or f.name.startswith("_"):
            continue
        shutil.copy2(f, bundle / f.name)
        print(f"  Copied {f.name}")

    # 3. Copy ai/ module (keep desktop OAuth flows & runtime config; never ship .credentials or docs)
    print("  Copying ai/ module...")
    copy_tree_no_cache(ROOT / "ai", bundle / "ai", skip_names=["thirdparty", ".credentials"], skip_extensions=[".md", ".txt"])

    # 4. Copy shape_tools/ (excluding dev inspection tools, reports, out trace, and docs)
    print("  Copying shape_tools/...")
    copy_tree_no_cache(
        ROOT / "shape_tools",
        bundle / "shape_tools",
        skip_names=["_inspect", "reports", "out"],
        skip_extensions=[".md", ".txt"],
    )
    # Preserve unpacked runtime textures needed by Building Generator / materials.facade()
    bld_tex_src = ROOT / "shape_tools" / "generators" / "Building Generator" / "python_api" / "out" / "textures"
    if bld_tex_src.is_dir():
        copy_tree_no_cache(
            bld_tex_src,
            bundle / "shape_tools" / "generators" / "Building Generator" / "python_api" / "out" / "textures",
        )

    # 5. Copy reasoning_tools/
    print("  Copying reasoning_tools/...")
    copy_tree_no_cache(ROOT / "reasoning_tools", bundle / "reasoning_tools", skip_extensions=[".md", ".txt"])

    # 6. Copy explorer/
    if (ROOT / "explorer").exists():
        print("  Copying explorer/ module & web assets...")
        copy_tree_no_cache(ROOT / "explorer", bundle / "explorer", skip_extensions=[".md", ".txt"])

    # 7. Copy prompt templates that Agent.with_context() loads by filename.
    # prompts_data.py below is used by generator documentation tools, but does
    # not replace these runtime prompt files (including the .md templates).
    print("  Copying runtime prompts/...")
    copy_tree_no_cache(ROOT / "prompts", bundle / "prompts")

    # kernel/models contains application Python modules, unlike large model
    # weight directories that should stay excluded from portable bundles.
    print("  Copying required runtime modules...")
    for module_name in ("shape", "tools", "kernel", "utils", "workflows"):
        options = {"include_names": ["models"]} if module_name == "kernel" else {}
        copy_tree_no_cache(
            ROOT / module_name,
            bundle / module_name,
            skip_extensions=[".md", ".txt"],
            **options,
        )
    # Keep CATALOG.md & compact API cheatsheet readable in packaged builds (tools/*.md is otherwise skipped)
    catalog_md = ROOT / "tools" / "CATALOG.md"
    if catalog_md.is_file():
        (bundle / "tools").mkdir(parents=True, exist_ok=True)
        shutil.copy2(catalog_md, bundle / "tools" / "CATALOG.md")
    cheatsheet_md = ROOT / "docs" / "API_CHEATSHEET.md"
    if cheatsheet_md.is_file():
        (bundle / "docs").mkdir(parents=True, exist_ok=True)
        shutil.copy2(cheatsheet_md, bundle / "docs" / "API_CHEATSHEET.md")

    # kits/ holds the domain workflows' code and PLAYBOOK.md files (the playbooks are .md, so no extension is skipped)
    print("  Copying kits/...")
    copy_tree_no_cache(ROOT / "kits", bundle / "kits")

    # libs/ holds the engines (agentforge, cityflow, evolab, o5_studio); libs_path.py finds them next to the code.
    print("  Copying libs/...")
    copy_tree_no_cache(ROOT / "libs", bundle / "libs", skip_names=LIB_DEV_DIRS)


def _copy_posix_python_runtime(
    python_dst: Path,
    py_ver: str,
    *,
    sys_python: Path = SYS_PYTHON,
    venv: Path = VENV,
) -> Path:
    """Copy a relocatable POSIX Python binary, shared libs (libpython*), and stdlib."""
    bin_src = sys_python / "bin" if (sys_python / "bin").exists() else venv / "bin"
    bin_dst = python_dst / "bin"
    bin_dst.mkdir(parents=True, exist_ok=True)

    candidates = [
        bin_src / py_ver,
        bin_src / "python3",
        bin_src / "python",
        venv / "bin" / py_ver,
        venv / "bin" / "python3",
    ]
    if sys_python == SYS_PYTHON:
        candidates.append(getattr(sys, "_base_executable", None))
    real_py = None
    for cand in candidates:
        if not cand:
            continue
        p = Path(cand)
        if p.exists():
            resolved = p.resolve()
            if resolved.is_file():
                real_py = resolved
                break
    if real_py is None:
        raise FileNotFoundError(f"Could not locate POSIX Python binary under {sys_python} or {venv}")

    primary_bin = bin_dst / py_ver
    shutil.copy2(real_py, primary_bin)
    os.chmod(primary_bin, 0o755)
    for alias in ("python3", "python"):
        alias_path = bin_dst / alias
        if alias_path.exists() or alias_path.is_symlink():
            alias_path.unlink()
        try:
            alias_path.symlink_to(py_ver)
        except OSError:
            shutil.copy2(primary_bin, alias_path)
            os.chmod(alias_path, 0o755)

    # Copy shared libraries (libpython3.11.so* / libpython3.11.dylib / OpenSSL / etc.)
    # that live alongside lib/python3.11 in sys_python/lib.
    sys_lib_dir = sys_python / "lib"
    dst_lib_dir = python_dst / "lib"
    dst_lib_dir.mkdir(parents=True, exist_ok=True)
    if sys_lib_dir.is_dir():
        shared_items = [
            item for item in sorted(sys_lib_dir.iterdir())
            if (not item.is_dir() or item.is_symlink())
            and (".dylib" in item.name or item.name.endswith(".so") or ".so." in item.name)
        ]
        # Copy real shared library files first, then relative sibling symlinks.
        for item in shared_items:
            if item.is_symlink():
                link_target = Path(os.readlink(item))
                if not link_target.is_absolute() and link_target.parent == Path("."):
                    continue
            dst_file = dst_lib_dir / item.name
            shutil.copy2(item, dst_file)
            try:
                os.chmod(dst_file, 0o755)
            except OSError:
                pass
        for item in shared_items:
            if not item.is_symlink():
                continue
            link_target = Path(os.readlink(item))
            if not link_target.is_absolute() and link_target.parent == Path("."):
                dst_link = dst_lib_dir / item.name
                if dst_link.exists() or dst_link.is_symlink():
                    dst_link.unlink()
                try:
                    dst_link.symlink_to(link_target.name)
                except OSError:
                    shutil.copy2(item, dst_link)

    if IS_MAC and (sys_python / "Python").is_file() and not list(dst_lib_dir.glob("libpython*")):
        print(
            "  WARNING: Detected macOS Framework Python without libpython*.dylib; "
            "for redistributable builds use uv / python-build-standalone (python 3.11)."
        )

    lib_src = sys_lib_dir / py_ver if (sys_lib_dir / py_ver).exists() else sys_lib_dir
    lib_dst = dst_lib_dir / py_ver
    if lib_src.exists():
        copy_tree_no_cache(lib_src, lib_dst, skip_names=STDLIB_SKIP)

    return lib_dst / "site-packages"


def verify_bundle_runtime(bundle_dir: Path, python_dst: Path, sp_dst: Path) -> None:
    """Smoke-test the assembled bundled interpreter in isolation before packaging."""
    exe = python_dst / "python.exe" if IS_WIN else python_dst / "bin" / "python3"
    if not exe.exists():
        raise RuntimeError(f"Bundled Python executable missing: {exe}")

    sys_prefix_low = str(SYS_PYTHON.resolve()).lower()
    venv_low = str(VENV.resolve()).lower()
    path_parts = [
        p for p in os.environ.get("PATH", "").split(os.pathsep)
        if p and sys_prefix_low not in p.lower() and venv_low not in p.lower()
    ]
    clean_env = {
        "PYTHONHOME": str(python_dst),
        "PYTHONPATH": f"{bundle_dir}{os.pathsep}{sp_dst}",
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "MPLBACKEND": "Agg",
        "MPLCONFIGDIR": str(Path(tempfile.gettempdir()) / "o5_bundle_verify_mpl"),
        "PATH": os.pathsep.join([str(exe.parent), *path_parts]),
    }
    for key in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME", "TMPDIR", "USERPROFILE", "HOMEDRIVE", "HOMEPATH"):
        if os.environ.get(key):
            clean_env[key] = os.environ[key]
    if IS_LINUX:
        lib_dir = str(python_dst / "lib")
        existing = os.environ.get("LD_LIBRARY_PATH", "")
        clean_env["LD_LIBRARY_PATH"] = f"{lib_dir}{os.pathsep}{existing}" if existing else lib_dir
    elif IS_MAC:
        lib_dir = str(python_dst / "lib")
        existing = os.environ.get("DYLD_FALLBACK_LIBRARY_PATH", "")
        clean_env["DYLD_FALLBACK_LIBRARY_PATH"] = f"{lib_dir}{os.pathsep}{existing}" if existing else lib_dir

    probe = (
        "import sys, ssl, sqlite3, ctypes, json; "
        "from pathlib import Path; "
        f"assert Path(sys.prefix).resolve() == Path({str(python_dst)!r}).resolve(), sys.prefix; "
        "import numpy, scipy, pandas, sklearn, mujoco, bpy, server; "
        "sys.stderr.write(json.dumps({'ok': True, 'prefix': sys.prefix, 'bpy': bpy.app.version_string}) + '\\n')"
    )
    print("  Verifying bundled runtime imports (isolated env)...")
    res = subprocess.run([str(exe), "-c", probe], cwd=str(bundle_dir), env=clean_env, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(
            f"Bundled runtime verification failed (exit {res.returncode}):\n"
            f"STDOUT:\n{res.stdout[-1500:]}\nSTDERR:\n{res.stderr[-2500:]}"
        )
    print(f"  [OK] {res.stderr.strip().splitlines()[-1]}")


def main():
    print("=" * 60)
    print(f"o5 Shape — Assembling Hardened Standalone backend-bundle/ ({sys.platform})")
    print("=" * 60)

    # 1. Clean previous bundle
    if BUNDLE.exists():
        print(f"Cleaning previous bundle...")
        shutil.rmtree(BUNDLE)
    BUNDLE.mkdir()

    assemble_sources(BUNDLE)

    # 8. Embed Prompts & Documentation into compiled module
    print("  Embedding system prompts & docs into prompts_data...")
    generate_prompts_data(BUNDLE)

    # 8b. Archive lightweight pure-Python worker modules before stripping sources
    bundle_remote_runtime(BUNDLE)

    # 9. Compile project sources to .pyc & strip all .py source files
    compile_and_strip_project_source(BUNDLE)

    # 10. Copy Standalone Python Runtime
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
        sp_dst = _copy_posix_python_runtime(python_dst, py_ver)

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

    # Do not write pyvenv.cfg: python_dst already carries full stdlib + site-packages
    # as a standalone PYTHONHOME, whereas pyvenv.cfg forces sys.prefix up to parent dirs.

    # 10. Audit project source files
    py_files_left = [
        str(p.relative_to(BUNDLE))
        for p in BUNDLE.rglob("*.py")
        if not str(p).startswith(str(python_dst))
    ]
    txt_files_left = [
        str(p.relative_to(BUNDLE))
        for p in BUNDLE.rglob("*.txt")
        if not str(p).startswith(str(python_dst))
    ]
    md_files_left = [
        str(p.relative_to(BUNDLE))
        for p in BUNDLE.rglob("*.md")
        if not str(p).startswith(str(python_dst))
    ]

    creds_files_left = [
        str(p.relative_to(BUNDLE))
        for p in BUNDLE.rglob("*.json")
        if "credentials" in str(p).lower() and not str(p).startswith(str(python_dst))
    ]
    server_dir_left = (BUNDLE / "server").exists()

    print("\n--- Security & Hardening Audit ---")
    print(f"  Project .py source files remaining:   {len(py_files_left)}")
    print(f"  Project .txt prompt files remaining: {len(txt_files_left)}")
    print(f"  Project .md doc files remaining:    {len(md_files_left)}")
    print(f"  Credentials files in bundle:        {len(creds_files_left)}")
    print(f"  Server directory in bundle:         {'YES (ERROR)' if server_dir_left else '0 (Clean)'}")

    if py_files_left or creds_files_left or server_dir_left:
        if py_files_left:
            print(f"  WARNING: Unstripped .py files: {py_files_left[:5]}")
        if creds_files_left:
            print(f"  WARNING: Leaked credentials files: {creds_files_left[:5]}")
        if server_dir_left:
            print("  WARNING: server/ directory leaked into bundle!")
        if creds_files_left or server_dir_left:
            raise RuntimeError("Security audit failed — credentials or server directory present in bundle.")
    else:
        print("  [OK] 100% hardened: All source code compiled and ZERO credentials shipped!")

    if not os.environ.get("O5_SKIP_BUNDLE_VERIFY"):
        verify_bundle_runtime(BUNDLE, python_dst, sp_dst)

    # 11. Final Report
    total_size = 0
    file_count = 0
    for root_dir, dirs, files in os.walk(BUNDLE):
        for f in files:
            total_size += os.path.getsize(os.path.join(root_dir, f))
            file_count += 1

    print()
    print(f"Hardened Standalone Bundle assembled: {BUNDLE}")
    print(f"  Files: {file_count:,}")
    print(f"  Size:  {total_size / (1024*1024):.1f} MB")
    print("=" * 60)


if __name__ == "__main__":
    main()
