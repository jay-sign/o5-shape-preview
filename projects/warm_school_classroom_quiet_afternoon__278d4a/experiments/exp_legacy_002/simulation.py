r"""Build a physically driven classroom roll from scene.blend.

Safe default: set up animation and save classroom_spin.blend without rendering.
Use --preview for five review stills or --render-video to explicitly render.
Cycles uses an available GPU when the Blender build supports it.

In a notebook, after placing this script beside scene.blend:
  import make_classroom_spin as film
  film.run("setup")         # build and bake physics; no render
  film.run("preview")       # five review stills
  film.run("render-video")  # explicit final render

The source scene is never overwritten. The camera stays in its original world
transform; the room shell rotates around its lengthwise axis while furniture
and loose classroom objects are simulated as rigid bodies under gravity.
"""

from __future__ import annotations

import argparse
import math
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import bpy
from mathutils import Matrix, Vector


PROJECT = Path(__file__).resolve().parent
SOURCE_BLEND = PROJECT / "scene.blend"
OUTPUT_BLEND = PROJECT / "classroom_spin.blend"
OUTPUT_VIDEO = PROJECT / "classroom_spin.mp4"
OUTPUT_PREVIEW_VIDEO = PROJECT / "classroom_spin_preview.mp4"
RENDER_DIR = PROJECT / "classroom_spin_render_frames"
REVIEW_DIR = PROJECT / "classroom_spin_review_frames"
PREVIEW_RENDER_DIR = PROJECT / "classroom_spin_preview_frames"
FRAME_START = 1
FRAME_END = 600  # 25 seconds at 24 fps, including the settling tail
FPS = 24
PIVOT = Vector((0.0, 0.0, 1.60))
ROOM_TURNS = 3
SPIN_ACCEL_START = 36
SPIN_ACCEL_END = 108
SPIN_DECEL_START = 504
SPIN_STOP = 576
SHOT_START_FRAME = SPIN_ACCEL_START - 1  # open from the baked, settled pose
REVIEW_FRAMES = (SHOT_START_FRAME, SPIN_ACCEL_END, 300, SPIN_DECEL_START, FRAME_END)


def log(message: str) -> None:
    print(f"[classroom-spin] {message}", flush=True)


def collection_objects(name: str):
    collection = bpy.data.collections.get(name)
    if collection is None:
        raise RuntimeError(f"Expected collection {name!r} in {SOURCE_BLEND.name}")
    return list(collection.objects)


def select_only(objects, active=None) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    valid = [obj for obj in objects if obj and obj.name in bpy.context.view_layer.objects]
    for obj in valid:
        obj.select_set(True)
    if active is None and valid:
        active = valid[0]
    if active is not None:
        bpy.context.view_layer.objects.active = active


def bounds_for(objects):
    points = []
    for obj in objects:
        if obj.type != "MESH":
            continue
        matrix = obj.matrix_world
        points.extend(matrix @ Vector(corner) for corner in obj.bound_box)
    if not points:
        raise RuntimeError("Could not determine bounds for an assembly")
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return (low + high) * 0.5, high - low


def matrix_delta(a, b):
    return max(abs(a[row][col] - b[row][col]) for row in range(4) for col in range(4))


def join_meshes(objects, active, name, origin=None):
    meshes = [obj for obj in objects if obj.type == "MESH"]
    if not meshes:
        raise RuntimeError(f"No mesh objects found for {name}")
    log(f"preparing {name}: {len(meshes)} mesh parts")
    active_name = active.name
    select_only(meshes, active)
    # Convert applies each component's modifiers before joining, preserving the
    # rendered bevels and final mesh detail in the combined object.
    bpy.ops.object.convert(target="MESH")
    log(f"converted {name}")
    active = bpy.data.objects.get(active_name)
    selected = [obj for obj in bpy.context.selected_objects if obj.type == "MESH"]
    if active not in selected:
        selected.append(active)
        select_only(selected, active)
    bpy.ops.object.join()
    log(f"joined {name}")
    joined = bpy.context.view_layer.objects.active
    joined.name = name
    joined.data.name = name + "_Mesh"
    if origin is not None:
        old_cursor = bpy.context.scene.cursor.location.copy()
        bpy.context.scene.cursor.location = origin
        select_only([joined], joined)
        bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
        bpy.context.scene.cursor.location = old_cursor
    return joined


def parent_keep_world(obj, parent):
    # Parenting immediately after creating an object can read stale evaluated
    # matrices. Store an explicit inverse of the evaluated parent matrix so
    # children keep their authored world transform and then follow the body.
    bpy.context.view_layer.update()
    world = obj.matrix_world.copy()
    parent_world = parent.matrix_world.copy()
    obj.parent = parent
    obj.matrix_parent_inverse = parent_world.inverted_safe()
    obj.matrix_world = world
    bpy.context.view_layer.update()


def add_rigid_bodies(objects, kind):
    objects = [obj for obj in objects if obj and obj.type == "MESH" and obj.rigid_body is None]
    if not objects:
        return
    select_only(objects, objects[0])
    bpy.ops.rigidbody.objects_add(type=kind)
    bpy.ops.object.select_all(action="DESELECT")


def body_settings(obj, *, mass=None, friction=0.65, bounce=0.03, margin=0.003,
                  linear_damping=0.08, angular_damping=0.14, shape=None):
    body = obj.rigid_body
    if body is None:
        raise RuntimeError(f"Rigid body was not created for {obj.name}")
    if mass is not None:
        body.mass = mass
    body.friction = friction
    body.restitution = bounce
    body.linear_damping = linear_damping
    body.angular_damping = angular_damping
    body.use_margin = True
    body.collision_margin = margin
    if shape is not None:
        body.collision_shape = shape


def mass_for_prop(obj):
    # The shelf-unit prefix previously made even bankers' boxes and maps read
    # as "books". Classify the actual item label so its mass matches its type.
    name = re.sub(r"^bookshelf_unit_\d+_", "", obj.name.lower())
    if name.startswith("dust_collider_"):
        return 0.001
    if "bag" in name:
        return 1.65
    if "bottle" in name or "flask" in name:
        return 0.65
    if "binder" in name:
        volume = max(0.00002, float(obj.dimensions.x * obj.dimensions.y * obj.dimensions.z))
        return min(1.6, max(0.35, volume * 185.0))
    if "book" in name or "notebook" in name or "sketchbook" in name:
        volume = max(0.00002, float(obj.dimensions.x * obj.dimensions.y * obj.dimensions.z))
        return min(1.4, max(0.18, volume * 300.0))
    if "stack" in name:
        volume = max(0.00002, float(obj.dimensions.x * obj.dimensions.y * obj.dimensions.z))
        return min(0.8, max(0.12, volume * 240.0))
    if "box" in name:
        return 0.85
    if "pencil" in name:
        return 0.009
    if "ruler" in name:
        return 0.045
    if "chalk" in name:
        return 0.012
    if "eraser" in name:
        return 0.025
    if "origami" in name:
        return 0.003
    if "towel" in name:
        return 0.16
    if "knife" in name:
        return 0.12
    if "map" in name:
        return 0.22
    volume = max(0.00002, float(obj.dimensions.x * obj.dimensions.y * obj.dimensions.z))
    return min(3.0, max(0.05, volume * 400.0))


def is_shelf_structure(name):
    match = re.match(r"^Bookshelf_Unit_\d+_(.+)$", name)
    if not match:
        return False
    part = match.group(1)
    return part in {"Back", "Bot", "Top", "SideL", "SideR"} or part.startswith("Shelf_")


def prepare_bookshelf_physics(scene, structural_parts):
    """Make each right-wall bookcase a free-standing, jointed rigid assembly.

    The authored shelf panels overlap at their wood joints. Separate hidden
    colliders are trimmed to meet edge-to-edge, while the rendered panels stay
    parented to them. This avoids starting the solver with interpenetrating
    active bodies and leaves the shelf openings clear for loose books.
    """
    by_unit = {}
    for obj in structural_parts:
        match = re.match(r"^Bookshelf_Unit_(\d+)_(.+)$", obj.name)
        if match:
            by_unit.setdefault(int(match.group(1)), []).append((obj, match.group(2)))

    bodies = []
    body_settings_by_name = {}
    constraint_specs = []
    expected_labels = {"Back", "Bot", "Top", "SideL", "SideR",
                       "Shelf_0", "Shelf_1", "Shelf_2"}
    for unit_index, entries in sorted(by_unit.items()):
        entries_by_label = {label: obj for obj, label in entries}
        missing = expected_labels.difference(entries_by_label)
        if missing:
            log(f"Bookshelf unit {unit_index} is missing panels {sorted(missing)}; simulating available parts")
        center, _dimensions = bounds_for([obj for obj, _label in entries])
        core = create_box_object(
            scene, f"Bookshelf_Unit_{unit_index}_Physics_Core", center,
            (0.06, 0.06, 0.06), hide_render=True,
        )
        core.display_type = "WIRE"
        bodies.append(core)
        body_settings_by_name[core.name] = {
            "mass": 0.15, "friction": 0.60, "bounce": 0.0,
            "margin": 0.0004, "linear_damping": 0.035,
            "angular_damping": 0.07, "shape": "BOX",
        }

        for visible, label in entries:
            panel_center, panel_size = bounds_for([visible])
            panel_size = Vector(panel_size)

            # The source panels overlap at rear, side, and shelf joints. Trim
            # only their physics proxies so contacts are stable but the visible
            # wood still closes the seams.
            if label in {"SideL", "SideR"}:
                panel_center.x -= 0.0125
                panel_size.x = max(0.02, panel_size.x - 0.025)
                panel_center.y += 0.0025 if label == "SideL" else -0.0025
                panel_size.y = max(0.01, panel_size.y - 0.005)
            elif label in {"Bot", "Top"}:
                panel_center.x -= 0.0125
                panel_size.x = max(0.02, panel_size.x - 0.025)
                panel_size.y = max(0.02, panel_size.y - 0.06)
            elif label.startswith("Shelf_"):
                panel_center.x -= 0.0075
                panel_size.x = max(0.02, panel_size.x - 0.015)
                panel_size.y = max(0.02, panel_size.y - 0.01)

            collider = create_box_object(
                scene, f"Bookshelf_Unit_{unit_index}_Collider_{label}",
                panel_center, tuple(panel_size), hide_render=True,
            )
            collider.display_type = "WIRE"
            parent_keep_world(visible, collider)
            bodies.append(collider)

            mass_by_label = {
                "Back": 7.0, "Bot": 3.0, "Top": 2.5,
                "SideL": 4.5, "SideR": 4.5,
            }
            panel_mass = mass_by_label.get(label, 2.0)
            body_settings_by_name[collider.name] = {
                "mass": panel_mass, "friction": 0.62, "bounce": 0.0,
                "margin": 0.00035, "linear_damping": 0.035,
                "angular_damping": 0.07, "shape": "BOX",
            }
            constraint_specs.append({
                "label": f"Bookshelf_Unit_{unit_index}_{label}",
                "root": core, "body": collider,
                "location": panel_center.copy(),
            })

        log(f"prepared free-standing bookshelf unit {unit_index}: {len(entries)} active panels and loose contents")
    return {
        "assembly_count": len(by_unit),
        "bodies": bodies,
        "body_settings": body_settings_by_name,
        "constraint_specs": constraint_specs,
    }


def is_dynamic_prop(obj):
    name = obj.name
    if name.startswith("Bookshelf_Unit_"):
        return not is_shelf_structure(name)
    prefixes = ("Hero_", "Context_", "P1_", "P2_", "P3_", "Chalk_", "Broom_", "Dustpan", "Podium_")
    return name.startswith(prefixes)


def separate_dust_motes():
    """Turn the authored dust cluster into tiny independent physical motes."""
    source = bpy.data.objects.get("Dust_Motes")
    if source is None or source.type != "MESH" or source.rigid_body:
        return []
    select_only([source], source)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.separate(type="LOOSE")
    bpy.ops.object.mode_set(mode="OBJECT")
    motes = [obj for obj in bpy.context.selected_objects if obj.type == "MESH"]
    if motes:
        select_only(motes, motes[0])
        bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="MEDIAN")
        bpy.ops.object.select_all(action="DESELECT")
    return motes


def create_dust_collision_bodies(scene, dust_motes):
    """Give visible dust flecks same-scale hidden colliders, not oversized obstacles."""
    colliders = []
    faces = (
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    )
    for index, mote in enumerate(dust_motes):
        diameter = max(0.003, max(mote.dimensions) * 1.05)
        half = diameter / 2
        vertices = [
            (-half, -half, -half), (half, -half, -half), (half, half, -half), (-half, half, -half),
            (-half, -half, half), (half, -half, half), (half, half, half), (-half, half, half),
        ]
        world = mote.matrix_world.copy()
        mesh = bpy.data.meshes.new(f"DUST_COLLIDER_{index:03d}_Mesh")
        mesh.from_pydata(vertices, [], faces)
        mesh.update()
        collider = bpy.data.objects.new(f"Dust_Collider_{index:03d}", mesh)
        scene.collection.objects.link(collider)
        collider.location = world.translation
        collider.hide_render = True
        collider.display_type = "WIRE"
        bpy.context.view_layer.update()
        parent_keep_world(mote, collider)
        colliders.append(collider)
    log(f"created {len(colliders)} hidden colliders scaled to the visible dust flecks")
    return colliders


def merge_attached_prop_parts():
    """Keep authored multipart rigid props together where pieces are bonded."""
    attached_groups = (
        ("Chalk_Eraser_1", "Chalk_Eraser_1_Felt"),
        ("Chalk_Eraser_2", "Chalk_Eraser_2_Felt"),
        ("Broom_Pole", "Broom_Bristles"),
        ("Hero_Water_Bottle", "Hero_Bottle_Cap"),
    )
    merged = []
    for names in attached_groups:
        parts = [bpy.data.objects.get(name) for name in names]
        parts = [obj for obj in parts if obj is not None and obj.type == "MESH"]
        if len(parts) < 2:
            continue
        center, _ = bounds_for(parts)
        primary = next((obj for obj in parts if obj.name == names[0]), parts[0])
        joined = join_meshes(parts, primary, primary.name, center)
        merged.append(joined)
        log(f"joined attached prop parts: {', '.join(names)}")
    return merged


def furniture_groups(objects):
    groups = {}
    pattern = re.compile(r"^(Desk_R\d+_C\d+|Chair_R\d+_C\d+)_")
    for obj in objects:
        match = pattern.match(obj.name)
        if match and obj.type == "MESH":
            groups.setdefault(match.group(1), []).append(obj)
    return groups


def create_root(scene):
    root = bpy.data.objects.new("ROOM_SPIN_ROOT", None)
    root.empty_display_type = "CIRCLE"
    root.empty_display_size = 0.65
    scene.collection.objects.link(root)
    root.location = PIVOT
    root.rotation_mode = "XYZ"
    return root


def add_room_boundary_colliders(scene, root):
    """Add invisible box colliders inside the thin authored room shell."""
    floor = bpy.data.objects.get("Floor_Parquet")
    ceiling = bpy.data.objects.get("Ceiling_Acoustic")
    if floor is None or ceiling is None:
        raise RuntimeError("Expected floor and ceiling meshes for the room collider cage")
    floor_center, floor_size = bounds_for([floor])
    ceiling_center, ceiling_size = bounds_for([ceiling])
    x_min, x_max = floor_center.x - floor_size.x / 2, floor_center.x + floor_size.x / 2
    y_min, y_max = floor_center.y - floor_size.y / 2, floor_center.y + floor_size.y / 2
    floor_top = floor_center.z + floor_size.z / 2
    ceiling_bottom = ceiling_center.z - ceiling_size.z / 2
    thickness = 0.10
    interior_height = ceiling_bottom - floor_top
    center_z = (floor_top + ceiling_bottom) / 2
    boxes = (
        ("Floor", (floor_size.x, floor_size.y, thickness),
         (floor_center.x, floor_center.y, floor_top - thickness / 2)),
        ("Ceiling", (floor_size.x, floor_size.y, thickness),
         (floor_center.x, floor_center.y, ceiling_bottom + thickness / 2)),
        ("West_Wall", (thickness, floor_size.y, interior_height),
         (x_min - thickness / 2, floor_center.y, center_z)),
        ("East_Wall", (thickness, floor_size.y, interior_height),
         (x_max + thickness / 2, floor_center.y, center_z)),
        ("Back_Wall", (floor_size.x, thickness, interior_height),
         (floor_center.x, y_min - thickness / 2, center_z)),
        ("Front_Wall", (floor_size.x, thickness, interior_height),
         (floor_center.x, y_max + thickness / 2, center_z)),
    )
    colliders = []
    for label, size, location in boxes:
        hx, hy, hz = (component / 2 for component in size)
        vertices = [
            (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
            (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz),
        ]
        faces = (
            (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
            (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
        )
        mesh = bpy.data.meshes.new(f"ROOM_COLLIDER_{label}_Mesh")
        mesh.from_pydata(vertices, [], faces)
        mesh.update()
        obj = bpy.data.objects.new(f"ROOM_COLLIDER_{label}", mesh)
        scene.collection.objects.link(obj)
        obj.hide_render = True
        obj.display_type = "WIRE"
        # Set the transform in root-local space directly. A just-created
        # object's matrix_world may still be stale until the depsgraph updates.
        obj.parent = root
        obj.matrix_parent_inverse.identity()
        obj.location = Vector(location) - root.location
        colliders.append(obj)
    add_rigid_bodies(colliders, "PASSIVE")
    for obj in colliders:
        body_settings(obj, friction=0.72, bounce=0.0, margin=0.001,
                      linear_damping=0.0, angular_damping=0.0, shape="BOX")
        obj.rigid_body.kinematic = True
    log("added six hidden box colliders for the rotating room's interior boundaries")
    return colliders


BOARD_BODY_PARTS = (
    "Blackboard_Slate", "Blackboard_Frame_Top", "Blackboard_Frame_Left",
    "Blackboard_Frame_Right",
)
BOARD_SUPPORT_PARTS = ("Blackboard_Chalk_Tray", "Blackboard_Chalk_Lip")

# Impulse thresholds model weak wall fasteners. They break from collisions or
# unusually large impulses; no fixture is released on a predetermined frame.
WALL_FIXTURE_GROUPS = (
    # These are impulse limits for the complete fixture mount. The old values
    # were below the objects' own gravity load, so they detached at frame 1.
    # Thresholds sit above the static gravity reaction, then release under
    # the stronger sustained loads and collisions during the roll.
    ("Clock", ("Analog_Wall_Clock", "Clock_Bezel"), 0.65, 0.90),
    ("Poster_Egao", ("Frame_Egao", "Poster_Egao"), 0.55, 0.75),
    ("Poster_Countdown", ("Poster_Countdown",), 0.35, 0.55),
    ("Poster_Duty", ("Poster_Duty",), 0.35, 0.55),
    ("Poster_Art_1", ("Poster_Art_1",), 0.35, 0.55),
    ("Poster_Art_2", ("Poster_Art_2",), 0.35, 0.55),
    ("Poster_Art_3", ("Poster_Art_3",), 0.35, 0.55),
)


def wall_fixture_part_names():
    return set(BOARD_BODY_PARTS + BOARD_SUPPORT_PARTS) | {
        part for _label, parts, _mass, _threshold in WALL_FIXTURE_GROUPS for part in parts
    }


def parent_local_to_root(obj, root, world_location):
    obj.parent = root
    obj.matrix_parent_inverse.identity()
    obj.location = Vector(world_location) - root.location


def create_box_object(scene, name, center, size, *, material=None, hide_render=False, parent=None):
    hx, hy, hz = (float(component) / 2 for component in size)
    vertices = [
        (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
        (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz),
    ]
    faces = (
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    )
    mesh = bpy.data.meshes.new(name + "_Mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    if material is not None:
        mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.hide_render = hide_render
    if parent is not None:
        parent_local_to_root(obj, parent, center)
    else:
        obj.location = center
    return obj


def prepare_unmounted_board(scene):
    """Build a slate-sized collider that clears the frame and tray lip."""
    parts = [bpy.data.objects.get(name) for name in BOARD_BODY_PARTS]
    parts = [obj for obj in parts if obj is not None and obj.type == "MESH"]
    if not parts:
        return None
    slate = bpy.data.objects.get("Blackboard_Slate")
    if slate is None:
        raise RuntimeError("Expected Blackboard_Slate for the board collision body")
    slate_center, slate_size = bounds_for([slate])
    center, _ = bounds_for(parts)
    visual = join_meshes(parts, parts[0], "WallFixture_Visual__Board", center)
    # The authored rails penetrate the wall and tray by a few millimeters.
    # Correct the visible assembly by that small amount before deriving its
    # collider, so Bullet starts in contact instead of separating overlaps.
    visual.location.y -= 0.007
    visual.location.z += 0.002
    bpy.context.view_layer.update()
    # A hull around the full frame fills the empty space around the slate and
    # intersects the chalk lip. Use the actual slate dimensions, aligned with
    # the wall face; the frame remains visible and follows this physical body.
    wall = bpy.data.objects.get("Wall_Front_Upper")
    if wall is None:
        raise RuntimeError("Expected Wall_Front_Upper to place the board collider")
    wall_center, wall_size = bounds_for([wall])
    wall_inner_y = wall_center.y - wall_size.y * 0.5
    body_center = Vector((slate_center.x, wall_inner_y - slate_size.y * 0.5 - 0.0025,
                          slate_center.z + 0.002))
    body = create_box_object(scene, "WallFixture_Body__Board", body_center,
                             tuple(slate_size), hide_render=True)
    bpy.context.view_layer.update()
    parent_keep_world(visual, body)
    log("prepared unmounted Blackboard with a slate-sized collider resting on wall/tray contacts")
    return {"label": "Board", "body": body, "mass": 12.0, "anchors": []}


def prepare_wall_fixtures(scene, root):
    """Create wall-mounted decor with physical, impulse-breakable fasteners."""
    fixtures = []
    for label, names, mass, breaking_threshold in WALL_FIXTURE_GROUPS:
        parts = [bpy.data.objects.get(name) for name in names]
        parts = [obj for obj in parts if obj is not None and obj.type == "MESH"]
        if not parts:
            continue
        center, _ = bounds_for(parts)
        visual_name = f"WallFixture_Visual__{label}"
        if len(parts) == 1:
            visual = parts[0]
            visual.name = visual_name
            visual.data.name = visual_name + "_Mesh"
        else:
            visual = join_meshes(parts, parts[0], visual_name, center)
        center, dimensions = bounds_for([visual])
        body_size = (
            max(0.025, dimensions.x),
            max(0.035, dimensions.y),
            max(0.025, dimensions.z),
        )
        body = create_box_object(scene, f"WallFixture_Body__{label}", center, body_size, hide_render=True)
        bpy.context.view_layer.update()
        parent_keep_world(visual, body)
        # A single fixed mount represents the combined fastener group. Two
        # coincident FIXED constraints overconstrained the same rigid pair and
        # caused solver jitter at startup.
        anchor_point = center + Vector((0.0, 0.035, dimensions.z * 0.30))
        anchors = [create_box_object(
            scene, f"WallFixture_Anchor__{label}", anchor_point,
            (0.06, 0.025, 0.06), hide_render=True, parent=root,
        )]
        fixtures.append({
            "label": label,
            "body": body,
            "anchors": anchors,
            "anchor_points": [anchor_point],
            "center": center.copy(),
            "mass": mass,
            "breaking_threshold": breaking_threshold,
            "constraint_type": "FIXED",
        })
        log(f"prepared breakable wall mount: {label} ({len(anchors)} fasteners)")
    return fixtures


def correct_initial_prop_contacts(dynamic_props):
    """Resolve authored intersections before Bullet initializes the scene."""
    by_name = {obj.name: obj for obj in dynamic_props}
    changed = []

    # Chalk erasers were embedded in the tray's raised front lip. Place them
    # on the clear tray surface, behind the lip, with their bottoms at contact.
    tray = bpy.data.objects.get("Blackboard_Chalk_Tray")
    lip = bpy.data.objects.get("Blackboard_Chalk_Lip")
    if tray is not None and lip is not None:
        _tray_center, tray_size = bounds_for([tray])
        _lip_center, _lip_size = bounds_for([lip])
        tray_top = _tray_center.z + tray_size.z * 0.5
        lip_front = _lip_center.y + _lip_size.y * 0.5
        for name in ("Chalk_Eraser_1", "Chalk_Eraser_2"):
            obj = by_name.get(name)
            if obj is None:
                continue
            # The tray's usable gap between the raised lip and slate is only
            # about 34 mm. Rest each eraser on its narrow side to fit there.
            obj.rotation_euler.x = math.pi / 2
            if name == "Chalk_Eraser_2":
                obj.rotation_euler.z = 0.0
            bpy.context.view_layer.update()
            eraser_center, eraser_size = bounds_for([obj])
            target_y = lip_front + eraser_size.y * 0.5 + 0.002
            target_z = tray_top + eraser_size.z * 0.5 + 0.0008
            obj.location.y += target_y - eraser_center.y
            obj.location.z += target_z - eraser_center.z
            changed.append(name)

    # This duffel intersected a desk leg and chair glide while lying on the
    # floor. Slide it into the neighboring clear aisle space.
    duffel = by_name.get("P1_Sports_Duffel")
    if duffel is not None:
        duffel.location.x -= 0.22
        changed.append(duffel.name)

    # The broom started through the locker carcass. Lean it just in front of
    # the open locker; move the pan into the unobstructed bottom compartment.
    broom = by_name.get("Broom_Pole")
    if broom is not None:
        broom.location.y = 3.68
        _center, size = bounds_for([broom])
        low_z = _center.z - size.z * 0.5
        broom.location.z -= low_z
        changed.append(broom.name)
    pan = by_name.get("Dustpan_Pan")
    if pan is not None:
        pan.location.x = -2.85
        pan.location.y = 4.23
        changed.append(pan.name)

    # Each rolled map intersected a box on the same shelf. Rest it across the
    # tops of the boxes; this gives the cylinder real support and free motion.
    for index in range(3):
        box = by_name.get(f"Bookshelf_Unit_{index}_BankersBox_2")
        rolled_map = by_name.get(f"Bookshelf_Unit_{index}_RolledMap")
        if box is None or rolled_map is None:
            continue
        box_center, box_size = bounds_for([box])
        map_center, map_size = bounds_for([rolled_map])
        rolled_map.location.x = box_center.x
        rolled_map.location.y = box_center.y
        rolled_map.location.z = box_center.z + box_size.z * 0.5 + map_size.z * 0.5 + 0.006
        changed.append(rolled_map.name)

    # This bag was floating 26 cm above the floor and wedged between the desk
    # legs. Place it on the floor beside the desk instead of letting gravity
    # drop it through the furniture at frame 1.
    school_bag = by_name.get("Hero_School_Bag")
    if school_bag is not None:
        school_bag.location.x = 0.05
        _center, size = bounds_for([school_bag])
        school_bag.location.z -= _center.z - size.z * 0.5 - 0.0015
        changed.append(school_bag.name)

    # A bottle and desktop computer shared the same tabletop volume.
    context_bottle = by_name.get("Context_Bottle_4_0")
    if context_bottle is not None:
        context_bottle.location.x += 0.06
        changed.append(context_bottle.name)
    context_bottle = by_name.get("Context_Bottle_2_3")
    if context_bottle is not None:
        context_bottle.location.x += 0.03
        changed.append(context_bottle.name)

    # Several smaller bags were authored half through desk legs. Settle each
    # onto the floor on the aisle side of its desk, clear of the leg envelope.
    for obj in dynamic_props:
        match = re.match(r"^Context_Bag_(\d+)_(\d+)$", obj.name)
        if not match:
            continue
        row, column = match.groups()
        desk = bpy.data.objects.get(f"Desk_R{row}_C{column}_Top")
        if desk is None:
            continue
        desk_center, desk_size = bounds_for([desk])
        bag_center, bag_size = bounds_for([obj])
        side = -1.0 if bag_center.x < desk_center.x else 1.0
        obj.location.x = desk_center.x + side * (
            desk_size.x * 0.5 + bag_size.x * 0.5 + 0.02
        )
        obj.location.z += 0.003 - (bag_center.z - bag_size.z * 0.5)
        changed.append(obj.name)

    if changed:
        bpy.context.view_layer.update()
        log("corrected initial support/intersection contacts: " + ", ".join(changed))


def open_locker_front(locker):
    """Remove the front face so a swinging door reveals the cabinet interior."""
    old_mesh = locker.data
    vertices = [tuple(vertex.co) for vertex in old_mesh.vertices]
    kept_faces = [(tuple(poly.vertices), poly.material_index)
                  for poly in old_mesh.polygons if poly.normal.y > -0.9]
    new_mesh = bpy.data.meshes.new("Utility_Locker_Open_Carcass_Mesh")
    new_mesh.from_pydata(vertices, [], [face for face, _material_index in kept_faces])
    for material in old_mesh.materials:
        new_mesh.materials.append(material)
    new_mesh.update()
    for poly, (_face, material_index) in zip(new_mesh.polygons, kept_faces):
        poly.material_index = material_index
    locker.data = new_mesh


def prepare_locker_door(scene, root):
    """Face the locker into the aisle so the room roll loads its hinged door."""
    locker = bpy.data.objects.get("Utility_Locker")
    if locker is None:
        return None
    original_center, _dimensions = bounds_for([locker])
    # The aisle-facing door is perpendicular to the room's roll axis. Gravity
    # can then create real hinge torque as the room tips, instead of acting only
    # in the closed door's plane.
    turn = (Matrix.Translation(original_center)
            @ Matrix.Rotation(math.pi / 2, 4, "Z")
            @ Matrix.Translation(-original_center))
    locker.matrix_world = turn @ locker.matrix_world
    detail_names = ("Locker_Handle", "Locker_Louver_0", "Locker_Louver_1",
                    "Locker_Louver_2", "Locker_Louver_3")
    for name in detail_names:
        detail = bpy.data.objects.get(name)
        if detail is not None:
            detail.matrix_world = turn @ detail.matrix_world
    bpy.context.view_layer.update()
    open_locker_front(locker)
    center, dimensions = bounds_for([locker])
    dx, dy, dz = (float(value) for value in dimensions)
    panel_thickness = 0.018
    half_t = panel_thickness * 0.5

    # A convex hull for the cabinet would fill its open interior. Use a
    # non-colliding mass core, with active panel colliders fixed around it.
    core = create_box_object(
        scene, "Utility_Locker_Core", center, (0.055, 0.055, 0.055),
        hide_render=True,
    )
    core.display_type = "WIRE"
    parent_keep_world(locker, core)

    # Make the rigid cabinet shell from panels that meet edge-to-edge. Earlier
    # versions let the side, back, top, and bottom colliders overlap by up to a
    # centimetre. Bullet then tried to separate those interpenetrating active
    # bodies during the stationary lead-in, which kicked the books and released
    # the door catch before the room moved.
    interior_height = dz - 2 * panel_thickness
    interior_depth = dy - 2 * panel_thickness
    front_to_back = dx - panel_thickness
    side_x = center.x + half_t
    panel_specs = [
        ("Left", (side_x, center.y - dy * 0.5 + half_t, center.z),
         (front_to_back, panel_thickness, interior_height)),
        ("Right", (side_x, center.y + dy * 0.5 - half_t, center.z),
         (front_to_back, panel_thickness, interior_height)),
        ("Back", (center.x - dx * 0.5 + half_t, center.y, center.z),
         (panel_thickness, interior_depth, interior_height)),
        ("Bottom", (side_x, center.y, center.z - dz * 0.5 + half_t),
         (front_to_back, interior_depth, panel_thickness)),
        ("Top", (side_x, center.y, center.z + dz * 0.5 - half_t),
         (front_to_back, interior_depth, panel_thickness)),
    ]
    shelf_heights = (center.z - 0.25, center.z + 0.28)
    panel_specs.extend(
        (f"Shelf_{index}", (side_x, center.y, shelf_z),
         (front_to_back, interior_depth, panel_thickness))
        for index, shelf_z in enumerate(shelf_heights)
    )

    panels = []
    body_settings_by_name = {
        core.name: {"mass": 12.2, "friction": 0.55, "bounce": 0.0,
                    "margin": 0.0005, "linear_damping": 0.035,
                    "angular_damping": 0.075, "shape": "BOX"},
    }
    constraint_specs = []
    for label, panel_center, panel_size in panel_specs:
        panel = create_box_object(
            scene, f"Utility_Locker_Collider_{label}", panel_center,
            panel_size, hide_render=True,
        )
        panel.display_type = "WIRE"
        panels.append(panel)
        body_settings_by_name[panel.name] = {
            "mass": 1.8 if label in {"Left", "Right", "Back"} else 0.65,
            "friction": 0.58, "bounce": 0.0, "margin": 0.0004,
            "linear_damping": 0.035, "angular_damping": 0.075,
            "shape": "BOX",
        }
        constraint_specs.append({
            "label": f"Utility_Locker_Core_{label}", "root": core,
            "body": panel, "location": Vector(panel_center),
        })

    # Leave a few millimetres around the door so it cannot start interpenetrating
    # the side-wall colliders at frame 1.
    width = dimensions.y - 2 * panel_thickness - 0.004
    height = dimensions.z - 0.07
    thickness = 0.025
    front_x = center.x + dimensions.x / 2
    hinge = Vector((front_x + thickness / 2,
                    center.y - dimensions.y / 2 + panel_thickness + 0.002,
                    center.z))
    door_center = hinge + Vector((0.0, width / 2, 0.0))
    half_height = height / 2
    vertices = [
        (-thickness / 2, -width / 2, -half_height), (thickness / 2, -width / 2, -half_height),
        (thickness / 2, width / 2, -half_height), (-thickness / 2, width / 2, -half_height),
        (-thickness / 2, -width / 2, half_height), (thickness / 2, -width / 2, half_height),
        (thickness / 2, width / 2, half_height), (-thickness / 2, width / 2, half_height),
    ]
    faces = (
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    )
    mesh = bpy.data.meshes.new("Utility_Locker_Door_Mesh")
    mesh.from_pydata(vertices, [], faces)
    material = bpy.data.materials.get("Mat_Utility_Locker")
    if material is not None:
        mesh.materials.append(material)
    mesh.update()
    door = bpy.data.objects.new("Utility_Locker_Door", mesh)
    scene.collection.objects.link(door)
    door.location = door_center
    door_detail_x = door_center.x + thickness / 2 + 0.012
    for name in detail_names:
        part = bpy.data.objects.get(name)
        if part is None:
            continue
        part_world = part.matrix_world.copy()
        part_world.translation.x = door_detail_x
        part.matrix_world = part_world
        bpy.context.view_layer.update()
        parent_keep_world(part, door)

    interior_mat = bpy.data.materials.get("Mat_Black_Nylon") or material
    back = create_box_object(
        scene, "Utility_Locker_Interior_Back",
        (center.x - dimensions.x / 2 + 0.025, center.y, center.z),
        (0.012, dimensions.y - 0.06, dimensions.z - 0.08),
        material=interior_mat,
    )
    shelves = []
    for index, shelf_z in enumerate(shelf_heights):
        shelves.append(create_box_object(
            scene, f"Utility_Locker_Interior_Shelf_{index}",
            (center.x, center.y, shelf_z),
            (dimensions.x - 0.07, dimensions.y - 0.08, 0.025),
            material=material,
        ))

    # The source locker is empty, so a freely hinged door has little to load it
    # during the slow roll. Add a believable row of loose textbooks on each
    # shelf: they begin supported with clearances, then slide into the door as
    # gravity turns toward the cabinet front. Their impacts, not animation,
    # provide the opening impulse.
    contents = []
    book_material_names = (
        "Mat_Book_Navy", "Mat_Book_Red", "Mat_Book_Green",
        "Mat_Book_Cream", "Mat_Book_Orange", "Mat_Book_Purple",
    )
    label_material = bpy.data.materials.get("Mat_Book_Gold") or material
    book_index = 0
    for shelf_index, shelf_z in enumerate(shelf_heights):
        for slot in range(6):
            depth = 0.270 + 0.009 * ((slot + shelf_index) % 3)
            thickness_y = 0.050 + 0.003 * ((slot + 1) % 2)
            book_height = 0.205 + 0.012 * ((slot + 2 * shelf_index) % 3)
            book_size = (depth, thickness_y, book_height)
            book_center = Vector((
                front_x - 0.025 - depth * 0.5,
                center.y + (slot - 2.5) * 0.066,
                shelf_z + panel_thickness * 0.5 + book_height * 0.5 + 0.002,
            ))
            mat = bpy.data.materials.get(
                book_material_names[(slot + shelf_index * 2) % len(book_material_names)]
            ) or material
            book = create_box_object(
                scene, f"Utility_Locker_Textbook_{book_index:02d}",
                book_center, book_size, material=mat,
            )
            # A small eased edge and spine label make these read as bound books,
            # while their actual rigid-body collision shape stays box-shaped.
            bevel = book.modifiers.new("Bound_Cover_Edges", "BEVEL")
            bevel.width = 0.003
            bevel.segments = 2
            spine_label = create_box_object(
                scene, f"Utility_Locker_Textbook_Spine_{book_index:02d}",
                (book_center.x + depth * 0.5 + 0.001,
                 book_center.y,
                 book_center.z + book_height * 0.15),
                (0.002, min(0.018, thickness_y * 0.45), 0.065),
                material=label_material,
            )
            parent_keep_world(spine_label, book)
            contents.append(book)
            body_settings_by_name[book.name] = {
                "mass": mass_for_prop(book),
                "friction": 0.58, "bounce": 0.003, "margin": 0.00035,
                "linear_damping": 0.06, "angular_damping": 0.11,
                "shape": "BOX",
            }
            book_index += 1
    for fixed_detail in (back, *shelves):
        parent_keep_world(fixed_detail, core)

    hinge_panel = next(panel for panel in panels
                       if panel.name == "Utility_Locker_Collider_Left")
    body_settings_by_name[door.name] = {
        "mass": 4.2, "friction": 0.42, "bounce": 0.008,
        "margin": 0.0005, "linear_damping": 0.025,
        "angular_damping": 0.12, "shape": "BOX",
    }
    upper_hinge = hinge + Vector((0.0, 0.0, 0.67))
    lower_hinge = hinge - Vector((0.0, 0.0, 0.67))
    # Two separated, collinear pivots model the usual upper/lower door hinges
    # and resist the twisting loads from falling books more robustly.
    constraint_specs.extend((
        {
            "label": "Utility_Locker_Door_Hinge_Upper", "root": hinge_panel,
            "body": door, "location": upper_hinge,
            # Blender's hinge angle sign is reversed for this object order.
            # Keep a small inward stop and allow a 126 degree outward swing.
            "constraint_type": "HINGE", "angle_limit": (-0.08, 2.2),
        },
        {
            "label": "Utility_Locker_Door_Hinge_Lower", "root": hinge_panel,
            "body": door, "location": lower_hinge,
            "constraint_type": "HINGE",
        },
    ))

    # A real cabinet catch keeps the door shut during ordinary settling. Model
    # it as a force breakaway at the handle edge; books can release it when the
    # room tips, after which the door is governed only by its hinge and stops.
    latch_point = Vector((door_center.x, hinge.y + width, center.z))
    latch_panel = next(panel for panel in panels
                       if panel.name == "Utility_Locker_Collider_Right")
    latch_fixture = {
        "label": "Utility_Locker_Door_Latch",
        "body": door,
        # Connect the catch directly to the cabinet frame. Parenting a passive
        # rigid body to the simulated core creates a Blender dependency cycle.
        "anchors": [latch_panel],
        "anchor_points": [latch_point],
        "center": center.copy(),
        # A light spring catch should survive the settled lead-in, then yield
        # once the moving room makes the shelf books load the door.
        "breaking_threshold": 12.0,
        "constraint_type": "FIXED",
    }
    cabinet_mass = sum(settings["mass"] for settings in body_settings_by_name.values())
    log(f"prepared utility locker as a free-standing {cabinet_mass:.1f} kg panel assembly with a frame-mounted breakaway catch, twin hinges, and {len(contents)} loose textbooks")
    return {
        "label": "Utility_Locker_Door",
        "body": door,
        "core": core,
        "panels": panels,
        "contents": contents,
        "latch_fixture": latch_fixture,
        "constraint_specs": constraint_specs,
        "body_settings": body_settings_by_name,
        "consumed_names": {"Utility_Locker", "Locker_Handle", "Locker_Louver_0",
                           "Locker_Louver_1", "Locker_Louver_2", "Locker_Louver_3"},
        "fixed_details": [back, *shelves],
    }


def create_loose_book_pages(scene):
    """Add a few independent paper leaves around the already-open hero notebook."""
    notebook = bpy.data.objects.get("Hero_Open_Sketchbook")
    if notebook is None:
        return []
    center, _ = bounds_for([notebook])
    paper = bpy.data.materials.get("Mat_Loose_Paper")
    if paper is None:
        paper = bpy.data.materials.new("Mat_Loose_Paper")
        paper.use_nodes = True
        shader = paper.node_tree.nodes.get("Principled BSDF")
        if shader is not None:
            shader.inputs["Base Color"].default_value = (0.84, 0.80, 0.68, 1.0)
            shader.inputs["Roughness"].default_value = 0.88
    sheets = []
    for index, side in enumerate((-1, 1)):
        for layer in range(2):
            page_center = (
                center.x + side * 0.087,
                center.y + (layer - 0.5) * 0.0005,
                center.z + 0.0001 + layer * 0.00018,
            )
            page = create_box_object(
                scene, f"Paper_Page_{index * 2 + layer + 1:02d}", page_center,
                (0.165, 0.225, 0.00016), material=paper,
            )
            page.rotation_euler.z = (index * 2 + layer - 1.5) * 0.025
            sheets.append(page)
    log(f"added {len(sheets)} loose paper leaves around the open notebook")
    return sheets


def create_fixture_constraints(scene, root, fixtures):
    constraints = []
    for fixture in fixtures:
        anchors = fixture.get("anchors")
        if anchors is None:
            anchor = fixture.get("anchor")
            anchors = [anchor] if anchor is not None else []
        for index, anchor in enumerate(anchors):
            if anchor is None:
                continue
            if fixture.get("anchor_points"):
                location = fixture["anchor_points"][index]
            else:
                location = fixture.get("constraint_location", fixture["center"])
            constraint_obj = bpy.data.objects.new(
                f"Constraint__{fixture['label']}_{index + 1:02d}", None
            )
            scene.collection.objects.link(constraint_obj)
            parent_local_to_root(
                constraint_obj, fixture.get("constraint_parent", root), location
            )
            constraint_obj.rotation_euler = fixture.get("constraint_rotation", (0.0, 0.0, 0.0))
            bpy.context.view_layer.update()
            select_only([constraint_obj], constraint_obj)
            bpy.ops.rigidbody.constraint_add()
            constraint = constraint_obj.rigid_body_constraint
            constraint.type = fixture["constraint_type"]
            constraint.object1 = anchor
            constraint.object2 = fixture["body"]
            constraint.disable_collisions = True
            threshold = fixture.get("breaking_threshold")
            if threshold is not None:
                constraint.use_breaking = True
                constraint.breaking_threshold = threshold
            angle_limit = fixture.get("angle_limit")
            if angle_limit is not None and hasattr(constraint, "use_limit_ang_z"):
                constraint.use_limit_ang_z = True
                constraint.limit_ang_z_lower = angle_limit[0]
                constraint.limit_ang_z_upper = angle_limit[1]
            constraints.append(constraint_obj)
    bpy.ops.object.select_all(action="DESELECT")
    log(f"created {len(constraints)} physical wall/door constraints")
    return constraints


def prepare_furniture_physics(groups):
    """Keep the visible furniture parts separate and join them with rigid joints.

    A single convex hull around a desk fills the gaps between its legs. Giving
    the top, seat, backrest, and legs separate box colliders preserves those
    gaps and lets each piece transmit impacts through fixed joints.
    """
    bodies = []
    body_settings_by_name = {}
    constraint_specs = []

    for group_name, components in sorted(groups.items()):
        prefix = group_name + "_"
        parts = {obj.name[len(prefix):]: obj for obj in components}
        is_desk = group_name.startswith("Desk_")
        root = parts.get("Top" if is_desk else "Seat")
        if root is None:
            log(f"skipping split physics for incomplete furniture group {group_name}")
            continue

        def add_body(obj, mass, friction):
            bodies.append(obj)
            body_settings_by_name[obj.name] = {
                "mass": mass, "friction": friction, "bounce": 0.012,
                "margin": 0.0015, "linear_damping": 0.055,
                "angular_damping": 0.10, "shape": "BOX",
            }

        if is_desk:
            add_body(root, 7.5, 0.60)
            for index in range(4):
                leg = parts.get(f"Leg_{index}")
                if leg is None:
                    continue
                add_body(leg, 1.4, 0.60)
                joint = leg.matrix_world.translation.copy()
                joint.z += leg.dimensions.z * 0.5 - 0.004
                constraint_specs.append({
                    "label": f"{group_name}_Leg_{index}", "root": root,
                    "body": leg, "location": joint,
                })
            for index in range(4):
                foot = parts.get(f"Foot_{index}")
                leg = parts.get(f"Leg_{index}")
                if foot is not None and leg is not None:
                    parent_keep_world(foot, leg)
            for suffix in ("Pencil_Groove", "Basket", "Hook_L", "Hook_R"):
                detail = parts.get(suffix)
                if detail is not None:
                    parent_keep_world(detail, root)
        else:
            # On this asset the taller first two chair supports continue up to
            # the backrest; move that panel into contact with the supports.
            rear_legs = [parts.get("Leg_0"), parts.get("Leg_1")]
            rear_legs = [leg for leg in rear_legs if leg is not None]
            backrest = parts.get("Backrest")
            if rear_legs and backrest is not None:
                backrest.location.y = sum(leg.location.y for leg in rear_legs) / len(rear_legs)
                bpy.context.view_layer.update()

            add_body(root, 1.7, 0.64)
            for index in range(4):
                leg = parts.get(f"Leg_{index}")
                if leg is None:
                    continue
                add_body(leg, 0.60, 0.64)
                joint = leg.matrix_world.translation.copy()
                if index < 2:
                    # The rear supports pass through the seat and extend to
                    # the backrest, so anchor them at the seat joint.
                    joint.z = root.location.z - root.dimensions.z * 0.5
                else:
                    joint.z += leg.dimensions.z * 0.5 - 0.004
                constraint_specs.append({
                    "label": f"{group_name}_Leg_{index}", "root": root,
                    "body": leg, "location": joint,
                })
            if backrest is not None:
                add_body(backrest, 0.65, 0.64)
                for index, leg in enumerate(rear_legs):
                    joint = leg.matrix_world.translation.copy()
                    joint.z = backrest.location.z - backrest.dimensions.z * 0.30
                    constraint_specs.append({
                        "label": f"{group_name}_Backrest_{index}", "root": leg,
                        "body": backrest, "location": joint,
                    })
            for index in range(4):
                glide = parts.get(f"Glide_{index}")
                leg = parts.get(f"Leg_{index}")
                if glide is not None and leg is not None:
                    parent_keep_world(glide, leg)

        # Preserve authored trim, but let it follow a nearby structural body
        # instead of creating paper-thin colliders.
        for detail in components:
            if detail in bodies or detail.parent is not None:
                continue
            target = root
            match = re.search(r"(?:Foot|Glide)_(\d+)$", detail.name)
            if match:
                target = parts.get(f"Leg_{match.group(1)}", root)
            parent_keep_world(detail, target)

    return bodies, body_settings_by_name, constraint_specs


def create_furniture_constraints(scene, constraint_specs):
    """Create body joints at actual furniture, cabinet, hinge, and latch contacts."""
    constraints = []
    for index, spec in enumerate(constraint_specs, start=1):
        constraint_obj = bpy.data.objects.new(f"FurnitureJoint__{spec['label']}", None)
        scene.collection.objects.link(constraint_obj)
        constraint_obj.location = spec["location"]
        # Evaluate the joint object's world transform before the operator
        # captures the two rigid bodies' local constraint frames.
        bpy.context.view_layer.update()
        select_only([constraint_obj], constraint_obj)
        bpy.ops.rigidbody.constraint_add()
        constraint = constraint_obj.rigid_body_constraint
        constraint.type = spec.get("constraint_type", "FIXED")
        constraint.object1 = spec["root"]
        constraint.object2 = spec["body"]
        constraint.disable_collisions = True
        angle_limit = spec.get("angle_limit")
        if angle_limit is not None and hasattr(constraint, "use_limit_ang_z"):
            constraint.use_limit_ang_z = True
            constraint.limit_ang_z_lower = angle_limit[0]
            constraint.limit_ang_z_upper = angle_limit[1]
        breaking_threshold = spec.get("breaking_threshold")
        if breaking_threshold is not None:
            constraint.use_breaking = True
            constraint.breaking_threshold = breaking_threshold
        constraints.append(constraint_obj)
        if index % 50 == 0:
            log(f"created furniture joints {index}/{len(constraint_specs)}")
    bpy.ops.object.select_all(action="DESELECT")
    log(f"created {len(constraints)} structural body joints")
    return constraints


def prepare_podium_physics(dynamic_props, static_props):
    """Build a free-standing lectern from rigidly joined structural pieces."""
    by_name = {obj.name: obj for obj in dynamic_props}
    base = by_name.get("Podium_Base")
    body = by_name.get("Podium_Body")
    top = by_name.get("Podium_Top")
    pot = by_name.get("Podium_Plant_Pot")
    lip = by_name.get("Podium_Top_Lip")
    if base is None or body is None or top is None:
        return {}, []

    if lip is not None:
        parent_keep_world(lip, top)
        dynamic_props.remove(lip)
    if pot is not None:
        for leaf in [obj for obj in static_props if obj.name.startswith("Pothos_Leaf_")]:
            parent_keep_world(leaf, pot)
            static_props.remove(leaf)

    body_settings_by_name = {
        base.name: {"mass": 6.0, "friction": 0.62, "bounce": 0.008,
                    "margin": 0.0015, "linear_damping": 0.06,
                    "angular_damping": 0.12, "shape": "BOX"},
        body.name: {"mass": 18.0, "friction": 0.62, "bounce": 0.008,
                    "margin": 0.0015, "linear_damping": 0.06,
                    "angular_damping": 0.12, "shape": "BOX"},
        top.name: {"mass": 4.0, "friction": 0.62, "bounce": 0.008,
                   "margin": 0.0015, "linear_damping": 0.06,
                   "angular_damping": 0.12, "shape": "BOX"},
    }
    constraint_specs = [
        {"label": "Podium_Base_Body", "root": base, "body": body,
         "location": base.matrix_world.translation + Vector((0.0, 0.0, base.dimensions.z * 0.5))},
        {"label": "Podium_Body_Top", "root": body, "body": top,
         "location": Vector((body.location.x, body.location.y,
                             (body.location.z + body.dimensions.z * 0.5
                              + top.location.z - top.dimensions.z * 0.5) * 0.5))},
    ]
    if pot is not None:
        body_settings_by_name[pot.name] = {
            "mass": 1.1, "friction": 0.62, "bounce": 0.025,
            "margin": 0.001, "linear_damping": 0.035,
            "angular_damping": 0.075, "shape": "CONVEX_HULL",
        }
    log("prepared free-standing podium (base/body/top joints; loose planted pot)")
    return body_settings_by_name, constraint_specs


def animate_room(root, scene):
    # Preserve the original spin direction; objects still respond only through
    # rigid-body contact and gravity while the room turns.
    total_angle = ROOM_TURNS * math.tau
    accel_frames = SPIN_ACCEL_END - SPIN_ACCEL_START
    cruise_frames = SPIN_DECEL_START - SPIN_ACCEL_END
    decel_frames = SPIN_STOP - SPIN_DECEL_START
    effective_frames = cruise_frames + 0.5 * (accel_frames + decel_frames)
    angular_speed = total_angle / effective_frames
    accel_angle = 0.5 * angular_speed * accel_frames
    decel_angle = 0.5 * angular_speed * decel_frames
    keys = [
        (1, 0.0),
        (SPIN_ACCEL_START, 0.0),
        (SPIN_ACCEL_END, accel_angle),
        (SPIN_DECEL_START, total_angle - decel_angle),
        (SPIN_STOP, total_angle),
        (FRAME_END, total_angle),
    ]
    for frame, angle in keys:
        root.rotation_euler = (0.0, angle, 0.0)
        root.keyframe_insert(data_path="rotation_euler", index=1, frame=frame, group="Room Roll")
    action = root.animation_data.action if root.animation_data else None
    curves = list(action.fcurves) if action and hasattr(action, "fcurves") else []
    if action and not curves and root.animation_data.action_slot:
        # Blender 5 stores curves in layered actions rather than action.fcurves.
        slot = root.animation_data.action_slot
        for layer in action.layers:
            for strip in layer.strips:
                channelbag = strip.channelbag(slot)
                if channelbag:
                    curves.extend(channelbag.fcurves)
    curve = next((fc for fc in curves
                  if fc.data_path == "rotation_euler" and fc.array_index == 1), None)
    if curve:
        curve.update()
        points = sorted(curve.keyframe_points, key=lambda point: point.co.x)
        slopes = {
            1: 0.0,
            SPIN_ACCEL_START: 0.0,
            SPIN_ACCEL_END: angular_speed,
            SPIN_DECEL_START: angular_speed,
            SPIN_STOP: 0.0,
            FRAME_END: 0.0,
        }
        for index, point in enumerate(points):
            frame = int(round(point.co.x))
            angle = float(point.co.y)
            slope = slopes[frame]
            previous_gap = (point.co.x - points[index - 1].co.x) if index else (points[1].co.x - point.co.x)
            next_gap = (points[index + 1].co.x - point.co.x) if index + 1 < len(points) else previous_gap
            left_dx = max(1.0, previous_gap / 3.0)
            right_dx = max(1.0, next_gap / 3.0)
            point.handle_left_type = "FREE"
            point.handle_right_type = "FREE"
            point.handle_left = (point.co.x - left_dx, angle - slope * left_dx)
            point.handle_right = (point.co.x + right_dx, angle + slope * right_dx)
            point.interpolation = "BEZIER"
        curve.update()
    else:
        log("Warning: room rotation curve was not found; Blender's default interpolation remains")
    scene.frame_start = FRAME_START
    scene.frame_end = FRAME_END
    scene.render.fps = FPS
    log(f"Room rotation: {ROOM_TURNS} full turns over {SPIN_STOP - SPIN_ACCEL_START} frames, "
        f"then settling through frame {FRAME_END}")


def set_if_available(owner, attribute, value):
    if owner is None or not hasattr(owner, attribute):
        return False
    try:
        setattr(owner, attribute, value)
        return True
    except (TypeError, ValueError, AttributeError):
        return False


def add_subtle_surface_detail():
    """Add restrained roughness variation and fine relief to flat source shaders."""
    wood = {"Mat_Parquet_Birch": (0.27, 0.0008),
            "Mat_Desk_Maple": (0.34, 0.0007),
            "Mat_Chair_Beech": (0.35, 0.0007),
            "Mat_Wainscot_Cedar": (0.43, 0.0008),
            "Mat_Window_Wood": (0.35, 0.0007)}
    metal = {"Mat_Desk_Steel": (0.44, 0.00035)}
    chalkboard = {"Mat_Chalkboard": (0.57, 0.00035)}
    targets = {**wood, **metal, **chalkboard}
    for name, (roughness, bump_distance) in targets.items():
        material = bpy.data.materials.get(name)
        if material is None or not material.use_nodes or material.get("_classroom_microdetail"):
            continue
        nodes = material.node_tree.nodes
        links = material.node_tree.links
        shader = nodes.get("Principled BSDF")
        if shader is None or shader.inputs["Normal"].is_linked:
            continue
        shader.inputs["Roughness"].default_value = roughness
        texcoord = nodes.new("ShaderNodeTexCoord")
        texcoord.label = "Physical-scale surface coordinates"
        noise = nodes.new("ShaderNodeTexNoise")
        noise.label = "Subtle surface variation"
        noise.inputs["Scale"].default_value = 95.0 if name in wood else 180.0
        noise.inputs["Detail"].default_value = 2.2
        noise.inputs["Roughness"].default_value = 0.68
        bump = nodes.new("ShaderNodeBump")
        bump.label = "Fine wear"
        bump.inputs["Strength"].default_value = 0.12 if name in wood else 0.08
        bump.inputs["Distance"].default_value = bump_distance
        links.new(texcoord.outputs["Object"], noise.inputs["Vector"])
        links.new(noise.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], shader.inputs["Normal"])
        # A narrow roughness range avoids a plasticky, perfectly uniform sheen.
        multiply = nodes.new("ShaderNodeMath")
        multiply.operation = "MULTIPLY"
        multiply.inputs[1].default_value = 0.045
        add = nodes.new("ShaderNodeMath")
        add.operation = "ADD"
        add.inputs[1].default_value = roughness - 0.0225
        links.new(noise.outputs["Fac"], multiply.inputs[0])
        links.new(multiply.outputs[0], add.inputs[0])
        links.new(add.outputs[0], shader.inputs["Roughness"])
        material["_classroom_microdetail"] = True


def configure_cycles_gpu(scene):
    """Use a supported non-CPU Cycles device if this Blender exposes one."""
    addon = bpy.context.preferences.addons.get("cycles")
    if addon is None:
        try:
            bpy.ops.preferences.addon_enable(module="cycles")
        except Exception as exc:
            log(f"Could not enable the Cycles add-on: {exc}")
        addon = bpy.context.preferences.addons.get("cycles")
    if addon is None:
        return False
    preferences = addon.preferences
    # Cycles exposes compute_device_type as a dynamic enum. In newer Blender
    # Python builds its static RNA enum_items can be empty even when the GPU
    # backends are available, so ask Cycles for the runtime device types first.
    backend_ids = []
    get_device_types = getattr(preferences, "get_device_types", None)
    if callable(get_device_types):
        try:
            backend_ids = [
                item[0] for item in get_device_types(bpy.context)
                if item and item[0] not in {"NONE", "CPU"}
            ]
        except Exception as exc:
            log(f"Could not query Cycles GPU backends dynamically: {exc}")
    if not backend_ids:
        try:
            backend_ids = list(
                preferences.bl_rna.properties["compute_device_type"].enum_items.keys()
            )
        except Exception:
            backend_ids = []
    for backend in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
        if backend not in backend_ids:
            continue
        try:
            preferences.compute_device_type = backend
            get_devices_for_type = getattr(preferences, "get_devices_for_type", None)
            if callable(get_devices_for_type):
                devices = list(get_devices_for_type(backend))
            elif hasattr(preferences, "refresh_devices"):
                preferences.refresh_devices()
                devices = list(preferences.devices)
            else:
                preferences.get_devices()
                devices = list(preferences.devices)
            gpu_devices = [device for device in devices if device.type != "CPU"]
            if gpu_devices:
                for device in devices:
                    device.use = device in gpu_devices
                scene.cycles.device = "GPU"
                log(f"Cycles GPU: {backend} / {', '.join(device.name for device in gpu_devices)}")
                return True
        except Exception as exc:
            log(f"Cycles backend {backend} unavailable: {exc}")
    scene.cycles.device = "CPU"
    log("No supported Cycles GPU detected; using CPU")
    return False


def setup_render(scene, *, quality="final", prefer_gpu=True):
    preview = quality == "preview"
    add_subtle_surface_detail()
    engine_ids = set(bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items.keys())
    cycles_available = bool(getattr(bpy.app.build_options, "cycles", False))
    if cycles_available:
        try:
            if "cycles" not in bpy.context.preferences.addons:
                bpy.ops.preferences.addon_enable(module="cycles")
            # Blender's Python module can omit CYCLES from the RNA enum until
            # the add-on is enabled, even when the Cycles renderer is built in.
            scene.render.engine = "CYCLES"
        except Exception as exc:
            cycles_available = False
            log(f"Cycles setup failed; selecting EEVEE as fallback: {exc}")
    if cycles_available:
        cycles = scene.cycles
        cycles.samples = 24 if preview else 256
        set_if_available(cycles, "use_denoising", True)
        set_if_available(cycles, "use_adaptive_sampling", True)
        set_if_available(cycles, "adaptive_threshold", 0.01 if preview else 0.002)
        set_if_available(cycles, "denoiser", "OPENIMAGEDENOISE")
        set_if_available(cycles, "denoising_input_passes", "RGB_ALBEDO_NORMAL")
        set_if_available(cycles, "denoising_prefilter", "ACCURATE")
        set_if_available(cycles, "preview_samples", 32)
        set_if_available(cycles, "max_bounces", 10)
        set_if_available(cycles, "diffuse_bounces", 4)
        set_if_available(cycles, "glossy_bounces", 4)
        set_if_available(cycles, "transmission_bounces", 8)
        set_if_available(cycles, "transparent_max_bounces", 8)
        set_if_available(cycles, "volume_bounces", 2)
        if prefer_gpu:
            configure_cycles_gpu(scene)
        else:
            cycles.device = "CPU"
        log(f"Render engine: Cycles, {cycles.samples} samples, denoising")
    else:
        engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engine_ids else "BLENDER_EEVEE"
        scene.render.engine = engine
        eevee = getattr(scene, "eevee", None)
        set_if_available(eevee, "taa_render_samples", 32 if preview else 128)
        set_if_available(eevee, "use_shadows", True)
        set_if_available(eevee, "shadow_pool_size", 2048)
        # Keep the scene's authored golden-hour exposure, sun color, and
        # ray-tracing choice. Enabling EEVEE screen tracing here introduced
        # dark, noisy floor artifacts compared with the artist's intended look.
        log(f"Render engine: {engine}, {32 if preview else 128} temporal samples; source color/light grade preserved")

    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "16" if preview else "8"
    scene.render.film_transparent = False
    scene.render.use_file_extension = True
    scene.render.image_settings.file_format = "PNG"
    # Preview frames during motion use the final shutter behavior; the opening
    # frame is static, so it remains crisp.
    set_if_available(scene.render, "use_motion_blur", True)
    set_if_available(scene.render, "motion_blur_shutter", 0.35)
    scene.view_settings.view_transform = "AgX"
    available_looks = set(scene.view_settings.bl_rna.properties["look"].enum_items.keys())
    if "AgX - Medium High Contrast" in available_looks:
        scene.view_settings.look = "AgX - Medium High Contrast"
    # The source grade is slightly hot in the sunlit window and on the desks.
    # Pull exposure down so those bright surfaces keep visible texture.
    scene.view_settings.exposure = -0.35
    scene.render.fps = FPS


def setup_fast_preview_engine(scene, samples=8):
    """Use Eevee for quick review stills while leaving final settings intact."""
    engine_ids = set(bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items.keys())
    engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engine_ids else "BLENDER_EEVEE"
    scene.render.engine = engine
    eevee = getattr(scene, "eevee", None)
    set_if_available(eevee, "taa_render_samples", samples)
    set_if_available(eevee, "use_shadows", True)
    set_if_available(eevee, "shadow_pool_size", 2048)
    log(f"Review frames: {engine}, {samples} temporal samples")


def build_scene(preview=False):
    if not SOURCE_BLEND.exists():
        raise FileNotFoundError(SOURCE_BLEND)
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE_BLEND))
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.use_gravity = True
    scene.gravity = Vector((0.0, 0.0, -9.81))
    camera = scene.camera
    if camera is None:
        raise RuntimeError("The source blend has no active camera")
    camera_world = camera.matrix_world.copy()
    log(f"Loaded source scene with {len(scene.objects)} objects; camera stays at {tuple(round(v, 3) for v in camera.location)}")

    architecture_objects = collection_objects("ENV_ARCHITECTURE")
    architecture = [obj for obj in architecture_objects if obj.type == "MESH"]
    lighting_objects = collection_objects("ENV_LIGHTING")
    interior_lights = [
        obj for obj in lighting_objects
        if obj.type == "LIGHT" and obj.name.startswith("Light_")
    ]
    dust_motes = separate_dust_motes()
    dust_colliders = create_dust_collision_bodies(scene, dust_motes)
    loose_pages = create_loose_book_pages(scene)
    merge_attached_prop_parts()
    props = [obj for obj in collection_objects("ENV_PROPS")
             if obj.type == "MESH" and not obj.name.startswith("Dust_Motes")]
    furniture = [obj for obj in collection_objects("ENV_FURNITURE") if obj.type == "MESH"]

    root = create_root(scene)
    fixture_names = wall_fixture_part_names()
    architecture = [obj for obj in architecture if obj.name not in fixture_names]
    props = [obj for obj in props if obj.name not in fixture_names]
    board_support = [bpy.data.objects.get(name) for name in BOARD_SUPPORT_PARTS]
    board_support = [obj for obj in board_support if obj is not None and obj.type == "MESH"]
    board = prepare_unmounted_board(scene)
    wall_fixtures = prepare_wall_fixtures(scene, root)
    if board is not None:
        wall_fixtures.insert(0, board)
    locker_door = prepare_locker_door(scene, root)
    if locker_door:
        props = [obj for obj in props if obj.name not in locker_door["consumed_names"]]

    static_shelves = [obj for obj in props if is_shelf_structure(obj.name)]
    dynamic_props = [obj for obj in props if is_dynamic_prop(obj)]
    static_props = [obj for obj in props if obj not in static_shelves and obj not in dynamic_props]
    bookshelf_physics = prepare_bookshelf_physics(scene, static_shelves)
    correct_initial_prop_contacts(dynamic_props)
    podium_body_settings, podium_constraint_specs = prepare_podium_physics(dynamic_props, static_props)
    groups = furniture_groups(furniture)
    log(f"inventory: architecture={len(architecture)}, shelf parts={len(static_shelves)}, "
        f"furniture groups={len(groups)}, dynamic props={len(dynamic_props)}, "
        f"wall fixtures={len(wall_fixtures)}, interior lights={len(interior_lights)}, "
        f"physical dust motes={len(dust_motes)}")
    if len(groups) < 40:
        raise RuntimeError(f"Expected desk and chair assemblies; found only {len(groups)}")

    boundary_colliders = add_room_boundary_colliders(scene, root)

    # The room shell remains kinematic, while each bookshelf frame is its own
    # jointed active assembly. This lets room acceleration, wall/floor contact,
    # and loose books move the cases instead of carrying them as architecture.
    shell_parts = architecture
    shell_center = PIVOT.copy()
    shell = join_meshes(shell_parts, bpy.data.objects.get("Floor_Parquet"), "ROOM_ROTATING_SHELL", shell_center)
    log("parenting the rotating shell")
    parent_keep_world(shell, root)

    # Only genuinely fixed room details follow the shell. The podium, board,
    # wall mounts, and loose supplies now respond through rigid-body physics.
    for obj in static_props + interior_lights + board_support:
        parent_keep_world(obj, root)
    bpy.ops.object.select_all(action="DESELECT")
    add_rigid_bodies(board_support, "PASSIVE")
    for obj in board_support:
        body_settings(obj, friction=0.68, bounce=0.0, margin=0.0002,
                      linear_damping=0.0, angular_damping=0.0, shape="MESH")
        obj.rigid_body.kinematic = True

    furniture_bodies, furniture_body_settings, furniture_constraint_specs = prepare_furniture_physics(groups)
    furniture_body_settings.update(podium_body_settings)
    furniture_body_settings.update(bookshelf_physics["body_settings"])
    furniture_constraint_specs.extend(podium_constraint_specs)
    furniture_constraint_specs.extend(bookshelf_physics["constraint_specs"])
    if locker_door:
        furniture_body_settings.update(locker_door["body_settings"])
        furniture_constraint_specs.extend(locker_door["constraint_specs"])
    physics_roots = list(furniture_bodies)
    physics_roots.extend(bookshelf_physics["bodies"])
    group_summary = {
        "desks": sum(name.startswith("Desk_") for name in groups),
        "chairs": sum(name.startswith("Chair_") for name in groups),
    }

    # Loose books, bags, desk objects, chalk, the unmounted board, breakaway
    # wall fixtures, and the hinged locker door are independent rigid bodies.
    physics_roots.extend(dynamic_props)
    physics_roots.extend(dust_colliders)
    physics_roots.extend(loose_pages)
    physics_roots.extend(fixture["body"] for fixture in wall_fixtures)
    if locker_door:
        physics_roots.extend((locker_door["core"], *locker_door["panels"],
                              locker_door["body"]))
        physics_roots.extend(locker_door["contents"])

    bpy.ops.object.select_all(action="DESELECT")
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    log("adding passive rigid body to room shell")
    add_rigid_bodies([shell], "PASSIVE")
    log("setting room shell collision")
    body_settings(shell, friction=0.55, bounce=0.015, margin=0.0015,
                  linear_damping=0.0, angular_damping=0.0, shape="MESH")
    shell.rigid_body.kinematic = True

    # Desk and chair members have individual box colliders joined by fixed
    # constraints, preserving the open spaces between their structural parts.
    log(f"adding active rigid bodies to {len(physics_roots)} furniture/prop pieces")
    add_rigid_bodies(physics_roots, "ACTIVE")
    log("setting active rigid-body properties")
    for body_index, obj in enumerate(physics_roots, start=1):
        if obj.rigid_body is None:
            continue
        if body_index % 100 == 0:
            log(f"configured rigid bodies {body_index}/{len(physics_roots)}")
        if obj.name in furniture_body_settings:
            body_settings(obj, **furniture_body_settings[obj.name])
            if (obj.name == "Utility_Locker_Core"
                    or (obj.name.startswith("Bookshelf_Unit_")
                        and obj.name.endswith("_Physics_Core"))):
                # The active cores carry assembly mass and joint frames;
                # their thin connected panels provide actual collision contacts.
                obj.rigid_body.collision_collections = tuple(
                    False for _ in obj.rigid_body.collision_collections
                )
        elif obj.name.startswith("WallFixture_Body__"):
            fixture_label = obj.name.split("__", 1)[1]
            fixture_mass = next(item["mass"] for item in wall_fixtures if item["label"] == fixture_label)
            if fixture_label == "Board":
                body_settings(obj, mass=fixture_mass, friction=0.68, bounce=0.008,
                              margin=0.0002, linear_damping=0.035,
                              angular_damping=0.06, shape="BOX")
            else:
                body_settings(obj, mass=fixture_mass, friction=0.48, bounce=0.012,
                              margin=0.001, linear_damping=0.03,
                              angular_damping=0.06, shape="BOX")
        elif obj.name.startswith("Dust_Collider_"):
            # Strong drag and zero bounce approximate tiny airborne particles
            # without a costly smoke/airflow solver.
            body_settings(obj, mass=0.001, friction=0.35, bounce=0.0,
                          margin=0.001, linear_damping=0.82,
                          angular_damping=0.90, shape="SPHERE")
        elif obj.name.startswith("Paper_Page_"):
            # A 165 x 225 mm sheet at ~80 g/m² weighs about 3 g; model its
            # actual thin section and avoid a 1 mm collision margin turning it
            # into a card-like rigid slab.
            body_settings(obj, mass=0.003, friction=0.38, bounce=0.004,
                          margin=0.0001, linear_damping=0.015,
                          angular_damping=0.025, shape="BOX")
        else:
            name = re.sub(r"^bookshelf_unit_\d+_", "", obj.name.lower())
            shape = "BOX" if any(k in name for k in ("book", "binder", "stack", "notebook", "ruler", "pencil", "origami", "towel", "chalk", "eraser")) else "CONVEX_HULL"
            bottle = "bottle" in name or "flask" in name
            light_paper = "origami" in name or "notebook" in name
            book = any(k in name for k in ("book", "binder", "stack"))
            collision_margin = min(0.0025, max(0.0002, min(obj.dimensions) * 0.025))
            body_settings(obj, mass=mass_for_prop(obj),
                          friction=0.38 if bottle else 0.56 if book else 0.48 if light_paper else 0.52,
                          bounce=0.004 if bottle else 0.003 if book or light_paper else 0.006,
                          margin=collision_margin,
                          linear_damping=0.06 if book else 0.10 if bottle else 0.12,
                          angular_damping=0.11 if book else 0.14, shape=shape)
    log("active bodies configured")
    if scene.rigidbody_world is None:
        bpy.ops.rigidbody.world_add()
    log("configuring rigid-body world")
    world = scene.rigidbody_world
    world.substeps_per_frame = 32
    log("rigid-body substeps set")
    world.solver_iterations = 100
    log("rigid-body solver set")
    cache = world.point_cache
    cache.frame_start = FRAME_START
    log("cache start set")
    cache.frame_end = FRAME_END
    log("cache end set")

    passive_attachments = [anchor for fixture in wall_fixtures
                           for anchor in fixture.get("anchors", [])]
    add_rigid_bodies(passive_attachments, "PASSIVE")
    for obj in passive_attachments:
        body_settings(obj, friction=0.55, bounce=0.0, margin=0.001,
                      linear_damping=0.0, angular_damping=0.0, shape="BOX")
        obj.rigid_body.kinematic = True
    create_furniture_constraints(scene, furniture_constraint_specs)
    create_fixture_constraints(scene, root, wall_fixtures)
    if locker_door:
        create_fixture_constraints(
            scene, root,
            [locker_door["latch_fixture"]],
        )

    animate_room(root, scene)
    log("room roll animation keyed")
    setup_render(scene, quality="preview" if preview else "final")
    log("render settings configured")
    scene.frame_set(FRAME_START)
    bpy.context.view_layer.update()
    if matrix_delta(camera.matrix_world, camera_world) > 1e-6:
        raise RuntimeError("The original camera transform changed during setup")
    log("camera transform verified unchanged")

    # Pack the source textures into the new project file so it remains portable.
    try:
        log("packing image assets")
        bpy.ops.file.pack_all()
    except Exception as exc:
        log(f"Texture packing skipped: {exc}")

    log(f"Physics setup: {group_summary['desks']} desks, {group_summary['chairs']} chairs "
        f"with {len(furniture_constraint_specs)} structural joints, "
        f"{bookshelf_physics['assembly_count']} free-standing bookshelf assemblies, "
        f"{len(dynamic_props)} loose props, {len(dust_motes)} dust motes, "
        f"one free board, {len(wall_fixtures) - 1} impulse-breakaway wall fixtures, "
        f"{'1 free-standing locker with twin hinges, cabinet-mounted catch, and 12 loose textbooks' if locker_door else 'no utility locker'}, and "
        f"{len(boundary_colliders)} hidden room-boundary colliders; collision response varies by item type")
    return scene, root, camera, camera_world, cache


def bake_or_step(scene, cache):
    log("Baking rigid-body motion")
    baked = False
    try:
        with bpy.context.temp_override(scene=scene, point_cache=cache):
            result = bpy.ops.ptcache.bake(bake=True)
        baked = bool(cache.is_baked)
        log(f"Rigid-body cache bake returned {result}; baked={baked}")
    except Exception as exc:
        log(f"Cache bake operator unavailable ({exc}); evaluating every frame sequentially")
    if not baked:
        scene.frame_set(FRAME_START)
        for frame in range(FRAME_START, FRAME_END + 1):
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            if frame % 24 == 0 or frame == FRAME_END:
                log(f"physics frame {frame}/{FRAME_END}")


def render_previews(scene, camera, camera_world):
    clear_review_frames()
    setup_render(scene, quality="preview")
    setup_fast_preview_engine(scene)
    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.fps = FPS
    for frame in REVIEW_FRAMES:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        scene.render.filepath = str(REVIEW_DIR / f"classroom_spin_{frame:04d}.png")
        bpy.ops.render.render(write_still=True)
        if matrix_delta(camera.matrix_world, camera_world) > 1e-6:
            raise RuntimeError(f"Camera moved at frame {frame}")


def render_movie(scene, camera, camera_world):
    setup_render(scene, quality="final")
    RENDER_DIR.mkdir(exist_ok=True)
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 15
    scene.render.filepath = str(RENDER_DIR / "frame_")
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.fps = FPS
    scene.frame_start = SHOT_START_FRAME
    scene.frame_end = FRAME_END
    bpy.ops.wm.save_as_mainfile(filepath=str(OUTPUT_BLEND))
    log(f"Saved animation project to {OUTPUT_BLEND.name}; rendering 1080p PNG frames")
    scene.frame_set(SHOT_START_FRAME)
    bpy.ops.render.render(animation=True)
    if matrix_delta(camera.matrix_world, camera_world) > 1e-6:
        raise RuntimeError("Camera moved during render")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    command = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "warning",
        "-framerate", str(FPS), "-start_number", str(SHOT_START_FRAME),
        "-i", str(RENDER_DIR / "frame_%04d.png"),
        "-frames:v", str(FRAME_END - SHOT_START_FRAME + 1),
        "-c:v", "libx264", "-preset", "slow", "-crf", "16",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(OUTPUT_VIDEO),
    ]
    log("Encoding H.264 MP4 with FFmpeg")
    subprocess.run(command, check=True)
    for frame_path in RENDER_DIR.glob("frame_*.png"):
        frame_path.unlink()
    log(f"Video complete: {OUTPUT_VIDEO}")


def render_saved_preview_video():
    """Render the baked scene as a quick full-length Eevee review MP4."""
    if not OUTPUT_BLEND.exists():
        raise FileNotFoundError(f"Run setup first; expected {OUTPUT_BLEND}")
    bpy.ops.wm.open_mainfile(filepath=str(OUTPUT_BLEND))
    scene = bpy.context.scene
    camera = scene.camera
    if camera is None:
        raise RuntimeError("The saved classroom scene has no active camera")
    camera_world = camera.matrix_world.copy()
    cache = scene.rigidbody_world.point_cache if scene.rigidbody_world else None
    if cache is None or not cache.is_baked:
        raise RuntimeError("The saved scene does not contain a baked rigid-body cache")

    # Keep the saved project on final Cycles settings; these Eevee settings are
    # used only for this separate, lightweight review movie.
    setup_render(scene, quality="preview", prefer_gpu=False)
    setup_fast_preview_engine(scene, samples=2)
    PREVIEW_RENDER_DIR.mkdir(exist_ok=True)
    for frame_path in PREVIEW_RENDER_DIR.glob("frame_*.png"):
        frame_path.unlink()
    scene.render.resolution_x = 640
    scene.render.resolution_y = 360
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 15
    scene.render.filepath = str(PREVIEW_RENDER_DIR / "frame_")
    scene.render.fps = FPS
    scene.frame_start = SHOT_START_FRAME
    scene.frame_end = FRAME_END
    scene.frame_set(SHOT_START_FRAME)
    log(f"Rendering full preview: Eevee, 640x360, 2 samples, {FRAME_END - SHOT_START_FRAME + 1} frames")
    bpy.ops.render.render(animation=True)
    if matrix_delta(camera.matrix_world, camera_world) > 1e-6:
        raise RuntimeError("Camera moved during preview render")

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    command = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "warning",
        "-framerate", str(FPS), "-start_number", str(SHOT_START_FRAME),
        "-i", str(PREVIEW_RENDER_DIR / "frame_%04d.png"),
        "-frames:v", str(FRAME_END - SHOT_START_FRAME + 1),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(OUTPUT_PREVIEW_VIDEO),
    ]
    log("Encoding low-resolution review MP4")
    subprocess.run(command, check=True)
    for frame_path in PREVIEW_RENDER_DIR.glob("frame_*.png"):
        frame_path.unlink()
    log(f"Preview video complete: {OUTPUT_PREVIEW_VIDEO}")


def render_saved_previews():
    """Render review frames from an existing baked classroom_spin.blend."""
    if not OUTPUT_BLEND.exists():
        raise FileNotFoundError(f"Run setup first; expected {OUTPUT_BLEND}")
    bpy.ops.wm.open_mainfile(filepath=str(OUTPUT_BLEND))
    scene = bpy.context.scene
    camera = scene.camera
    if camera is None:
        raise RuntimeError("The saved classroom scene has no active camera")
    camera_world = camera.matrix_world.copy()
    cache = scene.rigidbody_world.point_cache if scene.rigidbody_world else None
    if cache is None or not cache.is_baked:
        raise RuntimeError("The saved scene does not contain a baked rigid-body cache")
    setup_render(scene, quality="preview")
    setup_fast_preview_engine(scene)
    clear_review_frames()
    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    for frame in REVIEW_FRAMES:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        scene.render.filepath = str(REVIEW_DIR / f"classroom_spin_{frame:04d}.png")
        bpy.ops.render.render(write_still=True)
        if matrix_delta(camera.matrix_world, camera_world) > 1e-6:
            raise RuntimeError(f"Camera moved at frame {frame}")
    log(f"Review frames rendered to {REVIEW_DIR}; video was not rendered")


def clear_review_frames():
    """Prevent old preview images from being mistaken for the current take."""
    REVIEW_DIR.mkdir(exist_ok=True)
    for frame_path in REVIEW_DIR.glob("classroom_spin_*.png"):
        frame_path.unlink()


def run(mode="setup", *, source=SOURCE_BLEND):
    """Notebook entry point. mode: setup, preview, review-saved, preview-video, render-video."""
    global SOURCE_BLEND
    SOURCE_BLEND = Path(source)
    if mode not in {"setup", "preview", "review-saved", "preview-video", "render-video"}:
        raise ValueError("mode must be setup, preview, review-saved, preview-video, or render-video")
    if mode == "review-saved":
        render_saved_previews()
        return
    if mode == "preview-video":
        render_saved_preview_video()
        return
    preview = mode == "preview"
    started = time.time()
    scene, _root, camera, camera_world, cache = build_scene(preview=preview)
    bake_or_step(scene, cache)
    scene.frame_start = SHOT_START_FRAME
    scene.frame_end = FRAME_END
    scene.frame_set(SHOT_START_FRAME)
    bpy.context.view_layer.update()
    if preview:
        # Persist the baked cache before rendering review images so a stopped
        # preview can be resumed with --review-saved without baking again.
        bpy.ops.wm.save_as_mainfile(filepath=str(OUTPUT_BLEND))
        log(f"Baked scene saved before review renders: {OUTPUT_BLEND.name}")
        render_previews(scene, camera, camera_world)
        setup_render(scene, quality="final")
        scene.render.resolution_x = 1920
        scene.render.resolution_y = 1080
        scene.render.image_settings.file_format = "PNG"
        scene.render.filepath = str(RENDER_DIR / "frame_")
        scene.frame_set(SHOT_START_FRAME)
        bpy.context.view_layer.update()
        bpy.ops.wm.save_as_mainfile(filepath=str(OUTPUT_BLEND))
        log(f"Review stills saved to {REVIEW_DIR}; animation project saved to {OUTPUT_BLEND.name}")
    elif mode == "render-video":
        render_movie(scene, camera, camera_world)
    else:
        bpy.ops.wm.save_as_mainfile(filepath=str(OUTPUT_BLEND))
        log(f"Setup saved to {OUTPUT_BLEND}; no frames or video rendered")
    log(f"Finished in {time.time() - started:.1f} seconds")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Animate classroom roll with rigid-body physics")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--preview", action="store_true", help="Bake motion and render five review stills")
    group.add_argument("--review-saved", action="store_true", help="Review the baked classroom_spin.blend without rebuilding physics")
    group.add_argument("--render-video", action="store_true", help="Bake motion and render the full 1080p film")
    group.add_argument("--render-preview-video", action="store_true", help="Render a full-length 960x540 Eevee review MP4 from the baked scene")
    group.add_argument("--setup-only", action="store_true", help="Save the animation project without rendering")
    script_args = sys.argv[1:]
    # Blender passes script-specific options after its own ``--`` marker.
    # Strip Blender's arguments first so argparse does not treat that marker
    # as the end of parsing and silently fall back to setup mode.
    if "--" in script_args:
        script_args = script_args[script_args.index("--") + 1:]
    args, _unknown = parser.parse_known_args(script_args)
    selected_mode = ("preview" if args.preview else "review-saved" if args.review_saved
                     else "preview-video" if args.render_preview_video
                     else "render-video" if args.render_video else "setup")
    run(selected_mode)
