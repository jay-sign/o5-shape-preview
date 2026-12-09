"""Procedural Blender builder for the Ruins Runner parkour course (avoids shipping a 21 MB static .blend)."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

RUINS_DIR = Path(__file__).resolve().parent / "references" / "ruins_parkour"


def build_ruins_parkour_scene(preset_lighting: str = "golden_hour") -> dict[str, Any]:
    """Build the Ruins Runner obstacle boxes, crouch gate, gap chasm, and fallen trunk cleanly inside ``bpy``."""
    import bpy
    from shape_tools import stage

    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    stage.build_stage(preset_lighting, floor="stone", physics=False)
    plan = json.loads((RUINS_DIR / "course_plan.json").read_text(encoding="utf-8"))
    created: list[str] = []
    mat_stone = bpy.data.materials.new("RuinStone")
    mat_stone.use_nodes = True
    bsdf = mat_stone.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.46, 0.43, 0.39, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.85

    for idx, col in enumerate(plan.get("colliders", [])):
        if col.get("kind") != "box":
            continue
        name = str(col.get("name", f"collider_{idx}"))
        pos = col["pos"]
        hs = col["half_size"]
        yaw = float(col.get("yaw", 0.0))
        bpy.ops.mesh.primitive_cube_add(size=2.0, location=tuple(pos))
        obj = bpy.context.active_object
        obj.name = name
        obj.scale = tuple(hs)
        obj.rotation_euler = (0.0, 0.0, yaw)
        bpy.ops.object.transform_apply(scale=True)
        obj.data.materials.append(mat_stone)
        created.append(name)

    return {"course_length_m": float(plan["arc_length"][-1]), "colliders": len(created), "names": created[:20]}
