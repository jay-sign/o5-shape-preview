import os, sys, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pytest
from tools.fs_policy import FsPolicy, write_text, edit_text, read_text
from tools.calc import calculate
from tools.script_runner import run_script


@pytest.fixture
def env(tmp_path):
    proj = tmp_path / "proj"; exp = proj / "experiments" / "e1"; app = tmp_path / "app" / "e1"
    for d in (exp, app / "temp", app / "cache", app / "jobs", app / "backups"):
        d.mkdir(parents=True)
    (proj / "world.xml").write_text("<mujoco/>")
    e = types.SimpleNamespace(dir=exp, temp_dir=app / "temp", cache_dir=app / "cache",
                              jobs_dir=app / "jobs", backups_dir=app / "backups")
    return FsPolicy.for_experiment(e, types.SimpleNamespace(dir=proj)), proj, exp, app


def test_write_inside_experiment(env):
    pol, proj, exp, app = env
    assert write_text(pol, "scripts/a.py", "print(1)").startswith("Successfully")
    assert (exp / "scripts" / "a.py").is_file()


@pytest.mark.parametrize("bad", ["../../world.xml", "../x.txt", "/etc/passwd_test", "project/world.xml",
                                 "world.xml", "assets/m.glb", "project.json"])
def test_write_denied(env, bad):
    pol, proj, exp, app = env
    assert write_text(pol, bad, "x").startswith("Error")
    assert (proj / "world.xml").read_text() == "<mujoco/>"


def test_symlink_escape_denied(env):
    pol, proj, exp, app = env
    os.symlink(proj, exp / "link")
    assert write_text(pol, "link/world.xml", "x").startswith("Error")
    assert (proj / "world.xml").read_text() == "<mujoco/>"


def test_temp_goes_to_appdata(env):
    pol, proj, exp, app = env
    write_text(pol, "temp/probe.py", "print(2)")
    assert (app / "temp" / "probe.py").is_file()
    assert not (exp / "temp").exists() and not (exp / ".temp").exists()
    assert write_text(pol, "temp/../../escape.txt", "x").startswith("Error")


def test_no_experiment_blocks_writes():
    assert write_text(None, "a.txt", "x").startswith("Error")
    assert edit_text(None, "a.txt", "a", "b").startswith("Error")


def test_edit_cannot_touch_project_world(env):
    pol, proj, exp, app = env
    assert edit_text(pol, "world.xml", "mujoco", "x").startswith("Error")
    assert edit_text(pol, "../../world.xml", "mujoco", "x").startswith("Error")


def test_read_anywhere(env):
    pol, proj, exp, app = env
    assert "mujoco" in read_text(pol, "world.xml")
    assert "mujoco" in read_text(pol, str(proj / "world.xml"))


def test_run_script_ledger_and_confinement(env):
    pol, proj, exp, app = env
    write_text(pol, "scripts/a.py", "print(21*2)")
    out = run_script(pol, "scripts/a.py")
    assert "42" in out and "succeeded" in out
    assert (exp / "script_runs.jsonl").read_text().count("\n") == 1
    assert run_script(pol, "../../world.xml").startswith("Error")
    assert run_script(pol, "scripts/missing.py").startswith("Error")
    write_text(pol, "temp/t.py", "print('t')")
    assert "t" in run_script(pol, "temp/t.py")


def test_calc():
    assert calculate("2**10 + sqrt(16)") == "1028.0"
    assert calculate("__import__('os')").startswith("Error")
    assert calculate("(1).__class__").startswith("Error")
    assert calculate("9**9**9").startswith("Error")


def _run(pol, name, body):
    write_text(pol, f"scripts/{name}.py", body)
    return run_script(pol, f"scripts/{name}.py")


def test_guard_allows_normal_work(env):
    pol, proj, exp, app = env
    out = _run(pol, "ok", "import json, tempfile, math\nopen('out.json','w').write(json.dumps({'x': math.pi}))\n"
                          "open('temp_probe.txt','w').write('x')\nwith tempfile.TemporaryFile() as f: f.write(b'1')\nprint(open(" + repr(str(proj / 'world.xml')) + ").read())")
    assert "succeeded" in out and "<mujoco/>" in out
    assert (exp / "out.json").is_file()


def test_guard_blocks_escape_attempts(env):
    pol, proj, exp, app = env
    for name, body in {
        "w_project": f"open(r'{proj / 'world.xml'}','w').write('x')",
        "w_rel": "open('../../world.xml','w').write('x')",
        "rm": f"import os; os.remove(r'{proj / 'world.xml'}')",
        "mv": f"import shutil; shutil.move(r'{proj / 'world.xml'}', 'stolen.xml')",
        "sub": "import subprocess; subprocess.run(['echo','hi'])",
        "net": "import socket; socket.create_connection(('example.com', 80), 1)",
        "pinned": "open('world/world.xml','w').write('x')",
    }.items():
        out = _run(pol, name, body)
        assert "failed" in out and "o5-guard" in out, (name, out)
    assert (proj / "world.xml").read_text() == "<mujoco/>"


def test_deliverables_are_found_by_bare_file_name(tmp_path):
    """A workflow reports 'chart.png'; view_image/read_file must find it in the experiment's artifacts folder."""
    from project import Project
    from tools.fs_policy import FsPolicy
    pr = Project(tmp_path / "p")
    exp = pr.experiment()
    exp.artifacts_dir.mkdir(parents=True, exist_ok=True)
    (exp.artifacts_dir / "chart.png").write_bytes(b"png")
    assert FsPolicy.for_experiment(exp, pr).resolve_read("chart.png") == (exp.artifacts_dir / "chart.png").resolve()


def test_reads_stay_in_the_project_and_never_reach_credentials(env, tmp_path):
    from tools.fs_policy import APP_DIR
    pol, proj, exp, app = env
    outside = tmp_path / "elsewhere.txt"
    outside.write_text("secret")
    assert read_text(pol, str(outside)).startswith("Error") and "outside this project" in read_text(pol, str(outside))
    assert "credentials" in read_text(pol, str(APP_DIR / ".credentials" / "gemini-cli" / "me@example.com.json"))
    assert read_text(None, "x").startswith("Error")


def test_agents_can_read_a_kit_playbook_and_the_catalog_but_not_write_there(env):
    from tools.tool_scope import tool_scope
    pol, proj, exp, app = env
    assert "robot" in read_text(pol, "kits/robot/PLAYBOOK.md").lower()
    assert "AgentEvolutionWorkflow" in read_text(pol, "workflows/agent_evolution.py")
    assert "kernel.lab" in read_text(pol, "tools/CATALOG.md")
    assert tool_scope.resolve("kits/robot/PLAYBOOK.md", must_exist=True).name == "PLAYBOOK.md"
    from tools.fs_policy import APP_DIR
    assert write_text(pol, str(APP_DIR / "kits" / "robot" / "PLAYBOOK.md"), "x").startswith("Error")      # the app's files are read-only
    assert write_text(pol, str(APP_DIR / "workflows" / "agent_evolution.py"), "x").startswith("Error")


def test_edit_file_refuses_an_ambiguous_target(env):
    pol, proj, exp, app = env
    write_text(pol, "a.py", "x = 1\nx = 1\n")
    out = edit_text(pol, "a.py", "x = 1", "x = 2")
    assert out.startswith("Error") and "2 times" in out and (exp / "a.py").read_text() == "x = 1\nx = 1\n"
    assert edit_text(pol, "a.py", "x = 1\nx = 1", "x = 3").startswith("Successfully")


def test_guard_blocks_reading_credentials(env):
    pol, proj, exp, app = env
    cred = proj / ".credentials" / "gemini-cli"
    cred.mkdir(parents=True)
    (cred / "me@example.com.json").write_text('{"refresh_token": "x"}')
    out = _run(pol, "cred", f"print(open(r'{cred / 'me@example.com.json'}').read())")
    assert "failed" in out and "credentials" in out and "refresh_token" not in out
    out = _run(pol, "envfile", f"open(r'{proj / '.env'}').read()")
    assert "failed" in out
    ai_cfg = proj / "ai_config.json"
    ai_cfg.write_text('{"client_type": "CODEX"}')
    assert "credentials" in read_text(pol, str(ai_cfg)).lower()
    out = _run(pol, "aicfg", f"open(r'{ai_cfg}').read()")
    assert "failed" in out and "CODEX" not in out


def test_worker_commands_may_start_helpers_but_not_shells(env):
    from tools.script_runner import guard_command
    pol, proj, exp, app = env
    write_text(pol, "scripts/helpers.py", "import subprocess, sys\n"
               "print(subprocess.run([sys.executable, '--version'], capture_output=True, text=True).stdout.strip() or 'py')\n"
               "try:\n    subprocess.run(['bash', '-c', 'echo hi'])\nexcept PermissionError as e:\n    print('blocked', e)\n"
               "try:\n    import os; os.system('echo hi')\nexcept PermissionError as e:\n    print('blocked system')\n")
    argv, extra = guard_command(pol, ["python", "scripts/helpers.py"])
    import subprocess, os
    res = subprocess.run(argv, capture_output=True, text=True, env={**os.environ, **extra}, cwd=exp)
    assert "Python" in res.stdout and "blocked" in res.stdout and res.stdout.count("blocked") == 2, res.stdout + res.stderr
