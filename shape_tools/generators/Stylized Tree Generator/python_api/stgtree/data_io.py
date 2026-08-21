"""
Access to the baked data files.

Two files, both produced by ``bake_data.py`` from a ``blendkit extract`` dump and
shipped inside the package, are all the generator needs at runtime:

``data/stg_ir.json.gz``
    The 26 node groups, 31 materials and 12 image records, gzipped (122 KiB on
    disk, 2.8 MB expanded).  This is the reverse-engineered workflow itself.

``data/presets.json``
    The 13 recovered preset configurations plus the parameter schema (socket
    identifiers, types, defaults and the ranges the original UI enforced).

Nothing here imports :mod:`bpy`, so the schema and presets can be inspected from
plain Python.
"""
from __future__ import annotations

import gzip
import json
import os
from typing import Any

_HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(_HERE, "data")
TEXTURE_DIR = os.path.join(_HERE, "textures")

IR_PATH = os.path.join(DATA_DIR, "stg_ir.json.gz")
PRESETS_PATH = os.path.join(DATA_DIR, "presets.json")

#: The two generator node groups, and the helpers each one pulls in.
TREE_GROUP = "Stylized Tree Generator GN"
BLOCK_GROUP = "Stylized Tree Block GN"
WIND_GROUP = "Add Wind Leaves"
SCATTER_GROUP = "Scatter STG"

_ir_cache: dict | None = None
_presets_cache: dict | None = None


def load_ir() -> dict:
    """The graph IR, decompressed and cached for the life of the process."""
    global _ir_cache
    if _ir_cache is None:
        with gzip.open(IR_PATH, "rb") as fh:
            _ir_cache = json.loads(fh.read().decode("utf-8"))
    return _ir_cache


def load_presets() -> dict:
    """``{"schema": {tree: [field, ...]}, "presets": {name: preset}}``."""
    global _presets_cache
    if _presets_cache is None:
        with open(PRESETS_PATH, encoding="utf-8") as fh:
            _presets_cache = json.load(fh)
    return _presets_cache


def schema(tree: str = TREE_GROUP) -> list[dict[str, Any]]:
    """Ordered parameter fields for one generator node group."""
    got = load_presets()["schema"].get(tree)
    if got is None:
        raise KeyError(f"no schema for {tree!r}; have "
                       f"{sorted(load_presets()['schema'])}")
    return got


def schema_by_key(tree: str = TREE_GROUP) -> dict[str, dict[str, Any]]:
    """``{'trunk.height': field}`` -- the readable name for each socket."""
    return {f["key"]: f for f in schema(tree)}


def schema_by_identifier(tree: str = TREE_GROUP) -> dict[str, dict[str, Any]]:
    """``{'Input_2': field}`` -- the raw modifier key for each socket."""
    return {f["identifier"]: f for f in schema(tree)}


def texture_path(name: str) -> str | None:
    """Absolute path of a bundled leaf texture, or None if it is not shipped."""
    p = os.path.join(TEXTURE_DIR, name)
    return p if os.path.isfile(p) else None


def available_textures() -> list[str]:
    if not os.path.isdir(TEXTURE_DIR):
        return []
    return sorted(f for f in os.listdir(TEXTURE_DIR)
                  if f.lower().endswith((".png", ".jpg", ".jpeg", ".tga", ".exr")))
