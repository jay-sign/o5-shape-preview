"""Optional engine: run the same city and demand in Eclipse SUMO (``pip install eclipse-sumo``).

``city.simulate(engine="sumo")`` exports the network, vehicles with the equilibrium routes, runs SUMO
headless and returns the same :class:`MicroResult` as the built-in engine.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from array import array
from pathlib import Path

import numpy as np

from .assignment import assign
from .micro import MicroResult, sample_trips
from .model import City, UrbanSimError


def _find(binary: str) -> str:
    p = shutil.which(binary)
    if p:
        return p
    homes = [os.environ.get("SUMO_HOME")]
    try:
        import sumo
        homes.append(sumo.SUMO_HOME)
    except ImportError:
        pass
    for h in filter(None, homes):
        c = Path(h) / "bin" / binary
        if c.exists():
            return str(c)
    raise UrbanSimError(f"SUMO not found ({binary}). Install it with `pip install eclipse-sumo` "
                        "or from https://sumo.dlr.de, or use engine='builtin'.")


def sumo_available() -> bool:
    try:
        _find("sumo"); _find("netconvert")
        return True
    except UrbanSimError:
        return False


def run_sumo(city: City, duration: float = 600.0, warmup: float = 300.0, seed: int = 1, step: float = 0.5,
             record: bool = True, demand_fraction: float = 1.0, assignment=None, max_vehicles: int = 40000,
             workdir: str | None = None, keep_files: bool = False, **_) -> MicroResult:
    t_wall = time.time()
    res = assignment or city.results.get("assignment") or assign(city)
    net = res.net
    rng = np.random.default_rng(seed)
    tend = warmup + duration
    trips, frac = sample_trips(res, tend, rng, demand_fraction, max_vehicles, city.sim_opts.get("profile"))
    wd = Path(workdir or tempfile.mkdtemp(prefix="urbansim_sumo_"))
    wd.mkdir(parents=True, exist_ok=True)

    ntype = {"signal": "traffic_light", "stop": "allway_stop"}
    nodes = ET.Element("nodes")
    for i, nid in enumerate(net.city_nodes):
        n = city.nodes[nid]
        ET.SubElement(nodes, "node", id=f"n{i}", x=f"{n.x:.2f}", y=f"{n.y:.2f}", type=ntype.get(n.control, "priority"))
    ET.ElementTree(nodes).write(wd / "net.nod.xml")
    edges = ET.Element("edges")
    for k, e in enumerate(net.edges):
        shape = " ".join(f"{x:.2f},{y:.2f}" for x, y in e.geom)
        ET.SubElement(edges, "edge", id=f"e{k}", attrib={"from": f"n{net.eu[k]}", "to": f"n{net.ev[k]}",
                      "numLanes": str(e.lanes), "speed": f"{net.speed[k]:.2f}", "priority": str(e.rank),
                      "shape": shape, "spreadType": "right"})
    ET.ElementTree(edges).write(wd / "net.edg.xml")
    r = subprocess.run([_find("netconvert"), "-n", str(wd / "net.nod.xml"), "-e", str(wd / "net.edg.xml"),
                        "-o", str(wd / "net.net.xml"), "--no-turnarounds", "--offset.disable-normalization",
                        "--plain.extend-edge-shape", "--no-warnings"], capture_output=True, text=True)
    if r.returncode != 0:
        raise UrbanSimError("netconvert failed: " + r.stderr[-600:])

    routes = ET.Element("routes")
    ET.SubElement(routes, "vType", id="car", accel="1.4", decel="2.0", tau="1.2", length="4.5", minGap="2.0",
                  sigma="0.3", speedFactor="normc(0.95,0.07,0.75,1.15)")
    for i, (td, route) in enumerate(trips):
        v = ET.SubElement(routes, "vehicle", id=f"v{i}", type="car", depart=f"{td:.1f}", departLane="best",
                          departSpeed="max")
        ET.SubElement(v, "route", edges=" ".join(f"e{k}" for k in route))
    ET.ElementTree(routes).write(wd / "trips.rou.xml")
    add = ET.Element("additional")
    ET.SubElement(add, "edgeData", id="ed", file=str(wd / "edgedata.xml"), begin=str(warmup), end=str(tend))
    ET.ElementTree(add).write(wd / "add.xml")
    cmd = [_find("sumo"), "-n", str(wd / "net.net.xml"), "-r", str(wd / "trips.rou.xml"), "-a", str(wd / "add.xml"),
           "--begin", "0", "--end", str(tend), "--step-length", str(step), "--seed", str(seed), "--no-step-log",
           "--no-warnings", "--ignore-route-errors", "--time-to-teleport", "300",
           "--tripinfo-output", str(wd / "tripinfo.xml")]
    if record:
        cmd += ["--fcd-output", str(wd / "fcd.xml"), "--fcd-output.attributes", "x,y,speed"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise UrbanSimError("SUMO failed: " + (r.stderr or r.stdout)[-800:])

    n_all = sum(1 for _, t in ET.iterparse(wd / "tripinfo.xml") if t.tag == "tripinfo")
    arrived = [(float(t.get("duration")), float(t.get("timeLoss", 0)), float(t.get("routeLength", 0)))
               for _, t in ET.iterparse(wd / "tripinfo.xml") if t.tag == "tripinfo" and float(t.get("arrival", 0)) >= warmup]
    a = np.array(arrived) if arrived else np.zeros((1, 3))
    flow, speed, dens = np.zeros(net.E), net.speed * 3.6, np.zeros(net.E)
    for _, el in ET.iterparse(wd / "edgedata.xml"):
        if el.tag == "edge":
            k = int(el.get("id")[1:])
            flow[k] = float(el.get("left", el.get("entered", 0))) / duration * 3600
            if el.get("speed") is not None:
                speed[k] = float(el.get("speed")) * 3.6
            dens[k] = float(el.get("density", 0)) / net.lanes[k]
    frames = {}
    if record:
        ts, off, xy, sp, ids = [], [0], array("f"), array("f"), array("i")
        for _, el in ET.iterparse(wd / "fcd.xml"):
            if el.tag == "timestep":
                t = float(el.get("time"))
                if t >= warmup and abs(t - round(t)) < 1e-6:
                    ts.append(t - warmup)
                    for v in el:
                        xy.extend((float(v.get("x")), float(v.get("y")))); sp.append(float(v.get("speed")) * 3.6); ids.append(int(v.get("id")[1:]))
                    off.append(len(sp))
                el.clear()
        frames = dict(t=np.array(ts, np.float32), offsets=np.array(off, np.int64),
                      xy=np.frombuffer(xy, np.float32).reshape(-1, 2).copy(), speed=np.frombuffer(sp, np.float32).copy(), id=np.frombuffer(ids, np.int32).copy())
    vkm = float(a[:, 2].sum() / 1000)
    vh = float(a[:, 0].sum() / 3600)
    metrics = dict(vehicles_departed=len(trips), vehicles_arrived=len(arrived),
                   vehicles_in_network=max(len(trips) - n_all, 0), vehicles_waiting_to_enter=0,
                   throughput_per_hour=len(arrived) / duration * 3600, mean_travel_time_min=float(a[:, 0].mean() / 60),
                   mean_delay_min=float(a[:, 1].mean() / 60), mean_insertion_delay_s=0.0,
                   avg_speed_kmh=vkm / vh if vh else 0.0, vkt=vkm, vht=vh, stopped_pct=0.0, max_entry_queue=0,
                   gridlock_removed=0, demand_fraction_sampled=frac, simulated_s=duration,
                   runtime_s=round(time.time() - t_wall, 1))
    out = MicroResult(city.scenario, net, metrics, flow, speed, dens, frames,
                      dict(duration=duration, warmup=warmup, seed=seed, engine="sumo"))
    city.results["micro"] = out
    if not keep_files and workdir is None:
        shutil.rmtree(wd, ignore_errors=True)
    return out
