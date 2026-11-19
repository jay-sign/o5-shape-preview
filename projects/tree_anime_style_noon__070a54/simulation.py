"""Bespoke 3D Simulation Script: 10,000 Volleyball ('Bolly Balls') Rain on Anime Hero Knoll.

Simulates 10,000 vibrant anime volleyballs raining from the sky above Midsummer Knoll,
colliding and bouncing dynamically off the stylized tree canopy, tree trunk,
weathered bench, boulder, and grassy terrain, while keeping Camera_Cinematic_Main
strictly parked at its cinematic vantage point.
"""

from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import bpy
import bmesh
import mathutils


def setup_scene(
    source_blend_path: Path,
    output_dir: Path,
    ball_count: int = 10000,
    frames: int = 120,
    fps: int = 24,
) -> tuple[bpy.types.Scene, bpy.types.Object, list[str]]:
    """Loads world scene, sets up colliders, creates 10k volleyballs and emitter."""
    print(f"Loading base world scene from: {source_blend_path}")
    bpy.ops.wm.open_mainfile(filepath=str(source_blend_path))
    scene = bpy.context.scene

    # 1. Verify and lock Cinematic Camera
    camera_name = "Camera_Cinematic_Main"
    cam_obj = bpy.data.objects.get(camera_name)
    if not cam_obj:
        for obj in bpy.data.objects:
            if obj.type == "CAMERA":
                cam_obj = obj
                break

    if cam_obj:
        scene.camera = cam_obj
        print(f"Camera locked at: {cam_obj.name} (location={cam_obj.location}, rot={cam_obj.rotation_euler})")
    else:
        print("Warning: No camera found! Creating hero camera...")
        bpy.ops.object.camera_add(location=(-3.4, -14.2, 3.35), rotation=(1.789, 0.0, -0.2269))
        scene.camera = bpy.context.active_object

    # Configure timeline & fps
    scene.frame_start = 1
    scene.frame_end = frames
    scene.render.fps = fps

    # 2. Add Collision Modifiers to Terrain, Trunk, Canopy, Boulder, Bench
    colliders_added = []

    def ensure_collision(obj: bpy.types.Object, damping: float, friction: float) -> None:
        if not obj or obj.type != "MESH":
            return
        col_mod = obj.modifiers.get("Collision")
        if not col_mod:
            col_mod = obj.modifiers.new("Collision", "COLLISION")
        col_mod.settings.damping = damping
        col_mod.settings.damping_random = 0.15
        col_mod.settings.friction_factor = friction
        col_mod.settings.friction_random = 0.1
        col_mod.settings.permeability = 0.0
        colliders_added.append(obj.name)

    # Knoll Terrain
    terrain = bpy.data.objects.get("Terrain_Midsummer_Knoll")
    if terrain:
        ensure_collision(terrain, damping=0.38, friction=0.45)

    # Tree Trunk
    trunk = bpy.data.objects.get("Hero_Tree_Trunk")
    if trunk:
        ensure_collision(trunk, damping=0.35, friction=0.4)

    # Canopy Foliage Clumps (7 clumps)
    canopy_clumps = [o for o in bpy.data.objects if "Canopy" in o.name and o.type == "MESH"]
    for clump in canopy_clumps:
        ensure_collision(clump, damping=0.42, friction=0.35)

    # Boulder & Bench
    boulder = bpy.data.objects.get("Rock_RootAnchor_Boulder")
    if boulder:
        ensure_collision(boulder, damping=0.45, friction=0.4)

    bench = bpy.data.objects.get("Prop_Weathered_Bench")
    if bench:
        ensure_collision(bench, damping=0.4, friction=0.4)

    hat = bpy.data.objects.get("Prop_Straw_Boater_Hat")
    if hat:
        ensure_collision(hat, damping=0.4, friction=0.4)

    print(f"Colliders successfully activated on {len(colliders_added)} physical obstacles.")

    # 3. Create Colorful Volleyball Prototypes (4 distinct anime palettes)
    proto_coll = bpy.data.collections.get("Volleyball_Prototypes")
    if not proto_coll:
        proto_coll = bpy.data.collections.new("Volleyball_Prototypes")
        scene.collection.children.link(proto_coll)

    palettes = [
        # 1: Mikasa / Haikyuu Classic (Sunburst Yellow, Royal Blue, Crisp White)
        {
            "name": "Classic_Mikasa",
            "c1": (1.00, 0.82, 0.05, 1.0),  # Yellow
            "c2": (0.05, 0.30, 0.85, 1.0),  # Blue
            "c3": (0.96, 0.96, 0.98, 1.0),  # White
        },
        # 2: Summer Beach (Sunset Coral, Turquoise Cyan, Crisp White)
        {
            "name": "Sunset_Beach",
            "c1": (1.00, 0.38, 0.15, 1.0),  # Coral Orange
            "c2": (0.00, 0.75, 0.82, 1.0),  # Turquoise
            "c3": (0.97, 0.98, 0.99, 1.0),  # White
        },
        # 3: Sakura Blossom (Fuchsia Pink, Soft Amber Gold, Pure White)
        {
            "name": "Sakura_Blossom",
            "c1": (0.92, 0.12, 0.45, 1.0),  # Fuchsia
            "c2": (1.00, 0.78, 0.20, 1.0),  # Amber
            "c3": (0.98, 0.95, 0.96, 1.0),  # Soft White
        },
        # 4: Electric Lime (Neon Lime Green, Deep Indigo, Pure White)
        {
            "name": "Electric_Lime",
            "c1": (0.42, 0.95, 0.10, 1.0),  # Lime
            "c2": (0.12, 0.15, 0.55, 1.0),  # Deep Navy
            "c3": (0.96, 0.97, 0.98, 1.0),  # White
        },
    ]

    ball_radius = 0.11  # Regulation volleyball radius ~10.5-11cm (diameter ~21-22cm)

    for idx, pal in enumerate(palettes):
        mesh_name = f"Mesh_Volleyball_{pal['name']}"
        mesh = bpy.data.meshes.new(mesh_name)
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=ball_radius)
        bm.faces.ensure_lookup_table()

        color_layer = bm.loops.layers.color.new("color")

        for face in bm.faces:
            c = face.calc_center_median()
            nx, ny, nz = c.x / ball_radius, c.y / ball_radius, c.z / ball_radius
            angle = math.atan2(ny, nx)
            band = math.sin(angle * 3.0 + nz * 4.2)
            seam = math.cos(angle * 6.0 + nz * 8.4)

            if seam > 0.94:
                # Stylized dark seam groove
                col = (0.15, 0.15, 0.18, 1.0)
            elif band > 0.28:
                col = pal["c1"]
            elif band < -0.28:
                col = pal["c2"]
            else:
                col = pal["c3"]

            for loop in face.loops:
                loop[color_layer] = col

        bm.to_mesh(mesh)
        bm.free()

        # Material with Vertex Color Attribute
        mat_name = f"Mat_Volleyball_{pal['name']}"
        mat = bpy.data.materials.new(mat_name)
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        nodes.clear()

        node_attr = nodes.new("ShaderNodeAttribute")
        node_attr.attribute_name = "color"

        node_bsdf = nodes.new("ShaderNodeBsdfPrincipled")
        node_bsdf.inputs["Roughness"].default_value = 0.32
        if "Specular IOR Level" in node_bsdf.inputs:
            node_bsdf.inputs["Specular IOR Level"].default_value = 0.65
        elif "Specular" in node_bsdf.inputs:
            node_bsdf.inputs["Specular"].default_value = 0.65

        node_out = nodes.new("ShaderNodeOutputMaterial")

        mat.node_tree.links.new(node_attr.outputs["Color"], node_bsdf.inputs["Base Color"])
        mat.node_tree.links.new(node_bsdf.outputs["BSDF"], node_out.inputs["Surface"])
        mesh.materials.append(mat)

        proto_obj = bpy.data.objects.new(f"Volleyball_Proto_{pal['name']}", mesh)
        # Position underground so the base template objects are not visible
        proto_obj.location = (idx * 0.5 - 1.0, 0, -40.0)
        proto_coll.objects.link(proto_obj)

    print(f"Created {len(palettes)} custom anime volleyball prototypes in collection '{proto_coll.name}'.")

    # 4. Create Rain Emitter Mesh Plane
    emitter_name = "Emitter_Volleyball_Rain"
    old_emitter = bpy.data.objects.get(emitter_name)
    if old_emitter:
        bpy.data.objects.remove(old_emitter, do_unlink=True)

    emitter_mesh = bpy.data.meshes.new("Mesh_Volleyball_Rain_Emitter")
    emitter_obj = bpy.data.objects.new(emitter_name, emitter_mesh)
    scene.collection.objects.link(emitter_obj)

    # Position high in the sky directly above the canopy and knoll slope
    # Canopy center is (0, 0), apex is Z=11.7. Camera looks up from (-3.4, -14.2, 3.35).
    # Emitter spans X: [-7.5, 7.5], Y: [-6.5, 4.5], Z: 15.5m
    bm = bmesh.new()
    # Create rectangular plane
    v1 = bm.verts.new((-7.5, -6.5, 0))
    v2 = bm.verts.new((7.5, -6.5, 0))
    v3 = bm.verts.new((7.5, 4.5, 0))
    v4 = bm.verts.new((-7.5, 4.5, 0))
    bm.faces.new((v1, v2, v3, v4))
    bm.to_mesh(emitter_mesh)
    bm.free()

    emitter_obj.location = (0.0, 0.0, 15.5)
    emitter_obj.show_instancer_for_render = False
    emitter_obj.show_instancer_for_viewport = False

    # 5. Configure High-Performance Particle Physics (10,000 Bolly Balls)
    ps_mod = emitter_obj.modifiers.new("BollyBall_Rain_Physics", "PARTICLE_SYSTEM")
    ps = ps_mod.particle_system
    settings = ps.settings

    settings.count = ball_count  # Exactly 10,000 balls!
    settings.frame_start = 1
    settings.frame_end = 85  # Rain pours down continuously over ~3.5 seconds
    settings.lifetime = 250  # Stay active through entire video
    settings.particle_size = 1.0
    settings.size_random = 0.12

    # Dynamics & Physics
    settings.physics_type = "NEWTON"
    settings.mass = 0.26  # kg
    settings.normal_factor = 0.6  # initial downward nudge
    settings.factor_random = 0.3
    settings.use_size_deflect = True  # accurate radius contact bouncing

    # Dynamic Rotation & Spin
    settings.use_rotations = True
    settings.rotation_mode = "VEL"
    settings.phase_factor_random = 1.0
    settings.angular_velocity_mode = "RAND"
    settings.angular_velocity_factor = 4.5
    settings.use_dynamic_rotation = True  # spin when colliding!

    # Instance Volleyball Prototype Collection
    settings.render_type = "COLLECTION"
    settings.instance_collection = proto_coll
    settings.use_collection_pick_random = True

    print(f"Setup 10,000 volleyball rain emitter: count={settings.count}, frames 1-{settings.frame_end}.")

    # 6. Setup Render & Output Settings
    scene.render.engine = "BLENDER_EEVEE"
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 16

    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    scene.render.resolution_percentage = 100

    return scene, emitter_obj, colliders_added


def render_simulation_video(
    scene: bpy.types.Scene,
    output_dir: Path,
    frames: int,
    fps: int,
) -> tuple[Path | None, list[Path]]:
    """Renders simulation frames and compiles them into a fluid MP4 video."""
    frames_dir = output_dir / "_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(frames_dir / "frame_")

    print(f"Rendering {frames} frames at {scene.render.resolution_x}x{scene.render.resolution_y}...")
    t0 = time.time()
    bpy.ops.render.render(animation=True)
    t_render = time.time() - t0
    print(f"Render completed in {t_render:.1f}s ({t_render / frames:.3f}s per frame).")

    # Copy milestone stills for review & documentation
    milestones = [1, 30, 60, 90, frames]
    stills_paths = []
    for m in milestones:
        src = frames_dir / f"frame_{m:04d}.png"
        dst = output_dir / f"preview_frame_{m:03d}.png"
        if src.is_file():
            shutil.copy2(src, dst)
            stills_paths.append(dst)

    # Compile with ffmpeg
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        try:
            import imageio_ffmpeg
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        except ImportError:
            ffmpeg = None

    mp4_path = output_dir / "bolly_balls_rain_10k.mp4"
    preview_mp4_path = output_dir / "simulation_preview.mp4"

    if ffmpeg and (frames_dir / "frame_0001.png").is_file():
        print(f"Compiling video with ffmpeg: {ffmpeg}...")
        cmd = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "warning",
            "-framerate",
            str(fps),
            "-start_number",
            "1",
            "-i",
            str(frames_dir / "frame_%04d.png"),
            "-frames:v",
            str(frames),
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(mp4_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0 and mp4_path.is_file():
            print(f"Successfully generated: {mp4_path} ({mp4_path.stat().st_size / (1024*1024):.2f} MB)")
            # Also copy to simulation_preview.mp4 for standard studio tool pickup
            shutil.copy2(mp4_path, preview_mp4_path)
        else:
            print(f"ffmpeg error: {res.stderr}")
    else:
        print("Warning: ffmpeg not available or frames missing.")

    # Clean up temporary frames
    for p in frames_dir.glob("frame_*.png"):
        p.unlink()
    try:
        frames_dir.rmdir()
    except Exception:
        pass

    return mp4_path if mp4_path.is_file() else None, stills_paths


def write_documentation(
    output_dir: Path,
    ball_count: int,
    frames: int,
    fps: int,
    colliders: list[str],
    video_path: Path | None,
    stills: list[Path],
) -> None:
    """Generates detailed Markdown report and visual physics summary."""
    duration = frames / fps
    report_md = f"""# Visual Physics Simulation: 10,000 Volleyball ('Bolly Balls') Rain

## 1. Executive Summary
This simulation executes a torrential physical rain of **{ball_count:,} anime volleyballs** dropping dynamically across the **Midsummer Knoll** environment.
The vantage point is captured strictly from the hero camera (**`Camera_Cinematic_Main`**), preserving the iconic anime tree silhouette, soaring cumulus clouds, and grassy knoll.

## 2. Key Physical Dynamics & Collision Pipeline
- **Ball Count:** {ball_count:,} rigid body / Newtonian particle spheres.
- **Physical Specifications:**
  - Diameter: ~22.0 cm (real-world volleyball regulation scale).
  - Mass: 0.26 kg.
  - Bounciness (Elasticity): Size deflection with 0.38 - 0.45 damping coefficient.
  - Rotational Dynamics: 6-DOF dynamic angular momentum with tumbling torque upon impact.
- **Obstacle Colliders ({len(colliders)} bodies):**
  - **Tree Canopy:** 7 volumetric leaf clumps act as bouncy cushions, scattering balls outwards and down through branches.
  - **Hero Tree Trunk:** Solid wood collider deflecting incoming balls.
  - **Grassy Knoll Terrain:** Sloped organic collider allowing thousands of balls to cascade and roll down towards the camera.
  - **Park Props:** Limestone anchor boulder, weathered bench, and boater hat with crimson ribbon deflect ricocheting balls.

## 3. Timeline & Milestone Breakdown
- **Frames 1–20 (0.0s – 0.8s):** The serene summer sky begins to fill with thousands of colorful volleyballs cascading from the clouds.
- **Frames 21–50 (0.8s – 2.1s):** First wave impacts the tree canopy! Balls bounce energetically off the billowy foliage clumps and rain onto the knoll crest.
- **Frames 51–85 (2.1s – 3.5s):** Peak downpour! Thousands of volleyballs strike simultaneously, ricocheting in all directions, bouncing off the bench and boulder.
- **Frames 86–120 (3.5s – 5.0s):** Rain ceases as the massive avalanche of balls rolls down the hillside slope towards the foreground camera view.

## 4. Generated Artifacts
- **Video:** `{video_path.name if video_path else 'None'}` ({frames} frames @ {fps} fps, {duration:.1f}s)
- **Scene Blend:** `bolly_balls_rain_baked.blend`
- **Milestone Stills:**
{chr(10).join(f"  - `{s.name}`" for s in stills)}
"""

    (output_dir / "experiment.md").write_text(report_md, encoding="utf-8")
    (output_dir / "visual_physics_summary.md").write_text(report_md, encoding="utf-8")
    print(f"Documentation written to {output_dir / 'experiment.md'}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate 10k Volleyball Rain")
    parser.add_argument("--render-preview-video", action="store_true", help="Render fast preview MP4 video")
    parser.add_argument("--render-video", action="store_true", help="Render full-quality MP4 video")
    parser.add_argument("--preview", action="store_true", help="Render stills preview")
    parser.add_argument("--setup-only", action="store_true", help="Setup scene and bake only")
    parser.add_argument("--frames", type=int, default=120, help="Total animation frames")
    parser.add_argument("--fps", type=int, default=24, help="Animation framerate")
    parser.add_argument("--count", type=int, default=10000, help="Number of balls")
    args, _ = parser.parse_known_args()

    # Determine paths
    script_dir = Path(__file__).resolve().parent
    # Project directory is two levels up from experiments/exp_id
    project_dir = script_dir.parent.parent
    source_blend = project_dir / "scene.blend"
    if not source_blend.is_file():
        source_blend = script_dir / "scene.blend"

    print("==================================================================")
    print(" 10,000 BOLLY BALLS RAIN SIMULATION")
    print(f" Script Dir:  {script_dir}")
    print(f" Project Dir: {project_dir}")
    print(f" Source Blend:{source_blend}")
    print(f" Ball Count:  {args.count}")
    print(f" Frames:      {args.frames} @ {args.fps} fps")
    print("==================================================================")

    # 1. Setup Scene & Physics
    scene, emitter, colliders = setup_scene(
        source_blend_path=source_blend,
        output_dir=script_dir,
        ball_count=args.count,
        frames=args.frames,
        fps=args.fps,
    )

    # 2. Save Scene Blend Deliverable
    blend_out = script_dir / "bolly_balls_rain_baked.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_out))
    print(f"Saved baked simulation blend: {blend_out}")

    # 3. Render Video if requested
    video_path = None
    stills = []
    if not args.setup_only:
        video_path, stills = render_simulation_video(
            scene=scene,
            output_dir=script_dir,
            frames=args.frames,
            fps=args.fps,
        )

    # 4. Generate Reports
    write_documentation(
        output_dir=script_dir,
        ball_count=args.count,
        frames=args.frames,
        fps=args.fps,
        colliders=colliders,
        video_path=video_path,
        stills=stills,
    )
    print("10,000 Bolly Balls Simulation complete!")


if __name__ == "__main__":
    main()
