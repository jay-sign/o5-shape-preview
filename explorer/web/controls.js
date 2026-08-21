/**
 * FPS input for the explorer. No renderer, no scene graph - this only produces a
 * pose, and something else decides what to do with it.
 *
 * Conventions are Blender's, and must match explorer/camera.py exactly:
 *   Z is up, metres.  yaw 0 looks along +Y and increases turning right (toward +X).
 *   pitch 0 is level, positive looks up.
 *
 * Lifted from the anime_european_village controls, with the THREE.Vector3 maths
 * removed and Y-up swapped for Z-up. Two things are new: `moving` (the renderer
 * needs to know whether to bother with quality) and walk mode, which asks the
 * server for the ground height because only Blender knows where the ground is.
 */

const PITCH_LIMIT = 1.5533; // +-89 deg; exactly vertical makes the look-at roll flip

export class Controls {
  constructor(element, { eyeHeight = 1.7 } = {}) {
    this.el = element;
    this.eyeHeight = eyeHeight;

    this.pos = { x: 0, y: -10, z: eyeHeight };
    this.yaw = 0;
    this.pitch = 0;
    this.fov = 60;

    this.speed = 3.5;
    this.mode = "fly"; // 'fly' | 'walk'
    // Natural 1:1 direct-manipulation look sensitivity
    this.sensitivity = 0.0010;
    this.locked = false;
    this.enabled = true;
    /** Default is true: visible cursor with smooth click-and-drag looking. */
    this.dragLook = true;
    this.pointerLockBlocked = false;
    this._dragging = false;
    this._dragType = "look"; // 'look' | 'pan'
    this._lastX = 0;
    this._lastY = 0;

    /** Set by the app from a /probe reply. null means "not known yet". */
    this.groundZ = null;
    this.groundMissing = false;
    /** Called with (x, y) when walk mode needs a height it does not have. */
    this.onNeedGround = null;
    /** Called whenever the pose changes, so the renderer can restart its ladder. */
    this.onChange = null;

    this.keys = Object.create(null);
    this.movedAt = 0;
    this._probeFrom = null;
    this._probedAt = 0;
    this._touch = { active: false, id: null, cx: 0, cy: 0, dx: 0, dy: 0 };
    this._look = { active: false, id: null, x: 0, y: 0 };

    this._bind();
  }

  // -- input ----------------------------------------------------------------

  _bind() {
    window.addEventListener("keydown", (e) => this._key(e, true));
    window.addEventListener("keyup", (e) => this._key(e, false));
    window.addEventListener("blur", () => {
      this.keys = Object.create(null);
      this._dragging = false;
    });

    this.el.addEventListener("mousedown", (e) => {
      if (!this.enabled) return;
      if (e.button === 0) {
        // Left click: Look / Turn (or Pointer Lock if explicitly enabled)
        if (this.locked) return;
        this._dragging = true;
        this._dragType = e.shiftKey ? "pan" : "look";
        this._lastX = e.clientX;
        this._lastY = e.clientY;
        this.el.style.cursor = this._dragType === "pan" ? "move" : "grabbing";
        e.preventDefault();
      } else if (e.button === 1 || e.button === 2) {
        // Middle or Right click: Pan / Strafe
        this._dragging = true;
        this._dragType = "pan";
        this._lastX = e.clientX;
        this._lastY = e.clientY;
        this.el.style.cursor = "move";
        e.preventDefault();
      }
    });

    window.addEventListener("mouseup", (e) => {
      if (this._dragging) {
        this._dragging = false;
        this.el.style.cursor = "grab";
      }
    });

    // Mouse scroll wheel: smooth dolly forward / backward
    this.el.addEventListener("wheel", (e) => {
      if (!this.enabled) return;
      e.preventDefault();
      const factor = Math.max(0.002, this.speed * 0.001);
      const step = Math.max(-1.5, Math.min(1.5, -e.deltaY * factor));
      const cp = Math.cos(this.pitch);
      const fx = Math.sin(this.yaw) * cp;
      const fy = Math.cos(this.yaw) * cp;
      const fz = Math.sin(this.pitch);
      this.pos.x += fx * step;
      this.pos.y += fy * step;
      this.pos.z += fz * step;
      this.movedAt = performance.now();
      if (this.onChange) this.onChange();
    }, { passive: false });

    // Pointer lock events (if user switches to FPS lock mode)
    document.addEventListener("pointerlockerror", () => this._useDragLook());
    document.addEventListener("pointerlockchange", () => {
      this.locked = document.pointerLockElement === this.el;
      if (this.locked) {
        this.dragLook = false;
        this.pointerLockBlocked = false;
      } else {
        this.dragLook = true;
        this.keys = Object.create(null);
      }
      this._announce();
    });

    window.addEventListener("mousemove", (e) => {
      if (this.locked) {
        this._turn(e.movementX || 0, e.movementY || 0);
      } else if (this._dragging) {
        const dx = e.clientX - this._lastX;
        const dy = e.clientY - this._lastY;
        this._lastX = e.clientX;
        this._lastY = e.clientY;
        if (this._dragType === "look") {
          this._turn(dx, dy);
        } else if (this._dragType === "pan") {
          this._pan(dx, dy);
        }
      }
    });

    this.el.addEventListener("contextmenu", (e) => e.preventDefault());

    // Touch: left half of the screen is a virtual stick, right half is look.
    this.el.addEventListener("touchstart", (e) => this._touchStart(e), { passive: false });
    this.el.addEventListener("touchmove", (e) => this._touchMove(e), { passive: false });
    this.el.addEventListener("touchend", (e) => this._touchEnd(e));
    this.el.addEventListener("touchcancel", (e) => this._touchEnd(e));
  }

  _key(event, down) {
    if (!this.enabled) return;
    const code = event.code;
    const handled = {
      KeyW: 1, KeyA: 1, KeyS: 1, KeyD: 1, ArrowUp: 1, ArrowDown: 1,
      ArrowLeft: 1, ArrowRight: 1, Space: 1, KeyQ: 1, KeyE: 1,
      ShiftLeft: 1, ShiftRight: 1, ControlLeft: 1, ControlRight: 1,
    }[code];
    if (!handled) return;
    // Space scrolls the page and Ctrl+arrows are browser shortcuts; while flying,
    // neither is what the user meant.
    if (this.engaged || code === "Space") event.preventDefault();
    this.keys[code] = down;
  }

  _turn(dx, dy) {
    // Natural drag look: dragging right moves scene right, dragging up moves scene up
    this.yaw -= dx * this.sensitivity;
    this.pitch = Math.max(-PITCH_LIMIT, Math.min(PITCH_LIMIT, this.pitch + dy * this.sensitivity));
    // Keep yaw in a sane range so it does not grow without bound over a long session.
    if (this.yaw > Math.PI) this.yaw -= 2 * Math.PI;
    if (this.yaw < -Math.PI) this.yaw += 2 * Math.PI;
    this.movedAt = performance.now();
    if (this.onChange) this.onChange();
  }

  _pan(dx, dy) {
    const panFactor = Math.max(0.003, this.speed * 0.001);
    const rx = Math.cos(this.yaw);
    const ry = -Math.sin(this.yaw);
    // Pan right (dx > 0) moves camera right along camera right vector
    this.pos.x += rx * dx * panFactor;
    this.pos.y += ry * dx * panFactor;
    // Pan up (dy < 0) moves camera up along Z axis
    this.pos.z -= dy * panFactor;
    this.movedAt = performance.now();
    if (this.onChange) this.onChange();
  }

  _touchStart(event) {
    event.preventDefault();
    for (const touch of event.changedTouches) {
      const left = touch.clientX < window.innerWidth / 2;
      if (left && !this._touch.active) {
        this._touch = { active: true, id: touch.identifier, cx: touch.clientX, cy: touch.clientY, dx: 0, dy: 0 };
      } else if (!left && !this._look.active) {
        this._look = { active: true, id: touch.identifier, x: touch.clientX, y: touch.clientY };
      }
    }
  }

  _touchMove(event) {
    event.preventDefault();
    for (const touch of event.changedTouches) {
      if (this._touch.active && touch.identifier === this._touch.id) {
        const reach = 60;
        this._touch.dx = Math.max(-1, Math.min(1, (touch.clientX - this._touch.cx) / reach));
        this._touch.dy = Math.max(-1, Math.min(1, (touch.clientY - this._touch.cy) / reach));
        this.movedAt = performance.now();
      } else if (this._look.active && touch.identifier === this._look.id) {
        this._turn((touch.clientX - this._look.x) * 1.6, (touch.clientY - this._look.y) * 1.6);
        this._look.x = touch.clientX;
        this._look.y = touch.clientY;
      }
    }
  }

  _touchEnd(event) {
    for (const touch of event.changedTouches) {
      if (touch.identifier === this._touch.id) this._touch = { active: false, id: null, cx: 0, cy: 0, dx: 0, dy: 0 };
      if (touch.identifier === this._look.id) this._look = { active: false, id: null, x: 0, y: 0 };
    }
  }

  /** True once the user is actually flying, by either input route. */
  get engaged() {
    return this.locked || this.dragLook;
  }

  _announce() {
    this.el.dispatchEvent(new CustomEvent("lockchange", {
      detail: {
        locked: this.locked,
        engaged: this.engaged,
        pointerLockBlocked: this.pointerLockBlocked,
      },
    }));
  }

  lock() {
    // Pointer lock is the good path: unlimited mouse travel, no drag, no edges.
    // But it is not always available - an iframe without allow="pointer-lock"
    // rejects it, and "rendered in a web view" is exactly the case the explorer
    // exists for. Rather than leave the user staring at a splash screen that
    // never goes away, fall back to hold-and-drag, which works everywhere.
    let request;
    try {
      request = this.el.requestPointerLock?.({ unadjustedMovement: true });
    } catch {
      return this._useDragLook();
    }
    if (!request?.catch) {
      // Older browsers return undefined and report failure only via
      // pointerlockerror, which is handled separately.
      return;
    }
    // unadjustedMovement is unsupported on some platforms and rejects on its own;
    // the plain call still works, it just goes through OS mouse acceleration.
    request.catch(() => {
      const retry = this.el.requestPointerLock?.();
      if (retry?.catch) retry.catch(() => this._useDragLook());
    });
  }

  _useDragLook() {
    if (this.dragLook) return;
    this.dragLook = true;
    this.pointerLockBlocked = true;
    this._announce();
  }

  unlock() {
    if (this.locked) document.exitPointerLock();
    if (this.dragLook) {
      this.dragLook = false;
      this._dragging = false;
      this._announce();
    }
  }

  // -- movement -------------------------------------------------------------

  get axes() {
    const k = this.keys;
    let forward = (k.KeyW || k.ArrowUp ? 1 : 0) - (k.KeyS || k.ArrowDown ? 1 : 0);
    let strafe = (k.KeyD || k.ArrowRight ? 1 : 0) - (k.KeyA || k.ArrowLeft ? 1 : 0);
    let lift = (k.Space || k.KeyE ? 1 : 0) - (k.KeyQ || k.ControlLeft || k.ControlRight ? 1 : 0);
    if (this._touch.active) {
      forward += -this._touch.dy;
      strafe += this._touch.dx;
    }
    return { forward, strafe, lift, sprint: !!(k.ShiftLeft || k.ShiftRight) };
  }

  /** True while the user is actively doing something. */
  get moving() {
    const { forward, strafe, lift } = this.axes;
    if (forward || strafe || lift || this._dragging) return true;
    // A mouse flick is movement for a moment after it stops, otherwise every pause
    // between two turns kicks off a climb that is immediately thrown away.
    return performance.now() - this.movedAt < 120;
  }

  /** Advance the pose. Returns true if it changed. */
  update(dt) {
    const before = this.signature;
    const { forward, strafe, lift, sprint } = this.axes;

    if (forward || strafe || lift) {
      const speed = this.speed * (sprint ? 3 : 1);
      const cp = Math.cos(this.pitch);
      const fz = Math.sin(this.pitch);
      const fx = Math.sin(this.yaw) * cp;
      const fy = Math.cos(this.yaw) * cp;
      const rx = Math.cos(this.yaw);
      const ry = -Math.sin(this.yaw);

      let dx = fx * forward + rx * strafe;
      let dy = fy * forward + ry * strafe;
      let dz = fz * forward + lift;
      const length = Math.hypot(dx, dy, dz);
      if (length > 1e-6) {
        const step = (speed * Math.min(0.05, dt)) / length;
        this.pos.x += dx * step;
        this.pos.y += dy * step;
        this.pos.z += dz * step;
      }
      this.movedAt = performance.now();
    }

    const changed = this.signature !== before;
    if (changed && this.onChange) this.onChange();
    return changed;
  }

  teleport(pose) {
    this.pos.x = pose.x;
    this.pos.y = pose.y;
    this.pos.z = pose.z;
    if (typeof pose.yaw === "number") this.yaw = pose.yaw;
    if (typeof pose.pitch === "number") this.pitch = pose.pitch;
    if (typeof pose.fov === "number") this.fov = pose.fov;
    this.groundZ = null;
    this._probeFrom = null;
    this.movedAt = performance.now();
    if (this.onChange) this.onChange();
  }

  lookAtPoint(x, y, z) {
    const dx = x - this.pos.x;
    const dy = y - this.pos.y;
    const dz = z - this.pos.z;
    const horizontal = Math.hypot(dx, dy);
    this.yaw = horizontal > 1e-6 ? Math.atan2(dx, dy) : 0;
    this.pitch = horizontal > 1e-6 ? Math.atan2(dz, horizontal) : 0;
    this.pitch = Math.max(-PITCH_LIMIT, Math.min(PITCH_LIMIT, this.pitch));
    this.movedAt = performance.now();
    if (this.onChange) this.onChange();
  }

  get pose() {
    return {
      x: this.pos.x, y: this.pos.y, z: this.pos.z,
      yaw: this.yaw, pitch: this.pitch, fov: this.fov,
    };
  }

  /** Cheap change-detector. Quantised so float noise is not treated as movement. */
  get signature() {
    const p = this.pos;
    return [
      Math.round(p.x * 1000), Math.round(p.y * 1000), Math.round(p.z * 1000),
      Math.round(this.yaw * 10000), Math.round(this.pitch * 10000),
      Math.round(this.fov * 100),
    ].join(",");
  }
}
