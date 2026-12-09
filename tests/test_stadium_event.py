"""Stadium Night workflow & City kit integration tests."""
from pathlib import Path
import json

from project import Project
from workflows.base import WorkflowContext


def _ctx(tmp_path):
    return WorkflowContext(project=Project(tmp_path / "p"), experiment=None, reporter=None, cancel_token=lambda: False)


def test_city_kit_and_check():
    import kits.city as kit
    assert kit.KIT.name == "city"
    assert kit.KIT.playbook()
    refs = {r["name"] for r in kit.KIT.references(None)}
    assert {"dispersal_presets", "network_edits"} <= refs
    assert kit.KIT.run_check({"no_roads": True})["ok"] is False
    assert kit.KIT.run_check({"clear90_min": 35.0, "duration_min": 70.0})["ok"] is True


def test_stadium_event_refuses_invalid_inputs(tmp_path):
    from workflows.stadium_event import StadiumEventWorkflow
    r = StadiumEventWorkflow().run(_ctx(tmp_path), plans="bogus", duration=100)
    assert not r["success"] and r["hand_over"]["tool"] == "run_experiment"


def test_stadium_event_demo_workflow_end_to_end(tmp_path):
    from workflows.stadium_event import StadiumEventWorkflow
    ctx = _ctx(tmp_path)
    r = StadiumEventWorkflow().run(ctx, place="demo", attendance=8000, plans="baseline,shuttle", duration=2400)
    assert r["success"], r
    for art in ("stadium_night.html", "stadium_clearance.png", "stadium_plans.md", "stadium_event.json"):
        assert art in r["artifacts"], art
    html = (ctx.experiment.artifacts_dir / "stadium_night.html").read_text(encoding="utf-8")
    assert "THREE" in html and "/*PAYLOAD*/" not in html
    hl = json.loads((ctx.experiment.dir / "headline.json").read_text(encoding="utf-8"))
    assert hl["workflow"] == "stadium_event" and len(hl["numbers"]) == 4
