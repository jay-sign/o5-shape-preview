"""Urban & Geospatial Simulation runtime bridge.

Provides macro/micro traffic simulation, OpenStreetMap ingestion, what-if layout
comparison, and automated procedural 3D MuJoCo MJCF world generation.

Usage:
    from kernel import sim
    from kernel.sim import City, compare_layouts, city_to_mujoco_xml

    # 1. Load from real places or templates
    city = City.load("Jaipur", radius=1500)
    # or: city = City.template("grid")

    # 2. What-if layout experiments
    alt = city.fork("add-ring-bypass")
    alt.add_road(...)
    cmp = sim.compare_layouts(city, alt)
    print(cmp.summary())

    # 3. Export to 3D MuJoCo physics world
    xml_str = city.to_mujoco_xml("world.xml")
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np

try:
    import urbansim as us
    from urbansim import (
        Building,
        City,
        Comparison,
        Edge,
        Node,
        TEMPLATES,
        UrbanSimError,
        Workspace,
        compare,
        launch,
        render_png,
        render_comparison_video,
    )
    _URBANSIM_AVAILABLE = True
except ImportError as _exc:
    import warnings
    warnings.warn(f"urbansim could not be imported ({_exc}). Install urbansim_toolkit's requirements so city workflows use it.", RuntimeWarning, stacklevel=2)
    _URBANSIM_AVAILABLE = False
    City = Any
    Comparison = Any
    us = None


def is_available() -> bool:
    """Return True if the urbansim toolkit is available."""
    return _URBANSIM_AVAILABLE


def city_to_mujoco_xml(
    city: Any,
    path: str | Path | None = None,
    ground_size: float = 1200.0,
    max_roads: int = 400,
    max_buildings: int = 300,
) -> str:
    """Procedurally compiles a 2D City network into a valid 3D MuJoCo MJCF XML string.

    Args:
        city: An urbansim.City instance.
        path: Optional file path to save the generated world.xml.
        ground_size: Half-width of the terrain ground plane in meters.
        max_roads: Maximum road segments to export into MuJoCo geoms.
        max_buildings: Maximum 3D extruded building blocks to export.

    Returns:
        The generated MuJoCo MJCF XML string.
    """
    if not _URBANSIM_AVAILABLE:
        raise RuntimeError("urbansim is required for city_to_mujoco_xml")

    xml_lines = [
        f'<mujoco model="urbansim_{city.scenario.replace(" ", "_")}">',
        '  <compiler angle="degree" coordinate="local" balanceinertia="true"/>',
        '  <option gravity="0 0 -9.81" timestep="0.01"/>',
        '  <visual>',
        '    <headlight ambient="0.4 0.4 0.4" diffuse="0.8 0.8 0.8" specular="0.1 0.1 0.1"/>',
        '    <rgba haze="0.15 0.25 0.35 1"/>',
        '  </visual>',
        '  <asset>',
        '    <texture type="skybox" builtin="gradient" rgb1="0.3 0.5 0.7" rgb2="0 0 0" width="512" height="512"/>',
        '    <material name="asphalt" rgba="0.18 0.18 0.20 1" specular="0.2" roughness="0.8"/>',
        '    <material name="bridge_deck" rgba="0.35 0.38 0.42 1" specular="0.3"/>',
        '    <material name="curb" rgba="0.8 0.75 0.2 1" specular="0.1"/>',
        '    <material name="ground_mat" rgba="0.1 0.12 0.14 1"/>',
        '    <material name="building_res" rgba="0.4 0.45 0.5 1"/>',
        '    <material name="building_office" rgba="0.25 0.5 0.75 1"/>',
        '    <material name="building_retail" rgba="0.8 0.4 0.25 1"/>',
        '    <material name="building_ind" rgba="0.5 0.4 0.35 1"/>',
        '  </asset>',
        '  <worldbody>',
        '    <light pos="0 0 500" dir="0 0 -1" diffuse="1 1 1" specular="0.3 0.3 0.3"/>',
        f'    <geom name="ground" type="plane" size="{ground_size} {ground_size} 0.1" material="ground_mat"/>',
    ]

    # Export road geometry segments
    road_count = 0
    seen_segments = set()
    for eid, e in city.edges.items():
        geom = e.geom
        half_width = max(1.75, (e.lanes * 3.5) / 2.0)
        is_bridge = getattr(e, "bridge", False)
        mat = "bridge_deck" if is_bridge else "asphalt"
        z_elev = 2.5 if is_bridge else 0.05

        for i in range(len(geom) - 1):
            p1, p2 = np.array(geom[i]), np.array(geom[i+1])
            # Key rounded to nearest 0.5m to avoid exact overlaps
            seg_key = (round(min(p1[0], p2[0]), 1), round(min(p1[1], p2[1]), 1),
                       round(max(p1[0], p2[0]), 1), round(max(p1[1], p2[1]), 1))
            if seg_key in seen_segments:
                continue
            seen_segments.add(seg_key)

            mid = (p1 + p2) / 2.0
            diff = p2 - p1
            length = float(np.linalg.norm(diff))
            if length < 1e-2:
                continue
            angle = float(np.degrees(np.arctan2(diff[1], diff[0])))
            xml_lines.append(
                f'    <geom name="road_{eid}_{i}" type="box" '
                f'pos="{mid[0]:.2f} {mid[1]:.2f} {z_elev:.2f}" '
                f'size="{length/2:.2f} {half_width:.2f} 0.05" '
                f'euler="0 0 {angle:.2f}" material="{mat}"/>'
            )
            road_count += 1
            if road_count >= max_roads:
                break
        if road_count >= max_roads:
            break

    # Export 3D extruded building blocks
    bldg_count = 0
    for bid, b in city.buildings.items():
        cx, cy = b.centroid
        h = max(5.0, b.height if getattr(b, "height", None) else b.floors * 3.2)
        poly = np.array(b.poly) if hasattr(b, "poly") else np.array([[cx - 10, cy - 10], [cx + 10, cy + 10]])
        half_x = max(3.5, float(poly[:, 0].max() - poly[:, 0].min()) / 2.0)
        half_y = max(3.5, float(poly[:, 1].max() - poly[:, 1].min()) / 2.0)

        use = getattr(b, "use", "residential")
        mat = "building_office" if use == "office" else (
            "building_retail" if use == "retail" else (
                "building_ind" if use == "industrial" else "building_res"
            )
        )
        xml_lines.append(
            f'    <geom name="bldg_{bid}" type="box" '
            f'pos="{cx:.2f} {cy:.2f} {h/2:.2f}" '
            f'size="{half_x:.2f} {half_y:.2f} {h/2:.2f}" material="{mat}"/>'
        )
        bldg_count += 1
        if bldg_count >= max_buildings:
            break

    xml_lines.extend([
        '  </worldbody>',
        '</mujoco>'
    ])

    xml_str = "\n".join(xml_lines)
    if path:
        p = Path(path).resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(xml_str, encoding="utf-8")
    return xml_str


# Monkey-patch City with .to_mujoco_xml() if urbansim is present
if _URBANSIM_AVAILABLE and hasattr(City, "__dict__"):
    def _city_to_mujoco_method(self, path=None, **kwargs):
        return city_to_mujoco_xml(self, path=path, **kwargs)
    City.to_mujoco_xml = _city_to_mujoco_method


def compare_layouts(base: Any, *others: Any, kind: str = "assignment") -> Any:
    """Run assignment / simulation if needed and return a Comparison object."""
    if not _URBANSIM_AVAILABLE:
        raise RuntimeError("urbansim is required for compare_layouts")
    return us.compare(base, *others, kind=kind)


__all__ = [
    "Building",
    "City",
    "Comparison",
    "Edge",
    "Node",
    "TEMPLATES",
    "UrbanSimError",
    "Workspace",
    "city_to_mujoco_xml",
    "compare",
    "compare_layouts",
    "is_available",
    "launch",
    "render_comparison_video",
    "render_png",
]
