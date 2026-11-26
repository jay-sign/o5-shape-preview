"""Headless visualizer and interactive replay generator for MuJoCo and agentic environments."""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path
from typing import Any, Sequence
import numpy as np


def _encode_frame_jpeg(rgb_array: np.ndarray, quality: int = 75) -> str:
    """Encode an RGB uint8 array to a base64 JPEG string."""
    try:
        from PIL import Image
        img = Image.fromarray(rgb_array.astype(np.uint8))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except ImportError:
        # Fallback to PPM/raw data URI if PIL is not installed
        h, w, c = rgb_array.shape
        ppm = f"P6\n{w} {h}\n255\n".encode("ascii") + rgb_array.astype(np.uint8).tobytes()
        return "data:image/x-portable-pixmap;base64," + base64.b64encode(ppm).decode("ascii")


def record_rollout_replay(
    env: Any,
    policy: Any,
    output_html_path: str | Path,
    *,
    max_steps: int = 300,
    camera_name: str | None = None,
    width: int = 480,
    height: int = 360,
    frame_stride: int = 2,
    seed: int = 42,
) -> Path:
    """Record an interactive HTML5 visual replay of an agent policy inside a MuJoCo environment."""
    try:
        import mujoco
    except ImportError as exc:
        raise RuntimeError("MuJoCo is required for recording visual rollouts") from exc

    target_path = Path(output_html_path).expanduser().resolve()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    model = getattr(env, "model", None)
    data = getattr(env, "data", None)
    if model is None or data is None:
        raise ValueError("environment must expose .model and .data for MuJoCo visual rendering")

    renderer = mujoco.Renderer(model, height=height, width=width)

    obs, _ = env.reset(seed=seed) if hasattr(env, "reset") else (env.reset(), {})
    frames_b64: list[str] = []
    telemetry: list[dict[str, Any]] = []

    total_reward = 0.0

    for step in range(max_steps):
        # Render frame
        if step % frame_stride == 0:
            renderer.update_scene(data, camera=camera_name if camera_name else -1)
            frame = renderer.render()
            frames_b64.append(_encode_frame_jpeg(frame))

        # Decide action
        if hasattr(policy, "predict"):
            action = policy.predict(obs)
        elif hasattr(policy, "decide"):
            from ..core import AgentContext
            dec = policy.decide(obs, AgentContext("sim", seed, step))
            action = dec.action
        elif callable(policy):
            action = policy(obs)
        else:
            action = 0

        # Step environment
        res = env.step(action)
        if hasattr(res, "observation"):
            obs = res.observation
            reward = float(res.reward)
            done = res.terminated or res.truncated
        elif isinstance(res, tuple) and len(res) == 5:
            obs, reward, term, trunc, _ = res
            done = term or trunc
        elif isinstance(res, tuple) and len(res) == 4:
            obs, reward, done, _ = res
        else:
            break

        total_reward += reward
        telemetry.append({
            "step": step,
            "reward": round(reward, 4),
            "cum_reward": round(total_reward, 4),
            "action": [round(float(a), 3) for a in (action if isinstance(action, (list, tuple, np.ndarray)) else [action])],
        })

        if done:
            break

    # Build standalone HTML
    html_content = _build_replay_html(frames_b64, telemetry, total_reward)
    target_path.write_text(html_content, encoding="utf-8")
    return target_path


def _build_replay_html(frames: list[str], telemetry: list[dict[str, Any]], total_reward: float) -> str:
    frames_json = json.dumps(frames)
    telemetry_json = json.dumps(telemetry)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <title>Simulation replay</title>
  <style>
    :root {{ color-scheme: light dark; --serif: "Source Serif 4","Iowan Old Style",Georgia,serif; --sans: "IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif; --mono: "IBM Plex Mono",ui-monospace,"SF Mono",Menlo,monospace;
      --bg:#f4f1e8; --panel:#fbf9f3; --line:#ddd7c7; --ink:#1c1b18; --on-ink:#fbf9f3; --muted:#5c584d; --faint:#8e897a; --stage:#e9e4d6; }}
    @media (prefers-color-scheme: dark) {{ :root {{ --bg:#111316; --panel:#181b1f; --line:#2a2e34; --ink:#ebe8df; --on-ink:#14161a; --muted:#a9a597; --faint:#787569; --stage:#0e1013; }} }}
    * {{ box-sizing: border-box; }}
    body {{ font: 15px/1.5 var(--sans); background: var(--bg); color: var(--ink); margin: 0; padding: 40px 24px; display: flex; flex-direction: column; align-items: center; }}
    .container {{ max-width: 860px; width: 100%; background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: 24px; }}
    .label {{ font: 11px/1.4 var(--mono); letter-spacing: .08em; text-transform: uppercase; color: var(--faint); }}
    h1 {{ margin: 2px 0 18px; font: 600 28px/1.15 var(--serif); letter-spacing: -.01em; }}
    .viewport {{ width: 100%; background: var(--stage); border: 1px solid var(--line); border-radius: 6px; overflow: hidden; display: flex; justify-content: center; align-items: center; min-height: 360px; }}
    .viewport img {{ max-width: 100%; height: auto; display: block; }}
    .controls {{ margin-top: 18px; display: flex; flex-direction: column; gap: 14px; }}
    .slider-row {{ display: flex; align-items: center; gap: 14px; }}
    .slider-row input[type=range] {{ flex: 1; cursor: pointer; accent-color: var(--ink); }}
    #frame-counter {{ font: 12px var(--mono); color: var(--muted); min-width: 84px; text-align: right; }}
    .button-row {{ display: flex; justify-content: space-between; align-items: center; }}
    button {{ background: var(--ink); color: var(--on-ink); border: 0; padding: 9px 18px; border-radius: 6px; font: 600 13px var(--sans); cursor: pointer; }}
    button:hover {{ opacity: .88; }}
    button.ghost {{ background: transparent; color: var(--ink); border: 1px solid var(--line); margin-left: 8px; }}
    label {{ font: 12px var(--mono); color: var(--muted); margin-right: 6px; }}
    select {{ background: transparent; color: var(--ink); border: 1px solid var(--line); padding: 6px 8px; border-radius: 6px; font: 12px var(--mono); }}
    .stats-card {{ margin-top: 18px; padding-top: 16px; border-top: 1px solid var(--line); font: 12.5px var(--mono); color: var(--muted); display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }}
    .stats-card b {{ color: var(--ink); font-weight: 600; }}
  </style>
</head>
<body>
  <div class="container">
    <div class="label">Simulation replay</div>
    <h1>What the agent did</h1>
    <div class="viewport">
      <img id="viewer-img" src="" alt="Simulation frame"/>
    </div>
    <div class="controls">
      <div class="slider-row">
        <input type="range" id="frame-slider" min="0" max="{max(0, len(frames) - 1)}" value="0" />
        <span id="frame-counter">0 / {len(frames)}</span>
      </div>
      <div class="button-row">
        <div>
          <button id="play-btn">Play</button>
          <button id="reset-btn" class="ghost">Reset</button>
        </div>
        <div>
          <label for="speed-select">Speed</label>
          <select id="speed-select">
            <option value="0.5">0.5x</option>
            <option value="1.0" selected>1.0x</option>
            <option value="2.0">2.0x</option>
          </select>
        </div>
      </div>
    </div>
    <div class="stats-card">
      <div>Total return <b>{total_reward:.2f}</b></div>
      <div>Recorded frames <b>{len(frames)}</b></div>
      <div id="step-badge">Step <b>0</b></div>
    </div>
  </div>

  <script>
    const frames = {frames_json};
    const telemetry = {telemetry_json};
    const viewer = document.getElementById('viewer-img');
    const slider = document.getElementById('frame-slider');
    const counter = document.getElementById('frame-counter');
    const playBtn = document.getElementById('play-btn');
    const resetBtn = document.getElementById('reset-btn');
    const speedSelect = document.getElementById('speed-select');
    const stepBadge = document.getElementById('step-badge');

    let curIdx = 0;
    let isPlaying = false;
    let timer = null;
    let fps = 25;

    function render(idx) {{
      if (frames.length === 0) return;
      curIdx = Math.max(0, Math.min(frames.length - 1, idx));
      viewer.src = frames[curIdx];
      slider.value = curIdx;
      counter.innerText = (curIdx + 1) + ' / ' + frames.length;
      if (telemetry[curIdx]) {{
        stepBadge.innerHTML = 'Step <b>' + telemetry[curIdx].step + '</b> · return <b>' + telemetry[curIdx].cum_reward + '</b>';
      }}
    }}

    function play() {{
      if (isPlaying) return;
      isPlaying = true;
      playBtn.innerText = 'Pause';
      const speed = parseFloat(speedSelect.value);
      const interval = 1000 / (fps * speed);
      timer = setInterval(() => {{
        if (curIdx >= frames.length - 1) {{
          pause();
          return;
        }}
        render(curIdx + 1);
      }}, interval);
    }}

    function pause() {{
      isPlaying = false;
      playBtn.innerText = 'Play';
      if (timer) clearInterval(timer);
    }}

    playBtn.addEventListener('click', () => isPlaying ? pause() : play());
    resetBtn.addEventListener('click', () => {{ pause(); render(0); }});
    slider.addEventListener('input', (e) => {{ pause(); render(parseInt(e.target.value)); }});
    speedSelect.addEventListener('change', () => {{ if (isPlaying) {{ pause(); play(); }} }});

    render(0);
  </script>
</body>
</html>"""


__all__ = ["record_rollout_replay"]
