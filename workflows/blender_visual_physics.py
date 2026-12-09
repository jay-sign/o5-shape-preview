"""Visual 3D Physics, Kinematic Enclosures, and Blender Simulation Workflow (bpy Engine)."""

from __future__ import annotations

import csv
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable

from ai import AgentCancelled
from tools.tool_scope import tool_scope
from tools.scratch import make_scratch
from tools.artifacts import table_tools
from shape_tools import stage
from .base import BaseWorkflow, WorkflowContext


class BlenderVisualPhysicsWorkflow(BaseWorkflow):
    """Executes visual 3D physics, cinematic rigid body simulations, and animations directly in Blender (bpy).

    Supports:
      1. Generalized Room / Enclosure Kinematics ('room_spin', 'room_shake'):
         Takes any interior space, automatically detects the perimeter hull vs. interior props,
         creates bounding collision boundaries, animates the room kinematics (rotation, centrifuge, or earthquake shake),
         and simulates dynamic multi-body collisions under gravity.
      2. Procedural Dynamic Physics ('tower_collapse', 'destruction', 'rigid_body_drop'):
         Creates procedural physical scenes (tumbling objects, wrecking ball destruction, stacking).
      3. Custom Bespoke Experiment Scripts:
         If a scene has a dedicated custom simulation script (e.g. 'simulation.py'), executes it directly.
    """

    routing = 'Cinematic Blender motion (room spinning/shaking, vehicle driving, collapse, drops)'   # one line telling the main agent when to pick this workflow

    @property
    def id(self) -> str:
        return "blender_visual_physics"

    @property
    def tool_name(self) -> str:
        return "run_visual_physics"

    @property
    def title(self) -> str:
        return "Visual 3D Physics & Blender Animation"

    @property
    def description(self) -> str:
        return (
            "Execute cinematic 3D motion, vehicle driving with wheel spin and camera tracking ('vehicle_drive', 'camera_follow'), "
            "room rotation/centrifuging ('room_spin'), earthquake shaking ('room_shake'), or rigid-body physics directly in Blender (bpy). "
            "Works on any .blend world scene or procedural setup. Lights and colours bare scenes, directs a camera that keeps the action framed, "
            "checks exposure and framing before rendering, and exports MP4 video, review stills, animated .glb, baked .blend, and motion telemetry."
        )

    @property
    def kind(self) -> str:
        return "visual_sim"

    ACTIONS = ("vehicle_drive", "car_run", "drive", "camera_follow", "path_follow", "room_spin", "centrifuge",
               "enclosure_rotation", "room_shake", "seismic_shake", "tower_collapse", "destruction", "rigid_body_drop",
               "classroom_spin", "custom_script")
    PRESETS = ("auto", "camper_highway", "classroom", "orbital_deck", "none")

    @classmethod
    def _check_inputs(cls, action, frames, fps, speed, revolutions, object_count, gravity, time_scale, preset="auto") -> str:
        """Why this request cannot be rendered, or '' when it can. An unknown action must not quietly become a cube drop."""
        problems = []
        if action not in cls.ACTIONS:
            problems.append(f"unknown action '{action}' (use one of: vehicle_drive, room_spin, room_shake, tower_collapse, rigid_body_drop, classroom_spin)")
        if preset not in cls.PRESETS:
            problems.append(f"unknown preset '{preset}' (use one of: {', '.join(cls.PRESETS)})")
        if not 0 <= int(frames) <= 2400:
            problems.append("frames must be 0-2400")
        if not 1 <= int(fps) <= 60:
            problems.append("fps must be 1-60")
        if not 0 <= float(speed) <= 100:
            problems.append("speed must be 0-100 m/s")
        if not 0 < float(revolutions) <= 20:
            problems.append("revolutions must be in (0, 20]")
        if not 1 <= int(object_count) <= 200:
            problems.append("object_count must be 1-200")
        if not -100 <= float(gravity) <= 100:
            problems.append("gravity must be between -100 and 100 m/s^2")
        if not 0 <= float(time_scale) <= 4:
            problems.append("time_scale must be 0 (default) to 4")
        return ("Not rendered: " + "; ".join(problems) + ".") if problems else ""

    def run(
        self,
        ctx: WorkflowContext,
        action: str = "vehicle_drive",
        source_blend: str | None = None,
        subject: str = "auto",
        speed: float = 10.0,
        camera_mode: str = "chase",
        pivot: list[float] | tuple[float, float, float] | str = "auto",
        axis: str = "Y",
        revolutions: float = 3.0,
        frames: int = 0,
        fps: int = 24,
        gravity: float = -9.81,
        render_mode: str = "preview_video",
        object_count: int = 12,
        shape: str = "cube",
        lighting: str = "auto",
        floor: str = "auto",
        palette: str = "auto",
        quality: str = "preview",
        time_scale: float = 0.0,
        preset: str = "auto",
        **kwargs,
    ) -> dict[str, Any]:
        """Execute the visual Blender physics simulation and artifact generation."""
        refusal = self._check_inputs(action, frames, fps, speed, revolutions, object_count, gravity, time_scale, preset=preset)
        if refusal:
            return {"success": False, "workflow_id": self.id, "summary": refusal, "artifacts": []}
        import bpy
        if frames <= 0 and action not in ("vehicle_drive", "car_run", "drive", "camera_follow", "path_follow"):
            frames = 120
        from mathutils import Matrix, Vector

        project = ctx.project
        reporter = ctx.reporter
        self.reporter = reporter

        if ctx.experiment is None:
            ctx.experiment = project.experiment()
        experiment = ctx.experiment

        if reporter and hasattr(reporter, "bind_experiment"):
            reporter.bind_experiment(experiment)
        tool_scope.set_context(project=project, experiment=experiment)
        experiment.artifacts_dir.mkdir(parents=True, exist_ok=True)

        opts: dict[str, Any] = {"quality": quality, "time_scale": time_scale, "preset": preset}
        if lighting != "auto":
            opts["lighting"] = lighting
        if floor != "auto":
            opts["floor"] = floor
        if palette != "auto":
            opts["palette"] = palette
        if camera_mode in ("orbit", "hero", "wide", "top", "static"):
            opts["camera_mode"] = camera_mode   # 'chase' is the vehicle default; procedural scenes pick their own shot

        if reporter and hasattr(reporter, "phase_started"):
            reporter.phase_started(
                "Blender Physics",
                f"Setting up visual {action} physics ({frames} frames @ {fps} fps)...",
            )

        # -------------------------------------------------------------
        # 1. Resolve Target Blender Scene
        # -------------------------------------------------------------
        blend_source = None
        if source_blend and not (Path(source_blend).is_file() and Path(source_blend).resolve().is_relative_to(Path(project.dir).resolve())):
            # the user pointed at a scene: rendering a different one instead would be the wrong film
            return {"success": False, "workflow_id": self.id, "artifacts": [],
                    "summary": f"Not rendered: source_blend '{source_blend}' was not found inside the project. Put the .blend in the project's references/ folder "
                               "(or import it as the world with import_world) and pass its path, or leave source_blend empty to use the project's scene."}
        if source_blend:
            blend_source = Path(source_blend).resolve()
        elif (experiment.dir / "scene.blend").is_file():
            blend_source = experiment.dir / "scene.blend"
        else:
            from kernel.world_forms import can_provide
            if can_provide(project.dir, "blender"):
                blend_source = experiment.world_file("blender")      # the pinned scene (read-only), same as every other workflow

        # Check for dedicated custom simulation script in experiment or project
        custom_sim_script = None
        for candidate in (
            experiment.dir / "simulation.py",
            project.dir / "simulation.py",
            Path(source_blend).parent / "simulation.py" if source_blend else None,
        ):
            if candidate and candidate.is_file():
                custom_sim_script = candidate
                break

        # If user explicitly requested custom script execution or "classroom_spin":
        if action == "custom_script":
            if not custom_sim_script:
                return {
                    "success": False,
                    "workflow_id": self.id,
                    "experiment_id": experiment.id,
                    "artifacts": [],
                    "summary": "Not rendered: action 'custom_script' requires a 'simulation.py' script in the experiment or project directory.",
                }
            return self._run_custom_script(
                ctx, custom_sim_script, blend_source, render_mode=render_mode, frames=frames, fps=fps
            )
        if action == "classroom_spin":
            if custom_sim_script:
                return self._run_custom_script(
                    ctx, custom_sim_script, blend_source, render_mode=render_mode, frames=frames, fps=fps
                )
            if opts.get("preset", "auto") == "none" and (blend_source is None or not blend_source.is_file()):
                return {
                    "success": False,
                    "workflow_id": self.id,
                    "experiment_id": experiment.id,
                    "artifacts": [],
                    "summary": "Not rendered: classroom_spin requires a classroom .blend world or custom simulation.py script when preset='none'.",
                }
            if opts.get("preset", "auto") == "auto" and blend_source is None:
                opts["preset"] = "classroom"
            return self._run_enclosure_kinematics(
                ctx=ctx,
                blend_source=blend_source,
                action="room_spin",
                pivot=pivot,
                axis=axis,
                revolutions=revolutions,
                frames=frames,
                fps=fps,
                gravity=gravity,
                render_mode=render_mode,
                opts=opts,
            )

        # -------------------------------------------------------------
        # 2. Dispatch Action
        # -------------------------------------------------------------
        if action in ("vehicle_drive", "car_run", "drive", "camera_follow", "path_follow"):
            return self._run_vehicle_kinematics(
                ctx=ctx,
                blend_source=blend_source,
                action=action,
                subject=subject,
                speed=float(speed),
                camera_mode=camera_mode,
                frames=frames,
                fps=fps,
                render_mode=render_mode,
                opts=opts,
            )
        elif action in ("room_spin", "centrifuge", "enclosure_rotation", "room_shake", "seismic_shake"):
            return self._run_enclosure_kinematics(
                ctx=ctx,
                blend_source=blend_source,
                action=action,
                pivot=pivot,
                axis=axis,
                revolutions=revolutions,
                frames=frames,
                fps=fps,
                gravity=gravity,
                render_mode=render_mode,
                opts=opts,
            )
        elif action in ("tower_collapse", "destruction"):
            return self._run_procedural_tower_collapse(
                ctx=ctx,
                blend_source=blend_source,
                object_count=object_count,
                frames=frames,
                fps=fps,
                gravity=gravity,
                render_mode=render_mode,
                opts=opts,
            )
        else:
            return self._run_procedural_drop(
                ctx=ctx,
                blend_source=blend_source,
                object_count=object_count,
                shape=shape,
                frames=frames,
                fps=fps,
                gravity=gravity,
                render_mode=render_mode,
                opts=opts,
            )

    # ─────────────────────────────────────────────────────────────────────────
    # Vehicle Drive & Camera Follow Kinematics Solver
    # ─────────────────────────────────────────────────────────────────────────

    def _run_vehicle_kinematics(
        self,
        ctx: WorkflowContext,
        blend_source: Path | None,
        action: str,
        subject: str,
        speed: float,
        camera_mode: str,
        frames: int,
        fps: int,
        render_mode: str,
        opts: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Animate vehicle motion along a road/path with rolling wheels and smooth camera chase tracking."""
        import bpy
        from mathutils import Matrix, Vector, Euler
        import math

        project = ctx.project
        experiment = ctx.experiment
        reporter = ctx.reporter

        if blend_source and blend_source.is_file():
            bpy.ops.wm.open_mainfile(filepath=str(blend_source))
        else:
            from kits.blender_physics.presets import build_preset
            chosen = (opts or {}).get("preset", "auto")
            build_preset("camper_highway" if chosen == "auto" else chosen)

        scene = bpy.context.scene
        scene.frame_start = 1
        scene.frame_end = max(1, frames)
        scene.render.fps = fps

        if reporter and hasattr(reporter, "thought"):
            reporter.thought(f"Configuring vehicle drive motion ({action}) across {frames} frames...")

        # 1. Locate Vehicle / Subject Object (whole-word name match; never guess a random large object)
        from kernel.vehicle_pick import pick_vehicle
        wheel_patterns = re.compile(r"(wheel|tire|tyre|hubcap)", re.I)
        meshes = [o for o in scene.objects if o.type == "MESH" and not wheel_patterns.search(o.name)]
        cands = [{"name": o.name, "volume": float(o.dimensions.x * o.dimensions.y * o.dimensions.z), "obj": o} for o in meshes]
        picked, how = pick_vehicle(cands, subject)
        if picked is None:
            names = ", ".join(sorted(c["name"] for c in cands)[:25]) or "none"
            return {"success": False, "workflow_id": self.id, "experiment_id": experiment.id, "action": action,
                    "error": f"Could not find a vehicle to drive: {how}. Mesh objects in the scene: {names}. "
                             "Call again with subject set to the exact object name, or generate a world that contains a vehicle.",
                    "summary": f"No vehicle found ({how})."}
        vehicle = picked["obj"]
        if reporter and hasattr(reporter, "thought"):
            reporter.thought(f"Driving '{vehicle.name}' ({how}).")

        # 2. Locate Wheels
        wheels = []
        for obj in scene.objects:
            if obj.type == "MESH" and wheel_patterns.search(obj.name):
                wheels.append(obj)

        # 3. Determine Road / Drive Direction Vector
        drive_dir = Vector((0.0, 1.0, 0.0))
        road_obj = next((o for o in scene.objects if re.search(r"(road|highway|street|asphalt)", o.name, re.I)), None)
        if road_obj:
            dim = road_obj.dimensions
            if dim.x > dim.y * 1.5:
                drive_dir = Vector((1.0, 0.0, 0.0))
            else:
                drive_dir = Vector((0.0, 1.0, 0.0))

        # Plan the whole drive so the clip shows it from the first frame to a clean stop (frames <= 0 means "fit the drive")
        hold_in, hold_out = int(1.0 * fps), int(1.5 * fps)
        if frames <= 0:
            road_len = 0.0
            if road_obj:
                road_len = float(road_obj.dimensions.x if drive_dir.x else road_obj.dimensions.y)
            drive_s = min(40.0, max(7.0, (0.8 * road_len / max(speed, 0.5)) if road_len > 5 else 8.0))
            frames = int(hold_in + drive_s * fps + hold_out)
        scene.frame_end = frames
        _run_start, _run_end = hold_in, frames - hold_out
        self._ensure_lit(scene)

        # Clear existing animation on vehicle
        vehicle.animation_data_clear()
        start_pos = vehicle.location.copy()

        # Telemetry record
        telemetry_rows = [["frame", "time_s", "pos_x", "pos_y", "pos_z", "velocity_mps", "wheel_rot_deg"]]
        wheel_radius = max((0.5 * sorted(w.dimensions)[1] for w in wheels), default=0.36) if wheels else 0.36
        wheel_radius = wheel_radius if 0.1 < wheel_radius < 1.5 else 0.36

        # Keyframe vehicle forward travel
        accel_frames = max(1, int((_run_end - _run_start) * 0.15))
        decel_frames = max(1, int((_run_end - _run_start) * 0.15))
        dist_traveled = 0.0

        for f in range(1, frames + 1):
            dt = 1.0 / fps
            if f <= _run_start or f > _run_end:
                v = 0.0
            elif f <= _run_start + accel_frames:
                v = speed * ((f - _run_start) / accel_frames)
            elif f > _run_end - decel_frames:
                v = speed * max(0.0, (_run_end - f) / decel_frames)
            else:
                v = speed
            dist_traveled += v * dt
            new_pos = start_pos + (drive_dir * dist_traveled)

            vehicle.location = new_pos
            vehicle.keyframe_insert(data_path="location", frame=f)

            # Wheel roll rotation
            rot_rad = dist_traveled / wheel_radius
            rot_deg = math.degrees(rot_rad) % 360.0
            for w in wheels:
                w.rotation_euler.x = -rot_rad
                w.keyframe_insert(data_path="rotation_euler", frame=f)

            t_sec = round((f - 1) / fps, 3)
            telemetry_rows.append([f, t_sec, round(new_pos.x, 3), round(new_pos.y, 3), round(new_pos.z, 3), round(v, 2), round(rot_deg, 1)])

        # 4. Telemetry first (the drive itself), then the shared finish: camera, probe, render, judge
        artifacts_created = []
        telemetry_path = experiment.artifacts_dir / "telemetry.csv"
        with open(telemetry_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerows(telemetry_rows)
        artifacts_created.append("telemetry.csv")

        dims = vehicle.dimensions
        size = max(dims.x, dims.y, dims.z, 1.0)
        veh_path = []
        for f in range(1, frames + 1):
            scene.frame_set(f)
            t = vehicle.matrix_world.translation
            veh_path.append({"frame": f, "center": (t.x, t.y, t.z + 0.4 * dims.z), "radius": 0.5 * size,
                             "points": [(t.x, t.y, t.z)], "heading": (drive_dir.x, drive_dir.y)})
        cm = camera_mode if camera_mode in stage.CAMERA_MODES else "chase"
        if cm in ("static", "wide"):
            cm = "side"
        fin = self._finalize(
            ctx, scene, frames, fps, render_mode, subjects=[vehicle], still_names=["still_start.png", "still_pull_away.png", "still_cruise.png", "still_slowing.png", "still_stopped.png"],
            camera_mode=cm, quality=(opts or {}).get("quality", "preview"), path_override=veh_path, video_name=f"{action}.mp4" if action == "vehicle_drive" else "simulation_preview.mp4",
            camera_args={"lens": 32.0, "margin": 1.1, "min_radius": 1.8, "elevation": 20.0, "azimuth": -55.0},
        )
        artifacts_created.extend(fin["artifacts"])

        report_path = experiment.artifacts_dir / "report.md"
        report_content = (
            f"# Vehicle Drive & Camera Follow Simulation\n\n"
            f"- **Subject**: `{vehicle.name}`\n"
            f"- **Distance Traveled**: `{round(dist_traveled, 2)} meters`\n"
            f"- **Cruising Velocity**: `{speed} m/s` ({round(speed * 3.6, 1)} km/h)\n"
            f"- **Duration**: `{round(frames / fps, 2)}s` ({frames} frames @ {fps} fps)\n"
            f"- **Camera Rig**: Chase Camera with dynamic look-at tracking\n"
            f"- **Wheels Synchronized**: {len(wheels)} wheel bodies rolled kinematically (omega = v/R, R = {wheel_radius:.2f} m)\n"
            f"- **Camera**: `{fin['camera'].get('mode')}`, render `{fin['render']['engine']}` {fin['render']['width']}x{fin['render']['height']}\n"
            f"- **Checks**: {fin['note']}\n\n"
            f"### Deliverables\n"
            + "\n".join(f"- `{a}`" for a in artifacts_created)
        )
        report_path.write_text(report_content, encoding="utf-8")
        artifacts_created.append("report.md")

        return {
            "success": True,
            "workflow_id": self.id,
            "experiment_id": experiment.id,
            "action": action,
            "vehicle": vehicle.name,
            "distance_m": round(dist_traveled, 2),
            "cruising_speed_mps": speed,
            "frames": frames,
            "artifacts": artifacts_created,
            "quality": fin["quality"],
            "camera": fin["camera"],
            "render": fin["render"],
            "summary": (
                f"Vehicle drive completed: '{vehicle.name}' travelled {round(dist_traveled, 2)}m at {speed} m/s with rolling wheels, "
                f"{fin['camera'].get('mode')} camera, {frames} frames ({round(frames/fps, 1)}s). " + fin["note"]
            ),
        }

    # ─────────────────────────────────────────────────────────────────────────
    # General Enclosure Kinematics Solver (Room Spin / Shake)
    # ─────────────────────────────────────────────────────────────────────────

    def _run_enclosure_kinematics(
        self,
        ctx: WorkflowContext,
        blend_source: Path | None,
        action: str,
        pivot: list[float] | tuple[float, float, float] | str,
        axis: str,
        revolutions: float,
        frames: int,
        fps: int,
        gravity: float,
        render_mode: str,
        opts: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Generalized enclosure kinematics & rigid body chaos solver."""
        import bpy
        from mathutils import Matrix, Vector

        project = ctx.project
        experiment = ctx.experiment
        reporter = ctx.reporter

        opts = opts or {}
        if blend_source and blend_source.is_file():
            bpy.ops.wm.open_mainfile(filepath=str(blend_source))
            own_camera = bpy.context.scene.camera is not None
            self._ensure_lit(bpy.context.scene)
        else:
            chosen = opts.get("preset", "auto")
            if chosen in ("camper_highway", "classroom", "orbital_deck"):
                from kits.blender_physics.presets import build_preset
                build_preset(chosen)
            else:
                # Build a default modern enclosed room procedurally if no source scene provided
                self._build_procedural_room_scene()
            own_camera = False

        scene = bpy.context.scene
        scene.frame_start = 1
        scene.frame_end = frames
        scene.render.fps = fps

        # Configure Rigid Body World: more substeps and iterations so stacked props do not jitter or tunnel
        stage.tune_rigid_body_world(scene, frames, gravity=gravity, time_scale=opts.get("time_scale") or 1.0)
        rb_world = scene.rigidbody_world

        if reporter and hasattr(reporter, "thought"):
            reporter.thought(f"Analyzing scene structure and classifying objects for '{action}'...")

        # 1. Classify objects: Enclosure (Hull) vs. Dynamic Props vs. Environment
        enclosure_objs: list[Any] = []
        prop_objs: list[Any] = []
        env_objs: list[Any] = []

        for obj in scene.objects:
            if obj.type != "MESH":
                continue
            col_names = [c.name.upper() for c in obj.users_collection]
            name_lower = obj.name.lower()

            # Environmental / Backdrop check
            if any("COURTYARD" in c or "SKY" in c or "BACKDROP" in c for c in col_names):
                env_objs.append(obj)
                continue

            # Architecture / Hull check
            is_arch_collection = any(
                k in c for c in col_names for k in ("ARCHITECTURE", "WALL", "ROOM", "STRUCTURE", "BUILDING")
            )
            is_arch_name = any(
                k in name_lower
                for k in ("floor", "ceiling", "wall", "window", "door", "baseboard", "roof", "pillar", "column")
            )

            if is_arch_collection or is_arch_name:
                enclosure_objs.append(obj)
            else:
                prop_objs.append(obj)

        # 2. Determine Pivot & Boundary Limits
        floor_obj = next((o for o in enclosure_objs if "floor" in o.name.lower()), None)
        ceiling_obj = next((o for o in enclosure_objs if "ceiling" in o.name.lower()), None)

        if floor_obj and ceiling_obj:
            floor_center, floor_size = self._bounds_for([floor_obj])
            ceiling_center, ceiling_size = self._bounds_for([ceiling_obj])
            x_min = floor_center.x - floor_size.x / 2
            x_max = floor_center.x + floor_size.x / 2
            y_min = floor_center.y - floor_size.y / 2
            y_max = floor_center.y + floor_size.y / 2
            z_floor = floor_center.z + floor_size.z / 2
            z_ceil = ceiling_center.z - ceiling_size.z / 2
            interior_height = max(1.0, z_ceil - z_floor)
            calc_center = Vector((floor_center.x, floor_center.y, (z_floor + z_ceil) * 0.5))
        elif enclosure_objs:
            enc_center, enc_size = self._bounds_for(enclosure_objs)
            x_min = enc_center.x - enc_size.x / 2
            x_max = enc_center.x + enc_size.x / 2
            y_min = enc_center.y - enc_size.y / 2
            y_max = enc_center.y + enc_size.y / 2
            z_floor = enc_center.z - enc_size.z / 2
            z_ceil = enc_center.z + enc_size.z / 2
            interior_height = enc_size.z
            calc_center = enc_center
        else:
            calc_center = Vector((0.0, 0.0, 1.5))
            x_min, x_max, y_min, y_max = -4.0, 4.0, -4.0, 4.0
            z_floor, z_ceil, interior_height = 0.0, 3.0, 3.0

        if pivot == "auto" or pivot is None:
            pivot_pos = calc_center
        elif isinstance(pivot, (list, tuple)) and len(pivot) == 3:
            pivot_pos = Vector(pivot)
        else:
            pivot_pos = calc_center

        # 3. Create Kinematic Root Empty
        root_name = "ROOM_KINEMATIC_ROOT"
        root = bpy.data.objects.get(root_name)
        if not root:
            root = bpy.data.objects.new(root_name, None)
            root.empty_display_type = "CIRCLE"
            root.empty_display_size = 0.8
            scene.collection.objects.link(root)
        root.location = pivot_pos
        root.rotation_mode = "XYZ"

        # 4. Create Perimeter Box Colliders (Kinematic containment cage)
        thickness = 0.12
        span_x = x_max - x_min
        span_y = y_max - y_min
        center_z = (z_floor + z_ceil) * 0.5

        box_specs = [
            ("Floor", (span_x, span_y, thickness), (calc_center.x, calc_center.y, z_floor - thickness / 2)),
            ("Ceiling", (span_x, span_y, thickness), (calc_center.x, calc_center.y, z_ceil + thickness / 2)),
            ("West_Wall", (thickness, span_y, interior_height), (x_min - thickness / 2, calc_center.y, center_z)),
            ("East_Wall", (thickness, span_y, interior_height), (x_max + thickness / 2, calc_center.y, center_z)),
            ("Back_Wall", (span_x, thickness, interior_height), (calc_center.x, y_min - thickness / 2, center_z)),
            ("Front_Wall", (span_x, thickness, interior_height), (calc_center.x, y_max + thickness / 2, center_z)),
        ]

        cage_colliders = []
        for label, size, loc in box_specs:
            box_obj = self._create_box_collider(scene, f"CAGE_COLLIDER_{label}", loc, size, parent=root)
            cage_colliders.append(box_obj)

        # 5. Parent Visual Enclosure to Root in Batch
        bpy.context.view_layer.update()
        inv_root = root.matrix_world.inverted_safe()
        for obj in enclosure_objs:
            if obj.parent is None:
                w = obj.matrix_world.copy()
                obj.parent = root
                obj.matrix_parent_inverse = inv_root
                obj.matrix_world = w
        bpy.context.view_layer.update()

        # 6. Configure Active Dynamic Props in Batch
        eligible_props = [
            obj for obj in prop_objs
            if not obj.name.startswith("CAGE_COLLIDER_") and not obj.hide_render and obj.type == "MESH"
        ]
        props_needing_body = [obj for obj in eligible_props if obj.rigid_body is None]
        if props_needing_body:
            bpy.ops.object.select_all(action="DESELECT")
            for obj in props_needing_body:
                obj.select_set(True)
            bpy.context.view_layer.objects.active = props_needing_body[0]
            bpy.ops.rigidbody.objects_add(type="ACTIVE")
            bpy.ops.object.select_all(action="DESELECT")

        activated_props = []
        for obj in eligible_props:
            body = obj.rigid_body
            if body:
                body.type = "ACTIVE"
                dim = obj.dimensions
                vol = max(0.0001, float(dim.x * dim.y * dim.z))
                body.mass = max(0.05, min(vol * 350.0, 45.0))
                body.friction = 0.65
                body.restitution = 0.05
                body.linear_damping = 0.08
                body.angular_damping = 0.12
                body.collision_shape = "BOX" if vol > 0.05 else "CONVEX_HULL"
                body.use_margin = True
                body.collision_margin = 0.002
                activated_props.append(obj)

        if reporter and hasattr(reporter, "thought"):
            reporter.thought(
                f"Configured enclosure kinematics: {len(cage_colliders)} boundary colliders, "
                f"{len(enclosure_objs)} hull meshes, and {len(activated_props)} dynamic rigid bodies. "
                f"Setting keyframes for {action}..."
            )

        # 7. Animate Root Kinematics
        root.animation_data_clear()
        axis_idx = 1 if axis.upper() == "Y" else (0 if axis.upper() == "X" else 2)

        if action in ("room_shake", "seismic_shake"):
            # An earthquake, not a vibrator: a few seconds of calm, a build to the peak, then a long decay
            total_s = max(frames / fps, 0.1)
            for f in range(1, frames + 1):
                t = (f - 1) / fps
                u = t / total_s
                env = 0.0 if u < 0.08 else (min(1.0, (u - 0.08) / 0.17) if u < 0.25 else math.exp(-3.2 * (u - 0.25)))
                # two frequencies so the motion is irregular, like real ground motion
                disp = 0.20 * env * (math.sin(2.0 * math.pi * 2.3 * t) + 0.45 * math.sin(2.0 * math.pi * 3.7 * t + 1.1))
                root.location.x = pivot_pos.x + disp
                root.location.y = pivot_pos.y + 0.35 * disp * math.sin(2.0 * math.pi * 0.7 * t)
                root.rotation_euler[axis_idx] = 0.07 * env * math.sin(2.0 * math.pi * 1.5 * t + 0.6)
                root.keyframe_insert(data_path="location", frame=f)
                root.keyframe_insert(data_path="rotation_euler", frame=f)
        else:
            # Full room rotation / centrifuge spin
            accel_start = max(1, int(frames * 0.06))
            accel_end = max(accel_start + 1, int(frames * 0.18))
            decel_start = max(accel_end + 1, int(frames * 0.84))
            spin_stop = max(decel_start + 1, int(frames * 0.96))

            total_rad = revolutions * 2.0 * math.pi

            for f in range(1, frames + 1):
                if f <= accel_start:
                    ang = 0.0
                elif f < accel_end:
                    # Smooth ease-in
                    p = (f - accel_start) / (accel_end - accel_start)
                    ease = 0.5 * (1.0 - math.cos(math.pi * p))
                    ang = total_rad * (0.15 * ease)
                elif f <= decel_start:
                    # Linear spin
                    p = (f - accel_end) / (decel_start - accel_end)
                    ang = total_rad * (0.15 + 0.70 * p)
                elif f < spin_stop:
                    # Smooth ease-out
                    p = (f - decel_start) / (spin_stop - decel_start)
                    ease = 0.5 * (1.0 - math.cos(math.pi * p))
                    ang = total_rad * (0.85 + 0.15 * ease)
                else:
                    ang = total_rad

                root.rotation_euler[axis_idx] = ang
                root.keyframe_insert(data_path="rotation_euler", frame=f)

        # 8. Bake Physics Simulation Point Cache
        if reporter and hasattr(reporter, "thought"):
            reporter.thought(f"Baking Bullet rigid body physics simulation across {frames} frames...")

        bpy.ops.ptcache.bake_all(bake=True)

        # 9. Bake Keyframes for glTF / GLB Export
        all_moving_objects = activated_props + [root] + cage_colliders + enclosure_objs
        for f in range(1, frames + 1):
            if ctx.is_cancelled():
                raise AgentCancelled("Visual physics execution cancelled by user.")
            scene.frame_set(f)
            for obj in activated_props:
                obj.keyframe_insert(data_path="location", frame=f)
                obj.keyframe_insert(data_path="rotation_euler", frame=f)

        # 10. Deliverables: export, camera (the scene's own shot is kept when it has one), probe, render, judge
        quake = action in ("room_shake", "seismic_shake")
        names = (["still_calm.png", "still_first_tremor.png", "still_peak_shaking.png", "still_aftershocks.png", "still_aftermath.png"] if quake
                 else ["frame_001_settled.png", "frame_onset_accel.png", "frame_midspin_chaos.png", "frame_decel_settling.png", "frame_aftermath.png"])
        room_radius = 0.5 * math.sqrt(span_x ** 2 + span_y ** 2 + interior_height ** 2)
        room_path = []
        pts_src = activated_props or enclosure_objs
        for f in range(1, frames + 1):
            scene.frame_set(f)
            room_path.append({"frame": f, "center": (calc_center.x, calc_center.y, calc_center.z), "radius": room_radius,
                              "points": [(o.matrix_world.translation.x, o.matrix_world.translation.y, o.matrix_world.translation.z) for o in pts_src]})
        fin = self._finalize(
            ctx, scene, frames, fps, render_mode, subjects=activated_props, still_names=names,
            camera_mode=opts.get("camera_mode", "hero"), quality=opts.get("quality", "preview"), keep_camera=own_camera,
            path_override=room_path, camera_args={"azimuth": -62.0, "elevation": 12.0, "margin": 1.05},
        )
        artifacts_created = list(fin["artifacts"])

        # Summary Deliverable Tables & Report
        self._write_reports(
            experiment=experiment,
            action=action,
            frames=frames,
            fps=fps,
            revolutions=revolutions,
            active_props=len(activated_props),
            enclosure_objs=len(enclosure_objs),
            artifacts=artifacts_created,
            note=fin["note"],
            telemetry=fin.get("telemetry") or {},
        )
        artifacts_created.append("visual_physics_summary.md")
        artifacts_created.append("report.md")

        summary_msg = (
            f"Visual {action} simulation completed successfully: {len(activated_props)} dynamic objects "
            f"simulated inside a kinematic room enclosure across {frames} frames ({round(frames/fps, 1)}s). " + fin["note"]
        )

        return {
            "success": True,
            "workflow_id": self.id,
            "experiment_id": experiment.id,
            "action": action,
            "dynamic_objects": len(activated_props),
            "enclosure_objects": len(enclosure_objs),
            "frames_baked": frames,
            "artifacts": artifacts_created,
            "quality": fin["quality"],
            "camera": fin["camera"],
            "render": fin["render"],
            "telemetry": fin.get("telemetry"),
            "summary": summary_msg,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # Custom Simulation Script Runner
    # ─────────────────────────────────────────────────────────────────────────

    def _run_custom_script(
        self,
        ctx: WorkflowContext,
        script_path: Path,
        blend_source: Path | None,
        render_mode: str,
        frames: int,
        fps: int,
    ) -> dict[str, Any]:
        """Execute a dedicated custom simulation script (e.g. simulation.py)."""
        experiment = ctx.experiment
        reporter = ctx.reporter

        if reporter and hasattr(reporter, "thought"):
            reporter.thought(f"Executing dedicated simulation script '{script_path.name}' (mode: {render_mode})...")

        mode_arg = "--preview"
        if render_mode == "preview_video":
            mode_arg = "--render-preview-video"
        elif render_mode == "full_video":
            mode_arg = "--render-video"
        elif render_mode == "none":
            mode_arg = "--setup-only"

        # Execute the script in python with bpy (cancellable & bounded)
        from shape_tools.runner import register_active_process, unregister_active_process
        cmd = [sys.executable, str(script_path), mode_arg]
        pop_kwargs: dict[str, Any] = {
            "cwd": str(script_path.parent),
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "stdin": subprocess.DEVNULL,
        }
        if os.name == "nt":
            pop_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP

        timeout_s = max(120, int(frames or 120) * 5)
        proc = subprocess.Popen(cmd, **pop_kwargs)
        register_active_process(proc)
        stdout, stderr = "", ""
        timed_out = False
        try:
            deadline = time.time() + timeout_s
            while True:
                if ctx.is_cancelled():
                    try:
                        proc.kill()
                    except OSError:
                        pass
                    raise AgentCancelled("Custom physics script stopped by user.")
                try:
                    stdout, stderr = proc.communicate(timeout=0.25)
                    break
                except subprocess.TimeoutExpired:
                    if time.time() > deadline:
                        timed_out = True
                        try:
                            proc.kill()
                            stdout, stderr = proc.communicate(timeout=2)
                        except Exception:
                            pass
                        break
        finally:
            unregister_active_process(proc)

        artifacts = []
        for ext in ("*.mp4", "*.blend", "*.glb", "*.png", "*.md"):
            for p in script_path.parent.glob(ext):
                if p.is_file():
                    # Copy to experiment artifacts_dir if not already there
                    dest = experiment.artifacts_dir / p.name
                    if p.resolve() != dest.resolve():
                        shutil.copy2(p, dest)
                    artifacts.append(p.name)

        ok = (not timed_out) and (proc.returncode == 0)
        err_tail = (stderr or "").strip()[-1000:]
        if ok:
            summary = f"Executed custom physics script '{script_path.name}' successfully."
        elif timed_out:
            summary = f"Custom physics script '{script_path.name}' timed out after {timeout_s}s."
        else:
            summary = f"Custom physics script '{script_path.name}' failed (exit {proc.returncode}): {err_tail or 'see stderr'}"

        result_dict: dict[str, Any] = {
            "success": ok,
            "workflow_id": self.id,
            "experiment_id": experiment.id,
            "action": "custom_script",
            "script": str(script_path),
            "artifacts": sorted(list(set(artifacts))),
            "stdout": stdout[-1000:] if stdout else "",
            "summary": summary,
        }
        if not ok:
            result_dict["error"] = err_tail or summary
        return result_dict

    # ─────────────────────────────────────────────────────────────────────────
    # Procedural Scenarios (Fallbacks & Primitives)
    # ─────────────────────────────────────────────────────────────────────────

    def _run_procedural_tower_collapse(
        self,
        ctx: WorkflowContext,
        blend_source: Path | None,
        object_count: int,
        frames: int,
        fps: int,
        gravity: float,
        render_mode: str,
        opts: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """A brick wall struck by a heavy ball, shot on a lit stage with a camera that keeps the debris in frame."""
        import bpy

        opts = opts or {}
        experiment = ctx.experiment
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        scene.frame_start, scene.frame_end = 1, frames
        scene.render.fps = fps
        stage.tune_rigid_body_world(scene, frames, gravity=gravity, time_scale=opts.get("time_scale") or 0.75)
        stage_info = stage.build_stage(opts.get("lighting", "golden_hour"), opts.get("floor", "studio"))

        # Brick dimensions in metres; courses run along Y and are offset every other row (running bond).
        bl, bw, bh = 0.9, 0.45, 0.3
        per_course = 6
        courses = max(6, min(object_count // 2 + 2, 14))
        spawned = []
        for c in range(courses):
            shift = (bl / 2) if c % 2 else 0.0
            for k in range(per_course):
                y = (k - (per_course - 1) / 2) * (bl + 0.004) + shift
                z = c * (bh + 0.003) + bh / 2
                bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, y, z), scale=(bw, bl, bh))
                b_obj = bpy.context.active_object
                b_obj.name = f"Brick_{c}_{k}"
                bev = b_obj.modifiers.new("Bevel", "BEVEL")
                bev.width, bev.segments = 0.012, 2
                bpy.ops.rigidbody.object_add()
                rbd = b_obj.rigid_body
                rbd.type, rbd.collision_shape = "ACTIVE", "BOX"
                rbd.mass, rbd.friction, rbd.restitution = 6.0, 0.75, 0.04
                rbd.linear_damping, rbd.angular_damping = 0.05, 0.1
                spawned.append(b_obj)
        stage.style_bodies(spawned, surface_kind="brick", only_unstyled=False)

        # The wrecking ball: carried by keyframes (kinematic) until frame `release`, then free, which
        # hands Blender its velocity. (rigid_body has no initial-velocity property.)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.7, segments=48, ring_count=24, location=(-4.6, 0.0, 0.72))
        ball = bpy.context.active_object
        ball.name = "Wrecking_Ball"
        bpy.ops.object.shade_smooth()
        stage.style_bodies([ball], surface_kind="metal_rusted", only_unstyled=False)
        bpy.ops.rigidbody.object_add()
        ball.rigid_body.type, ball.rigid_body.collision_shape = "ACTIVE", "SPHERE"
        ball.rigid_body.mass, ball.rigid_body.friction, ball.rigid_body.restitution = 260.0, 0.5, 0.1
        speed = 11.0
        t_fly = 0.45
        release = max(3, int(t_fly * fps))
        ball.rigid_body.kinematic = True
        ball.rigid_body.keyframe_insert("kinematic", frame=1)
        ball.location = (-4.6, 0.0, 0.72)
        ball.keyframe_insert("location", frame=1)
        ball.location = (-4.6 + speed * (release - 1) / fps, 0.0, 0.72)
        ball.keyframe_insert("location", frame=release)
        ball.rigid_body.kinematic = False
        ball.rigid_body.keyframe_insert("kinematic", frame=release + 1)
        for fc in (ball.animation_data.action.layers[0].strips[0].channelbags[0].fcurves
                   if hasattr(ball.animation_data.action, "layers") else ball.animation_data.action.fcurves):
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR" if fc.data_path == "location" else "CONSTANT"
        spawned.append(ball)

        bpy.ops.ptcache.bake_all(bake=True)
        for f in range(1, frames + 1):
            if ctx.is_cancelled():
                raise AgentCancelled("Cancelled.")
            scene.frame_set(f)
            for obj in spawned:
                obj.keyframe_insert(data_path="location", frame=f)
                obj.keyframe_insert(data_path="rotation_euler", frame=f)

        names = ["still_before_impact.png", "still_impact.png", "still_collapse.png", "still_debris.png", "still_aftermath.png"]
        out = self._finalize(
            ctx, scene, frames, fps, render_mode, subjects=spawned, still_names=names,
            camera_mode=opts.get("camera_mode", "hero"), quality=opts.get("quality", "preview"),
            camera_args={"azimuth": -58.0, "elevation": 17.0, "margin": 1.2}, keep_fraction=0.55,
        )
        out.update({
            "success": True, "workflow_id": self.id, "experiment_id": experiment.id, "action": "tower_collapse",
            "dynamic_objects": len(spawned), "bricks": len(spawned) - 1, "stage": stage_info["lighting"]["preset"],
            "summary": (
                f"Brick-wall collapse simulated: a {len(spawned) - 1}-brick wall hit by a {ball.rigid_body.mass:.0f} kg ball at {speed:.0f} m/s, "
                f"{frames} frames ({round(frames / fps, 1)}s). " + out["note"]
            ),
        })
        return out

    def _run_procedural_drop(
        self,
        ctx: WorkflowContext,
        blend_source: Path | None,
        object_count: int,
        shape: str,
        frames: int,
        fps: int,
        gravity: float,
        render_mode: str,
        opts: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Coloured, bevelled bodies dropped onto a ramp and a floor, filmed on a lit stage with a framing camera."""
        import bpy

        opts = opts or {}
        experiment = ctx.experiment
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        scene.frame_start, scene.frame_end = 1, frames
        scene.render.fps = fps
        stage.tune_rigid_body_world(scene, frames, gravity=gravity, time_scale=opts.get("time_scale") or 1.0)
        stage_info = stage.build_stage(opts.get("lighting", "studio"), opts.get("floor", "studio"))

        # A ramp and a low step give the pile somewhere to go besides straight down.
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.9, 0.0, 0.55), scale=(1.8, 1.6, 0.06), rotation=(0, math.radians(-14), 0))
        ramp = bpy.context.active_object
        ramp.name = "Ramp"
        bpy.ops.rigidbody.object_add()
        ramp.rigid_body.type, ramp.rigid_body.collision_shape = "PASSIVE", "BOX"
        ramp.rigid_body.friction, ramp.rigid_body.restitution = 0.6, 0.25
        stage.style_bodies([ramp], surface_kind="concrete", only_unstyled=False)

        rnd = random.Random(42)
        kinds = ["cube", "sphere", "cylinder"] if shape == "mixed" else [shape if shape in ("cube", "sphere", "cylinder") else "cube"]
        spawned = []
        for i in range(object_count):
            kind = kinds[i % len(kinds)]
            loc = (rnd.uniform(-0.6, 0.6), rnd.uniform(-0.8, 0.8), 2.6 + i * 0.55)
            rot = (rnd.uniform(0, math.pi), rnd.uniform(0, math.pi), rnd.uniform(0, math.pi))
            if kind == "sphere":
                bpy.ops.mesh.primitive_uv_sphere_add(radius=0.34, segments=40, ring_count=20, location=loc, rotation=rot)
                bpy.ops.object.shade_smooth()
                col, restitution = "SPHERE", rnd.uniform(0.35, 0.6)
            elif kind == "cylinder":
                bpy.ops.mesh.primitive_cylinder_add(radius=0.28, depth=0.62, vertices=40, location=loc, rotation=rot)
                bpy.ops.object.shade_smooth()
                col, restitution = "CYLINDER", rnd.uniform(0.2, 0.4)
            else:
                bpy.ops.mesh.primitive_cube_add(size=rnd.uniform(0.5, 0.75), location=loc, rotation=rot)
                col, restitution = "BOX", rnd.uniform(0.15, 0.4)
                bev = bpy.context.active_object.modifiers.new("Bevel", "BEVEL")
                bev.width, bev.segments = 0.03, 3
            obj = bpy.context.active_object
            obj.name = f"Body_{kind}_{i + 1}"
            bpy.ops.rigidbody.object_add()
            obj.rigid_body.type, obj.rigid_body.collision_shape = "ACTIVE", col
            obj.rigid_body.mass = rnd.uniform(0.8, 2.5)
            obj.rigid_body.restitution, obj.rigid_body.friction = restitution, 0.55
            spawned.append(obj)
        stage.style_bodies(spawned, palette=opts.get("palette", "toy"), only_unstyled=False)

        bpy.ops.ptcache.bake_all(bake=True)
        for f in range(1, frames + 1):
            if ctx.is_cancelled():
                raise AgentCancelled("Cancelled.")
            scene.frame_set(f)
            for obj in spawned:
                obj.keyframe_insert(data_path="location", frame=f)
                obj.keyframe_insert(data_path="rotation_euler", frame=f)

        names = ["still_release.png", "still_first_contact.png", "still_scatter.png", "still_settling.png", "still_rest.png"]
        out = self._finalize(
            ctx, scene, frames, fps, render_mode, subjects=spawned, still_names=names,
            camera_mode=opts.get("camera_mode", "orbit"), quality=opts.get("quality", "preview"),
            camera_args={"azimuth": -50.0, "elevation": 26.0, "margin": 1.3},
        )
        out.update({
            "success": True, "workflow_id": self.id, "experiment_id": experiment.id, "action": "rigid_body_drop",
            "dynamic_objects": len(spawned), "stage": stage_info["lighting"]["preset"],
            "summary": f"{len(spawned)} {shape} bodies dropped onto a ramp and settled, {frames} frames ({round(frames / fps, 1)}s). " + out["note"],
        })
        return out

    # ─────────────────────────────────────────────────────────────────────────
    # Helper Utilities
    # ─────────────────────────────────────────────────────────────────────────

    def _bounds_for(self, objects: list[Any]) -> tuple[Any, Any]:
        """Compute bounding box center and dimensions for a set of mesh objects."""
        from mathutils import Vector

        points = []
        for obj in objects:
            if obj.type != "MESH":
                continue
            matrix = obj.matrix_world
            points.extend(matrix @ Vector(corner) for corner in obj.bound_box)
        if not points:
            return Vector((0, 0, 0)), Vector((1, 1, 1))
        low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
        high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
        return (low + high) * 0.5, high - low

    def _create_box_collider(
        self, scene: Any, name: str, center: Any, size: Any, parent: Any = None
    ) -> Any:
        """Create an invisible box rigid body collider."""
        import bpy
        from mathutils import Vector

        hx, hy, hz = (float(c) / 2 for c in size)
        vertices = [
            (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
            (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz),
        ]
        faces = (
            (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
            (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
        )
        mesh = bpy.data.meshes.new(f"{name}_Mesh")
        mesh.from_pydata(vertices, [], faces)
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        scene.collection.objects.link(obj)
        obj.hide_render = True
        obj.display_type = "WIRE"

        if parent is not None:
            obj.parent = parent
            obj.matrix_parent_inverse.identity()
            obj.location = Vector(center) - parent.location
        else:
            obj.location = center

        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.rigidbody.object_add(type="PASSIVE")
        obj.select_set(False)

        obj.rigid_body.kinematic = True
        obj.rigid_body.collision_shape = "BOX"
        obj.rigid_body.friction = 0.72
        obj.rigid_body.restitution = 0.02
        obj.rigid_body.collision_margin = 0.002
        return obj

    def _parent_keep_world(self, obj: Any, parent: Any) -> None:
        """Parent an object while maintaining its evaluated world transform."""
        import bpy

        bpy.context.view_layer.update()
        world = obj.matrix_world.copy()
        parent_world = parent.matrix_world.copy()
        obj.parent = parent
        obj.matrix_parent_inverse = parent_world.inverted_safe()
        obj.matrix_world = world
        bpy.context.view_layer.update()

    def _build_procedural_room_scene(self) -> None:
        """Build a clean procedural enclosed room if no source .blend was provided."""
        import bpy
        import math

        bpy.ops.wm.read_factory_settings(use_empty=True)

        # Floor
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, -0.05), scale=(3.5, 4.0, 0.05))
        floor = bpy.context.active_object
        floor.name = "Floor_Parquet"

        # Ceiling
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 3.05), scale=(3.5, 4.0, 0.05))
        ceiling = bpy.context.active_object
        ceiling.name = "Ceiling_Acoustic"

        # Furniture: Desks & Chairs
        for r in range(-1, 2):
            for c in range(-1, 2):
                x = c * 1.5
                y = r * 1.6
                # Desk
                bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x, y, 0.38), scale=(0.5, 0.35, 0.38))
                d = bpy.context.active_object
                d.name = f"Desk_{r}_{c}"

                # Chair
                bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x, y - 0.5, 0.25), scale=(0.2, 0.2, 0.25))
                ch = bpy.context.active_object
                ch.name = f"Chair_{r}_{c}"

        # Two walls on the far sides give a cutaway "dollhouse" view; the camera looks in from the open sides.
        for name, loc, scl in (("Wall_North", (0, 4.05, 1.5), (3.6, 0.05, 1.55)), ("Wall_West", (-3.55, 0, 1.5), (0.05, 4.0, 1.55))):
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, scale=scl)
            bpy.context.active_object.name = name

        # Light and sky from the shared stage, real surfaces on the architecture, colour on the furniture
        stage.build_stage("studio", floor=None, physics=False)
        stage.style_bodies([floor], surface_kind="wood", only_unstyled=False)
        stage.style_bodies([ceiling] + [o for o in bpy.data.objects if o.name.startswith("Wall_")], surface_kind="plaster", only_unstyled=False)
        stage.style_bodies([o for o in bpy.data.objects if o.name.startswith("Desk_")], surface_kind="wood", only_unstyled=False)
        stage.style_bodies([o for o in bpy.data.objects if o.name.startswith("Chair_")], palette="cool", only_unstyled=False)
        for o in bpy.data.objects:
            if o.type == "MESH" and not o.name.startswith("Wall_") and o.name != "Ceiling_Acoustic":
                bev = o.modifiers.new("Bevel", "BEVEL")
                bev.width, bev.segments = 0.015, 2
        # the ceiling is hidden from render so the shot can see in; it still takes part in the physics cage
        ceiling.hide_render = True

    def _ensure_lit(self, scene: Any) -> None:
        """Make sure a source scene is not black or flat: give it the stage's sun-and-sky lighting when it has no usable light."""
        import bpy
        has_light = any(o.type == "LIGHT" and getattr(o.data, "energy", 0) > 0 for o in scene.objects)
        world = scene.world
        bright_world = False
        if world is not None and world.use_nodes:
            bg = world.node_tree.nodes.get("Background")
            if bg is not None:
                c = bg.inputs["Color"].default_value
                bright_world = bg.inputs["Strength"].default_value * (c[0] + c[1] + c[2]) / 3 > 0.15
        if has_light and bright_world:
            return
        stage.build_stage("noon", floor=None, physics=False)
        if getattr(self, "reporter", None) and hasattr(self.reporter, "warning"):
            self.reporter.warning("The scene had no usable lighting, so I lit it with a sun and a gradient sky so the video is not dark or flat.")

    def _render_preview_video(self, scene: Any, out_dir: Path, frames: int, fps: int, video_name: str = "simulation_preview.mp4") -> str | None:
        """Compatibility wrapper: render every frame and encode ``video_name``."""
        video, _ = self._render_video(None, scene, out_dir, frames, fps, video_name, [])
        return video

    def _render_video(self, ctx: Any, scene: Any, out_dir: Path, frames: int, fps: int, video_name: str, keep: list[tuple[int, str]]) -> tuple[str | None, list[str]]:
        """Render frame by frame (so a cancel lands between frames), encode an MP4, and keep ``keep`` frames as stills."""
        import bpy

        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            try:
                import imageio_ffmpeg
                ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            except ImportError:
                ffmpeg = None
        temp = make_scratch("video_frames_")
        keep_map = {f: name for f, name in keep}
        kept: list[str] = []
        scene.render.image_settings.file_format = "PNG"
        started = time.time()
        for f in range(1, frames + 1):
            if ctx is not None and ctx.is_cancelled():
                shutil.rmtree(temp, ignore_errors=True)
                raise AgentCancelled("Visual physics rendering cancelled by user.")
            frame_path = temp / f"frame_{f:04d}.png"
            scene.frame_set(f)
            scene.render.filepath = str(frame_path)
            bpy.ops.render.render(write_still=True)
            if f in keep_map and frame_path.is_file():
                shutil.copy2(frame_path, out_dir / keep_map[f])
                kept.append(keep_map[f])
            rep = getattr(self, "reporter", None)
            if rep is not None and hasattr(rep, "step_progress"):
                done = f / frames
                eta = (time.time() - started) / max(f, 1) * (frames - f)
                rep.step_progress(name="run_visual_physics", detail=f"Frame {f} of {frames}" + (f", about {int(eta)}s left" if f > 2 and eta > 5 else ""), progress=min(98, max(1, int(done * 100))))
        video = None
        if ffmpeg:
            out_video = out_dir / video_name
            cmd = [ffmpeg, "-y", "-nostdin", "-hide_banner", "-loglevel", "warning", "-framerate", str(fps), "-start_number", "1",
                   "-i", str(temp / "frame_%04d.png"), "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                   "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_video)]
            try:
                subprocess.run(cmd, stdin=subprocess.DEVNULL, check=True)
                video = video_name if out_video.is_file() else None
            except Exception as exc:
                print(f"Warning: could not compile preview video: {exc}")
        shutil.rmtree(temp, ignore_errors=True)
        return video, kept

    def _finalize(
        self,
        ctx: WorkflowContext,
        scene: Any,
        frames: int,
        fps: int,
        render_mode: str,
        subjects: list[Any],
        still_names: list[str],
        camera_mode: str = "orbit",
        quality: str = "preview",
        camera_args: dict[str, Any] | None = None,
        keep_camera: bool = False,
        video_name: str = "simulation_preview.mp4",
        path_override: list[dict[str, Any]] | None = None,
        keep_fraction: float = 0.85,
    ) -> dict[str, Any]:
        """Everything after the physics is baked: export, camera, probe, render, judge, telemetry.

        Returns ``artifacts``, ``quality`` (probe + final-still verdict), ``camera``, ``render`` and a one-line ``note``.
        """
        import bpy

        experiment = ctx.experiment
        reporter = ctx.reporter
        out_dir = experiment.artifacts_dir
        artifacts: list[str] = []
        glb_path = out_dir / "animated_scene.glb"
        try:
            bpy.ops.export_scene.gltf(filepath=str(glb_path), export_format="GLB", export_animations=True)
            if glb_path.is_file():
                artifacts.append("animated_scene.glb")
        except Exception as exc:
            print(f"Notice: GLB export: {exc}")
        blend_path = out_dir / "animated_physics_scene.blend"
        try:
            bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
            if blend_path.is_file():
                artifacts.append("animated_physics_scene.blend")
        except Exception as exc:
            print(f"Notice: Blend save: {exc}")

        styled = stage.style_scene_defaults(scene.objects)
        if styled and reporter and hasattr(reporter, "thought"):
            reporter.thought(f"{styled} objects had no material, so I gave them surfaces from their names (road, wheel, wall...) or a neutral colour.")
        mode = (render_mode or "preview_video").lower()
        q = "final" if mode == "full_video" else quality
        render_cfg = stage.configure_render(scene, q, fps=fps)
        # camera: direct a new one unless the source scene's own shot should be kept
        path = path_override if path_override is not None else (stage.sample_path(scene, subjects, frames, keep=keep_fraction) if subjects else [])
        cam_info: dict[str, Any] = {"mode": "scene camera (kept)"}
        if not keep_camera and path:
            camera_args = dict(camera_args or {})
            cam = stage.ensure_camera(scene, lens=float(camera_args.pop("lens", 38.0)))
            mode_cam = camera_mode if camera_mode in stage.CAMERA_MODES else "orbit"
            cam_info = stage.direct_camera(scene, cam, path, mode_cam, fps=fps, **camera_args)
        quality_info: dict[str, Any] = {}
        telemetry = self._write_motion_telemetry(out_dir, path, fps, frames) if path else {}
        if telemetry:
            artifacts.extend(telemetry.pop("files", []))
        if mode == "none":
            return {"artifacts": artifacts, "quality": {}, "camera": cam_info, "render": render_cfg, "telemetry": telemetry, "note": "No render requested."}

        if reporter and hasattr(reporter, "thought"):
            reporter.thought(f"Checking exposure and framing on three small test frames before the full render ({render_cfg['engine']}, {render_cfg['width']}x{render_cfg['height']}).")
        probe = stage.probe_and_fix(scene, make_scratch("probe_"), frames, subjects if not keep_camera else None)
        quality_info["probe"] = probe

        if blend_path.is_file():
            try:
                if mode == "full_video":
                    bpy.ops.file.pack_all()
                bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
            except Exception as exc:
                print(f"Notice: Configured blend re-save: {exc}")

        milestones = stage.milestone_frames(frames, len(still_names))
        keep = list(zip(milestones, still_names))
        stills: list[str] = []
        video = None
        if mode in ("preview_video", "full_video"):
            offloaded = False
            if mode == "full_video" and blend_path.is_file():
                from tools.compute import decide_compute, run_cloud_job
                if decide_compute(
                    ctx,
                    job_label=f"Render {frames} Blender Cycles frames",
                    est_local_desc="Full-quality Cycles video can take minutes on CPU.",
                    requires_gpu=True,
                ) == "cloud":
                    cloud_res = run_cloud_job(
                        ctx,
                        exp_dir=experiment.dir,
                        artifacts_dir=out_dir,
                        job_type="bpy_render_blend",
                        manifest={"blend_rel": blend_path.name, "frames": frames, "fps": fps, "video_name": video_name, "keep_stills": keep},
                        input_files={blend_path.name: blend_path},
                        step_label="Blender Cycles Video",
                    )
                    if cloud_res.get("ok"):
                        r_data = cloud_res.get("result") or {}
                        video = r_data.get("video") or (video_name if (out_dir / video_name).is_file() else None)
                        stills = [n for n in (r_data.get("stills") or still_names) if (out_dir / n).is_file()]
                        offloaded = True
                    elif cloud_res.get("cancelled"):
                        raise AgentCancelled("Visual physics rendering cancelled by user.")
                    elif reporter and hasattr(reporter, "warning"):
                        reporter.warning(f"Cloud render fell back to local device: {cloud_res.get('error', 'error')}")
            if not offloaded:
                video, stills = self._render_video(ctx, scene, out_dir, frames, fps, video_name, keep)
        else:
            for idx, (f, name) in enumerate(keep):
                if ctx.is_cancelled():
                    raise AgentCancelled("Visual physics rendering cancelled by user.")
                if reporter and hasattr(reporter, "step_progress"):
                    reporter.step_progress(name="run_visual_physics", detail=f"Still {idx + 1} of {len(keep)}", progress=int(idx / len(keep) * 100))
                if stage._render_one(scene, out_dir / name, f):
                    stills.append(name)
        artifacts.extend(stills)
        if video:
            artifacts.append(video)
        verdict = stage.check_stills([out_dir / n for n in stills]) if stills else {"checked": 0, "passed": False, "problems": ["no stills rendered"]}
        quality_info["final"] = {k: verdict[k] for k in ("checked", "passed", "problems")}
        quality_info["passed"] = bool(verdict["passed"]) and (keep_camera or probe.get("subjects_in_frame", 1.0) >= 0.75)

        bits = []
        if video:
            bits.append(f"video {video}")
        bits.append(f"{len(stills)} stills")
        if not quality_info["passed"]:
            why = list(verdict["problems"]) + ([f"only {int(probe.get('subjects_in_frame', 1) * 100)}% of the bodies stayed in frame"] if probe.get("subjects_in_frame", 1.0) < 0.75 else [])
            note = "Rendered " + " and ".join(bits) + f", but the check found problems: {'; '.join(why)}."
        else:
            note = "Rendered " + " and ".join(bits) + "; exposure and framing checks passed."
        return {"artifacts": artifacts, "quality": quality_info, "camera": cam_info, "render": render_cfg, "telemetry": telemetry, "note": note}

    def _write_motion_telemetry(self, out_dir: Path, path: list[dict[str, Any]], fps: int, frames: int) -> dict[str, Any]:
        """Per-frame motion of the simulated bodies: how many move, how fast, how high, and when they come to rest."""
        if not path or len(path) < 2:
            return {}
        n_bodies = len(path[0]["points"])
        rows = [["frame", "time_s", "bodies_moving", "mean_speed_mps", "max_speed_mps", "max_height_m"]]
        moving_series = []
        for i in range(1, len(path)):
            speeds = [math.dist(a, b) * fps for a, b in zip(path[i - 1]["points"], path[i]["points"])]
            moving = sum(1 for v in speeds if v > 0.15)
            moving_series.append(moving)
            rows.append([path[i]["frame"], round((path[i]["frame"] - 1) / fps, 3), moving,
                         round(sum(speeds) / max(1, len(speeds)), 3), round(max(speeds) if speeds else 0.0, 3),
                         round(max(p[2] for p in path[i]["points"]), 3)])
        settled = None
        for i in range(len(moving_series)):
            if all(m == 0 for m in moving_series[i:]):
                settled = round(i / fps, 2)
                break
        peak = max((r[4] for r in rows[1:]), default=0.0)
        files = []
        csv_path = out_dir / "motion_telemetry.csv"
        with open(csv_path, "w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerows(rows)
        files.append("motion_telemetry.csv")
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            xs = [r[1] for r in rows[1:]]
            fig, ax = plt.subplots(figsize=(8, 3.2), dpi=140)
            ax.fill_between(xs, [r[2] for r in rows[1:]], color="#2f6f8f", alpha=0.18, linewidth=0)
            ax.plot(xs, [r[2] for r in rows[1:]], color="#2f6f8f", linewidth=1.8)
            if settled is not None and settled < xs[-1]:
                ax.axvline(settled, color="#b5502e", linewidth=1.2, linestyle=(0, (4, 3)))
                ax.text(settled, ax.get_ylim()[1] * 0.92, f" at rest {settled:g}s", color="#b5502e", fontsize=9, va="top")
            ax.set_xlabel("time (s)")
            ax.set_ylabel("bodies moving")
            ax.set_title(f"Motion over time ({n_bodies} bodies)", loc="left", fontsize=11)
            for side in ("top", "right"):
                ax.spines[side].set_visible(False)
            ax.margins(x=0)
            fig.tight_layout()
            fig.savefig(out_dir / "motion_timeline.png")
            plt.close(fig)
            files.append("motion_timeline.png")
        except Exception as exc:
            print(f"Notice: motion chart: {exc}")
        return {"bodies": n_bodies, "peak_speed_mps": round(peak, 2), "settled_at_s": settled, "duration_s": round(frames / fps, 2), "files": files}

    def _write_reports(
        self,
        experiment: Any,
        action: str,
        frames: int,
        fps: int,
        revolutions: float,
        active_props: int,
        enclosure_objs: int,
        artifacts: list[str],
        note: str = "",
        telemetry: dict[str, Any] | None = None,
    ) -> None:
        """Output summary table and detailed markdown report."""
        duration = round(frames / fps, 1)

        headers = ["Property", "Value"]
        rows = [
            ["Simulation Engine", "Blender 5.0 Bullet Rigid Body Solver (bpy)"],
            ["Visual Action", action.replace("_", " ").title()],
            ["Active Dynamic Rigid Bodies", str(active_props)],
            ["Kinematic Enclosure Shells", str(enclosure_objs)],
            ["Total Animation Frames", f"{frames} frames @ {fps} fps ({duration}s)"],
            ["Angular Rotation Turns", f"{revolutions} full revolutions"],
            ["Interactive 3D Model (.glb)", "Available in artifacts/animated_scene.glb"],
            ["Full Project Scene (.blend)", "Saved in artifacts/animated_physics_scene.blend"],
            ["Deliverables Count", f"{len(artifacts)} files generated"],
        ]
        telemetry = telemetry or {}
        if telemetry:
            rows.insert(4, ["Peak body speed", f"{telemetry.get('peak_speed_mps')} m/s"])
            rows.insert(5, ["Bodies at rest after", f"{telemetry.get('settled_at_s')} s" if telemetry.get("settled_at_s") is not None else "still moving at the end"])

        tbl_fn = table_tools.get("make_markdown_table")
        tbl_md = ""
        if tbl_fn:
            try:
                tbl_res = tbl_fn(header_json=json.dumps(headers), rows_json=json.dumps(rows))
                tbl_md = tbl_res.get("markdown") or tbl_res.get("table", "")
            except Exception:
                tbl_md = ""
        if not tbl_md:
            tbl_md = "| " + " | ".join(headers) + " |\n| --- | --- |\n"
            for r in rows:
                tbl_md += f"| {r[0]} | {r[1]} |\n"

        (experiment.artifacts_dir / "visual_physics_summary.md").write_text(tbl_md, encoding="utf-8")

        report_md = f"""# High-Fidelity Simulation Report: {action.replace('_', ' ').title()}

## Executive Summary
This simulation executes **{action.replace('_', ' ').title()}** using native Blender rigid-body physics.
A total of **{active_props}** dynamic objects were simulated inside a kinematic enclosure of **{enclosure_objs}** structural elements across **{frames}** frames ({duration} seconds at {fps} fps).

## Checks
{note}

## Deliverables & Artifacts
The following verification assets were exported to the experiment directory:
{chr(10).join(f"- `{a}`" for a in artifacts)}

## Simulation Metrics Table
{tbl_md}
"""
        (experiment.artifacts_dir / "report.md").write_text(report_md, encoding="utf-8")

        from ._lab import write_headline
        hl_nums = [
            (str(active_props), "Dynamic bodies"),
            (f"{duration} s", "Duration"),
        ]
        if telemetry.get("peak_speed_mps") is not None:
            hl_nums.append((f"{telemetry['peak_speed_mps']} m/s", "Peak speed"))
        write_headline(
            experiment.dir,
            title=self.title,
            finding=f"{action.replace('_', ' ').title()} simulated {active_props} dynamic bodies across {frames} frames ({duration}s @ {fps} fps).",
            numbers=hl_nums,
            workflow=self.id,
        )

    # ─────────────────────────────────────────────────────────────────────────
    # Tool Schema for Main Agent
    # ─────────────────────────────────────────────────────────────────────────

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf_self = self

        def run_visual_physics(
            action: str = "vehicle_drive",
            source_blend: str | None = None,
            subject: str = "auto",
            speed: float = 10.0,
            camera_mode: str = "chase",
            pivot: list[float] | str = "auto",
            axis: str = "Y",
            revolutions: float = 3.0,
            frames: int = 0,
            fps: int = 24,
            gravity: float = -9.81,
            render_mode: str = "preview_video",
            object_count: int = 12,
            shape: str = "cube",
            lighting: str = "auto",
            floor: str = "auto",
            palette: str = "auto",
            quality: str = "preview",
            time_scale: float = 0.0,
            preset: str = "auto",
        ) -> str:
            """Apply visual 3D motion, vehicle driving with camera tracking, room rotation, or physics in Blender (bpy).

            Bakes animation keyframes and exports an interactive animated 3D .glb file, baked .blend scene,
            preview MP4 video, review stills, and motion telemetry.

            Args:
                action: Physical scenario:
                        - 'vehicle_drive' (default): Drives the vehicle forward with synchronized rolling wheels and smooth chase camera tracking.
                        - 'room_spin': Rotates the room/enclosure around a pivot axis, creating multi-body tumbling chaos.
                        - 'room_shake': Sinusoidal ground/room earthquake shaking.
                        - 'tower_collapse': A brick wall struck by a heavy ball, in slow motion.
                        - 'rigid_body_drop': Coloured bodies dropped onto a ramp, scattering and settling.
                        - 'classroom_spin': Dedicated Japanese classroom roll showcase.
                source_blend: Optional path to a .blend file (defaults to project's 'scene.blend').
                subject: Target vehicle or moving object name (or 'auto' to auto-detect).
                speed: Vehicle cruising speed in m/s (default: 10.0 m/s = 36 km/h).
                camera_mode: Camera rig. Vehicle: 'chase' (default), 'side', 'orbit', 'hero'. Other actions: 'orbit', 'hero', 'wide', 'top' (default is chosen per action). A source scene's own camera is kept for room actions.
                pivot: Rotation pivot point [x, y, z] or 'auto' to use the room's geometric centerline.
                axis: Rotation axis: 'Y' (lengthwise), 'X' (crosswise), or 'Z' (vertical). Default is 'Y'.
                revolutions: Number of complete 360-degree room turns (default: 3.0).
                frames: Duration in animation frames. 0 (default) fits the whole drive: a 1 s lead-in, the drive along the road, a smooth stop and a 1.5 s hold. For other actions 0 means 120 frames (5 s @ 24 fps).
                fps: Animation framerate (default: 24 fps).
                gravity: Downward gravity in m/s² (default: -9.81).
                render_mode: Review rendering level: 'preview_video' (fast MP4 video), 'preview_stills' (5 milestone images), or 'none'.
                object_count: Number of physics bodies for procedural drop/tower actions (default: 12).
                shape: Shape geometry for procedural drop: 'cube', 'sphere', 'cylinder' or 'mixed'.
                lighting: Named lighting for procedural stages ('studio', 'noon', 'golden_hour', 'golden_classroom', 'orbital', 'overcast', 'blue_hour', 'night'). 'auto' picks per action.
                floor: Procedural floor: 'studio', 'concrete', 'wood', 'sand', 'grass', 'snow', 'asphalt', 'stone'. 'auto' picks per action.
                palette: Body colours for procedural drops: 'warm', 'cool', 'toy', 'mono'. 'auto' uses 'toy'.
                quality: 'draft' (640x360), 'preview' (1280x720, default) or 'final' (1920x1080). render_mode 'full_video' also means final.
                time_scale: Physics speed relative to the clock. 0 uses each action's default (the collapse runs at 0.75x); 0.5 is slow motion.
                preset: Procedural starter scene when no .blend world is open ('auto', 'camper_highway', 'classroom', 'orbital_deck').
            """
            print(f"\033[1;35m[WORKFLOW DISPATCH]\033[0m Invoking BlenderVisualPhysicsWorkflow ({action}, {frames} frames)")
            result = wf_self.run(
                ctx,
                action=action,
                source_blend=source_blend,
                subject=subject,
                speed=speed,
                camera_mode=camera_mode,
                pivot=pivot,
                axis=axis,
                revolutions=revolutions,
                frames=frames,
                fps=fps,
                gravity=gravity,
                render_mode=render_mode,
                object_count=object_count,
                shape=shape,
                lighting=lighting,
                floor=floor,
                palette=palette,
                quality=quality,
                time_scale=time_scale,
                preset=preset,
            )
            try:
                from kits import blender_physics as _kit
                if isinstance(result, dict):
                    result.setdefault("kit_check", _kit.KIT.run_check(result))
            except Exception:
                pass
            return json.dumps(result, indent=2, default=str)

        return run_visual_physics
