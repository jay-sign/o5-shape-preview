"""One long-lived ``bpy`` process with a ``.blend`` open and kept warm.

Started by :mod:`explorer.server`, never directly by a user. Speaks
newline-delimited JSON on stdin/stdout::

    {"id": 3, "cmd": "render", "width": 960, ...}   ->
    {"id": 3, "ok": true, "path": "...frame_7.jpg", "ms": 540, ...}

**Why one process rather than one per frame.** Measured on this machine, the
first EEVEE frame costs about 6.7 s and every frame after it about 0.55 s - the
difference is shader compilation, which is cached per process. ``run_bpy``'s
process-per-call model would pay that 6.7 s forever. Everything here that looks
like premature optimisation is protecting that: the file is opened once, the
camera datablock is created once and only its transform changes, and render
settings are written only when they actually differ.

**Why stdout needs splitting.** Blender writes render progress from C straight to
fd 1, which would corrupt the protocol. So fd 1 is duplicated aside as a private
channel and then pointed at stderr - after that, everything anyone prints, Python
or C, lands on stderr, and the parent reads clean JSON from stdout.
"""

from __future__ import annotations

import json
import math
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# stdout split - must happen before bpy is imported, and before anything prints
# ---------------------------------------------------------------------------

sys.stdout.flush()
_PROTOCOL = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
os.dup2(2, 1)  # from here on, print() and Blender's C chatter both go to stderr


def _send(message: dict[str, Any]) -> None:
    _PROTOCOL.write(json.dumps(message, default=str) + "\n")
    _PROTOCOL.flush()


EXP_ROOT = Path(__file__).resolve().parents[1]
if str(EXP_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP_ROOT))

# Ensure bundled standalone site-packages are always in sys.path
for sp_candidate in [
    EXP_ROOT / "python" / "Lib" / "site-packages",
    EXP_ROOT / "python" / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages",
    EXP_ROOT / "python" / "lib" / "site-packages",
]:
    if sp_candidate.exists() and str(sp_candidate) not in sys.path:
        sys.path.insert(0, str(sp_candidate))

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

from explorer import blender as bl  # noqa: E402
from explorer import camera as cam  # noqa: E402
from explorer import protocol as proto  # noqa: E402

CAMERA_NAME = "__explorer_cam"


def _assign(target: Any, attr: str, value: Any) -> bool:
    """Write ``attr`` only if it differs. Returns whether it changed.

    Redundant RNA writes are not free - they tag depsgraph updates, and enough of
    those per frame undoes the warmth this whole module exists to preserve.
    """
    if not hasattr(target, attr):
        return False
    if getattr(target, attr) == value:
        return False
    setattr(target, attr, value)
    return True


def _detect_gpu() -> dict[str, Any]:
    """Best-effort Cycles GPU setup. Reports what it found rather than assuming.

    On the machine this was built for, ``compute_device_type`` enumerates empty
    and the only device is the CPU, so this returns ``available: False`` and
    Cycles runs on CPU - which is why the quality ladder exists at all. On a
    machine with CUDA/HIP/oneAPI/Metal it will light up without a code change.
    """
    found: dict[str, Any] = {"available": False, "backend": None, "devices": []}
    try:
        addon = bpy.context.preferences.addons.get("cycles")
        if addon is None:
            found["error"] = "cycles addon not registered"
            return found
        prefs = addon.preferences
        # The enum only advertises backends this build was compiled with *and*
        # that found a driver, so an empty list is the honest answer.
        options = [
            item.identifier
            for item in prefs.bl_rna.properties["compute_device_type"].enum_items
            if item.identifier != "NONE"
        ]
        for backend in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            if backend not in options:
                continue
            try:
                prefs.compute_device_type = backend
            except TypeError:
                continue
            prefs.get_devices()
            usable = [d for d in prefs.devices if d.type == backend]
            if not usable:
                continue
            for device in usable:
                device.use = True
            found.update(
                available=True, backend=backend,
                devices=[d.name for d in usable],
            )
            return found
        found["options"] = options
    except Exception as exc:  # noqa: BLE001 - never let device probing kill startup
        found["error"] = f"{type(exc).__name__}: {exc}"
    return found


class Worker:
    """Holds the open scene and everything cached against it."""

    def __init__(self) -> None:
        self.blend: Path | None = None
        self.frame_dir: Path | None = None
        self.counter = 0
        self.bounds: dict[str, Any] | None = None
        self.camera: bpy.types.Object | None = None
        self.gpu: dict[str, Any] = {"available": False}
        #: protocol engine key -> the bpy engine id that actually took
        self.resolved: dict[str, str] = {}
        self.renders = 0

    # -- setup ------------------------------------------------------------

    def _ensure_camera(self) -> bpy.types.Object:
        """Create the explorer camera once; afterwards only its transform moves."""
        if self.camera is not None and self.camera.name in bpy.data.objects:
            return self.camera

        data = bpy.data.cameras.new(CAMERA_NAME)
        camera = bpy.data.objects.new(CAMERA_NAME, data)
        bpy.context.scene.collection.objects.link(camera)
        data.type = "PERSP"
        # HORIZONTAL so the requested FOV means the same thing whatever aspect
        # ratio the browser window happens to be. With AUTO it silently switches
        # axis when the window goes portrait.
        data.sensor_fit = "HORIZONTAL"

        span = 100.0
        if self.bounds:
            lo, hi = self.bounds["min"], self.bounds["max"]
            span = max(max(hi[i] - lo[i] for i in range(3)), 1.0)
        # Near plane small enough to stand against a wall, far plane past the
        # scene's diagonal, but not so wide that depth precision collapses.
        data.clip_start = max(span * 1e-4, 0.01)
        data.clip_end = max(span * 8.0, 500.0)

        bpy.context.scene.camera = camera
        self.camera = camera
        return camera

    def _resolve_engine(self, key: str) -> str:
        """Which bpy engine id to use for a protocol engine key.

        The ids moved between Blender versions and the RNA enum only advertises
        the static default, so the chain is tried by assignment: the invalid names
        raise and the first one that sticks wins. Cached, because that exception is
        the expensive part and we only want to pay for it once.
        """
        if key in self.resolved:
            return self.resolved[key]

        problems = []
        for candidate in proto.ENGINES[key]["chain"]:
            try:
                bpy.context.scene.render.engine = candidate
            except (TypeError, ValueError) as exc:
                problems.append(f"{candidate}: {type(exc).__name__} {exc}")
                continue
            self.resolved[key] = candidate
            return candidate
        raise RuntimeError(f"no usable engine for {key!r}: {' | '.join(problems)}")

    # -- commands ---------------------------------------------------------

    def _file_spawn(self) -> tuple[dict[str, float], str] | None:
        """The pose of the camera the scene's author framed, if there is one.

        Worth preferring over :func:`explorer.camera.spawn`, which can only guess
        from the bounding box - and guesses badly on a scene that faces one way.
        The window-wall project is the case in point: it is a thin slab spanning
        Y -0.7..0.45, so a bounds-derived standoff along -Y lands the user six
        metres *behind* the wall, looking at its blank back, while the file's own
        camera sits in front of it framing the shot the agent composed.

        Must be called before :meth:`_ensure_camera`, which takes over
        ``scene.camera``.
        """
        scene = bpy.context.scene
        camera = scene.camera
        if camera is None or camera.type != "CAMERA":
            camera = next(
                (obj for obj in scene.objects
                 if obj.type == "CAMERA" and obj.name != CAMERA_NAME),
                None,
            )
        if camera is None or camera.name == CAMERA_NAME:
            return None

        # A Blender camera looks down its local -Z; everything else in the explorer
        # is expressed as a direction, so convert once here.
        direction = camera.matrix_world.to_quaternion() @ Vector((0.0, 0.0, -1.0))
        location = camera.matrix_world.translation
        fov = math.degrees(getattr(camera.data, "angle", math.radians(60.0)))
        pose = cam.pose_from_look(
            (location.x, location.y, location.z),
            (direction.x, direction.y, direction.z),
            fov_degrees=fov,
        )
        return proto.clamp_pose(pose), camera.name

    def cmd_open(self, msg: dict[str, Any]) -> dict[str, Any]:
        path = Path(msg["path"]).resolve()
        if not path.exists():
            raise FileNotFoundError(f"no .blend at {path}")

        started = time.perf_counter()
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
        self.blend = path
        # Everything cached is about the old file.
        self.camera = None
        self.resolved.clear()
        self.bounds = None

        self.frame_dir = Path(msg.get("frame_dir") or (path.parent / ".explorer" / "frames"))
        self.frame_dir.mkdir(parents=True, exist_ok=True)

        self.gpu = _detect_gpu()
        bounds = bl.world_bounds()
        if bounds is not None:
            lo, hi = bounds
            self.bounds = {"min": [lo.x, lo.y, lo.z], "max": [hi.x, hi.y, hi.z]}

        framed = self._file_spawn()
        if framed is not None:
            spawn, spawn_source = framed
        else:
            spawn, spawn_source = proto.clamp_pose(cam.spawn(self.bounds)), "bounds"

        self._ensure_camera()

        scene = bpy.context.scene
        # A transparent film would come back as a hole in the frame - and JPEG has
        # no alpha, so it would read as black sky rather than as the world.
        _assign(scene.render, "film_transparent", False)

        return {
            "path": str(path),
            "blend_bytes": path.stat().st_size,
            "scene": scene.name,
            "bounds": self.bounds,
            "spawn": spawn,
            "spawn_source": spawn_source,
            "fly_speed": cam.fly_speed(self.bounds),
            "gpu": self.gpu,
            "open_ms": round((time.perf_counter() - started) * 1000),
            "counts": self._counts(),
            "view_transform": scene.view_settings.view_transform,
            "frame_dir": str(self.frame_dir),
        }

    def _counts(self) -> dict[str, int]:
        """What is in the *file*, which is not quite what is in the scene.

        The explorer's own camera is injected into the open scene and never saved,
        so counting it would have the panel claim an object the user cannot find
        when they open the same ``.blend`` in Blender. Off-by-one in a status
        readout is small, but it is the kind of small wrong number that makes
        someone stop trusting the rest of the panel.
        """
        scene = bpy.context.scene
        objects = [obj for obj in scene.objects if obj.name != CAMERA_NAME]
        by_type: dict[str, int] = {}
        for obj in objects:
            by_type[obj.type] = by_type.get(obj.type, 0) + 1
        return {
            "objects": len(objects),
            "materials": len(bpy.data.materials),
            "images": len(bpy.data.images),
            "lights": by_type.get("LIGHT", 0),
            "volumes": by_type.get("VOLUME", 0),
            "meshes": by_type.get("MESH", 0),
            "cameras": by_type.get("CAMERA", 0),
        }

    def cmd_render(self, msg: dict[str, Any]) -> dict[str, Any]:
        if self.blend is None:
            raise RuntimeError("no .blend open; send 'open' first")

        request = proto.normalize_render(msg)
        scene = bpy.context.scene
        camera = self._ensure_camera()
        pose = request["pose"]

        # Camera: transform and FOV only. Never recreate the datablock.
        bl.look_at(
            camera,
            Vector((pose["x"], pose["y"], pose["z"])),
            Vector(cam.target(pose)),
        )
        _assign(camera.data, "angle", pose["fov"])
        if scene.camera is not camera:
            scene.camera = camera

        engine = self._resolve_engine(request["engine"])
        bl.apply_engine(
            engine,
            request["samples"],
            time_limit=request["time_limit"] if request["engine"] == "cycles" else 0.0,
            device="GPU" if self.gpu.get("available") else "CPU",
        )

        render = scene.render
        _assign(render, "resolution_x", request["width"])
        _assign(render, "resolution_y", request["height"])
        _assign(render, "resolution_percentage", request["scale"])

        border = request["border"]
        _assign(render, "use_border", border is not None)
        if border is not None:
            _assign(render, "border_min_x", border["min_x"])
            _assign(render, "border_max_x", border["max_x"])
            _assign(render, "border_min_y", border["min_y"])
            _assign(render, "border_max_y", border["max_y"])
            # Crop, so only the requested box travels back and the client
            # composites it over the frame it already has.
            _assign(render, "use_crop_to_border", True)
        else:
            _assign(render, "use_crop_to_border", False)

        settings = render.image_settings
        _assign(settings, "file_format", request["format"])
        if request["format"] == "JPEG":
            _assign(settings, "quality", request["quality"])

        self.counter += 1
        suffix = "png" if request["format"] == "PNG" else "jpg"
        out = self.frame_dir / f"frame_{self.counter:06d}.{suffix}"
        render.filepath = str(out)

        started = time.perf_counter()
        total_samples = request["samples"]
        time_limit = float(request.get("time_limit") or 0.0)

        def on_init(_scene, _a=None):
            sys.stderr.write(f"PHASE:init:0:{total_samples}:{time_limit}\n")
            sys.stderr.flush()

        def on_pre(_scene, _a=None):
            sys.stderr.write(f"PHASE:sampling:0:{total_samples}:{time_limit}\n")
            sys.stderr.flush()

        def on_stats(_scene, _a=None):
            elapsed_s = time.perf_counter() - started
            sys.stderr.write(f"PHASE:stat:{elapsed_s:.2f}:{total_samples}:{time_limit}\n")
            sys.stderr.flush()

        def on_post(_scene, _a=None):
            elapsed_s = time.perf_counter() - started
            sys.stderr.write(f"PHASE:denoising:{elapsed_s:.2f}:{total_samples}:{time_limit}\n")
            sys.stderr.flush()

        def on_write(_scene, _a=None):
            elapsed_s = time.perf_counter() - started
            sys.stderr.write(f"PHASE:saving:{elapsed_s:.2f}:{total_samples}:{time_limit}\n")
            sys.stderr.flush()

        def on_complete(_scene, _a=None):
            elapsed_s = time.perf_counter() - started
            sys.stderr.write(f"PHASE:done:{elapsed_s:.2f}:{total_samples}:{time_limit}\n")
            sys.stderr.flush()

        handlers = [
            ("render_init", on_init),
            ("render_pre", on_pre),
            ("render_stats", on_stats),
            ("render_post", on_post),
            ("render_write", on_write),
            ("render_complete", on_complete),
        ]
        for name, fn in handlers:
            getattr(bpy.app.handlers, name).clear()
            getattr(bpy.app.handlers, name).append(fn)

        try:
            bpy.ops.render.render(write_still=True)
        finally:
            for name, _fn in handlers:
                getattr(bpy.app.handlers, name).clear()
        elapsed = time.perf_counter() - started

        if not out.exists():
            raise RuntimeError(
                f"{engine} reported success but wrote no file to {out}"
            )
        self.renders += 1

        # The pixels actually produced, which is what the client scales up from.
        full_w = int(request["width"] * request["scale"] / 100)
        full_h = int(request["height"] * request["scale"] / 100)
        if border is not None:
            width = max(1, round(full_w * (border["max_x"] - border["min_x"])))
            height = max(1, round(full_h * (border["max_y"] - border["min_y"])))
        else:
            width, height = max(1, full_w), max(1, full_h)

        return {
            "path": str(out),
            "bytes": out.stat().st_size,
            "ms": round(elapsed * 1000),
            "engine": request["engine"],
            "engine_id": engine,
            "level": request["level"],
            "samples": request["samples"],
            "scale": request["scale"],
            "width": width,
            "height": height,
            "frame_width": full_w,
            "frame_height": full_h,
            "border": border,
            "format": request["format"],
            "token": request["token"],
            "render_index": self.renders,
        }

    def cmd_probe(self, msg: dict[str, Any]) -> dict[str, Any]:
        """Surface height under one or more (x, y) points, for walk mode.

        Casts against the whole evaluated scene rather than a nominated ground
        object, so floors, bridges, steps and Geometry Nodes displacement all
        work without anyone having to identify which object is "the ground".
        """
        if self.blend is None:
            raise RuntimeError("no .blend open; send 'open' first")

        points = msg.get("points")
        if points is None:
            points = [[msg.get("x", 0.0), msg.get("y", 0.0)]]

        scene = bpy.context.scene
        graph = bl.refresh()
        ceiling = (self.bounds["max"][2] + 10.0) if self.bounds else 1000.0
        floor = (self.bounds["min"][2] - 10.0) if self.bounds else -1000.0
        down = Vector((0.0, 0.0, -1.0))

        results = []
        for point in points[:64]:  # a client bug should not turn into 10k raycasts
            try:
                x, y = float(point[0]), float(point[1])
            except (TypeError, ValueError, IndexError):
                results.append({"hit": False, "error": "bad point"})
                continue
            start = msg.get("from_height")
            origin = Vector((x, y, float(start) if start is not None else ceiling))
            hit, location, normal, _index, obj, _matrix = scene.ray_cast(
                graph, origin, down, distance=(origin.z - floor)
            )
            results.append({
                "hit": bool(hit),
                "x": x,
                "y": y,
                "z": location.z if hit else None,
                "normal": [normal.x, normal.y, normal.z] if hit else None,
                "object": obj.name if (hit and obj) else None,
            })
        return {"points": results}

    def cmd_bounds(self, _msg: dict[str, Any]) -> dict[str, Any]:
        bounds = bl.world_bounds()
        if bounds is not None:
            lo, hi = bounds
            self.bounds = {"min": [lo.x, lo.y, lo.z], "max": [hi.x, hi.y, hi.z]}
        return {
            "bounds": self.bounds,
            "spawn": cam.spawn(self.bounds),
            "fly_speed": cam.fly_speed(self.bounds),
        }

    def cmd_info(self, _msg: dict[str, Any]) -> dict[str, Any]:
        return {
            "blend": str(self.blend) if self.blend else None,
            "bounds": self.bounds,
            "gpu": self.gpu,
            "resolved_engines": dict(self.resolved),
            "renders": self.renders,
            "counts": self._counts() if self.blend else {},
            "bpy": bpy.app.version_string,
        }

    def cmd_ping(self, _msg: dict[str, Any]) -> dict[str, Any]:
        return {"pong": True}


def main() -> int:
    worker = Worker()
    handlers = {
        name[4:]: getattr(worker, name)
        for name in dir(worker)
        if name.startswith("cmd_")
    }
    _send({"event": "ready", "bpy": bpy.app.version_string,
           "commands": sorted(handlers)})

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = proto.decode(line)
        except (json.JSONDecodeError, ValueError) as exc:
            _send({"id": None, "ok": False, "error": f"bad request: {exc}"})
            continue

        request_id = message.get("id")
        command = message.get("cmd")
        if command == "quit":
            _send({"id": request_id, "ok": True, "quit": True})
            break

        handler = handlers.get(command)
        if handler is None:
            _send({"id": request_id, "ok": False,
                   "error": f"unknown command {command!r}; have {sorted(handlers)}"})
            continue

        try:
            payload = handler(message)
        except Exception as exc:  # noqa: BLE001 - a bad request must not end the session
            _send({
                "id": request_id,
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
                # Blender's own errors are frequently uninformative on their own,
                # and this is the only place the traceback would be seen.
                "traceback": traceback.format_exc(limit=8),
            })
            continue

        payload["id"] = request_id
        payload["ok"] = True
        _send(payload)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
