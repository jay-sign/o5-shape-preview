"""``world.json``: the semantic description of a world, independent of its file forms.

A world can exist as MJCF (``world.xml``), Blender (``scene.blend``), glTF (``scene.glb``) or a
2D form, depending on the project. ``world.json`` is the one place that says what the world *is*:
its dimensionality, units, gravity, bounds, which forms exist, and the named things in it with
roles. Experiments and workflows ask this layer ("is there a ramp?", "how big is the floor?")
instead of parsing a particular file format.

It is derived from the primary form when absent and travels with the world bundle, so every
experiment's pinned snapshot includes it.
"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

FORM_FILES = {"mjcf": "world.xml", "blender": "scene.blend", "gltf": "scene.glb", "raster2d": "world.png", "svg2d": "world.svg"}
ROLE_HINTS = (("floor", "ground"), ("ground", "ground"), ("terrain", "ground"), ("wall", "boundary"), ("ramp", "slope"),
              ("slope", "slope"), ("table", "support"), ("platform", "support"), ("light", "light"), ("camera", "camera"))


@dataclass
class Entity:
    id: str
    kind: str                       # body | geom | site | light | camera
    role: str = "object"
    tags: list[str] = field(default_factory=list)


@dataclass
class WorldManifest:
    version: int = 1
    name: str = "world"
    dimension: str = "3d"           # 3d | 2d | abstract
    units: dict[str, str] = field(default_factory=lambda: {"length": "m", "mass": "kg", "time": "s"})
    gravity: list[float] | None = None
    bounds: dict[str, list[float]] | None = None      # {"min": [...], "max": [...]} of the ground extent when known
    forms: dict[str, str] = field(default_factory=dict)
    entities: list[Entity] = field(default_factory=list)
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def find(self, role: str | None = None, tag: str | None = None) -> list[Entity]:
        return [e for e in self.entities if (role is None or e.role == role) and (tag is None or tag in e.tags)]


def _role(name: str, kind: str) -> str:
    low = name.lower()
    for hint, role in ROLE_HINTS:
        if hint in low:
            return role
    return kind if kind in ("light", "camera") else "object"


def detect_forms(world_dir: str | Path) -> dict[str, str]:
    root = Path(world_dir)
    return {form: fname for form, fname in FORM_FILES.items() if (root / fname).is_file()}


def derive_from_mjcf(xml_path: str | Path) -> WorldManifest:
    path = Path(xml_path)
    root = ET.parse(path).getroot()
    m = WorldManifest(name=root.get("model") or path.parent.name or "world")
    opt = root.find("option")
    if opt is not None and opt.get("gravity"):
        try:
            m.gravity = [float(x) for x in opt.get("gravity").split()]
        except ValueError:
            pass
    elif root.tag == "mujoco":
        m.gravity = [0.0, 0.0, -9.81]
    wb = root.find("worldbody")
    if wb is not None:
        for el in wb.iter():
            name = el.get("name")
            if el.tag in ("body", "geom", "site", "light", "camera") and name:
                role = _role(name, el.tag)
                m.entities.append(Entity(id=name, kind=el.tag, role=role, tags=[el.get("type")] if el.get("type") else []))
            if el.tag == "geom" and el.get("type") == "plane" and el.get("size") and m.bounds is None:
                try:
                    sx, sy = [float(x) for x in el.get("size").split()[:2]]
                    m.bounds = {"min": [-sx, -sy], "max": [sx, sy]}
                except ValueError:
                    pass
    m.forms = detect_forms(path.parent)
    return m


def write_manifest(manifest: WorldManifest, directory: str | Path) -> Path:
    out = Path(directory) / "world.json"
    out.write_text(json.dumps(manifest.to_dict(), indent=2), encoding="utf-8")
    return out


def load_manifest(directory: str | Path) -> WorldManifest | None:
    p = Path(directory) / "world.json"
    if not p.is_file():
        return None
    raw = json.loads(p.read_text(encoding="utf-8"))
    raw["entities"] = [Entity(**e) for e in raw.get("entities", [])]
    return WorldManifest(**{k: v for k, v in raw.items() if k in WorldManifest.__dataclass_fields__})


def ensure_manifest(directory: str | Path) -> WorldManifest | None:
    """Return the world's manifest, deriving and writing it from the primary form if missing (project-level call)."""
    existing = load_manifest(directory)
    if existing is not None:
        return existing
    xml = Path(directory) / "world.xml"
    if xml.is_file():
        manifest = derive_from_mjcf(xml)
    elif detect_forms(directory):
        from .world_import import refresh_manifest        # Blender, glTF and 2D worlds: dimension, units and bounds from the file
        return refresh_manifest(directory)
    else:
        return None
    write_manifest(manifest, directory)
    return manifest
