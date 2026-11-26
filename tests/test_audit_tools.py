"""Regression tests for the tool and workflow audit."""
import json
import os
import time

import pytest

from tools.calc import calculate
from tools.code_editor import CodeEditor
from tools.file_tools import FileSystemManager
from tools.web_tools import WebClient, _clip
from workflows._args import forgiving
from workflows.blender_visual_physics import BlenderVisualPhysicsWorkflow


def test_calc_refuses_runaway_inputs_quickly():
    start = time.time()
    for expr in ("comb(10**7, 5*10**6)", "factorial(200000)", "(10**3000)**9999"):
        assert "rror" in calculate(expr) or "large" in calculate(expr) or "limited" in calculate(expr)
    assert time.time() - start < 5
    assert calculate("comb(10,3)").endswith("120") or "120" in calculate("comb(10,3)")


def test_web_refusal_is_final_and_long_content_is_clipped():
    start = time.time()
    result = WebClient().get("http://127.0.0.1:1/x")
    assert not result["success"] and time.time() - start < 3       # no retry/backoff on a policy refusal
    clipped = _clip({"success": True, "content": "a" * 50}, 10)
    assert clipped["truncated"] and len(clipped["content"]) == 10 and clipped["total_chars"] == 50


def test_move_never_destroys_the_only_copy(tmp_path):
    fm = FileSystemManager()
    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    a.write_text("A"); b.write_text("B")
    assert fm.move(str(a), str(a), True)["success"] and a.read_text() == "A"
    assert fm.move(str(a), str(b), True)["success"] and b.read_text() == "A" and not a.exists()
    assert [p.name for p in tmp_path.iterdir()] == ["b.txt"]
    (tmp_path / "d").mkdir()
    assert "into itself" in fm.move(str(tmp_path / "d"), str(tmp_path / "d" / "in"))["error"]


def test_find_files_matches_folder_patterns(tmp_path):
    (tmp_path / "s" / "t").mkdir(parents=True)
    (tmp_path / "s" / "t" / "x.py").write_text("")
    fm = FileSystemManager()
    assert fm.find_files("s/**/*.py", str(tmp_path))["matches"] == [os.path.join("s", "t", "x.py")]
    assert fm.find_files("*.py", str(tmp_path))["matches"] == [os.path.join("s", "t", "x.py")]


def test_replace_in_file_refuses_ambiguous_target(tmp_path):
    f = tmp_path / "c.txt"
    f.write_text("x x")
    ed = CodeEditor()
    refused = ed.replace_in_file(str(f), "x", "y")
    assert not refused.success and "2 times" in refused.message and f.read_text() == "x x"
    assert ed.replace_in_file(str(f), "x", "y", count=0).success and f.read_text() == "y y"


def test_read_file_chunk_sees_edits_and_is_bounded(tmp_path, monkeypatch):
    import pathlib
    import tools.code_search as cs
    monkeypatch.setattr(cs.tool_scope, "resolve", lambda p, **k: pathlib.Path(p))
    f = tmp_path / "a.py"
    f.write_text("x = 1\n")
    assert cs.read_file_chunk(str(f))["content"] == "x = 1\n"
    f.write_text("x = 2\ny = 3\n")
    assert cs.read_file_chunk(str(f))["content"] == "x = 2\ny = 3\n"      # not the cached first version
    f.write_text("\n".join(str(i) for i in range(1500)))
    r = cs.read_file_chunk(str(f))
    assert r["truncated"] and r["next_start_line"] == r["end_line"] + 1 <= 601
    f.write_text("")
    assert cs.read_file_chunk(str(f))["content"] == ""
    assert "empty" in cs.search_code("  ", str(tmp_path))["stats"]["errors"][0]


def test_forgiving_fixes_seeds_and_turns_value_errors_into_refusals():
    seen = {}

    def tool(seed: int = 0, n: int = 1) -> str:
        seen["seed"] = seed
        if n < 0:
            raise ValueError("n must be positive")
        return "ok"

    wrapped = forgiving(tool)
    assert wrapped(seed=-7) == "ok" and seen["seed"] == 7
    refused = json.loads(wrapped(n=-1))
    assert refused["success"] is False and "n must be positive" in refused["summary"]


def test_visual_physics_refuses_unknown_action_and_absurd_sizes():
    check = BlenderVisualPhysicsWorkflow._check_inputs
    assert check("vehicle_drive", 0, 24, 10, 3, 12, -9.81, 0.0) == ""
    msg = check("rotate", 10 ** 7, 0, 500, 0, 0, -9.8, 9)
    assert "unknown action" in msg and "frames" in msg and "fps" in msg


def test_flood_and_seismic_refuse_nonphysical_values(tmp_path):
    from project import Project
    from workflows.base import WorkflowContext
    from workflows.flood_mitigation import FloodMitigationWorkflow
    from workflows.seismic_structural import SeismicStructuralWorkflow
    ctx = WorkflowContext(project=Project(tmp_path / "p"))
    assert not FloodMitigationWorkflow().run(ctx, manning=0)["success"]
    assert not FloodMitigationWorkflow().run(ctx, rain_mm_h=1e9)["success"]
    assert not SeismicStructuralWorkflow().run(ctx, freq_hz=1e9)["success"]
    assert not SeismicStructuralWorkflow().run(ctx, amplitude_m=1e9)["success"]


def test_report_and_deck_do_not_replace_the_studys_headline(tmp_path):
    from project import Project
    from workflows.base import WorkflowContext
    from workflows.registry import default_registry
    from workflows._lab import Session
    ctx = WorkflowContext(project=Project(tmp_path / "p"))
    s = Session(ctx, "flood_mitigation")
    s.save_table("t.md", ["a", "b"], [[1, 2]], "T")
    s.headline([("1", "x")], finding="Levees fail when the river peaks above 600 m3/s.")
    s.finish("done")
    ctx.experiment = ctx.project.experiment(s.exp.id)
    default_registry().get("results_report").as_tool(ctx)()
    default_registry().get("results_report").as_tool(ctx)()
    import json
    assert json.loads((s.exp.dir / "headline.json").read_text())["finding"].startswith("Levees fail")


def test_headline_title_is_shortened_for_slides():
    from workflows.results_report import _headline_title
    long = "A" * 20 + " is the best. " + "word " * 60
    assert _headline_title(long) == "A" * 20 + " is the best"
    assert len(_headline_title("word " * 100)) <= 111
    assert _headline_title("Short one") == "Short one"


def test_every_generated_replay_page_has_valid_javascript(tmp_path):
    """The evacuation replay once shipped a raw newline inside a JS string, so its page was dead."""
    import re
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node not installed")
    from project import Project
    from workflows.base import WorkflowContext
    from workflows.crowd_evacuation import CrowdEvacuationWorkflow
    ctx = WorkflowContext(project=Project(tmp_path / "p"))
    r = CrowdEvacuationWorkflow().run(ctx)
    assert r["success"], r
    pages = list(ctx.project.root.rglob("evacuation_*.html")) if hasattr(ctx.project, "root") else list(tmp_path.rglob("evacuation_*.html"))
    assert pages
    for page in pages:
        for n, m in enumerate(re.finditer(r"<script(?![^>]*src)[^>]*>(.*?)</script>", page.read_text(encoding="utf-8"), re.S)):
            js = tmp_path / f"s{n}.js"
            js.write_text(m.group(1), encoding="utf-8")
            res = subprocess.run(["node", "--check", str(js)], capture_output=True, text=True)
            assert res.returncode == 0, res.stderr[:300]


def test_fit_to_data_recovers_the_infection_rate(tmp_path):
    import json
    import numpy as np
    from project import Project
    from workflows.base import WorkflowContext
    from workflows.fit_to_data import FitToDataWorkflow, _sir
    ctx = WorkflowContext(project=Project(tmp_path / "p"))
    t = np.arange(0, 70.0)
    truth = _sir(t, 0.45, 0.2, 5, 200000, None, "new_cases")
    rng = np.random.default_rng(1)
    obs = np.maximum(0, truth + rng.normal(0, truth.max() * 0.04, len(t))).round()
    r = FitToDataWorkflow().run(ctx, data=json.dumps([float(v) for v in obs]), model="sir", population=200000, forecast=10)
    assert r["success"], r
    assert abs(r["r0"] - 2.25) < 0.25, r["r0"]                      # true R0 is 0.45 / 0.2
    names = {a.split("/")[-1] for a in r["artifacts"]}
    assert {"fit_curve.png", "fit_residuals.png", "fit_parameters.md"} <= names


def test_fit_to_data_ranks_curves_and_refuses_bad_input(tmp_path):
    import json
    import numpy as np
    from project import Project
    from workflows.base import WorkflowContext
    from workflows.fit_to_data import FitToDataWorkflow
    ctx = WorkflowContext(project=Project(tmp_path / "p"))
    x = np.arange(40.0)
    y = 1000 / (1 + np.exp(-0.3 * (x - 18))) + np.random.default_rng(2).normal(0, 12, 40)
    r = FitToDataWorkflow().run(ctx, data=json.dumps([[float(a), float(b)] for a, b in zip(x, y)]))
    assert r["success"] and r["model"] == "logistic", r
    ctx.experiment = None
    assert not FitToDataWorkflow().run(ctx, data="1,2,3")["success"]
    ctx.experiment = None
    assert not FitToDataWorkflow().run(ctx, csv_path="/etc/passwd")["success"]       # reads only what the project allows


def test_residual_dots_below_zero_are_not_clipped():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from workflows._chart_polish import _zero_baseline
    fig, ax = plt.subplots()
    ax.axhline(0)
    ax.scatter([1, 2, 3, 4], [-3, 2, -1, 4])
    _zero_baseline(ax)
    assert ax.get_ylim()[0] < 0
    plt.close(fig)


def test_sensitivity_ranks_drivers_and_gives_risk(tmp_path):
    import json
    from project import Project
    from workflows.base import WorkflowContext
    from workflows.sensitivity import SensitivityWorkflow
    ctx = WorkflowContext(project=Project(tmp_path / "p"))
    r = SensitivityWorkflow().run(ctx, expression="a * 5 + b + 0.01 * c", inputs=json.dumps({"a": [0, 1], "b": [0, 1], "c": [0, 1]}),
                                  output_name="load", threshold=4.0, samples=512)
    assert r["success"], r
    ranking = r["ranking"]
    assert [x["input"] for x in ranking] == ["a", "b", "c"]
    assert 0.9 < ranking[0]["first_order"] < 1.0                     # a carries 25 of the ~26 units of variance
    assert abs(ranking[0]["total_effect"] - 25 / 26.0) < 0.05
    assert 0.2 < r["probability"] < 0.4                              # 5a + b > 4 needs a above about 0.8
    names = {a.split("/")[-1] for a in r["artifacts"]}
    assert {"sensitivity_ranking.png", "tornado.png", "output_distribution.png", "driver_scatter.png", "sensitivity_indices.md"} <= names
    # interactions are detected: a product has no first-order-only explanation
    r2 = SensitivityWorkflow().run(ctx, expression="x * y", inputs=json.dumps({"x": [-1, 1], "y": [-1, 1]}))
    assert r2["success"] and r2["interaction"] > 0.5, r2


def test_sensitivity_refuses_unsafe_or_broken_input(tmp_path):
    import json
    from project import Project
    from workflows.base import WorkflowContext
    from workflows.sensitivity import SensitivityWorkflow
    wf = SensitivityWorkflow()
    ctx = WorkflowContext(project=Project(tmp_path / "p"))
    ins = json.dumps({"a": [1, 2]})
    for bad in ("__import__('os').system('x')", "a.real", "open('f')", "b + 1", "a ** [1]"):
        ctx.experiment = None
        assert not wf.run(ctx, expression=bad, inputs=ins)["success"], bad
    ctx.experiment = None
    assert not wf.run(ctx, expression="a * 0 + 3", inputs=ins)["success"]                      # constant result: nothing to rank
    ctx.experiment = None
    assert isinstance(wf.run(ctx, expression="1 / (a - 1.5)", inputs=ins), dict)           # passes through a pole; must answer, not crash
    ctx.experiment = None
    assert not wf.run(ctx, expression="a", inputs=json.dumps({"a": [2, 1]}))["success"]
    ctx.experiment = None
    assert not wf.run(ctx, csv_path="/etc/passwd", output_column="y")["success"]


def test_sensitivity_from_a_table(tmp_path):
    import json
    import numpy as np
    from project import Project
    from workflows.base import WorkflowContext
    from workflows.sensitivity import SensitivityWorkflow
    ctx = WorkflowContext(project=Project(tmp_path / "p"))
    rng = np.random.default_rng(3)
    u, v, w = rng.uniform(0, 1, (3, 300))
    y = 4 * u + 0.5 * v + rng.normal(0, 0.05, 300)
    r = SensitivityWorkflow().run(ctx, data=json.dumps({"u": u.tolist(), "v": v.tolist(), "w": w.tolist(), "y": y.tolist()}), output_column="y", samples=512)
    assert r["success"], r
    assert r["ranking"][0]["input"] == "u" and r["ranking"][-1]["input"] == "w", r["ranking"]
