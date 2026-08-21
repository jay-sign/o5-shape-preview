"""
Command line for :mod:`stgtree`, so a tree can be built without writing code.

    python -m stgtree list
    python -m stgtree build Birch -o out/birch.blend
    python -m stgtree build --param trunk.height=12 --param leaves.density=40
    python -m stgtree build-all -o out/all_presets.blend
    python -m stgtree params Birch
    python -m stgtree quirks

Every verb runs inside the ``bpy`` module, so this needs the same environment the
rest of the package does.
"""
from __future__ import annotations

import argparse
import os
import sys

__all__ = ["main"]


def _parse_param(text: str) -> tuple[str, object]:
    """``trunk.height=12`` -> ``("trunk.height", 12.0)``, keeping strings as strings."""
    if "=" not in text:
        raise SystemExit(f"--param wants key=value, got {text!r}")
    key, _, raw = text.partition("=")
    key, raw = key.strip(), raw.strip()
    low = raw.lower()
    if low in ("true", "false"):
        return key, low == "true"
    for cast in (int, float):
        try:
            return key, cast(raw)
        except ValueError:
            pass
    return key, raw


def _save(path: str) -> None:
    import bpy
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=path)
    print(f"saved {path}")


def _table(header: "tuple[str, ...]", rows: "list[tuple[str, ...]]") -> None:
    width = [max(len(r[i]) for r in [header, *rows]) for i in range(len(header))]
    print("  ".join(h.ljust(w) for h, w in zip(header, width)).rstrip())
    print("  ".join("-" * w for w in width))
    for row in rows:
        print("  ".join(c.ljust(w) for c, w in zip(row, width)).rstrip())


def cmd_list(args) -> int:
    from . import presets
    rows = []
    for label in presets.PRESET_ORDER:
        p = presets.PRESETS[label]
        rows.append((label, p.object_name, "bush" if p.is_block else "tree",
                     str(len(p.params.flat())),
                     ", ".join(m[0] for m in p.extra_modifiers) or "-"))
    for name in presets.BAKED_ASSETS:
        rows.append(("(not drivable)", name, "baked", "-", "-"))
    _table(("preset", "object in the source file", "kind", "params", "extra"), rows)
    return 0


def cmd_params(args) -> int:
    from . import Generator
    gen = Generator.from_preset(args.preset)
    flat = gen.params.flat()
    width = max(len(k) for k in flat)
    for key, value in flat.items():
        print(f"  {key:<{width}}  {value!r}")
    return 0


def cmd_quirks(args) -> int:
    from . import quirks
    print(quirks.report())
    return 0


def cmd_build(args) -> int:
    import bpy
    import stgtree

    if args.fresh:
        bpy.ops.wm.read_factory_settings(use_empty=True)
    overrides = dict(_parse_param(p) for p in args.param or [])
    if args.preset:
        gen = stgtree.preset(args.preset, **overrides)
    else:
        gen = stgtree.bush(**overrides) if args.bush else stgtree.tree(**overrides)
    if args.name:
        gen.name = args.name

    gen.build()
    if args.wind:
        gen.add_wind()
    if args.realize:
        gen.realize()
    stats = gen.stats()
    print(f"{gen.name}: {stats['verts']} verts, {stats['faces']} faces, "
          f"materials {[m for m in stats['materials'] if m]}")
    if args.out:
        _save(args.out)
    return 0


def cmd_build_all(args) -> int:
    import bpy
    from .generator import build_all_presets

    if args.fresh:
        bpy.ops.wm.read_factory_settings(use_empty=True)
    gens = build_all_presets(spacing=args.spacing)
    for gen in gens:
        print(f"  {gen.name:<34} {gen.stats()['verts']:>7} verts")
    if args.out:
        _save(args.out)
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="stgtree", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("list", help="the recovered presets")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("params", help="one preset's parameter values")
    p.add_argument("preset", nargs="?", default="Birch")
    p.set_defaults(func=cmd_params)

    p = sub.add_parser("quirks", help="behaviour worth knowing about")
    p.set_defaults(func=cmd_quirks)

    p = sub.add_parser("build", help="build one tree or bush")
    p.add_argument("preset", nargs="?", default=None,
                   help="a preset label; omit for defaults")
    p.add_argument("--param", action="append", metavar="KEY=VALUE",
                   help="repeatable, e.g. --param trunk.height=12")
    p.add_argument("--bush", action="store_true", help="use the block generator")
    p.add_argument("--wind", action="store_true", help="stack Add Wind Leaves")
    p.add_argument("--realize", action="store_true", help="also bake to a mesh")
    p.add_argument("--name", default=None)
    p.add_argument("-o", "--out", default=None, help="save a .blend here")
    p.add_argument("--fresh", action="store_true", default=True,
                   help="start from an empty file (default)")
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("build-all", help="build every preset in a row")
    p.add_argument("-o", "--out", default=None)
    p.add_argument("--spacing", type=float, default=8.0)
    p.add_argument("--fresh", action="store_true", default=True)
    p.set_defaults(func=cmd_build_all)
    return ap


def main(argv: "list[str] | None" = None) -> int:
    argv = [a for a in (argv if argv is not None else sys.argv[1:])
            if not a.startswith("-b")]
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":                                   # pragma: no cover
    sys.exit(main())
