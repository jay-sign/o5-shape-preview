"""One live design call, end to end, from the command line.

The rest of the library can be checked without an agent - :mod:`shape_tools.selftest`
builds all seven generators, :mod:`shape_tools.swatches` renders every surface.
This is the part that needs a real model in the loop: does a specialist, given a
description and a render, actually converge?

    python -m shape_tools.gate rock "flat river stone, worn smooth, 60 cm across"
    python -m shape_tools.gate terrain "rolling grass hills, 200 m across" -i 2
    python -m shape_tools.gate material "wet cobblestone at night"

Exits non-zero if the design failed, so it can be used as a gate.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import registry

MODEL: str | None = None
CLIENT: str | None = None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="shape_tools.gate", description=__doc__)
    parser.add_argument("kind", choices=(*registry.KINDS, "material"))
    parser.add_argument("description")
    parser.add_argument("-i", "--iterations", type=int, default=3)
    parser.add_argument("-v", "--variants", type=int, default=1)
    parser.add_argument("-o", "--out", default="", help="output directory for renders")
    parser.add_argument("--model", default=None)
    args = parser.parse_args(argv)

    if str(registry.REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(registry.REPO_ROOT))
    from ai import Agent
    from model_config import DEFAULT_CLIENT_TYPE, DEFAULT_MODEL, client_type_for_model

    from . import design

    out = Path(args.out) if args.out else registry.EXP_ROOT / "projects" / "_gate"
    chosen_model = args.model or MODEL or DEFAULT_MODEL
    chosen_client = CLIENT or client_type_for_model(chosen_model, DEFAULT_CLIENT_TYPE)
    agent = Agent(model=chosen_model, client_type=chosen_client)
    design.bind(agent, project_dir=out, out_dir=out / "design", iterations=args.iterations)

    if args.kind == "material":
        result = design.design_material(args.description, iterations=args.iterations)
    else:
        result = design.design(
            args.kind, args.description,
            variants=args.variants, iterations=args.iterations,
        )

    print("\n" + "=" * 72)
    print(json.dumps(result, indent=2, default=str))
    print("=" * 72)
    if result.get("ok"):
        print(f"\nconverged in {result['attempts']} attempt(s): {result.get('snippet')}")
        return 0
    print(f"\nFAILED: {result.get('error')}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
