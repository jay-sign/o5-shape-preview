"""Child-process entry point for ``run_evaluations``.

The Worker's ``simulation.py`` is generated code. It runs here, in its own process under the write guard
(see ``tools/script_guard.py``), so a crash, hang or runaway loop cannot take down the app, and the host can
time it out or cancel it.

Usage (internal): ``python script_guard.py kernel/execute_cli.py <spec.json> <result.json>``. The spec holds
``simulation``, ``experiment_dir``, ``plan``, ``world_xml`` and ``evaluations``. Records are appended to
``runs.jsonl`` as each evaluation finishes; the result file only summarises this call.
"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path


def main(spec_path: str, result_path: str) -> int:
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    result: dict = {"success": False}
    try:
        from kernel.execution import Evaluation, execute
        from kernel.plan import load_plan

        plan = load_plan(spec["plan"])
        records = execute(
            spec["simulation"], spec["experiment_dir"],
            [Evaluation(**e) for e in spec["evaluations"]],
            plan=plan, world_xml_path=spec.get("world_xml"),
        )
        result = {"success": True, "records": [r.to_dict() for r in records]}
    except Exception as exc:  # reported to the Worker, who can fix simulation.py
        result = {"success": False, "error": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc()[-3000:]}
    Path(result_path).write_text(json.dumps(result, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
