"""Serializable episode traces and compact summaries."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from .core import json_safe


@dataclass(frozen=True)
class SimulationResult:
    name: str
    seed: int
    status: str
    ticks: int
    returns: Mapping[str, float]
    decisions: Sequence[Mapping[str, Any]]
    trace: Sequence[Mapping[str, Any]]
    events: Sequence[Mapping[str, Any]]
    metadata: Mapping[str, Any]

    @property
    def summary(self) -> dict[str, Any]:
        """Return a JSON-friendly high-level result."""
        return {
            "name": self.name,
            "seed": self.seed,
            "status": self.status,
            "ticks": self.ticks,
            "returns": dict(self.returns),
            "event_count": len(self.events),
            "decision_count": len(self.decisions),
        }

    def to_dict(self) -> dict[str, Any]:
        return json_safe({
            "schema_version": 1,
            "name": self.name,
            "seed": self.seed,
            "status": self.status,
            "ticks": self.ticks,
            "returns": self.returns,
            "decisions": self.decisions,
            "trace": self.trace,
            "events": self.events,
            "metadata": self.metadata,
        })

    def save(self, path: str | Path) -> Path:
        """Save the complete replayable trace as indented JSON."""
        target = Path(path).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return target

    def save_grid_replay(self, path: str | Path) -> Path:
        """Write a self-contained slider/playback view for grid-world episodes."""
        if not self.trace:
            raise ValueError("this episode has no trace to replay")
        initial = self.trace[0].get("observations", {})
        first_observation = next((value for value in initial.values() if isinstance(value, dict) and "grid_size" in value), None)
        if first_observation is None:
            raise ValueError("grid replay requires observations with grid_size, exit, and walls fields")
        height, width = first_observation["grid_size"]
        frames = [{
            "tick": 0,
            "agents": {
                agent_id: {"position": item["position"], "evacuated": False}
                for agent_id, item in initial.items()
                if isinstance(item, dict) and "position" in item
            },
            "events": [],
        }]
        for tick, record in enumerate(self.trace, start=1):
            agents = {
                agent_id: {
                    "position": info.get("position"),
                    "evacuated": bool(info.get("evacuated", False)),
                }
                for agent_id, info in record.get("infos", {}).items()
                if isinstance(info, dict) and info.get("position") is not None
            }
            frames.append({"tick": tick, "agents": agents, "events": record.get("events", [])})
        replay_data = {
            "name": self.name,
            "seed": self.seed,
            "status": self.status,
            "returns": dict(self.returns),
            "width": width,
            "height": height,
            "exit": first_observation["exit"],
            "walls": first_observation["walls"],
            "frames": frames,
        }
        payload = json.dumps(json_safe(replay_data), ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
        page = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Agent simulation replay</title>
<style>
:root{color-scheme:light dark;font:16px/1.45 system-ui,sans-serif;--bg:#101820;--panel:#17242f;--ink:#eef4f8;--muted:#a8bac7;--line:#324858;--exit:#207a55}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink)}main{max-width:1050px;margin:0 auto;padding:28px 22px 48px}
h1{margin:0 0 5px;font-size:clamp(22px,4vw,34px)}p{margin:0;color:var(--muted)}.top{display:flex;justify-content:space-between;gap:20px;align-items:end;margin-bottom:20px}
.pill{background:#203747;border:1px solid var(--line);padding:8px 12px;border-radius:999px;white-space:nowrap}.card{background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:18px;margin:14px 0}
.grid-wrap{overflow:auto}.grid{display:grid;gap:5px;width:max-content;margin:0 auto}.cell{width:clamp(20px,calc((min(100vw,1050px) - 110px) / var(--n,10) - 5px),66px);height:clamp(20px,calc((min(100vw,1050px) - 110px) / var(--n,10) - 5px),66px);border-radius:10px;background:#263a49;border:1px solid #395366;display:grid;place-items:center;position:relative}
.wall{background:#536575}.exit{background:var(--exit);border-color:#46c88b}.agent{width:76%;height:76%;border-radius:50%;display:grid;place-items:center;background:#56b4e9;color:#062034;font-size:12px;font-weight:800;border:2px solid #d7f1ff}.agent:nth-child(2){background:#f3bd50;color:#392600}.evacuated{opacity:.45}.controls{display:grid;grid-template-columns:auto 1fr auto;gap:12px;align-items:center;margin-top:16px}.controls button{font:inherit;border:1px solid var(--line);background:#213645;color:var(--ink);border-radius:10px;padding:8px 13px;cursor:pointer}.controls input{width:100%}.legend{display:flex;gap:16px;flex-wrap:wrap;color:var(--muted);font-size:14px;margin-top:14px}.dot{display:inline-block;width:13px;height:13px;border-radius:50%;vertical-align:-2px;margin-right:5px}.log{max-height:180px;overflow:auto;color:var(--muted);font:13px/1.5 ui-monospace,monospace}.meta{display:flex;gap:9px;flex-wrap:wrap}.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
</style><main><div class="top"><div><h1 id="title"></h1><p>Seeded episode replay</p></div><div class="pill" id="status"></div></div>
<section class="card"><div class="meta" id="metrics"></div></section><section class="card"><div class="grid-wrap"><div id="grid" class="grid" role="img" aria-label="Grid-world replay"></div></div>
<div class="controls"><button id="play" type="button">Play</button><input id="scrubber" type="range" min="0" value="0" aria-label="Simulation tick"><span id="tick"></span></div>
<div class="legend"><span><i class="dot" style="background:#56b4e9"></i>agent</span><span><i class="dot" style="background:#46c88b"></i>exit</span><span><i class="dot" style="background:#536575;border-radius:3px"></i>wall</span></div></section>
<section class="card"><h2>Events</h2><div class="log" id="events" aria-live="polite"></div></section>
<script>
const run=__DATA__;const $=id=>document.getElementById(id);$('title').textContent=run.name;$('status').textContent=run.status+' · seed '+run.seed;
const metrics=[['Ticks',run.frames.length-1],...Object.entries(run.returns).map(([k,v])=>[k+' return',Number(v).toFixed(2)])];
for(const [k,v] of metrics){const e=document.createElement('span');e.className='pill';e.textContent=k+': '+v;$('metrics').append(e)}
const grid=$('grid');grid.style.gridTemplateColumns=`repeat(${run.width}, auto)`;grid.style.setProperty('--n',run.width);const cells=[];
for(let r=0;r<run.height;r++)for(let c=0;c<run.width;c++){const e=document.createElement('div');e.className='cell';if(run.walls.some(([wr,wc])=>wr===r&&wc===c))e.classList.add('wall');if(run.exit[0]===r&&run.exit[1]===c)e.classList.add('exit');grid.append(e);cells.push(e)}
const scrub=$('scrubber');scrub.max=run.frames.length-1;let timer=null;
function show(index){const frame=run.frames[index];for(const c of cells)c.querySelectorAll('.agent').forEach(a=>a.remove());for(const [id,a] of Object.entries(frame.agents)){if(!a.position)continue;const cell=cells[a.position[0]*run.width+a.position[1]];if(!cell)continue;const marker=document.createElement('span');marker.className='agent'+(a.evacuated?' evacuated':'');marker.textContent=id.slice(-1).toUpperCase();marker.title=id+(a.evacuated?' · evacuated':'');cell.append(marker)}scrub.value=index;$('tick').textContent='tick '+frame.tick;$('events').textContent=frame.events.length?frame.events.map(e=>JSON.stringify(e)).join('\\n'):'No events at this tick'}
scrub.addEventListener('input',()=>show(Number(scrub.value)));$('play').addEventListener('click',()=>{if(timer){clearInterval(timer);timer=null;$('play').textContent='Play';return}$('play').textContent='Pause';timer=setInterval(()=>{const next=(Number(scrub.value)+1)%run.frames.length;show(next)},500)});show(0);
</script></main></html>""".replace("__DATA__", payload)
        target = Path(path).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page, encoding="utf-8")
        return target


@dataclass(frozen=True)
class SimulationBatch:
    """Replicated episodes plus simple, auditable aggregate statistics."""

    results: Sequence[SimulationResult]

    @property
    def summary(self) -> dict[str, Any]:
        if not self.results:
            return {"episodes": 0, "completion_rate": 0.0, "mean_ticks": 0.0, "mean_returns": {}}
        agent_ids = sorted({agent_id for result in self.results for agent_id in result.returns})
        mean_returns = {
            agent_id: sum(result.returns.get(agent_id, 0.0) for result in self.results) / len(self.results)
            for agent_id in agent_ids
        }
        return {
            "episodes": len(self.results),
            "completion_rate": sum(result.status == "completed" for result in self.results) / len(self.results),
            "mean_ticks": sum(result.ticks for result in self.results) / len(self.results),
            "mean_returns": mean_returns,
        }

    def save(self, path: str | Path) -> Path:
        target = Path(path).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {"schema_version": 1, "summary": self.summary, "episodes": [result.to_dict() for result in self.results]}
        target.write_text(json.dumps(json_safe(payload), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return target

