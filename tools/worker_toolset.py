"""The curated tool lists for the Designer, Worker and Reviewer.

The full tool modules stay available to other agents. The experiment agents get a trimmed set:
fewer, clearly distinct tools are chosen better than eighty overlapping ones.

What was removed and why:
* file_tools: directory create/delete/copy, file info, exists, rename. Writing a file creates its folders,
  ``move_file`` covers rename, and ``list_directory`` / ``find_files`` cover the rest.
* edit_tools: chunked write and the symbol-level editors (rarely used; ``replace_in_file`` covers them).
* command tools: no shell text (see ``worker_command_tools``), no interactive stdin, no second file lister
  (``search_files`` / ``list_files`` duplicate ``search_code`` / ``find_files``).
* artifact tools: the slide-by-slide deck builders; ``build_results_deck`` builds a whole deck in one call.
"""
from __future__ import annotations

from . import artifact_tools as _artifact, edit_tools as _edit, file_tools as _file
from .artifacts import GROUPS as _ART_GROUPS, default_ws as _art_ws
from .artifacts import _o5 as _o5_mod
from .shell_tools import worker_command_tools as _commands


def _without(collection, *names: str):
    for name in names:
        collection = collection - name
    return collection


agent_file_tools = _without(
    _file, "create_directory", "delete_directory", "get_file_info", "copy_directory", "rename_file", "path_exists")
agent_edit_tools = _without(
    _edit, "write_file_chunked", "replace_symbol", "delete_symbol", "insert_into_class")
agent_command_tools = _without(
    _commands, "write_command_input", "list_commands", "search_files", "list_files")
_worker_catalog_tools = _o5_mod.catalog.build(
    _art_ws, [n for n in _ART_GROUPS if n not in ("catalog", "deck", "qa")]
)
agent_artifact_tools = _worker_catalog_tools + _without(
    _artifact, "get_toolkit_catalog", "describe_tool",
    "create_deck", "add_bullets_slide", "add_image_slide", "add_split_slide", "add_metrics_slide",
    "add_table_slide", "add_compare_slide", "add_steps_slide", "add_statement_slide", "add_section_slide",
    "add_quote_slide", "add_custom_slide", "remove_slide", "get_deck_outline", "build_deck")

def _only(collection, *names: str):
    from ai import ToolCollection
    picked = ToolCollection()
    for fn, meta in collection._tools:
        if fn.__name__ in names:
            picked._tools.append((fn, meta))
    return picked


# The Reviewer reads and inspects; it needs to list and find files and to look at video frames, nothing that edits.
reviewer_extra_tools = _only(_file, "list_directory", "find_files") + _only(_artifact, "sample_video_frames")

__all__ = ["reviewer_extra_tools", "agent_file_tools", "agent_edit_tools", "agent_command_tools", "agent_artifact_tools"]
