"""Train the rough-terrain biped and render its learning journey to MP4."""
from __future__ import annotations

import json
import math
import random
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
SHOWCASE = Path(__file__).resolve().parent
OUTPUT = ROOT / "outputs"
VIDEO = SHOWCASE / "biped_learning_progress.mp4"
POSTER = SHOWCASE / "biped_learning_poster.png"
WIDTH, HEIGHT, FPS = 1600, 900, 24
EPISODES = 6000
SEED = 311
COURSE_SEED = 8101
CHECKPOINTS = (0, 1, 2, 3, 5, 10, 25, 50, 100, 250, 1000, 3000, 6000)
EVAL_SEEDS = tuple(range(8101, 8141))
ACTION_NAMES = ("cautious", "walk", "high_step", "leap", "brace")
TERRAIN_COLORS = {
    "flat": (65, 203, 197), "uphill": (92, 204, 224), "downhill": (102, 168, 245),
    "rough": (237, 190, 90), "step": (255, 142, 102), "gap": (247, 100, 139),
    "rock": (180, 148, 248),
}

sys.path.insert(0, str(ROOT))
from agentforge import BipedTerrain, RLTask, RandomPolicy  # noqa: E402
from agentforge.rl.tabular import QLearningPolicy, evaluate  # noqa: E402


def environment():
    return BipedTerrain(course_tiles=36, max_steps=90)


def rollout(policy: Any, seed: int) -> dict[str, Any]:
    env = environment()
    state, reset_info = env.reset(seed=seed)
    frames = [{"tick": 0, **{key: reset_info[key] for key in (
        "x", "ground_height", "tilt", "stability", "terrain_type", "terrain_index",
        "gait_phase", "action_name", "event", "success",
    )}, "reward": 0.0}]
    total = 0.0
    status = "time_limit"
    try:
        for _ in range(env.max_steps):
            action = policy.predict(state, deterministic=True)
            transition = env.step(action)
            total += float(transition.reward)
            state = transition.observation
            frames.append({"tick": len(frames), **transition.info, "reward": float(transition.reward), "action": int(action)})
            if transition.terminated or transition.truncated:
                status = "completed" if transition.info.get("success") else "fallen" if transition.terminated else "truncated"
                break
    finally:
        env.close()
    return {"seed": seed, "status": status, "return": total, "course": reset_info["course"], "frames": frames}


def train() -> dict[str, Any]:
    task = RLTask("planar_biped_rough_terrain", environment)
    q = [[0.0] * BipedTerrain.n_actions for _ in range(BipedTerrain.n_states)]
    snapshots: dict[int, Any] = {0: QLearningPolicy(q, seed=SEED)}
    checkpoints: dict[str, Any] = {}
    initial = task.evaluate(snapshots[0], seeds=EVAL_SEEDS)
    checkpoints["0"] = {
        "episode": 0,
        "epsilon": 1.0,
        "training_mean_return_100": None,
        "evaluation": initial.summary,
        "rollout": rollout(snapshots[0], COURSE_SEED),
    }
    print(f"episode    0/{EPISODES}: held-out {initial.summary['success_rate']:.0%}, untrained policy", flush=True)

    def capture(progress: dict[str, Any]) -> None:
        episode = int(progress["episode"])
        if episode not in CHECKPOINTS:
            return
        policy = progress["policy"]
        snapshots[episode] = policy
        evaluated = task.evaluate(policy, seeds=EVAL_SEEDS)
        checkpoints[str(episode)] = {
            "episode": episode,
            "epsilon": progress["epsilon"],
            "training_mean_return_100": progress["mean_return_last_100"],
            "evaluation": evaluated.summary,
            "rollout": rollout(policy, COURSE_SEED),
        }
        print(
            f"episode {episode:>4}/{EPISODES}: "
            f"held-out {evaluated.summary['success_rate']:.0%}, "
            f"mean return {evaluated.summary['mean_return']:.1f}",
            flush=True,
        )

    trained = task.train(
        algorithm="q_learning",
        episodes=EPISODES,
        seed=SEED,
        trainer_config={"alpha": 0.18, "gamma": 0.985, "epsilon_decay": 0.997, "epsilon_min": 0.025},
        progress_callback=capture,
        progress_interval=1,
    )
    if str(EPISODES) not in checkpoints:
        raise RuntimeError("training did not report its final checkpoint")

    baseline = evaluate(RandomPolicy(range(BipedTerrain.n_actions), seed=41), environment, seeds=EVAL_SEEDS)
    artifact = {
        "schema_version": 1,
        "task": "planar_biped_rough_terrain",
        "algorithm": "tabular_q_learning",
        "training": {key: value for key, value in trained.history.items() if key != "returns"},
        "training_returns": trained.history["returns"],
        "evaluation_seeds": list(EVAL_SEEDS),
        "random_baseline": baseline.summary,
        "checkpoints": checkpoints,
        "final_policy": str(ROOT / "outputs" / "biped_q_policy.json"),
        "model_note": "Planar finite-state locomotion proxy; this is not a rigid-body or MuJoCo simulation.",
    }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "biped_learning_video.json").write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
    trained.policy.save(OUTPUT / "biped_q_policy.json")
    return artifact


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        Path("C:/Windows/Fonts/seguisb.ttf") if bold else Path("C:/Windows/Fonts/segoeui.ttf"),
        Path("C:/Windows/Fonts/arialbd.ttf") if bold else Path("C:/Windows/Fonts/arial.ttf"),
    )
    for candidate in candidates:
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size=size)
    return ImageFont.load_default()


FONTS = {size: font(size, size >= 28) for size in (15, 18, 20, 24, 30, 38, 48, 56, 68, 76, 88)}


def rgba(color: tuple[int, int, int], alpha: int = 255) -> tuple[int, int, int, int]:
    return (*color, alpha)


def mix(a: tuple[int, int, int], b: tuple[int, int, int], f: float) -> tuple[int, int, int]:
    f = max(0.0, min(1.0, f))
    return tuple(round(x + (y - x) * f) for x, y in zip(a, b))


def make_backdrop() -> Image.Image:
    image = Image.new("RGBA", (WIDTH, HEIGHT))
    pix = image.load()
    top, bottom = (9, 13, 27), (35, 31, 57)
    for y in range(HEIGHT):
        t = y / HEIGHT
        col = mix(top, bottom, t ** 0.85)
        for x in range(WIDTH):
            pix[x, y] = (*col, 255)
    draw = ImageDraw.Draw(image, "RGBA")
    rng = random.Random(712)
    for _ in range(170):
        x, y = rng.randrange(WIDTH), rng.randrange(30, 500)
        radius = rng.choice((1, 1, 2))
        draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=(180, 211, 255, rng.randrange(24, 110)))
    for layer, color, base, amp, step in (
        (0, (29, 38, 64, 255), 490, 68, 235),
        (1, (24, 31, 54, 255), 545, 52, 184),
        (2, (18, 25, 44, 255), 590, 40, 138),
    ):
        points = [(0, HEIGHT)]
        x = -step
        while x <= WIDTH + step:
            peak = base - rng.uniform(0.55, 1.2) * amp
            points += [(x, base), (x + step * 0.48, peak), (x + step, base)]
            x += step
        points.append((WIDTH, HEIGHT))
        draw.polygon(points, fill=color)
        if layer == 0:
            for _ in range(10):
                px = rng.randrange(WIDTH)
                py = rng.randrange(440, 520)
                draw.line((px, py, px + rng.randrange(20, 110), py + rng.randrange(-25, 20)), fill=(97, 123, 164, 24), width=2)
    # Horizon bloom and a subtle screen vignette.
    bloom = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bloom, "RGBA")
    bd.ellipse((380, 370, 1500, 790), fill=(116, 66, 122, 24))
    image = Image.alpha_composite(image, bloom)
    vignette = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vignette, "RGBA")
    for i in range(90):
        a = int(0.55 * i)
        vd.rectangle((i, i, WIDTH-i, HEIGHT-i), outline=(2, 5, 16, a), width=1)
    return Image.alpha_composite(image, vignette)


BACKDROP = make_backdrop()


def surface_height(course: list[dict[str, Any]], x: float) -> float:
    if x <= 0:
        return float(course[0]["start_height"])
    if x >= len(course):
        return float(course[-1]["end_height"])
    i = int(x)
    f = x - i
    tile = course[i]
    if tile["kind"] == "gap":
        return float(tile["start_height"])
    if tile["kind"] == "step":
        return float(tile["start_height"] if f < 0.26 else tile["end_height"])
    h0, h1 = float(tile["start_height"]), float(tile["end_height"])
    ripple = 0.035 * math.sin(x * 16) + 0.018 * math.sin(x * 31) if tile["kind"] == "rough" else 0.0
    return h0 + f * (h1 - h0) + ripple


def ground_y(course: list[dict[str, Any]], x: float) -> float:
    return 628 - surface_height(course, x) * 152


def draw_ground(image: Image.Image, course: list[dict[str, Any]], robot_x: float, robot_screen_x: float, scale: float, time: float) -> None:
    draw = ImageDraw.Draw(image, "RGBA")
    world_left = robot_x + (0 - robot_screen_x) / scale
    world_right = robot_x + (WIDTH - robot_screen_x) / scale
    first = max(0, int(math.floor(world_left)) - 1)
    last = min(len(course) - 1, int(math.floor(world_right)) + 1)
    top_segments: list[tuple[list[tuple[float, float]], str]] = []

    for index in range(first, last + 1):
        tile = course[index]
        kind = tile["kind"]
        ranges = ((0.0, 0.24), (0.76, 1.0)) if kind == "gap" else ((0.0, 1.0),)
        for start, end in ranges:
            fractions = [start + (end-start) * part / 12 for part in range(13)]
            if kind == "step":
                if start < 0.26 < end:
                    fractions.extend((0.26, 0.2601))
                    fractions.sort()
            pts = []
            for fraction in fractions:
                wx = index + fraction
                sx = robot_screen_x + (wx - robot_x) * scale
                sy = ground_y(course, wx)
                pts.append((sx, sy))
            col = TERRAIN_COLORS.get(kind, (65, 203, 197))
            fill = tuple(round(c * 0.12) for c in col) + (255,)
            if len(pts) >= 2:
                poly = pts + [(pts[-1][0], HEIGHT), (pts[0][0], HEIGHT)]
                draw.polygon(poly, fill=fill)
                top_segments.append((pts, kind))

    # Deep-cut terrain layers beneath the glowing surface.
    for layer, (offset, color, alpha) in enumerate(((50, (74, 87, 130), 52), (112, (62, 66, 101), 48), (188, (47, 52, 82), 38))):
        for pts, kind in top_segments:
            band = [(x, y + offset + math.sin(x * 0.013 + layer) * 7) for x, y in pts]
            draw.line(band, fill=rgba(color, alpha), width=2)
    for pts, kind in top_segments:
        col = TERRAIN_COLORS.get(kind, (65, 203, 197))
        draw.line(pts, fill=rgba(col, 62), width=12, joint="curve")
        draw.line(pts, fill=rgba(mix(col, (220, 250, 255), 0.28), 232), width=3, joint="curve")
        for px, py in pts[::4]:
            draw.line((px, py + 15, px, py + 26), fill=rgba(col, 32), width=1)

    # Clefts, steps, and rock silhouettes are deliberately prominent at camera scale.
    for index in range(first, last + 1):
        tile = course[index]
        kind = tile["kind"]
        if kind == "gap":
            left = robot_screen_x + (index + 0.24 - robot_x) * scale
            right = robot_screen_x + (index + 0.76 - robot_x) * scale
            y = ground_y(course, index + 0.24)
            draw.polygon([(left, y), ((left+right)/2, y+118), (right, y)], fill=(7, 9, 20, 255))
            draw.line((left, y+4, (left+right)/2, y+118, right, y+4), fill=(247, 100, 139, 145), width=2)
            for n in range(3):
                sx = (left + right) / 2 + (n-1)*11
                draw.line((sx, y+78+n*10, sx+9, y+66+n*10), fill=(247, 100, 139, 84), width=2)
        elif kind == "step":
            x = robot_screen_x + (index + 0.26 - robot_x) * scale
            y0 = ground_y(course, index + 0.25)
            y1 = ground_y(course, index + 0.27)
            draw.line((x, y0, x, y1), fill=(255, 147, 104, 230), width=5)
            draw.line((x+5, y0+3, x+5, y1-3), fill=(255, 147, 104, 52), width=9)
        elif kind == "rock":
            cx = robot_screen_x + (index + 0.56 - robot_x) * scale
            gy = ground_y(course, index + 0.56)
            size = scale * 0.20
            points = [(cx-size,gy-2),(cx-size*0.9,gy-size*0.52),(cx-size*0.35,gy-size*0.9),
                      (cx+size*0.22,gy-size*0.82),(cx+size*0.84,gy-size*0.44),(cx+size,gy-1)]
            draw.polygon(points, fill=(52, 58, 86, 255), outline=(180, 148, 248, 210), width=3)
            draw.line(points[1:4], fill=(216, 204, 255, 165), width=2)
            draw.ellipse((cx-size*.28,gy-size*.68,cx-size*.12,gy-size*.54), fill=(202, 172, 255, 160))

    # Subtle floor telemetry ticks.
    for wx in range(max(0, int(world_left)), min(len(course), int(world_right)+2)):
        sx = robot_screen_x + (wx - robot_x) * scale
        if -10 < sx < WIDTH + 10:
            sy = ground_y(course, wx)
            draw.line((sx, sy+7, sx, sy+30), fill=(158, 179, 220, 33), width=1)


def segment(draw: ImageDraw.ImageDraw, a: tuple[float, float], b: tuple[float, float], width: int,
            color: tuple[int, int, int], edge: tuple[int, int, int] = (16, 24, 43)) -> None:
    draw.line((a, b), fill=rgba(edge, 240), width=width+7)
    draw.line((a, b), fill=rgba(color, 255), width=width)
    r = width / 2
    for x, y in (a, b):
        draw.ellipse((x-r, y-r, x+r, y+r), fill=rgba(color), outline=rgba(edge), width=2)


def draw_robot(image: Image.Image, x: float, gy: float, tilt: float, action: int, phase: float, fallen: bool = False) -> None:
    draw = ImageDraw.Draw(image, "RGBA")
    stable = max(0.0, min(1.0, 1.0 - abs(tilt) / 0.85))
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")
    gd.ellipse((x-104, gy-20, x+104, gy+18), fill=(49, 211, 207, 33))
    image.alpha_composite(glow)
    draw = ImageDraw.Draw(image, "RGBA")
    amp = (0.14, 0.42, 0.63, 0.83, 0.08)[action]
    bob = 4 * math.sin(phase * 2.0) - (8 if action == 3 else 0)
    lean = max(-0.7, min(0.7, tilt * 0.60)) + (0.8 if fallen else 0)
    cx = x + lean * 33
    base_y = gy + (22 if fallen else 0)
    hip_y = base_y - 125 + bob
    shoulder_y = base_y - 217 + bob
    hip_x = cx + lean * 18

    # Back leg and front leg use different phase: the same joint positions are driven by rollout state.
    leg_specs = []
    for side in (-1, 1):
        swing = math.sin(phase + (0 if side == -1 else math.pi)) * amp
        lift = max(0.0, math.cos(phase + (0 if side == -1 else math.pi))) * (18 + action * 3)
        upper_angle = swing * 0.72 + lean * 0.18
        knee_angle = -0.20 + max(0.0, swing) * 0.62 + (0.43 if action == 2 and lift > 9 else 0)
        hip = (hip_x + side*16, hip_y)
        knee = (hip[0] + math.sin(upper_angle)*73, hip[1] + math.cos(upper_angle)*73 - lift*0.24)
        ankle = (knee[0] + math.sin(upper_angle-knee_angle)*69, knee[1] + math.cos(upper_angle-knee_angle)*69 - lift*0.76)
        toe = (ankle[0] + 30 + swing*15, min(base_y-1, ankle[1]+7))
        leg_specs.append((side, hip, knee, ankle, toe, lift))
    for side, hip, knee, ankle, toe, lift in leg_specs:
        if side == -1:
            segment(draw, hip, knee, 15, (81, 113, 145))
            segment(draw, knee, ankle, 13, (69, 97, 129))
            draw.line((ankle, toe), fill=(18, 27, 46, 255), width=18)
            draw.line((ankle, toe), fill=(99, 172, 187, 255), width=9)

    # Torso plates, reactor, helmet and visor.
    body_cx = cx + lean * 15
    body_cy = shoulder_y + 48
    torso = [(body_cx-31+lean*24, shoulder_y),(body_cx+31+lean*24, shoulder_y),
             (body_cx+39, shoulder_y+83),(body_cx+19, shoulder_y+106),
             (body_cx-23, shoulder_y+103),(body_cx-40, shoulder_y+79)]
    draw.polygon([(px+7,py+9) for px,py in torso], fill=(8, 13, 26, 235))
    draw.polygon(torso, fill=(46, 67, 95, 255), outline=(151, 218, 232, 255), width=3)
    draw.polygon([(torso[0][0]+7,torso[0][1]+9),(torso[1][0]-7,torso[1][1]+9),
                  (torso[1][0]-1,torso[1][1]+35),(torso[0][0]+2,torso[0][1]+37)], fill=(84, 114, 150, 255))
    draw.rounded_rectangle((body_cx-14, shoulder_y+42, body_cx+14, shoulder_y+76), radius=9,
                           fill=(17, 37, 60, 255), outline=(63, 238, 225, 235), width=2)
    draw.ellipse((body_cx-7, shoulder_y+49, body_cx+7, shoulder_y+63), fill=(100, 255, 227, 255))
    draw.line((body_cx-22, shoulder_y+88, body_cx+24, shoulder_y+88), fill=(201, 226, 242, 146), width=2)
    head_x, head_y = body_cx + lean*8, shoulder_y-50
    draw.rounded_rectangle((head_x-11, head_y+18, body_cx+11, shoulder_y+2), radius=6,
                           fill=(43, 65, 93, 255), outline=(129, 182, 208, 225), width=2)
    draw.line((head_x,head_y+24,head_x,shoulder_y-2), fill=(95,229,219,205), width=3)
    draw.rounded_rectangle((head_x-34, head_y-34, head_x+34, head_y+25), radius=18,
                           fill=(72, 98, 128, 255), outline=(184, 231, 240, 255), width=3)
    draw.rounded_rectangle((head_x-27, head_y-16, head_x+27, head_y+5), radius=10,
                           fill=(7, 23, 41, 255), outline=(66, 232, 223, 230), width=2)
    draw.line((head_x-17, head_y-7, head_x+13, head_y-7), fill=(125, 255, 246, 225), width=4)
    draw.line((head_x, head_y-33, head_x+7, head_y-47), fill=(144, 207, 231, 230), width=3)
    draw.ellipse((head_x+3,head_y-51,head_x+11,head_y-43), fill=(255, 183, 121, 255))

    # Arms counter-swing to the legs; copper details give the silhouette warmth.
    for side in (-1, 1):
        arm_phase = phase + (math.pi if side == -1 else 0)
        shoulder = (body_cx + side*33, shoulder_y+17)
        elbow = (shoulder[0] + side*math.sin(arm_phase)*25, shoulder[1] + 43 + math.cos(arm_phase)*8)
        hand = (elbow[0] + side*12, elbow[1]+38)
        segment(draw, shoulder, elbow, 12, (84, 114, 144))
        segment(draw, elbow, hand, 10, (64, 94, 126))
        draw.ellipse((elbow[0]-7,elbow[1]-7,elbow[0]+7,elbow[1]+7), fill=(242, 169, 117, 255), outline=(30, 37, 56, 255), width=2)

    for side, hip, knee, ankle, toe, lift in leg_specs:
        if side == 1:
            segment(draw, hip, knee, 15, (94, 128, 160))
            segment(draw, knee, ankle, 13, (76, 108, 141))
            draw.line((ankle, toe), fill=(18, 27, 46, 255), width=18)
            draw.line((ankle, toe), fill=(119, 195, 200, 255), width=9)
    # Chest plate edges and a stability indicator.
    draw.line((body_cx-28,shoulder_y+27,body_cx-11,shoulder_y+36), fill=(255, 181, 119, 220), width=3)
    meter = int(26 * stable)
    draw.rounded_rectangle((body_cx-13, shoulder_y+67, body_cx+13, shoulder_y+72), radius=2, fill=(27, 45, 65, 255))
    draw.rounded_rectangle((body_cx-12, shoulder_y+68, body_cx-12+meter, shoulder_y+71), radius=2,
                           fill=(76, 235, 184, 255) if stable > 0.45 else (255, 143, 97, 255))


def label(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, size: int = 20,
          color: tuple[int, int, int, int] = (226, 236, 251, 255), anchor: str | None = None) -> None:
    draw.text(xy, text, font=FONTS.get(size, font(size)), fill=color, anchor=anchor)


def scene(course: list[dict[str, Any]], x: float, tilt: float, action_name: str, phase: float,
          status: str = "running", *, screen_x: float = 530, scale: float = 137,
          top_label: str = "LEARNING TO WALK  /  ROUGH TERRAIN") -> Image.Image:
    image = BACKDROP.copy()
    draw_ground(image, course, x, screen_x, scale, phase)
    gy = ground_y(course, x)
    try:
        action = ACTION_NAMES.index(action_name)
    except ValueError:
        action = 0
    draw_robot(image, screen_x, gy, tilt, action, phase, fallen=(status == "fallen"))
    draw = ImageDraw.Draw(image, "RGBA")
    label(draw, (66, 47), top_label, 18, (133, 216, 229, 245))
    label(draw, (66, 77), f"TERRAIN TRIAL  /  SEED {COURSE_SEED}", 15, (165, 178, 204, 190))
    # A fine technical frame instead of any inspector or side panel.
    draw.line((66, 111, 330, 111), fill=(99, 224, 216, 132), width=2)
    draw.line((WIDTH-300, 65, WIDTH-66, 65), fill=(150, 172, 208, 76), width=1)
    label(draw, (WIDTH-66, 48), f"{x:04.1f} m", 24, (232, 239, 251, 255), anchor="ra")
    status_text = "FINISH" if status == "final" else status.upper()
    label(draw, (WIDTH-66, 79), f"{action_name.upper()}  /  {status_text}", 15,
          (115, 239, 218, 235) if status in ("running", "completed", "final") else (255, 163, 126, 255), anchor="ra")
    # Terrain atlas along the lower edge, with the robot position as a moving light.
    left, right, ty = 70, WIDTH-70, HEIGHT-58
    draw.line((left, ty, right, ty), fill=(125, 151, 186, 84), width=2)
    total = max(1, len(course))
    for tile in course:
        sx = left + (right-left) * int(tile["index"]) / total
        ex = left + (right-left) * (int(tile["index"])+1) / total
        col = TERRAIN_COLORS[tile["kind"]]
        draw.line((sx,ty,ex,ty), fill=rgba(col, 152), width=5)
    marker = left + (right-left) * max(0, min(total, x)) / total
    draw.ellipse((marker-8,ty-8,marker+8,ty+8), fill=(228,255,247,255), outline=(36,227,206,245), width=3)
    label(draw, (left, HEIGHT-34), "START", 15, (163, 178, 203, 177))
    label(draw, (right, HEIGHT-34), "FINISH", 15, (163, 178, 203, 177), anchor="ra")
    if status == "fallen":
        draw.rounded_rectangle((WIDTH//2-196, 152, WIDTH//2+196, 207), radius=12,
                               fill=(12, 14, 28, 196), outline=(255, 153, 120, 190), width=2)
        label(draw, (WIDTH//2, 166), "FALL  /  POLICY RESET", 24, (255, 185, 151, 255), anchor="ma")
    elif status == "completed":
        draw.rounded_rectangle((WIDTH//2-204, 148, WIDTH//2+204, 211), radius=14,
                               fill=(10, 23, 36, 205), outline=(84, 240, 199, 220), width=2)
        label(draw, (WIDTH//2, 158), "COURSE COMPLETE", 25, (157, 255, 225, 255), anchor="ma")
        label(draw, (WIDTH//2, 188), "ALL 36 METERS CLEARED", 15, (183, 205, 224, 225), anchor="ma")
    return image


def draw_title(image: Image.Image, alpha: int = 255) -> None:
    draw = ImageDraw.Draw(image, "RGBA")
    label(draw, (76, 157), "REINFORCEMENT LEARNING   /   LOCOMOTION STUDY", 18, (129, 226, 222, alpha))
    label(draw, (72, 209), "TEACHING A", 76, (241, 244, 251, alpha))
    label(draw, (72, 292), "ROBOT TO WALK", 88, (241, 244, 251, alpha))
    label(draw, (77, 399), "6,000 episodes. Randomized terrain. A policy that adapts.", 25, (177, 194, 221, alpha))
    draw.rounded_rectangle((78, 465, 337, 517), radius=26, fill=(27, 45, 60, 205), outline=(72, 221, 207, 135), width=1)
    label(draw, (207, 480), "WATCH THE LEARNING", 16, (162, 252, 232, alpha), anchor="ma")
    # Segmented timeline motif.
    for i in range(31):
        col = mix((50, 77, 105), (49, 221, 204), i/30)
        draw.rounded_rectangle((78+i*13, 555, 86+i*13, 560), radius=2, fill=rgba(col, 145))


def draw_learning_graph(image: Image.Image, returns: list[float], progress: float,
                        checkpoints: dict[str, Any]) -> None:
    draw = ImageDraw.Draw(image, "RGBA")
    label(draw, (78, 132), "THE POLICY LEARNS", 48, (238, 244, 252, 255))
    label(draw, (80, 188), "AVERAGE EPISODE RETURN  /  TRAINING SEED 311", 16, (139, 223, 222, 226))
    # Chart grid.
    x0, y0, x1, y1 = 82, 253, 1055, 585
    draw.rounded_rectangle((x0-18,y0-18,x1+19,y1+22), radius=14, fill=(8,14,28,175), outline=(106,139,176,55), width=1)
    low, high = min(-10.0, min(returns)), max(150.0, max(returns))
    for i in range(5):
        y = y1 - i*(y1-y0)/4
        draw.line((x0,y,x1,y), fill=(135,157,189,42), width=1)
        value = low + (high-low)*i/4
        label(draw, (x0-12, int(y-10)), f"{value:4.0f}", 15, (150,166,193,175), anchor="ra")
    label(draw, (x0, y1+34), "EPISODE 0", 15, (158,175,201,190))
    label(draw, (x1, y1+34), "6,000", 15, (158,175,201,190), anchor="ra")
    window = 100
    avg = [sum(returns[max(0,i-window+1):i+1]) / len(returns[max(0,i-window+1):i+1]) for i in range(len(returns))]
    visible = max(2, int(len(avg) * max(0.015, progress)))
    count = min(210, visible)
    sample_ix = [round(i*(visible-1)/max(1,count-1)) for i in range(count)]
    coords = []
    for index in sample_ix:
        px = x0 + (x1-x0) * index / max(1,len(avg)-1)
        py = y1 - (avg[index]-low)/(high-low)*(y1-y0)
        coords.append((px,py))
    if len(coords) > 1:
        draw.line(coords, fill=(68,239,216,78), width=10, joint="curve")
        draw.line(coords, fill=(101,255,231,255), width=4, joint="curve")
        px,py=coords[-1]
        draw.ellipse((px-7,py-7,px+7,py+7), fill=(232,255,246,255), outline=(63,240,216,255), width=3)
    # Animated episode counter and policy data.
    episode = min(EPISODES, int(progress*EPISODES))
    label(draw, (1140, 272), f"{episode:,}", 68, (241, 246, 252, 255))
    label(draw, (1145, 348), "EPISODES", 18, (150, 184, 212, 230))
    draw.rounded_rectangle((1143,400,1517,410), radius=5, fill=(52,67,92,190))
    draw.rounded_rectangle((1143,400,1143+374*progress,410), radius=5, fill=(74,237,211,255))
    label(draw, (1142, 450), "EXPLORATION", 15, (142,164,196,210))
    epsilon = 1.0 * (0.997 ** episode)
    epsilon = max(0.025, epsilon)
    label(draw, (1517, 445), f"{epsilon:.3f}", 24, (201,233,241,255), anchor="ra")
    label(draw, (1142, 505), "Q-LEARNING  /  TABULAR", 16, (125,223,218,240))
    label(draw, (1142, 536), "21 balance × terrain states", 16, (168,182,209,205))
    label(draw, (1142, 561), "5 foot-placement actions", 16, (168,182,209,205))
    # Latest held-out checkpoint status updates as real checkpoint evaluations arrive.
    reached = [int(k) for k in checkpoints if int(k) <= episode]
    if reached:
        cp = checkpoints[str(max(reached))]
        ev = cp["evaluation"]
        label(draw, (82, 653), "UNSEEN ROUTES AT THIS CHECKPOINT", 15, (153,177,206,205))
        label(draw, (82, 681), f"{round(ev['success_rate']*ev['episodes'])}/{ev['episodes']}", 38,
              (135,247,214,255) if ev["success_rate"] >= 0.75 else (255,191,131,255))
        label(draw, (220, 696), "held-out courses completed", 18, (175,193,215,224))
    draw.line((80, 755, 1520, 755), fill=(114,150,190,56), width=1)
    label(draw, (80, 782), f"Greedy policy evaluated on {len(EVAL_SEEDS)} courses never used to train it.", 18, (169,187,211,206))


def clip_frames(roll: dict[str, Any], frame_count: int):
    frames = roll["frames"]
    last = max(0,len(frames)-1)
    for out_ix in range(frame_count):
        ix = min(last, round(out_ix * last / max(1, frame_count-1)))
        frame = frames[ix]
        yield frame, out_ix / FPS


def draw_rollout_frame(course: list[dict[str, Any]], frame: dict[str, Any], elapsed: float,
                       checkpoint: dict[str, Any], total_episodes: int, phase_offset: float = 0) -> Image.Image:
    status = "running"
    event = frame.get("event")
    if event == "fall":
        status = "fallen"
    elif event == "course_complete":
        status = "completed"
    image = scene(course, float(frame["x"]), float(frame["tilt"]), str(frame.get("action_name","cautious")),
                  float(frame.get("tick",0))*0.82+elapsed*1.2+phase_offset, status)
    draw = ImageDraw.Draw(image, "RGBA")
    ev = checkpoint["evaluation"]
    ep = int(checkpoint["episode"])
    label(draw, (65, 139), f"POLICY CHECKPOINT  /  {ep:,} OF {EPISODES:,} EPISODES", 17, (195,211,232,240))
    label(draw, (65, 170), f"HELD-OUT SUCCESS  {round(ev['success_rate']*ev['episodes'])}/{ev['episodes']}", 19,
          (118,241,208,255) if ev["success_rate"] >= 0.75 else (255,184,124,255))
    # Action cue is text integrated into the broadcast frame.
    action_col = TERRAIN_COLORS.get(str(frame.get("terrain_type","flat")), (90,219,210))
    label(draw, (66, 731), f"{str(frame.get('terrain_type','flat')).upper()}  /  {str(frame.get('action_name','ready')).replace('_',' ').upper()}",
          22, rgba(action_col,255))
    label(draw, (66, 766), f"STABILITY  {int(float(frame.get('stability',1))*100):02d}%", 16, (179,196,220,220))
    if total_episodes == EPISODES and status == "completed":
        label(draw, (WIDTH-68, 748), "LEARNED POLICY  /  SUCCESS", 17, (126,245,213,255), anchor="ra")
    return image


def draw_end_card(image: Image.Image, artifact: dict[str, Any]) -> None:
    draw = ImageDraw.Draw(image, "RGBA")
    final = artifact["checkpoints"][str(EPISODES)]["evaluation"]
    random_result = artifact["random_baseline"]
    label(draw, (82, 133), "THE RESULT", 18, (114,230,217,245))
    label(draw, (77, 179), "A policy that", 72, (240,245,252,255))
    label(draw, (77, 260), "learned to adapt.", 72, (240,245,252,255))
    draw.line((82, 374, 915, 374), fill=(106,147,186,90), width=1)
    label(draw, (84, 421), "HELD-OUT COURSE COMPLETION", 17, (152,177,207,225))
    label(draw, (79, 457), f"{round(final['success_rate']*final['episodes'])}/{final['episodes']}", 100,
          (113,247,211,255))
    label(draw, (405, 512), "learned policy", 22, (197,215,232,230))
    label(draw, (86, 612), f"{round(random_result['success_rate']*random_result['episodes'])}/{random_result['episodes']}", 49,
          (255,177,128,255))
    label(draw, (256, 627), "random baseline", 20, (187,194,212,220))
    label(draw, (82, 718), f"6,000 Q-learning episodes  ·  {len(EVAL_SEEDS)} unseen evaluation courses", 20, (169,192,216,224))
    label(draw, (82, 758), f"Planar locomotion proxy  /  course seed {COURSE_SEED}  /  reproducible run", 15,
          (134,157,187,190))
    # A slim luminous completion rail.
    draw.rounded_rectangle((83, 827, 1516, 835), radius=4, fill=(44,61,82,210))
    draw.rounded_rectangle((83, 827, 1516, 835), radius=4, fill=(71,230,198,235))


def ffmpeg_path() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    bundled = Path("C:/ffmpeg/bin/ffmpeg.exe")
    if bundled.exists():
        return str(bundled)
    raise RuntimeError("FFmpeg is required to encode the MP4; install FFmpeg and add it to PATH.")


def render(artifact: dict[str, Any]) -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    final_course = artifact["checkpoints"][str(EPISODES)]["rollout"]["course"]
    command = [ffmpeg_path(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s:v", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264",
               "-preset", "fast", "-crf", "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(VIDEO)]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert process.stdin is not None
    total_frames = 0

    def push(image: Image.Image, poster: bool = False) -> None:
        nonlocal total_frames
        image = image.convert("RGB")
        if poster and total_frames == 0:
            image.save(POSTER, quality=95)
        process.stdin.write(image.tobytes())
        total_frames += 1

    # Opening: reveal the robot and course before training begins.
    for i in range(48):
        img = scene(final_course, 1.1 + i/FPS*0.09, 0.02, "high_step", i/FPS*2.0,
                    "running", screen_x=1204, scale=135)
        draw_title(img, int(255*min(1,i/15)))
        push(img, poster=(i == 0))

    # The chart draws the actual reward history from the training run.
    returns = artifact["training_returns"]
    for i in range(120):
        progress = min(1.0, i/119)
        img = scene(final_course, 2.8, 0.025, "walk", i/FPS,
                    "running", screen_x=1370, scale=86, top_label="LEARNING CURVE  /  TRAINING")
        draw_learning_graph(img, returns, progress, artifact["checkpoints"])
        push(img)

    # Show each captured policy on exactly the same randomized course.
    order = [str(n) for n in CHECKPOINTS]
    for ep_index, key in enumerate(order):
        cp = artifact["checkpoints"][key]
        clip_seconds = 2.55 if int(key) == EPISODES else 1.52
        frames_to_render = round(clip_seconds*FPS)
        for frame, elapsed in clip_frames(cp["rollout"], frames_to_render):
            img = draw_rollout_frame(cp["rollout"]["course"], frame, elapsed, cp, int(key), phase_offset=ep_index*0.6)
            push(img)

    # Finish on the final learned run's course; the end card compares it with random behavior.
    last = artifact["checkpoints"][str(EPISODES)]["rollout"]["frames"][-1]
    finish = scene(final_course, float(last["x"]), float(last["tilt"]), str(last["action_name"]),
                   FPS*2.55*1.2, "final", screen_x=1300, scale=95,
                   top_label="TRAINING COMPLETE  /  FINAL POLICY")
    draw_end_card(finish, artifact)
    for _ in range(72):
        push(finish)

    process.stdin.close()
    stderr = process.stderr.read() if process.stderr else b""
    code = process.wait()
    if code:
        raise RuntimeError(f"FFmpeg failed ({code}): {stderr.decode(errors='replace')}")
    print(f"Rendered {total_frames} frames ({total_frames/FPS:.1f}s) -> {VIDEO}", flush=True)
    print(f"Poster -> {POSTER}", flush=True)


def main() -> None:
    artifact = train()
    render(artifact)
    print("Final evaluation:", artifact["checkpoints"][str(EPISODES)]["evaluation"], flush=True)
    print("Random baseline:", artifact["random_baseline"], flush=True)


if __name__ == "__main__":
    main()
