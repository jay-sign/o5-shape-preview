"""Shared plumbing for the engine-backed workflows (kernel.lab): experiment setup, artifacts, ledger.

Keeps each workflow file down to its science. Everything here is import-light (matplotlib, imageio).
"""
from __future__ import annotations

import re

import json
import time
import uuid
from pathlib import Path
from typing import Any

import numpy as np

from kernel.run import RunLedger, RunRecord, RunStatus
from tools.tool_scope import tool_scope

# one consistent, readable chart style
PALETTE = ["#3A67A8", "#D9703F", "#2A9D8F", "#E0A82E", "#C8507C", "#7C8DA6", "#5b6b7d"]

# chart themes shared by every engine workflow: "light" (reports) and "deep" (matches the cinematic dark films)
THEMES = {
    "light": dict(fig="#ffffff", ax="#ffffff", ink="#101828", muted="#667085", grid="#e9edf2", spine="#d0d5dd",
                  palette=PALETTE),
    # "paper" (the default) is the fog design-system look: white surface, cool ink, soft steel-blue lead, so charts sit cleanly in reports and decks
    "paper": dict(fig="#ffffff", ax="#ffffff", ink="#10131A", muted="#5E6881", grid="#E8EBF2", spine="#DCE1EB",
                  palette=["#3A67A8", "#D9703F", "#2A9D8F", "#E0A82E", "#C8507C", "#7C8DA6", "#5E6881"]),
    "deep": dict(fig="#050b14", ax="#050b14", ink="#e8f1f8", muted="#8ca5b9", grid="#14263a", spine="#24405a",
                 palette=["#4fe3d0", "#ffb347", "#ff5d8f", "#7fa8e0", "#7ae0aa", "#ffd166", "#60cdf0"]),
}


def _mpl_style(theme: str):
    """matplotlib rc dict for a theme, using the bundled Figtree face when available."""
    t = THEMES.get(theme, THEMES["paper"])
    family = "sans-serif"
    try:
        from tools.artifacts import fonts
        if "Figtree" in fonts.register_matplotlib():
            family = "Figtree"
    except Exception:
        pass
    return {
        "font.family": family, "font.size": 11.5, "text.color": t["ink"], "axes.labelcolor": t["muted"],
        "axes.edgecolor": t["spine"], "axes.facecolor": t["ax"], "figure.facecolor": t["fig"], "savefig.facecolor": t["fig"],
        "xtick.color": t["muted"], "ytick.color": t["muted"], "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "axes.grid.axis": "y", "grid.color": t["grid"], "grid.linewidth": 0.9, "axes.axisbelow": True,
        "axes.titleweight": "bold", "axes.titlesize": 15, "axes.titlelocation": "left", "axes.titlepad": 14,
        "legend.frameon": False, "xtick.major.size": 0, "ytick.major.size": 0, "lines.solid_capstyle": "round",
        "axes.prop_cycle": __import__("cycler").cycler(color=t["palette"]),
    }


class Cancelled(Exception):
    pass


class Session:
    """Binds a workflow run to its experiment folder and the UI reporter."""

    def __init__(self, ctx, workflow_id: str):
        self.ctx = ctx
        self.workflow_id = workflow_id
        if ctx.experiment is None:
            ctx.experiment = ctx.project.experiment()
        self.exp = ctx.experiment
        self.reporter = ctx.reporter
        if self.reporter and hasattr(self.reporter, "bind_experiment"):
            self.reporter.bind_experiment(self.exp)
        tool_scope.set_context(
            project=ctx.project,
            experiment=self.exp,
            world=ctx.extra.get("world") if hasattr(ctx, "extra") else None,
            compute_ctx=ctx,
        )
        self.exp.artifacts_dir.mkdir(parents=True, exist_ok=True)
        self.artifacts: list[str] = []
        self.video_notes: dict[str, list[str]] = {}
        self.ledger = RunLedger(self.exp.runs_path)
        self.t0 = time.time()
        self.quality_problems: list[str] = []

    # ---- progress -----------------------------------------------------------------------
    def plan(self, phases: dict[str, float]) -> None:
        """Declare the phases this run will go through and their rough share of the time, e.g. {"Crash tests": 3, "Blender Render": 7}.
        Progress and the time-left estimate are then reported across the whole run."""
        self._plan = {k: max(0.01, float(v)) for k, v in phases.items()}
        self._plan_total = sum(self._plan.values())
        self._plan_done: dict[str, float] = {}

    def _overall(self, phase_fraction: float = 0.0) -> float | None:
        plan = getattr(self, "_plan", None)
        if not plan:
            return None
        done = sum(plan[k] for k in self._plan_done if k in plan)
        cur = plan.get(getattr(self, "_phase", ""), 0.0)
        return min(0.99, (done + cur * max(0.0, min(1.0, phase_fraction))) / self._plan_total)

    def _emit_progress(self, detail: str, fraction: float | None) -> None:
        if not (self.reporter and hasattr(self.reporter, "step_progress")):
            return
        if fraction is not None:
            self._frac = fraction
        overall = self._overall(getattr(self, "_frac", 0.0) if fraction is None else fraction)
        if overall is not None:                       # a bar that only moves forward: repeating a phase per seed must not rewind it
            overall = max(overall, getattr(self, "_last_overall", 0.0))
            self._last_overall = overall
        eta = None
        if overall is not None and overall > 0.03:
            eta = max(0.0, (time.time() - self.t0) * (1 - overall) / overall)
        try:
            self.reporter.step_progress(name=self.workflow_id, detail=detail, progress=None if overall is None else int(overall * 100),
                                        eta_s=None if eta is None else int(eta))
        except TypeError:
            pass

    def phase(self, title: str, message: str = "") -> None:
        prev = getattr(self, "_phase", None)
        if prev is not None and prev != title and getattr(self, "_plan", None) and prev in self._plan:
            self._plan_done[prev] = 1.0
        if prev != title:
            self._frac = 0.0
        self._phase = title
        if self.reporter and hasattr(self.reporter, "phase_started"):
            self.reporter.phase_started(title, message)
        self._emit_progress(message or title, None)

    def progress(self, message: str, fraction: float | None = None) -> None:
        """A note on the live line. `fraction` (0-1) is how far through the current phase this is; it drives the time-left estimate."""
        if self.reporter and hasattr(self.reporter, "phase_progress"):
            try:
                self.reporter.phase_progress(getattr(self, "_phase", "") or self.workflow_id, detail=message,
                                             progress=None if fraction is None else int(fraction * 100))
            except TypeError:
                pass
        self._emit_progress(message, fraction)

    def tracker(self, total: int, label: str = ""):
        """Count through `total` units in the current phase: `t = s.tracker(30, "generation"); t.step("best 2.1")`."""
        sess = self

        class _T:
            n = 0

            def step(self, note: str = "") -> None:
                self.n += 1
                sess.check_cancel()
                sess.progress(f"{label} {self.n}/{total}" + (f": {note}" if note else ""), self.n / max(1, total))
        return _T()

    def draft_ready(self, name: str, note: str = "Draft") -> None:
        """Show a finished first version right away (a quick draft film or chart) while the final is still being made."""
        self._note(name)
        if self.reporter and hasattr(self.reporter, "draft_ready"):
            try:
                self.reporter.draft_ready(name, str(self.path(name)), note)
            except Exception:
                pass

    def _warn(self, message: str) -> None:
        """A non-fatal problem the user should be able to see, and that the result lists."""
        self.problems = getattr(self, "problems", [])
        self.problems.append(message)
        if self.reporter and hasattr(self.reporter, "warning"):
            try:
                self.reporter.warning(message)
            except Exception:
                pass

    def check_cancel(self) -> None:
        if self.ctx.is_cancelled():
            from ai import AgentCancelled
            raise AgentCancelled(f"{self.workflow_id} cancelled by user.")

    # ---- artifacts ----------------------------------------------------------------------
    def path(self, name: str) -> Path:
        return self.exp.artifacts_dir / name

    def _note(self, name: str) -> str:
        if name not in self.artifacts:
            self.artifacts.append(name)
        return name

    def save_json(self, name: str, obj: Any) -> str:
        self.path(name).write_text(json.dumps(obj, indent=2, default=_json_default), encoding="utf-8")
        return self._note(name)

    def save_text(self, name: str, text: str) -> str:
        self.path(name).write_text(text, encoding="utf-8")
        return self._note(name)

    def save_table(self, name: str, header: list[str], rows: list[list], title: str = "") -> str:
        lines = ([f"### {title}", ""] if title else [])
        lines.append("| " + " | ".join(header) + " |")
        lines.append("|" + "|".join(" --- " for _ in header) + "|")
        for r in rows:
            lines.append("| " + " | ".join(_fmt(c) for c in r) + " |")
        return self.save_text(name, "\n".join(lines) + "\n")

    def figure(self, name: str, draw, size=(9, 5), title: str = "", xlabel: str = "", ylabel: str = "",
               subtitle: str = "", theme: str = "paper") -> str | None:
        """`draw(ax)` paints on a themed axes; returns artifact name (None if matplotlib failed)."""
        return self.figure_grid(name, lambda fig, axs: draw(axs[0, 0]), 1, 1, size=size, title=title, xlabel=xlabel,
                                ylabel=ylabel, subtitle=subtitle, theme=theme)

    def figure_grid(self, name: str, draw, nrows: int = 1, ncols: int = 1, size=(9, 5), title: str = "", xlabel: str = "",
                    ylabel: str = "", subtitle: str = "", theme: str = "paper", sharex: bool = False) -> str | None:
        """`draw(fig, axs)` with axs a 2-D array of themed axes. A multi-panel figure with one consistent look."""
        fig = None
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            t = THEMES.get(theme, THEMES["paper"])
            with plt.rc_context(_mpl_style(theme)):
                fig, axs = plt.subplots(nrows, ncols, figsize=size, dpi=170, squeeze=False, sharex=sharex)
                draw(fig, axs)
                for ax in axs.ravel():
                    if ax.get_title() and (nrows > 1 or ncols > 1):
                        ax.set_title(ax.get_title(), fontsize=12.5)
                    if ax.get_legend_handles_labels()[0] and ax.get_legend() is None:
                        ax.legend(loc="best", fontsize=10, labelcolor=t["ink"])
                top = 0.93
                if title and nrows == 1 and ncols == 1:
                    axs[0, 0].set_title(title, pad=32 if subtitle else 14)
                elif title:
                    fig.text(0.02, 0.975, title, fontsize=16, fontweight="bold", va="top", ha="left")
                    top = 0.88 if subtitle else 0.9
                if subtitle:
                    fig.text(0.02, 0.975 - (0.0 if nrows == 1 and ncols == 1 else 0.055), subtitle, fontsize=11, color=t["muted"], va="top", ha="left") \
                        if (nrows > 1 or ncols > 1) else axs[0, 0].text(0, 1.035, subtitle, transform=axs[0, 0].transAxes, fontsize=10.5, color=t["muted"], va="bottom")
                if xlabel and nrows * ncols == 1:
                    axs[0, 0].set_xlabel(xlabel)
                if ylabel and nrows * ncols == 1:
                    axs[0, 0].set_ylabel(ylabel)
                from ._chart_polish import polish
                polish(fig, axs, [t for t in fig.texts if t.get_text()])
                fig.tight_layout(rect=(0, 0, 1, top if (nrows > 1 or ncols > 1) else 1))
                fig.savefig(self.path(name))
                plt.close(fig)
            return self._note(name)
        except Exception as exc:                      # a chart failure must not kill the science, but it must not be silent either
            print(f"Warning: chart {name} failed: {exc}")
            self._warn(f"Chart {name} could not be drawn: {type(exc).__name__}: {exc}")
            return None
        finally:
            if fig is not None:
                try:
                    import matplotlib.pyplot as plt
                    plt.close(fig)
                except Exception:
                    pass

    def video(self, name: str, frames: list, fps: int = 25) -> str | None:
        """Encode frames as an H.264 mp4 (plays everywhere, starts fast) and check the result before handing it over."""
        if not frames:
            return None
        issues = video_issues(frames, fps)
        try:
            import imageio
            imageio.mimsave(self.path(name), frames, fps=fps, macro_block_size=1, quality=8, pixelformat="yuv420p",
                            ffmpeg_params=["-movflags", "+faststart"])
        except TypeError:
            import imageio
            imageio.mimsave(self.path(name), frames, fps=fps, macro_block_size=1, quality=8)
        except Exception as exc:
            print(f"Warning: video {name} failed: {exc}")
            self._warn(f"Video {name} could not be written: {type(exc).__name__}: {exc}")
            return None
        for msg in issues:
            self.progress(f"Video check: {msg}")
            if self.reporter and hasattr(self.reporter, "warning"):
                self.reporter.warning(f"{name}: {msg}")
        self.video_notes[name] = issues
        return self._note(name)

    # ---- ledger -------------------------------------------------------------------------
    def record(self, candidate_id: str, candidate: dict, scenario_id: str, scenario: dict, metrics: dict,
               seed: int = 0, stage: str = "evaluation", status=RunStatus.SUCCEEDED, error: str | None = None,
               duration_s: float | None = None) -> None:
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.ledger.append(RunRecord(
            run_id=f"run_{self.workflow_id}_{int(time.time() * 1000)}_{uuid.uuid4().hex[:8]}",     # not np.random: that would shift a workflow's seeded stream
            candidate_id=candidate_id, scenario_id=scenario_id,
            candidate=_plain(candidate), scenario=_plain(scenario), seed=int(seed), stage=stage, status=status,
            started_at=now, finished_at=now, duration_s=round(duration_s if duration_s is not None else time.time() - self.t0, 3),
            metrics={k: float(v) for k, v in metrics.items() if _is_num(v)}, error=error))

    def headline(self, numbers: list[tuple[str, str]] | None = None, finding: str = "", next_steps: str = "") -> None:
        """What the results report leads with: ``numbers`` as ``(value, label)`` (2 to 4 read best), optionally the finding
        sentence and ``;``-separated next steps. Without a finding the first sentence of the summary is used."""
        self._headline = {"finding": finding, "numbers": [{"value": str(v), "label": str(l)} for v, l in (numbers or [])][:4], "next_steps": next_steps}

    def _title(self) -> str:
        """The workflow's own name, which titles an experiment that has no contract."""
        try:
            from .registry import default_registry
            return default_registry().get(self.workflow_id).title
        except Exception:
            return ""

    def _save_headline(self, summary: str) -> None:
        h = getattr(self, "_headline", None) or {"finding": "", "numbers": [], "next_steps": ""}
        first = re.split(r"(?<=[a-z0-9\)])\.\s+(?=[A-Z])", summary.strip(), maxsplit=1)[0].rstrip(".")
        write_headline(
            self.exp.dir,
            title=self._title(),
            finding=h["finding"] or first,
            numbers=h.get("numbers"),
            next_steps=h.get("next_steps", ""),
            workflow=self.workflow_id,
        )

    def finish(self, summary: str, success: bool = True, keep_headline: bool = False, **extra) -> dict:
        """`keep_headline=True` for workflows that present a study (report, deck): they must not replace its headline with their own status line."""
        if success and not keep_headline:
            self._save_headline(summary)
        if self.quality_problems and success:
            summary += " Quality check on the rendered frames: " + "; ".join(self.quality_problems[:3]) + "."
            extra.setdefault("quality_issues", list(self.quality_problems))
        if getattr(self, "problems", None):
            extra.setdefault("warnings", list(self.problems))
        return {"success": success, "workflow_id": self.workflow_id, "experiment_id": self.exp.id,
                "artifacts": list(self.artifacts), "summary": summary,
                "elapsed_s": round(time.time() - self.t0, 1), **_plain(extra)}

    def refuse(self, message: str, *, kit: str = "") -> dict:
        """The request is outside what this workflow's parameters cover. Say so and hand over to the open experiment,
        which can build anything: the workflow's kit (playbook, references, helpers) is what it should start from."""
        note = ("Use run_experiment for this: describe exactly what the user asked for"
                + (f" and start from the '{kit}' kit (its playbook and helpers) rather than from scratch." if kit else "."))
        return self.finish(message, success=False, hand_over={"tool": "run_experiment", "why": message, "note": note})


def write_headline(exp_dir: Path, *, title: str = "", finding: str = "", numbers: list | None = None,
                   next_steps: str = "", workflow: str = "") -> None:
    """Persist ``headline.json`` cleanly for workflows that manage Session or standalone runs."""
    norm = [n if isinstance(n, dict) else {"value": str(n[0]), "label": str(n[1])} for n in (numbers or [])][:4]
    payload = {"finding": str(finding or "").strip(), "numbers": norm, "next_steps": str(next_steps or ""),
               "title": str(title or ""), "workflow": str(workflow or "")}
    try:
        (Path(exp_dir) / "headline.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except OSError:
        pass


def video_issues(frames: list, fps: int) -> list[str]:
    """Cheap quality gate: too short, too dark, frozen tail, or slideshow-like static holds."""
    out: list[str] = []
    n = len(frames)
    if n / max(fps, 1) < 3.0:
        out.append(f"only {n / max(fps, 1):.1f} s long")
    idx = np.linspace(0, n - 1, min(n, 16)).astype(int)
    samples = [np.asarray(frames[i])[::8, ::8] for i in idx]
    lum = [float(s.mean()) / 255.0 for s in samples]
    dark = sum(1 for v in lum if v < 0.08) / len(lum)
    if dark > 0.3:
        out.append(f"{dark * 100:.0f}% of sampled frames are almost black (the scene may be missing lights)")
    if len(samples) >= 3:
        pair_diffs = [float(np.abs(samples[i + 1].astype(np.int16) - samples[i].astype(np.int16)).mean()) for i in range(len(samples) - 1)]
        static_frac = sum(1 for d in pair_diffs if d < 0.15) / len(pair_diffs)
        if static_frac > 0.6:
            out.append(f"{static_frac * 100:.0f}% of sampled frame transitions show no motion (possible slideshow hold)")
    last = np.asarray(frames[-1])[::8, ::8].astype(np.int16)
    still = 0
    for f in reversed(frames[:-1]):
        if np.abs(np.asarray(f)[::8, ::8].astype(np.int16) - last).mean() < 0.5:
            still += 1
        else:
            break
    if n and still / n > 0.45:
        out.append(f"{still / n * 100:.0f}% of the clip is a frozen final frame")
    return out


def _is_num(v) -> bool:
    try:
        return bool(np.isfinite(float(v)))
    except (TypeError, ValueError):
        return False


def _fmt(c) -> str:
    if isinstance(c, (float, np.floating)):
        return f"{c:,.3g}" if abs(c) < 1000 else f"{c:,.0f}"
    return str(c)


def _plain(obj):
    if isinstance(obj, dict):
        return {str(k): _plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_plain(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, (np.floating, np.integer)):
        return obj.item()
    if isinstance(obj, float) and not np.isfinite(obj):
        return None
    return obj


def _json_default(o):
    return _plain(o) if isinstance(o, (np.ndarray, np.floating, np.integer)) else str(o)
