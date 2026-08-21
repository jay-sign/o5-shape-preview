"""Export packed Blender images so a rebuilt workflow no longer needs its blend.

Usage:
    blender --background source.blend --python tools/extract_packed_images.py -- assets

The script only exports packed file images.  Generated/viewer images are
ignored.  It writes a small manifest that can be passed to a reconstruction
script or inspected by a human.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import bpy


def safe_filename(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._") or "image"


def main() -> None:
    if "--" not in sys.argv or len(sys.argv) <= sys.argv.index("--") + 1:
        raise SystemExit("Pass an output directory after '--'.")
    destination = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    manifest = []
    used_names: set[str] = set()

    for image in bpy.data.images:
        if image.packed_file is None or image.source != "FILE":
            continue
        filename = safe_filename(Path(image.filepath).name or image.name)
        stem, suffix = Path(filename).stem, Path(filename).suffix
        index = 2
        while filename.lower() in used_names:
            filename = f"{stem}_{index}{suffix}"
            index += 1
        used_names.add(filename.lower())
        path = destination / filename
        image.save(filepath=str(path))
        manifest.append(
            {
                "image": image.name,
                "file": filename,
                "source_path": image.filepath,
                "size": list(image.size),
                "colorspace": image.colorspace_settings.name,
            }
        )
        print(f"Exported {image.name} -> {path}")

    manifest_path = destination / "packed_images_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote {manifest_path}")


if __name__ == "__main__":
    main()
