"""What the browser and the render worker agree on.

Deliberately free of ``bpy`` and of Flask: the server imports this to validate
what arrives from the browser, the worker imports it to know what a request
means, and the tests import it without paying for either.

The quality ladder is the interesting part. On a machine with no Cycles GPU
backend (see :mod:`explorer.worker`) a single "render quality" setting cannot
work - Cycles at 128 samples is tens of seconds, and moving needs tens of
milliseconds. So quality is two independent choices:

* **engine + level** - what the user is ultimately asking for, mirroring
  Blender's own render properties.
* **where on the ladder a given frame sits** - resolution scale and sample
  count, climbed automatically while the user holds still.

:data:`ENGINES` drives both. The sample ladder for a chosen level is simply the
levels below it, which is why they are ordered.
"""

from __future__ import annotations

import json
from typing import Any, Iterator

#: Wire format. One JSON object per line, both directions. Newlines cannot appear
#: inside a JSON string unescaped, so a line is always a whole message.
ENCODING = "utf-8"

#: Hard ceiling on the frame the worker will render, up to 4K UHD.
MAX_WIDTH = 3840
MAX_HEIGHT = 2160
MIN_WIDTH = 64
MIN_HEIGHT = 64

#: Resolution rungs, in the order the client climbs them while idle. The first is
#: what renders while moving; it is meant to look deliberately coarse rather than
#: nearly-sharp, which is why it is 25 and not 75.
SCALE_RUNGS = (25, 50, 100)

#: Milliseconds of no input before each rung is attempted. Index-matched to
#: :data:`SCALE_RUNGS`, so the coarse frame goes out immediately.
RUNG_DELAY_MS = (0, 150, 400)

#: Extra idle before the sample ladder starts, once at full resolution.
SAMPLE_DELAY_MS = 250


ENGINES: dict[str, dict[str, Any]] = {
    # Ordered fastest-first: this is also the order the picker shows.
    "workbench": {
        "label": "Sketch",
        "note": "Not a render - flat studio shading. The only engine fast enough "
                "to move smoothly on a CPU, so it is here as a scouting mode.",
        "chain": ("BLENDER_WORKBENCH",),
        "levels": [
            {"key": "solid", "label": "Sketch", "samples": 1},
        ],
    },
    "eevee": {
        "label": "Realtime",
        "note": "Real-time rasteriser. Shadows, screen-space reflections and "
                "refraction; no true global illumination.",
        # EEVEE Next was folded back into BLENDER_EEVEE in 5.x, but the old name
        # still exists on some builds. Tried in order, by assignment, since the RNA
        # enum only advertises the static default - see Worker._resolve_engine.
        "chain": ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"),
        "levels": [
            {"key": "fast", "label": "Fast", "samples": 16},
            {"key": "good", "label": "Good", "samples": 64},
            {"key": "high", "label": "High", "samples": 128},
        ],
    },
    "cycles": {
        "label": "Photoreal",
        "note": "Path tracer. Correct light, and the only engine that resolves "
                "volumes and terrain displacement properly. Slow on CPU.",
        "chain": ("CYCLES",),
        "levels": [
            {"key": "draft", "label": "Draft", "samples": 16},
            {"key": "preview", "label": "Preview", "samples": 64},
            {"key": "good", "label": "Good", "samples": 128},
            {"key": "high", "label": "High", "samples": 512},
            {"key": "final", "label": "Ultra", "samples": 1024},
        ],
    },
}

DEFAULT_ENGINE = "cycles"
DEFAULT_LEVEL = "good"

#: What renders while the user is actually moving, before the ladder starts.
#:
#: Measured on this machine: a warm Workbench frame is ~40 ms, while EEVEE at the
#: coarsest 25% rung is still ~660 ms. Resolution scale buys much less than it
#: looks like it should, because most of an EEVEE frame is fixed per-frame cost
#: rather than per-pixel. So dropping *engine* is what makes movement fluid, and
#: dropping *resolution* is what makes the first rung after it cheap.
#:
#: Set to ``None`` in the UI to stay on the chosen engine the whole way down - on a
#: machine with a GPU that is the nicer answer, and this is why it is a setting
#: rather than a hard-coded fallback.
MOTION_ENGINE = "workbench"

#: Seconds. 0 means no limit. Cycles only - EEVEE has no equivalent, and a
#: rasterised frame does not run away the way a path-traced one does.
DEFAULT_TIME_LIMIT = 8.0
MAX_TIME_LIMIT = 120.0

#: Eye height in metres for walk mode.
EYE_HEIGHT = 1.7

#: Radians, ~89 degrees. Exactly vertical makes the look-at direction degenerate and
#: the camera's roll flips, so pitch stops just short of it. ``controls.js`` clamps to
#: the same number, which is why it is named rather than written twice.
PITCH_LIMIT = 1.5533

#: Degrees. Client-facing field-of-view range; ``normalize_pose`` converts to radians.
MIN_FOV = 5.0
MAX_FOV = 150.0


def clamp_pose(pose: dict[str, float]) -> dict[str, float]:
    """Bring a pose inside the limits *without* changing units.

    Distinct from :func:`normalize_pose`, which also converts the FOV from degrees
    to radians for Blender. Spawn poses travel the other way - out to the browser,
    which speaks degrees - so they need the clamping and not the conversion.
    Running ``normalize_pose`` on one would quietly send a radian FOV to a client
    that reads it as degrees.
    """
    return {
        **pose,
        "pitch": max(-PITCH_LIMIT, min(PITCH_LIMIT, float(pose.get("pitch", 0.0)))),
        "fov": max(MIN_FOV, min(MAX_FOV, float(pose.get("fov", 60.0)))),
    }


# ---------------------------------------------------------------------------
# quality
# ---------------------------------------------------------------------------


def levels(engine: str) -> list[dict[str, Any]]:
    return list(ENGINES[engine]["levels"])


def sample_ladder(engine: str, level: str) -> list[int]:
    """Sample counts to climb through, ending at ``level``'s target.

    Each rung is a separate render call and Cycles restarts sampling from zero
    every time, so climbing 16 -> 64 -> 128 costs ~208 samples of compute to
    deliver 128. That is the price of being interruptible: the alternative is one
    uncancellable block, and on this hardware "uncancellable" means half a minute.
    """
    all_levels = ENGINES[engine]["levels"]
    index = next(
        (i for i, spec in enumerate(all_levels) if spec["key"] == level),
        len(all_levels) - 1,
    )
    return [spec["samples"] for spec in all_levels[: index + 1]]


def describe_engines() -> list[dict[str, Any]]:
    """The engine table, shaped for the browser's picker."""
    return [
        {
            "key": key,
            "label": spec["label"],
            "note": spec["note"],
            "supports_time_limit": key == "cycles",
            "levels": [
                {"key": lv["key"], "label": lv["label"], "samples": lv["samples"]}
                for lv in spec["levels"]
            ],
        }
        for key, spec in ENGINES.items()
    ]


# ---------------------------------------------------------------------------
# validation
# ---------------------------------------------------------------------------


class BadRequest(ValueError):
    """A request from the browser that cannot be honoured as written."""


def _number(payload: dict, key: str, default: float, lo: float, hi: float) -> float:
    value = payload.get(key, default)
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise BadRequest(f"{key!r} must be a number, got {value!r}") from None
    # NaN fails both comparisons, so test for it rather than relying on clamping.
    if value != value:
        raise BadRequest(f"{key!r} is not a number")
    return max(lo, min(hi, value))


def _integer(payload: dict, key: str, default: int, lo: int, hi: int) -> int:
    return int(round(_number(payload, key, default, lo, hi)))


def normalize_pose(payload: dict[str, Any]) -> dict[str, float]:
    """Clamp a camera pose from the browser into something renderable.

    Angles arrive in radians. Pitch is clamped just short of straight up/down:
    exactly vertical makes the look-at direction degenerate and the roll flips.
    """
    import math

    return {
        "x": _number(payload, "x", 0.0, -1e6, 1e6),
        "y": _number(payload, "y", 0.0, -1e6, 1e6),
        "z": _number(payload, "z", EYE_HEIGHT, -1e6, 1e6),
        "yaw": _number(payload, "yaw", 0.0, -1e4, 1e4),
        "pitch": _number(payload, "pitch", 0.0, -PITCH_LIMIT, PITCH_LIMIT),
        "fov": _number(payload, "fov", 60.0, MIN_FOV, MAX_FOV) * math.pi / 180.0,
    }


def normalize_border(payload: Any) -> dict[str, float] | None:
    """A drag-selected rectangle in 0..1 render space, or None.

    Blender's border is min/max in normalised render coordinates with the origin
    at the *bottom* left. The browser measures from the top, so the caller is
    expected to have flipped Y already - this only checks the box is sane.
    """
    if not payload:
        return None
    if not isinstance(payload, dict):
        raise BadRequest("border must be an object with min_x/max_x/min_y/max_y")
    box = {
        key: _number(payload, key, default, 0.0, 1.0)
        for key, default in (
            ("min_x", 0.0), ("max_x", 1.0), ("min_y", 0.0), ("max_y", 1.0)
        )
    }
    # A zero-width border renders nothing at all and Blender does not complain,
    # which would look like a dropped frame rather than a bad drag.
    if box["max_x"] - box["min_x"] < 0.01 or box["max_y"] - box["min_y"] < 0.01:
        return None
    return box


def normalize_render(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate and clamp a whole render request. Raises :class:`BadRequest`."""
    if not isinstance(payload, dict):
        raise BadRequest("expected a JSON object")

    engine = payload.get("engine", DEFAULT_ENGINE)
    if engine not in ENGINES:
        raise BadRequest(f"unknown engine {engine!r}; have {sorted(ENGINES)}")

    keys = {lv["key"] for lv in ENGINES[engine]["levels"]}
    level = payload.get("level", DEFAULT_LEVEL)
    if level not in keys:
        raise BadRequest(f"unknown level {level!r} for {engine!r}; have {sorted(keys)}")

    # samples is sent explicitly rather than derived, because a ladder rung is a
    # lower sample count than its level's target and the worker must not guess.
    ladder = sample_ladder(engine, level)
    samples = _integer(payload, "samples", ladder[-1], 1, 4096)

    return {
        "engine": engine,
        "level": level,
        "samples": samples,
        "width": _integer(payload, "width", 960, MIN_WIDTH, MAX_WIDTH),
        "height": _integer(payload, "height", 540, MIN_HEIGHT, MAX_HEIGHT),
        "scale": _integer(payload, "scale", 100, 5, 100),
        "time_limit": _number(payload, "time_limit", DEFAULT_TIME_LIMIT, 0.0, MAX_TIME_LIMIT),
        "pose": normalize_pose(payload.get("pose") or {}),
        "border": normalize_border(payload.get("border")),
        # PNG for a frame the user is going to look at properly; JPEG while
        # moving, where the artefacts are invisible and the bytes are 10x fewer.
        "format": "PNG" if payload.get("format") == "PNG" else "JPEG",
        "quality": _integer(payload, "quality", 82, 30, 100),
        # Opaque to the worker; the client uses it to drop superseded frames.
        "token": str(payload.get("token", ""))[:64],
    }


# ---------------------------------------------------------------------------
# framing
# ---------------------------------------------------------------------------


def encode(message: dict[str, Any]) -> str:
    """One message as a single line, ready to write to the pipe."""
    return json.dumps(message, default=str) + "\n"


def decode(line: str) -> dict[str, Any]:
    message = json.loads(line)
    if not isinstance(message, dict):
        raise ValueError(f"expected a JSON object, got {type(message).__name__}")
    return message


def read_messages(stream: Iterator[str]) -> Iterator[dict[str, Any]]:
    """Yield decoded messages, skipping blank lines."""
    for line in stream:
        line = line.strip()
        if line:
            yield decode(line)


__all__ = [
    "ENGINES", "DEFAULT_ENGINE", "DEFAULT_LEVEL", "DEFAULT_TIME_LIMIT",
    "MAX_TIME_LIMIT", "MOTION_ENGINE", "EYE_HEIGHT", "SCALE_RUNGS",
    "RUNG_DELAY_MS", "SAMPLE_DELAY_MS", "MAX_WIDTH", "MAX_HEIGHT",
    "PITCH_LIMIT", "MIN_FOV", "MAX_FOV", "BadRequest",
    "levels", "sample_ladder", "describe_engines", "clamp_pose",
    "normalize_pose", "normalize_border", "normalize_render",
    "encode", "decode", "read_messages",
]
