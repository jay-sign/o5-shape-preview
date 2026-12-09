"""Procedural lightweight Blender starter scenes distilled from Camper Highway Cruise, Sunlit Classroom, and Orbital Deck."""
from __future__ import annotations

import math
from typing import Any


def _mat(name: str, rgba: tuple[float, float, float, float], rough: float = 0.5, metal: float = 0.0, emit: tuple[float, float, float] | None = None):
    import bpy
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if emit is not None and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*emit, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 1.6
    return mat


def _box(name: str, loc: tuple[float, float, float], size: tuple[float, float, float], mat=None):
    import bpy
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size
    bpy.ops.object.transform_apply(scale=True)
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


def build_camper_highway_scene(road_length: float = 140.0) -> dict[str, Any]:
    """Crowned highway ribbon, fog lines, roadside berm, and multi-wheel cab-over camper ready for ``vehicle_drive``."""
    import bpy
    from shape_tools import stage

    bpy.ops.wm.read_factory_settings(use_empty=True)
    stage.build_stage("golden_hour", floor="grass", physics=False)
    asphalt = _mat("HighwayAsphalt", (0.12, 0.125, 0.135, 1.0), rough=0.82)
    fog = _mat("FogLineWhite", (0.90, 0.90, 0.88, 1.0), rough=0.55)
    body_mat = _mat("CamperCream", (0.94, 0.91, 0.84, 1.0), rough=0.32)
    stripe_mat = _mat("CamperCerulean", (0.20, 0.52, 0.78, 1.0), rough=0.28)
    tire_mat = _mat("TireRubber", (0.07, 0.07, 0.08, 1.0), rough=0.85)

    cx = road_length / 2.0 - 15.0
    _box("Highway_Asphalt", (cx, 0.0, 0.03), (road_length, 8.2, 0.06), asphalt)
    _box("Highway_FogLine_Left", (cx, 3.4, 0.065), (road_length, 0.16, 0.01), fog)
    _box("Highway_FogLine_Right", (cx, -3.4, 0.065), (road_length, 0.16, 0.01), fog)
    _box("Highway_CenterDash", (cx, 0.0, 0.065), (road_length, 0.14, 0.01), _mat("DashYellow", (0.85, 0.68, 0.16, 1.0), rough=0.5))

    body = _box("Camper_Body", (0.0, 0.0, 1.45), (5.2, 2.05, 1.95), body_mat)
    stripe = _box("Camper_Stripe", (0.0, 0.0, 1.15), (5.24, 2.08, 0.34), stripe_mat)
    stripe.parent = body
    cab = _box("Camper_CabOver", (2.15, 0.0, 2.25), (1.35, 1.96, 0.65), body_mat)
    cab.parent = body

    wheels = []
    wheel_r = 0.38
    for tag, wx, wy in [("Wheel_FL", 1.55, 1.02), ("Wheel_FR", 1.55, -1.02), ("Wheel_RL", -1.55, 1.02), ("Wheel_RR", -1.55, -1.02)]:
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=wheel_r, depth=0.26, location=(wx, wy, wheel_r + 0.06), rotation=(math.pi / 2, 0.0, 0.0))
        w = bpy.context.active_object
        w.name = tag
        w.data.materials.append(tire_mat)
        w.parent = body
        wheels.append(tag)

    return {"preset": "camper_highway", "subject": body.name, "wheels": wheels, "lighting": "golden_hour"}


def build_classroom_scene() -> dict[str, Any]:
    """Sunlit windowed classroom enclosure with perimeter walls/floor and interior rigid-body furniture props."""
    import bpy
    from shape_tools import stage

    bpy.ops.wm.read_factory_settings(use_empty=True)
    stage.build_stage("golden_classroom", floor="wood", physics=False)
    wall_mat = _mat("ClassroomPlaster", (0.88, 0.85, 0.78, 1.0), rough=0.78)
    wood_mat = _mat("DeskOak", (0.58, 0.38, 0.22, 1.0), rough=0.45)
    frame_mat = _mat("DeskSteel", (0.28, 0.30, 0.33, 1.0), rough=0.35, metal=0.75)
    board_mat = _mat("ChalkboardGreen", (0.08, 0.24, 0.16, 1.0), rough=0.65)

    # Perimeter walls (open on -Y window side to let golden afternoon sun stream across the floor)
    _box("Room_Floor", (0.0, 0.0, -0.1), (9.6, 7.6, 0.2), wood_mat)
    _box("Room_Ceiling", (0.0, 0.0, 3.4), (9.6, 7.6, 0.2), wall_mat)
    _box("Room_Wall_Back", (0.0, 3.7, 1.65), (9.6, 0.2, 3.3), wall_mat)
    _box("Room_Wall_Front", (4.7, 0.0, 1.65), (0.2, 7.6, 3.3), wall_mat)
    _box("Room_Wall_Rear", (-4.7, 0.0, 1.65), (0.2, 7.6, 3.3), wall_mat)
    # Window sill & mullions on -Y leaving tall sunny apertures
    _box("Window_Sill", (0.0, -3.7, 0.45), (9.6, 0.22, 0.9), wall_mat)
    for mx in (-3.2, 0.0, 3.2):
        _box(f"Window_Mullion_{mx:.0f}", (mx, -3.7, 2.1), (0.14, 0.18, 2.4), frame_mat)
    _box("Chalkboard", (4.54, 0.0, 1.75), (0.06, 3.8, 1.3), board_mat)

    props = []
    podium = _box("Prop_Podium", (3.2, -0.6, 0.55), (0.65, 1.1, 1.1), wood_mat)
    props.append(podium.name)
    for r_i, rx in enumerate((-1.8, -0.2, 1.4)):
        for c_i, ry in enumerate((-1.8, 0.0, 1.8)):
            desk = _box(f"Prop_Desk_{r_i}_{c_i}", (rx, ry, 0.72), (0.65, 0.95, 0.06), wood_mat)
            chair = _box(f"Prop_Chair_{r_i}_{c_i}", (rx - 0.55, ry, 0.45), (0.42, 0.44, 0.05), frame_mat)
            props.extend([desk.name, chair.name])

    return {"preset": "classroom", "props": props, "lighting": "golden_classroom"}


def build_orbital_deck_scene() -> dict[str, Any]:
    """Orbital observation corridor with brushed deck, viewport mullions, and curved illuminated Earth limb."""
    import bpy
    from shape_tools import stage

    bpy.ops.wm.read_factory_settings(use_empty=True)
    stage.build_stage("orbital", floor=None, physics=False)
    hull_mat = _mat("BulkheadAlloy", (0.24, 0.26, 0.30, 1.0), rough=0.34, metal=0.82)
    deck_mat = _mat("BrushedDeckFloor", (0.18, 0.20, 0.24, 1.0), rough=0.22, metal=0.88)
    accent_mat = _mat("CorridorBeacon", (0.95, 0.97, 1.0, 1.0), rough=0.2, emit=(0.82, 0.92, 1.0))
    earth_mat = _mat("EarthAtmosphereLimb", (0.12, 0.34, 0.72, 1.0), rough=0.45, emit=(0.15, 0.42, 0.90))

    _box("Deck_Floor", (0.0, 0.0, -0.1), (16.0, 4.4, 0.2), deck_mat)
    _box("Deck_Ceiling", (0.0, 0.0, 3.1), (16.0, 4.4, 0.2), hull_mat)
    _box("Deck_Wall_Port", (0.0, 2.1, 1.5), (16.0, 0.2, 3.0), hull_mat)
    _box("Deck_Lower_Sill", (0.0, -2.1, 0.4), (16.0, 0.22, 0.8), hull_mat)
    _box("Deck_Header", (0.0, -2.1, 2.75), (16.0, 0.22, 0.5), hull_mat)
    for ix, mx in enumerate((-6.0, -3.0, 0.0, 3.0, 6.0)):
        _box(f"Viewport_Mullion_{ix}", (mx, -2.1, 1.6), (0.18, 0.24, 2.0), hull_mat)
        _box(f"Corridor_Strip_{ix}", (mx, 0.0, 2.96), (0.8, 0.12, 0.04), accent_mat)

    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=42.0, location=(0.0, -52.0, -18.0))
    earth = bpy.context.active_object
    earth.name = "Earth_Limb"
    earth.data.materials.append(earth_mat)

    crates = []
    for k, (cx, cy, cz) in enumerate([(-2.0, 0.3, 1.1), (0.6, -0.4, 1.4), (2.8, 0.2, 0.9)]):
        crate = _box(f"ZeroG_Container_{k}", (cx, cy, cz), (0.45, 0.45, 0.45), _mat(f"AlloyCrate_{k}", (0.76, 0.54, 0.22, 1.0), rough=0.3, metal=0.6))
        crates.append(crate.name)

    return {"preset": "orbital_deck", "props": crates, "lighting": "orbital"}


STARTERS = {
    "camper_highway": build_camper_highway_scene,
    "classroom": build_classroom_scene,
    "orbital_deck": build_orbital_deck_scene,
}


def build_preset(name: str):
    """Build one of the named procedural visual-physics starters inside ``bpy``."""
    key = (name or "").strip().lower()
    if key not in STARTERS:
        raise ValueError(f"Unknown preset '{name}'. Available: {', '.join(STARTERS)}")
    return STARTERS[key]()
