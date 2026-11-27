"""Results report workflow, built on o5_studio: turns an experiment's artifacts into a designed, self-contained HTML report."""

from __future__ import annotations

import json
from typing import Any, Callable

import libs_path  # noqa: F401

from ._lab import Session
from .base import BaseWorkflow, WorkflowContext

from ._present import present, words as _words, headline_title as _headline_title, md_tables as _md_tables  # noqa: F401  (kept importable here)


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
            theme: str = "fog", max_images: int = 8, deck: bool = False, images_json: str = "", videos_json: str = "", **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        art = s.exp.artifacts_dir
        if not (list(art.glob("*.png")) or list(art.glob("charts/*.png")) or list(art.glob("*.mp4")) or list(art.glob("*.md")) or list(art.glob("*.json"))):
            return s.finish("There is nothing to report on yet: run a workflow or script first so the experiment has charts, tables, metrics or videos.", success=False, keep_headline=True)
        hl_path = s.exp.dir / "headline.json"
        try:
            hl = json.loads(hl_path.read_text(encoding="utf-8")) if hl_path.is_file() else {}
        except ValueError:
            hl = {}
        hl_finding = str(hl.get("finding") or "").strip()
        explicit_new_finding = bool(finding.strip()) and bool(hl_finding) and (" ".join(finding.lower().split()) != " ".join(hl_finding.lower().split()))
        # If the agent reworded headline.json's finding while ALSO supplying key_numbers_json (or sharing >=3 content words
        # with headline.json), treat it as refining the same study's title rather than discarding publish_results' summary.
        def _words_set(txt: str) -> set[str]:
            return {w for w in "".join(c if c.isalnum() else " " for c in txt.lower()).split() if len(w) > 2}
        same_study_reword = explicit_new_finding and (
            bool(key_numbers_json) or len(_words_set(finding) & _words_set(hl_finding)) >= 3
        )
        try:
            if key_numbers_json:
                nums = json.loads(key_numbers_json)
            elif explicit_new_finding:
                nums = []
            else:
                nums = list(hl.get("numbers") or [])
        except ValueError:
            return s.finish("key_numbers_json must be a JSON list of {value, label}.", success=False, keep_headline=True)
        if not next_steps and (not explicit_new_finding or same_study_reword):
            next_steps = str(hl.get("next_steps") or "")
        keep_narrative = (not explicit_new_finding) or same_study_reword
        summary_txt = str(hl.get("summary") or "") if keep_narrative else ""
        hl_bullets = list(hl.get("highlights") or []) if keep_narrative else []
        if not finding and hl_finding:
            finding = hl_finding
        if not finding:
            finding = (s.exp.dir / "answer.md").read_text(encoding="utf-8").splitlines()[0].lstrip("# ").strip() if (s.exp.dir / "answer.md").is_file() else "Experiment results"
        out = present(s, finding=finding, nums=nums, next_steps=next_steps, subtitle=subtitle, theme=theme, max_images=max_images, deck=deck, images_json=images_json, videos_json=videos_json, summary=summary_txt, highlights=hl_bullets)
        if not out["ok"]:
            return s.finish(out["error"], success=False, keep_headline=True)
        c = out["counts"]
        return s.finish(f"Built results_report.html{out['extra']}: {c['tables']} table(s), {c['images']} chart(s), {c['videos']} video(s).", keep_headline=True, builder=out["builder"])

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def build_results_report(finding: str = "", key_numbers_json: str = "", next_steps: str = "", subtitle: str = "", theme: str = "fog", max_images: int = 8, deck: bool = False, images_json: str = "", videos_json: str = "") -> str:
            """Build a designed HTML report from the active experiment's outputs.

            Args:
                finding: The report title: one sentence that states the main finding (default: headline.json or first line of answer.md).
                key_numbers_json: Optional JSON list of 2-4 {"value": "42%", "label": "..."} headline numbers, taken from tool results.
                next_steps: Optional next steps separated by semicolons.
                subtitle: Optional line under the title.
                theme: fog, ink, moss or petal.
                max_images: Most charts to include (1-20).
                deck: Also build a slide deck (results_deck.pptx) from the same material.
                images_json: Optional JSON list of specific chart/image filenames under artifacts/ to feature.
                videos_json: Optional JSON list of specific .mp4 filenames under artifacts/ to feature.
            """
            return json.dumps(wf.run(ctx, finding=finding, key_numbers_json=key_numbers_json, next_steps=next_steps, subtitle=subtitle, theme=theme, max_images=max_images, deck=deck, images_json=images_json, videos_json=videos_json), indent=2, default=str)
        return build_results_report
