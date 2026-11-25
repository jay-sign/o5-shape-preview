"""Results report workflow, built on o5_studio: turns an experiment's artifacts into a designed, self-contained HTML report."""

from __future__ import annotations

import json
import re
from typing import Any, Callable

import libs_path  # noqa: F401

from ._lab import Session
from .base import BaseWorkflow, WorkflowContext

MAX_VIDEO_BYTES = 6_000_000


def _words(text: str) -> str:
    """Identifiers read as words in prose: super_earth -> super earth."""
    return re.sub(r"(?<=[A-Za-z0-9])_(?=[A-Za-z0-9])", " ", str(text))


def _headline_title(text: str, limit: int = 90) -> str:
    """The finding as a title: whole if short, else cut at the last natural break (a bracket, comma, 'and') before the limit."""
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    first = text.split(". ")[0].rstrip(".")
    if 20 <= len(first) <= limit:
        return first
    window = text[:limit]
    breaks = [m.start() for m in re.finditer(r" \(|, | and | but | while |; ", window) if m.start() >= 30]
    for pos in reversed(breaks):
        head = text[:pos].rstrip(" ,;")
        if head.count("(") == head.count(")"):
            return head
    return window.rsplit(" ", 1)[0].rstrip(",;:-") + "…"


def _md_tables(text: str) -> list[dict]:
    """Parse the pipe tables that workflows save (optionally preceded by a '### title')."""
    out, title, rows = [], "", []
    for line in text.splitlines() + [""]:
        if line.startswith("###"):
            title = line.lstrip("# ").strip()
        elif line.startswith("|"):
            rows.append([c.strip() for c in line.strip().strip("|").split("|")])
        elif rows:
            header, body = rows[0], [r for r in rows[1:] if not all(re.fullmatch(r"-+", c.replace(" ", "")) for c in r)]
            if body and all(len(r) == len(header) for r in body):
                conv = lambda v: float(v) if re.fullmatch(r"-?\d+(\.\d+)?", v) else v
                out.append({"title": title, "header": header, "rows": [[conv(c) for c in r] for r in body]})
            rows, title = [], ""
    return out


class ResultsReportWorkflow(BaseWorkflow):
    routing = "Turn what an experiment produced (charts, tables, videos, numbers) into one designed, shareable HTML report (and optionally a slide deck) with a headline finding, key numbers and evidence"

    @property
    def id(self) -> str:
        return "results_report"

    @property
    def tool_name(self) -> str:
        return "build_results_report"

    @property
    def title(self) -> str:
        return "Results Report"

    @property
    def description(self) -> str:
        return (
            "Uses o5_studio's design system and report builder: collects the experiment's charts, tables and videos and assembles a "
            "single self-contained HTML page (embedded fonts and media, contents list, light and dark looks, print styles) with a "
            "headline finding, up to four key numbers, the evidence and next steps. Returns the report and the builder's lint "
            "notes. Themes: fog, ink, moss, petal."
        )

    @property
    def kind(self) -> str:
        return "report"

    def run(self, ctx: WorkflowContext, finding: str = "", key_numbers_json: str = "", next_steps: str = "", subtitle: str = "",
            theme: str = "fog", max_images: int = 8, deck: bool = False, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        art = s.exp.artifacts_dir
        images = sorted([*art.glob("*.png"), *art.glob("charts/*.png")])[:max(1, max_images)]     # charts made by the artifact tools live in charts/
        videos = [p for p in sorted(art.glob("*.mp4")) if p.stat().st_size <= MAX_VIDEO_BYTES][:2]
        tables = [t for p in sorted(art.glob("*.md")) for t in _md_tables(p.read_text(encoding="utf-8", errors="replace"))]
        if not (images or videos or tables):
            return s.finish("There is nothing to report on yet: run a workflow first so the experiment has charts, tables or videos.", success=False, keep_headline=True)
        hl_path = s.exp.dir / "headline.json"
        try:
            hl = json.loads(hl_path.read_text(encoding="utf-8")) if hl_path.is_file() else {}
        except ValueError:
            hl = {}
        try:
            nums = json.loads(key_numbers_json) if key_numbers_json else list(hl.get("numbers") or [])
        except ValueError:
            return s.finish("key_numbers_json must be a JSON list of {value, label}.", success=False, keep_headline=True)
        next_steps = next_steps or str(hl.get("next_steps") or "")
        if not finding and hl.get("finding"):
            finding = str(hl["finding"])
        if not finding:
            finding = (s.exp.dir / "answer.md").read_text(encoding="utf-8").splitlines()[0].lstrip("# ").strip() if (s.exp.dir / "answer.md").is_file() else "Experiment results"

        finding = _words(finding)
        nums = [{**n, "label": _words(n.get("label", ""))} if isinstance(n, dict) else n for n in nums]
        full_finding = finding
        finding = _headline_title(finding)           # a slide or page title, not a paragraph
        s.phase("Designing the report", f"theme {theme}")
        blocks: list[dict] = []
        if finding != full_finding:
            blocks.append({"type": "text", "text": full_finding})
        if 2 <= len(nums) <= 4:
            blocks.append({"type": "metrics", "items": nums})
        blocks.append({"type": "heading", "text": "What the experiment found", "level": 2})
        records = s.ledger.records()
        blocks.append({"type": "text", "text": f"{len(records)} run(s) were recorded in this experiment." if records else "Results below come from this experiment's outputs."})
        for t in tables[:4]:
            if t["title"]:
                blocks.append({"type": "heading", "text": t["title"], "level": 3})
            blocks.append({"type": "table", "header": [_words(h) for h in t["header"]], "rows": t["rows"]})
        if images or videos:
            blocks.append({"type": "heading", "text": "Evidence", "level": 2})
        nice = lambda p: p.stem.replace("_", " ").replace("-", " ").capitalize()
        for p in images:
            blocks.append({"type": "image", "path": p.name, "alt": nice(p), "caption": nice(p)})
        for p in videos:
            blocks.append({"type": "video", "path": p.name, "caption": nice(p)})
        if next_steps.strip():
            blocks.append({"type": "heading", "text": "Next steps", "level": 2})
            blocks.append({"type": "list", "items": [x.strip() for x in next_steps.split(";") if x.strip()]})

        from o5_studio import build_toolkit
        tools = {n: f for c in build_toolkit(str(art), include=["report"]) for n, f in c.funcs.items()}
        res = tools["build_report_html"](path="results_report.html", title=finding, sections_json=json.dumps(blocks), subtitle=subtitle, theme=theme)
        if not isinstance(res, dict) or res.get("error") or res.get("ok") is False:
            return s.finish(f"The report builder reported: {res}", success=False, keep_headline=True)
        s._note("results_report.html")
        extra = ""
        if deck:
            s.phase("Designing the deck", f"theme {theme}")
            story = {"title": finding, "subtitle": subtitle, "images": [{"path": p.name, "alt": nice(p), "title": nice(p), "caption": ""} for p in images[:5]]}
            if 2 <= len(nums) <= 4:
                story["metrics"] = nums
            if next_steps.strip():
                story["next_steps"] = [x.strip() for x in next_steps.split(";") if x.strip()]
            dtools = {n: f for c in build_toolkit(str(art), include=["deck", "story", "charts"]) for n, f in c.funcs.items()}
            dres = dtools["build_results_deck"](deck_id="results", path="results_deck.pptx", story_json=json.dumps(story), theme=theme)
            ok = (dres.output if hasattr(dres, "output") else dres)
            if isinstance(ok, dict) and ok.get("ok") and (art / "results_deck.pptx").is_file():
                s._note("results_deck.pptx"); extra = " and results_deck.pptx"
            else:
                extra = f" (the deck builder reported: {str(ok)[:200]})"
        return s.finish(f"Built results_report.html{extra}: {len(tables)} table(s), {len(images)} chart(s), {len(videos)} video(s).", keep_headline=True, builder=res)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def build_results_report(finding: str = "", key_numbers_json: str = "", next_steps: str = "", subtitle: str = "", theme: str = "fog", max_images: int = 8, deck: bool = False) -> str:
            """Build a designed HTML report from the active experiment's outputs.

            Args:
                finding: The report title: one sentence that states the main finding (default: first line of answer.md).
                key_numbers_json: Optional JSON list of 2-4 {"value": "42%", "label": "..."} headline numbers, taken from tool results.
                next_steps: Optional next steps separated by semicolons.
                subtitle: Optional line under the title.
                theme: fog, ink, moss or petal.
                max_images: Most charts to include (1-20).
                deck: Also build a slide deck (results_deck.pptx) from the same material.
            """
            return json.dumps(wf.run(ctx, finding=finding, key_numbers_json=key_numbers_json, next_steps=next_steps, subtitle=subtitle, theme=theme, max_images=max_images, deck=deck), indent=2, default=str)
        return build_results_report
