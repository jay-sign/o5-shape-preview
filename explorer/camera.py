"""Camera pose maths, shared by the server and the worker.

``bpy``-free on purpose: the server needs a spawn pose before the worker has
finished opening the file, and the tests need to check the conventions without
starting Blender.

The convention, fixed here once so the browser and Blender cannot disagree:

* ``yaw`` 0 looks along **+Y**, increasing toward **+X** (i.e. turning right).
* ``pitch`` 0 is level, positive looks **up**.
* Z is up, metres throughout.

Blender cameras look down their local -Z with +Y up, which is why nothing here
produces Euler angles: it produces a *target point*, and
:func:`explorer.blender.look_at` turns that into a rotation. One conversion, in
one place.
"""

from __future__ import annotations

import math
from typing import Any

from .protocol import EYE_HEIGHT


def forward(yaw: float, pitch: float) -> tuple[float, float, float]:
    """Unit vector the camera is looking along."""
    horizontal = math.cos(pitch)
    return (
        math.sin(yaw) * horizontal,
        math.cos(yaw) * horizontal,
        math.sin(pitch),
    )


def right(yaw: float) -> tuple[float, float, float]:
    """Unit vector to the camera's right, level with the ground.

    Strafing deliberately ignores pitch: looking at the sky should not make
    sidestepping drift upward.
    """
    return (math.cos(yaw), -math.sin(yaw), 0.0)


def target(pose: dict[str, float], distance: float = 1.0) -> tuple[float, float, float]:
    """A point in front of the camera, for a look-at."""
    fx, fy, fz = forward(pose["yaw"], pose["pitch"])
    return (
        pose["x"] + fx * distance,
        pose["y"] + fy * distance,
        pose["z"] + fz * distance,
    )


def spawn(bounds: dict[str, Any] | None) -> dict[str, float]:
    """Where to put the user when the scene first opens.

    Stands them back from the scene's edge at eye height and points them at the
    middle of it. The alternative - the origin, looking along +Y - drops you
    inside a wall about as often as not, and a first frame of solid grey reads as
    a broken renderer rather than a bad spawn point.
    """
    if not bounds:
        return {"x": 0.0, "y": -10.0, "z": EYE_HEIGHT, "yaw": 0.0, "pitch": 0.0, "fov": 60.0}

    lo, hi = bounds["min"], bounds["max"]
    cx, cy = (lo[0] + hi[0]) / 2.0, (lo[1] + hi[1]) / 2.0
    span_x, span_y = hi[0] - lo[0], hi[1] - lo[1]
    span = max(span_x, span_y, 1.0)

    # Back off along -Y from the near edge, far enough to see something but not so
    # far that a big terrain puts the user in the empty distance.
    standoff = min(max(span * 0.35, 6.0), 60.0)
    eye_y = lo[1] - standoff
    # Eye height above the scene's floor, not above z=0: a terrain can sit well
    # below the origin, and 1.7 m absolute would be underground.
    eye_z = lo[2] + max(EYE_HEIGHT, min(span * 0.12, 40.0))

    dx, dy = cx - 0.0, cy - eye_y
    yaw = math.atan2(dx, dy) if (dx or dy) else 0.0
    horizontal = math.hypot(dx, dy)
    # Aim a little below the vertical centre: the interesting part of an outdoor
    # scene is the ground plane, not the sky above it.
    aim_z = lo[2] + (hi[2] - lo[2]) * 0.35
    pitch = math.atan2(aim_z - eye_z, horizontal) if horizontal else 0.0

    return {
        "x": 0.0,
        "y": eye_y,
        "z": eye_z,
        "yaw": yaw,
        "pitch": max(-1.5, min(1.5, pitch)),
        "fov": 60.0,
    }


def pose_from_look(
    location: tuple[float, float, float],
    direction: tuple[float, float, float],
    fov_degrees: float = 60.0,
) -> dict[str, float]:
    """Invert :func:`forward`: a look direction becomes ``yaw``/``pitch``.

    Used to start the user at the camera the scene's author already framed, which
    beats any guess made from a bounding box. Kept here, and ``bpy``-free, so the
    round trip ``forward(**pose_from_look(...))`` can be tested without Blender.
    """
    dx, dy, dz = direction
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    if not length:
        return {"x": location[0], "y": location[1], "z": location[2],
                "yaw": 0.0, "pitch": 0.0, "fov": fov_degrees}
    dx, dy, dz = dx / length, dy / length, dz / length

    horizontal = math.hypot(dx, dy)
    # Straight up or straight down leaves yaw genuinely undefined rather than
    # merely hard to compute, so pick 0 instead of letting atan2(0, 0) decide.
    yaw = math.atan2(dx, dy) if horizontal > 1e-9 else 0.0
    pitch = math.atan2(dz, horizontal)

    return {
        "x": location[0], "y": location[1], "z": location[2],
        "yaw": yaw, "pitch": pitch, "fov": fov_degrees,
    }


def fly_speed(bounds: dict[str, Any] | None) -> float:
    """Metres per second that feels right for a scene of this size.

    A fixed speed is wrong twice over: 8 m/s crawls across a 500 m terrain and
    rockets through a single room. Scaled off the diagonal, with a floor so a tiny
    scene is still navigable.
    """
    if not bounds:
        return 3.5
    lo, hi = bounds["min"], bounds["max"]
    diagonal = math.sqrt(sum((hi[i] - lo[i]) ** 2 for i in range(3)))
    return max(1.5, min(diagonal / 16.0, 60.0))


__all__ = ["forward", "right", "target", "spawn", "pose_from_look", "fly_speed",
           "EYE_HEIGHT"]
