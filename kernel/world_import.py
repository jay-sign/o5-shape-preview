"""Bring a world the user already has into a project, in whatever form it is (physics XML, Blender, glTF, image, SVG).

The file is copied to the form's standard name, the previous file of that form is kept in ``history_dir``, forms that
were *made from* the old one (a physics model compiled from the old Blender scene) are retired so they are rebuilt from
the new one, and ``world.json`` is rewritten to describe what is there now.

Only paths are used so kernels and child processes can import this module.
"""
from __future__ import annotations

import re
import shutil
import struct
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from .world_manifest import FORM_FILES, WorldManifest, derive_from_mjcf, detect_forms, load_manifest, write_manifest

EXT_FORM = {".xml": "mjcf", ".mjcf": "mjcf", ".blend": "blender", ".glb": "gltf", ".png": "raster2d", ".svg": "svg2d"}
DERIVED = {"blender": ("mjcf", "gltf")}        # forms that are compiled/exported from this one
MAX_BYTES = 500_000_000


class WorldImportError(ValueError):
    """The file cannot be used as a world; the message says why and what to do instead."""


def form_of(path: str | Path) -> str:
    ext = Path(path).suffix.lower()
    if ext in (".jpg", ".jpeg", ".webp", ".bmp"):
        return "raster2d"        # converted to PNG on import
    if ext == ".gltf":
        raise WorldImportError("A .gltf file refers to other files; export it as a single .glb and import that.")
    try:
        return EXT_FORM[ext]
    except KeyError:
        raise WorldImportError(f"{Path(path).name}: not a world file. Use .xml (MuJoCo), .blend, .glb, .png or .svg.") from None


def _check(src: Path, form: str) -> None:
    head = src.read_bytes()[:64] if src.stat().st_size else b""
    if not head:
        raise WorldImportError(f"{src.name} is empty.")
    if form == "mjcf":
        try:
            root = ET.parse(src).getroot()
        except ET.ParseError as exc:
            raise WorldImportError(f"{src.name} is not valid XML: {exc}") from None
        if root.tag != "mujoco":
            raise WorldImportError(f"{src.name} is XML but not a MuJoCo model (root <{root.tag}>, expected <mujoco>).")
    elif form == "blender" and not (head.startswith(b"BLENDER") or head.startswith(b"\x28\xb5\x2f\xfd") or head.startswith(b"\x1f\x8b")):
        raise WorldImportError(f"{src.name} does not look like a Blender file.")
    elif form == "gltf" and not head.startswith(b"glTF"):
        raise WorldImportError(f"{src.name} is not a binary glTF (.glb) file.")
    elif form == "raster2d" and src.suffix.lower() == ".png" and not head.startswith(b"\x89PNG"):
        raise WorldImportError(f"{src.name} is not a PNG image.")
    elif form == "svg2d":
        text = src.read_text(encoding="utf-8", errors="replace")
        if "<svg" not in text[:4096]:
            raise WorldImportError(f"{src.name} is not an SVG file.")


def _png_size(path: Path) -> tuple[int, int] | None:
    with path.open("rb") as f:
        head = f.read(24)
    if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
        return struct.unpack(">II", head[16:24])
    return None


def _svg_size(path: Path) -> tuple[float, float] | None:
    text = path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r'viewBox\s*=\s*"\s*[-\d.eE]+[ ,]+[-\d.eE]+[ ,]+([\d.eE]+)[ ,]+([\d.eE]+)', text)
    if not m:
        w, h = (re.search(rf'\b{k}\s*=\s*"([\d.]+)', text) for k in ("width", "height"))
        return (float(w.group(1)), float(h.group(1))) if w and h else None
    return float(m.group(1)), float(m.group(2))


def _to_png(src: Path, dst: Path) -> None:
    try:
        from PIL import Image
    except ImportError:
        raise WorldImportError("Converting this image needs Pillow; save it as a .png and import that.") from None
    Image.open(src).convert("RGBA").save(dst, "PNG")


def refresh_manifest(project_dir: str | Path, name: str | None = None, *, old: WorldManifest | None = None) -> WorldManifest | None:
    """Rewrite world.json from the forms that exist now (physics model preferred as the source of detail)."""
    root = Path(project_dir)
    forms = detect_forms(root)
    if not forms:
        return None
    if old is None:
        try:
            old = load_manifest(root)
        except Exception:
            old = None
    if "mjcf" in forms:
        m = derive_from_mjcf(root / forms["mjcf"])
    else:
        m = WorldManifest(name=(old.name if old else root.name or "world"))
        if "raster2d" in forms or "svg2d" in forms:
            m.dimension = "2d"
            m.gravity = None
            m.units = {"length": "px", "time": "s"}
            size = _png_size(root / forms["raster2d"]) if "raster2d" in forms else _svg_size(root / forms["svg2d"])
            if size:
                m.bounds = {"min": [0.0, 0.0], "max": [float(size[0]), float(size[1])]}
        if "blender" in forms or "gltf" in forms:
            m.dimension = "3d"
    if old and old.description:
        m.description = old.description
    if name:
        m.name = name
    m.forms = forms
    write_manifest(m, root)
    return m


def import_world(project_dir: str | Path, source: str | Path, *, history_dir: str | Path, form: str | None = None) -> dict:
    """Copy ``source`` into the project as its world in the matching form. Returns what changed."""
    src = Path(source)
    if not src.is_file():
        raise WorldImportError(f"{src} is not a file.")
    if src.stat().st_size > MAX_BYTES:
        raise WorldImportError(f"{src.name} is larger than {MAX_BYTES // 1_000_000} MB.")
    form = form or form_of(src)
    if form not in FORM_FILES:
        raise WorldImportError(f"unknown world form {form!r}")
    _check(src, form)
    root = Path(project_dir)
    root.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = Path(history_dir) / stamp
    retired: list[str] = []

    def keep(fname: str) -> None:
        f = root / fname
        if f.is_file():
            backup.mkdir(parents=True, exist_ok=True)
            shutil.move(str(f), str(backup / fname))
            retired.append(fname)

    target = root / FORM_FILES[form]
    keep(FORM_FILES[form])
    for derived in DERIVED.get(form, ()):
        keep(FORM_FILES[derived])
    try:
        prev = load_manifest(root)
    except Exception:
        prev = None
    keep("world.json")              # re-derived below from the forms that exist after the import
    if src.suffix.lower() in (".jpg", ".jpeg", ".webp", ".bmp"):
        _to_png(src, target)
    else:
        shutil.copyfile(src, target)
    manifest = refresh_manifest(root, old=prev)
    return {"form": form, "file": target.name, "forms": manifest.forms if manifest else {}, "retired": retired,
            "history": str(backup) if retired else None, "dimension": manifest.dimension if manifest else None}
