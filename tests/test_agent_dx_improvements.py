"""Tests for agent DX improvements across Turn-1 authoring, discovery, evolab, artifact resolution, and reporting."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import libs_path  # noqa: F401
from project import Project
from tools import tool_scope
from tools.api_inspect import inspect_api
from tools.artifacts import deck_tools, media_tools, qa_tools, report_tools
from tools.artifacts._core import Workspace
from workflows.base import WorkflowContext
from workflows.main_agent import MainAgent, _search_scope_files
from workflows.results_report import ResultsReportWorkflow


def test_turn1_lazy_experiment_creation_on_write_and_run_script(tmp_path):
    proj = Project(tmp_path / "proj")
    ma = MainAgent(project=proj, experiment=None)
    assert ma.experiment is None
    assert "inspect_api" in ma.agent.tools

    by_name = ma.agent.tools._handlers
    msg = by_name["write_file"]("scripts/hello.py", "import evolab, o5_studio\nopen('artifacts/ok.txt', 'w').write('ok')\nprint('hi')\n")
    assert msg.startswith("Successfully")
    assert ma.experiment is not None
    assert (ma.experiment.dir / "scripts" / "hello.py").is_file()

    # Subsequent run_script executes in experiment_dir and writes to artifacts/ directly
    (ma.experiment.dir / "artifacts").mkdir(parents=True, exist_ok=True)
    out = by_name["run_script"]("scripts/hello.py")
    assert "succeeded" in out and "hi" in out
    assert (ma.experiment.artifacts_dir / "ok.txt").read_text() == "ok"


def test_search_files_glob_and_kernel_in_reference_scope(tmp_path):
    proj = Project(tmp_path / "proj")
    py_hits = _search_scope_files(proj.dir, "*.py", scope="libs/evolab")
    assert "[Filename Match] libs/evolab/evolab/" in py_hits

    ref_hits = _search_scope_files(proj.dir, "world_2d.py", scope="reference")
    assert "[Filename Match] kernel/world_2d.py" in ref_hits


def test_inspect_api_works_on_modules_classes_and_functions():
    idx = inspect_api("")
    assert "evolab.plots" in idx and "o5_studio" in idx

    sig = inspect_api("evolab.plots.plot_progress")
    assert "title:" in sig and "subtitle:" in sig

    cls_info = inspect_api("evolab.World")
    assert "def from_project" in cls_info and "def from_image" in cls_info


def test_evolab_plots_uniform_titles_and_world_from_project(tmp_path):
    import evolab as el
    from PIL import Image

    proj = Project(tmp_path / "proj")
    (proj.dir / "world.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 14">'
        '<rect data-role="wall" x="8" y="2" width="2" height="8"/>'
        '<circle data-role="start" cx="3" cy="3" r="1"/>'
        '<circle data-role="goal" cx="16" cy="11" r="1"/>'
        '</svg>',
        encoding="utf-8",
    )
    w = el.World.from_project(
        proj,
        wall_name="Pine",
        wall_color="#1E5233",
        goal_name="Presents",
        goal_color="#E5A93B",
        seed=0,
    )
    goal = w.material("Presents")
    assert goal is not None and goal.color == "#E5A93B"
    sp = w.species("Elf", count=8, color="#C83737")
    sp.require(el.ends_on(goal))
    exp = el.Experiment(w, el.Brain(hidden=(4,), position=False, compass=[goal]), steps=20, seed=0)
    exp.train(generations=2)

    fig_path = tmp_path / "progress.png"
    exp.plot_progress(str(fig_path), title="Christmas Maze", subtitle="Generation 2 check")
    assert fig_path.is_file()

    sim = exp.simulate(-1)
    im = el.render_sim(sim, theme_name="dark", theme_overrides={"bg": "#0B1610", "paper": "#122119"})
    assert im.size[0] > 0


def test_workspace_existing_and_tool_scope_resolve_bare_artifacts(tmp_path):
    from PIL import Image

    proj = Project(tmp_path / "proj")
    exp = proj.experiment()
    img_path = exp.artifacts_dir / "chart.png"
    img_path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 48), (240, 240, 240)).save(img_path)

    ws = Workspace(exp.dir)
    assert ws.existing("chart.png") == img_path.resolve()

    tool_scope.set_context(project=proj, experiment=exp)
    assert tool_scope.resolve("chart.png", must_exist=True) == img_path.resolve()

    # Check QA, Report, Deck tools resolve bare artifact filenames cleanly
    qa = {fn.__name__: fn for fn, _ in qa_tools._tools}
    rep = {fn.__name__: fn for fn, _ in report_tools._tools}
    dk = {fn.__name__: fn for fn, _ in deck_tools._tools}
    assert qa["inspect_image"]("chart.png").output["ok"] is True

    rep_res = rep["build_report_html"](
        path="artifacts/r.html",
        title="Bare artifact check",
        sections_json=json.dumps([{"type": "heading", "text": "Evidence", "level": 2}, {"type": "image", "path": "chart.png", "alt": "chart", "caption": "Chart"}]),
    )
    assert rep_res.get("ok") is True

    assert dk["create_deck"]("d1", "Bare artifact check").get("ok") is True
    assert dk["add_image_slide"]("d1", "Slide", "chart.png", "chart alt").get("ok") is True


def test_publish_results_and_results_report_custom_script_integration(tmp_path):
    from o5_studio import publish_results
    from PIL import Image

    proj = Project(tmp_path / "proj")
    exp = proj.experiment()
    (exp.artifacts_dir).mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (120, 90), (230, 240, 235)).save(exp.artifacts_dir / "old_turn.png")
    Image.new("RGB", (120, 90), (200, 30, 30)).save(exp.artifacts_dir / "new_turn.png")

    # Simulate stale Turn-1 headline.json
    (exp.dir / "headline.json").write_text(
        json.dumps({"finding": "Turn 1 baseline result", "numbers": [{"value": "99%", "label": "Turn 1 stat"}], "next_steps": "Old step"}),
        encoding="utf-8",
    )

    # New finding explicitly passed without key_numbers_json must NOT leak Turn-1 metrics
    ctx = WorkflowContext(project=proj, experiment=exp)
    res_new = ResultsReportWorkflow().run(
        ctx,
        finding="Turn 2 custom script run",
        images_json='["new_turn.png"]',
    )
    assert res_new["success"] is True
    html_text = (exp.artifacts_dir / "results_report.html").read_text(encoding="utf-8")
    assert "Turn 1 stat" not in html_text

    # publish_results populates crisp headline numbers and tables from a custom script
    pub = publish_results(
        finding="Christmas maze solved at 100%",
        numbers=[("100%", "Final solve rate"), ("28", "Generations")],
        tables=[{"title": "Summary", "header": ["Metric", "Value"], "rows": [["Solve", "100%"]]}],
        experiment_dir=exp.dir,
    )
    assert pub["ok"] is True

    res_pub = ResultsReportWorkflow().run(ctx, images_json='["new_turn.png"]')
    assert res_pub["success"] is True and "1 table(s), 1 chart(s)" in res_pub["summary"]


def test_publish_results_headers_alias_table_count_and_summary(tmp_path):
    from o5_studio import publish_results
    from PIL import Image

    proj = Project(tmp_path / "proj")
    exp = proj.experiment()
    exp.artifacts_dir.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (120, 90), (40, 120, 200)).save(exp.artifacts_dir / "fig.png")

    pub = publish_results(
        finding="Maze variants evaluated cleanly.",
        numbers=[("92%", "Peak solve rate"), ("24", "Generations")],
        tables=[
            {"title": "Good", "headers": ["Variant", "Solve"], "rows": [["Baseline", "92%"]]},
            {"title": "Empty", "rows": []},
        ],
        summary="Detailed findings paragraph from custom experiment.",
        highlights=["First key takeaway", "Second key takeaway"],
        experiment_dir=exp.dir,
    )
    assert pub["ok"] is True
    assert pub["tables"] == 1
    assert pub["skipped_tables"] == 1
    assert str(pub["summary_md"]).endswith("results_summary.md")

    ctx = WorkflowContext(project=proj, experiment=exp)
    res = ResultsReportWorkflow().run(ctx, images_json='["fig.png"]')
    assert res["success"] is True and "1 table(s), 1 chart(s)" in res["summary"]
    html_text = (exp.artifacts_dir / "results_report.html").read_text(encoding="utf-8")
    assert "Detailed findings paragraph from custom experiment." in html_text
    assert "First key takeaway" in html_text


def test_executive_deck_uses_real_artifacts_and_no_fake_mujoco(tmp_path):
    from pptx import Presentation
    from o5_studio import publish_results
    from PIL import Image
    from workflows.executive_deck import ExecutiveDeckWorkflow

    proj = Project(tmp_path / "proj")
    empty_exp = proj.experiment()
    empty_res = ExecutiveDeckWorkflow().run(WorkflowContext(project=proj, experiment=empty_exp), title="Empty")
    assert empty_res["success"] is False
    assert not (empty_exp.artifacts_dir / "results_deck.pptx").exists()

    exp = proj.experiment()
    exp.artifacts_dir.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (160, 100), (220, 235, 245)).save(exp.artifacts_dir / "plot_real.png")
    publish_results(
        finding="Genetic solver reaches 95% target clearance.",
        numbers=[("95%", "Clearance"), ("18 s", "Median time")],
        tables=[{"title": "Scenario KPIs", "headers": ["Scenario", "Clearance"], "rows": [["Gate A", "95%"]]}],
        summary="Custom run outperformed baseline with lower variance.",
        highlights=["Gate A reached 95% clearance"],
        experiment_dir=exp.dir,
    )
    res = ExecutiveDeckWorkflow().run(WorkflowContext(project=proj, experiment=exp), title="Evacuation Deck")
    assert res["success"] is True, res
    pptx_path = exp.artifacts_dir / "executive_presentation.pptx"
    assert pptx_path.is_file()

    prs = Presentation(str(pptx_path))
    all_text = "\n".join(
        sh.text_frame.text
        for slide in prs.slides
        for sh in slide.shapes
        if sh.has_text_frame
    )
    assert "21.8 g" not in all_text and "MuJoCo" not in all_text
    assert "95%" in all_text and "Clearance" in all_text


def test_evolab_world_dead_ends_and_bundled_font():
    import evolab as el
    from PIL import ImageFont

    for corr in (1, 2):
        w = el.World(31 if corr == 1 else 40, 21 if corr == 1 else 26, seed=0)
        wall = w.add("Wall", solid=True)
        goal = w.maze(wall, corridor=corr)
        des = w.dead_ends(wall)
        assert len(des) > 0, f"expected dead ends for corridor={corr}"
        for x, y in des:
            assert w.obj[y, x] == 0 and w.start[y, x] == 0 and w.floor[y, x] == 0
        # Blocking one dead-end tip must not block the route from start to goal
        w.put(wall, *des[0])
        sy, sx = map(int, next(zip(*((w.start != 0).nonzero()))))
        assert w.field(goal)["d"][sy * w.W + sx] > 0

    f_sans = el.get_font(18)
    f_mono = el.render.get_font(14, mono=True)
    assert isinstance(f_sans, ImageFont.FreeTypeFont)
    assert isinstance(f_mono, ImageFont.FreeTypeFont)


def test_workflows_leave_headline_json_and_city_offline_fails_honestly(tmp_path, monkeypatch):
    from workflows.agent_evolution import AgentEvolutionWorkflow
    from workflows.ballistics_trajectory import BallisticsTrajectoryWorkflow
    from workflows.city_outbreak import CityOutbreakWorkflow
    from workflows.city_whatif import CityWhatIfWorkflow
    from workflows.flood_mitigation import FloodMitigationWorkflow
    from workflows.seismic_structural import SeismicStructuralWorkflow

    for wf, kw in [
        (FloodMitigationWorkflow(), dict(inflow_m3s=300.0, duration_h=0.5)),
        (AgentEvolutionWorkflow(), dict(scenario="left_side", generations=2, agents=24)),
        (BallisticsTrajectoryWorkflow(), dict(ramp_angle_deg=25.0)),
        (SeismicStructuralWorkflow(), dict(floors=3)),
    ]:
        ctx = WorkflowContext(project=Project(tmp_path / wf.id), experiment=None)
        res = wf.run(ctx, **kw)
        assert res["success"], (wf.id, res)
        hl_file = Project(tmp_path / wf.id).experiment(res["experiment_id"]).dir / "headline.json"
        assert hl_file.is_file(), wf.id
        hl = json.loads(hl_file.read_text(encoding="utf-8"))
        assert hl["workflow"] == wf.id and len(hl["numbers"]) >= 2

    import cityflow as cf
    monkeypatch.setattr(cf.City, "load", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("offline")))
    for wf in (CityWhatIfWorkflow(), CityOutbreakWorkflow()):
        ctx = WorkflowContext(project=Project(tmp_path / f"offline_{wf.id}"), experiment=None)
        bad = wf.run(ctx, place="Tokyo")
        assert bad["success"] is False and "Tokyo" in bad["summary"]


def test_main_agent_default_timeout_and_kit_handover():
    import inspect
    from workflows.main_agent import MainAgent

    src = inspect.getsource(MainAgent._init_tools)
    assert "timeout_s: int = 300" in src
    assert Path("workflows/_kit_agent.py").read_text(encoding="utf-8").count("hand_over") >= 1
    assert "fontfile='{font_esc}'" in Path("workflows/robot_course.py").read_text(encoding="utf-8")
    playbooks = sorted(Path("kits").glob("*/PLAYBOOK.md"))
    assert len(playbooks) == 17
    for pb in playbooks:
        assert "Open reference" in pb.read_text(encoding="utf-8"), pb


def test_results_report_retains_publish_summary_on_reworded_finding(tmp_path):
    from o5_studio import publish_results
    from PIL import Image

    proj = Project(tmp_path / "proj")
    exp = proj.experiment()
    exp.artifacts_dir.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (120, 90), (40, 120, 200)).save(exp.artifacts_dir / "fig.png")

    publish_results(
        finding="Santa agents solved the 41x27 maze reaching 66% solve rate by Gen 35.",
        numbers=[("96%", "Champion"), ("66%", "Population")],
        summary="Full narrative summary describing training and maze alcoves.",
        highlights=["30 dead-end alcoves decorated cleanly"],
        experiment_dir=exp.dir,
    )
    ctx = WorkflowContext(project=proj, experiment=exp)
    res = ResultsReportWorkflow().run(
        ctx,
        finding="Santa agents mastered the 41x27 Christmas labyrinth at 96% champion solve rate.",
        key_numbers_json=json.dumps([{"value": "96%", "label": "Champion"}]),
        images_json='["fig.png"]',
    )
    assert res["success"], res
    html_text = (exp.artifacts_dir / "results_report.html").read_text(encoding="utf-8")
    assert "Full narrative summary describing training and maze alcoves." in html_text
    assert "30 dead-end alcoves decorated cleanly" in html_text


def test_evolab_skips_clipped_micro_zone_labels_inside_narrow_walls():
    import numpy as np
    import evolab as el

    w = el.World(15, 11, seed=0)
    wall = w.add("Wall", solid=True, color="#1B432C")
    goal = w.maze(wall, corridor=1)
    decor = w.add("Golden Bells", floor=True, color="#F1C40F")
    des = w.dead_ends(wall)
    assert des
    w.put(decor, *des[0])
    w.species("Runner", count=2)
    sim = el.Experiment(w, el.Brain(hidden=(4,)), steps=5).simulate(0)

    # 1x1 corridor=1 cells must not smear clipped text ("DEN BELLS") into neighboring pine walls
    arr_lbl = np.asarray(el.render_sim(sim, scale=16, labels=True, legend=False))
    arr_nolbl = np.asarray(el.render_sim(sim, scale=16, labels=False, legend=False))
    assert np.array_equal(arr_lbl, arr_nolbl)

    # Wide multi-cell floor zones (>= 2x2) still render readable zone labels
    w2 = el.World(20, 14, seed=0)
    wall2 = w2.add("Wall", solid=True)
    w2.border(wall2)
    zone = w2.add("Goal", floor=True, color="#D79B14")
    w2.fill(zone, (12, 4, 17, 9))
    w2.species("Runner", count=2)
    sim2 = el.Experiment(w2, el.Brain(hidden=(4,)), steps=5).simulate(0)
    assert not np.array_equal(
        np.asarray(el.render_sim(sim2, scale=20, labels=True, legend=False)),
        np.asarray(el.render_sim(sim2, scale=20, labels=False, legend=False)),
    )
