"""Executive PowerPoint Presentation Deck Workflow built strictly from verified experiment outputs."""

from __future__ import annotations

import json
import uuid
from typing import Any, Callable

import libs_path  # noqa: F401

from kernel.run import RunLedger
from ._lab import Session
from ._present import md_tables, _json_summary_tables, words, headline_title
from .base import BaseWorkflow, WorkflowContext


class ExecutiveDeckWorkflow(BaseWorkflow):
    """Generates an executive-ready multi-slide PowerPoint (.pptx) presentation from real experiment artifacts."""

    routing = 'Slide deck summarising results'   # one line telling the main agent when to pick this workflow

    @property
    def id(self) -> str:
        return "executive_deck"

    @property
    def tool_name(self) -> str:
        return "generate_executive_deck"

    @property
    def title(self) -> str:
        return "Executive PowerPoint Presentation Generator"

    @property
    def description(self) -> str:
        return (
            "Generate a designed multi-slide PowerPoint deck (.pptx) grounded in this experiment's real metrics, "
            "headline numbers, charts, and tables. Never fabricates placeholder numbers when no experiment outputs exist."
        )

    @property
    def kind(self) -> str:
        return "artifact"

    def run(
        self,
        ctx: WorkflowContext,
        title: str | None = None,
        theme: str = "fog",
        images_json: str = "",
        **kwargs,
    ) -> dict[str, Any]:
        """Compile real experiment outputs into a publication-grade PowerPoint deck."""
        s = Session(ctx, self.id)
        art = s.exp.artifacts_dir
        hl_path = s.exp.dir / "headline.json"
        try:
            hl = json.loads(hl_path.read_text(encoding="utf-8")) if hl_path.is_file() else {}
        except ValueError:
            hl = {}

        images = sorted([*art.glob("*.png"), *art.glob("charts/*.png")])[:6]
        if images_json:
            try:
                picked = [art / str(x).replace("artifacts/", "").lstrip("./") for x in json.loads(images_json)]
                valid = [p for p in picked if p.is_file()]
                if valid:
                    images = valid[:6]
            except ValueError:
                pass
        tables = [t for p in sorted(art.glob("*.md")) for t in md_tables(p.read_text(encoding="utf-8", errors="replace"))]
        json_tables, auto_nums = _json_summary_tables(art)
        if not tables:
            tables = json_tables

        ledger_recs = [r.to_dict() for r in RunLedger(s.exp.runs_path).records()]
        nums = list(hl.get("numbers") or [])
        if not nums and auto_nums:
            nums = auto_nums
        if not nums and ledger_recs:
            succ = [r for r in ledger_recs if r.get("status") == "succeeded"]
            nums = [{"value": str(len(ledger_recs)), "label": "Evaluations Recorded"}]
            if succ and isinstance(succ[-1].get("metrics"), dict):
                for k, v in list(succ[-1]["metrics"].items())[:3]:
                    if isinstance(v, (int, float)):
                        fmt = f"{v:,.3g}" if isinstance(v, float) and abs(v) < 1000 else f"{v:,}"
                        nums.append({"value": fmt, "label": words(k)})

        if not (images or tables or nums):
            return s.finish(
                "There is nothing to build an executive deck from yet: run a simulation or script first so the experiment has charts, tables, or metrics.",
                success=False,
                keep_headline=True,
            )

        raw_finding = str(title or hl.get("finding") or s.exp.title or f"{s.ctx.project.name} Experiment Findings").strip()
        deck_title = headline_title(words(raw_finding))
        nice = lambda p: p.stem.replace("_", " ").replace("-", " ").capitalize()

        story_data: dict[str, Any] = {
            "title": deck_title,
            "subtitle": str(hl.get("summary") or f"Results compiled from experiment {s.exp.id}").strip(),
            "finding": raw_finding,
        }
        if 2 <= len(nums) <= 4:
            story_data["metrics"] = nums
        elif nums:
            story_data["method"] = [f"{m.get('label')}: {m.get('value')}" for m in nums[:4]]
        if hl.get("highlights"):
            story_data["method"] = list(story_data.get("method") or []) + [str(h) for h in hl["highlights"]][:4]
        if tables and not story_data.get("method"):
            t0 = tables[0]
            hdr = t0.get("header") or []
            rows_txt = [", ".join(f"{hdr[i] if i < len(hdr) else f'col {i}'}: {c}" for i, c in enumerate(r)) for r in (t0.get("rows") or [])[:5]]
            if rows_txt:
                story_data["method"] = rows_txt
                story_data["method_title"] = str(t0.get("title") or "Experiment Summary Table")
        if images:
            story_data["images"] = [
                {"path": p.relative_to(art).as_posix(), "alt": nice(p), "title": nice(p), "caption": ""}
                for p in images[:5]
            ]
        steps = [x.strip() for x in str(hl.get("next_steps") or "").split(";") if x.strip()]
        if steps:
            story_data["next_steps"] = steps

        s.phase("Building Presentation", f"Compiling verified artifacts into PowerPoint ({theme})")
        from o5_studio import build_toolkit
        safe_theme = theme if theme in ("fog", "ink", "moss", "petal") else "fog"
        dtools = {n: f for c in build_toolkit(str(art), include=["deck", "story", "charts"]) for n, f in c.funcs.items()}
        deck_id = f"exec_{uuid.uuid4().hex[:6]}"
        dres = dtools["build_results_deck"](deck_id=deck_id, path="executive_presentation.pptx", story_json=json.dumps(story_data), theme=safe_theme)
        ok = dres.output if hasattr(dres, "output") else dres
        if not (isinstance(ok, dict) and ok.get("ok") and (art / "executive_presentation.pptx").is_file()):
            return s.finish(f"Deck builder could not compile executive_presentation.pptx: {ok}", success=False, keep_headline=True)

        s._note("executive_presentation.pptx")
        return s.finish(
            f"Generated executive_presentation.pptx with {len(nums)} key metrics and {len(images)} visuals.",
            keep_headline=True,
            presentation_path="artifacts/executive_presentation.pptx",
            deck_id=deck_id,
        )

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf_self = self

        def generate_executive_deck(
            title: str | None = None,
            theme: str = "fog",
            images_json: str = "",
        ) -> str:
            """Generate a designed multi-slide PowerPoint deck (.pptx) from real experiment data.

            Args:
                title: Optional custom presentation title.
                theme: Color and layout theme: 'fog' (default), 'ink', 'moss', or 'petal'.
                images_json: Optional JSON list of chart/image filenames under artifacts/ to feature.
            """
            result = wf_self.run(ctx, title=title, theme=theme, images_json=images_json)
            return json.dumps(result, indent=2, default=str)

        return generate_executive_deck
