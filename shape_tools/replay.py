"""Turn a recorded MuJoCo trajectory into a Blender scene and render it (runs inside a ``bpy`` child process).

Called through ``shape_tools.runner.run_bpy``::

    from shape_tools.replay import render_replay
    emit(render_replay("trajectory.json", "out/", quality="fast"))

Coordinates need no conversion: MuJoCo and Blender are both right-handed Z-up and both store
quaternions as (w, x, y, z). Nothing here imports bpy at module level, so importing is safe anywhere.
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np

QUALITY = {
    # engine, samples, default resolution
    "fast": ("BLENDER_WORKBENCH", 1, (960, 540)),
    "cinematic": ("CYCLES", 24, (1280, 720)),
}


# A bright, quiet "studio" look shared by every film: a cool light floor that melts into the backdrop, a faint grid for scale and
# motion cues, and subjects that stand out as the only saturated things in the frame.
STUDIO_FLOOR = (0.60, 0.61, 0.66, 1.0)      # linear values: about 80% grey on screen, bright but not blown out
STUDIO_GRID = (0.47, 0.49, 0.55, 1.0)
STUDIO_SKY = (0.60, 0.61, 0.66)
WB_LIGHT = "FLAT"      # flat lighting keeps the floor and backdrop exactly the chosen colour; depth comes from shadows, cavity and outlines


def _ffmpeg() -> str | None:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _material(bpy, cache: dict, rgba, roughness: float = 0.55):
    key = tuple(round(float(c), 3) for c in rgba)
    if key not in cache:
        m = bpy.data.materials.new(f"mat_{len(cache)}")
        m.use_nodes = True
        m.diffuse_color = key
        bsdf = m.node_tree.nodes.get("Principled BSDF")
        if bsdf is not None:
            bsdf.inputs["Base Color"].default_value = key
            bsdf.inputs["Roughness"].default_value = roughness
        cache[key] = m
    return cache[key]


def _assign(obj, mat):
    obj.data.materials.clear()
    obj.data.materials.append(mat)


def _add_geom(bpy, g: dict, parent, mats: dict):
    """Create one MuJoCo geom as an Empty (carrying its local pose) with mesh children."""
    holder = bpy.data.objects.new("geom", None)
    bpy.context.collection.objects.link(holder)
    holder.parent = parent
    holder.location = g["pos"]
    holder.rotation_mode = "QUATERNION"
    holder.rotation_quaternion = g["quat"]
    mat = _material(bpy, mats, g["rgba"])
    s = g["size"]

    def mesh(op, **kw):
        op(**kw)
        o = bpy.context.active_object
        _assign(o, mat)
        return o

    kind = g["kind"]
    parts = []
    if kind == "box":
        o = mesh(bpy.ops.mesh.primitive_cube_add, size=2.0); o.scale = (s[0], s[1], s[2]); parts.append(o)
    elif kind == "sphere":
        o = mesh(bpy.ops.mesh.primitive_uv_sphere_add, radius=s[0], segments=24, ring_count=12); parts.append(o)
    elif kind == "ellipsoid":
        o = mesh(bpy.ops.mesh.primitive_uv_sphere_add, radius=1.0, segments=24, ring_count=12); o.scale = (s[0], s[1], s[2]); parts.append(o)
    elif kind in ("capsule", "cylinder"):
        r, half = s[0], s[1]
        parts.append(mesh(bpy.ops.mesh.primitive_cylinder_add, radius=r, depth=2 * half, vertices=20))
        if kind == "capsule":
            for sign in (1, -1):
                o = mesh(bpy.ops.mesh.primitive_uv_sphere_add, radius=r, segments=20, ring_count=10)
                o.location = (0, 0, sign * half); parts.append(o)
    for o in parts:
        loc = tuple(o.location)
        o.parent = holder
        o.location = loc
        try:
            bpy.ops.object.shade_smooth()
        except Exception:
            pass
    return holder


def _build_terrain(bpy, terrain: dict, hfield: np.ndarray, mats: dict):
    nrow, ncol = terrain["nrow"], terrain["ncol"]
    rx, ry, zmax, _zbase = terrain["size"]
    px, py, pz = terrain["pos"]
    xs = np.linspace(-rx, rx, ncol) + px
    ys = np.linspace(-ry, ry, nrow) + py
    verts = [(float(xs[c]), float(ys[r]), float(hfield[r, c] * zmax + pz)) for r in range(nrow) for c in range(ncol)]
    faces = [(r * ncol + c, r * ncol + c + 1, (r + 1) * ncol + c + 1, (r + 1) * ncol + c)
             for r in range(nrow - 1) for c in range(ncol - 1)]
    me = bpy.data.meshes.new("terrain_mesh")
    me.from_pydata(verts, [], faces)
    me.update()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    ob = bpy.data.objects.new("Terrain", me)
    bpy.context.collection.objects.link(ob)
    ob.data.materials.append(_material(bpy, mats, (0.50, 0.46, 0.38, 1), roughness=0.95))
    return ob


def _add_floor_grid(bpy, mats: dict, poses: np.ndarray) -> None:
    """Thin grid lines on the floor, one mesh, spaced to the size of the scene (1 / 2 / 5 x 10^n metres), so distance and speed read."""
    allp = poses[:, :, :2].reshape(-1, 2)
    extent = float(max(np.ptp(allp[:, 0]), np.ptp(allp[:, 1]), 0.5))
    raw = extent / 5.0
    mag = 10 ** math.floor(math.log10(raw))
    spacing = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw)
    half = spacing * 24
    cx, cy = round(float(allp[:, 0].mean()) / spacing) * spacing, round(float(allp[:, 1].mean()) / spacing) * spacing
    w = spacing * 0.007
    verts, faces = [], []
    for k in range(-24, 25):
        o = k * spacing
        for (x0, y0, x1, y1) in ((cx + o - w, cy - half, cx + o + w, cy + half), (cx - half, cy + o - w, cx + half, cy + o + w)):
            i = len(verts)
            verts += [(x0, y0, -0.012), (x1, y0, -0.012), (x1, y1, -0.012), (x0, y1, -0.012)]
            faces.append((i, i + 1, i + 2, i + 3))
    me = bpy.data.meshes.new("grid_mesh")
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new("FloorGrid", me)
    bpy.context.collection.objects.link(ob)
    ob.data.materials.append(_material(bpy, mats, STUDIO_GRID, roughness=1.0))


def _smooth(a: np.ndarray, k: float) -> np.ndarray:
    out = np.empty_like(a); acc = a[0].copy()
    for i, v in enumerate(a):
        acc = (1 - k) * acc + k * v; out[i] = acc
    return out


def _set_engine(bpy, scene, quality: str, samples: int) -> str:
    engine, default_samples, _ = QUALITY[quality]
    # The enum listing can omit engines that still work (seen with the pip wheel), so try to assign directly.
    chosen = None
    for cand in (engine, "BLENDER_WORKBENCH", "BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            scene.render.engine = cand
            chosen = cand
            break
        except TypeError:
            continue
    engine = chosen or scene.render.engine
    if engine == "CYCLES":
        scene.cycles.device = "CPU"
        scene.cycles.samples = samples or default_samples
        try:
            scene.cycles.use_denoising = True
        except Exception:
            pass
    elif engine == "BLENDER_WORKBENCH":
        sh = scene.display.shading
        for attr, val in (("light", WB_LIGHT), ("color_type", "MATERIAL"), ("show_shadows", True), ("show_cavity", True),
                          ("show_object_outline", True)):
            try:
                setattr(sh, attr, val)
            except Exception:
                pass
        for attr, val in (("studiolight_intensity", 1.9), ("shadow_intensity", 0.45), ("cavity_ridge_factor", 0.5), ("cavity_valley_factor", 0.6)):
            try:
                setattr(sh, attr, val)
            except Exception:
                pass
        try:
            scene.display.shadow_focus = 0.4
        except Exception:
            pass
    return engine


def render_replay(manifest_path: str, out_dir: str, quality: str = "fast", width: int = 0, height: int = 0,
                  samples: int = 0, video_name: str = "cinematic.mp4", stills: bool = True, make_glb: bool = True,
                  make_blend: bool = False, max_frames: int = 0, orbit_deg: float = 35.0, cam_distance: float = 3.6,
                  label: str = "") -> dict:
    import bpy

    t0 = time.time()
    if quality not in QUALITY:
        raise ValueError(f"quality must be one of {sorted(QUALITY)}")
    manifest_path, out = Path(manifest_path), Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    man = json.loads(manifest_path.read_text(encoding="utf-8"))
    npz = np.load(manifest_path.parent / man["poses_file"])
    poses = npz["poses"]
    hfield = npz["hfield"] if "hfield" in npz.files else None
    if poses.shape[0] < 2:
        raise ValueError("trajectory has fewer than 2 frames")
    step = 1
    if max_frames and poses.shape[0] > max_frames:
        step = int(math.ceil(poses.shape[0] / max_frames))
        poses = poses[::step]
    fps = max(1, int(round(man["fps"] / step)))
    # keep real-time speed: fewer frames at the same duration means a lower playback fps
    n = poses.shape[0]

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    try:
        bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    except Exception:
        pass
    scene.frame_start, scene.frame_end = 1, n
    scene.render.fps = fps
    mats: dict = {}

    print(f"[replay] building scene: {n} frames, {len(man['bodies'])} bodies", flush=True)
    # --- scene content ---------------------------------------------------------------------
    if man.get("terrain") and hfield is not None:
        _build_terrain(bpy, man["terrain"], hfield, mats)
    bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, -0.02))
    ground = bpy.context.active_object; ground.name = "Ground"
    _assign(ground, _material(bpy, mats, STUDIO_FLOOR, roughness=1.0))
    _add_floor_grid(bpy, mats, poses)

    body_objs = []
    for b in man["bodies"]:
        empty = bpy.data.objects.new(b["name"], None)
        bpy.context.collection.objects.link(empty)
        empty.rotation_mode = "QUATERNION"
        for g in b["geoms"]:
            _add_geom(bpy, g, empty, mats)
        body_objs.append(empty)

    print("[replay] keyframing", flush=True)
    # --- animation -------------------------------------------------------------------------
    for f in range(n):
        frame = f + 1
        for i, ob in enumerate(body_objs):
            ob.location = poses[f, i, :3].tolist()
            ob.rotation_quaternion = poses[f, i, 3:].tolist()
            ob.keyframe_insert("location", frame=frame)
            ob.keyframe_insert("rotation_quaternion", frame=frame)

    print("[replay] camera", flush=True)
    # --- camera: smoothed follow + slow orbit, tracking an animated target ---------------------
    if man.get("camera") == "frame_all":
        allp = poses[:, :, :3].reshape(-1, 3)
        lo, hi = allp.min(0), allp.max(0)
        look = np.tile((lo + hi) / 2 + np.array([0, 0, 0.1]), (n, 1))
        cam_distance = max(cam_distance, float(np.max(hi[:2] - lo[:2])) * 0.55 + 0.8)
    elif man.get("camera") == "action":
        # follow wherever things are moving: the centroid of the bodies that moved around each frame
        mv = np.zeros((n, poses.shape[1]), bool)
        d = np.linalg.norm(np.diff(poses[:, :, :3], axis=0), axis=2) + 0.05 * np.linalg.norm(np.diff(poses[:, :, 3:], axis=0), axis=2)
        mv[1:] = d > 2e-4
        win = max(2, n // 40)
        look = np.zeros((n, 3))
        last = poses[0, :, :3].mean(0)
        for f in range(n):
            sel = mv[max(0, f - win):f + win + 1].any(0)
            if sel.any():
                last = poses[f, sel, :3].mean(0)
            look[f] = last
        look = _smooth(look, 1 - (1 - 0.18) ** step) + np.array([0, 0, 0.03])
    else:
        subject = poses[:, 0, :3]
        look = _smooth(subject, 1 - (1 - 0.12) ** step) + np.array([0, 0, 0.1])
    target = bpy.data.objects.new("CamTarget", None)
    bpy.context.collection.objects.link(target)
    bpy.ops.object.camera_add()
    cam = bpy.context.active_object
    cam.data.lens = 40
    scene.camera = cam
    con = cam.constraints.new("TRACK_TO")
    con.target, con.track_axis, con.up_axis = target, "TRACK_NEGATIVE_Z", "UP_Y"
    for f in range(n):
        az = math.radians(150 + orbit_deg * f / max(n - 1, 1))
        off = np.array([math.cos(az) * cam_distance, math.sin(az) * cam_distance, cam_distance * 0.36])
        target.location = look[f].tolist()
        cam.location = (look[f] + off).tolist()
        target.keyframe_insert("location", frame=f + 1)
        cam.keyframe_insert("location", frame=f + 1)

    # --- light & sky -------------------------------------------------------------------------
    bpy.ops.object.light_add(type="SUN", rotation=(math.radians(50), math.radians(10), math.radians(35)))
    sun = bpy.context.active_object
    sun.data.energy = 3.2 if quality == "fast" else 2.6
    try:
        sun.data.angle = math.radians(2.0)
    except Exception:
        pass
    world = bpy.data.worlds.new("Sky")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg is not None:
        bg.inputs["Color"].default_value = (*STUDIO_SKY, 1)
        bg.inputs["Strength"].default_value = 1.0 if quality == "fast" else 0.8
    world.color = STUDIO_SKY
    scene.world = world
    try:
        scene.display.shading.background_type = "WORLD"
    except Exception:
        pass

    print("[replay] render settings", flush=True)
    # --- render settings ---------------------------------------------------------------------
    engine = _set_engine(bpy, scene, quality, samples)
    w0, h0 = QUALITY[quality][2]
    scene.render.resolution_x, scene.render.resolution_y = width or w0, height or h0
    scene.render.resolution_percentage = 100
    try:
        scene.view_settings.view_transform = "Standard"   # AgX (the default) washes colours out
    except Exception:
        pass
    scene.render.image_settings.file_format = "PNG"

    artifacts: list[str] = []
    warnings: list[str] = []

    print(f"[replay] rendering with {engine} at {scene.render.resolution_x}x{scene.render.resolution_y}", flush=True)
    if stills:
        for pct, name in ((0.08, "still_start.png"), (0.5, "still_mid.png"), (0.95, "still_end.png")):
            try:
                scene.frame_set(max(1, int(n * pct)))
                scene.render.filepath = str(out / name)
                bpy.ops.render.render(write_still=True)
                if (out / name).is_file():
                    artifacts.append(name)
            except Exception as exc:
                warnings.append(f"still {name} failed: {exc}")

    video = None
    ff = _ffmpeg()
    if ff is None:
        warnings.append("ffmpeg not found; video not encoded")
    else:
        import os, tempfile
        base = Path(os.environ["O5_TEMP_DIR"]) if os.environ.get("O5_TEMP_DIR") else None   # set by run_bpy: the app-data temp
        if base is None:
            raise RuntimeError("O5_TEMP_DIR is not set; refusing to write frames into the visible tree")
        base.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix="replay_frames_", dir=base))
        scene.render.filepath = str(tmp / "f_")
        bpy.ops.render.render(animation=True)
        cmd = [ff, "-y", "-nostdin", "-hide_banner", "-loglevel", "warning", "-framerate", str(fps), "-start_number", "1",
               "-i", str(tmp / "f_%04d.png"), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
               "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2,tpad=start_mode=clone:start_duration=0.6:stop_mode=clone:stop_duration=1.8", "-movflags", "+faststart", str(out / video_name)]
        proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        if proc.returncode == 0 and (out / video_name).is_file():
            video = video_name
            artifacts.append(video_name)
        else:
            warnings.append(f"ffmpeg failed: {proc.stderr[-300:]}")
        shutil.rmtree(tmp, ignore_errors=True)

    if make_glb:
        try:
            bpy.ops.export_scene.gltf(filepath=str(out / "animated_scene.glb"), export_format="GLB", export_animations=True)
            if (out / "animated_scene.glb").is_file():
                artifacts.append("animated_scene.glb")
        except Exception as exc:
            warnings.append(f"glb export failed: {exc}")
    if make_blend:
        try:
            bpy.ops.wm.save_as_mainfile(filepath=str(out / "cinematic_scene.blend"))
            artifacts.append("cinematic_scene.blend")
        except Exception as exc:
            warnings.append(f"blend save failed: {exc}")

    return {"video": video, "artifacts": artifacts, "engine": engine, "frames": n, "fps": fps,
            "resolution": [scene.render.resolution_x, scene.render.resolution_y], "seconds": round(time.time() - t0, 1),
            "warnings": warnings}
