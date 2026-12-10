"""The packaged backend must contain everything the app imports: lay the bundle out exactly as build_backend does and run from it."""
import json
import subprocess
import sys
import textwrap

import pytest

import build_backend


@pytest.fixture(scope="module")
def bundle(tmp_path_factory):
    b = tmp_path_factory.mktemp("bundle")
    build_backend.assemble_sources(b)
    build_backend.compile_and_strip_project_source(b)
    return b


def _run(bundle, tmp_path, code):
    script = "import sys, json\nsys.path.insert(0, %r)\n%s" % (str(bundle), textwrap.dedent(code))
    r = subprocess.run([sys.executable, "-W", "error::RuntimeWarning", "-c", script], cwd=tmp_path, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_bundle_has_the_folders_and_data_the_app_needs(bundle):
    for rel in (
        "kits/robot/PLAYBOOK.md",
        "kits/robot/skills/walk.json",
        "kits/robot/references/ruins_parkour/course_plan.json",
        "kits/voting/PLAYBOOK.md",
        "kits/city/PLAYBOOK.md",
        "kits/slime/PLAYBOOK.md",
        "kits/driving/PLAYBOOK.md",
        "kits/village/PLAYBOOK.md",
        "kits/soft_creatures/PLAYBOOK.md",
        "kits/impact/assets/ferrari_scan.npz",
        "kits/blender_physics/presets.pyc",
        "libs/agentforge/agentforge",
        "libs/agentforge/agentforge/envs/terrain_driving/weights/best.npz",
        "libs/cityflow/cityflow",
        "libs/cityflow/cityflow/web/three.min.js",
        "libs/evolab/evolab",
        "libs/evolab/evolab/creatures/sim.js",
        "libs/o5_studio/o5_studio",
        "prompts/main_agent.md",
        "tools/CATALOG.md",
        "docs/API_CHEATSHEET.md",
        "tools/api_inspect.pyc",
        "workflows/registry.pyc",
        "kits/base.pyc",
        "ai/config_store.pyc",
        "ai/auth/_oauth_loopback.pyc",
        "ai/auth/antigravity_auth.pyc",
        "ai/auth/codex_auth.pyc",
        "ai/auth/gemini_web_auth.pyc",
    ):
        assert (bundle / rel).exists(), rel
    assert not (bundle / "workflows" / "registry.py").exists()                     # source is stripped, as in a release
    assert not (bundle / "ai" / ".credentials").exists()                           # zero user credentials shipped
    assert not list((bundle / "libs").rglob("tests"))                              # dev folders stay out


def test_bundled_ai_config_and_oauth_modules_run(bundle, tmp_path):
    """Compiled .pyc bundle supports desktop AI config persistence and loopback OAuth."""
    out = _run(bundle, tmp_path, """
        import tempfile, pathlib
        from ai.config_store import load_ai_config, save_ai_config, masked_ai_config
        from ai.auth.antigravity_auth import start_antigravity_oauth
        from ai.auth.codex_auth import start_codex_oauth
        d = pathlib.Path(tempfile.mkdtemp()) / "appdata"
        save_ai_config({"client_type": "CODEX", "codex": {"reasoning_effort": "high"}}, base_dir=d)
        snap = masked_ai_config(base_dir=d)
        h1 = start_antigravity_oauth(base_dir=d, port=0)
        p1 = h1.port
        h1.cancel()
        h2 = start_codex_oauth(base_dir=d, port=0)
        p2 = h2.port
        h2.cancel()
        print(json.dumps({
            "ct": snap["client_type"],
            "eff": snap["codex"]["reasoning_effort"],
            "ports": [p1 > 0, p2 > 0],
        }))
    """)
    assert out["ct"] == "CODEX" and out["eff"] == "high" and out["ports"] == [True, True]


def test_remote_runtime_zip_excludes_heavy_binaries(tmp_path):
    import zipfile
    import build_backend

    build_backend.assemble_sources(tmp_path)
    build_backend.bundle_remote_runtime(tmp_path)
    rt_zip = tmp_path / "tools" / "compute" / "remote_runtime.zip"
    assert rt_zip.exists()
    with zipfile.ZipFile(rt_zip, "r") as zf:
        names = zf.namelist()
    assert any(n.startswith("kits/") for n in names)
    for name in names:
        assert not name.endswith((".glb", ".hdr", ".blend", "ferrari_scan.npz", "three.min.js", ".dll", ".so", ".dylib")), name


def test_kit_and_library_workflows_run_from_the_bundle(bundle, tmp_path):
    out = _run(bundle, tmp_path, """
        import tempfile, pathlib
        from project import Project
        from workflows.base import WorkflowContext
        from workflows.chain_reaction import ChainReactionWorkflow
        from workflows.alien_life import AlienLifeWorkflow
        from workflows.city_outbreak import CityOutbreakWorkflow
        from kits.base import all_kits
        import importlib, pkgutil, kits
        [importlib.import_module('kits.' + m.name) for m in pkgutil.iter_modules(kits.__path__) if m.ispkg]
        ctx = lambda: WorkflowContext(project=Project(pathlib.Path(tempfile.mkdtemp()) / "p"), experiment=None, reporter=None, cancel_token=lambda: False)
        a = ChainReactionWorkflow().run(ctx(), path="straight", dominoes=12, search=False, film=False)
        b = AlienLifeWorkflow().run(ctx(), steps=1000, seeds=1)
        c = CityOutbreakWorkflow().run(ctx(), agents=800, days=40, seeds=1, animate=False, responses="masks")
        import agentforge, cityflow, evolab, o5_studio
        print(json.dumps({"ok": [a["success"], b["success"], c["success"]], "playbooks": all(k.playbook() for k in all_kits()), "kits": len(all_kits())}))
    """)
    assert out["ok"] == [True, True, True] and out["playbooks"] and out["kits"] >= 15


def test_tools_keep_their_descriptions_in_compiled_form(bundle, tmp_path):
    """The model learns what a tool does from its docstring; compiling with -OO would strip it."""
    out = _run(bundle, tmp_path, """
        from workflows.registry import default_registry
        from workflows.base import WorkflowContext
        from tools.api_inspect import inspect_api
        from project import Project
        import tempfile, pathlib
        ctx = WorkflowContext(project=Project(pathlib.Path(tempfile.mkdtemp()) / "p"), experiment=None, reporter=None, cancel_token=lambda: False)
        empty = [w.id for w in default_registry().all() if not (w.as_tool(ctx).__doc__ or "").strip()]
        api_out = inspect_api("evolab.plots.plot_progress")
        print(json.dumps({"empty": empty, "has_title": "title:" in api_out and "subtitle:" in api_out}))
    """)
    assert out["empty"] == [] and out["has_title"]
