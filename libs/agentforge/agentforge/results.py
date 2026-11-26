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
:root{color-scheme:light dark;--serif:"Source Serif 4","Iowan Old Style",Georgia,serif;--sans:"IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif;--mono:"IBM Plex Mono",ui-monospace,"SF Mono",Menlo,monospace;
--bg:#f4f1e8;--panel:#fbf9f3;--line:#ddd7c7;--line2:#bfb8a4;--ink:#1c1b18;--on-ink:#fbf9f3;--muted:#5c584d;--faint:#8e897a;--acc:#b4452a;--acc-soft:rgba(180,69,42,.1);--blue:#6f8aa8;--cell:#efebdf;--wall:#b9b19c}
@media (prefers-color-scheme:dark){:root{--bg:#111316;--panel:#181b1f;--line:#2a2e34;--line2:#444a53;--ink:#ebe8df;--on-ink:#14161a;--muted:#a9a597;--faint:#787569;--acc:#e47a52;--acc-soft:rgba(228,122,82,.14);--blue:#7fa5ca;--cell:#1d2026;--wall:#4a4f58}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 var(--sans)}main{max-width:1040px;margin:0 auto;padding:40px 24px 56px}
h1{margin:0 0 6px;font:600 clamp(26px,4vw,38px)/1.12 var(--serif);letter-spacing:-.01em}h2{margin:0 0 10px;font:600 20px/1.2 var(--serif)}p{margin:0;color:var(--muted)}
.label{font:11px/1.4 var(--mono);letter-spacing:.08em;text-transform:uppercase;color:var(--faint)}
.top{display:flex;justify-content:space-between;gap:20px;align-items:end;margin-bottom:22px;padding-bottom:18px;border-bottom:1px solid var(--line)}
.pill{font:12px/1 var(--mono);color:var(--muted);background:var(--panel);border:1px solid var(--line);padding:8px 11px;border-radius:6px;white-space:nowrap}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:20px;margin:14px 0}
.grid-wrap{overflow:auto}.grid{display:grid;gap:4px;width:max-content;margin:0 auto}
.cell{width:clamp(20px,calc((min(100vw,1040px) - 110px) / var(--n,10) - 4px),64px);height:clamp(20px,calc((min(100vw,1040px) - 110px) / var(--n,10) - 4px),64px);border-radius:4px;background:var(--cell);border:1px solid var(--line);display:grid;place-items:center;position:relative}
.wall{background:repeating-linear-gradient(135deg,var(--wall) 0 2px,transparent 2px 6px),var(--cell);border-color:var(--line2)}
.exit{background:var(--acc-soft);border-color:var(--acc)}.exit::after{content:"EXIT";font:9px var(--mono);letter-spacing:.08em;color:var(--acc)}
.agent{width:74%;height:74%;border-radius:50%;display:grid;place-items:center;background:var(--blue);color:var(--on-ink);font:600 12px var(--mono);border:1.5px solid var(--ink)}.agent:nth-child(2){background:var(--acc)}.evacuated{opacity:.4}
.controls{display:grid;grid-template-columns:auto 1fr auto;gap:14px;align-items:center;margin-top:18px}
.controls button{font:600 13px var(--sans);border:0;background:var(--ink);color:var(--on-ink);border-radius:6px;padding:9px 18px;cursor:pointer}.controls button:hover{opacity:.88}
.controls input{width:100%;accent-color:var(--ink)}#tick{font:12px var(--mono);color:var(--muted);min-width:64px;text-align:right}
.legend{display:flex;gap:18px;flex-wrap:wrap;color:var(--muted);font:12px var(--mono);margin-top:16px}.dot{display:inline-block;width:12px;height:12px;border-radius:50%;vertical-align:-2px;margin-right:6px;border:1.5px solid var(--ink)}
.log{max-height:180px;overflow:auto;color:var(--muted);font:12.5px/1.6 var(--mono);white-space:pre-wrap}.meta{display:flex;gap:9px;flex-wrap:wrap}
</style><main><div class="top"><div><div class="label">Seeded episode replay</div><h1 id="title"></h1></div><div class="pill" id="status"></div></div>
<section class="card"><div class="meta" id="metrics"></div></section><section class="card"><div class="grid-wrap"><div id="grid" class="grid" role="img" aria-label="Grid-world replay"></div></div>
<div class="controls"><button id="play" type="button">Play</button><input id="scrubber" type="range" min="0" value="0" aria-label="Simulation tick"><span id="tick"></span></div>
<div class="legend"><span><i class="dot" style="background:var(--blue)"></i>agent</span><span><i class="dot" style="background:var(--acc-soft);border-color:var(--acc)"></i>exit</span><span><i class="dot" style="background:var(--wall);border-radius:3px"></i>wall</span></div></section>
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

