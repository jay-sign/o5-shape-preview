import os, re, sys, time, types
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools.scratch import make_scratch, prune, prune_experiment, scratch

SKIP_DIRS = {"libs", "projects", "demos", "sandbox", "cloud_worker", "backend-bundle", "build", "node_modules", "out", "scratch", "tests", ".venv", "generators", "_inspect", "__pycache__", ".git", "release", "dist"}
ALLOW = {"tools/scratch.py", "tools/code_editor.py", "shape_tools/replay.py", "tools/compute/kaggle_backend.py", "tools/compute/runner_entry.py"}   # kaggle_backend: remote Kaggle bootstrap script string; runner_entry: runs inside isolated cloud job_dir
BANNED = re.compile(r"tempfile\.(mkdtemp|TemporaryDirectory|NamedTemporaryFile|gettempdir|mkstemp)|\"\.temp\"|'\.temp'|/ \"_frames\"|_temp_video_frames")


def _iter_python_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fname in filenames:
            if fname.endswith(".py"):
                yield Path(dirpath) / fname


def test_no_system_or_visible_temp_in_source():
    bad = []
    for p in _iter_python_files():
        rel = p.relative_to(ROOT).as_posix()
        if rel in ALLOW:
            continue
        for n, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if BANNED.search(line) and not line.lstrip().startswith("#"):
                bad.append(f"{rel}:{n}: {line.strip()[:90]}")
    assert not bad, "temp work must go through tools.scratch:\n" + "\n".join(bad)


def test_scratch_lives_in_appdata(tmp_path, monkeypatch):
    monkeypatch.setenv("O5_SHAPE_APP_DATA_DIR", str(tmp_path / "app"))
    monkeypatch.delenv("O5_TEMP_DIR", raising=False)
    d = make_scratch("t_")
    assert (tmp_path / "app" / "temp") in d.parents
    with scratch("u_") as s:
        (s / "a").write_text("x")
    assert not s.exists()


def test_prune(tmp_path):
    old = tmp_path / "old"; old.mkdir(); (old / "f").write_text("x")
    new = tmp_path / "new"; new.mkdir()
    past = time.time() - 3 * 86400
    os.utime(old, (past, past))
    assert prune(tmp_path, 1.0) == 1 and not old.exists() and new.exists()


def test_prune_experiment_leaves_cache(tmp_path):
    dirs = {k: tmp_path / k for k in ("temp", "jobs", "backups", "cache")}
    for d in dirs.values():
        d.mkdir(); (d / "x").mkdir()
        past = time.time() - 90 * 86400; os.utime(d / "x", (past, past))
    e = types.SimpleNamespace(temp_dir=dirs["temp"], jobs_dir=dirs["jobs"], backups_dir=dirs["backups"], cache_dir=dirs["cache"])
    r = prune_experiment(e)
    assert r == {"temp": 1, "jobs": 1, "backups": 1}
    assert (dirs["cache"] / "x").exists()
