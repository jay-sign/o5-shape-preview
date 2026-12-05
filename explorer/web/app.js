/**
 * The explorer. Reads input, asks the server for frames, draws them.
 *
 * There is no scene here and no renderer - every pixel on screen came out of
 * Blender. The only thing this file is clever about is *which* frame to ask for,
 * because on a CPU the difference between the cheapest and the most expensive
 * frame is about three orders of magnitude.
 *
 * The ladder. One request in flight at a time, one rung per delivered frame:
 *
 *   moving        -> the motion engine at the coarsest scale
 *   input stops   -> the chosen engine, climbing 25% -> 50% -> 100%
 *   still still   -> climbing the sample ladder to the chosen level
 *   any input     -> straight back to the bottom
 *
 * A rung is only attempted once the previous one has been delivered, which is why
 * the resolution rungs are not skipped on a slow machine: the gate is the frame
 * that came back, not a timer. The `min_idle` timers are a floor for the opposite
 * case - a machine fast enough that the whole ladder would otherwise run in the
 * gap between two keystrokes.
 *
 * What this deliberately does NOT do is abort in-flight renders.
 * `bpy.ops.render.render()` cannot be interrupted, so a frame already inside the
 * worker will finish whatever the browser does. Dropping stale work is the
 * server's job (it answers 409), and keeping exactly one request in flight is what
 * makes that possible.
 */

import { Controls } from "./controls.js";

function safeGetStorage(key, fallback) {
  try {
    return localStorage.getItem(key) || fallback;
  } catch {
    return fallback;
  }
}

function safeSetStorage(key, val) {
  try {
    localStorage.setItem(key, val);
  } catch {}
}


const CANVAS_WIDTHS = [480, 640, 960, 1280, 1920];

const LOADING_MESSAGES = [
  "Warming up real-time rendering pipeline...",
  "Compiling shader graphs and materials...",
  "Parsing geometry hierarchies and instances...",
  "Evaluating terrain mesh and collision boundaries...",
  "Calculating indirect lighting and environment reflections...",
  "Amm, taking a moment longer than usual to build shaders...",
  "Loading high-detail procedural node networks...",
  "Calibrating camera optics and depth of field...",
  "Synchronizing assets with graphics engine...",
  "Generating real-time viewport cache...",
  "Almost ready, resolving light bounces...",
  "Unpacking geometry buffers for real-time streaming...",
  "Constructing spatial BVH tree for rendering...",
  "Amm, this scene has quite a bit of detail, assembling pieces...",
  "Finalizing ambient occlusion and screen-space shadows...",
  "Initializing live interactive camera controller...",
  "Optimizing render passes for smooth exploration...",
  "Baking procedural textures to memory...",
  "Just putting the finishing touches on the world lighting...",
  "Connecting render stream to live viewport...",
  "Tracing initial rays into the environment...",
  "Reconstructing atmospheric volume and fog...",
  "Amm, lots of procedural geometry here, crunching the vertices...",
  "Synthesizing material shaders across scene objects...",
  "Preparing interactive walkthrough session...",
  "Almost there, rendering the first frame...",
  "Fine-tuning exposure and color grading...",
  "Opening interactive viewport, one second...",
];

class Explorer {
  constructor() {
    this.canvas = document.getElementById("frame");
    this.ctx = this.canvas.getContext("2d", { alpha: false });
    this.stage = document.getElementById("stage");
    this.controls = new Controls(this.canvas);

    this.scene = null;
    this.engines = [];
    this.tuning = null;
    this.quality = { engine: "cycles", level: "good" };
    this.motionEngine = ""; // always same engine
    this.timeLimit = 8;
    this.renderWidth = 1280;

    this.sig = null;
    this.lastChangeAt = 0;
    this.next = 0;
    this.inFlight = false;
    this.delivered = null;
    this.frames = 0;
    this.superseded = 0;
    this.lastTick = 0;

    this.el = {
      renderModeBtn: document.getElementById("render-mode-btn"),
      renderModeLabel: document.getElementById("render-mode-label"),
      renderModePopover: document.getElementById("render-mode-popover"),
      captureWidget: document.getElementById("capture-widget"),
      capturePopover: document.getElementById("capture-popover"),
      captureSettingsBtn: document.getElementById("capture-settings-btn"),
      captureConfigSummary: document.getElementById("capture-config-summary"),
      captureResOptions: document.getElementById("capture-res-options"),
      captureQualityOptions: document.getElementById("capture-quality-options"),
      captureBtn: document.getElementById("capture-btn"),
      capturingOverlay: document.getElementById("capturing-overlay"),
      cancelCaptureBtn: document.getElementById("cancel-capture-btn"),
      overlay: document.getElementById("overlay"),
      overlayBody: document.getElementById("overlay-body"),
      firstFrameLoader: document.getElementById("first-frame-loader"),
      loaderMessage: document.getElementById("loader-message"),
    };
    this._authToken = new URLSearchParams(window.location.search).get("token") || "";
    this.captureConfig = {
      res: safeGetStorage("shape_capture_res", "2k"),
      quality: safeGetStorage("shape_capture_quality", "max"),
    };
    this._capturing = false;
    this._captureAbort = null;
    this._loadingMsgIndex = 0;
    this._loadingTimer = null;
    this._startLoadingMessageCycle();
  }

  _startLoadingMessageCycle() {
    if (!this.el.loaderMessage) return;
    this._loadingTimer = setInterval(() => {
      if (!this.el.firstFrameLoader || this.el.firstFrameLoader.classList.contains("hidden") || this.frames > 0) {
        clearInterval(this._loadingTimer);
        return;
      }
      this._loadingMsgIndex = (this._loadingMsgIndex + 1) % LOADING_MESSAGES.length;
      const nextMsg = LOADING_MESSAGES[this._loadingMsgIndex];
      this.el.loaderMessage.classList.add("switching");
      setTimeout(() => {
        if (this.el.loaderMessage) {
          this.el.loaderMessage.textContent = nextMsg;
          this.el.loaderMessage.classList.remove("switching");
        }
      }, 350);
    }, 5500);
  }

  _hideFirstFrameLoader() {
    if (this._loadingTimer) {
      clearInterval(this._loadingTimer);
      this._loadingTimer = null;
    }
    if (this.el.firstFrameLoader && !this.el.firstFrameLoader.classList.contains("hidden")) {
      this.el.firstFrameLoader.classList.add("fade-out");
      setTimeout(() => {
        if (this.el.firstFrameLoader) {
          this.el.firstFrameLoader.classList.add("hidden");
        }
      }, 400);
    }
  }

  // -- boot -----------------------------------------------------------------

  _apiFetch(url, options = {}) {
    const headers = { ...(options.headers || {}) };
    if (this._authToken) headers["X-Explorer-Token"] = this._authToken;
    return fetch(url, { ...options, headers });
  }

  async boot() {
    let data;
    try {
      const response = await this._apiFetch("/scene");
      data = await response.json();
    } catch (err) {
      return this.fatal(`could not reach the server: ${err.message}`);
    }
    if (!data.ok) return this.fatal(data.error || "the server could not open the scene", data.log);

    if (!data.has_blend) {
      return this.offerBuild(data);
    }

    this.scene = data;
    this.engines = data.engines;
    this.tuning = data.tuning;
    this.quality = { engine: data.defaults.engine, level: data.defaults.level };
    this.motionEngine = ""; // same engine
    this.timeLimit = data.defaults.time_limit;
    this.controls.eyeHeight = data.tuning.eye_height;
    this.controls.speed = Math.min(4.0, data.fly_speed || 3.5);
    this.controls.teleport(data.spawn);

    this.fillControls();
    this.resize();
    window.addEventListener("resize", () => this.resize());

    this.canvas.addEventListener("lockchange", () => this.syncOverlay());
    this.bindKeys();

    this.el.overlay.classList.add("hidden");
    this.sig = null; // force a first frame
    this.lastTick = performance.now();
    requestAnimationFrame((t) => this.tick(t));
  }

  offerBuild(data) {
    this._hideFirstFrameLoader();
    this.el.overlay.classList.remove("hidden");
    if (!data.has_script) {
      return this.fatal(`${data.project} has neither scene.blend nor scene.py.`);
    }
    this.el.overlayBody.innerHTML = `
      <h1>No <code>scene.blend</code> yet</h1>
      <p><code>${data.name}</code> has a <code>scene.py</code>. Building it runs the whole scene in Blender.</p>
      <button id="do-build">Build scene.blend</button>
      <pre id="build-log" hidden></pre>`;
    document.getElementById("do-build").onclick = async (event) => {
      const button = event.target;
      button.disabled = true;
      button.textContent = "building…";
      const log = document.getElementById("build-log");
      const response = await this._apiFetch("/build", { method: "POST" });
      const report = await response.json();
      if (report.ok) {
        button.textContent = "built - reloading";
        location.reload();
        return;
      }
      button.disabled = false;
      button.textContent = "Build failed - try again";
      log.hidden = false;
      log.textContent = (report.error || "") + "\n\n" + (report.log || "");
    };
  }

  fillControls() {
    const ENGINE_LABELS = { workbench: "Sketch", eevee: "Realtime", cycles: "Photoreal" };
    const btn = this.el.renderModeBtn;
    const popover = this.el.renderModePopover;
    const label = this.el.renderModeLabel;

    if (btn && popover) {
      // Toggle popover
      btn.onclick = (e) => {
        e.stopPropagation();
        const opening = popover.classList.toggle("hidden");
        btn.classList.toggle("open", !opening);
      };
      // Close on outside click
      document.addEventListener("click", (e) => {
        if (!btn.contains(e.target) && !popover.contains(e.target)) {
          popover.classList.add("hidden");
          btn.classList.remove("open");
        }
      });

      // Wire engine sections
      popover.querySelectorAll(".rmp-section").forEach((section) => {
        const eng = section.dataset.engine;
        const engineRow = section.querySelector(".rmp-engine-row");
        if (engineRow) {
          engineRow.onclick = (e) => {
            e.stopPropagation();
            if (this.quality.engine !== eng) {
              this.quality.engine = eng;
              const lvls = this.levels();
              this.quality.level = lvls[Math.min(1, lvls.length - 1)]?.key || lvls[0]?.key;
            }
            this.syncRenderMode();
            this.restart();
            // Auto-close for engines without levels (workbench)
            if (!this.levels().length || this.levels().length <= 1) {
              popover.classList.add("hidden");
              btn.classList.remove("open");
            }
          };
        }
      });
    }

    this.syncRenderMode();
    this.initCaptureWidget();
  }

  syncRenderMode() {
    const ENGINE_LABELS = { workbench: "Sketch", eevee: "Realtime", cycles: "Photoreal" };
    const popover = this.el.renderModePopover;
    const label = this.el.renderModeLabel;

    // Update pill label
    const engLabel = ENGINE_LABELS[this.quality.engine] || this.quality.engine;
    const lvls = this.levels();
    const lvl = lvls.find((l) => l.key === this.quality.level);
    if (label) {
      label.textContent = lvl ? `${engLabel} · ${lvl.label}` : engLabel;
    }

    // Highlight active section
    if (popover) {
      popover.querySelectorAll(".rmp-section").forEach((section) => {
        section.classList.toggle("active", section.dataset.engine === this.quality.engine);
      });

      // Fill level chips for engines that have levels
      for (const eng of ["eevee", "cycles"]) {
        const container = document.getElementById(`rmp-levels-${eng}`);
        if (!container) continue;
        const engineSpec = this.engines.find((e) => e.key === eng);
        if (!engineSpec) continue;
        container.innerHTML = engineSpec.levels
          .map((l) => `<button type="button" class="rmp-level-chip${this.quality.engine === eng && this.quality.level === l.key ? ' active' : ''}" data-level="${l.key}">${l.label}</button>`)
          .join("");
        container.querySelectorAll(".rmp-level-chip").forEach((chip) => {
          chip.onclick = (e) => {
            e.stopPropagation();
            this.quality.engine = eng;
            this.quality.level = chip.dataset.level;
            this.syncRenderMode();
            this.restart();
            this.el.renderModePopover?.classList.add("hidden");
            this.el.renderModeBtn?.classList.remove("open");
          };
        });
      }
    }
  }

  levels() {
    return (this.engines.find((e) => e.key === this.quality.engine) || { levels: [] }).levels;
  }

  initCaptureWidget() {
    const {
      captureSettingsBtn,
      capturePopover,
      captureConfigSummary,
      captureResOptions,
      captureQualityOptions,
      captureBtn,
      cancelCaptureBtn,
    } = this.el;

    if (!captureSettingsBtn || !capturePopover) return;

    const updateUI = () => {
      const res = this.captureConfig.res;
      const quality = this.captureConfig.quality;

      // Update summary badge
      const resLabel = res.toUpperCase();
      const qualityLabel = quality.charAt(0).toUpperCase() + quality.slice(1);
      if (captureConfigSummary) {
        captureConfigSummary.textContent = `${resLabel} · ${qualityLabel}`;
      }

      // Update resolution chips
      if (captureResOptions) {
        const chips = captureResOptions.querySelectorAll(".seg-chip");
        chips.forEach((chip) => {
          chip.classList.toggle("active", chip.dataset.res === res);
        });
      }

      // Update quality chips
      if (captureQualityOptions) {
        const chips = captureQualityOptions.querySelectorAll(".seg-chip");
        chips.forEach((chip) => {
          chip.classList.toggle("active", chip.dataset.quality === quality);
        });
      }
    };

    updateUI();

    // Toggle popover
    captureSettingsBtn.onclick = (e) => {
      e.stopPropagation();
      const isHidden = capturePopover.classList.toggle("hidden");
      captureSettingsBtn.classList.toggle("open", !isHidden);
    };

    // Close on outside click
    document.addEventListener("click", (e) => {
      if (!this.el.captureWidget?.contains(e.target)) {
        capturePopover.classList.add("hidden");
        captureSettingsBtn.classList.remove("open");
      }
    });

    // Wire resolution chips
    if (captureResOptions) {
      captureResOptions.querySelectorAll(".seg-chip").forEach((chip) => {
        chip.onclick = (e) => {
          e.stopPropagation();
          this.captureConfig.res = chip.dataset.res;
          safeSetStorage("shape_capture_res", chip.dataset.res);
          updateUI();
        };
      });
    }

    // Wire quality chips
    if (captureQualityOptions) {
      captureQualityOptions.querySelectorAll(".seg-chip").forEach((chip) => {
        chip.onclick = (e) => {
          e.stopPropagation();
          this.captureConfig.quality = chip.dataset.quality;
          safeSetStorage("shape_capture_quality", chip.dataset.quality);
          updateUI();
        };
      });
    }

    if (captureBtn) {
      captureBtn.onclick = () => this.captureMasterShot();
    }

    if (cancelCaptureBtn) {
      cancelCaptureBtn.onclick = () => this.cancelCapture();
    }
  }

  lookAtCenter() {
    if (!this.scene) return;
    const b = this.scene.bounds;
    let cx = 0, cy = 0, cz = 1.0;
    if (b && b.min && b.max) {
      cx = (b.min[0] + b.max[0]) / 2;
      cy = (b.min[1] + b.max[1]) / 2;
      cz = (b.min[2] + b.max[2]) / 2;
    }
    this.controls.lookAtPoint(cx, cy, cz);
    this.restart();
  }



  // -- the ladder -----------------------------------------------------------

  get ladder() {
    const rungs = this.tuning.scale_rungs || [25, 50, 100];
    const target = this.quality;
    const levels = this.levels();
    const index = Math.max(0, levels.findIndex((l) => l.key === target.level));
    const samples = levels.slice(0, index + 1).map((l) => l.samples);
    const steps = [];

    // 1. Ultra-fast motion tier while actively moving (~20-30ms Workbench frame)
    if (target.engine !== "workbench") {
      steps.push({
        engine: "workbench",
        level: "solid",
        samples: 1,
        scale: rungs[0],
        tier: "motion",
        minIdle: 0,
      });
    }

    // 2. Progressive resolution of chosen engine as soon as movement pauses
    rungs.forEach((scale, i) => {
      if (scale >= 100) return;
      const minIdle = i === 0 ? 60 : 200;
      steps.push({
        engine: target.engine,
        level: target.level,
        samples: samples[0],
        scale,
        tier: "scale",
        minIdle,
      });
    });

    // 3. Full resolution and progressive sample refinement
    samples.forEach((count, i) => {
      steps.push({
        engine: target.engine,
        level: target.level,
        samples: count,
        scale: 100,
        tier: "samples",
        minIdle: 400 + (i * 300),
      });
    });

    return steps;
  }

  restart() {
    this.next = 0;
    this.lastChangeAt = performance.now();
    this.sig = null;
    this.syncRenderMode();
  }

  tick(now) {
    const dt = Math.min(0.1, (now - this.lastTick) / 1000);
    this.lastTick = now;
    this.controls.update(dt);
    this.pump(now);
    this.readout();
    requestAnimationFrame((t) => this.tick(t));
  }

  pump(now) {
    if (this._capturing || this.inFlight || !this.scene) return;

    const sig = this.controls.signature;
    if (sig !== this.sig) {
      this.sig = sig;
      this.next = 0;
      this.lastChangeAt = now;
    }

    const ladder = this.ladder;
    const moving = this.controls.moving;
    if (moving) this.next = 0;
    if (this.next >= ladder.length) return; // fully converged; nothing left to ask for

    const step = ladder[this.next];
    const idle = now - this.lastChangeAt;
    if (!moving && idle < step.minIdle) return;
    // Standing still on a frame we already have, at the bottom of the ladder: wait
    // for the debounce rather than re-rendering the identical frame.
    if (this.delivered && this.delivered.sig === sig && this.delivered.step === this.next) {
      this.next += 1;
      return;
    }
    this.send(step, sig);
  }

  async send(step, sig) {
    this.inFlight = true;
    const body = {
      engine: step.engine,
      level: step.level,
      samples: step.samples,
      scale: step.scale,
      width: this.canvas.width,
      height: this.canvas.height,
      time_limit: this.timeLimit,
      format: "JPEG",
      quality: step.scale >= 100 ? 90 : 60,
      pose: this.controls.pose,
      token: String(this.frames + 1),
    };
    const started = performance.now();
    try {
      const response = await this._apiFetch("/render", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (response.status === 409) {
        this.superseded += 1;
        return;
      }
      if (!response.ok) {
        const detail = await response.json().catch(() => ({}));
        this.say(`render failed: ${detail.error || response.status}`, true);
        await new Promise((r) => setTimeout(r, 1200));
        return;
      }
      const meta = {
        ms: Number(response.headers.get("X-Frame-Ms")),
        engine: response.headers.get("X-Frame-Engine"),
        engineId: response.headers.get("X-Frame-Engine-Id"),
        samples: Number(response.headers.get("X-Frame-Samples")),
        scale: Number(response.headers.get("X-Frame-Scale")),
        width: Number(response.headers.get("X-Frame-Width")),
        height: Number(response.headers.get("X-Frame-Height")),
        rtt: Math.round(performance.now() - started),
      };
      const bitmap = await createImageBitmap(await response.blob());
      this.drawFull(bitmap, meta);
      bitmap.close();
      this.frames += 1;
      if (this.controls.signature === sig) {
        this.delivered = { sig, step: this.next, meta };
        this.next += 1;
      }
      this.label(meta);
      if (this.frames % 8 === 0) this.refreshTimings();
    } catch (err) {
      this.say(`render error: ${err.message}`, true);
      await new Promise((r) => setTimeout(r, 800));
    } finally {
      this.inFlight = false;
    }
  }

  // -- drawing --------------------------------------------------------------

  resize() {
    const rect = this.stage.getBoundingClientRect();
    const width = Math.min(this.renderWidth, this.tuning.max_width);
    const aspect = rect.height > 0 ? rect.width / rect.height : 16 / 9;
    let height = Math.round(width / aspect);
    height = Math.max(64, Math.min(this.tuning.max_height, height));
    const w = width - (width % 2);
    const h = height - (height % 2);
    if (this.canvas.width === w && this.canvas.height === h) return;

    this.canvas.width = w;
    this.canvas.height = h;
    this.ctx.imageSmoothingEnabled = false;

    this.delivered = null;
    if (this.scene) this.restart();
  }

  drawFull(bitmap, meta) {
    this._hideFirstFrameLoader();
    const { width, height } = this.canvas;
    this.ctx.imageSmoothingEnabled = meta.scale >= 100;
    this.ctx.drawImage(bitmap, 0, 0, width, height);
    this.canvas.classList.toggle("coarse", meta.scale < 100);
    try {
      window.parent.postMessage({ type: "shape_explorer_frame_ready" }, "*");
    } catch {}
  }

  label(meta) {
    if (this.el.badge) {
      const engine = this.engines.find((e) => e.key === meta.engine);
      const tier = meta.scale < 100 ? ` · ${meta.scale}%` : "";
      this.el.badge.innerHTML =
        `<b>${engine ? engine.label : meta.engine}</b> ${meta.samples} spp${tier}
         <span>${meta.width}×${meta.height}</span>
         <span>${(meta.ms / 1000).toFixed(meta.ms < 1000 ? 2 : 1)}s</span>`;
    }
  }

  readout() {
    if (this.el.readout) {
      const p = this.controls.pos;
      const deg = Math.round((this.controls.yaw * 180) / Math.PI);
      const normalizedDeg = (deg % 360 + 360) % 360;
      const compassDirs = ["N (+Y)", "NE", "E (+X)", "SE", "S (-Y)", "SW", "W (-X)", "NW"];
      const compassIdx = Math.round(normalizedDeg / 45) % 8;
      const dir = compassDirs[compassIdx];
      const pitchDeg = Math.round((this.controls.pitch * 180) / Math.PI);

      this.el.readout.textContent =
        `Pos: ${p.x.toFixed(1)}, ${p.y.toFixed(1)}, ${p.z.toFixed(1)} · Facing: ${dir} (${deg}°) · Pitch: ${pitchDeg}°`;
    }
  }

  say(text, bad = false) {
    if (this.el.status) {
      this.el.status.textContent = text;
      this.el.status.classList.toggle("bad", bad);
    }
  }

  fatal(message, log) {
    this._hideFirstFrameLoader();
    this.el.overlay.classList.remove("hidden");
    this.el.overlayBody.innerHTML =
      `<h1>Cannot start</h1><p>${message}</p>` +
      (log && log.length ? `<pre>${log.join("\n")}</pre>` : "");
  }

  async refreshTimings() {
    try {
      const data = await (await this._apiFetch("/scene")).json();
      if (!data.ok) return;
      this.scene.timings = data.timings;
      this.superseded = data.stats.dropped_frames;
    } catch { /* cosmetic */ }
  }

  bindKeys() {
    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && this._capturing) {
        e.preventDefault();
        this.cancelCapture();
        return;
      }
      if (e.code === "KeyC" && !e.repeat) {
        this.lookAtCenter();
      }
      if ((e.code === "Digit0" || e.code === "Numpad0" || e.code === "Home") && !e.repeat) {
        this.controls.teleport(this.scene.spawn);
        this.restart();
      }
      if (e.code === "KeyP" && !e.repeat && !e.ctrlKey && !e.metaKey) {
        e.preventDefault();
        this.captureMasterShot();
      }
    });
  }

  async captureMasterShot() {
    if (!this.scene || this._capturing) return;
    this._capturing = true;
    this.controls.enabled = false;
    this.el.capturingOverlay?.classList.remove("hidden");
    this.el.capturePopover?.classList.add("hidden");
    this.el.captureSettingsBtn?.classList.remove("open");

    const btn = this.el.captureBtn;
    const originalContent = btn ? btn.innerHTML : "";
    if (btn) btn.classList.add("busy");

    const textEl = this.el.capturingOverlay?.querySelector(".capturing-text");
    if (textEl) textEl.textContent = "Preparing scene & shaders…";

    const resPreset = this.captureConfig.res || "2k";
    let width = 2560;
    let height = 1440;
    let baseTime = 12.0;
    if (resPreset === "720p") {
      width = 1280;
      height = 720;
      baseTime = 3.0;
    } else if (resPreset === "1080p") {
      width = 1920;
      height = 1080;
      baseTime = 6.0;
    } else if (resPreset === "2k") {
      width = 2560;
      height = 1440;
      baseTime = 14.0;
    } else if (resPreset === "4k") {
      width = 3840;
      height = 2160;
      baseTime = 35.0;
    }

    const qualityPreset = this.captureConfig.quality || "max";
    const hasCycles = this.engines.some((e) => e.key === "cycles");
    const engine = hasCycles ? "cycles" : "eevee";
    const level = "high";
    
    let samples = 256;
    let timeLimit = 120.0;
    let sampleMultiplier = 1.0;
    if (qualityPreset === "low") {
      samples = hasCycles ? 32 : 16;
      timeLimit = 30.0;
      sampleMultiplier = 0.25;
    } else if (qualityPreset === "high") {
      samples = hasCycles ? 128 : 64;
      timeLimit = 60.0;
      sampleMultiplier = 0.6;
    } else if (qualityPreset === "max") {
      samples = hasCycles ? 256 : 128;
      timeLimit = 150.0;
      sampleMultiplier = 1.0;
    } else if (qualityPreset === "ultra") {
      samples = hasCycles ? 512 : 256;
      timeLimit = 300.0;
      sampleMultiplier = 2.2;
    }

    const estimatedTotal = Math.max(2.0, baseTime * sampleMultiplier);
    const captureToken = `capture_${Date.now()}`;
    const t0 = performance.now();
    let serverPhase = "init";

    const updateTimer = setInterval(async () => {
      if (!this._capturing) {
        clearInterval(updateTimer);
        return;
      }

      // Poll server status
      try {
        const res = await this._apiFetch(`/progress?token=${encodeURIComponent(captureToken)}`);
        const data = await res.json();
        if (data.ok && data.progress && data.progress.active && textEl && this._capturing) {
          if (data.progress.status) {
            textEl.textContent = data.progress.status;
          }
        }
      } catch {}
    }, 100);

    this._captureAbort = new AbortController();

    try {
      const body = {
        engine,
        level,
        samples,
        scale: 100,
        width: width - (width % 2),
        height: height - (height % 2),
        time_limit: timeLimit,
        format: "PNG",
        pose: this.controls.pose,
        token: captureToken,
      };

      const response = await this._apiFetch("/render", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: this._captureAbort.signal,
      });

      if (!response.ok) {
        throw new Error(`server responded with ${response.status}`);
      }

      if (textEl) textEl.textContent = "Encoding lossless PNG…";

      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      const timestamp = new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);
      a.href = url;
      a.download = `${this.scene.name || "master_shot"}_${resPreset}_${qualityPreset}_${timestamp}.png`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (err) {
      if (err.name === "AbortError") {
        return;
      }
      console.error("Master shot capture failed:", err);
      this.say("Capture failed", true);
    } finally {
      this._capturing = false;
      this._captureAbort = null;
      clearInterval(updateTimer);
      this.controls.enabled = true;
      this.el.capturingOverlay?.classList.add("hidden");
      if (textEl) textEl.textContent = "Capturing…";
      if (btn) {
        btn.classList.remove("busy");
        btn.innerHTML = originalContent;
      }
      this.restart();
    }
  }

  async cancelCapture() {
    if (!this._capturing) return;
    if (this._captureAbort) {
      try {
        this._captureAbort.abort();
      } catch {}
      this._captureAbort = null;
    }
    try {
      await this._apiFetch("/cancel", { method: "POST" });
    } catch {}
    this._capturing = false;
    this.controls.enabled = true;
    this.el.capturingOverlay?.classList.add("hidden");
    if (this.el.captureBtn) {
      this.el.captureBtn.classList.remove("busy");
    }
    this.say("Capture cancelled", false);
    this.restart();
  }

  syncOverlay() {
    if (!this.el.overlayBody.querySelector("button#do-build") && !this.el.overlayBody.querySelector("pre")) {
      this.el.overlay.classList.add("hidden");
    }
  }
}

const explorer = new Explorer();
window.explorer = explorer;
explorer.boot();
