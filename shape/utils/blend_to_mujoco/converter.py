"""The public API: BlendToMuJoCo / convert()."""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import __version__
from .extract import extract_scene
from .geometry import QUALITY, plan_collision
from .mjcf import Item, write_mjcf
from .terrain import build_heightfield, tile_mesh
from .util import quat_to_mat, safe_name

_TERRAIN_NAMES = re.compile(r"terrain|ground|landscape|land|hill|mountain|island|dune|valley|plain|floor", re.I)
_DECOR_NAMES = re.compile(
    r"(decor|decal|visual|vis|grass|foliage|leaves|leaf|cloud|bloom|flower|wildflower|"
    r"popp|dais|buttercup|clover|tuft|glow|particle|swallow|bird|sky)",
    re.I
)
_RB_SHAPE = {"BOX": "box", "SPHERE": "sphere", "CYLINDER": "cylinder", "CONVEX_HULL": "hull",
             "CONE": "hull", "CAPSULE": "hull", "MESH": "decompose"}


def _truthy(v) -> bool:
    return str(v).strip().lower() not in ("0", "false", "no", "off", "")


@dataclass
class ConversionResult:
    """What you get back from a conversion."""
    xml_path: Path
    out_dir: Path
    report: dict
    report_path: Path
    from_cache: bool = False

    def load(self):
        """Return (model, data) ready for mujoco.mj_step."""
        import mujoco
        m = mujoco.MjModel.from_xml_path(str(self.xml_path))
        return m, mujoco.MjData(m)

    def view(self):
        """Open the interactive MuJoCo viewer (blocks until closed)."""
        import mujoco.viewer
        m, d = self.load()
        mujoco.viewer.launch(m, d)

    @property
    def passed(self) -> bool | None:
        return self.report.get("validation", {}).get("passed")

    def summary(self) -> str:
        r = self.report
        s = r["summary"]
        lines = [f"{r['blend']} -> {self.xml_path}",
                 f"  objects: {s['objects']}  (static {s['static']}, dynamic {s['dynamic']}, "
                 f"terrain {s['terrain']}, visual-only {s['decor']})",
                 f"  collision geoms: {s['collision_geoms']}   unique collision shapes: {s['unique_plans']}"]
        v = r.get("validation")
        if v:
            f, d = v["fidelity"], v["drop_test"]
            lines.append(f"  validation: {'PASS' if v['passed'] else 'CHECK REPORT'} - "
                         f"{f['within_tolerance']:.1%} of surface within {f['tolerance_m']} m, "
                         f"{d['fell_through']}/{d['probes']} probes fell through")
        for w in r["warnings"][:5]:
            lines.append(f"  ! {w}")
        return "\n".join(lines)

    __str__ = summary


class BlendToMuJoCo:
    """Convert a .blend scene into a ready-to-simulate MuJoCo model.

        result = BlendToMuJoCo("village.blend", "out/").convert()
        model, data = result.load()

    Parameters
    ----------
    blend_path, out_dir : where to read from / write to.
    quality : "fast" | "balanced" | "precise" - trades collision accuracy for speed.
    dynamic : object names (wildcards allowed) that should move. Objects with an ACTIVE
        Blender rigid body, or a custom property ``mj_dynamic = 1``, are dynamic automatically.
    terrain : "auto" (detect), a name / list of names, or None to disable heightfields.
    validate : probe the result against the original surface and drop test spheres on it.
    cache : skip all work when the .blend and options are unchanged.
    verbose : print progress.
    xml_name : filename for the generated MJCF document (default: ``scene.xml``).
    metadata_dir : where conversion reports and the cache stamp are stored.
        Defaults to ``out_dir`` for backward compatibility.

    Per-object overrides: add custom properties in Blender -
    ``mj_collision`` (auto|none|box|sphere|cylinder|hull|decompose|heightfield),
    ``mj_dynamic`` (0/1), ``mj_mass`` (kg), ``mj_friction``.
    """

    def __init__(self, blend_path, out_dir, *, quality: str = "balanced", dynamic=(),
                 terrain="auto", validate: bool = True, cache: bool = True, verbose: bool = True,
                 xml_name: str = "scene.xml", metadata_dir=None, reporter=None):
        if quality not in QUALITY:
            raise ValueError(f"quality must be one of {list(QUALITY)}")
        self.blend = Path(blend_path)
        if not self.blend.is_file():
            raise FileNotFoundError(self.blend)
        self.out = Path(out_dir)
        self.quality = quality
        self.dynamic = [dynamic] if isinstance(dynamic, str) else list(dynamic)
        self.terrain = terrain
        self.validate = validate
        self.cache = cache
        self.verbose = verbose
        if Path(xml_name).name != xml_name or not xml_name.endswith(".xml"):
            raise ValueError("xml_name must be a simple .xml filename")
        self.xml_name = xml_name
        self.metadata_dir = Path(metadata_dir) if metadata_dir is not None else self.out
        self.reporter = reporter

    # ------------------------------------------------------------------ helpers
    def _log(self, msg: str):
        if self.verbose:
            print(f"[blend2mujoco] {msg}", flush=True)

    def _fingerprint(self) -> str:
        h = hashlib.sha256(self.blend.read_bytes())
        h.update(json.dumps([self.quality, self.dynamic, str(self.terrain), self.validate, self.xml_name,
                             __version__], sort_keys=True).encode())
        return h.hexdigest()

    # ------------------------------------------------------------------ main
    def convert(self, in_subprocess: bool = True) -> ConversionResult:
        t_start = time.time()
        self.out.mkdir(parents=True, exist_ok=True)
        self.metadata_dir.mkdir(parents=True, exist_ok=True)
        stamp = self.metadata_dir / ".blend2mujoco.json"
        report_path = self.metadata_dir / "report.md"
        fp = self._fingerprint()
        xml_path = self.out / self.xml_name
        if self.cache and stamp.is_file() and xml_path.is_file():
            try:
                saved = json.loads(stamp.read_text())
                if saved["fingerprint"] == fp:
                    self._log("unchanged since last run - using cached output")
                    return ConversionResult(xml_path, self.out, saved["report"],
                                            report_path, from_cache=True)
            except Exception:
                pass

        if in_subprocess and not os.environ.get("_BLEND2MUJOCO_SUBPROC"):
            return self._convert_in_subprocess(xml_path, report_path, stamp)

        assets = self.out / "assets"
        shutil.rmtree(assets, ignore_errors=True)
        self._log(f"reading {self.blend.name} with bpy")
        scene = extract_scene(self.blend, assets / "textures")
        if not scene.instances:
            raise ValueError("no visible mesh objects found in the .blend")
        self._log(f"{len(scene.instances)} objects, {len(scene.meshes)} unique meshes, "
                  f"{len(scene.materials)} materials")

        warnings: list[str] = [f"skipped '{n}': {why}" for n, why in scene.skipped]
        items = self._classify(scene, warnings)
        self._build_collision(scene, items, warnings)

        self._log("writing MJCF")
        xml_path = write_mjcf(scene, items, self.out, xml_name=self.xml_name)

        validation = None
        if self.validate:
            self._log("validating against the original surface")
            validation = self._validate(xml_path, scene, items, warnings)

        report = self._make_report(scene, items, warnings, validation, time.time() - t_start)
        report_path.write_text(_markdown(report))
        (self.metadata_dir / "report.json").write_text(json.dumps(report, indent=2, default=_jsonable))
        stamp.write_text(json.dumps(dict(fingerprint=fp, report=json.loads(json.dumps(report, default=_jsonable)))))
        res = ConversionResult(xml_path, self.out, json.loads(json.dumps(report, default=_jsonable)), report_path)
        self._log("done in %.1fs" % (time.time() - t_start))
        return res

    def _convert_in_subprocess(self, xml_path: Path, report_path: Path, stamp: Path) -> ConversionResult:
        repo_root = Path(__file__).resolve().parents[3]
        python_bin = None
        cand = repo_root / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        if cand.is_file():
            python_bin = str(cand.resolve())
        else:
            try:
                from shape_tools.registry import VENV_PYTHON
                if Path(VENV_PYTHON).is_file():
                    python_bin = str(VENV_PYTHON)
            except Exception:
                pass
        if not python_bin:
            python_bin = sys.executable or "python"

        cfg = {
            "blend_path": str(self.blend.resolve()),
            "out_dir": str(self.out.resolve()),
            "quality": self.quality,
            "dynamic": self.dynamic,
            "terrain": self.terrain,
            "validate": self.validate,
            "cache": self.cache,
            "verbose": self.verbose,
            "xml_name": self.xml_name,
            "metadata_dir": str(self.metadata_dir.resolve()),
        }
        cfg_path = self.metadata_dir / ".convert_config.json"
        cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")

        child_env = dict(os.environ)
        child_env["_BLEND2MUJOCO_SUBPROC"] = "1"
        child_env["PYTHONUNBUFFERED"] = "1"
        py_path = os.pathsep.join(filter(None, [str(repo_root), child_env.get("PYTHONPATH", "")]))
        child_env["PYTHONPATH"] = py_path

        self._log(f"running isolated bpy extraction subprocess for {self.blend.name}")
        proc = subprocess.Popen(
            [str(python_bin), "-u", "-B", "-m", "shape.utils.blend_to_mujoco", str(cfg_path)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=child_env,
            cwd=str(repo_root),
        )

        try:
            from shape_tools.runner import register_active_process, unregister_active_process, is_cancelled
            register_active_process(proc)
        except Exception:
            register_active_process = None
            unregister_active_process = None
            is_cancelled = lambda: False

        output_lines: list[str] = []
        total_bodies = 0
        done_bodies = 0

        try:
            while True:
                if is_cancelled():
                    try:
                        if sys.platform == "win32":
                            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                                           capture_output=True, timeout=2)
                        proc.kill()
                    except Exception:
                        pass
                    raise RuntimeError("Conversion cancelled by user.")

                line = proc.stdout.readline() if proc.stdout else ""
                if line:
                    output_lines.append(line)
                    sys.stderr.write(line)
                    sys.stderr.flush()

                    # Grounded progress directly from subprocess output
                    line_str = line.strip()
                    if "[blend2mujoco]" in line_str:
                        m_total = re.search(r"building collision for (\d+) bodies", line_str)
                        if m_total:
                            total_bodies = int(m_total.group(1))
                            if self.reporter and hasattr(self.reporter, "phase_progress"):
                                self.reporter.phase_progress("World Setup", note="Compiling 3D scene", detail=f"0 of {total_bodies} meshes", progress=5)
                        elif total_bodies > 0 and re.match(r"\[blend2mujoco\]\s+([A-Za-z0-9_]+):", line_str):
                            m_mesh = re.match(r"\[blend2mujoco\]\s+([A-Za-z0-9_]+):", line_str)
                            mesh_name = m_mesh.group(1)
                            done_bodies += 1
                            pct = min(88, int(5 + (done_bodies / max(1, total_bodies)) * 80))
                            if self.reporter and hasattr(self.reporter, "phase_progress"):
                                self.reporter.phase_progress("World Setup", note="Compiling 3D scene", detail=f"{mesh_name} ({done_bodies} of {total_bodies})", progress=pct)
                        elif "sampling heightfield" in line_str:
                            m_h = re.search(r"terrain '([^']+)': sampling heightfield", line_str)
                            t_name = m_h.group(1) if m_h else "terrain"
                            if self.reporter and hasattr(self.reporter, "phase_progress"):
                                self.reporter.phase_progress("World Setup", note="Compiling 3D scene", detail=f"Sampling {t_name}", progress=89)
                        elif "writing MJCF" in line_str:
                            if self.reporter and hasattr(self.reporter, "phase_progress"):
                                self.reporter.phase_progress("World Setup", note="Compiling 3D scene", detail="Writing simulation assets", progress=94)
                        elif "validating" in line_str:
                            if self.reporter and hasattr(self.reporter, "phase_progress"):
                                self.reporter.phase_progress("World Setup", note="Compiling 3D scene", detail="Validating collision bounds", progress=97)
                        elif "done in" in line_str:
                            if self.reporter and hasattr(self.reporter, "phase_progress"):
                                self.reporter.phase_progress("World Setup", note="3D scene ready", detail="Environment compiled", progress=100)
                elif proc.poll() is not None:
                    break
                else:
                    time.sleep(0.05)

            proc.wait()
        finally:
            if unregister_active_process is not None:
                unregister_active_process(proc)

        if proc.returncode != 0:
            tail = "".join(output_lines[-30:])
            raise RuntimeError(f"blend_to_mujoco subprocess failed with exit code {proc.returncode}:\n{tail}")

        if not xml_path.is_file():
            tail = "".join(output_lines[-30:])
            raise RuntimeError(f"blend_to_mujoco exited 0 but target XML was not created: {xml_path}\n{tail}")

        report = {}
        if stamp.is_file():
            try:
                saved = json.loads(stamp.read_text(encoding="utf-8"))
                report = saved.get("report", {})
            except Exception:
                pass

        return ConversionResult(xml_path, self.out, report, report_path)

    # ------------------------------------------------------------------ stages
    def _classify(self, scene, warnings) -> list[Item]:
        items: list[Item] = []
        world = {}
        for inst in scene.instances:
            md = scene.meshes[inst.mesh_key]
            world[inst.name] = md.verts @ quat_to_mat(inst.quat).T + inst.pos
        allv = np.vstack(list(world.values()))
        s_lo, s_hi = allv.min(0), allv.max(0)
        s_ext = np.maximum(s_hi - s_lo, 1e-9)

        forced_terrain = [] if self.terrain in ("auto", None, False) else \
            ([self.terrain] if isinstance(self.terrain, str) else list(self.terrain))

        for inst in scene.instances:
            md = scene.meshes[inst.mesh_key]
            wv = world[inst.name]
            ext = wv.max(0) - wv.min(0)
            diag = float(np.linalg.norm(ext))
            props, rb = inst.props, inst.rigid_body
            mode = str(props.get("mj_collision", "auto")).lower()
            dyn = any(fnmatch.fnmatch(inst.name, p) for p in self.dynamic)
            mass = float(props["mj_mass"]) if "mj_mass" in props else None
            fric = float(props["mj_friction"]) if "mj_friction" in props else None
            notes = []
            if rb is not None:
                if rb["type"] == "ACTIVE" and rb["enabled"] and not rb["kinematic"]:
                    dyn = True
                    notes.append("Blender active rigid body")
                    mass = mass if mass is not None else rb["mass"]
                fric = fric if fric is not None else rb["friction"]
                if mode == "auto":
                    mode = _RB_SHAPE.get(rb["shape"], "auto")
            if "mj_dynamic" in props:
                dyn = _truthy(props["mj_dynamic"])
            if mode == "auto" and (diag < 0.05 or _DECOR_NAMES.search(inst.name)):
                mode = "none"
            role = "dynamic" if dyn else ("decor" if mode == "none" else "static")

            if not dyn and mode in ("auto", "heightfield") and self.terrain is not None and self.terrain is not False:
                named = bool(_TERRAIN_NAMES.search(inst.name))
                share = float((ext[0] * ext[1]) / (s_ext[0] * s_ext[1]))
                candidate = (ext[:2].max() >= 5.0 and
                             ((ext[2] <= 0.25 * ext[:2].max() and share >= 0.25) or
                              (named and ext[2] <= 0.5 * ext[:2].max()))) \
                    or mode == "heightfield" or inst.name in forced_terrain
                if forced_terrain and inst.name not in forced_terrain and mode != "heightfield":
                    candidate = False
                if candidate:
                    role = "terrain"
            items.append(Item(name=inst.name, inst=inst, mesh=md, role=role, mode=mode,
                              mass=mass if dyn else None, friction=fric, notes=notes))
            items[-1].notes.append(f"{len(md.tris)} triangles")
        return items

    def _build_collision(self, scene, items, warnings):
        q = QUALITY[self.quality]
        cache: dict = {}
        todo = [it for it in items if it.role in ("static", "dynamic")]
        self._log(f"building collision for {len(todo)} bodies "
                  f"({len({(i.mesh.key, i.mode) for i in todo})} unique shapes)")
        for it in items:
            if it.role == "terrain":
                wv = it.mesh.verts @ quat_to_mat(it.inst.quat).T + it.inst.pos
                self._log(f"terrain '{it.name}': sampling heightfield")
                hf = build_heightfield(wv, it.mesh.tris, q["hres"] if it.mode != "heightfield" or True else 384)
                if hf.multi_layer_fraction > 0.02 and it.mode != "heightfield":
                    it.hf = None
                    it.role = "static"
                    it.notes.append(f"{hf.multi_layer_fraction:.0%} of the surface has overhangs/caves; "
                                    "not a clean heightfield, tiled and convex-decomposed instead")
                    uniq = np.unique(it.mesh.tris)
                    remap = np.zeros(uniq.max() + 1, int)
                    remap[uniq] = np.arange(len(uniq))
                    for ti, tris in enumerate(tile_mesh(wv, it.mesh.tris)):
                        u = np.unique(tris)
                        rm = np.zeros(u.max() + 1, int)
                        rm[u] = np.arange(len(u))
                        pl = plan_collision(wv[u], rm[tris], "auto", self.quality)
                        it.tiles.append((pl, f"{safe_name(it.name)}_tile{ti}"))
                    continue
                it.hf = hf
                it.notes.append(f"heightfield {hf.data.shape[1]}x{hf.data.shape[0]} cells of {hf.cell:.2f} m, "
                                f"elevation {hf.z_min:.2f}..{hf.z_max:.2f} m" + (" (flat -> box)" if hf.flat else ""))
                if hf.miss_fraction > 0.05:
                    warnings.append(f"terrain '{it.name}': {hf.miss_fraction:.0%} of the grid is outside the mesh "
                                    "(filled by extending the nearest surface)")
        for it in todo:
            if it.role == "terrain" or it.hf is not None:
                continue
            key = (it.mesh.key, it.mode)
            if key not in cache:
                cache[key] = (plan_collision(it.mesh.verts, it.mesh.tris, it.mode, self.quality),
                              f"{safe_name(it.mesh.key)}_{it.mode}")
                pl = cache[key][0]
                self._log(f"  {it.name}: {pl.method}" + (f" ({len(pl.geoms)} hulls)" if pl.method == "decompose" else ""))
                cov = pl.info.get("coverage")
                if cov is not None and cov < 0.9:
                    warnings.append(f"'{it.name}': convex decomposition covers only {cov:.0%} of the surface; "
                                    "try quality='precise' or simplify the mesh")
            it.plan, it.plan_id = cache[key]
            if it.plan.method == "none":
                it.role = "decor"
        self._plans_unique = len(cache)

    def _validate(self, xml_path, scene, items, warnings):
        from .validate import validate_model
        vs, ts, off = [], [], 0
        for it in items:
            if it.role == "decor":
                continue
            wv = it.mesh.verts @ quat_to_mat(it.inst.quat).T + it.inst.pos
            vs.append(wv)
            ts.append(it.mesh.tris + off)
            off += len(wv)
        try:
            v = validate_model(xml_path, np.vstack(vs), np.vstack(ts))
        except Exception as e:                                  # a compile failure is the key signal
            warnings.append(f"MuJoCo failed to load the generated model: {e}")
            return dict(passed=False, error=str(e))
        if not v["passed"]:
            f = v["fidelity"]
            warnings.append(f"validation: only {f['within_tolerance']:.0%} of sampled surface points are within "
                            f"{f['tolerance_m']} m (p95 error {f['p95_err_m']} m)")
        return v

    def _make_report(self, scene, items, warnings, validation, seconds):
        objs = []
        ngeoms = 0
        for it in items:
            method = ("heightfield" if it.hf is not None and not it.hf.flat else
                      "box (flat terrain)" if it.hf is not None else
                      f"tiled ({len(it.tiles)} tiles)" if it.tiles else
                      it.plan.method if it.plan else "none (visual only)")
            n = (1 if it.hf is not None else sum(len(p.geoms) for p, _ in it.tiles) if it.tiles
                 else len(it.plan.geoms) if it.plan else 0)
            ngeoms += n
            objs.append(dict(name=it.name, role=it.role, collision=method, geoms=n,
                             notes="; ".join(it.notes + ([f"{k}={v}" for k, v in it.plan.info.items()
                                                          if k in ("coverage", "fallback", "seconds")] if it.plan else []))))
        roles = [o["role"] for o in objs]
        return dict(
            blend=scene.blend_name, version=__version__, quality=self.quality, seconds=round(seconds, 1),
            unit_scale=scene.unit_scale,
            summary=dict(objects=len(objs), static=roles.count("static"), dynamic=roles.count("dynamic"),
                         terrain=roles.count("terrain"), decor=roles.count("decor"), collision_geoms=ngeoms,
                         unique_plans=getattr(self, "_plans_unique", 0), lights=len(scene.lights),
                         cameras=len(scene.cameras), materials=len(scene.materials)),
            objects=objs, warnings=warnings, validation=validation)


def convert(blend_path, out_dir, **kwargs) -> ConversionResult:
    """One-liner: ``convert("scene.blend", "out/")`` (see BlendToMuJoCo for options)."""
    return BlendToMuJoCo(blend_path, out_dir, **kwargs).convert()


def _jsonable(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


def _markdown(r: dict) -> str:
    s = r["summary"]
    L = [f"# {r['blend']} -> MuJoCo", "",
         f"blend2mujoco {r['version']} | quality `{r['quality']}` | {r['seconds']} s | unit scale {r['unit_scale']}", "",
         f"**{s['objects']} objects**: {s['static']} static, {s['dynamic']} dynamic, {s['terrain']} terrain, "
         f"{s['decor']} visual-only. {s['collision_geoms']} collision geoms from {s['unique_plans']} unique shapes. "
         f"{s['materials']} materials, {s['lights']} lights, {s['cameras']} cameras.", ""]
    v = r.get("validation")
    if v and "fidelity" in v:
        f, d = v["fidelity"], v["drop_test"]
        L += ["## Validation", f"Result: **{'PASS' if v['passed'] else 'CHECK'}**", "",
              f"- Collision surface vs original: {f['within_tolerance']:.1%} of {f['samples']} samples within "
              f"{f['tolerance_m']} m (mean {f['mean_err_m']} m, p95 {f['p95_err_m']} m, max {f['max_err_m']} m)",
              f"- Collision missing where the original has surface: {f['collision_missing']}; extra: {f['collision_extra']}",
              f"- Drop test: {d['probes']} spheres (r={d['radius_m']} m), {d['fell_through']} fell through, "
              f"NaN={d['nan']}, end speed {d['max_speed_at_end']} m/s", ""]
    if r["warnings"]:
        L += ["## Warnings"] + [f"- {w}" for w in r["warnings"]] + [""]
    L += ["## Objects", "", "| object | role | collision | geoms | notes |", "|---|---|---|---|---|"]
    L += [f"| {o['name']} | {o['role']} | {o['collision']} | {o['geoms']} | {o['notes']} |" for o in r["objects"]]
    L += ["", "To override a decision, add a custom property on the object in Blender: "
          "`mj_collision` (auto/none/box/sphere/cylinder/hull/decompose/heightfield), `mj_dynamic`, "
          "`mj_mass`, `mj_friction`.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1].endswith(".json"):
        cfg_path = Path(sys.argv[1])
        if cfg_path.is_file():
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            c = BlendToMuJoCo(
                cfg["blend_path"],
                cfg["out_dir"],
                quality=cfg.get("quality", "balanced"),
                dynamic=cfg.get("dynamic", ()),
                terrain=cfg.get("terrain", "auto"),
                validate=cfg.get("validate", True),
                cache=cfg.get("cache", True),
                verbose=cfg.get("verbose", True),
                xml_name=cfg.get("xml_name", "scene.xml"),
                metadata_dir=cfg.get("metadata_dir"),
            )
            c.convert(in_subprocess=False)
            sys.exit(0)
    sys.exit(1)
