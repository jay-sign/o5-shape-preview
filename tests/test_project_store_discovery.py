import json
from pathlib import Path

from project import Project
from project_store import ProjectStore


def test_category_folders_are_never_migrated_into_fake_projects(tmp_path):
    """Grouping folders like Demos/ or Legacy Projects/ inside projects/ must not become projects themselves."""
    base = tmp_path
    proj_root = base / "projects"

    # Empty container folders + nested real projects
    legacy_group = proj_root / "Legacy Projects"
    real_legacy = legacy_group / "warm_classroom__abc123"
    real_legacy.mkdir(parents=True)
    (real_legacy / "scene.blend").write_bytes(b"BLENDER-test")

    demos_group = proj_root / "Demos"
    real_demo = demos_group / "common_ground"
    Project(real_demo, name="Common Ground")

    # Separate empty folder with no project files at all
    empty_misc = proj_root / "Scratch"
    empty_misc.mkdir(parents=True)

    store = ProjectStore(base)
    store.ensure_dirs()

    # Container / empty folders must NEVER be auto-mutated with project.json or chats/
    assert not (legacy_group / "project.json").exists()
    assert not (legacy_group / "chats").exists()
    assert not (demos_group / "project.json").exists()
    assert not (demos_group / "chats").exists()
    assert not (empty_misc / "project.json").exists()
    assert not (empty_misc / "chats").exists()

    summaries = store.list_summaries()
    slugs = {s["slug"] for s in summaries}
    assert "Legacy Projects" not in slugs
    assert "Demos" not in slugs
    assert "Scratch" not in slugs
    assert "warm_classroom__abc123" in slugs
    assert "common_ground" in slugs


def test_ignores_accidental_empty_chat_stubs_on_category_folders(tmp_path):
    """If an older run stamped a bare {name, slug, created} + empty chats/001 on a container folder, still skip it."""
    base = tmp_path
    demos = base / "projects" / "Demos"
    stub_chat = demos / "chats" / "001"
    stub_chat.mkdir(parents=True)
    (demos / "project.json").write_text(json.dumps({"name": "demos", "slug": "Demos", "created": 100.0}), encoding="utf-8")
    (stub_chat / "chat.json").write_text(
        json.dumps({"prompt": "Demos", "slug": "Demos", "chat_id": "001", "log": [], "files": []}),
        encoding="utf-8",
    )

    nested = demos / "real_demo"
    Project(nested, name="Real Demo")

    store = ProjectStore(base)
    summaries = store.list_summaries()
    assert [s["name"] for s in summaries] == ["real_demo"]


def test_discovers_root_demos_and_resolves_disambiguated_slugs(tmp_path):
    """Projects in <base_dir>/demos/ and projects/ are discovered together without colliding."""
    base = tmp_path
    app_proj = base / "projects" / "my_world"
    Project(app_proj, name="my_world")

    same_name_demo = base / "demos" / "my_world"
    Project(same_name_demo, name="my_world")

    unique_demo = base / "demos" / "Car Crush"
    Project(unique_demo, name="Car Crush")

    store = ProjectStore(base)
    summaries = store.list_summaries()
    by_slug = {s["slug"]: s for s in summaries}

    assert len(summaries) == 3
    assert "my_world" in by_slug and by_slug["my_world"]["is_demo"] is False
    assert "Car Crush" in by_slug and by_slug["Car Crush"]["is_demo"] is True

    demo_my_world = [s for s in summaries if s["name"] == "my_world" and s["is_demo"]]
    assert len(demo_my_world) == 1
    disamb_slug = demo_my_world[0]["slug"]
    assert disamb_slug != "my_world"
    assert store.dir_for(disamb_slug).resolve() == same_name_demo.resolve()
    loaded = store.load(disamb_slug)
    assert loaded is not None and loaded["slug"] == disamb_slug


def test_random_external_folder_registration_preserves_user_files_and_avoids_slug_collisions(tmp_path):
    """Opening any arbitrary folder via New Project works safely even if its name collides with an existing project."""
    base = tmp_path / "workspace"
    internal = base / "projects" / "my_sim"
    Project(internal, name="my_sim")

    # External random folder outside workspace sharing the same folder basename and containing user files
    external = tmp_path / "random_location" / "my_sim"
    external.mkdir(parents=True)
    user_img = external / "render_reference.png"
    user_img.write_bytes(b"png-bytes")

    # Initializing Project on the external folder must NOT move or delete existing user files
    Project(external, name="my_sim")
    assert user_img.is_file()

    store = ProjectStore(base)
    entry = store.register_project(external, name="my_sim")
    ext_slug = entry["slug"]
    assert ext_slug != "my_sim"

    summaries = store.list_summaries()
    by_slug = {s["slug"]: s for s in summaries}
    assert "my_sim" in by_slug and ext_slug in by_slug
    assert store.dir_for("my_sim").resolve() == internal.resolve()
    assert store.dir_for(ext_slug).resolve() == external.resolve()

    # Deleting external project from app unregisters it without removing disk files
    assert store.delete(ext_slug) == "unregistered"
    assert external.is_dir() and user_img.is_file()
