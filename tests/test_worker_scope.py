import sys, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pytest
from tools.tool_scope import ToolScope


@pytest.fixture
def scope(tmp_path):
    proj = tmp_path / "p"; exp = proj / "experiments" / "e"; app = tmp_path / "app" / "e"
    for d in (exp / "world", app / "temp", app / "jobs", app / "backups"):
        d.mkdir(parents=True)
    (proj / "world.xml").write_text("<m/>"); (exp / "world" / "world.xml").write_text("<m/>")
    s = ToolScope()
    s.set_context(project=types.SimpleNamespace(dir=proj), experiment=types.SimpleNamespace(dir=exp, jobs_dir=app / "jobs", backups_dir=app / "backups", temp_dir=app / "temp"))
    return s, proj, exp, app


def test_reads_reach_project_but_not_elsewhere(scope, tmp_path):
    s, proj, exp, app = scope
    assert s.resolve("../../world.xml", must_exist=True) == (proj / "world.xml").resolve()
    (tmp_path / "secret.txt").write_text("x")
    with pytest.raises(ValueError):
        s.resolve(str(tmp_path / "secret.txt"), must_exist=True)


def test_writes_never_leave_experiment(scope):
    s, proj, exp, app = scope
    with pytest.raises(ValueError):
        s.resolve("../../world.xml", write=True)
    with pytest.raises(ValueError):
        s.resolve(str(proj / "world.xml"), write=True)
    assert s.resolve("notes.md", write=True) == (exp / "notes.md").resolve()


def test_pinned_world_readable_not_writable(scope):
    s, proj, exp, app = scope
    assert s.resolve("world/world.xml", must_exist=True)
    with pytest.raises(ValueError):
        s.resolve("world/world.xml", write=True)
    with pytest.raises(ValueError):
        s.resolve("world/new.xml", write=True)


def test_temp_is_appdata(scope):
    s, proj, exp, app = scope
    assert s.resolve("temp/x.py", write=True) == (app / "temp" / "x.py").resolve()
