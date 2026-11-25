import ast, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SHARED = {"base", "registry", "_lab", "_world_service", "_kit_agent", "_args", "_present", "_chart_polish", "__init__"}
FAMILY = {("experiment", "experiment_simulation"), ("experiment_resume", "experiment_simulation")}   # thin wrappers of one pipeline


def _imports(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 1 and node.module:
            yield node.module.split(".")[0]


def test_workflows_do_not_import_each_other():
    wf_dir = ROOT / "workflows"
    names = {p.stem for p in wf_dir.glob("*.py")}
    bad = []
    for p in wf_dir.glob("*.py"):
        if p.stem in SHARED or p.stem == "main_agent":
            continue
        for mod in _imports(p):
            if mod in names and mod not in SHARED and mod != p.stem and (p.stem, mod) not in FAMILY:
                bad.append(f"{p.stem} -> {mod}")
    assert not bad, "workflows must share code through libraries, not each other:\n" + "\n".join(bad)


def test_every_workflow_has_routing_and_prompt_is_generated():
    from workflows.registry import default_registry
    reg = default_registry()
    missing = [w.tool_name for w in reg.all() if not w.routing]
    assert not missing, f"workflows without a routing line: {missing}"
    prompt = (ROOT / "prompts" / "main_agent.md").read_text(encoding="utf-8")
    assert "{routing}" in prompt
    for w in reg.all():
        assert f"`{w.tool_name}`" not in prompt.split("### Routing guide")[1].split("## Report what the tools returned")[0].replace("{routing}", "")


def test_every_workflow_binds_as_a_tool_with_a_schema():
    from ai import ToolCollection
    from workflows.registry import default_registry
    tools, failed, seen = ToolCollection(), [], set()
    for wf in default_registry().all():
        try:
            fn = wf.as_tool(None)
            tools(fn)
        except Exception as exc:  # noqa: BLE001
            failed.append(f"{wf.id}: {exc}")
        assert wf.tool_name not in seen, f"duplicate tool name {wf.tool_name}"
        seen.add(wf.tool_name)
        assert fn.__name__ == wf.tool_name, f"{wf.id}: function name {fn.__name__} differs from tool_name {wf.tool_name}"
    assert not failed, failed
