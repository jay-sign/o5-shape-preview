"""Overlays: what one experiment adds to or changes in its pinned world.

The pinned ``world/`` never changes. An experiment describes its own entities and tweaks as small JSON
files in ``overlays/`` (applied in filename order); ``compose`` produces the MJCF a solver should load.

Overlay file::

    {
      "gravity": [0, 0, -3.7],                                   # optional
      "set":    [{"name": "floor", "attrs": {"friction": "0.5 0.01 0.001"}}],   # add "tag": "geom" if the name is shared
      "add":    [{"parent": "worldbody", "tag": "body", "attrs": {"name": "ramp", "pos": "2 0 0"},
                  "children": [{"tag": "geom", "attrs": {"type": "box", "size": "1 0.5 0.1"}}]}],
      "remove": ["old_wall"]
    }

Asset file paths in the composed XML are made absolute (pointing into the pinned world), so the
composed file can live anywhere (app-data cache), not beside the world.
"""
from __future__ import annotations

import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ALLOWED_KEYS = {"gravity", "set", "add", "remove", "description"}
ASSET_DIR_ATTRS = ("meshdir", "texturedir", "assetdir")


class OverlayError(ValueError):
    pass


def overlay_files(overlays_dir: str | Path) -> list[Path]:
    d = Path(overlays_dir)
    return sorted(p for p in d.glob("*.json") if p.is_file()) if d.is_dir() else []


def overlays_hash(overlays_dir: str | Path) -> str | None:
    files = overlay_files(overlays_dir)
    if not files:
        return None
    h = hashlib.sha256()
    for p in files:
        h.update(p.name.encode()); h.update(p.read_bytes())
    return h.hexdigest()


def _find(root: ET.Element, name: str, tag: str | None = None) -> ET.Element | None:
    if name in ("worldbody", "asset", "option", "compiler", "visual", "default", "contact", "actuator", "sensor"):
        return root.find(name)
    matches = [el for el in root.iter() if el.get("name") == name and (tag is None or el.tag == tag)]
    kinds = sorted({el.tag for el in matches})
    if len(kinds) > 1:       # e.g. a body and a geom both called "floor": guessing would edit the wrong one silently
        raise OverlayError(f"'{name}' matches several kinds of element ({', '.join(kinds)}); "
                           "add a 'tag' to say which one")
    return matches[0] if matches else None


def _build(spec: dict[str, Any]) -> ET.Element:
    if "tag" not in spec:
        raise OverlayError(f"overlay element needs a 'tag': {spec}")
    el = ET.Element(spec["tag"], {k: str(v) for k, v in (spec.get("attrs") or {}).items()})
    for child in spec.get("children") or []:
        el.append(_build(child))
    return el


def _absolutize_assets(root: ET.Element, world_dir: Path) -> None:
    comp = root.find("compiler")
    dirs = {a: comp.get(a) for a in ASSET_DIR_ATTRS if comp is not None and comp.get(a)}
    base = dirs.get("assetdir")
    for asset in root.iter("asset"):
        for el in asset:
            f = el.get("file")
            if not f or Path(f).is_absolute():
                continue
            sub = dirs.get({"mesh": "meshdir", "texture": "texturedir"}.get(el.tag, "assetdir")) or base or ""
            el.set("file", str((world_dir / sub / f).resolve()))
    for inc in root.iter("include"):
        f = inc.get("file")
        if f and not Path(f).is_absolute():
            inc.set("file", str((world_dir / f).resolve()))
    if comp is not None:
        for a in ASSET_DIR_ATTRS:
            comp.attrib.pop(a, None)


def compose(world_xml: str | Path, overlays_dir: str | Path, out_path: str | Path) -> Path:
    """Apply the experiment's overlays to its pinned world. Returns the XML to load (the pinned file itself if there are none)."""
    world_xml = Path(world_xml)
    files = overlay_files(overlays_dir)
    if not files:
        return world_xml
    tree = ET.parse(world_xml)
    root = tree.getroot()
    _absolutize_assets(root, world_xml.parent)
    for path in files:
        try:
            ov = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise OverlayError(f"{path.name}: invalid JSON ({exc})") from exc
        unknown = set(ov) - ALLOWED_KEYS
        if unknown:
            raise OverlayError(f"{path.name}: unknown keys {sorted(unknown)}; allowed: {sorted(ALLOWED_KEYS)}")
        if "gravity" in ov:
            opt = root.find("option")
            if opt is None:
                opt = ET.SubElement(root, "option")
            opt.set("gravity", " ".join(str(float(g)) for g in ov["gravity"]))
        for item in ov.get("set", []):
            target = _find(root, item.get("name", ""), item.get("tag"))
            if target is None:
                raise OverlayError(f"{path.name}: cannot set attributes, no element named '{item.get('name')}'")
            for k, v in (item.get("attrs") or {}).items():
                target.set(k, str(v))
        for name in ov.get("remove", []):
            removed = False
            for parent in root.iter():
                for child in list(parent):
                    if child.get("name") == name:
                        parent.remove(child); removed = True
            if not removed:
                raise OverlayError(f"{path.name}: cannot remove '{name}', no such element")
        for item in ov.get("add", []):
            parent = _find(root, item.get("parent", "worldbody"), item.get("parent_tag"))
            if parent is None:
                raise OverlayError(f"{path.name}: unknown parent '{item.get('parent')}'")
            parent.append(_build(item))
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    ET.indent(tree)
    tree.write(out, encoding="utf-8", xml_declaration=False)
    return out
