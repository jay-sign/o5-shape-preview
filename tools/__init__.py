"""
Tools: Unified Agent Capabilities Repository.
=============================================

Central registry for all agent tools:
  - General capabilities (file, edit, search, shell, python, vision, web)
  - Specialized capabilities (experiment_design, surrogates)
  - Context scoping manager (tool_scope)
"""

# Native supervisors need only explicit filesystem/runner submodules. Avoid
# loading the optional tool registry (including training and rendering stacks).
import os as _os

if _os.environ.get("O5_NATIVE_UTILITY_PROCESS") == "1":
    __all__ = []
else:
    from .tool_scope import tool_scope, ToolScope
    from .api_inspect import api_tools, inspect_api
    from .file_tools import file_tools
    from .code_editor import edit_tools
    from .code_search import search_tools
    from .shell_tools import shell_tools, command_tools, worker_command_tools
    from .vision_tools import vision_tools
    from .web_tools import web_tools
    from .experiment_design import (
        experiment_design_tools,
        validate_experiment_design,
    )
    from .execution_tools import execution_tools
    try:
        from .surrogates import surrogate_tools
    except ImportError as _exc:  # torch is optional: surrogate tools are simply unavailable without it
        from ai import ToolCollection as _ToolCollection
        surrogate_tools = _ToolCollection()
        print(f"[tools] surrogate tools disabled ({_exc})", file=__import__("sys").stderr)
    from .artifacts import (
        catalog_tools,
        design_tools,
        chart_tools,
        diagram_tools,
        interactive_tools,
        visuals_tools,
        table_tools,
        deck_tools,
        story_tools,
        report_tools,
        media_tools,
        qa_tools,
        artifact_tools,
        build_toolkit,
    )

    __all__ = [
        # Scoping context
        "tool_scope",
        "ToolScope",
        # General Agent Tools
        "file_tools",
        "edit_tools",
        "search_tools",
        "shell_tools",
        "worker_command_tools",
        "command_tools",
        "vision_tools",
        "web_tools",
        # Specialized Domain Tools
        "experiment_design_tools",
        "validate_experiment_design",
        "execution_tools",
        "surrogate_tools",
        # Artifact & Presentation Tools
        "catalog_tools",
        "design_tools",
        "chart_tools",
        "diagram_tools",
        "interactive_tools",
        "visuals_tools",
        "table_tools",
        "deck_tools",
        "story_tools",
        "report_tools",
        "media_tools",
        "qa_tools",
        "artifact_tools",
        "build_toolkit",
    ]
