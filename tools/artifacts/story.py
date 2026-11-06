"""One-call storyline deck. The structure is the product: finding first, then the numbers, the evidence, how it was verified, what failed, what is not
claimed, and what comes next. An agent supplies content; it cannot produce a deck with the wrong shape."""
from __future__ import annotations
import json
from ._core import ToolCollection, ToolResponse, Workspace, err, parse_json
from . import charts as _charts, deck as _deck, qa as _qa


def build(root) -> ToolCollection:
    ws = root if isinstance(root, Workspace) else Workspace(root); tc = ToolCollection(); C = _charts.build(ws).funcs; D = _deck.build(ws).funcs

    @tc
    def build_results_deck(deck_id: str, path: str, story_json: str, sources_json: str = "", theme: str = "fog", style_json: str = "") -> ToolResponse:
        """Build a complete results deck in one call from a structured story, then lint it, render it, and trace every number against the sources.
        Slide order: title, headline numbers, evidence chart(s), how it was verified, what failed, limits, next steps. Optional parts are skipped when absent.

        Args:
            deck_id: Short id such as o5-results (lowercase letters, digits, - and _).
            path: Output .pptx path inside the workspace.
            story_json: JSON object with: title (the main finding as a sentence), subtitle, author, metrics [{value, label, note}] (2 to 4),
                comparison {names, means, lows, highs, y_label, baseline, title (the slide takeaway), chart_title} for an interval chart, convergence
                {series, x_label, y_label, title (the slide takeaway), chart_title} for a line chart, method [strings], failures [strings], fixes [strings] (optional; with failures it makes a side-by-side slide), limitations [strings], next_steps [strings], images [{path, alt, title, caption}]
                for extra pictures such as a film contact sheet. Every list is optional except title.
            sources_json: Optional JSON with the real data behind the story. When given, every number on the slides is traced to it and unsupported ones are reported.
            theme: Built-in theme (fog, ink, moss, petal) or a saved custom theme. Every chart and slide in the deck uses it.
            style_json: Optional one-off token overrides for the whole deck, e.g. {"accent": "#E5484D", "font": "editorial"}. See list_design_options.
        """
        st, e = parse_json(story_json, "story_json")
        if e: return e
        if not isinstance(st, dict) or not str(st.get("title", "")).strip(): return err("bad_story", "story_json needs a title")
        r = D["create_deck"](deck_id, st["title"], st.get("subtitle", ""), st.get("author", ""), theme, style_json)
        if not r.get("ok"): return r
        made, texts = [], [st["title"], st.get("subtitle", "")]; step = dict(i=0)

        def chk(res, what):
            d = res.output if isinstance(res, ToolResponse) else res
            if not d.get("ok"): raise ValueError(f"{what}: {d.get('error')} {d.get('message', '')}".strip())
            return res

        try:
            if st.get("metrics"):
                chk(D["add_metrics_slide"](deck_id, st.get("finding") or "The headline results", json.dumps(st["metrics"])), "metrics"); texts += [st.get("finding", "")] + [f"{m['value']} {m['label']} {m.get('note', '')}" for m in st["metrics"]]
            cm = st.get("comparison")
            if cm:
                res = chk(C["make_comparison_chart"](f"decks/{deck_id}_assets/comparison.png", cm.get("chart_title") or f"{cm['y_label']}, by candidate", json.dumps(cm["names"]), json.dumps(cm["means"]),
                                                     json.dumps(cm["lows"]), json.dumps(cm["highs"]), cm["y_label"], baseline=cm.get("baseline", ""), theme=theme, style_json=style_json, background="surface", card=True), "comparison chart"); made += res.output["problems"]
                chk(D["add_image_slide"](deck_id, cm.get("title") or "The chosen design beats the baseline", f"decks/{deck_id}_assets/comparison.png", "Interval chart comparing candidates with the baseline", cm.get("caption", "")), "comparison slide"); texts.append(cm.get("title", ""))
            cv = st.get("convergence")
            if cv:
                res = chk(C["make_line_chart"](f"decks/{deck_id}_assets/convergence.png", cv.get("chart_title") or f"{cv['y_label']} versus {cv['x_label'][:1].lower() + cv['x_label'][1:]}", json.dumps(cv["series"]), cv["x_label"], cv["y_label"], theme=theme, style_json=style_json, background="surface", card=True), "convergence chart"); made += res.output["problems"]
                chk(D["add_image_slide"](deck_id, cv.get("title") or "Search progress", f"decks/{deck_id}_assets/convergence.png", "Line chart of search progress", cv.get("caption", "")), "convergence slide"); texts.append(cv.get("title", ""))
            for im in st.get("images", []):
                chk(D["add_image_slide"](deck_id, im["title"], im["path"], im["alt"], im.get("caption", "")), "image slide"); texts.append(im["title"] + " " + im.get("caption", ""))
            for key, title in (("method", "How the result was verified"), ("failures", "What did not work, and what it taught"), ("limitations", "What this does not show"), ("next_steps", "What comes next")):
                if key == "failures" and st.get("failures") and st.get("fixes"):
                    chk(D["add_compare_slide"](deck_id, st.get("failures_title") or "What went wrong, and what fixed it", "What failed", json.dumps(st["failures"]), "What fixed it", json.dumps(st["fixes"])), "failures"); texts += st["failures"] + st["fixes"]; continue
                if st.get(key):
                    chk(D["add_bullets_slide"](deck_id, st.get(key + "_title") or title, json.dumps(st[key])), key); texts += [st.get(key + "_title") or title] + st[key]
        except (ValueError, KeyError) as ex: return err("bad_story", str(ex)[:400])
        b = D["build_deck"](deck_id, path); out = dict(b.output); out["chart_problems"] = made
        if st.get("metrics") and not st.get("finding"): out["problems"] = list(out["problems"]) + [dict(severity="warn", slide=2, message="no 'finding' in the story, so the headline-numbers slide has the generic title 'The headline results'; add a finding sentence")]
        if sources_json:
            s, e = parse_json(sources_json, "sources_json")
            if e: return e
            out["number_check"] = _qa.trace(" ".join(texts), s, 0.5, True)
        return ToolResponse(output=out, files=b.files)

    return tc
