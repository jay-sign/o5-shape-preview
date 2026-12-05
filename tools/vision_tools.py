"""
Vision & Viewport Inspection Tools for AI Agent

Provides visual inspection tools allowing the agent to visually see and analyze
rendered images and multi-angle scene snapshots via multimodal vision.

Usage:
    from tools.vision_tools import vision_tools
    agent.tools.include(vision_tools)
"""

from __future__ import annotations

import os
from pathlib import Path
import mimetypes

from ai import ToolCollection, ToolResponse
from .tool_scope import tool_scope


vision_tools = ToolCollection()

MAX_ATTACH_BYTES = 20_000_000


@vision_tools
def attach_file(path: str) -> ToolResponse:
    """
    Attach a project file for the model to inspect.

    Use this for images, PDFs, text documents, audio, video, or any other
    artifact the active model accepts. The file is not parsed by this tool; it
    is returned as a model attachment. Paths must stay inside the configured
    project, and the result reports the detected MIME type and byte size.

    Args:
        path: File to attach, relative to the project.
    """
    try:
        file_path = tool_scope.resolve(path, must_exist=True)
    except ValueError as exc:
        return ToolResponse(
            output={"success": False, "error": str(exc)},
            files=[]
        )
    if not file_path.is_file():
        return ToolResponse(output={"success": False, "error": f"not a file: {path}"}, files=[])
    size = file_path.stat().st_size
    if size > MAX_ATTACH_BYTES:
        hint = " Use sample_video_frames to look at a video." if (mimetypes.guess_type(file_path.name)[0] or "").startswith("video/") else ""
        return ToolResponse(output={"success": False, "error": f"file is too large to attach ({size / 1e6:.0f} MB; limit {MAX_ATTACH_BYTES // 1_000_000} MB).{hint}"}, files=[])
    mime_type, _ = mimetypes.guess_type(file_path.name)
    rel_path: str | None = None
    for base, prefix in (
        (getattr(tool_scope, "root", None), ""),
        (getattr(tool_scope, "temp_dir", None), "temp/"),
        (getattr(getattr(tool_scope, "project", None), "dir", None), ""),
    ):
        if base is None:
            continue
        try:
            rel_path = prefix + str(file_path.relative_to(Path(base).resolve())).replace("\\", "/")
            break
        except ValueError:
            continue
    if rel_path is None:
        rel_path = str(file_path).replace("\\", "/")
    return ToolResponse(
        output={
            "success": True,
            "path": rel_path,
            "bytes": file_path.stat().st_size,
            "mime_type": mime_type or "application/octet-stream",
        },
        files=[str(file_path)]
    )


@vision_tools
def view_image(path: str) -> ToolResponse:
    """Attach an image from the project for visual inspection.

    This compatibility convenience validates that the selected file is an
    image, then delegates to attach_file. Use attach_file for PDFs and other
    supported model attachments.

    Args:
        path: Image file to look at, relative to the project.
    """
    try:
        resolved = tool_scope.resolve(path, must_exist=True)
    except ValueError as exc:
        return ToolResponse(output={"success": False, "error": str(exc)}, files=[])
    if not (mimetypes.guess_type(resolved.name)[0] or "").startswith("image/"):
        return ToolResponse(output={"success": False, "error": f"not an image: {path}"}, files=[])
    return attach_file(path)
