"""Shared fixtures."""
import pytest


@pytest.fixture(autouse=True)
def _restore_tool_scope():
    """Workflows bind the tool scope (project, experiment, temp dir); no test may leak that into the next one."""
    from tools.tool_scope import tool_scope
    from shape_tools import runner
    saved = {k: v for k, v in vars(tool_scope).items() if k.startswith("_default_")}
    bound = {n: getattr(tool_scope, n).get() for n in dir(tool_scope) if n.startswith("_bound_")}
    runner.reset_cancelled()
    yield
    runner.reset_cancelled()
    for k, v in saved.items():
        setattr(tool_scope, k, v)
    for n, v in bound.items():
        getattr(tool_scope, n).set(v)
