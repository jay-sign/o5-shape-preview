"""Shared plumbing for the engine-backed workflows (kernel.lab): experiment setup, artifacts, ledger.

Keeps each workflow file down to its science. Everything here is import-light (matplotlib, imageio).
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import numpy as np

from kernel.run import RunLedger, RunRecord, RunStatus
from tools.tool_scope import tool_scope

# one consistent, readable chart style
PALETTE = ["#2f6fdb", "#e8743b", "#2aa876", "#9b59b6", "#d6a516", "#d94f70", "#5c6b7a"]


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
        tool_scope.set_context(project=ctx.project, experiment=self.exp)
        self.exp.artifacts_dir.mkdir(parents=True, exist_ok=True)
        self.artifacts: list[str] = []
        self.ledger = RunLedger(self.exp.runs_path)
        self.t0 = time.time()

    # ---- progress -----------------------------------------------------------------------
    def phase(self, title: str, message: str = "") -> None:
        if self.reporter and hasattr(self.reporter, "phase_started"):
            self.reporter.phase_started(title, message)

    def progress(self, message: str) -> None:
        if self.reporter and hasattr(self.reporter, "phase_progress"):
            try:
                self.reporter.phase_progress(message)
            except TypeError:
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

    def figure(self, name: str, draw, size=(9, 5), title: str = "", xlabel: str = "", ylabel: str = "") -> str | None:
        """`draw(ax)` paints on a styled axes; returns artifact name (None if matplotlib failed)."""
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=size, dpi=140)
            ax.set_facecolor("#fbfbfd"); fig.patch.set_facecolor("white")
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            ax.grid(alpha=0.25)
            draw(ax)
            if title:
                ax.set_title(title, fontsize=13, fontweight="bold", loc="left")
            if xlabel:
                ax.set_xlabel(xlabel)
            if ylabel:
                ax.set_ylabel(ylabel)
            if ax.get_legend_handles_labels()[0]:
                ax.legend(frameon=False)
            fig.tight_layout()
            fig.savefig(self.path(name))
            plt.close(fig)
            return self._note(name)
        except Exception as exc:                      # a chart failure must not kill the science
            print(f"Warning: chart {name} failed: {exc}")
            return None

    def video(self, name: str, frames: list, fps: int = 25) -> str | None:
        if not frames:
            return None
        try:
            import imageio
            imageio.mimsave(self.path(name), frames, fps=fps, macro_block_size=1, quality=7)
            return self._note(name)
        except Exception as exc:
            print(f"Warning: video {name} failed: {exc}")
            return None

    # ---- ledger -------------------------------------------------------------------------
    def record(self, candidate_id: str, candidate: dict, scenario_id: str, scenario: dict, metrics: dict,
               seed: int = 0, stage: str = "evaluation", status=RunStatus.SUCCEEDED, error: str | None = None,
               duration_s: float | None = None) -> None:
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.ledger.append(RunRecord(
            run_id=f"run_{self.workflow_id}_{int(time.time() * 1000)}_{np.random.randint(1e6)}",
            candidate_id=candidate_id, scenario_id=scenario_id,
            candidate=_plain(candidate), scenario=_plain(scenario), seed=int(seed), stage=stage, status=status,
            started_at=now, finished_at=now, duration_s=round(duration_s if duration_s is not None else time.time() - self.t0, 3),
            metrics={k: float(v) for k, v in metrics.items() if _is_num(v)}, error=error))

    def finish(self, summary: str, success: bool = True, **extra) -> dict:
        return {"success": success, "workflow_id": self.workflow_id, "experiment_id": self.exp.id,
                "artifacts": list(self.artifacts), "summary": summary,
                "elapsed_s": round(time.time() - self.t0, 1), **_plain(extra)}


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
