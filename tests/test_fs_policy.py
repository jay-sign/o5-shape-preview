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
