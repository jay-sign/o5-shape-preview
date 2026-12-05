import os
import sys

import pytest

import libs_path


@pytest.fixture(autouse=True)
def _restore_gl_env():
    """Do not leak MUJOCO_GL / DISPLAY env changes to later tests."""
    keys = ("MUJOCO_GL", "DISPLAY", "WAYLAND_DISPLAY")
    saved = {k: os.environ.get(k) for k in keys}
    try:
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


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
