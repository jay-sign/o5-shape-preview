"""Artifact system: every scenario, run, figure, metric table and report lives in one workspace folder.

workspace/
  scenarios/<name>/city.json.gz  meta.json  thumbnail.png     (editable, reloadable scenarios)
  runs/<stamp>_<name>_<kind>/    run.json  edges.csv  roads.geojson  frames.npz  animation.gif  figures/
  comparisons/<name>/            comparison.json  metrics.csv  report.html  figures/
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import re
from pathlib import Path

import numpy as np

from .model import City, UrbanSimError
from .render import render_png
from .video import find_ffmpeg, render_video


def slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", s).strip("-").lower() or "unnamed"


def _jsonable(o):
    if isinstance(o, dict):
        return {k: _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    return o


class Workspace:
    def __init__(self, path="cityflow_workspace"):
        self.root = Path(path)
        for d in ("scenarios", "runs", "comparisons"):
            (self.root / d).mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ scenarios
    def save_scenario(self, city: City, notes: str = "", thumbnail: bool = True) -> Path:
        d = self.root / "scenarios" / slug(city.scenario)
        d.mkdir(parents=True, exist_ok=True)
        city.save(d / "city.json.gz")
        meta = dict(name=city.name, scenario=city.scenario, parent=city.parent, notes=notes,
                    saved=dt.datetime.now().isoformat(timespec="seconds"), summary=city.summary(),
                    edits=[e["text"] for e in city.edit_log])
        (d / "meta.json").write_text(json.dumps(_jsonable(meta), indent=2))
        if thumbnail:
            render_png(city, d / "thumbnail.png", size=(640, 480), dpi=80)
        return d

    def load_scenario(self, name: str) -> City:
        f = self.root / "scenarios" / slug(name) / "city.json.gz"
        if not f.exists():
            raise UrbanSimError(f"No saved scenario {name!r}. Have: {self.list_scenarios()}")
        return City.open(f)

    def list_scenarios(self) -> list[str]:
        return sorted(p.parent.name for p in (self.root / "scenarios").glob("*/city.json.gz"))

    # ------------------------------------------------------------------ runs
    def record_run(self, city: City, kind: str = "auto", animation: bool = True, figures=("vc",),
                   label: str = "") -> Path:
        """Store results already computed on ``city`` (run ``city.assign()`` / ``city.simulate()`` first)."""
        kinds = [k for k in ("assignment", "micro") if k in city.results] if kind == "auto" else [kind]
        if not kinds or any(k not in city.results for k in kinds):
            raise UrbanSimError("Nothing to record: run city.assign() or city.simulate() first.")
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        d = self.root / "runs" / f"{stamp}_{slug(city.scenario)}{('_' + slug(label)) if label else ''}"
        (d / "figures").mkdir(parents=True, exist_ok=True)
        info = dict(scenario=city.scenario, parent=city.parent, created=stamp, label=label,
                    edits=[e["text"] for e in city.edit_log], summary=city.summary(), results={})
        for k in kinds:
            res = city.results[k]
            info["results"][k] = dict(metrics=res.metrics, params=res.params)
            self._edge_csv(city, res, d / f"edges_{k}.csv")
            self.export_geojson(city, d / f"roads_{k}.geojson", res)
            for fig in figures:
                render_png(city, d / "figures" / f"{k}_{fig}.png", fig if fig != "style" else "style", res,
                           bottlenecks=6 if k == "assignment" else 0, size=(1400, 1050), dpi=120)
            if k == "micro" and res.n_frames:
                np.savez_compressed(d / "frames.npz", **res.frames)
                if animation:
                    render_video(city, d / ("simulation.mp4" if find_ffmpeg() else "simulation.gif"), micro=res, size="720p", speed=8.0)
        render_png(city, d / "figures" / "style.png", size=(1400, 1050), dpi=120)
        (d / "run.json").write_text(json.dumps(_jsonable(info), indent=2))
        return d

    def _edge_csv(self, city, res, path):
        if res.kind == "assignment":
            rows = res.edge_table()
        else:
            n = res.net
            rows = [dict(edge=int(n.eid[i]), name=n.edges[i].label, road=n.edges[i].road,
                         flow_vph=round(float(res.edge_flow[i]), 1), speed_kmh=round(float(res.edge_speed[i]), 1),
                         density_veh_km_lane=round(float(res.edge_density[i]), 1)) for i in range(n.E)]
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader(); w.writerows(rows)

    def list_runs(self) -> list[dict]:
        out = []
        for p in sorted((self.root / "runs").glob("*/run.json")):
            j = json.loads(p.read_text())
            out.append(dict(path=str(p.parent), scenario=j["scenario"], created=j["created"],
                            kinds=list(j["results"])))
        return out

    def load_metrics(self, run_dir) -> dict:
        return json.loads((Path(run_dir) / "run.json").read_text())["results"]

    # ------------------------------------------------------------------ comparisons / exports
    def save_comparison(self, cmp, name: str | None = None, report: bool = True) -> Path:
        name = name or "-vs-".join(slug(c.scenario) for c in cmp.scenarios)
        d = self.root / "comparisons" / name
        (d / "figures").mkdir(parents=True, exist_ok=True)
        (d / "comparison.json").write_text(json.dumps(_jsonable(cmp.to_dict()), indent=2))
        with open(d / "metrics.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["metric", "unit", *[c.scenario for c in cmp.scenarios], *[f"delta_{c.scenario}" for c in cmp.others]])
            for r in cmp.table():
                w.writerow([r["label"], r["unit"], *[round(v, 3) for v in r["values"]], *[round(v, 3) for v in r["delta"][1:]]])
        for c in cmp.others:
            render_png(c, d / "figures" / f"delta_{slug(c.scenario)}.png", "delta", c.results[cmp.kind], cmp.base,
                       size=(1400, 1050), dpi=120)
        if report:
            cmp.save_report(d / "report.html")
        return d

    def export_geojson(self, city: City, path, result=None) -> Path:
        """Roads (with simulation values when given) as WGS84 GeoJSON for QGIS, kepler.gl, geojson.io ..."""
        vals = {}
        if result is not None:
            for k in ("flow", "vc", "speed", "delay"):
                try:
                    vals[k] = result.edge_values(k)
                except KeyError:
                    pass
        feats = []
        for e in city.edges.values():
            lat, lon = city.projection.inverse(e.geom[:, 0], e.geom[:, 1])
            props = dict(id=e.id, name=e.name, road=e.road, lanes=e.lanes, speed_kmh=e.speed, bridge=e.elevated,
                         added=e.added, **{k: round(v.get(e.id, 0.0), 3) for k, v in vals.items()})
            feats.append(dict(type="Feature", properties=props,
                              geometry=dict(type="LineString", coordinates=np.round(np.stack([lon, lat], 1), 6).tolist())))
        Path(path).write_text(json.dumps(_jsonable(dict(type="FeatureCollection", features=feats))))
        return Path(path)

    def export_figure(self, city: City, name: str, mode="style", result=None, **kw) -> Path:
        ext = Path(name).suffix or ".png"
        p = self.root / "figures" / (Path(name).stem + ext)
        p.parent.mkdir(exist_ok=True)
        return render_png(city, p, mode, result, **kw)


def _has_ffmpeg():
    import shutil
    return shutil.which("ffmpeg") is not None
