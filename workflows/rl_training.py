"""Reinforcement-learning workflow built on agentforge: train a policy, compare it with a random baseline on held-out seeds."""

from __future__ import annotations

import json
from typing import Any, Callable

import libs_path  # noqa: F401
import numpy as np

from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext

TASKS = ("maze", "point_navigation", "biped", "project_world")


_MAZE_HTML_TEMPLATE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Maze RL Rollout</title>
<style>
:root{--bg:#F4F1EA;--card:#FBF9F5;--ink:#1A1D1B;--mute:#6E736D;--hair:#DFDBD1;--wall:#272B30;--accent:#2563EB;--good:#10B981;--goal:#F59E0B}
@media(prefers-color-scheme:dark){:root{--bg:#111412;--card:#181D1A;--ink:#EAEFEA;--mute:#8D968F;--hair:#272F2A;--wall:#3B4249}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 ui-sans-serif,system-ui,-apple-system,sans-serif;display:flex;justify-content:center;padding:24px}
.wrap{width:min(760px,100%);background:var(--card);border:1px solid var(--hair);border-radius:16px;padding:22px;display:flex;flex-direction:column;gap:14px}
header{display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:8px}
h1{margin:0;font-size:18px;font-weight:650}.meta{color:var(--mute);font:12px ui-monospace,Menlo,monospace}
.stage{display:flex;justify-content:center}canvas{max-width:100%;height:auto;border-radius:10px;border:1px solid var(--hair)}
.bar{display:flex;flex-wrap:wrap;align-items:center;gap:10px;border-top:1px solid var(--hair);padding-top:12px}
button{border:1px solid var(--hair);background:transparent;color:var(--ink);padding:5px 12px;border-radius:8px;cursor:pointer;font:inherit;font-size:13px}
button:hover{border-color:var(--ink)}input[type=range]{flex:1;min-width:160px;accent-color:var(--accent)}
label{font-size:12.5px;color:var(--mute);display:flex;align-items:center;gap:5px}
</style></head><body><div class="wrap">
<header><h1>Q-learning Maze Rollout</h1><span class="meta" id="stat">Step 0</span></header>
<div class="stage"><canvas id="cv" width="480" height="480"></canvas></div>
<div class="bar"><button id="play">Pause</button><input id="scrubber" type="range" min="0" value="0">
<label><input id="arrows" type="checkbox" checked>Policy arrows</label></div>
</div>
<script id="data" type="application/json">__DATA__</script>
<script>
const D=JSON.parse(document.getElementById('data').textContent),cv=document.getElementById('cv'),ctx=cv.getContext('2d');
const N=D.size,walls=new Set(D.walls.map(w=>w[0]+','+w[1])),traj=D.trajectory||[[0,0]],Q=D.q_values||[];
const scr=document.getElementById('scrubber'),playBtn=document.getElementById('play'),arrowsChk=document.getElementById('arrows'),stat=document.getElementById('stat');
scr.max=Math.max(0,traj.length-1);let idx=0,playing=true,timer=null;
function css(k){return getComputedStyle(document.documentElement).getPropertyValue(k).trim()}
function draw(){
  const W=cv.width,cs=W/N;ctx.clearRect(0,0,W,W);
  const dark=matchMedia('(prefers-color-scheme:dark)').matches;
  ctx.fillStyle=dark?'#1E2420':'#FAF8F3';ctx.fillRect(0,0,W,W);
  for(let r=0;r<N;r++)for(let c=0;c<N;c++){
    const x=c*cs,y=r*cs;
    if(walls.has(r+','+c)){ctx.fillStyle=css('--wall');ctx.fillRect(x+1,y+1,cs-2,cs-2)}
    else if(r===D.goal[0]&&c===D.goal[1]){ctx.fillStyle='rgba(245,158,11,0.35)';ctx.fillRect(x+1,y+1,cs-2,cs-2)}
    else if(r===D.start[0]&&c===D.start[1]){ctx.fillStyle='rgba(16,185,129,0.28)';ctx.fillRect(x+1,y+1,cs-2,cs-2)}
    ctx.strokeStyle=css('--hair');ctx.strokeRect(x,y,cs,cs);
    if(arrowsChk.checked&&Q.length&&!walls.has(r+','+c)&&!(r===D.goal[0]&&c===D.goal[1])){
      const q=Q[r*N+c]||[0,0,0,0];let ba=0;for(let a=1;a<q.length;a++)if(q[a]>q[ba])ba=a;
      const dx=[0,1,0,-1][ba]*cs*0.24,dy=[-1,0,1,0][ba]*cs*0.24,cx=x+cs/2,cy=y+cs/2;
      ctx.strokeStyle=css('--mute');ctx.lineWidth=1.5;ctx.beginPath();ctx.moveTo(cx-dx*0.5,cy-dy*0.5);ctx.lineTo(cx+dx,cy+dy);ctx.stroke();
    }
  }
  if(idx>0){ctx.strokeStyle=css('--accent');ctx.lineWidth=Math.max(2,cs*0.1);ctx.beginPath();
    for(let i=0;i<=idx;i++){const [r,c]=traj[i],px=c*cs+cs/2,py=r*cs+cs/2;i===0?ctx.moveTo(px,py):ctx.lineTo(px,py)}ctx.stroke()}
  const [ar,ac]=traj[idx]||D.start;ctx.fillStyle='#EF4444';ctx.beginPath();ctx.arc(ac*cs+cs/2,ar*cs+cs/2,cs*0.28,0,Math.PI*2);ctx.fill();
  stat.textContent=`Step ${idx}/${Math.max(0,traj.length-1)} · (${ar}, ${ac})`;scr.value=idx;
}
function tick(){if(!playing)return;idx=(idx+1)%traj.length;draw();timer=setTimeout(tick,idx===traj.length-1?900:220)}
playBtn.onclick=()=>{playing=!playing;playBtn.textContent=playing?'Pause':'Play';clearTimeout(timer);if(playing)tick()};
scr.oninput=()=>{playing=false;playBtn.textContent='Play';clearTimeout(timer);idx=+scr.value;draw()};
arrowsChk.onchange=draw;draw();tick();
</script></body></html>"""


def _write_maze_replay_html(path, maze_payload: dict) -> None:
    """Write a self-contained interactive 2-D maze rollout HTML viewer."""
    data_json = json.dumps(maze_payload, ensure_ascii=False).replace("</", "<\\/")
    path.write_text(_MAZE_HTML_TEMPLATE.replace("__DATA__", data_json), encoding="utf-8")


def _render_biped_rollout_artifacts(s: Session, env_factory, policy, seed: int) -> None:
    """Capture a BipedTerrain rollout and render summary figure + MP4 animation."""
    env = env_factory()
    obs, reset_info = env.reset(seed=seed)
    frames_info = [dict(reset_info)]
    for _ in range(env.max_steps):
        act = policy.predict(obs, deterministic=True)
        step_res = env.step(act)
        obs = step_res.observation
        frames_info.append(dict(step_res.info))
        if step_res.terminated or step_res.truncated:
            break
    course = reset_info["course"]
    xs = [float(f["x"]) for f in frames_info]
    ys = [float(f["ground_height"]) for f in frames_info]
    tilts = [float(f["tilt"]) for f in frames_info]

    def _draw_biped(ax):
        c_xs = [float(t["index"]) for t in course] + [float(course[-1]["index"] + 1)]
        c_ys = [float(t["start_height"]) for t in course] + [float(course[-1]["end_height"])]
        ax.plot(c_xs, c_ys, color="#475569", linewidth=2.2, label="terrain")
        ax.plot(xs, [y + 0.35 for y in ys], color="#2563EB", linewidth=2.2, label="walker CoM")
        ax.set_xlabel("x (m)")
        ax.set_ylabel("height (m)")

    s.figure("rl_biped_rollout.png", _draw_biped, title=f"BipedTerrain rollout (final x={xs[-1]:.1f}/{env.course_tiles}m)")

    W, H = 480, 200
    tile_rgb = {
        "flat": (148, 163, 184), "uphill": (56, 189, 248), "downhill": (96, 165, 250),
        "rough": (234, 179, 8), "step": (249, 115, 22), "gap": (239, 68, 68), "rock": (168, 85, 247),
    }
    base = np.full((H, W, 3), 244, dtype=np.uint8)
    for t in course:
        x0 = max(0, min(W - 1, int(t["index"] / env.course_tiles * (W - 20)) + 10))
        x1 = max(x0 + 1, min(W, int((t["index"] + 1) / env.course_tiles * (W - 20)) + 10))
        gy = max(40, min(H - 25, int(H - 45 - t["end_height"] * 22)))
        base[gy:gy + 12, x0:x1] = tile_rgb.get(t["kind"], (148, 163, 184))
    vid_frames = []
    for f in frames_info:
        fr = base.copy()
        px = max(12, min(W - 12, int(f["x"] / env.course_tiles * (W - 20)) + 10))
        py = max(28, min(H - 35, int(H - 55 - f["ground_height"] * 22)))
        color = (220, 38, 38) if abs(f["tilt"]) >= 0.8 else (16, 185, 129)
        fr[py - 18:py, px - 5:px + 5] = color
        fr[py - 26:py - 18, px - 4:px + 4] = (30, 41, 59)
        vid_frames.append(fr)
    while vid_frames and len(vid_frames) < 16:
        vid_frames.append(vid_frames[-1])
    s.video("rl_biped_rollout.mp4", vid_frames, fps=18)


def _render_point_rollout_artifacts(s: Session, env_factory, policy, seed: int) -> None:
    """Capture a PointNavigation continuous rollout and render figure + MP4 animation."""
    env = env_factory()
    obs, _ = env.reset(seed=seed)
    pts = [tuple(env.position)]
    for _ in range(env.max_steps):
        act = policy.predict(obs, deterministic=True)
        step_res = env.step(act)
        obs = step_res.observation
        pts.append(tuple(env.position))
        if step_res.terminated or step_res.truncated:
            break

    def _draw_point(ax):
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        ax.plot(xs, ys, color="#2563EB", linewidth=2.2, label="trajectory")
        ax.scatter([xs[0]], [ys[0]], color="#10B981", s=70, label="start")
        ax.scatter([env.goal[0]], [env.goal[1]], color="#F59E0B", marker="*", s=130, label="goal")
        ax.set_xlim(-1.05, 1.05)
        ax.set_ylim(-1.05, 1.05)
        ax.set_aspect("equal")

    s.figure("rl_point_rollout.png", _draw_point, title="PointNavigation continuous trajectory", xlabel="x", ylabel="y")
    S = 240
    base = np.full((S, S, 3), 245, dtype=np.uint8)
    gx, gy = int((env.goal[0] + 1) * 0.5 * (S - 20)) + 10, int((1 - env.goal[1]) * 0.5 * (S - 20)) + 10
    base[max(0, gy - 8):min(S, gy + 8), max(0, gx - 8):min(S, gx + 8)] = (245, 158, 11)
    frames = []
    for idx, (x, y) in enumerate(pts[::2] or pts):
        fr = base.copy()
        for px0, py0 in pts[: idx * 2 + 1]:
            cx, cy = int((px0 + 1) * 0.5 * (S - 20)) + 10, int((1 - py0) * 0.5 * (S - 20)) + 10
            fr[max(0, cy - 2):min(S, cy + 2), max(0, cx - 2):min(S, cx + 2)] = (96, 165, 250)
        cx, cy = int((x + 1) * 0.5 * (S - 20)) + 10, int((1 - y) * 0.5 * (S - 20)) + 10
        fr[max(0, cy - 5):min(S, cy + 5), max(0, cx - 5):min(S, cx + 5)] = (37, 99, 235)
        frames.append(fr)
    while frames and len(frames) < 16:
        frames.append(frames[-1])
    s.video("rl_point_rollout.mp4", frames, fps=16)


def _maze_walls(size: int, density: float, seed: int, start, goal) -> set:
    """Random walls that keep a path from start to goal."""
    rng = np.random.default_rng(seed)
    for _ in range(200):
        walls = {(r, c) for r in range(size) for c in range(size) if rng.random() < density and (r, c) not in (start, goal)}
        seen, stack = {start}, [start]
        while stack:
            r, c = stack.pop()
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (r + dr, c + dc)
                if 0 <= n[0] < size and 0 <= n[1] < size and n not in walls and n not in seen:
                    seen.add(n); stack.append(n)
        if goal in seen:
            return walls
    return set()


class RLTrainingWorkflow(BaseWorkflow):
    routing = "Train a reinforcement-learning policy (tabular Q-learning on a maze, PPO on continuous point navigation) and measure it against a random baseline on held-out seeds"

    @property
    def id(self) -> str:
        return "rl_training"

    @property
    def tool_name(self) -> str:
        return "run_rl_training"

    @property
    def title(self) -> str:
        return "Reinforcement Learning Training"

    @property
    def description(self) -> str:
        return (
            "Uses the agentforge library (Q-learning and Stable-Baselines3 PPO through one RLTask interface). Trains a policy on a "
            "random-walled maze or on continuous point navigation, evaluates it and a random baseline on held-out seeds, and "
            "returns the learning curve, a comparison chart and the saved policy."
        )

    @property
    def routing(self) -> str:
        return (
            "Train a single-agent reinforcement-learning policy (tabular Q-learning on maze or biped, "
            "PPO or SAC on continuous point_navigation or the project's MuJoCo world.xml with domain randomization), "
            "benchmarked against held-out seeds with rollout plots/videos and interactive HTML replay"
        )

    @property
    def id(self) -> str:
        return "rl_training"

    @property
    def tool_name(self) -> str:
        return "run_rl_training"

    @property
    def title(self) -> str:
        return "Reinforcement Learning Training"

    @property
    def description(self) -> str:
        return (
            "Uses the agentforge library (Q-learning, native PyTorch PPO/SAC, AutoMuJoCoEnv with domain randomization, and "
            "interactive HTML replay). Tasks: 'maze' (Q-learning + policy map + MP4 + interactive HTML), 'point_navigation' "
            "(PPO/SAC + 2-D trajectory video), 'biped' (BipedTerrain Q-learning + terrain rollout video), or 'project_world' "
            "(PPO/SAC on the project's MuJoCo world.xml + interactive HTML rollout replay)."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, task: str = "maze", size: int = 8, wall_density: float = 0.18, episodes: int = 1500,
            timesteps: int = 20000, algorithm: str = "", seed: int = 0, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        if task not in TASKS:
            return s.finish(f"task must be one of {', '.join(TASKS)}.", success=False)
        if not (4 <= size <= 20) or not (0 <= wall_density <= 0.35) or not (50 <= episodes <= 20000) or not (2048 <= timesteps <= 300000):
            return s.finish("Use size 4-20, wall_density 0-0.35, episodes 50-20000, timesteps 2048-300000.", success=False)
        from agentforge import BipedTerrain, GridNavigation, PointNavigation, RLTask, RandomPolicy

        algo_req = (algorithm or "").strip().lower()
        if task == "maze":
            start, goal = (0, 0), (size - 1, size - 1)
            walls = _maze_walls(size, wall_density, seed, start, goal)
            factory = lambda: GridNavigation(size=size, start=start, goal=goal, walls=walls, max_steps=size * size * 2)
            rl_task, kwargs, algo = RLTask("maze", factory), {"algorithm": "q_learning", "episodes": episodes, "seed": seed}, "Q-learning"
        elif task == "biped":
            factory = lambda: BipedTerrain(course_tiles=36, max_steps=90)
            rl_task, kwargs, algo = RLTask("biped_terrain", factory), {"algorithm": "q_learning", "episodes": episodes, "seed": seed}, "Q-learning"
        elif task == "project_world":
            from agentforge import AutoMuJoCoEnv, DomainRandomizationConfig
            world_xml = ctx.project.world_xml if ctx.project is not None else None
            if world_xml is None or not world_xml.is_file():
                return s.finish("No MuJoCo world.xml found in this project. Generate a world first or pick maze/point_navigation/biped.", success=False)
            dr = DomainRandomizationConfig(randomize_friction=True, randomize_damping=True)
            factory = lambda: AutoMuJoCoEnv(world_xml, action_repeat=2, max_episode_steps=160, domain_randomization=dr)
            probe = factory()
            try:
                if probe.act_dim < 1:
                    return s.finish("Project world.xml has no actuators (nu=0) for continuous RL control.", success=False)
            finally:
                probe.close()
            use_sac = algo_req == "sac"
            algo = "SAC" if use_sac else "PPO"
            t_cfg = {} if use_sac else {"device": "cpu"}
            rl_task = RLTask("project_world", factory)
            kwargs = {"algorithm": algo, "total_timesteps": timesteps, "seed": seed, "trainer_config": t_cfg}
        else:
            factory = lambda: PointNavigation()
            use_sac = algo_req == "sac"
            algo = "SAC" if use_sac else "PPO"
            t_cfg = {} if use_sac else {"device": "cpu"}
            rl_task, kwargs = RLTask("point_navigation", factory), {"algorithm": algo, "total_timesteps": timesteps, "seed": seed, "trainer_config": t_cfg}

        s.phase("Training", f"{algo} on {task}")
        curve = []
        if task in ("point_navigation", "project_world"):
            from tools.compute import decide_compute, run_cloud_job
            if decide_compute(ctx, job_label=f"{algo} RL training on {task}", est_local_desc=f"{timesteps} neural RL steps.", requires_gpu=True) == "cloud":
                in_files = {}
                in_dirs = {}
                if task == "project_world":
                    wx = ctx.project.world_xml if ctx.project is not None else None
                    if wx and wx.is_file():
                        in_dirs["world"] = wx.parent
                        if wx.name != "world.xml":
                            in_files["world/world.xml"] = wx
                cloud_res = run_cloud_job(
                    ctx,
                    exp_dir=s.exp.dir,
                    artifacts_dir=s.exp.artifacts_dir,
                    job_type="rl_train",
                    manifest={"task": task, "algorithm": algo, "timesteps": timesteps, "seed": seed},
                    input_files=in_files,
                    input_dirs=in_dirs,
                    step_label=f"Cloud {algo} RL",
                )
                if cloud_res.get("ok"):
                    ev = (cloud_res.get("result") or {}).get("evaluation") or {}
                    for fname in cloud_res.get("files", []):
                        s._note(fname)
                    s.record("rl", {"task": task, "algorithm": algo, "compute": "cloud"}, task, {"seeds": 6 if task == "project_world" else 20},
                             {"success_rate": ev.get("success_rate"), "mean_return": ev.get("mean_return")}, seed=seed, stage="evaluation")
                    nums = [
                        (f"{ev.get('success_rate', 0):.0%}", "Trained success"),
                        (f"{ev.get('mean_return', 0):.2f}", "Mean return"),
                        (algo, "Cloud RL"),
                    ]
                    s.headline(nums)
                    return s.finish(f"{algo} on {task} (cloud GPU): success rate {ev.get('success_rate', 0):.0%}, mean return {ev.get('mean_return', 0):.2f}.", evaluation=ev)
                if cloud_res.get("cancelled"):
                    return s.finish("RL training cancelled by user.", success=False)
                s.progress(f"Cloud RL fell back to local device: {cloud_res.get('error', 'error')}")

        if task in ("maze", "biped"):
            kwargs["progress_callback"] = lambda d: (curve.append((d["episode"], d["mean_return_last_100"])), s.check_cancel())
            kwargs["progress_interval"] = max(10, episodes // 40)
        try:
            trained = rl_task.train(**kwargs)
        except ImportError as exc:
            return s.finish(
                f"Required RL dependency unavailable locally: {exc} "
                "To train PPO/SAC in the cloud, switch Cloud Compute to 'Ask each time' or 'Always use cloud'.",
                success=False,
            )
        s.phase("Evaluating", "held-out seeds, against a random policy")
        seeds = [1000 + i for i in range(6 if task == "project_world" else 20)]
        ev = rl_task.evaluate(trained.policy, seeds=seeds).summary
        base = None
        if task in ("maze", "biped"):
            base = rl_task.evaluate(RandomPolicy(list(range(factory().n_actions)), seed=seed), seeds=seeds).summary

        out = s.exp.artifacts_dir
        returns = list(trained.outcome.history.get("returns", [])) if hasattr(trained, "outcome") else list(getattr(trained, "history", {}).get("returns", []))
        if returns:
            k = max(1, len(returns) // 100)
            smooth = [float(np.mean(returns[max(0, i - k):i + 1])) for i in range(len(returns))]
            s.figure("rl_learning_curve.png", lambda ax: ax.plot(smooth, color=PALETTE[0] if PALETTE else None), title=f"{algo} learning curve", xlabel="episode", ylabel="return (smoothed)")

        if task == "maze":
            rollout_env = factory()
            obs, _ = rollout_env.reset(seed=seed)
            trajectory = [[int(x) for x in rollout_env.position]]
            for _ in range(size * size * 2):
                act = trained.policy.predict(obs)
                step_res = rollout_env.step(act)
                obs = step_res.observation
                trajectory.append([int(x) for x in rollout_env.position])
                if step_res.terminated or step_res.truncated:
                    break
            q_table = [list(map(float, row)) for row in getattr(trained.policy, "q_values", ())]
            maze_payload = {
                "size": int(size),
                "start": list(start),
                "goal": list(goal),
                "walls": [list(w) for w in sorted(walls)],
                "wall_density": float(wall_density),
                "seed": int(seed),
                "episodes": int(episodes),
                "trajectory": trajectory,
                "q_values": q_table,
            }
            s.path("rl_maze.json").write_text(json.dumps(maze_payload, indent=2) + "\n", encoding="utf-8")
            s._note("rl_maze.json")

            def _draw_maze_policy(ax):
                grid = np.zeros((size, size), dtype=float)
                for r in range(size):
                    for c in range(size):
                        if (r, c) in walls:
                            grid[r, c] = np.nan
                        elif q_table:
                            idx = rollout_env.encode((r, c))
                            grid[r, c] = max(q_table[idx])
                cmap = ax.imshow(grid, cmap="YlGnBu", origin="upper")
                for wr, wc in walls:
                    ax.add_patch(__import__("matplotlib").patches.Rectangle((wc - 0.5, wr - 0.5), 1, 1, color="#24272d"))
                if q_table:
                    deltas = {0: (0, -0.28), 1: (0.28, 0), 2: (0, 0.28), 3: (-0.28, 0)}
                    for r in range(size):
                        for c in range(size):
                            if (r, c) in walls or (r, c) == goal:
                                continue
                            idx = rollout_env.encode((r, c))
                            best_a = int(np.argmax(q_table[idx]))
                            dx, dy = deltas.get(best_a, (0, 0))
                            ax.arrow(c, r, dx, dy, head_width=0.14, head_length=0.12, fc="#1f2937", ec="#1f2937", alpha=0.65)
                if len(trajectory) >= 2:
                    ys = [pt[0] for pt in trajectory]
                    xs = [pt[1] for pt in trajectory]
                    ax.plot(xs, ys, color="#ef4444", linewidth=2.4, label="greedy rollout")
                ax.scatter([start[1]], [start[0]], color="#10b981", s=80, zorder=5, label="start")
                ax.scatter([goal[1]], [goal[0]], color="#f59e0b", marker="*", s=130, zorder=5, label="goal")
                ax.set_xticks(range(size))
                ax.set_yticks(range(size))
                ax.set_xlim(-0.5, size - 0.5)
                ax.set_ylim(size - 0.5, -0.5)
                return cmap

            s.figure("rl_policy_map.png", _draw_maze_policy, title=f"Learned Q-learning policy ({size}x{size} maze)", xlabel="col", ylabel="row")

            # Fast numpy-rendered 2D agent rollout animation for immediate visual playback
            cell_px = max(24, min(48, 320 // max(1, size)))
            img_size = ((cell_px * size + 1) // 2) * 2
            base_frame = np.full((img_size, img_size, 3), 245, dtype=np.uint8)
            for r in range(size):
                for c in range(size):
                    y0, y1 = r * cell_px, (r + 1) * cell_px
                    x0, x1 = c * cell_px, (c + 1) * cell_px
                    if (r, c) in walls:
                        base_frame[y0:y1, x0:x1] = (40, 44, 52)
                    elif (r, c) == goal:
                        base_frame[y0:y1, x0:x1] = (245, 196, 81)
                    elif (r, c) == start:
                        base_frame[y0:y1, x0:x1] = (210, 240, 224)
                    # Grid border lines
                    base_frame[y0:y0 + 1, x0:x1] = (210, 214, 220)
                    base_frame[y0:y1, x0:x0 + 1] = (210, 214, 220)
            rollout_frames = []
            visited: list[list[int]] = []
            for pt in trajectory:
                visited.append(pt)
                frame = base_frame.copy()
                for vr, vc in visited[:-1]:
                    cy = vr * cell_px + cell_px // 2
                    cx = vc * cell_px + cell_px // 2
                    rad = max(2, cell_px // 6)
                    frame[cy - rad:cy + rad, cx - rad:cx + rad] = (59, 130, 246)
                ar, ac = pt
                cy = ar * cell_px + cell_px // 2
                cx = ac * cell_px + cell_px // 2
                rad = max(4, cell_px // 3)
                frame[cy - rad:cy + rad, cx - rad:cx + rad] = (220, 38, 38)
                rollout_frames.append(frame)
            while rollout_frames and len(rollout_frames) < 16:
                rollout_frames.append(rollout_frames[-1])
            s.video("rl_maze_rollout.mp4", rollout_frames, fps=8)
            _write_maze_replay_html(s.path("rl_maze_replay.html"), maze_payload)
            s._note("rl_maze_replay.html")
        elif task == "point_navigation":
            _render_point_rollout_artifacts(s, factory, trained.policy, seed)
        elif task == "biped":
            _render_biped_rollout_artifacts(s, factory, trained.policy, seed)
        elif task == "project_world":
            try:
                from agentforge import record_rollout_replay
                eval_env = factory()
                try:
                    record_rollout_replay(eval_env, trained.policy, s.path("rl_mujoco_replay.html"), max_steps=150, seed=seed)
                    s._note("rl_mujoco_replay.html")
                finally:
                    eval_env.close()
            except Exception as exc:
                s.progress(f"rl_mujoco_replay.html skipped: {type(exc).__name__}")
        rows = [["trained", ev.get("success_rate"), ev.get("mean_return"), ev.get("mean_steps")]]
        if base:
            rows.append(["random", base.get("success_rate"), base.get("mean_return"), base.get("mean_steps")])
        s.save_table("rl_results.md", ["policy", "success rate", "mean return", "mean steps"], rows, title=f"{task}: held-out seeds")
        try:
            trained.policy.save(str(out / "rl_policy"))
            s._note("rl_policy")
        except Exception:
            pass
        metrics = {"success_rate": ev.get("success_rate"), "mean_return": ev.get("mean_return")}
        s.record("rl", {"task": task, "algorithm": algo}, task, {"seeds": len(seeds)}, metrics, seed=seed, stage="evaluation")
        s.save_table("rl_summary.md", ["Policy", "Success rate", "Mean return"], [
            *([["Random baseline", f"{base['success_rate']:.0%}", f"{base.get('mean_return', 0):.2f}"]] if base and base.get("success_rate") is not None else []),
            [f"Trained ({algo})", f"{ev.get('success_rate', 0):.0%}", f"{ev.get('mean_return', 0):.2f}"],
        ], title=f"{algo} on {task}")
        nums = [
            (f"{ev.get('success_rate', 0):.0%}", "Trained success"),
            (f"{ev.get('mean_return', 0):.2f}", "Mean return"),
            (str(len(seeds)), "Held-out seeds"),
        ]
        if base and base.get("success_rate") is not None:
            nums.insert(1, (f"{base['success_rate']:.0%}", "Random baseline"))
        s.headline(nums)
        cmp = f" The random baseline reached {base['success_rate']:.0%}." if base and base.get("success_rate") is not None else ""
        return s.finish(f"{algo} on {task}: success rate {ev.get('success_rate', 0):.0%}, mean return {ev.get('mean_return', 0):.2f} over {len(seeds)} held-out seeds.{cmp}", evaluation=ev, baseline=base)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_rl_training(task: str = "maze", size: int = 8, wall_density: float = 0.18, episodes: int = 1500,
                            timesteps: int = 20000, algorithm: str = "", seed: int = 0) -> str:
            """Train a reinforcement-learning policy and test it on held-out seeds.

            Args:
                task: 'maze' (Q-learning), 'point_navigation' (PPO/SAC), 'biped' (BipedTerrain Q-learning), or 'project_world' (PPO/SAC on MuJoCo world.xml).
                size: Maze side length (4-20).
                wall_density: Fraction of maze cells that are walls (0-0.35).
                episodes: Q-learning episodes (50-20000).
                timesteps: PPO/SAC timesteps (2048-300000).
                algorithm: Optional continuous algorithm override ('ppo' or 'sac') for point_navigation and project_world.
                seed: Random seed.
            """
            return json.dumps(wf.run(ctx, task=task, size=size, wall_density=wall_density, episodes=episodes, timesteps=timesteps, algorithm=algorithm, seed=seed), indent=2, default=str)
        return run_rl_training
