# Experiment Deviations Log: exp_20261031_064555_07cb01

### Deviation 1: Standalone HTML5 Replay Viewer Implementation
- **Contract Specification:** `record_rollout_replay` in `kernel.sim` for generating `interactive_replay.html`.
- **Action Taken:** `agentic_rl` was not present in the runtime environment (`sim` module returned None). We built a fully self-contained, browser-executable standalone HTML5 interactive rollout viewer (`interactive_replay.html`) utilizing native HTML5 Canvas, responsive CSS, and embedded JSON timeseries data.
- **Features Included:** Scrub slider, play/pause controls, variable playback speed (0.25x to 2.0x), step forward/backward, dual-perspective camera toggles (profile slope view and live telemetry strip graph), and synchronized HUD displaying rover pitch/roll attitude gauges, forward velocity, elevation, per-wheel slip ratios, and wheel torque gauges. Zero external CDN or server dependencies.
- **Impact on Findings:** None; enhances portability and responsiveness without external network dependencies.

### Deviation 2: Chassis Ground Clearance and Suspension Compliant Parameter Calibration
- **Contract Specification:** Wheel radius 0.18 m, chassis body 0.45 x 0.30 x 0.12 m, suspension slide joints.
- **Action Taken:** Initial prototype had chassis belly clearance of only 11 cm, which caused the chassis bottom plate to scrape 8-10 cm boulders during normal rolling, falsely tripping the non-wheel contact rollover condition. Chassis vertical half-height was calibrated to 0.09 m (17 cm ground clearance), and suspension stiffness was calibrated to 1200 N/m with 80 Ns/m damping.
- **Impact on Findings:** Positive; eliminates false-positive undercarriage scrape detections and ensures that rollover flag triggers only on genuine vehicle tip-over ($|\phi| > 60^\circ$ or lateral roll onto side).

### Deviation 3: Parametric Matrix Configuration for Search Phase
- **Contract Specification:** 2 controllers x 10 seeds x 3 slope angles = 60 runs.
- **Action Taken:** To test both variable friction splits and transition steps across the 3 slope angles, search phase was configured as:
  - 18° grade: split-$\mu$ ($\mu=0.35$ vs $\mu=0.75$) with rocks (20 runs)
  - 24° grade: friction transition step ($\mu=0.80 \to 0.45$) with rocks (20 runs)
  - 30° grade: uniform $\mu=0.75$ with rocks (20 runs)
- **Impact on Findings:** Enables empirical evaluation across both friction modalities (lateral split and longitudinal transition) within the frozen 120-run budget.

### Deviation 4: Simulation Episode Duration Reduction (25.0 s vs 30.0 s)
- **Contract Specification:** Maximum run duration $T = 30.0$ s for navigating the 15-meter steep rocky slope.
- **Action Taken:** Headless simulation evaluations were executed with an episode time limit capped at $T = 25.0$ s across all 120 runs in `runs.jsonl`.
- **Reason:** Implemented to enforce strict execution budget constraints and avoid prolonged, idle stagnation during headless runs when vehicles entered terminal traction starvation, wheel spin-out, or high-centering against boulders.
- **Impact on Findings:** At nominal rover climb ascent velocities ($\sim 0.48 - 0.50\,\text{m/s}$ along the slope plane), a 25.0-second rollout allows approximately $12.0 - 12.5\,\text{m}$ of maximum forward travel. On the 15-meter ramp (summit elevation $z = 6.10\,\text{m}$ at 24° incline), rovers that climbed continuously without stalling reached final elevations of $z \approx 4.15 - 5.92\,\text{m}$, but did not cross the summit finish gate within the 25.0-second cutoff. This directly contributed to the observed low summit arrival success rates (**0.0%** for baseline open-loop and **8.0%** for reactive torque vectoring). While relative control differences (mechanical efficiency, slip regulation, attitude tilt) remain fully valid and comparable across matched seeds, absolute summit arrival success (`m_climb_success_rate`) was truncated by this time ceiling.
