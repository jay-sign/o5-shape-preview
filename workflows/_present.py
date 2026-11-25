"""Presenting a finished study: one designed HTML report (and optionally a slide deck) from an experiment's charts, tables and films.

`present` is shared by the results_report workflow and by `Session.finish`, so every demo workflow ends with a report the user can open
without the agent having to ask for one (design.md: "all ten finish with a report, charts and a deck").
"""

from __future__ import annotations

import json
import re
import uuid

import libs_path  # noqa: F401

MAX_VIDEO_BYTES = 6_000_000


def words(text) -> str:
    """Identifiers read as words in prose: super_earth -> super earth."""
    return re.sub(r"(?<=[A-Za-z0-9])_(?=[A-Za-z0-9])", " ", str(text))


def headline_title(text: str, limit: int = 90) -> str:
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


def md_tables(text: str) -> list[dict]:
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


def present(s, *, finding: str, nums: list, next_steps: str = "", subtitle: str = "", theme: str = "fog", max_images: int = 8, deck: bool = False) -> dict:
    """Build results_report.html (and results_deck.pptx when asked) in the session's artifacts folder.

    Returns ``{"ok", "error", "extra", "counts", "builder"}``; ``extra`` is the text to add to a summary ("and results_deck.pptx")."""
    art = s.exp.artifacts_dir
    images = sorted([*art.glob("*.png"), *art.glob("charts/*.png")])[:max(1, max_images)]     # charts made by the artifact tools live in charts/
    videos = [p for p in sorted(art.glob("*.mp4")) if p.stat().st_size <= MAX_VIDEO_BYTES and not p.stem.endswith(("_draft", "_raw"))][:2]
    tables = [t for p in sorted(art.glob("*.md")) for t in md_tables(p.read_text(encoding="utf-8", errors="replace"))]
    counts = {"images": len(images), "videos": len(videos), "tables": len(tables)}
    if not (images or videos or tables):
        return {"ok": False, "error": "There is nothing to report on yet: run a workflow first so the experiment has charts, tables or videos.", "counts": counts}

    finding = words(finding)
    nums = [{**n, "label": words(n.get("label", ""))} if isinstance(n, dict) else n for n in nums]
    full_finding = finding
    finding = headline_title(finding)           # a slide or page title, not a paragraph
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
        blocks.append({"type": "table", "header": [words(h) for h in t["header"]], "rows": t["rows"]})
    if images or videos:
        blocks.append({"type": "heading", "text": "Evidence", "level": 2})
    nice = lambda p: p.stem.replace("_", " ").replace("-", " ").capitalize()
    for p in images:
        blocks.append({"type": "image", "path": p.name, "alt": nice(p), "caption": nice(p)})
    for p in videos:
        blocks.append({"type": "video", "path": p.name, "caption": nice(p)})
    steps = [x.strip() for x in (next_steps or "").split(";") if x.strip()]
    if steps:
        blocks.append({"type": "heading", "text": "Next steps", "level": 2})
        blocks.append({"type": "list", "items": steps})

    from o5_studio import build_toolkit
    tools = {n: f for c in build_toolkit(str(art), include=["report"]) for n, f in c.funcs.items()}
    res = tools["build_report_html"](path="results_report.html", title=finding, sections_json=json.dumps(blocks), subtitle=subtitle, theme=theme)
    if not isinstance(res, dict) or res.get("error") or res.get("ok") is False:
        return {"ok": False, "error": f"The report builder reported: {res}", "counts": counts}
    s._note("results_report.html")
    extra = ""
    if deck:
        s.phase("Designing the deck", f"theme {theme}")
        story = {"title": finding, "subtitle": subtitle, "images": [{"path": p.name, "alt": nice(p), "title": nice(p), "caption": ""} for p in images[:5]]}
        if 2 <= len(nums) <= 4:
            story["metrics"] = nums
        if steps:
            story["next_steps"] = steps
        dtools = {n: f for c in build_toolkit(str(art), include=["deck", "story", "charts"]) for n, f in c.funcs.items()}
        dres = dtools["build_results_deck"](deck_id=f"results_{uuid.uuid4().hex[:6]}", path="results_deck.pptx", story_json=json.dumps(story), theme=theme)
        ok = (dres.output if hasattr(dres, "output") else dres)
        if isinstance(ok, dict) and ok.get("ok") and (art / "results_deck.pptx").is_file():
            s._note("results_deck.pptx"); extra = " and results_deck.pptx"
        else:
            extra = f" (the deck builder reported: {str(ok)[:200]})"
    return {"ok": True, "extra": extra, "counts": counts, "builder": res}
