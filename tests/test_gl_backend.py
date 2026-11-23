import sys

import libs_path


def test_headless_linux_gets_an_offscreen_backend(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    for k in ("MUJOCO_GL", "DISPLAY", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(k, raising=False)
    assert libs_path.ensure_gl_backend() == "egl"


def test_a_display_or_the_users_choice_is_left_alone(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("MUJOCO_GL", raising=False)
    monkeypatch.setenv("DISPLAY", ":0")
    assert libs_path.ensure_gl_backend() is None
    monkeypatch.setenv("MUJOCO_GL", "osmesa")
    assert libs_path.ensure_gl_backend() == "osmesa"


def test_windows_and_mac_are_untouched(monkeypatch):
    monkeypatch.delenv("MUJOCO_GL", raising=False)
    monkeypatch.delenv("DISPLAY", raising=False)
    for plat in ("win32", "darwin"):
        monkeypatch.setattr(sys, "platform", plat)
        assert libs_path.ensure_gl_backend() is None
