"""Tests for 3D structural crush promotion in kits/impact and ImpactDamageWorkflow."""
import json

from project import Project
from workflows.base import WorkflowContext


def _ctx(tmp_path):
    return WorkflowContext(project=Project(tmp_path / "p"), experiment=None, reporter=None, cancel_token=lambda: False)


def test_crush_asset_resolution_and_structure():
    from kits.impact.crush import build_structure, resolve_asset
    assert resolve_asset("ferrari.glb").is_file()
    assert resolve_asset("ferrari_scan.npz").is_file()
    assert resolve_asset("venice_sunset_1k.hdr").is_file()
    car = build_structure(car_mass=1380.0)
    assert car["n_body"] > 1000 and len(car["wheel_nodes"]) == 4


def test_impact_structural_crush_workflow_smoke(tmp_path):
    from workflows.impact_damage import ImpactDamageWorkflow
    ctx = _ctx(tmp_path)
    r = ImpactDamageWorkflow().run(ctx, mode="structural_crush", drop_height=5.0, block_mass=2000.0, t_end=0.06, roof_check=False, film=False)
    assert r["success"], r
    for art in ("crush_sim.npz", "crush_contact_force.png", "crush_energy_ledger.png", "structural_crush_summary.md", "impact_summary.json"):
        assert art in r["artifacts"], art
    assert r["meta"]["crush_m"] >= 0.0 and r["meta"]["peak_contact_kn"] > 0.0
    hl = json.loads((ctx.experiment.dir / "headline.json").read_text(encoding="utf-8"))
    assert hl["workflow"] == "impact_damage" and len(hl["numbers"]) == 4
