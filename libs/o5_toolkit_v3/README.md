# o5_toolkit v2

Standalone tools that let any agent produce charts, tables, slide decks, HTML reports and media that look designed, not generated.
Drop them into your own `ai.Agent` workflow; they depend on nothing else in the o5 project.

```python
from o5_toolkit import build_toolkit
for collection in build_toolkit("workspace"):          # or include=["design", "charts", "deck"]
    agent.tools.include(collection)
```

## The point of this toolkit

An agent that writes matplotlib or python-pptx by hand makes hundreds of small taste decisions (colour, type, radius, spacing, text fitting)
and gets many of them wrong. Here those decisions are made once, by a design system, and verified by the tools.

**Minimal, curvy, modern.** Rounded forms in a radius hierarchy (inner radius = outer radius minus padding), tone instead of borders and shadows,
one accent used for emphasis, generous space, type that does the work.

**Computed, not guessed.**
- Four themes (`fog`, `ink`, `moss`, `petal`) with neutrals tinted to each theme and contrast checked (`Design.check()`).
- Chart colours come from an OKLCH generator and are validated against colour-vision simulations, a lightness band, and contrast with the surface.
- Bundled open-licence fonts in four pairings (`studio`, `editorial`, `grotesk`, `geometric`), measured with real glyph widths so text fits.
- Decks: measured wrapping, balanced line breaks (no widows), exact line spacing, minimum 15 pt body, rounded pictures, lint for bounds, overlap, contrast and topic-label titles.
- Charts: legends for two or more series, direct labels, thin marks, text in ink colours only, an automatic overlap and clipping check.

**Nothing is gated.** Every default can be overridden:

| You want | Do this |
|---|---|
| A one-off tweak | `style_json='{"accent":"#E5484D","font":"editorial","radius_scale":1.4}'` on any visual tool |
| A reusable brand look | `make_theme(name, accent, ...)` saves `themes/<name>.json`; use `theme="<name>"` anywhere |
| A layout no preset covers | `add_custom_slide` places text, shapes, pictures and lines freely, still fitted and linted |
| Your own code (HTML, React, SVG) | `get_design_tokens(theme, format="css")` returns CSS variables with fonts embedded |
| Any font | `style_json='{"display":"Georgia"}'` (PPTX needs the viewer to have non-bundled fonts) |
| Library use, no agent | `from o5_toolkit import resolve; d = resolve(None, "fog")`, then `d.c("accent")`, `d.palette()`, `d.font("display")` |

Arbitrary code is deliberately not a tool argument. An agent that can write code uses the library API above.

## Tools (37)

- **plan**: `get_tool_catalog` (call first: a ~1,000-token map of every capability, with drill-down per group, tool or recipe, so an agent plans without loading 37 docstrings; `CATALOG.md` is the same thing as static text for a system prompt)

- **design**: `list_design_options`, `get_design_tokens`, `make_theme`, `check_palette`
- **charts**: `make_line_chart`, `make_bar_chart`, `make_comparison_chart`, `make_scatter_chart`, `make_heatmap_chart` (sizes: slide, wide, square, small, half; `card=True` for a rounded card)
- **visuals**: `make_diagram` (flow, pipeline, architecture, hierarchy: automatic layout, curved edges, groups; SVG + PNG), `make_sequence_diagram`, `make_timeline`, `make_interactive_diagram` (hover to trace links, click for a detail panel, pan and zoom), `make_interactive_chart` (line, bar, scatter with tooltips, legend toggles, keyboard steps and a data table). Interactive tools write one self-contained .html file: no libraries, no network, fonts embedded, follows the reader's light/dark setting. Embed one in a report with an `interactive` block.
- **tables**: `make_markdown_table`, `make_table_image`
- **deck**: `create_deck`, `add_bullets_slide`, `add_image_slide`, `add_split_slide`, `add_metrics_slide`, `add_table_slide`, `add_compare_slide`, `add_steps_slide`, `add_statement_slide`, `add_section_slide`, `add_quote_slide`, `add_custom_slide`, `remove_slide`, `get_deck_outline`, `build_deck`
- **story**: `build_results_deck` (finding, numbers, evidence, verification, failures and fixes, limits, next steps, then every number traced to sources)
- **report**: `build_report_html` (self-contained page, embedded fonts, light/dark pair, print styles, no scripts)
- **media**: `make_contact_sheet`, `make_before_after`, `make_video_from_images`, `sample_video_frames`
- **qa**: `inspect_image`, `check_numbers`, `check_file_numbers`, `check_contrast`

All follow the ai.Agent tool guide: `verb_noun` names, typed arguments with `Args:` docstrings, small result dicts with `ok` / `error` / `message`,
`ToolResponse` when a file should be seen, factory-built collections, and every path confined to the workspace.

## Install and test

```
pip install -r requirements.txt
python3 tests/test_toolkit.py        # 105 checks, offline
```
LibreOffice (`soffice`) and `pdftoppm` are optional; with them `build_deck` also renders a preview sheet you can look at.

## Known limits
- Tested offline against the tool surface; not yet driven by a live LLM or the real `ai` library (a stand-in with the same surface is used when it is absent).
- PPTX cannot embed fonts: bundled fonts are used for measuring and previews, and the viewer needs them installed (the report HTML embeds them).
- Chart palettes are validated for up to about six series; beyond that the tools recommend small multiples.
