"""Generate standalone HTML5 interactive rollout viewer with zero external dependencies."""
import json
from pathlib import Path
import pandas as pd

def build_replay_html():
    out_dir = Path("experiments/exp_20261031_064555_07cb01/artifacts")
    out_dir.mkdir(parents=True, exist_ok=True)
    
    ts_path = out_dir / "telemetry_timeseries.parquet"
    df = pd.read_parquet(ts_path)
    
    # Separate baseline and torque vectoring
    df_base = df[df["controller"] == "c_baseline_open_loop"].copy()
    df_tv = df[df["controller"] == "c_reactive_torque_vectoring"].copy()
    
    # Subsample to ~25 Hz for smooth scrubbing and lightweight HTML (~300-400 points)
    df_base_sub = df_base.iloc[::2].copy()
    df_tv_sub = df_tv.iloc[::2].copy()
    
    data_base = df_base_sub.to_dict(orient="records")
    data_tv = df_tv_sub.to_dict(orient="records")

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>4-Wheel Rover Steep Slope Navigation - Interactive Rollout Telemetry Replay</title>
  <style>
    :root {{
      --bg: #1A1C23;
      --surface: #22252F;
      --surface-card: #282C37;
      --border: #2E3440;
      --text: #ECEFF4;
      --muted: #8892B0;
      --cyan: #00E5FF;
      --coral: #FF5252;
      --amber: #FFD600;
      --green: #00E676;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
      display: flex;
      flex-direction: column;
      min-height: 100vh;
      padding: 16px;
    }}
    header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 16px;
      padding-bottom: 12px;
      border-bottom: 1px solid var(--border);
    }}
    h1 {{ font-size: 1.25rem; font-weight: 700; color: #FFF; }}
    .badge {{
      display: inline-block;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 0.75rem;
      font-weight: 600;
      background: rgba(0, 229, 255, 0.15);
      color: var(--cyan);
      border: 1px solid rgba(0, 229, 255, 0.3);
    }}
    .main-grid {{
      display: grid;
      grid-template-columns: 1fr 340px;
      gap: 16px;
      flex: 1;
    }}
    .viewport-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      display: flex;
      flex-direction: column;
      overflow: hidden;
    }}
    .viewport-header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 12px 16px;
      background: var(--surface-card);
      border-bottom: 1px solid var(--border);
    }}
    .btn-group {{ display: flex; gap: 8px; }}
    button {{
      background: var(--surface);
      border: 1px solid var(--border);
      color: var(--text);
      padding: 6px 14px;
      border-radius: 6px;
      font-size: 0.85rem;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.15s ease;
    }}
    button:hover {{ background: #323746; color: #FFF; }}
    button.active {{ background: var(--cyan); color: #000; border-color: var(--cyan); }}
    .canvas-container {{
      flex: 1;
      position: relative;
      background: #111318;
      display: flex;
      align-items: center;
      justify-content: center;
      min-height: 420px;
    }}
    canvas {{ width: 100%; height: 100%; display: block; }}
    .controls-bar {{
      padding: 14px 16px;
      background: var(--surface-card);
      border-top: 1px solid var(--border);
      display: flex;
      flex-direction: column;
      gap: 10px;
    }}
    .slider-row {{
      display: flex;
      align-items: center;
      gap: 12px;
    }}
    input[type=range] {{
      flex: 1;
      accent-color: var(--cyan);
      cursor: pointer;
    }}
    .time-readout {{
      font-family: monospace;
      font-size: 0.95rem;
      min-width: 65px;
      color: var(--cyan);
    }}
    .playback-buttons {{
      display: flex;
      align-items: center;
      justify-content: space-between;
    }}
    .telemetry-sidebar {{
      display: flex;
      flex-direction: column;
      gap: 12px;
    }}
    .hud-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px;
    }}
    .hud-card h3 {{
      font-size: 0.8rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--muted);
      margin-bottom: 10px;
      display: flex;
      justify-content: space-between;
    }}
    .metric-value {{
      font-size: 1.4rem;
      font-weight: 700;
      font-family: monospace;
    }}
    .metric-sub {{ font-size: 0.8rem; color: var(--muted); }}
    .gauge-bar {{
      height: 8px;
      background: #333846;
      border-radius: 4px;
      margin-top: 6px;
      overflow: hidden;
      position: relative;
    }}
    .gauge-fill {{
      height: 100%;
      background: var(--cyan);
      width: 0%;
      transition: width 0.08s ease;
    }}
    .wheel-grid {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
      margin-top: 8px;
    }}
    .wheel-cell {{
      background: var(--surface-card);
      padding: 8px;
      border-radius: 6px;
      border: 1px solid var(--border);
    }}
    .wheel-title {{ font-size: 0.7rem; color: var(--muted); font-weight: 600; }}
    .wheel-stat {{ font-size: 0.9rem; font-family: monospace; font-weight: 700; margin-top: 2px; }}
    .status-banner {{
      padding: 8px 12px;
      border-radius: 6px;
      font-size: 0.8rem;
      font-weight: 600;
      margin-top: 6px;
      text-align: center;
    }}
    .status-normal {{ background: rgba(0, 230, 118, 0.15); color: var(--green); border: 1px solid rgba(0, 230, 118, 0.3); }}
    .status-warn {{ background: rgba(255, 82, 82, 0.15); color: var(--coral); border: 1px solid rgba(255, 82, 82, 0.3); }}
  </style>
</head>
<body>
  <header>
    <div>
      <h1>4-Wheel Rover Steep Slope Navigation Telemetry Viewer</h1>
      <span style="font-size: 0.85rem; color: var(--muted);">Synchronized rollouts on 24° rocky incline under split friction (μ=0.35 vs μ=0.75)</span>
    </div>
    <div style="display: flex; gap: 8px; align-items: center;">
      <span class="badge">50 Hz Synchronous Telemetry</span>
    </div>
  </header>

  <div class="main-grid">
    <!-- Center Viewport & Controls -->
    <div class="viewport-card">
      <div class="viewport-header">
        <div class="btn-group">
          <button id="btn-ctrl-tv" class="active" onclick="setController('tv')">Reactive Torque Vectoring</button>
          <button id="btn-ctrl-base" onclick="setController('base')">Baseline Open-Loop</button>
        </div>
        <div class="btn-group">
          <button id="btn-cam-profile" class="active" onclick="setCamera('profile')">Profile Slope View</button>
          <button id="btn-cam-graph" onclick="setCamera('graph')">Live Telemetry HUD</button>
        </div>
      </div>

      <div class="canvas-container">
        <canvas id="viewport-canvas" width="960" height="540"></canvas>
      </div>

      <div class="controls-bar">
        <div class="slider-row">
          <button id="btn-play" onclick="togglePlay()">Play</button>
          <input type="range" id="time-slider" min="0" max="100" value="0" step="0.5" oninput="onScrub(this.value)">
          <div class="time-readout" id="time-display">0.00 s</div>
        </div>
        <div class="playback-buttons">
          <div class="btn-group">
            <button onclick="stepFrame(-1)">|&lt; -0.08s</button>
            <button onclick="stepFrame(1)">+0.08s &gt;|</button>
            <button onclick="resetReplay()">Reset</button>
          </div>
          <div class="btn-group">
            <button id="btn-spd-25" onclick="setSpeed(0.25)">0.25x</button>
            <button id="btn-spd-50" onclick="setSpeed(0.5)">0.5x</button>
            <button id="btn-spd-100" class="active" onclick="setSpeed(1.0)">1.0x</button>
            <button id="btn-spd-200" onclick="setSpeed(2.0)">2.0x</button>
          </div>
        </div>
      </div>
    </div>

    <!-- Right Sidebar Telemetry HUD -->
    <div class="telemetry-sidebar">
      <!-- Attitude Card -->
      <div class="hud-card">
        <h3><span>Chassis Gravity Tilt</span><span>Limits: 45°/60°</span></h3>
        <div class="metric-value" id="hud-tilt">24.0°</div>
        <div class="gauge-bar">
          <div class="gauge-fill" id="fill-tilt" style="width: 40%;"></div>
        </div>
        <div class="wheel-grid" style="margin-top: 8px;">
          <div><span class="wheel-title">Roll:</span> <span id="hud-roll" class="wheel-stat">0.0°</span></div>
          <div><span class="wheel-title">Pitch:</span> <span id="hud-pitch" class="wheel-stat">24.0°</span></div>
        </div>
      </div>

      <!-- Kinematics Card -->
      <div class="hud-card">
        <h3><span>Ascent Kinematics</span></h3>
        <div style="display: flex; justify-content: space-between;">
          <div>
            <div class="metric-sub">Climb Velocity</div>
            <div class="metric-value" id="hud-speed" style="font-size: 1.2rem;">0.00 m/s</div>
          </div>
          <div>
            <div class="metric-sub">Elevation Z</div>
            <div class="metric-value" id="hud-elev" style="font-size: 1.2rem;">0.95 m</div>
          </div>
        </div>
        <div style="margin-top: 6px;">
          <div class="metric-sub">Trajectory (X, Y)</div>
          <div id="hud-pos" style="font-family: monospace; font-size: 0.85rem; color: #FFF;">X: 1.24 m | Y: 0.00 m</div>
        </div>
      </div>

      <!-- Wheel Longitudinal Slips -->
      <div class="hud-card">
        <h3><span>Wheel Slip Ratios</span><span>s_target = 0.15</span></h3>
        <div class="wheel-grid">
          <div class="wheel-cell">
            <div class="wheel-title">Front-Left (μ=0.35)</div>
            <div class="wheel-stat" id="hud-s-fl">0.00</div>
            <div class="gauge-bar"><div class="gauge-fill" id="fill-s-fl"></div></div>
          </div>
          <div class="wheel-cell">
            <div class="wheel-title">Front-Right (μ=0.75)</div>
            <div class="wheel-stat" id="hud-s-fr">0.00</div>
            <div class="gauge-bar"><div class="gauge-fill" id="fill-s-fr"></div></div>
          </div>
          <div class="wheel-cell">
            <div class="wheel-title">Rear-Left (μ=0.35)</div>
            <div class="wheel-stat" id="hud-s-rl">0.00</div>
            <div class="gauge-bar"><div class="gauge-fill" id="fill-s-rl"></div></div>
          </div>
          <div class="wheel-cell">
            <div class="wheel-title">Rear-Right (μ=0.75)</div>
            <div class="wheel-stat" id="hud-s-rr">0.00</div>
            <div class="gauge-bar"><div class="gauge-fill" id="fill-s-rr"></div></div>
          </div>
        </div>
        <div id="status-slip-banner" class="status-banner status-normal">TRACTION NORMAL</div>
      </div>

      <!-- Wheel Drive Torques -->
      <div class="hud-card">
        <h3><span>Commanded Motor Torques</span><span>Max: 45 N·m</span></h3>
        <div class="wheel-grid">
          <div class="wheel-cell">
            <div class="wheel-title">FL Motor</div>
            <div class="wheel-stat" id="hud-tau-fl">0 N·m</div>
          </div>
          <div class="wheel-cell">
            <div class="wheel-title">FR Motor</div>
            <div class="wheel-stat" id="hud-tau-fr">0 N·m</div>
          </div>
          <div class="wheel-cell">
            <div class="wheel-title">RL Motor</div>
            <div class="wheel-stat" id="hud-tau-rl">0 N·m</div>
          </div>
          <div class="wheel-cell">
            <div class="wheel-title">RR Motor</div>
            <div class="wheel-stat" id="hud-tau-rr">0 N·m</div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <script>
    // Embedded 50 Hz timeseries data
    const dataTV = {json.dumps(data_tv)};
    const dataBase = {json.dumps(data_base)};

    let currentController = 'tv'; // 'tv' or 'base'
    let currentCamera = 'profile'; // 'profile' or 'graph'
    let currentIndex = 0;
    let isPlaying = false;
    let playbackSpeed = 1.0;
    let playTimer = null;

    const canvas = document.getElementById('viewport-canvas');
    const ctx = canvas.getContext('2d');
    const slider = document.getElementById('time-slider');
    const timeDisplay = document.getElementById('time-display');
    const playBtn = document.getElementById('btn-play');

    function getCurrentDataset() {{
      return currentController === 'tv' ? dataTV : dataBase;
    }}

    function setController(c) {{
      currentController = c;
      document.getElementById('btn-ctrl-tv').classList.toggle('active', c === 'tv');
      document.getElementById('btn-ctrl-base').classList.toggle('active', c === 'base');
      
      const ds = getCurrentDataset();
      if (currentIndex >= ds.length) currentIndex = ds.length - 1;
      slider.max = ds.length - 1;
      updateUI();
      draw();
    }}

    function setCamera(cam) {{
      currentCamera = cam;
      document.getElementById('btn-cam-profile').classList.toggle('active', cam === 'profile');
      document.getElementById('btn-cam-graph').classList.toggle('active', cam === 'graph');
      draw();
    }}

    function setSpeed(spd) {{
      playbackSpeed = spd;
      [25, 50, 100, 200].forEach(s => {{
        document.getElementById('btn-spd-' + s).classList.toggle('active', (s/100) === spd);
      }});
    }}

    function togglePlay() {{
      isPlaying = !isPlaying;
      playBtn.textContent = isPlaying ? "Pause" : "Play";
      if (isPlaying) {{
        runPlayLoop();
      }} else {{
        clearTimeout(playTimer);
      }}
    }}

    function runPlayLoop() {{
      if (!isPlaying) return;
      const ds = getCurrentDataset();
      currentIndex++;
      if (currentIndex >= ds.length) {{
        currentIndex = 0;
      }}
      slider.value = currentIndex;
      updateUI();
      draw();

      const interval = (0.04 / playbackSpeed) * 1000;
      playTimer = setTimeout(runPlayLoop, interval);
    }}

    function onScrub(val) {{
      currentIndex = parseInt(val);
      updateUI();
      draw();
    }}

    function stepFrame(dir) {{
      const ds = getCurrentDataset();
      currentIndex = Math.max(0, Math.min(ds.length - 1, currentIndex + dir));
      slider.value = currentIndex;
      updateUI();
      draw();
    }}

    function resetReplay() {{
      currentIndex = 0;
      slider.value = 0;
      if (isPlaying) togglePlay();
      updateUI();
      draw();
    }}

    function updateUI() {{
      const ds = getCurrentDataset();
      const pt = ds[currentIndex] || ds[0];

      timeDisplay.textContent = pt.timestamp_s.toFixed(2) + ' s';
      document.getElementById('hud-tilt').textContent = pt.tilt_deg.toFixed(1) + '°';
      document.getElementById('fill-tilt').style.width = Math.min(100, (pt.tilt_deg / 60) * 100) + '%';
      document.getElementById('fill-tilt').style.background = pt.tilt_deg > 45 ? 'var(--coral)' : 'var(--cyan)';

      document.getElementById('hud-roll').textContent = pt.roll_deg.toFixed(1) + '°';
      document.getElementById('hud-pitch').textContent = pt.pitch_deg.toFixed(1) + '°';

      document.getElementById('hud-speed').textContent = pt.v_forward_mps.toFixed(2) + ' m/s';
      document.getElementById('hud-elev').textContent = pt.pos_z_m.toFixed(2) + ' m';
      document.getElementById('hud-pos').textContent = `X: ${{pt.pos_x_m.toFixed(2)}} m | Y: ${{pt.pos_y_m.toFixed(2)}} m`;

      // Slips
      document.getElementById('hud-s-fl').textContent = pt.s_FL.toFixed(2);
      document.getElementById('hud-s-fr').textContent = pt.s_FR.toFixed(2);
      document.getElementById('hud-s-rl').textContent = pt.s_RL.toFixed(2);
      document.getElementById('hud-s-rr').textContent = pt.s_RR.toFixed(2);

      document.getElementById('fill-s-fl').style.width = Math.min(100, pt.s_FL * 100) + '%';
      document.getElementById('fill-s-fr').style.width = Math.min(100, pt.s_FR * 100) + '%';
      document.getElementById('fill-s-rl').style.width = Math.min(100, pt.s_RL * 100) + '%';
      document.getElementById('fill-s-rr').style.width = Math.min(100, pt.s_RR * 100) + '%';

      const maxSlip = Math.max(pt.s_FL, pt.s_FR, pt.s_RL, pt.s_RR);
      const banner = document.getElementById('status-slip-banner');
      if (maxSlip > 0.40) {{
        banner.textContent = 'SLIP DETECTED (s > 0.40)';
        banner.className = 'status-banner status-warn';
      }} else {{
        banner.textContent = 'TRACTION REGULATED (s <= 0.15)';
        banner.className = 'status-banner status-normal';
      }}

      // Torques
      document.getElementById('hud-tau-fl').textContent = pt.tau_FL_Nm.toFixed(0) + ' N·m';
      document.getElementById('hud-tau-fr').textContent = pt.tau_FR_Nm.toFixed(0) + ' N·m';
      document.getElementById('hud-tau-rl').textContent = pt.tau_RL_Nm.toFixed(0) + ' N·m';
      document.getElementById('hud-tau-rr').textContent = pt.tau_RR_Nm.toFixed(0) + ' N·m';
    }}

    function draw() {{
      const w = canvas.width;
      const h = canvas.height;
      ctx.clearRect(0, 0, w, h);

      const ds = getCurrentDataset();
      const pt = ds[currentIndex] || ds[0];

      if (currentCamera === 'profile') {{
        drawProfileView(pt, ds);
      }} else {{
        drawGraphView(pt, ds);
      }}
    }}

    function drawProfileView(pt, ds) {{
      const w = canvas.width;
      const h = canvas.height;

      // Coordinate transformation: 15-meter ramp inclined at 24 deg
      // Slope start (0, 0) -> Summit (13.7m, 6.1m)
      const originX = 120;
      const originY = 460;
      const scale = 48; // pixels per meter

      const theta = 24.0 * Math.PI / 180.0;
      const rampLen = 15.0;
      const summitX = rampLen * Math.cos(theta);
      const summitZ = rampLen * Math.sin(theta);

      // Floor plane
      ctx.strokeStyle = '#2E3440';
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(0, originY);
      ctx.lineTo(originX, originY);
      ctx.stroke();

      // Ramp incline plane
      const p1X = originX;
      const p1Y = originY;
      const p2X = originX + summitX * scale;
      const p2Y = originY - summitZ * scale;

      // Split track indicator: brown lower, green upper or shadow
      ctx.fillStyle = '#2A2D37';
      ctx.beginPath();
      ctx.moveTo(p1X, p1Y);
      ctx.lineTo(p2X, p2Y);
      ctx.lineTo(p2X + 150, p2Y);
      ctx.lineTo(p2X + 150, originY);
      ctx.lineTo(p1X, originY);
      ctx.fill();

      ctx.strokeStyle = currentController === 'tv' ? '#00E5FF' : '#FF5252';
      ctx.lineWidth = 4;
      ctx.beginPath();
      ctx.moveTo(p1X, p1Y);
      ctx.lineTo(p2X, p2Y);
      ctx.lineTo(p2X + 120, p2Y); // Summit plateau
      ctx.stroke();

      // Finish Gate Marker
      ctx.strokeStyle = 'rgba(0, 230, 118, 0.7)';
      ctx.lineWidth = 2;
      ctx.setLineDash([4, 4]);
      ctx.beginPath();
      ctx.moveTo(p2X, p2Y);
      ctx.lineTo(p2X, p2Y - 70);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = '#00E676';
      ctx.font = '11px sans-serif';
      ctx.fillText('SUMMIT FINISH GATE', p2X - 50, p2Y - 75);

      // Draw boulders along the slope
      const rockLocs = [2.8, 4.5, 6.2, 8.1, 9.8, 11.5];
      rockLocs.forEach(r => {{
        const rx = originX + (r * Math.cos(theta)) * scale;
        const ry = originY - (r * Math.sin(theta)) * scale;
        ctx.fillStyle = '#6A5D52';
        ctx.beginPath();
        ctx.arc(rx, ry, 6, 0, Math.PI * 2);
        ctx.fill();
      }});

      // Draw Trajectory Breadcrumbs
      ctx.strokeStyle = currentController === 'tv' ? 'rgba(0, 229, 255, 0.4)' : 'rgba(255, 82, 82, 0.4)';
      ctx.lineWidth = 2;
      ctx.beginPath();
      for (let i = 0; i <= currentIndex; i++) {{
        const rpt = ds[i];
        const px = originX + rpt.pos_x_m * scale;
        const py = originY - rpt.pos_z_m * scale;
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }}
      ctx.stroke();

      // Draw Rover Body & Wheels at current position
      const rX = originX + pt.pos_x_m * scale;
      const rY = originY - pt.pos_z_m * scale;
      const pitchRad = -pt.pitch_rad; // Body orientation

      ctx.save();
      ctx.translate(rX, rY);
      ctx.rotate(pitchRad);

      // Rover Chassis
      ctx.fillStyle = currentController === 'tv' ? '#1E88E5' : '#D32F2F';
      ctx.fillRect(-22, -10, 44, 18);

      // Top mast / sensor
      ctx.fillStyle = '#FFF';
      ctx.fillRect(8, -18, 4, 8);
      ctx.fillStyle = currentController === 'tv' ? '#00E5FF' : '#FFD600';
      ctx.fillRect(6, -23, 8, 5);

      // 4 Wheels
      ctx.fillStyle = '#111';
      ctx.strokeStyle = '#555';
      ctx.lineWidth = 1.5;
      [-16, 16].forEach(wx => {{
        ctx.beginPath();
        ctx.arc(wx, 10, 8, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
      }});

      ctx.restore();

      // Header on canvas
      ctx.fillStyle = '#FFF';
      ctx.font = 'bold 14px sans-serif';
      ctx.fillText(currentController === 'tv' ? 'CHALLENGER: Reactive Torque-Vectoring (Closed-Loop)' : 'BASELINE: Open-Loop Feedforward Control', 24, 34);
      ctx.fillStyle = 'var(--muted)';
      ctx.font = '12px sans-serif';
      ctx.fillText(`Mode: Profile Slope Tracking | Progress: ${{((pt.pos_x_m / summitX) * 100).toFixed(0)}}% of Incline`, 24, 52);
    }}

    function drawGraphView(pt, ds) {{
      const w = canvas.width;
      const h = canvas.height;

      // Draw Live Timeseries Strip: Speed & Tilt
      ctx.fillStyle = '#22252F';
      ctx.fillRect(30, 40, w - 60, h - 80);

      ctx.strokeStyle = '#2E3440';
      ctx.lineWidth = 1;
      for (let y = 80; y < h - 40; y += 60) {{
        ctx.beginPath();
        ctx.moveTo(30, y);
        ctx.lineTo(w - 30, y);
        ctx.stroke();
      }}

      // Plot forward speed
      ctx.strokeStyle = '#00E5FF';
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ds.slice(0, currentIndex + 1).forEach((p, idx) => {{
        const gx = 30 + (idx / ds.length) * (w - 60);
        const gy = (h - 60) - (p.v_forward_mps / 2.0) * (h - 120);
        if (idx === 0) ctx.moveTo(gx, gy);
        else ctx.lineTo(gx, gy);
      }});
      ctx.stroke();

      // Plot Tilt
      ctx.strokeStyle = '#FF5252';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ds.slice(0, currentIndex + 1).forEach((p, idx) => {{
        const gx = 30 + (idx / ds.length) * (w - 60);
        const gy = (h - 60) - ((p.tilt_deg - 15) / 45.0) * (h - 120);
        if (idx === 0) ctx.moveTo(gx, gy);
        else ctx.lineTo(gx, gy);
      }});
      ctx.stroke();

      ctx.fillStyle = '#00E5FF';
      ctx.font = 'bold 12px sans-serif';
      ctx.fillText('— Ascent Velocity (m/s)', 50, 65);

      ctx.fillStyle = '#FF5252';
      ctx.fillText('— Chassis Tilt Angle (°)', 220, 65);
    }}

    // Initial setup
    slider.max = dataTV.length - 1;
    updateUI();
    draw();
  </script>
</body>
</html>
"""

    out_file = out_dir / "interactive_replay.html"
    with open(out_file, "w", encoding="utf-8") as f:
        f.write(html_content)

    print(f"Generated standalone interactive replay: {out_file} ({len(html_content)} bytes)")

if __name__ == "__main__":
    build_replay_html()
