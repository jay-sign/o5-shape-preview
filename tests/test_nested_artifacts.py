from project_store import ProjectStore


def _touch(p, data=b"x"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


def test_nested_deliverables_lists_charts_and_skips_internal_dirs(tmp_path):
    art = tmp_path / "artifacts"
    _touch(art / "charts" / "a.png")
    _touch(art / "renders" / "sub" / "b.mp4")
    _touch(art / "renders" / "sub" / "deep" / "c.png")      # three levels: skipped
    _touch(art / "replay_data" / "t.json")
    _touch(art / "frames" / "f.png")
    _touch(art / "charts" / "notes.bin")                     # wrong extension
    _touch(art / "charts" / ".hidden.png")
    names = sorted(p.name for p in ProjectStore._nested_deliverables(art))
    assert names == ["a.png", "b.mp4"]


def test_nested_deliverables_missing_dir_and_cap(tmp_path):
    assert ProjectStore._nested_deliverables(tmp_path / "none") == []
    for i in range(5):
        _touch(tmp_path / "artifacts" / "charts" / f"{i}.png")
    assert len(ProjectStore._nested_deliverables(tmp_path / "artifacts", max_files=3)) == 3
