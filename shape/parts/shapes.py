"""Overlay builders. All take the MjSpec from build(spec, candidate, rng). Angles are in DEGREES (the spec compiler uses degrees);
lengths in metres, masses in kg. Each returns the names/handles the experiment hooks need."""
from __future__ import annotations
import colorsys, math
import mujoco
import numpy as np

G = mujoco.mjtGeom
J = mujoco.mjtJoint


def _qyaw(yaw):
    return [math.cos(yaw / 2), 0.0, 0.0, math.sin(yaw / 2)]


def _qmul(a, b):
    w1, x1, y1, z1 = a; w2, x2, y2, z2 = b
    return [w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2]


def _parent(spec, parent):
    return parent if parent is not None else spec.worldbody


def _joint(body, name, jtype, axis, *, stiffness=0.0, damping=0.0, rng_deg=None, rng=None, armature=0.0):
    j = body.add_joint(name=name, type=jtype, axis=list(axis))
    for attr, val in (("stiffness", stiffness), ("damping", damping)):      # 3.16 stores these as polynomial coefficients [const, lin, quad]
        try:
            setattr(j, attr, [float(val), 0.0, 0.0])
        except TypeError:
            setattr(j, attr, float(val))
    j.armature = float(armature)
    limits = rng if rng is not None else rng_deg
    if limits is not None:
        j.range = [float(limits[0]), float(limits[1])]
        j.limited = mujoco.mjtLimited.mjLIMITED_TRUE
    return j


# ------------------------------------------------------------------------------------------------ generic
def box(spec, name, pos, half, *, parent=None, dynamic=False, mass=None, density=1000.0, friction=(0.8, 0.005, 0.0001), rgba=(0.6, 0.6, 0.6, 1), yaw=0.0):
    b = _parent(spec, parent).add_body(name=name, pos=list(pos), quat=_qyaw(yaw))
    if dynamic:
        b.add_freejoint(name=f"{name}_free")
    kw = dict(mass=mass) if mass is not None else dict(density=density)
    b.add_geom(name=f"{name}_g", type=G.mjGEOM_BOX, size=list(half), friction=list(friction), rgba=list(rgba), **kw)
    return b


def ball(spec, name, pos, radius, mass, *, parent=None, friction=(0.8, 0.005, 0.0001), rgba=(0.9, 0.3, 0.2, 1), velocity=None):
    """Free sphere. `velocity` is not applied here (do it in setup with measure.kick)."""
    if velocity is not None:
        import warnings
        warnings.warn("ball(velocity=...) is ignored by MjSpec builder; apply initial velocity after compile via measure.kick().", stacklevel=2)
    b = _parent(spec, parent).add_body(name=name, pos=list(pos))
    b.add_freejoint(name=f"{name}_free")
    b.add_geom(name=f"{name}_g", type=G.mjGEOM_SPHERE, size=[radius, 0, 0], mass=mass, friction=list(friction), rgba=list(rgba))
    return b


# ------------------------------------------------------------------------------------------------ dominoes
def domino_chain(spec, points, headings, *, height=0.06, width=None, thickness=None, density=600.0, friction=0.6, prefix="dom",
                 gradient=True, spacing_scale=None):
    """Dominoes standing at base positions `points` (N, 3) facing along `headings` (N,) radians. Proportions default to a real domino
    (width = height/2, thickness = height/6). Returns the list of body names in chain order. Measured rule: spacing about 0.9 x height
    propagates reliably on flat ground; on slopes above ~5 deg use planks (see the domino-chain skill)."""
    if spacing_scale is not None:
        import warnings
        warnings.warn("domino_chain(spacing_scale=...) is ignored because explicit `points` determine placement.", stacklevel=2)
    w = width or height / 2; t = thickness or height / 6
    names = []
    n = len(points)
    for i, (p, h) in enumerate(zip(points, headings)):
        name = f"{prefix}{i}"
        b = spec.worldbody.add_body(name=name, pos=[float(p[0]), float(p[1]), float(p[2]) + height / 2 + 1e-4], quat=_qyaw(float(h)))
        b.add_freejoint(name=f"{name}_free")
        rgb = colorsys.hsv_to_rgb(0.02 + 0.55 * i / max(n - 1, 1), 0.7, 0.9) if gradient else (0.8, 0.2, 0.2)
        b.add_geom(name=f"{name}_g", type=G.mjGEOM_BOX, size=[t / 2, w / 2, height / 2], density=density, friction=[friction, 0.005, 0.0001], rgba=[*rgb, 1])
        names.append(name)
    return names


# ------------------------------------------------------------------------------------------------ ramp
def ramp(spec, pos, length, width, angle_deg, yaw_deg=0.0, *, thickness=0.1, friction=0.8, name="ramp", rgba=(0.55, 0.45, 0.3, 1)):
    """A tilted slab centred at `pos`; it rises toward its local +x end, then is rotated by yaw. Returns dict(name, low_end, high_end) giving
    the centre points of the TOP surface at each end, so you can place objects on it."""
    th = -math.radians(angle_deg)
    q = _qmul(_qyaw(math.radians(yaw_deg)), [math.cos(th / 2), 0, math.sin(th / 2), 0])
    spec.worldbody.add_body(name=name, pos=list(pos), quat=q).add_geom(name=f"{name}_g", type=G.mjGEOM_BOX, size=[length / 2, width / 2, thickness / 2],
                                                                      friction=[friction, 0.005, 0.0001], rgba=list(rgba))
    a, y = math.radians(angle_deg), math.radians(yaw_deg)
    d = np.array([math.cos(a) * math.cos(y), math.cos(a) * math.sin(y), math.sin(a)]); nrm = np.array([-math.sin(a) * math.cos(y), -math.sin(a) * math.sin(y), math.cos(a)])
    top = np.array(pos, float) + nrm * thickness / 2
    return dict(name=name, low_end=(top - d * length / 2).tolist(), high_end=(top + d * length / 2).tolist(), direction=d.tolist(), normal=nrm.tolist())


# ------------------------------------------------------------------------------------------------ pendulums (bell, striker log)
def _pendulum(spec, name, hinge_pos, arm, geom_type, geom_size, mass, range_deg, axis, damping, rgba, parent=None, friction=0.5):
    b = _parent(spec, parent).add_body(name=name, pos=list(hinge_pos))
    _joint(b, f"{name}_hinge", J.mjJNT_HINGE, axis, damping=damping, rng_deg=(-range_deg, range_deg))
    b.add_geom(name=f"{name}_g", type=geom_type, size=list(geom_size), pos=[0, 0, -arm], mass=mass, rgba=list(rgba), friction=[friction, 0.005, 0.0001])
    return b


def hinged_bell(spec, pos, *, radius=0.25, height=0.4, mass=18.0, range_deg=35.0, axis=(0, 1, 0), damping=0.4, name="bell", rgba=(0.85, 0.65, 0.2, 1), parent=None):
    """A bell hanging from a hinge at `pos` (top of the bell). Ring detection: abs(measure.joint_value(model, data, '<name>_hinge')) in RADIANS
    exceeds your threshold (e.g. 0.12). range_deg is in DEGREES; preflight flags ranges under 2.5 deg as a units bug."""
    return _pendulum(spec, name, pos, height / 2, G.mjGEOM_CYLINDER, [radius, height / 2, 0], mass, range_deg, axis, damping, rgba, parent)


def hanging_log(spec, pos, *, arm=1.2, length=0.6, radius=0.08, mass=2.5, range_deg=70.0, axis=(0, 1, 0), damping=0.05, name="striker", rgba=(0.45, 0.3, 0.18, 1), parent=None):
    """A log hanging from a hinge at `pos` on an arm of length `arm` (a swinging striker). Light logs (about 2.5 kg) with a gap to the target work
    better than heavy ones. The log's long axis is along the hinge axis."""
    b = _pendulum(spec, name, pos, arm, G.mjGEOM_CAPSULE, [radius, length / 2, 0], mass, range_deg, axis, damping, rgba, parent)
    g = b.geoms[0]; g.quat = [math.cos(math.pi / 4), math.sin(math.pi / 4), 0, 0]      # rotate capsule axis from z to the y (hinge) axis
    return b


# ------------------------------------------------------------------------------------------------ earthquake: building + shaker
def shear_building(spec, pos, *, floors=5, floor_mass=2.0e5, story_height=3.5, slab=(8.0, 8.0, 0.3), story_stiffness=None, fundamental_period_s=None,
                   damping_ratio=0.02, parent=None, name="bld", rgba=(0.75, 0.78, 0.82, 1)):
    """A shear-building model: each floor is a rigid slab connected to the one below by springs and dampers in x and y, so inter-story drift is a
    joint coordinate. Give EITHER story_stiffness (N/m per story) OR fundamental_period_s (the stiffness is solved so that the first mode has that
    period). Returns dict(floors=[body names], joints_x, joints_y, story_height, k, c, period_s). Drift ratio of story i = abs(joint value)/story_height;
    a common collapse-prevention limit is 0.04. The base of the building sits at `pos` (relative to `parent` if given, e.g. a ground_shaker)."""
    n = floors; m = float(floor_mass)
    if fundamental_period_s is not None:
        w1 = 2 * math.pi / fundamental_period_s
        k = m * (w1 / (2 * math.sin(math.pi / (2 * (2 * n + 1))))) ** 2
    elif story_stiffness is not None:
        k = float(story_stiffness)
    else:
        raise ValueError("give story_stiffness or fundamental_period_s")
    w1 = 2 * math.sin(math.pi / (2 * (2 * n + 1))) * math.sqrt(k / m)
    c = 2 * damping_ratio * math.sqrt(k * m)
    base = _parent(spec, parent).add_body(name=f"{name}_base", pos=list(pos))
    base.add_geom(name=f"{name}_foundation", type=G.mjGEOM_BOX, size=[slab[0] / 2 + 0.3, slab[1] / 2 + 0.3, 0.15], pos=[0, 0, 0.15], mass=1.0, rgba=[0.4, 0.4, 0.4, 1],
                  contype=0, conaffinity=0)
    names, jx, jy = [], [], []
    cur = base
    for i in range(n):
        fb = cur.add_body(name=f"{name}_f{i}", pos=[0, 0, story_height if i else story_height + 0.0])
        _joint(fb, f"{name}_x{i}", J.mjJNT_SLIDE, (1, 0, 0), stiffness=k, damping=c)
        _joint(fb, f"{name}_y{i}", J.mjJNT_SLIDE, (0, 1, 0), stiffness=k, damping=c)
        fb.add_geom(name=f"{name}_slab{i}", type=G.mjGEOM_BOX, size=[slab[0] / 2, slab[1] / 2, slab[2] / 2], mass=m, rgba=list(rgba), contype=0, conaffinity=0)
        for sx in (-1, 1):                                                      # visual columns below the slab
            for sy in (-1, 1):
                fb.add_geom(name=f"{name}_col{i}_{sx}{sy}", type=G.mjGEOM_BOX, size=[0.18, 0.18, story_height / 2 - slab[2] / 2],
                            pos=[sx * (slab[0] / 2 - 0.4), sy * (slab[1] / 2 - 0.4), -story_height / 2], mass=1e-3, rgba=[0.5, 0.52, 0.56, 1], contype=0, conaffinity=0)
        names.append(fb.name); jx.append(f"{name}_x{i}"); jy.append(f"{name}_y{i}"); cur = fb
    return dict(floors=names, joints_x=jx, joints_y=jy, story_height=story_height, k=k, c=c, period_s=2 * math.pi / w1, base=base.name)


def ground_shaker(spec, pos, *, size=(10.0, 10.0, 0.3), axis=0, name="shaker", kv=1e10, rgba=(0.35, 0.35, 0.4, 1)):
    """A platform that can be driven with prescribed ground motion. Returns the BODY handle (pass it as parent= to shear_building or box). It is
    a slide joint with a velocity servo, so everything on it feels real ground accelerations. Sets the integrator to implicitfast (needed for the
    stiff servo). In step(), call shake(...). For smooth motion set CHECK_DT = the model timestep in your experiment."""
    spec.option.integrator = mujoco.mjtIntegrator.mjINT_IMPLICITFAST
    b = spec.worldbody.add_body(name=name, pos=list(pos))
    ax = [0, 0, 0]; ax[axis] = 1
    _joint(b, f"{name}_slide", J.mjJNT_SLIDE, ax)
    b.add_geom(name=f"{name}_g", type=G.mjGEOM_BOX, size=[size[0] / 2, size[1] / 2, size[2] / 2], pos=[0, 0, -size[2] / 2], mass=1.0, friction=[1.0, 0.005, 0.0001], rgba=list(rgba))
    spec.add_exclude(name=f"{name}_nofloor", bodyname1="world", bodyname2=name)           # the platform must not rub against the world's floor
    a = spec.add_actuator(name=f"{name}_act", trntype=mujoco.mjtTrn.mjTRN_JOINT, target=f"{name}_slide")
    a.gaintype = mujoco.mjtGain.mjGAIN_FIXED; a.gainprm[0] = kv
    a.biastype = mujoco.mjtBias.mjBIAS_AFFINE; a.biasprm[2] = -kv                # force = kv * (ctrl - velocity): a velocity servo
    return b


def shake(model, data, name, t, *, amplitude=0.1, freq_hz=1.0, kind="sine", ramp_s=0.5, pulse_period_s=1.0):
    """Drive the ground_shaker named `name` at experiment time t (seconds since the experiment began = data.time - ctx.t0).
    kind='sine': x = A sin(2 pi f t) with a smooth start over ramp_s. kind='pulse': a single one-cycle displacement pulse of period pulse_period_s
    (near-fault style). Returns the target displacement. Peak ground acceleration of the sine is A (2 pi f)^2."""
    if kind == "sine":
        w = 2 * math.pi * freq_hz; r = min(1.0, t / ramp_s) if ramp_s > 0 else 1.0; r = r * r * (3 - 2 * r)
        x, v = amplitude * r * math.sin(w * t), amplitude * r * w * math.cos(w * t)
    elif kind == "pulse":
        T = pulse_period_s; ph = min(max(t / T, 0.0), 1.0); w = 2 * math.pi / T
        x, v = amplitude * (0.5 - 0.5 * math.cos(2 * math.pi * ph)) * (1 if ph < 1 else 0), (amplitude * 0.5 * w * math.sin(2 * math.pi * ph) if ph < 1 else 0.0)
    else:
        raise ValueError("kind must be 'sine' or 'pulse'")
    j = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, f"{name}_slide"); a = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_ACTUATOR, f"{name}_act")
    xa = float(data.qpos[model.jnt_qposadr[j]])
    data.ctrl[a] = v + 20.0 * (x - xa)
    return x


# ------------------------------------------------------------------------------------------------ egg drop / protected payload
def payload_container(spec, pos, *, size=(0.12, 0.12, 0.12), wall=0.006, container_mass=0.15, payload_mass=0.06, payload_size=(0.022, 0.022, 0.03),
                      suspension_stiffness=300.0, suspension_damping=2.0, stroke=0.04, name="cont", rgba=(0.8, 0.6, 0.3, 1), friction=0.8):
    """A closed box (the protective package) with a payload (egg-shaped ellipsoid) suspended inside on springs in x, y and z. The suspension models the
    padding: stiffness (N/m), damping (N s/m) and stroke (m of travel before it bottoms out against the container; hitting the stroke limit is what
    makes an under-padded design fail). The container is a free body: place it at the drop height with `pos`. Adds an accelerometer on the payload.
    Returns dict(container, payload, accel_sensor). Read peak deceleration with measure.sensor_value(model, data, accel_sensor) and measure.Peak; set
    CHECK_DT equal to the model timestep so impact peaks are not missed. Use settle_seconds = 0 for drop tests.
    Suspensions stiffer than sqrt(k/m_payload) * timestep ~ 0.8 are unstable, so k is clamped to that limit (see 'clamped_for_stability' in the return).
    Measured on a 1 m drop of a 60 g payload (stroke 8 cm): soft k=20 bottoms out (~40 g), k=200 is best (~22 g), k=2000 ~43 g, k=20000 ~69 g."""
    hx, hy, hz = size[0] / 2, size[1] / 2, size[2] / 2
    k_max = payload_mass * (0.8 / max(spec.option.timestep, 1e-6)) ** 2          # explicit-integration stability: sqrt(k/m) * dt < ~0.8
    clamped = suspension_stiffness > k_max
    if clamped:
        suspension_stiffness = k_max
    suspension_damping = min(suspension_damping, 1.5 * math.sqrt(suspension_stiffness * payload_mass) * 2)
    c = spec.worldbody.add_body(name=name, pos=list(pos)); c.add_freejoint(name=f"{name}_free")
    wm = container_mass / 6.0
    for k, (gp, gs) in enumerate([([0, 0, -hz], [hx, hy, wall / 2]), ([0, 0, hz], [hx, hy, wall / 2]), ([-hx, 0, 0], [wall / 2, hy, hz]),
                                  ([hx, 0, 0], [wall / 2, hy, hz]), ([0, -hy, 0], [hx, wall / 2, hz]), ([0, hy, 0], [hx, wall / 2, hz])]):
        c.add_geom(name=f"{name}_wall{k}", type=G.mjGEOM_BOX, size=gs, pos=gp, mass=wm, friction=[friction, 0.005, 0.0001], rgba=list(rgba))
    p = c.add_body(name=f"{name}_payload", pos=[0, 0, 0])
    for ax, nm in ((0, "x"), (1, "y"), (2, "z")):
        a = [0, 0, 0]; a[ax] = 1
        _joint(p, f"{name}_s{nm}", J.mjJNT_SLIDE, a, stiffness=suspension_stiffness, damping=suspension_damping, rng=(-stroke, stroke))
    p.add_geom(name=f"{name}_egg", type=G.mjGEOM_ELLIPSOID, size=list(payload_size), mass=payload_mass, rgba=[0.97, 0.95, 0.88, 1], contype=0, conaffinity=0)
    p.add_site(name=f"{name}_site", pos=[0, 0, 0], size=[0.004, 0, 0])
    spec.add_sensor(name=f"{name}_accel", type=mujoco.mjtSensor.mjSENS_ACCELEROMETER, objtype=mujoco.mjtObj.mjOBJ_SITE, objname=f"{name}_site")
    return dict(container=name, payload=f"{name}_payload", accel_sensor=f"{name}_accel", stiffness_used=suspension_stiffness, clamped_for_stability=clamped)
