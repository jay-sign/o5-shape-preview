"""
The 12 preset configurations recovered from the source file.

Nine trees and two bushes drive the generator through a modifier; the twelfth
shipped object, ``STG_presetTreeBlock.001``, is a *baked* canopy -- 5060 verts
carrying the generator's own output attributes, with only
``Object Rotation to Normals`` left live -- so it is listed separately in
:data:`BAKED_ASSETS` rather than as a preset.

Every preset overrides every parameter, so a preset is a complete parameter set,
not a patch:

    >>> from stgtree import presets
    >>> p = presets.get("Birch")
    >>> p.params.trunk.height, p.params.leaves_material
    (9.5, 'leaves03')
    >>> presets.get("birch") is presets.get(0) is p
    True

Print :func:`table` to see the whole set at a glance.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterator

from . import data_io
from .params import PARAM_SETS, BlockParams, ParamSet, TreeParams

__all__ = ["Preset", "PRESETS", "PRESET_ORDER", "BAKED_ASSETS", "get", "names",
           "table", "by_group"]


@dataclass
class Preset:
    """One recovered configuration, with the transform it shipped at."""

    #: Display name, e.g. ``"Tree Fantasy Mid 2"``.
    label: str
    #: Original object name, e.g. ``"STG_presetTreeFantasyMid.002"``.
    object_name: str
    #: The node group this preset drives.
    tree: str
    #: Typed parameters -- :class:`~stgtree.params.TreeParams` or
    #: :class:`~stgtree.params.BlockParams`.
    params: ParamSet
    #: What the modifier was fed.  ``"single_vertex"`` means the base mesh is a
    #: lone vertex (trees ignore their input geometry); ``"baked"`` means a real
    #: mesh is required and is bundled (the two bushes use a 42-vert icosphere).
    base_mesh_kind: str
    base_mesh: str | None = None
    location: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation_euler: tuple[float, float, float] = (0.0, 0.0, 0.0)
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0)
    #: Name the modifier had in the original stack.
    modifier_name: str = "Stylized Tree Generator"
    #: Further node-group modifiers stacked on top, as
    #: ``[(modifier_name, tree_name, ParamSet), ...]``.  Only the canonical
    #: ``Stylized Tree Generator`` object ships one: ``Add Wind Leaves``.
    extra_modifiers: list[tuple[str, str, ParamSet]] = field(default_factory=list)

    @property
    def is_block(self) -> bool:
        return self.tree == data_io.BLOCK_GROUP

    def __repr__(self) -> str:  # keep the 36-parameter dump out of tracebacks
        return (f"Preset({self.label!r}, {self.tree.split(' GN')[0]!r}, "
                f"{len(self.params.flat())} params)")


# --------------------------------------------------------------------------------------
# build the table from the baked data
# --------------------------------------------------------------------------------------

def _label(object_name: str) -> str:
    """``STG_presetTreeFantasyMid.002`` -> ``Tree Fantasy Mid 2``."""
    stem = object_name
    ordinal = ""
    m = re.search(r"\.(\d+)$", stem)
    if m:
        stem = stem[: m.start()]
        n = int(m.group(1))
        ordinal = f" {n}" if n > 1 else ""
    stem = re.sub(r"^STG_preset", "", stem)
    # split camelCase / PascalCase runs, keeping digit groups attached
    stem = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", stem)
    return (stem.strip() + ordinal).strip()


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _tuple3(v: Any, fallback: tuple[float, float, float]) -> tuple[float, float, float]:
    if not v:
        return fallback
    return (float(v[0]), float(v[1]), float(v[2]))


def _build() -> tuple[dict[str, Preset], list[str], dict[str, dict]]:
    raw = data_io.load_presets()["presets"]
    presets: dict[str, Preset] = {}
    baked: dict[str, dict] = {}

    for object_name, spec in raw.items():
        stack = spec.get("modifiers") or []
        primary = next((m for m in stack if m.get("tree") in
                        (data_io.TREE_GROUP, data_io.BLOCK_GROUP)), None)
        if primary is None:
            baked[object_name] = {
                "object_name": object_name,
                "base_mesh": spec.get("base_mesh"),
                "modifiers": [(m.get("modifier"), m.get("tree")) for m in stack],
                "note": "generator was applied; geometry lives in the mesh",
            }
            continue

        cls = PARAM_SETS[primary["tree"]]
        params = cls.from_flat(primary["params"])
        extras = []
        for m in stack:
            if m is primary or m.get("tree") not in PARAM_SETS:
                continue
            extras.append((m.get("modifier"), m["tree"],
                           PARAM_SETS[m["tree"]].from_flat(m["params"])))

        label = _label(object_name)
        presets[label] = Preset(
            label=label,
            object_name=object_name,
            tree=primary["tree"],
            params=params,
            base_mesh_kind=spec.get("base_mesh_kind", "single_vertex"),
            base_mesh=spec.get("base_mesh"),
            location=_tuple3(spec.get("location"), (0.0, 0.0, 0.0)),
            rotation_euler=_tuple3(spec.get("rotation_euler"), (0.0, 0.0, 0.0)),
            scale=_tuple3(spec.get("scale"), (1.0, 1.0, 1.0)),
            modifier_name=primary.get("modifier") or "Stylized Tree Generator",
            extra_modifiers=extras,
        )

    order = sorted(presets, key=lambda k: (presets[k].is_block, k))
    return presets, order, baked


PRESETS, PRESET_ORDER, BAKED_ASSETS = _build()

_ALIASES: dict[str, str] = {}
for _label_ in PRESETS:
    _ALIASES[_norm(_label_)] = _label_
    _ALIASES[_norm(PRESETS[_label_].object_name)] = _label_
    _ALIASES[_norm(re.sub(r"^STG_preset", "",
                          PRESETS[_label_].object_name))] = _label_


def names() -> list[str]:
    """Preset labels, trees first then bushes, alphabetically."""
    return list(PRESET_ORDER)


def get(which: "str | int | Preset" = 0) -> Preset:
    """
    Look a preset up by label, original object name, or index.

    Matching ignores case, spaces and punctuation, so ``"Tree Big Fantasy"``,
    ``"treebigfantasy"`` and ``"STG_presetTreeBig Fantasy.001"`` all work.
    """
    if isinstance(which, Preset):
        return which
    if isinstance(which, int):
        try:
            return PRESETS[PRESET_ORDER[which]]
        except IndexError:
            raise IndexError(f"preset index {which} out of range "
                             f"(have {len(PRESET_ORDER)})") from None
    key = _norm(which)
    if key in _ALIASES:
        return PRESETS[_ALIASES[key]]
    hits = [v for k, v in _ALIASES.items() if key and key in k]
    if len({h for h in hits}) == 1:
        return PRESETS[hits[0]] if isinstance(hits[0], str) else hits[0]
    if which in BAKED_ASSETS or key in {_norm(k) for k in BAKED_ASSETS}:
        raise KeyError(f"{which!r} is a baked asset, not a generator preset "
                       f"(see stgtree.presets.BAKED_ASSETS)")
    raise KeyError(f"unknown preset {which!r}; have {names()}")


def by_group(tree: str) -> list[Preset]:
    """Every preset driving one node group."""
    return [PRESETS[k] for k in PRESET_ORDER if PRESETS[k].tree == tree]


def table(tree: str = data_io.TREE_GROUP, keys: "list[str] | None" = None) -> str:
    """
    A readable matrix of preset values, one column per preset.

    Pass *keys* to limit the rows; the default shows every parameter of *tree*.
    """
    rows = by_group(tree)
    if not rows:
        return f"(no presets for {tree!r})"
    keys = keys or [f["key"] for f in data_io.schema(tree)]
    flat = [p.params.flat() for p in rows]
    w = max(len(k) for k in keys) + 1
    cols = [max(9, len(p.label[:14]) + 1) for p in rows]

    def cell(v: Any, width: int) -> str:
        if isinstance(v, bool):
            s = "yes" if v else "-"
        elif isinstance(v, float):
            s = f"{v:g}"
        else:
            s = str(v)
        return s[: width - 1].rjust(width)

    out = [" " * w + "".join(p.label[:14].rjust(c) for p, c in zip(rows, cols))]
    out.append("-" * (w + sum(cols)))
    for k in keys:
        out.append(k.ljust(w) + "".join(cell(f.get(k), c)
                                        for f, c in zip(flat, cols)))
    return "\n".join(out)


def __iter__() -> Iterator[Preset]:  # pragma: no cover - convenience only
    return (PRESETS[k] for k in PRESET_ORDER)
