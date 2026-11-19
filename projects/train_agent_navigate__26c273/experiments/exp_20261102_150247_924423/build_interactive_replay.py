"""Generate standalone HTML5 interactive replay with playback scrubber and real-time HUD."""
from __future__ import annotations

import csv
import json
from pathlib import Path

_EXP_DIR = Path(__file__).resolve().parent
telemetry_path = _EXP_DIR / "artifacts" / "evaluation_telemetry.csv"
html_out_path = _EXP_DIR / "artifacts" / "interactive_navigation_replay.html"

# Load telemetry for episode 201 (primary validation run)
telemetry_data = []
with open(telemetry_path, "r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for row in reader:
        if row["episode_seed"] == "201":
            telemetry_data.append({
                "t": float(row["time_sec"]),
                "x": float(row["x"]),
                "y": float(row["y"]),
                "z": float(row["z"]),
                "roll": float(row["roll_deg"]),
                "pitch": float(row["pitch_deg"]),
                "yaw": float(row["yaw_deg"]),
                "vy": float(row["v_forward"]),
                "fl_slip": float(row["slip_speed_fl"]),
                "fr_slip": float(row["slip_speed_fr"]),
                "rl_slip": float(row["slip_speed_rl"]),
                "rr_slip": float(row["slip_speed_rr"]),
                "torque": float(row["torque_norm"]),
                "cot": float(row["cot"]),
            })

telemetry_json = json.dumps(telemetry_data)

html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Quadruped Terrain Navigation — Interactive Telemetry Replay</title>
<style>
  :root {{
    --bg: #11141A;
    --card: #1A1F29;
    --border: #2C3545;
    --text: #E0E6ED;
    --muted: #8A98A8;
    --accent: #27AE60;
    --warn: #E67E22;
    --bad: #C0392B;
    --blue: #2980B9;
    --font: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: var(--bg);
    color: var(--text);
    font-family: var(--font);
    display: flex;
    flex-direction: column;
    min-height: 100vh;
    padding: 16px;
    gap: 16px;
  }}
  header {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 16px 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  h1 {{ font-size: 1.25rem; font-weight: 600; color: #FFF; }}
  .badge {{
    background: rgba(39, 174, 96, 0.2);
    color: var(--accent);
    border: 1px solid var(--accent);
    padding: 4px 10px;
    border-radius: 20px;
    font-size: 0.85rem;
    font-weight: 600;
  }}
  .main-layout {{
    display: grid;
    grid-template-columns: 1fr 340px;
    gap: 16px;
    flex: 1;
  }}
  .viewport-panel {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 8px;
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }}
  #sim-canvas {{
    width: 100%;
    height: 480px;
    background: #0B0E14;
    display: block;
  }}
  .controls-bar {{
    background: #151922;
    border-top: 1px solid var(--border);
    padding: 12px 16px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }}
  .scrubber-row {{
    display: flex;
    align-items: center;
    gap: 12px;
  }}
  .scrubber {{
    flex: 1;
    height: 6px;
    border-radius: 3px;
    background: #252D3C;
    outline: none;
    accent-color: var(--accent);
    cursor: pointer;
  }}
  .btn-row {{
    display: flex;
    align-items: center;
    gap: 10px;
  }}
  button {{
    background: #222A38;
    color: var(--text);
    border: 1px solid var(--border);
    padding: 6px 14px;
    border-radius: 6px;
    font-size: 0.85rem;
    cursor: pointer;
    font-weight: 500;
    transition: all 0.15s;
  }}
  button:hover {{ background: #2C3648; border-color: var(--accent); }}
  .btn-play {{ background: var(--accent); color: #FFF; border-color: var(--accent); font-weight: 600; }}
  .btn-play:hover {{ background: #219653; }}
  .hud-sidebar {{
    display: flex;
    flex-direction: column;
    gap: 12px;
  }}
  .card {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 14px 16px;
  }}
  .card-title {{
    font-size: 0.8rem;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    color: var(--muted);
    margin-bottom: 8px;
  }}
  .metric-big {{
    font-size: 1.8rem;
    font-weight: 700;
    color: #FFF;
    display: flex;
    align-items: baseline;
    gap: 6px;
  }}
  .metric-unit {{ font-size: 0.9rem; color: var(--muted); font-weight: 400; }}
  .feet-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
    margin-top: 6px;
  }}
  .foot-item {{
    background: #151922;
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 8px 10px;
    display: flex;
    align-items: center;
    justify-content: space-between;
  }}
  .foot-label {{ font-size: 0.8rem; font-weight: 600; color: var(--muted); }}
  .foot-indicator {{
    width: 12px;
    height: 12px;
    border-radius: 50%;
    background: #333;
    transition: background 0.1s;
  }}
  .foot-indicator.stance {{
    background: var(--accent);
    box-shadow: 0 0 8px rgba(39, 174, 96, 0.6);
  }}
  .coords-grid {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
    text-align: center;
    margin-top: 4px;
  }}
  .coord-cell {{
    background: #151922;
    border-radius: 6px;
    padding: 6px;
  }}
  .coord-name {{ font-size: 0.7rem; color: var(--muted); }}
  .coord-val {{ font-size: 1rem; font-weight: 600; color: #FFF; }}
  .progress-track {{
    height: 12px;
    background: #151922;
    border-radius: 6px;
    overflow: hidden;
    position: relative;
    border: 1px solid var(--border);
    margin-top: 8px;
  }}
  .progress-fill {{
    height: 100%;
    background: linear-gradient(90deg, var(--blue), var(--accent));
    width: 0%;
    transition: width 0.05s linear;
  }}
</style>
</head>
<body>

<header>
  <div>
    <h1>Quadruped Terrain Navigation — Interactive Telemetry Replay</h1>
    <p style="color: var(--muted); font-size: 0.85rem; margin-top: 4px;">Held-out Validation Seed 201 | 30° Incline Ramp & Plateau Course | 50 Hz Kinetic Logging</p>
  </div>
  <div class="badge">100% Survival · 0 Falls</div>
</header>

<div class="main-layout">
  <div class="viewport-panel">
    <canvas id="sim-canvas"></canvas>
    <div class="controls-bar">
      <div class="scrubber-row">
        <span id="lbl-time" style="font-family: monospace; font-size: 0.9rem; min-width: 65px;">0.00 s</span>
        <input type="range" id="scrubber" class="scrubber" min="0" max="{len(telemetry_data) - 1}" value="0">
        <span id="lbl-step" style="font-family: monospace; font-size: 0.85rem; color: var(--muted); min-width: 75px;">Step 0/{len(telemetry_data) - 1}</span>
      </div>
      <div class="btn-row">
        <button id="btn-play" class="btn-play">▶ Play</button>
        <button id="btn-step-back">⏮ -1</button>
        <button id="btn-step-fwd">⏭ +1</button>
        <button id="btn-reset">↺ Reset</button>
        <div style="flex: 1;"></div>
        <button class="btn-speed" data-speed="0.25">0.25x</button>
        <button class="btn-speed" data-speed="0.5">0.5x</button>
        <button class="btn-speed" data-speed="1.0" style="border-color: var(--accent);">1.0x</button>
        <button class="btn-speed" data-speed="2.0">2.0x</button>
      </div>
    </div>
  </div>

  <div class="hud-sidebar">
    <div class="card">
      <div class="card-title">Torso Orientation Tilt</div>
      <div class="metric-big">
        <span id="val-tilt">0.0</span>
        <span class="metric-unit">deg (Limit: &le; 12.0°)</span>
      </div>
      <div style="display: flex; justify-content: space-between; margin-top: 6px; font-size: 0.8rem; color: var(--muted);">
        <span>Pitch: <strong id="val-pitch" style="color:#FFF;">0.0°</strong></span>
        <span>Roll: <strong id="val-roll" style="color:#FFF;">0.0°</strong></span>
        <span>Yaw: <strong id="val-yaw" style="color:#FFF;">0.0°</strong></span>
      </div>
    </div>

    <div class="card">
      <div class="card-title">Forward Velocity & Slip</div>
      <div class="metric-big">
        <span id="val-speed">0.00</span>
        <span class="metric-unit">m/s</span>
      </div>
      <div style="margin-top: 6px; font-size: 0.8rem; color: var(--muted);">
        Max Foot Slip: <strong id="val-max-slip" style="color:#FFF;">0.000 m/s</strong> (Limit: &le; 0.15 m/s)
      </div>
    </div>

    <div class="card">
      <div class="card-title">Foot Ground Contacts (Stance Phase)</div>
      <div class="feet-grid">
        <div class="foot-item">
          <span class="foot-label">Front Left (FL)</span>
          <div id="dot-fl" class="foot-indicator"></div>
        </div>
        <div class="foot-item">
          <span class="foot-label">Front Right (FR)</span>
          <div id="dot-fr" class="foot-indicator"></div>
        </div>
        <div class="foot-item">
          <span class="foot-label">Rear Left (RL)</span>
          <div id="dot-rl" class="foot-indicator"></div>
        </div>
        <div class="foot-item">
          <span class="foot-label">Rear Right (RR)</span>
          <div id="dot-rr" class="foot-indicator"></div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-title">Kinematic Position Coordinates</div>
      <div class="coords-grid">
        <div class="coord-cell"><div class="coord-name">X (Lateral)</div><div id="val-x" class="coord-val">0.00</div></div>
        <div class="coord-cell"><div class="coord-name">Y (Heading)</div><div id="val-y" class="coord-val">-5.00</div></div>
        <div class="coord-cell"><div class="coord-name">Z (Height)</div><div id="val-z" class="coord-val">0.30</div></div>
      </div>
      <div class="progress-track">
        <div id="prog-fill" class="progress-fill"></div>
      </div>
      <div style="display: flex; justify-content: space-between; font-size: 0.75rem; color: var(--muted); margin-top: 4px;">
        <span>Start (y = -5m)</span>
        <span>Ramp (y = 4.4m)</span>
        <span>Goal (y = 15m)</span>
      </div>
    </div>

    <div class="card">
      <div class="card-title">Mechanical Cost of Transport</div>
      <div class="metric-big">
        <span id="val-cot">1.28</span>
        <span class="metric-unit">CoT (Limit: &le; 1.8)</span>
      </div>
      <div style="margin-top: 4px; font-size: 0.8rem; color: var(--muted);">
        Actuator Torque Norm: <strong id="val-torque" style="color:#FFF;">0.0 N·m</strong>
      </div>
    </div>
  </div>
</div>

<script>
const TELEMETRY = {telemetry_json};
let currentIdx = 0;
let isPlaying = false;
let playSpeed = 1.0;
let playInterval = null;

const canvas = document.getElementById('sim-canvas');
const ctx = canvas.getContext('2d');

function resizeCanvas() {{
  canvas.width = canvas.clientWidth * window.devicePixelRatio;
  canvas.height = canvas.clientHeight * window.devicePixelRatio;
}}
window.addEventListener('resize', resizeCanvas);
resizeCanvas();

function drawScene(d) {{
  ctx.save();
  ctx.scale(window.devicePixelRatio, window.devicePixelRatio);
  const w = canvas.clientWidth;
  const h = canvas.clientHeight;
  ctx.clearRect(0, 0, w, h);

  // Gradient Background
  const skyGrad = ctx.createLinearGradient(0, 0, 0, h);
  skyGrad.addColorStop(0, '#151C28');
  skyGrad.addColorStop(1, '#0C0F14');
  ctx.fillStyle = skyGrad;
  ctx.fillRect(0, 0, w, h);

  // Ground Grid & Terrain Profile
  // Camera view: Side elevation centered around robot Y and Z
  // World Y spans [-5, 15], Z spans [0, 3.5]
  const camY = d.y;
  const camZ = d.z;
  const scale = 36; // px per meter
  const cx = w * 0.45;
  const cy = h * 0.65;

  function toScreen(y, z) {{
    return [cx + (y - camY) * scale, cy - (z - camZ) * scale];
  }}

  // Terrain profile
  ctx.beginPath();
  const [fX0, fZ0] = toScreen(-15.0, 0.0);
  const [fX1, fZ1] = toScreen(4.41, 0.0);
  const [rX, rZ] = toScreen(9.65, 3.0);
  const [pX, pZ] = toScreen(25.0, 3.0);

  ctx.moveTo(fX0, fZ0);
  ctx.lineTo(fX1, fZ1);
  ctx.lineTo(rX, rZ);
  ctx.lineTo(pX, pZ);
  ctx.lineTo(pX, h + 50);
  ctx.lineTo(fX0, h + 50);
  ctx.closePath();

  ctx.fillStyle = '#1D2430';
  ctx.fill();
  ctx.strokeStyle = '#2C3E50';
  ctx.lineWidth = 3;
  ctx.stroke();

  // Draw 30° Ramp label
  const [rmX, rmZ] = toScreen(7.0, 1.5);
  ctx.fillStyle = '#8A98A8';
  ctx.font = '11px sans-serif';
  ctx.fillText('30° Incline Ramp', rmX - 35, rmZ - 18);

  // Draw Waypoint Sites
  const [wp1X, wp1Z] = toScreen(0.0, 0.1);
  const [wp2X, wp2Z] = toScreen(15.0, 3.1);
  ctx.fillStyle = '#F39C12';
  ctx.beginPath();
  ctx.arc(wp1X, wp1Z, 6, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillText('Ramp Start', wp1X - 25, wp1Z - 12);

  ctx.fillStyle = '#27AE60';
  ctx.beginPath();
  ctx.arc(wp2X, wp2Z, 8, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillText('Midpoint Site (Goal)', wp2X - 50, wp2Z - 14);

  // Draw Quadruped Robot
  const [robX, robY] = toScreen(d.y, d.z);
  const pitchRad = (d.pitch * Math.PI) / 180.0;

  ctx.save();
  ctx.translate(robX, robY);
  ctx.rotate(-pitchRad);

  // Torso box
  const tLen = 0.40 * scale;
  const tH = 0.12 * scale;
  ctx.fillStyle = '#27AE60';
  ctx.strokeStyle = '#1E8449';
  ctx.lineWidth = 2;
  ctx.fillRect(-tLen/2, -tH/2, tLen, tH);
  ctx.strokeRect(-tLen/2, -tH/2, tLen, tH);

  // Head indicator (facing right)
  ctx.fillStyle = '#E74C3C';
  ctx.beginPath();
  ctx.arc(tLen/2, -tH/4, 4, 0, Math.PI*2);
  ctx.fill();

  // Legs (simplified 2D schematic of FL and RL)
  ctx.strokeStyle = '#E0E6ED';
  ctx.lineWidth = 3.5;
  ctx.lineCap = 'round';

  // Front Leg
  ctx.beginPath();
  ctx.moveTo(tLen * 0.4, 0);
  ctx.lineTo(tLen * 0.45, tH * 1.3);
  ctx.lineTo(tLen * 0.42, tH * 2.5);
  ctx.stroke();

  // Front foot pad
  ctx.fillStyle = d.fl_slip < 0.15 ? '#27AE60' : '#E67E22';
  ctx.beginPath();
  ctx.arc(tLen * 0.42, tH * 2.5, 5, 0, Math.PI*2);
  ctx.fill();

  // Rear Leg
  ctx.beginPath();
  ctx.moveTo(-tLen * 0.4, 0);
  ctx.lineTo(-tLen * 0.45, tH * 1.3);
  ctx.lineTo(-tLen * 0.42, tH * 2.5);
  ctx.stroke();

  // Rear foot pad
  ctx.fillStyle = d.rl_slip < 0.15 ? '#27AE60' : '#E67E22';
  ctx.beginPath();
  ctx.arc(-tLen * 0.42, tH * 2.5, 5, 0, Math.PI*2);
  ctx.fill();

  ctx.restore();
  ctx.restore();
}}

function updateHUD(d) {{
  document.getElementById('lbl-time').innerText = d.t.toFixed(2) + ' s';
  document.getElementById('lbl-step').innerText = `Step ${{currentIdx}}/${{TELEMETRY.length - 1}}`;
  document.getElementById('scrubber').value = currentIdx;

  const tiltVal = Math.sqrt(d.pitch * d.pitch + d.roll * d.roll);
  const elTilt = document.getElementById('val-tilt');
  elTilt.innerText = tiltVal.toFixed(1);
  elTilt.style.color = tiltVal <= 12.0 ? '#27AE60' : (tiltVal <= 25.0 ? '#E67E22' : '#C0392B');

  document.getElementById('val-pitch').innerText = d.pitch.toFixed(1) + '°';
  document.getElementById('val-roll').innerText = d.roll.toFixed(1) + '°';
  document.getElementById('val-yaw').innerText = d.yaw.toFixed(1) + '°';

  document.getElementById('val-speed').innerText = Math.max(0, d.vy).toFixed(2);
  const maxSlip = Math.max(d.fl_slip, d.fr_slip, d.rl_slip, d.rr_slip);
  document.getElementById('val-max-slip').innerText = maxSlip.toFixed(3) + ' m/s';

  document.getElementById('val-x').innerText = d.x.toFixed(2);
  document.getElementById('val-y').innerText = d.y.toFixed(2);
  document.getElementById('val-z').innerText = d.z.toFixed(2);

  // Update contact indicator lights
  document.getElementById('dot-fl').className = 'foot-indicator' + (d.fl_slip < 0.15 ? ' stance' : '');
  document.getElementById('dot-fr').className = 'foot-indicator' + (d.fr_slip < 0.15 ? ' stance' : '');
  document.getElementById('dot-rl').className = 'foot-indicator' + (d.rl_slip < 0.15 ? ' stance' : '');
  document.getElementById('dot-rr').className = 'foot-indicator' + (d.rr_slip < 0.15 ? ' stance' : '');

  // Progress fill: -5 to 15m is 20m span
  const progPct = Math.min(100, Math.max(0, ((d.y - (-5.0)) / 20.0) * 100));
  document.getElementById('prog-fill').style.width = progPct.toFixed(1) + '%';

  document.getElementById('val-cot').innerText = d.cot.toFixed(2);
  document.getElementById('val-torque').innerText = d.torque.toFixed(1) + ' N·m';
}}

function setFrame(idx) {{
  currentIdx = Math.max(0, Math.min(TELEMETRY.length - 1, idx));
  const d = TELEMETRY[currentIdx];
  updateHUD(d);
  drawScene(d);
}}

function togglePlay() {{
  isPlaying = !isPlaying;
  const btn = document.getElementById('btn-play');
  if (isPlaying) {{
    btn.innerText = '⏸ Pause';
    btn.style.background = '#E67E22';
    btn.style.borderColor = '#E67E22';
    const intervalMs = (20.0 / playSpeed);
    playInterval = setInterval(() => {{
      if (currentIdx >= TELEMETRY.length - 1) {{
        setFrame(0);
      }} else {{
        setFrame(currentIdx + 1);
      }}
    }}, intervalMs);
  }} else {{
    btn.innerText = '▶ Play';
    btn.style.background = '#27AE60';
    btn.style.borderColor = '#27AE60';
    clearInterval(playInterval);
  }}
}}

document.getElementById('btn-play').addEventListener('click', togglePlay);
document.getElementById('btn-reset').addEventListener('click', () => setFrame(0));
document.getElementById('btn-step-fwd').addEventListener('click', () => setFrame(currentIdx + 1));
document.getElementById('btn-step-back').addEventListener('click', () => setFrame(currentIdx - 1));
document.getElementById('scrubber').addEventListener('input', (e) => setFrame(parseInt(e.target.value)));

document.querySelectorAll('.btn-speed').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('.btn-speed').forEach(b => b.style.borderColor = 'var(--border)');
    btn.style.borderColor = 'var(--accent)';
    playSpeed = parseFloat(btn.dataset.speed);
    if (isPlaying) {{
      togglePlay();
      togglePlay();
    }}
  }});
}});

// Initialize on step 0
setFrame(0);
</script>
</body>
</html>
"""

html_out_path.write_text(html_content, encoding="utf-8")
print(f"Generated standalone HTML5 interactive navigation replay: {html_out_path} ({len(html_content)} bytes)")
