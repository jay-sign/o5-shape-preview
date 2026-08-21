"""
blendkit -- reverse-engineer any .blend into portable Python.

A general, workflow-agnostic toolkit.  Nothing in here knows about buildings; it
walks whatever node graphs, meshes, materials, objects and collections a file
contains and turns them into something you can inspect, diff, replay, or compile
to source.

    ir        .blend -> JSON IR      (version-tolerant RNA introspection)
    report    IR -> readable text    (indented pseudo-code per node tree)
    rebuild   IR -> live datablocks  (interprets the IR at runtime)
    codegen   IR -> Python source    (compiles the IR to standalone scripts)
    cli       command-line front end for all of the above

Typical loop::

    import bpy
    from blendkit import ir, report, rebuild, codegen

    bpy.ops.wm.open_mainfile(filepath="thing.blend")
    data = ir.extract_blend()
    ir.write_ir(data, "thing.json")
    print(report.format_ir_summary(data))

    bpy.ops.wm.read_factory_settings(use_empty=True)
    rep = rebuild.rebuild_all(data)            # replay into an empty file
    print(rep.summary())

    codegen.write(data, "build_thing.py")      # or compile it to source

The IR is plain JSON with portable ID references (``{"__id__": "materials",
"name": "w2"}``), so it survives Blender version changes and can be diffed in
review.  Node properties are captured by walking ``node.bl_rna.properties``
rather than a hand-maintained table, which is what lets a file authored in 3.3
rebuild under 5.0.
"""

from __future__ import annotations

from . import codegen, ir, rebuild, report
from .codegen import generate as generate_source
from .codegen import write as write_source
from .ir import extract_blend, read_ir, write_ir
from .rebuild import RebuildReport, populate_node_tree, rebuild_all
from .report import format_ir_summary, format_tree

__all__ = [
    "ir", "report", "rebuild", "codegen",
    "extract_blend", "read_ir", "write_ir",
    "format_ir_summary", "format_tree",
    "rebuild_all", "populate_node_tree", "RebuildReport",
    "generate_source", "write_source",
]

__version__ = "1.0.0"
