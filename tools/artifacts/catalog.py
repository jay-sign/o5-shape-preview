"""Capability catalog: lets an agent plan with the whole toolkit in mind while paying for only a few hundred tokens of context.
get_toolkit_catalog gives one line per tool plus workflows; describe_tool gives the full signature and docs for one tool on demand."""
from __future__ import annotations
import inspect
from ._core import ToolCollection, Workspace, err

# group -> (what the group is for, [(tool, one-line purpose)])
CATALOG = {
    "design": ("Choose or define the look. Everything else takes theme and style_json.", [
        ("list_design_options", "themes, font pairings, radii, rules, saved themes"),
        ("get_design_tokens", "tokens as JSON or CSS to match hand-built pages"),
        ("make_theme", "save a brand look (accent, fonts, roundness) for reuse by name"),
        ("check_palette", "test your own chart colours for colour-blind safety and contrast")]),
    "charts": ("PNG charts, themed and self-checked. Title = the takeaway sentence.", [
        ("make_line_chart", "trends, convergence, time series"),
        ("make_bar_chart", "compare categories; highlight one; vertical or horizontal"),
        ("make_comparison_chart", "candidates with intervals against a baseline"),
        ("make_scatter_chart", "relationship between two measures, optional groups"),
        ("make_heatmap_chart", "values over two categorical dimensions")]),
    "visuals": ("Diagrams and interactive pages. Layout is automatic; never place coordinates by hand.", [
        ("make_diagram", "flow, pipeline, architecture, hierarchy or dependency diagram from nodes and edges (SVG + PNG)"),
        ("make_sequence_diagram", "who talks to whom in order: agent and tool calls, requests across services"),
        ("make_timeline", "dated milestones or a roadmap on a rounded track"),
        ("make_interactive_diagram", "explorable diagram page: hover to trace links, click for details, pan and zoom"),
        ("make_interactive_chart", "line, bar or scatter page with tooltips, legend toggles, keyboard and a data table")]),
    "tables": ("Tables for reading or embedding.", [
        ("make_markdown_table", "markdown table, best value per column bolded"),
        ("make_table_image", "rounded table image with a highlighted row")]),
    "deck": ("Slide decks (.pptx), built one slide at a time, linted, previewed.", [
        ("create_deck", "start a deck with a cover and a look"),
        ("add_metrics_slide", "2-4 big numbers, first is the hero"),
        ("add_image_slide", "a chart or picture in a rounded card"),
        ("add_split_slide", "text beside a picture"),
        ("add_bullets_slide", "3-5 bullets, optional picture"),
        ("add_table_slide", "table with highlighted row"),
        ("add_compare_slide", "two panels: before/after, failed/fixed, A/B"),
        ("add_steps_slide", "numbered process, 2-5 steps"),
        ("add_statement_slide", "one big claim plus support"),
        ("add_section_slide", "divider between parts"),
        ("add_quote_slide", "a quote with attribution"),
        ("add_custom_slide", "free-form layout: text, shapes, images, lines in inches"),
        ("remove_slide", "delete a slide"),
        ("get_deck_outline", "slide list and lint problems, no rendering"),
        ("build_deck", "write the .pptx, lint it, render a preview sheet")]),
    "story": ("One-call composites for the common case.", [
        ("build_results_deck", "full results deck from a structured story, with numbers traced to sources")]),
    "report": ("Long-form output.", [
        ("build_report_html", "self-contained HTML report: fonts, images, video, light/dark, print")]),
    "media": ("Images and video handling.", [
        ("make_contact_sheet", "grid of many images to review at a glance"),
        ("make_before_after", "two images side by side with labels"),
        ("make_video_from_images", "mp4 slideshow from still images (0.2-30s/slide)"),
        ("make_video_from_frames", "smooth H.264 mp4 from rendered animation frames (1 image = 1 frame)"),
        ("sample_video_frames", "frames from a video or GIF so a model can see it")]),
    "qa": ("Verification. Run these before delivering.", [
        ("check_numbers", "every number in text exists in the source data"),
        ("check_file_numbers", "same, for a .pptx, .html, .docx or text file"),
        ("check_contrast", "WCAG contrast of two colours"),
        ("inspect_image", "size, blank or low-contrast check of an image")]),
}

WORKFLOWS = [
    ("Results deck", "list_design_options (optional) -> make charts -> build_results_deck(sources_json=...) -> read preview -> fix lint -> check_file_numbers"),
    ("Custom deck", "create_deck -> add_*_slide in story order -> get_deck_outline -> build_deck -> look at preview -> fix -> build_deck"),
    ("Report", "charts/tables -> build_report_html (blocks in order) -> fix problems -> check_file_numbers"),
    ("Explain a system", "make_diagram (static, for decks: format png) or make_interactive_diagram (for pages) -> look at it -> add_image_slide or an 'interactive' report block"),
    ("Show data people can explore", "make_interactive_chart -> open it -> embed with an 'interactive' block in build_report_html"),
    ("Brand match", "make_theme(accent, font) -> pass theme='<name>' everywhere; or get_design_tokens(format='css') for your own HTML"),
    ("Review many outputs", "make_contact_sheet over the images, then look at the sheet"),
    ("Review a video", "sample_video_frames -> look at the sheet"),
]

RULES = [
    "Write titles as sentences that state the finding, not topics.",
    "Pick one look (theme + style_json) at the start and pass the same one to every tool.",
    "Charts for decks: size='slide' or 'half', background='surface', card=True.",
    "Always look at the rendered output (chart PNG, deck preview sheet) and fix before delivering.",
    "Pick the medium: PNG for slides and print, SVG or HTML for pages. Interactive only when exploring adds something; otherwise a static chart is clearer.",
    "Nothing is locked: style_json overrides any token; add_custom_slide covers any layout.",
    "Lists and objects are passed as JSON strings. Paths are relative to the workspace.",
]


def catalog_text(group: str = "", available=None) -> str:
    lines = []
    for g, (purpose, tools) in CATALOG.items():
        if (group and g != group) or (available is not None and g not in available): continue
        lines.append(f"{g.upper()}: {purpose}")
        lines += [f"  {n}: {d}" for n, d in tools]
    return "\n".join(lines)


def catalog_markdown() -> str:
    out = ["# o5_studio capability catalog", "", "Plan with this; call `describe_tool(name)` for exact arguments before using a tool.", ""]
    for g, (purpose, tools) in CATALOG.items():
        out += [f"## {g}", purpose, ""] + [f"- `{n}`: {d}" for n, d in tools] + [""]
    out += ["## Workflows", ""] + [f"- **{n}**: {w}" for n, w in WORKFLOWS] + ["", "## Rules", ""] + [f"- {r}" for r in RULES]
    return "\n".join(out) + "\n"


def build(root, available=None) -> ToolCollection:
    """available: group names actually attached to the agent; the catalog then lists only those, so the agent never plans with a tool it does not have."""
    ws = root if isinstance(root, Workspace) else Workspace(root); tc = ToolCollection(); av = [g for g in CATALOG if available is None or g in available]

    def funcs():
        from . import GROUPS
        allf = {}
        for n, g in GROUPS.items():
            if n in av: allf.update(g.build(ws).funcs)
        return allf

    @tc
    def get_toolkit_catalog(group: str = "") -> dict:
        """Compact map of everything the toolkit can do: one line per tool, grouped, with ready-made workflows and house rules. Call this first when planning a task,
        then call describe_tool for the exact arguments of the few tools you will use.

        Args:
            group: Optional group to show only that part: design, charts, tables, deck, story, report, media or qa. Empty shows all.
        """
        if group and group not in av: return err("bad_option", f"group is one of {av}")
        n = sum(len(t) for g, (_, t) in CATALOG.items() if g in av and (not group or g == group))
        return dict(ok=True, tools=n, catalog=catalog_text(group, av), workflows=[dict(name=a, steps=b) for a, b in WORKFLOWS], rules=RULES,
                    note="workflows mention tools from several groups; skip steps whose tools are not in the catalog above")

    @tc
    def describe_tool(name: str) -> dict:
        """Full signature and documentation for one tool, so you load details only for tools you actually use.

        Args:
            name: Tool name from the catalog, for example make_bar_chart.
        """
        f = funcs().get(name)
        if f is None:
            close = [n for n in funcs() if name and (name in n or n in name)][:5]
            return err("unknown_tool", f"no tool '{name}'", did_you_mean=close)
        sig = inspect.signature(f); params = []
        for p in sig.parameters.values():
            params.append(dict(name=p.name, type=str(p.annotation).replace("<class '", "").replace("'>", "") if p.annotation is not inspect._empty else "", required=p.default is inspect._empty, default=None if p.default is inspect._empty else p.default))
        return dict(ok=True, name=name, signature=f"{name}{sig}", parameters=params, doc=inspect.getdoc(f) or "")

    return tc
