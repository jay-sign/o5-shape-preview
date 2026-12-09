"""End-to-end smoke & JS-port verification for promoted PetriLab workflows: VillageLife & SoftCreatures."""

from __future__ import annotations

import json
import re
import subprocess

import libs_path  # noqa: F401
from project import Project
from workflows.base import WorkflowContext
from workflows.soft_creatures import SoftCreaturesWorkflow
from workflows.village_life import VillageLifeWorkflow


def _ctx(tmp_path):
    return WorkflowContext(project=Project(tmp_path / "p"), experiment=None, reporter=None, cancel_token=lambda: False)


def _assert_offline_html(html: str):
    for bad in ("https://fonts.googleapis.com", "https://fonts.gstatic.com", "https://cdnjs", "https://cdn"):
        assert bad not in html, f"unexpected external URL in offline HTML: {bad}"
    assert "/*__DATA__*/null" not in html
    assert "/*__ENGINE__*/" not in html


def test_village_life_workflow_and_js_port(tmp_path):
    ctx = _ctx(tmp_path)
    res = VillageLifeWorkflow().run(
        ctx,
        generations=3,
        agents=24,
        maps_per_gen=2,
        steps=220,
        n_test=2,
        n_stress=1,
        mode="generalization",
        view="both",
        seed=3,
    )
    assert res["success"], res
    art_dir = ctx.experiment.artifacts_dir
    for name in ("village_training.png", "village_generalisation.png", "village_summary.md",
                 "village_results.json", "village_diorama.html", "village_live.html"):
        assert (art_dir / name).exists(), name

    diorama_html = (art_dir / "village_diorama.html").read_text(encoding="utf-8")
    live_html = (art_dir / "village_live.html").read_text(encoding="utf-8")
    _assert_offline_html(diorama_html)
    _assert_offline_html(live_html)
    assert "THREE" in diorama_html

    # Verify live_engine.js matches Python sensor / hidden / output tensors on D.ref using Node (or Electron as Node)
    from evolab.creatures import _node_cmd
    m = re.search(r"const D = (\{.*?\});\s*\n", live_html, re.S)
    assert m, "embedded D payload not found in village_live.html"
    payload = json.loads(m.group(1))
    assert payload["ref"], "D.ref verification snapshot missing"
    payload_path = tmp_path / "verify_payload.json"
    payload_path.write_text(json.dumps(payload), encoding="utf-8")

    from pathlib import Path
    js_path = tmp_path / "verify_port.js"
    engine_path = (Path(__file__).resolve().parent.parent / "libs" / "evolab" / "evolab" / "village" / "live_engine.js").resolve()
    js_path.write_text(f"""
const fs = require("fs");
const {{ World, Sim, runVillage }} = require({json.dumps(str(engine_path))});
const D = JSON.parse(fs.readFileSync({json.dumps(str(payload_path))}, "utf8"));
const BR = Object.fromEntries(Object.entries(D.brains).map(([k, v]) => [k, Float32Array.from(v)]));
let maxInp = 0, maxHid = 0, maxOut = 0;
const inp = new Float32Array(37), hid = new Float32Array(16), out = new Float32Array(2);
for (const ref of D.ref) {{
  const v = D.villages.find((q) => q.seed === ref.seed);
  const w = new World(v);
  const sim = new Sim(w, [{{ genome: BR.many, n: ref.x.length }}], {{ seed: 1 }});
  ref.x.forEach((x, i) => {{
    sim.x[i] = x; sim.y[i] = ref.y[i];
    sim.cell[i] = Math.floor(ref.y[i]) * w.W + Math.floor(x);
    sim.stage[i] = ref.stage[i]; sim.pas[i] = ref.pas[i];
  }});
  sim.t = ref.t; sim.moveCarts(ref.t);
  ref.x.forEach((_, i) => {{
    sim.sense(i, inp); sim.think(sim.G[i], inp, hid, out);
    for (let j = 0; j < 37; j++) maxInp = Math.max(maxInp, Math.abs(inp[j] - ref.inp[i][j]));
    for (let j = 0; j < 16; j++) maxHid = Math.max(maxHid, Math.abs(hid[j] - ref.hid[i][j]));
    for (let j = 0; j < 2; j++) maxOut = Math.max(maxOut, Math.abs(out[j] - ref.out[i][j]));
  }});
}}
const roll = runVillage(new World(D.villages[0]), BR.many, 8, 90, 1);
console.log(JSON.stringify({{ maxInp, maxHid, maxOut, roll }}));
""", encoding="utf-8")
    node_argv, node_env = _node_cmd()
    proc = subprocess.run([*node_argv, str(js_path)], capture_output=True, text=True, check=True, env=node_env)
    port_stats = json.loads(proc.stdout.strip().splitlines()[-1])
    assert max(port_stats["maxInp"], port_stats["maxHid"], port_stats["maxOut"]) < 2e-4, port_stats


def test_soft_creatures_workflow_fast(tmp_path):
    ctx = _ctx(tmp_path)
    res = SoftCreaturesWorkflow().run(
        ctx,
        goal="run",
        grounds="flat,hills",
        brain="rhythmic",
        generations=2,
        pop=14,
        secs=2.5,
        video=False,
        lab=True,
        seed=1,
    )
    assert res["success"], res
    art_dir = ctx.experiment.artifacts_dir
    for name in ("creatures_progress.png", "creatures_generalisation.png", "creatures_summary.md",
                 "creatures_results.json", "gait_lab.html"):
        assert (art_dir / name).exists(), name
    html = (art_dir / "gait_lab.html").read_text(encoding="utf-8")
    assert "__SIM__" not in html
    assert "https://fonts.googleapis.com" not in html
    assert "https://fonts.gstatic.com" not in html
