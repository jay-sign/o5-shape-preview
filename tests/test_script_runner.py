

def test_scripts_can_import_the_app_kernel_kits_and_libraries(tmp_path, monkeypatch):
    """Worker scripts rely on kernel.lab, kits and the libraries being importable however the app was started."""
    from project import Project
    from tools.fs_policy import FsPolicy, write_text
    from tools.script_runner import run_script
    monkeypatch.delenv("PYTHONPATH", raising=False)
    pr = Project(tmp_path / "p")
    pol = FsPolicy.for_experiment(pr.experiment(), pr)
    write_text(pol, "scripts/t.py", "import kernel.lab.society, kits.society.world, agentforge, cityflow, evolab, o5_studio\nprint('imports fine')\n")
    assert "imports fine" in run_script(pol, "scripts/t.py", None, 120)
