import json

import pytest

from project import Project
from tools.shell_tools import run_command, worker_command_tools
from tools.tool_scope import tool_scope


@pytest.fixture
def exp(tmp_path):
    pr = Project(tmp_path / "proj")
    e = pr.experiment(prompt="t")
    saved = dict(tool_scope.__dict__)
    tool_scope.set_context(project=pr, experiment=e)
    yield pr, e
    tool_scope.__dict__.clear()
    tool_scope.__dict__.update(saved)
    for name, value in list(tool_scope.__dict__.items()):
        if name.startswith('_bound_'):
            value.set(None)


def test_shells_and_inline_python_refused(exp):
    for cmd in (["bash", "-c", "echo hi"], ["python3", "-c", "print(1)"], ["python3"], ["sh", "x"]):
        out = run_command(cmd)
        assert out["success"] is False and out["error_type"] == "invalid_request", cmd


def test_script_runs_guarded(exp, tmp_path):
    pr, e = exp
    (e.dir / "ok.py").write_text("open('out.txt','w').write('x'); print('fine')")
    (e.dir / "bad.py").write_text(f"open({str(pr.dir / 'project_leak.txt')!r},'w').write('x')")
    ok = run_command(["python3", "ok.py"])
    assert ok["success"] is True and "fine" in ok["stdout"], ok
    bad = run_command(["python3", "bad.py"])
    assert bad["success"] is False and "o5-guard" in (bad.get("stderr") or "") + bad.get("error", ""), bad
    assert not (pr.dir / "project_leak.txt").exists()


def test_script_outside_experiment_refused(exp, tmp_path):
    outside = tmp_path / "evil.py"
    outside.write_text("print(1)")
    out = run_command(["python3", str(outside)])
    assert out["success"] is False


def test_spawn_allowed_for_worker_scripts(exp):
    _, e = exp
    (e.dir / "sp.py").write_text(
        "import subprocess, sys\n"
        "res = subprocess.run([sys.executable, '--version'], capture_output=True, text=True)\n"
        "print((res.stdout or res.stderr).strip(), 'spawned')\n"
    )
    out = run_command(["python3", "sp.py"])
    assert out["success"] is True and "spawned" in out["stdout"], out


def test_worker_has_no_shell_text_tools():
    names = {fn.__name__ for fn, _ in worker_command_tools._tools}
    assert "run_shell" not in names and "start_shell" not in names and "run_command" in names
