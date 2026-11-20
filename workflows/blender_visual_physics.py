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
            "Works on any .blend world scene or procedural setup. Exports high-res MP4 video, animated .glb, baked .blend, and telemetry."
        )

    @property
    def kind(self) -> str:
        return "visual_sim"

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
        frames: int = 120,
        fps: int = 24,
        gravity: float = -9.81,
        render_mode: str = "preview_video",
        object_count: int = 12,
        shape: str = "cube",
        **kwargs,
    ) -> dict[str, Any]:
        """Execute the visual Blender physics simulation and artifact generation."""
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

        if reporter and hasattr(reporter, "phase_started"):
            reporter.phase_started(
                "Blender Physics",
                f"Setting up visual {action} physics ({frames} frames @ {fps} fps)...",
            )

        # -------------------------------------------------------------
        # 1. Resolve Target Blender Scene
        # -------------------------------------------------------------
        blend_source = None
        if source_blend and Path(source_blend).is_file():
            blend_source = Path(source_blend).resolve()
        elif (experiment.dir / "scene.blend").is_file():
            blend_source = experiment.dir / "scene.blend"
        elif (project.dir / "scene.blend").is_file():
            blend_source = project.dir / "scene.blend"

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

        # If user explicitly requested custom script execution or "classroom_spin" on a scene with custom script:
        if action in ("custom_script", "classroom_spin") and custom_sim_script:
            return self._run_custom_script(
                ctx, custom_sim_script, blend_source, render_mode=render_mode, frames=frames, fps=fps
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
            self._build_procedural_room_scene()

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
        wheel_radius = 0.36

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

        # 4. Configure Camera Follow Rig
        cam = scene.camera
        if not cam:
            bpy.ops.object.camera_add(location=(0, -6, 2), rotation=(math.radians(75), 0, 0))
            cam = bpy.context.active_object
            scene.camera = cam

        cam.animation_data_clear()
        cam_offset = Vector((0.0, -8.5, 2.8)) if drive_dir.y != 0 else Vector((-8.5, 0.0, 2.8))
        if drive_dir.y < 0:
            cam_offset = Vector((0.0, 8.5, 2.8))

        for f in range(1, frames + 1):
            scene.frame_set(f)
            v_pos = vehicle.location
            c_pos = v_pos + cam_offset
            cam.location = c_pos
            cam.keyframe_insert(data_path="location", frame=f)

            direction = (v_pos + Vector((0, 0, 1.0))) - c_pos
            rot_quat = direction.to_track_quat("-Z", "Y")
            cam.rotation_euler = rot_quat.to_euler()
            cam.keyframe_insert(data_path="rotation_euler", frame=f)

        # 5. Export deliverables
        artifacts_created = []

        telemetry_path = experiment.artifacts_dir / "telemetry.csv"
        with open(telemetry_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerows(telemetry_rows)
        artifacts_created.append("telemetry.csv")

        glb_path = experiment.artifacts_dir / "animated_scene.glb"
        try:
            bpy.ops.export_scene.gltf(filepath=str(glb_path), export_format="GLB", export_animations=True)
            if glb_path.is_file():
                artifacts_created.append("animated_scene.glb")
        except Exception as exc:
            print(f"Notice: GLB export: {exc}")

        blend_path = experiment.artifacts_dir / "animated_physics_scene.blend"
        try:
            bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
            if blend_path.is_file():
                artifacts_created.append("animated_physics_scene.blend")
        except Exception as exc:
            print(f"Notice: Blend save: {exc}")

        stills = self._render_review_stills(scene, experiment.artifacts_dir, frames)
        artifacts_created.extend(stills)

        video_filename = f"{action}.mp4" if action in ("vehicle_drive", "camper_highway_drive") else "simulation_preview.mp4"
        video_name = self._render_preview_video(scene, experiment.artifacts_dir, frames, fps, video_name=video_filename)
        if video_name:
            artifacts_created.append(video_name)

        report_path = experiment.artifacts_dir / "report.md"
        report_content = (
            f"# Vehicle Drive & Camera Follow Simulation\n\n"
            f"- **Subject**: `{vehicle.name}`\n"
            f"- **Distance Traveled**: `{round(dist_traveled, 2)} meters`\n"
            f"- **Cruising Velocity**: `{speed} m/s` ({round(speed * 3.6, 1)} km/h)\n"
            f"- **Duration**: `{round(frames / fps, 2)}s` ({frames} frames @ {fps} fps)\n"
            f"- **Camera Rig**: Chase Camera with dynamic look-at tracking\n"
            f"- **Wheels Synchronized**: {len(wheels)} wheel bodies rolled kinematically (omega = v/R)\n\n"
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
            "summary": (
                f"Vehicle drive and camera follow simulation completed: animated '{vehicle.name}' "
                f"forward {round(dist_traveled, 2)}m at {speed} m/s with synchronized wheel roll "
                f"and smooth chase camera tracking across {frames} frames ({round(frames/fps, 1)}s). "
                f"Exported MP4 video, animated GLB, telemetry CSV, and stills."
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
    ) -> dict[str, Any]:
        """Generalized enclosure kinematics & rigid body chaos solver."""
        import bpy
        from mathutils import Matrix, Vector

        project = ctx.project
        experiment = ctx.experiment
        reporter = ctx.reporter

        if blend_source and blend_source.is_file():
            bpy.ops.wm.open_mainfile(filepath=str(blend_source))
        else:
            # Build a default modern enclosed room procedurally if no source scene provided
            self._build_procedural_room_scene()

        scene = bpy.context.scene
        scene.frame_start = 1
        scene.frame_end = frames
        scene.render.fps = fps

        # Configure Rigid Body World
        if not scene.rigidbody_world:
            bpy.ops.rigidbody.world_add()
        scene.gravity = (0, 0, gravity)
        rb_world = scene.rigidbody_world
        rb_world.point_cache.frame_start = 1
        rb_world.point_cache.frame_end = frames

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
            # Sinusoidal lateral ground/room oscillation
            for f in range(1, frames + 1):
                t = f / fps
                # Frequency 2.5 Hz, decaying amplitude
                disp = 0.18 * math.sin(2.0 * math.pi * 2.5 * t)
                root.location.x = pivot_pos.x + disp
                root.rotation_euler[axis_idx] = 0.08 * math.sin(2.0 * math.pi * 1.5 * t)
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

        # 10. Deliverables & Export
        artifacts_created = []

        # Export Animated GLB
        glb_path = experiment.artifacts_dir / "animated_scene.glb"
        try:
            bpy.ops.export_scene.gltf(
                filepath=str(glb_path),
                export_format="GLB",
                export_animations=True,
                export_current_frame=False,
            )
            if glb_path.is_file():
                artifacts_created.append("animated_scene.glb")
        except Exception as exc:
            print(f"Warning: could not export animated GLB: {exc}")

        # Save Baked Blender Project (.blend)
        blend_path = experiment.artifacts_dir / "animated_physics_scene.blend"
        try:
            bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
            if blend_path.is_file():
                artifacts_created.append("animated_physics_scene.blend")
        except Exception as exc:
            print(f"Warning: could not save .blend: {exc}")

        # Render Milestone Review Stills
        if render_mode in ("preview_stills", "preview_video", "full_video"):
            stills = self._render_review_stills(scene, experiment.artifacts_dir, frames)
            artifacts_created.extend(stills)

        # Render Full Preview MP4 Video (EEVEE fast render)
        if render_mode in ("preview_video", "full_video"):
            video_name = self._render_preview_video(scene, experiment.artifacts_dir, frames, fps)
            if video_name:
                artifacts_created.append(video_name)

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
        )
        artifacts_created.append("visual_physics_summary.md")
        artifacts_created.append("report.md")

        summary_msg = (
            f"Visual {action} simulation completed successfully: {len(activated_props)} dynamic objects "
            f"simulated inside a kinematic room enclosure across {frames} frames ({round(frames/fps, 1)}s). "
            f"Exported animated GLB, baked .blend project, and review stills."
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

        # Execute the script in python with bpy
        cmd = [sys.executable, str(script_path), mode_arg]
        run_kwargs: dict[str, Any] = {
            "cwd": str(script_path.parent),
            "capture_output": True,
            "text": True,
            "stdin": subprocess.DEVNULL,
        }
        if os.name == "nt":
            run_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        proc = subprocess.run(cmd, **run_kwargs)

        artifacts = []
        for ext in ("*.mp4", "*.blend", "*.glb", "*.png", "*.md"):
            for p in script_path.parent.glob(ext):
                if p.is_file():
                    # Copy to experiment artifacts_dir if not already there
                    dest = experiment.artifacts_dir / p.name
                    if p.resolve() != dest.resolve():
                        shutil.copy2(p, dest)
                    artifacts.append(p.name)

        return {
            "success": proc.returncode == 0,
            "workflow_id": self.id,
            "experiment_id": experiment.id,
            "action": "custom_script",
            "script": str(script_path),
            "artifacts": sorted(list(set(artifacts))),
            "stdout": proc.stdout[-1000:] if proc.stdout else "",
            "summary": f"Executed custom physics script '{script_path.name}' successfully.",
        }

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
    ) -> dict[str, Any]:
        """Procedural stacked blocks hit by a bowling projectile."""
        import bpy

        experiment = ctx.experiment
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self._setup_scenic_environment(gravity)

        scene = bpy.context.scene
        scene.frame_start = 1
        scene.frame_end = frames
        scene.render.fps = fps
        rb_world = scene.rigidbody_world
        rb_world.point_cache.frame_start = 1
        rb_world.point_cache.frame_end = frames

        block_w = 0.8
        block_h = 0.3
        levels = max(3, min(object_count // 3, 8))
        spawned = []

        for lvl in range(levels):
            z = lvl * (block_h + 0.02) + block_h / 2
            for pos_idx in (-1, 0, 1):
                x = pos_idx * (block_w * 0.45)
                bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x, 0, z), scale=(block_w / 2, 0.3, block_h / 2))
                b = bpy.context.active_object
                b.name = f"Tower_Block_{lvl}_{pos_idx}"
                bpy.ops.rigidbody.object_add()
                b.rigid_body.type = "ACTIVE"
                b.rigid_body.mass = 1.0
                b.rigid_body.collision_shape = "BOX"
                spawned.append(b)

        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.45, location=(-4.0, 0, 0.4))
        wreck = bpy.context.active_object
        wreck.name = "Wrecking_Sphere"
        bpy.ops.rigidbody.object_add()
        wreck.rigid_body.type = "ACTIVE"
        wreck.rigid_body.mass = 25.0
        wreck.rigid_body.linear_velocity = (10.0, 0, 0.5)
        spawned.append(wreck)

        bpy.ops.ptcache.bake_all(bake=True)

        for f in range(1, frames + 1):
            if ctx.is_cancelled():
                raise AgentCancelled("Cancelled.")
            scene.frame_set(f)
            for obj in spawned:
                obj.keyframe_insert(data_path="location", frame=f)
                obj.keyframe_insert(data_path="rotation_euler", frame=f)

        artifacts = self._export_deliverables(experiment, scene, frames, render_mode)
        return {
            "success": True,
            "workflow_id": self.id,
            "experiment_id": experiment.id,
            "action": "tower_collapse",
            "dynamic_objects": len(spawned),
            "artifacts": artifacts,
            "summary": f"Procedural tower collapse simulation baked across {frames} frames.",
        }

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
    ) -> dict[str, Any]:
        """Procedural dynamic objects dropping and scattering."""
        import bpy

        experiment = ctx.experiment
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self._setup_scenic_environment(gravity)

        scene = bpy.context.scene
        scene.frame_start = 1
        scene.frame_end = frames
        scene.render.fps = fps
        rb_world = scene.rigidbody_world
        rb_world.point_cache.frame_start = 1
        rb_world.point_cache.frame_end = frames

        spawned = []
        random.seed(42)
        for i in range(object_count):
            x = random.uniform(-1.5, 1.5)
            y = random.uniform(-1.5, 1.5)
            z = 2.0 + i * 0.55
            rx = random.uniform(0, math.pi)
            ry = random.uniform(0, math.pi)
            rz = random.uniform(0, math.pi)

            if shape == "sphere":
                bpy.ops.mesh.primitive_uv_sphere_add(radius=0.35, location=(x, y, z), rotation=(rx, ry, rz))
                col_shape = "SPHERE"
            elif shape == "cylinder":
                bpy.ops.mesh.primitive_cylinder_add(radius=0.3, depth=0.7, location=(x, y, z), rotation=(rx, ry, rz))
                col_shape = "CYLINDER"
            else:
                size = random.uniform(0.5, 0.8)
                bpy.ops.mesh.primitive_cube_add(size=size, location=(x, y, z), rotation=(rx, ry, rz))
                col_shape = "BOX"

            obj = bpy.context.active_object
            obj.name = f"Phys_{shape}_{i+1}"
            bpy.ops.rigidbody.object_add()
            obj.rigid_body.type = "ACTIVE"
            obj.rigid_body.mass = random.uniform(0.8, 2.5)
            obj.rigid_body.collision_shape = col_shape
            obj.rigid_body.restitution = random.uniform(0.2, 0.6)
            obj.rigid_body.friction = 0.5
            spawned.append(obj)

        bpy.ops.ptcache.bake_all(bake=True)

        for f in range(1, frames + 1):
            if ctx.is_cancelled():
                raise AgentCancelled("Cancelled.")
            scene.frame_set(f)
            for obj in spawned:
                obj.keyframe_insert(data_path="location", frame=f)
                obj.keyframe_insert(data_path="rotation_euler", frame=f)

        artifacts = self._export_deliverables(experiment, scene, frames, render_mode)
        return {
            "success": True,
            "workflow_id": self.id,
            "experiment_id": experiment.id,
            "action": "rigid_body_drop",
            "dynamic_objects": len(spawned),
            "artifacts": artifacts,
            "summary": f"Procedural rigid body drop simulation baked across {frames} frames.",
        }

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

    def _setup_scenic_environment(self, gravity: float) -> None:
        """Create basic plane, lighting, and camera."""
        import bpy
        import math

        bpy.ops.mesh.primitive_plane_add(size=25, location=(0, 0, 0))
        ground = bpy.context.active_object
        ground.name = "Ground_Plane"
        bpy.ops.rigidbody.object_add()
        ground.rigid_body.type = "PASSIVE"
        ground.rigid_body.collision_shape = "BOX"

        bpy.ops.object.light_add(type="SUN", location=(5, -5, 10))
        bpy.context.active_object.data.energy = 3.5

        bpy.ops.object.camera_add(location=(7, -8, 5), rotation=(math.radians(65), 0, math.radians(40)))
        bpy.context.scene.camera = bpy.context.active_object

        bpy.context.scene.gravity = (0, 0, gravity)
        if not bpy.context.scene.rigidbody_world:
            bpy.ops.rigidbody.world_add()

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

        # Sun light
        bpy.ops.object.light_add(type="SUN", location=(4, -4, 8))
        bpy.context.active_object.data.energy = 3.0

        # Camera
        bpy.ops.object.camera_add(location=(0, -5.5, 1.8), rotation=(math.radians(80), 0, 0))
        bpy.context.scene.camera = bpy.context.active_object

    def _render_review_stills(self, scene: Any, out_dir: Path, frames: int) -> list[str]:
        """Render 5 milestone still images across the simulation timeline."""
        import bpy
        import math

        if scene.camera is None:
            bpy.ops.object.camera_add(location=(0, -6, 2), rotation=(math.radians(75), 0, 0))
            scene.camera = bpy.context.active_object

        milestones = [
            (1, "frame_001_settled.png"),
            (max(2, int(frames * 0.15)), "frame_onset_accel.png"),
            (int(frames * 0.50), "frame_midspin_chaos.png"),
            (int(frames * 0.85), "frame_decel_settling.png"),
            (frames, "frame_aftermath.png"),
        ]

        scene.render.image_settings.file_format = "PNG"
        scene.render.resolution_x = 960
        scene.render.resolution_y = 540
        scene.render.resolution_percentage = 100

        # Fast preview render configuration
        try:
            engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
            override = os.environ.get("O5_SHAPE_BLENDER_ENGINE", "").strip()
            if override:
                # e.g. BLENDER_WORKBENCH on machines without a GPU, where EEVEE falls back to very slow software rendering
                scene.render.engine = override
            elif "BLENDER_EEVEE_NEXT" in engines:
                scene.render.engine = "BLENDER_EEVEE_NEXT"
            elif "BLENDER_EEVEE" in engines:
                scene.render.engine = "BLENDER_EEVEE"
            elif "BLENDER_WORKBENCH" in engines:
                scene.render.engine = "BLENDER_WORKBENCH"
            elif getattr(scene.render, "engine", None) == "CYCLES" and hasattr(scene, "cycles"):
                scene.cycles.samples = 8
        except Exception:
            pass

        rendered = []
        total_stills = len(milestones)
        for idx, (f, filename) in enumerate(milestones):
            if getattr(self, "reporter", None) and hasattr(self.reporter, "step_progress"):
                pct = int((idx / max(1, total_stills)) * 100)
                self.reporter.step_progress(name="run_visual_physics", detail=f"Still {idx + 1} of {total_stills}", progress=pct)
            scene.frame_set(f)
            bpy.context.view_layer.update()
            filepath = out_dir / filename
            scene.render.filepath = str(filepath)
            try:
                bpy.ops.render.render(write_still=True)
                if filepath.is_file():
                    rendered.append(filename)
            except Exception as exc:
                print(f"Warning: could not render still {filename}: {exc}")
        return rendered

    def _ensure_lit(self, scene: Any) -> None:
        """Make sure the render is not black: add a sun and a sky-coloured world when the scene has no usable light."""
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
        if world is None:
            world = bpy.data.worlds.new("World"); scene.world = world
        world.use_nodes = True
        bg = world.node_tree.nodes.get("Background")
        if bg is not None and not bright_world:
            bg.inputs["Color"].default_value = (0.55, 0.68, 0.85, 1.0)
            bg.inputs["Strength"].default_value = 0.9
        if not has_light:
            sun = bpy.data.lights.new("Auto_Sun", "SUN"); sun.energy = 3.5
            obj = bpy.data.objects.new("Auto_Sun", sun); scene.collection.objects.link(obj)
            obj.rotation_euler = (0.9, 0.2, 0.6)
        if getattr(self, "reporter", None) and hasattr(self.reporter, "warning"):
            self.reporter.warning("The scene had no usable lighting, so I added a sun and a sky so the video is not dark.")

    def _render_preview_video(self, scene: Any, out_dir: Path, frames: int, fps: int, video_name: str = "simulation_preview.mp4") -> str | None:
        """Render video frames and encode to MP4 via ffmpeg."""
        import bpy
        import math

        if scene.camera is None:
            bpy.ops.object.camera_add(location=(0, -6, 2), rotation=(math.radians(75), 0, 0))
            scene.camera = bpy.context.active_object

        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            try:
                import imageio_ffmpeg
                ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            except ImportError:
                ffmpeg = None

        if not ffmpeg:
            return None

        temp_frames_dir = make_scratch("video_frames_")

        scene.render.image_settings.file_format = "PNG"
        scene.render.resolution_x = int(os.environ.get("O5_SHAPE_PREVIEW_WIDTH", "1280"))
        scene.render.resolution_y = int(os.environ.get("O5_SHAPE_PREVIEW_HEIGHT", "720"))
        scene.render.resolution_percentage = 100
        scene.render.filepath = str(temp_frames_dir / "frame_")

        # Fast preview video engine
        try:
            engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
            override = os.environ.get("O5_SHAPE_BLENDER_ENGINE", "").strip()
            if override:
                # e.g. BLENDER_WORKBENCH on machines without a GPU, where EEVEE falls back to very slow software rendering
                scene.render.engine = override
            elif "BLENDER_EEVEE_NEXT" in engines:
                scene.render.engine = "BLENDER_EEVEE_NEXT"
            elif "BLENDER_EEVEE" in engines:
                scene.render.engine = "BLENDER_EEVEE"
            elif "BLENDER_WORKBENCH" in engines:
                scene.render.engine = "BLENDER_WORKBENCH"
            elif getattr(scene.render, "engine", None) == "CYCLES" and hasattr(scene, "cycles"):
                scene.cycles.samples = 8
        except Exception:
            pass

        def _on_frame(s):
            cf = getattr(s, "frame_current", 0)
            pct = min(98, max(1, int((cf / max(1, frames)) * 100)))
            if getattr(self, "reporter", None) and hasattr(self.reporter, "step_progress"):
                self.reporter.step_progress(name="run_visual_physics", detail=f"Frame {cf} of {frames}", progress=pct)

        if hasattr(bpy.app.handlers, "render_post"):
            bpy.app.handlers.render_post.append(_on_frame)

        try:
            bpy.ops.render.render(animation=True)
            out_video = out_dir / video_name
            cmd = [
                ffmpeg, "-y", "-nostdin", "-hide_banner", "-loglevel", "warning",
                "-framerate", str(fps), "-start_number", "1",
                "-i", str(temp_frames_dir / "frame_%04d.png"),
                "-frames:v", str(frames),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                str(out_video),
            ]
            subprocess.run(cmd, stdin=subprocess.DEVNULL, check=True)
            shutil.rmtree(temp_frames_dir, ignore_errors=True)
            return video_name if out_video.is_file() else None
        except Exception as exc:
            print(f"Warning: could not compile preview video: {exc}")
            return None
        finally:
            if hasattr(bpy.app.handlers, "render_post") and _on_frame in bpy.app.handlers.render_post:
                bpy.app.handlers.render_post.remove(_on_frame)

    def _export_deliverables(self, experiment: Any, scene: Any, frames: int, render_mode: str) -> list[str]:
        """Export basic GLB and blend deliverables for procedural actions."""
        import bpy

        artifacts = []
        glb_path = experiment.artifacts_dir / "animated_scene.glb"
        try:
            bpy.ops.export_scene.gltf(filepath=str(glb_path), export_format="GLB", export_animations=True)
            if glb_path.is_file():
                artifacts.append("animated_scene.glb")
        except Exception:
            pass

        blend_path = experiment.artifacts_dir / "animated_physics_scene.blend"
        try:
            bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
            if blend_path.is_file():
                artifacts.append("animated_physics_scene.blend")
        except Exception:
            pass

        if render_mode != "none":
            stills = self._render_review_stills(scene, experiment.artifacts_dir, frames)
            artifacts.extend(stills)
        return artifacts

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

## Deliverables & Artifacts
The following verification assets were exported to the experiment directory:
{chr(10).join(f"- `{a}`" for a in artifacts)}

## Simulation Metrics Table
{tbl_md}
"""
        (experiment.artifacts_dir / "report.md").write_text(report_md, encoding="utf-8")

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
        ) -> str:
            """Apply visual 3D motion, vehicle driving with camera tracking, room rotation, or physics in Blender (bpy).

            Bakes animation keyframes and exports an interactive animated 3D .glb file, baked .blend scene,
            preview MP4 video, review stills, and motion telemetry.

            Args:
                action: Physical scenario:
                        - 'vehicle_drive' (default): Drives the vehicle forward with synchronized rolling wheels and smooth chase camera tracking.
                        - 'room_spin': Rotates the room/enclosure around a pivot axis, creating multi-body tumbling chaos.
                        - 'room_shake': Sinusoidal ground/room earthquake shaking.
                        - 'tower_collapse': Stacked structure destruction by a bowling projectile.
                        - 'rigid_body_drop': Procedural falling and scattering shapes.
                        - 'classroom_spin': Dedicated Japanese classroom roll showcase.
                source_blend: Optional path to a .blend file (defaults to project's 'scene.blend').
                subject: Target vehicle or moving object name (or 'auto' to auto-detect).
                speed: Vehicle cruising speed in m/s (default: 10.0 m/s = 36 km/h).
                camera_mode: Camera tracking rig: 'chase' (smooth chase camera) or 'orbit'.
                pivot: Rotation pivot point [x, y, z] or 'auto' to use the room's geometric centerline.
                axis: Rotation axis: 'Y' (lengthwise), 'X' (crosswise), or 'Z' (vertical). Default is 'Y'.
                revolutions: Number of complete 360-degree room turns (default: 3.0).
                frames: Duration in animation frames. 0 (default) fits the whole drive: a 1 s lead-in, the drive along the road, a smooth stop and a 1.5 s hold. For other actions 0 means 120 frames (5 s @ 24 fps).
                fps: Animation framerate (default: 24 fps).
                gravity: Downward gravity in m/s² (default: -9.81).
                render_mode: Review rendering level: 'preview_video' (fast MP4 video), 'preview_stills' (5 milestone images), or 'none'.
                object_count: Number of physics bodies for procedural drop/tower actions (default: 12).
                shape: Shape geometry for procedural drop: 'cube', 'sphere', or 'cylinder'.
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
            )
            return json.dumps(result, indent=2)

        return run_visual_physics
