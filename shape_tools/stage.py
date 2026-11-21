"""A small cinematic stage for Blender motion: floor, sky, light, camera, render, and a quality gate.

The visual-physics workflow used to drop grey cubes on a grey plane under a bare sun
and aim a fixed camera at nothing in particular. This module is the part that makes a
motion shot look *shot*:

* :func:`build_stage` - a floor, a gradient sky and one of the named lighting setups in
  :mod:`shape_tools.lighting` (it reuses :func:`shape_tools.scene.light`, so a stage and a
  generated world are lit by the same table).
* :func:`style_bodies` - colour for bodies that arrive with none: a curated palette, or a
  real PBR surface from :mod:`shape_tools.surfaces`.
* :func:`sample_path` + :func:`direct_camera` - find where the action is on every frame,
  smooth that path, and keyframe a camera (orbit, hero push-in, wide, chase, side track)
  that keeps it framed. This is what stops a tumbling pile leaving the shot.
* :func:`configure_render` - one place for engine, samples, motion blur, resolution.
* :func:`probe_and_fix` + :func:`check_stills` - render three tiny frames before the real
  render, correct exposure and framing if they are dark, blown out or empty, and judge the
  final stills afterwards so the workflow can report honestly.

The numeric helpers at the top need no Blender, so they are unit-tested directly.
``bpy`` is imported lazily, inside the functions that need it.
"""

from __future__ import annotations

import math
import os
import random
from pathlib import Path
from typing import Any, Iterable, Sequence

# ---------------------------------------------------------------------------
# numeric helpers (no bpy)
# ---------------------------------------------------------------------------

#: Muted, harmonious body colours (linear RGB). Chosen to read against a mid-grey floor
#: under AgX without any one of them dominating the frame.
PALETTES: dict[str, list[tuple[float, float, float]]] = {
    "warm": [(0.62, 0.20, 0.10), (0.80, 0.46, 0.14), (0.86, 0.68, 0.30), (0.45, 0.25, 0.18), (0.70, 0.34, 0.28), (0.30, 0.45, 0.42)],
    "cool": [(0.10, 0.28, 0.46), (0.14, 0.50, 0.55), (0.34, 0.55, 0.72), (0.52, 0.62, 0.40), (0.78, 0.80, 0.84), (0.60, 0.30, 0.40)],
    "toy": [(0.80, 0.12, 0.10), (0.95, 0.62, 0.08), (0.12, 0.45, 0.80), (0.14, 0.62, 0.30), (0.55, 0.22, 0.70), (0.92, 0.88, 0.80)],
    "mono": [(0.82, 0.82, 0.80), (0.60, 0.60, 0.60), (0.38, 0.38, 0.40), (0.20, 0.20, 0.22), (0.72, 0.52, 0.30)],
}

CAMERA_MODES = ("orbit", "hero", "wide", "top", "chase", "side", "static")


def gaussian_smooth(values: Sequence[float], sigma: float) -> list[float]:
    """Gaussian-smooth a 1-D series; edges are mirrored so the ends do not sag."""
    n = len(values)
    if n == 0 or sigma <= 0.05:
        return [float(v) for v in values]
    radius = max(1, int(math.ceil(sigma * 3)))
    weights = [math.exp(-0.5 * (k / sigma) ** 2) for k in range(-radius, radius + 1)]
    total = sum(weights)
    out = []
    for i in range(n):
        acc = 0.0
        for k, w in zip(range(-radius, radius + 1), weights):
            j = i + k
            if j < 0:
                j = -j
            if j >= n:
                j = 2 * (n - 1) - j
            j = min(max(j, 0), n - 1)
            acc += w * values[j]
        out.append(acc / total)
    return out


def smooth_points(points: Sequence[Sequence[float]], sigma: float) -> list[tuple[float, float, float]]:
    """Smooth a list of (x, y, z) points per axis."""
    if not points:
        return []
    xs = gaussian_smooth([p[0] for p in points], sigma)
    ys = gaussian_smooth([p[1] for p in points], sigma)
    zs = gaussian_smooth([p[2] for p in points], sigma)
    return list(zip(xs, ys, zs))


def _median(values: list[float]) -> float:
    s = sorted(values)
    m = len(s) // 2
    return s[m] if len(s) % 2 else 0.5 * (s[m - 1] + s[m])


def robust_center_radius(points: Sequence[Sequence[float]], keep: float = 0.85) -> tuple[tuple[float, float, float], float]:
    """Where the bulk of ``points`` is, and how wide it is.

    The centre is the per-axis median and the radius the ``keep`` quantile of distances to it,
    so one body flung across the room does not drag the camera with it.
    """
    if not points:
        return (0.0, 0.0, 0.0), 1.0
    cx = _median([p[0] for p in points])
    cy = _median([p[1] for p in points])
    cz = _median([p[2] for p in points])
    dists = sorted(math.dist((p[0], p[1], p[2]), (cx, cy, cz)) for p in points)
    idx = min(len(dists) - 1, max(0, int(math.ceil(keep * len(dists))) - 1))
    return (cx, cy, cz), float(dists[idx])


def fit_distance(radius: float, vertical_fov_deg: float, horizontal_fov_deg: float, margin: float = 1.35) -> float:
    """Camera distance at which a sphere of ``radius`` fits the narrower field of view with ``margin``."""
    half = math.radians(min(vertical_fov_deg, horizontal_fov_deg)) / 2.0
    return max(0.1, radius * margin / math.sin(half))


def milestone_frames(frames: int, count: int = 5) -> list[int]:
    """``count`` frames spread evenly from the first to the last, always including both ends."""
    frames = max(1, int(frames))
    if count <= 1 or frames == 1:
        return [1]
    out = []
    for i in range(count):
        f = 1 + round(i * (frames - 1) / (count - 1))
        if f not in out:
            out.append(int(f))
    return out


def luma_stats(rgb: Any) -> dict[str, float]:
    """Brightness statistics of an ``(h, w, 3|4)`` array with values 0-255 or 0-1."""
    import numpy as np

    a = np.asarray(rgb, dtype="float64")
    if a.max() > 1.5:
        a = a / 255.0
    a = a[..., :3]
    luma = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
    gy, gx = np.gradient(luma)
    detail = float(np.mean(np.hypot(gx, gy)))
    return {
        "mean": float(luma.mean()),
        "p05": float(np.percentile(luma, 5)),
        "p95": float(np.percentile(luma, 95)),
        "dark_fraction": float((luma < 0.04).mean()),
        "bright_fraction": float((luma > 0.96).mean()),
        "detail": detail,
    }


def judge_stats(stats: dict[str, float]) -> list[str]:
    """Why a frame fails, in words the agent can act on; empty when it is fine."""
    problems = []
    if stats["mean"] < 0.14:
        problems.append("too dark")
    elif stats["mean"] > 0.82:
        problems.append("washed out")
    if stats["dark_fraction"] > 0.45:
        problems.append("mostly black")
    if stats["bright_fraction"] > 0.45:
        problems.append("mostly blown to white")
    if stats["p95"] - stats["p05"] < 0.10:
        problems.append("flat, low contrast")
    if stats["detail"] < 0.0015:
        problems.append("almost no detail (blank frame)")
    return problems


def exposure_correction(mean_luma: float, target: float = 0.42, limit: float = 1.5) -> float:
    """Stops of exposure that move ``mean_luma`` toward ``target``, clamped to ``±limit``."""
    mean_luma = min(max(mean_luma, 0.01), 0.99)
    stops = math.log2(target / mean_luma)
    return max(-limit, min(limit, stops))


# ---------------------------------------------------------------------------
# stage: floor, sky, light
# ---------------------------------------------------------------------------

_FLOOR_KINDS = {
    "studio": None,   # plain principled, below
    "concrete": "concrete",
    "wood": "wood",
    "sand": "sand",
    "grass": "grass",
    "snow": "snow",
    "asphalt": "asphalt",
    "stone": "stone_grey",
}

_FLOOR_STYLE = {
    # (colour, roughness): chosen so the floor sits at roughly mid-grey under the matching light
    "studio": ((0.17, 0.18, 0.20), 0.45),
}


def _bpy():
    import bpy

    return bpy


def set_sky_gradient(horizon: tuple[float, float, float], zenith: tuple[float, float, float], strength: float = 1.0) -> None:
    """Replace the world colour with a vertical gradient so the horizon is not a flat grey wall."""
    bpy = _bpy()
    scene = bpy.context.scene
    world = scene.world or bpy.data.worlds.new("StageWorld")
    scene.world = world
    world.use_nodes = True
    tree = world.node_tree
    bg = next((n for n in tree.nodes if n.bl_idname == "ShaderNodeBackground"), None)
    if bg is None:
        bg = tree.nodes.new("ShaderNodeBackground")
    out = next((n for n in tree.nodes if n.bl_idname == "ShaderNodeOutputWorld"), None) or tree.nodes.new("ShaderNodeOutputWorld")
    for node in [n for n in tree.nodes if n.name.startswith("StageSky_")]:
        tree.nodes.remove(node)
    coord = tree.nodes.new("ShaderNodeTexCoord")
    coord.name = "StageSky_coord"
    sep = tree.nodes.new("ShaderNodeSeparateXYZ")
    sep.name = "StageSky_sep"
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    ramp.name = "StageSky_ramp"
    ramp.color_ramp.elements[0].position = 0.46
    ramp.color_ramp.elements[0].color = (*horizon, 1.0)
    ramp.color_ramp.elements[1].position = 0.80
    ramp.color_ramp.elements[1].color = (*zenith, 1.0)
    mapr = tree.nodes.new("ShaderNodeMapRange")
    mapr.name = "StageSky_map"
    mapr.inputs["From Min"].default_value = -1.0
    mapr.inputs["From Max"].default_value = 1.0
    tree.links.new(coord.outputs["Generated"], sep.inputs["Vector"])
    tree.links.new(sep.outputs["Z"], mapr.inputs["Value"])
    tree.links.new(mapr.outputs["Result"], ramp.inputs["Fac"])
    tree.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = strength
    if not bg.outputs["Background"].links:
        tree.links.new(bg.outputs["Background"], out.inputs["Surface"])


def _principled_material(name: str, color: tuple[float, float, float], roughness: float = 0.5, metallic: float = 0.0):
    bpy = _bpy()
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    mat.diffuse_color = (*color, 1.0)
    return mat


def surface(kind: str, **overrides: Any):
    """A named PBR surface from :mod:`shape_tools.surfaces`, or a plain grey one if it cannot be built."""
    try:
        from . import materials

        return materials.material(kind, glb_safe=False, **overrides)
    except Exception:
        return _principled_material(f"Stage_{kind}", (0.5, 0.5, 0.5), 0.6)


def build_stage(
    lighting: str = "studio",
    floor: str | None = "studio",
    size: float = 1500.0,
    sky: tuple[tuple[float, float, float], tuple[float, float, float]] | None = None,
    physics: bool = True,
    **light_overrides: Any,
) -> dict[str, Any]:
    """Floor, sky and lighting for a scene that has none. Returns what was built.

    ``lighting`` is any name in :data:`shape_tools.lighting.LIGHTING` (``studio``, ``noon``,
    ``golden_hour`` ...). The floor is a large plane (passive rigid body when ``physics``), the sky
    a gradient whose horizon tone follows the light preset so the floor fades into it.
    """
    bpy = _bpy()
    from . import lighting as lighting_table
    from . import scene as shape_scene

    spec = lighting_table.resolve(lighting, **light_overrides)
    info = shape_scene.light(lighting, **light_overrides)

    horizon, zenith = sky or _sky_pair(spec.sky_color, lighting)
    set_sky_gradient(horizon, zenith, max(spec.sky_strength, 0.15) * 1.0)

    if floor is None:
        return {"lighting": info, "floor": None, "size_m": 0.0, "floor_object": None}
    mesh = bpy.data.meshes.new("Stage_Floor_Mesh")
    h = size / 2.0
    mesh.from_pydata([(-h, -h, 0), (h, -h, 0), (h, h, 0), (-h, h, 0)], [], [(0, 1, 2, 3)])
    mesh.update()
    ground = bpy.data.objects.new("Stage_Floor", mesh)
    bpy.context.scene.collection.objects.link(ground)
    kind = _FLOOR_KINDS.get(floor, floor)
    if kind is None:
        color, rough = _FLOOR_STYLE["studio"]
        mat = _principled_material("Stage_Floor_Studio", color, rough)
    else:
        mat = surface(kind)
    ground.data.materials.append(mat)
    if physics:
        if bpy.context.scene.rigidbody_world is None:
            bpy.ops.rigidbody.world_add()
        bpy.context.view_layer.objects.active = ground
        ground.select_set(True)
        bpy.ops.rigidbody.object_add(type="PASSIVE")
        ground.select_set(False)
        ground.rigid_body.collision_shape = "MESH"
        ground.rigid_body.friction = 0.75
        ground.rigid_body.restitution = 0.15
    return {"lighting": info, "floor": floor, "size_m": size, "floor_object": ground.name}


def _sky_pair(sky_color: tuple[float, float, float], lighting: str) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    r, g, b = sky_color
    if lighting in ("night", "blue_hour"):
        return (r * 1.6 + 0.01, g * 1.6 + 0.012, b * 1.5 + 0.02), (r * 0.5, g * 0.5, b * 0.7)
    horizon = (min(1.0, r * 1.25 + 0.06), min(1.0, g * 1.2 + 0.06), min(1.0, b * 1.1 + 0.05))
    zenith = (r * 0.62, g * 0.74, b * 0.95)
    return horizon, zenith


def style_bodies(objects: Iterable[Any], palette: str = "warm", surface_kind: str | None = None, seed: int = 11, only_unstyled: bool = True) -> int:
    """Colour bodies. Returns how many were styled.

    ``surface_kind`` assigns one real surface (``brick``, ``wood``, ``metal``...) to all of them,
    otherwise colours cycle through ``palette``. With ``only_unstyled`` an object that already has a
    material is left alone, which keeps a generated world's own look.
    """
    rnd = random.Random(seed)
    colors = PALETTES.get(palette, PALETTES["warm"])
    count = 0
    for obj in objects:
        if obj.type != "MESH":
            continue
        if only_unstyled and obj.data.materials and any(m is not None for m in obj.data.materials):
            continue
        if surface_kind:
            mat = surface(surface_kind)
        else:
            c = colors[rnd.randrange(len(colors))]
            jitter = 0.92 + 0.16 * rnd.random()
            col = tuple(min(1.0, max(0.0, ch * jitter)) for ch in c)
            key = "Stage_" + "_".join(f"{int(ch * 255):02x}" for ch in col)
            mat = _principled_material(key, col, roughness=0.38)
        obj.data.materials.clear()
        obj.data.materials.append(mat)
        count += 1
    return count


_NAME_SURFACES: tuple[tuple[tuple[str, ...], str | None], ...] = (
    (("road", "asphalt", "street", "highway", "runway"), "asphalt"),
    (("grass", "lawn", "terrain", "meadow"), "grass"),
    (("wheel", "tire", "tyre"), None),          # rubber: handled below
    (("floor", "parquet", "plank"), "wood"),
    (("wall", "ceiling", "plaster"), "plaster"),
    (("brick",), "brick"),
    (("concrete", "slab", "pavement"), "concrete"),
    (("metal", "steel", "iron"), "metal"),
    (("ground", "plane", "base"), "concrete"),
)


def style_scene_defaults(objects: Iterable[Any], palette: str = "mono") -> int:
    """Give every mesh that has no material one: a real surface chosen from its name, else a palette colour.

    Meshes that already have a material are never touched, so a generated world keeps its own look.
    Returns how many were styled.
    """
    bare = [o for o in objects if o.type == "MESH" and not any(m is not None for m in o.data.materials)]
    left = []
    count = 0
    for obj in bare:
        name = obj.name.lower()
        hit = next((entry for entry in _NAME_SURFACES if any(k in name for k in entry[0])), None)
        if hit is None:
            left.append(obj)
            continue
        mat = _principled_material("Stage_rubber", (0.025, 0.025, 0.028), 0.85) if hit[1] is None else surface(hit[1])
        obj.data.materials.clear()
        obj.data.materials.append(mat)
        count += 1
    return count + style_bodies(left, palette=palette, only_unstyled=False)


# ---------------------------------------------------------------------------
# camera
# ---------------------------------------------------------------------------


def _fovs(cam_data: Any, width: int, height: int) -> tuple[float, float]:
    sensor = cam_data.sensor_width
    h = 2 * math.degrees(math.atan(sensor / 2.0 / cam_data.lens))
    v = 2 * math.degrees(math.atan((sensor * height / max(width, 1)) / 2.0 / cam_data.lens))
    return v, h


def ensure_camera(scene: Any, lens: float = 38.0) -> Any:
    """The scene camera, created if there is none. Lens is set so framing maths matches what renders."""
    bpy = _bpy()
    cam = scene.camera
    if cam is None or cam.type != "CAMERA":
        data = bpy.data.cameras.new("StageCamera")
        cam = bpy.data.objects.new("StageCamera", data)
        scene.collection.objects.link(cam)
        scene.camera = cam
    cam.data.lens = lens
    cam.data.clip_start = 0.05
    cam.data.clip_end = 2000.0
    return cam


def sample_path(scene: Any, subjects: Sequence[Any], frames: int, keep: float = 0.85) -> list[dict[str, Any]]:
    """For every frame 1..``frames``: robust centre and radius of ``subjects``, plus all positions."""
    path = []
    for f in range(1, frames + 1):
        scene.frame_set(f)
        pts = []
        for o in subjects:
            t = o.matrix_world.translation
            pts.append((t.x, t.y, t.z))
        center, radius = robust_center_radius(pts, keep)
        path.append({"frame": f, "center": center, "radius": radius, "points": pts})
    return path


def direct_camera(
    scene: Any,
    cam: Any,
    path: list[dict[str, Any]],
    mode: str = "orbit",
    fps: int = 24,
    azimuth: float = -55.0,
    elevation: float = 24.0,
    sweep: float = 70.0,
    margin: float = 1.4,
    min_radius: float = 1.2,
    focus: bool = True,
) -> dict[str, Any]:
    """Keyframe ``cam`` over ``path`` so the action stays framed and the motion is smooth.

    Modes: ``orbit`` (slow arc around the action), ``hero`` (fixed three-quarter angle with a gentle
    push-in), ``wide`` (one locked shot fitted to everything that ever moves), ``top`` (high angle),
    ``static`` (a locked shot of the opening frame's extents), and, when each path entry carries a
    ``heading`` (x, y), ``chase`` (behind the subject, three-quarter) and ``side`` (square-on tracking).
    """
    bpy = _bpy()
    from mathutils import Vector

    mode = mode if mode in CAMERA_MODES else "orbit"
    n = len(path)
    if n == 0:
        return {"mode": mode, "frames": 0}
    r = scene.render
    vfov, hfov = _fovs(cam.data, r.resolution_x, r.resolution_y)
    sigma = max(1.0, fps * (0.2 if mode in ("chase", "side") else 0.5))   # tracking shots follow tightly; others glide

    centers = smooth_points([p["center"] for p in path], sigma)
    headings = None
    if mode in ("chase", "side") and all("heading" in p for p in path):
        hx = gaussian_smooth([p["heading"][0] for p in path], sigma * 1.5)
        hy = gaussian_smooth([p["heading"][1] for p in path], sigma * 1.5)
        headings = [math.atan2(b, a) if (a or b) else 0.0 for a, b in zip(hx, hy)]
    radii = gaussian_smooth([max(p["radius"], min_radius) for p in path], sigma)
    # the camera should not breathe: use a slowly growing envelope of the radius
    env = []
    peak = 0.0
    for v in radii:
        peak = max(peak * 0.999, v)
        env.append(peak)
    env = gaussian_smooth(env, sigma * 2)
    # never frame tighter than 80% of the largest spread: stops the shot opening too close on a pile that is still falling
    floor_r = 0.8 * max(radii)
    env = [max(v, floor_r) for v in env]
    all_pts = [pt for p in path for pt in p["points"]]
    (wcx, wcy, wcz), wrad = robust_center_radius(all_pts, 0.97)
    wrad = max(wrad, min_radius)

    cam.animation_data_clear()
    target = None
    if focus:
        target = bpy.data.objects.get("Stage_FocusTarget") or bpy.data.objects.new("Stage_FocusTarget", None)
        if target.name not in scene.collection.objects:
            scene.collection.objects.link(target)
        target.animation_data_clear()
        target.empty_display_size = 0.2

    az0 = math.radians(azimuth)
    el0 = math.radians(62.0 if mode == "top" else (14.0 if mode in ("chase", "side") and elevation == 24.0 else elevation))
    for i, p in enumerate(path):
        f = p["frame"]
        t = i / max(1, n - 1)
        cx, cy, cz = centers[i]
        if mode in ("wide", "static"):
            cx, cy, cz = (wcx, wcy, wcz)
            rad = wrad
            az = az0
        elif mode in ("chase", "side") and headings is not None:
            rad = env[i]
            # behind and a little to one side, or square to the line of travel
            az = headings[i] + (math.pi + math.radians(28) if mode == "chase" else math.pi / 2)
        elif mode == "hero":
            rad = env[i]
            az = az0 + math.radians(sweep * 0.12) * t
        else:  # orbit, top
            rad = env[i]
            az = az0 + math.radians(sweep) * t
        dist = fit_distance(rad, vfov, hfov, margin)
        if mode == "hero":
            dist *= 1.0 - 0.14 * t   # slow push-in
        if headings is not None:
            # look a little ahead of a moving subject so it sits behind the middle of the frame, not on its trailing edge
            cx += math.cos(headings[i]) * 0.5 * rad
            cy += math.sin(headings[i]) * 0.5 * rad
        look = Vector((cx, cy, cz + 0.12 * rad))
        pos = look + Vector((
            dist * math.cos(el0) * math.cos(az),
            dist * math.cos(el0) * math.sin(az),
            dist * math.sin(el0),
        ))
        pos.z = max(pos.z, 0.35)
        cam.location = pos
        cam.rotation_euler = (look - pos).to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
        if target is not None:
            target.location = look
            target.keyframe_insert("location", frame=f)

    if focus and target is not None:
        cam.data.dof.use_dof = True
        cam.data.dof.focus_object = target
        cam.data.dof.aperture_fstop = 9.0   # shallow-ish: a soft background without blurring the action
    return {"mode": mode, "frames": n, "fit_radius_m": round(float(max(radii)), 2), "vfov_deg": round(vfov, 1)}


def subjects_in_view(scene: Any, cam: Any, subjects: Sequence[Any], frames: Iterable[int]) -> float:
    """Fraction of (subject, frame) samples whose centre falls inside the camera frame."""
    from bpy_extras.object_utils import world_to_camera_view

    seen = total = 0
    for f in frames:
        scene.frame_set(f)
        for o in subjects:
            co = world_to_camera_view(scene, cam, o.matrix_world.translation)
            total += 1
            if co.z > 0 and 0.0 <= co.x <= 1.0 and 0.0 <= co.y <= 1.0:
                seen += 1
    return seen / total if total else 1.0


# ---------------------------------------------------------------------------
# render
# ---------------------------------------------------------------------------


def pick_engine() -> str:
    """The render engine: ``O5_SHAPE_BLENDER_ENGINE`` if set, else EEVEE, else Workbench."""
    bpy = _bpy()
    override = os.environ.get("O5_SHAPE_BLENDER_ENGINE", "").strip()
    if override:
        return override
    try:
        ids = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    except Exception:
        ids = []
    for name in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "BLENDER_WORKBENCH"):
        if name in ids:
            return name
    return "BLENDER_EEVEE"


def configure_render(scene: Any, quality: str = "preview", width: int | None = None, height: int | None = None, fps: int = 24, color_look: bool = True) -> dict[str, Any]:
    """Engine, resolution, samples, motion blur and colour management in one call."""
    bpy = _bpy()
    presets = {"draft": (640, 360, 8), "preview": (1280, 720, 24), "final": (1920, 1080, 48)}
    w, h, samples = presets.get(quality, presets["preview"])
    w = int(width or os.environ.get("O5_SHAPE_PREVIEW_WIDTH", w))
    h = int(height or os.environ.get("O5_SHAPE_PREVIEW_HEIGHT", h))
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
    r.fps = fps
    r.image_settings.file_format = "PNG"
    engine = pick_engine()
    try:
        r.engine = engine
    except Exception:
        engine = r.engine
    if engine.startswith("BLENDER_EEVEE"):
        for attr in ("taa_render_samples", "samples"):
            if hasattr(scene.eevee, attr):
                setattr(scene.eevee, attr, samples)
        if hasattr(scene.eevee, "use_shadows"):
            scene.eevee.use_shadows = True
        if hasattr(r, "use_motion_blur") and quality != "draft":
            r.use_motion_blur = True
            r.motion_blur_shutter = 0.35
    elif engine == "BLENDER_WORKBENCH":
        sh = scene.display.shading
        sh.light, sh.color_type = "STUDIO", "MATERIAL"
        sh.show_shadows = True
    elif engine == "CYCLES" and hasattr(scene, "cycles"):
        scene.cycles.samples = max(8, samples // 2)
        scene.cycles.use_denoising = True
    look = ""
    if color_look:
        vs = scene.view_settings
        for transform in ("AgX", "Filmic", "Standard"):
            try:
                vs.view_transform = transform
                look = transform
                break
            except Exception:
                continue
        for lk in ("AgX - Medium High Contrast", "Medium High Contrast"):
            try:
                vs.look = lk
                break
            except Exception:
                continue
    return {"engine": engine, "width": w, "height": h, "samples": samples, "view_transform": look or scene.view_settings.view_transform}


def tune_rigid_body_world(scene: Any, frames: int, gravity: float = -9.81, substeps: int = 20, iterations: int = 30, time_scale: float = 1.0) -> None:
    """Make the solver stable enough for stacks and fast bodies: more substeps, iterations, split impulse."""
    bpy = _bpy()
    if scene.rigidbody_world is None:
        bpy.ops.rigidbody.world_add()
    rb = scene.rigidbody_world
    scene.gravity = (0.0, 0.0, gravity)
    rb.substeps_per_frame = int(substeps)
    rb.solver_iterations = int(iterations)
    rb.use_split_impulse = True
    rb.time_scale = float(time_scale)
    rb.point_cache.frame_start = 1
    rb.point_cache.frame_end = int(frames)


def _render_one(scene: Any, path: Path, frame: int) -> bool:
    bpy = _bpy()
    scene.frame_set(frame)
    scene.render.filepath = str(path)
    try:
        bpy.ops.render.render(write_still=True)
    except Exception:
        return False
    return path.is_file()


def check_image(path: Path) -> dict[str, Any]:
    """Brightness statistics and problems for one rendered image."""
    try:
        import numpy as np
        from PIL import Image

        arr = np.asarray(Image.open(path).convert("RGB"))
    except Exception as exc:
        return {"path": str(path), "readable": False, "problems": [f"unreadable: {exc}"]}
    stats = luma_stats(arr)
    return {"path": str(path), "readable": True, **{k: round(v, 4) for k, v in stats.items()}, "problems": judge_stats(stats)}


def probe_and_fix(scene: Any, scratch: Path, frames: int, subjects: Sequence[Any] | None = None, max_rounds: int = 2) -> dict[str, Any]:
    """Render three tiny frames, correct exposure, and report what was found and changed.

    Exposure is adjusted in stops (clamped) toward a mid-tone average. Framing is checked
    analytically: the share of subject centres that sit inside the frame.
    """
    r = scene.render
    saved = (r.resolution_x, r.resolution_y, r.filepath)
    saved_motion = getattr(r, "use_motion_blur", False)
    r.resolution_x, r.resolution_y = 320, 180
    if hasattr(r, "use_motion_blur"):
        r.use_motion_blur = False
    scratch.mkdir(parents=True, exist_ok=True)
    frames_to_probe = milestone_frames(frames, 3)
    report: dict[str, Any] = {"rounds": 0, "exposure_stops": 0.0, "problems": []}
    try:
        for rnd in range(max_rounds):
            means = []
            for f in frames_to_probe:
                p = scratch / f"probe_{rnd}_{f:04d}.png"
                if _render_one(scene, p, f):
                    st = check_image(p)
                    if st.get("readable"):
                        means.append(st["mean"])
                        report["problems"] = sorted(set(report["problems"]) | set(st["problems"]))
            report["rounds"] = rnd + 1
            if not means:
                break
            avg = sum(means) / len(means)
            report["probe_mean_luma"] = round(avg, 3)
            if 0.28 <= avg <= 0.64:
                break
            fix = exposure_correction(avg, 0.40)
            if abs(fix) < 0.2:
                break
            scene.view_settings.exposure += fix
            report["exposure_stops"] = round(report["exposure_stops"] + fix, 2)
            report["problems"] = []
    finally:
        r.resolution_x, r.resolution_y, r.filepath = saved
        if hasattr(r, "use_motion_blur"):
            r.use_motion_blur = saved_motion
    if subjects:
        cam = scene.camera
        report["subjects_in_frame"] = round(subjects_in_view(scene, cam, subjects, frames_to_probe + milestone_frames(frames, 8)), 3)
    return report


def check_stills(paths: Iterable[Path]) -> dict[str, Any]:
    """Judge final stills: per-image stats and a single pass/fail with reasons."""
    items = [check_image(Path(p)) for p in paths]
    problems = sorted({f"{Path(i['path']).name}: {pr}" for i in items for pr in i.get("problems", [])})
    return {"checked": len(items), "passed": not problems, "problems": problems, "images": items}


__all__ = [
    "PALETTES", "CAMERA_MODES", "gaussian_smooth", "smooth_points", "robust_center_radius", "fit_distance",
    "milestone_frames", "luma_stats", "judge_stats", "exposure_correction", "build_stage", "set_sky_gradient",
    "style_bodies", "style_scene_defaults", "surface", "ensure_camera", "sample_path", "direct_camera", "subjects_in_view", "pick_engine",
    "configure_render", "tune_rigid_body_world", "probe_and_fix", "check_image", "check_stills",
]
