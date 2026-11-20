"""Table tools: a rendered image for slides and reports, and a markdown table for text. Minimal and curvy: a rounded surface, no cell borders, hairline
separators, numbers right-aligned, the best value per column marked, and the recommended row picked out with a pill-shaped band."""
from __future__ import annotations
import numpy as np
from . import colorlab as cl, design as dz, fonts
from .charts import DPI, _mpl, round_corners, rounded_pts
from ._core import ToolCollection, ToolResponse, Workspace, err, finite, parse_json


def _cells(header, rows, fmt):
    return [[fmt.format(c) if (finite(c) and not isinstance(c, int)) else ("" if c is None else str(c)) for c in r] for r in rows]


def _check(header, rows):
    if not isinstance(header, list) or not header or not all(isinstance(h, str) for h in header): return err("bad_header", "header must be a non-empty list of strings")
    if not isinstance(rows, list) or not rows: return err("bad_rows", "rows must be a non-empty list of lists")
    if any(not isinstance(r, list) or len(r) != len(header) for r in rows): return err("ragged_rows", "every row needs exactly one cell per header column")
    if len(rows) > 30 or len(header) > 10: return err("too_large", "at most 30 rows and 10 columns; show the top rows and put the rest in a CSV")
    return None


def _best(rows, best):
    idx = {}
    for j, mode in enumerate(best):
        if mode not in ("max", "min"): continue
        col = [(r[j], i) for i, r in enumerate(rows) if finite(r[j])]
        if col: idx[j] = (max if mode == "max" else min)(col)[1]
    return idx


def build(root) -> ToolCollection:
    ws = root if isinstance(root, Workspace) else Workspace(root); tc = ToolCollection()

    @tc
    def make_markdown_table(header_json: str, rows_json: str, best_json: str = "", number_format: str = "{:.3g}") -> dict:
        """Format rows as a GitHub-style markdown table, right-aligning numbers and bolding the best value in chosen columns.

        Args:
            header_json: JSON list of column names.
            rows_json: JSON list of rows; each row is a list with one cell per column (numbers or strings).
            best_json: Optional JSON list with one entry per column: "max", "min" or "" (no marking).
            number_format: Python format string for non-integer numbers.
        """
        h, e = parse_json(header_json, "header_json")
        if e: return e
        r, e = parse_json(rows_json, "rows_json")
        if e: return e
        bad = _check(h, r)
        if bad: return bad
        best = []
        if best_json:
            best, e = parse_json(best_json, "best_json")
            if e: return e
            if len(best) != len(h): return err("bad_best", "best_json needs one entry per column")
        cells = _cells(h, r, number_format); hi = _best(r, best)
        for j, i in hi.items(): cells[i][j] = f"**{cells[i][j]}**"
        num = [all(finite(row[j]) for row in r) for j in range(len(h))]
        lines = ["| " + " | ".join(h) + " |", "| " + " | ".join("---:" if n else ":---" for n in num) + " |"] + ["| " + " | ".join(c) + " |" for c in cells]
        return dict(ok=True, markdown="\n".join(lines), rows=len(r))

    @tc
    def make_table_image(path: str, title: str, header_json: str, rows_json: str, best_json: str = "", highlight_row: int = -1, number_format: str = "{:.3g}",
                         source: str = "", theme: str = "fog", style_json: str = "", background: str = "canvas", card: bool = False) -> ToolResponse:
        """Render a table as a PNG for a slide or report: a rounded surface, hairline row separators, right-aligned numbers, the best value per column in bold,
        and one row (the recommendation) picked out with a soft pill-shaped band.

        Args:
            path: Output PNG path inside the workspace.
            title: The takeaway as a sentence.
            header_json: JSON list of column names.
            rows_json: JSON list of rows; each row is a list with one cell per column.
            best_json: Optional JSON list with one entry per column: "max", "min" or "".
            highlight_row: Optional zero-based index of the row to emphasise, such as the recommended design. -1 for none.
            number_format: Python format string for non-integer numbers.
            source: Optional footnote.
            theme: Built-in theme (fog, ink, moss, petal) or a saved custom theme name.
            style_json: Optional JSON of token overrides for this table only.
            background: canvas (matches the page), surface or clear.
            card: Round the image corners so it works as a card on a slide.
        """
        try: out = ws.out(path, ".png")
        except ValueError as e: return err("bad_path", str(e))
        try: d = dz.resolve(ws, theme, style_json)
        except ValueError as e: return err("bad_style", str(e))
        if background not in ("canvas", "surface", "clear"): return err("bad_option", "background in canvas, surface, clear")
        if not title.strip(): return err("missing_text", "title is required")
        h, e = parse_json(header_json, "header_json")
        if e: return e
        r, e = parse_json(rows_json, "rows_json")
        if e: return e
        bad = _check(h, r)
        if bad: return bad
        if highlight_row >= len(r): return err("bad_highlight", "highlight_row is beyond the last row")
        best = []
        if best_json:
            best, e = parse_json(best_json, "best_json")
            if e: return e
        plt = _mpl(); cells = _cells(h, r, number_format); hi = _best(r, best); num = [all(finite(row[j]) for row in r) for j in range(len(h))]
        fp = lambda role, w, sz: fonts.mpl_props(d.font(role), w, sz)
        def tw(text, w, sz): return fonts.pil(d.font("text"), w, int(sz * DPI / 72)).getlength(text) / DPI           # inches
        pad, gap = 0.34, 0.5; cw = [max([tw(h[j], 500, 11)] + [tw(c[j], 600 if hi.get(j) == i else 400, 12.5) for i, c in enumerate(cells)]) for j in range(len(h))]
        inner = sum(cw) + gap * (len(h) - 1); tfont = fonts.pil(d.font("display"), d.pairing["display_weight"], int(19 * DPI / 72))
        W = max(inner + 2 * pad + 0.6, 6.0, min(tfont.getlength(title) / DPI + 0.7, 11.0))                 # the image is at least as wide as the title, up to 11 in
        words, tl, cur = title.split(), [], ""
        for wd in words:
            t_ = (cur + " " + wd).strip()
            if tfont.getlength(t_) / DPI <= W - 0.6 or not cur: cur = t_
            else: tl.append(cur); cur = wd
        tl.append(cur); title = "\n".join(tl); tlines = len(tl); rowh = 0.5; head = 0.62; cardh = head + rowh * len(r) + 0.18; Hh = 0.34 + 0.12 + 0.36 * tlines + 0.2 + cardh + 0.55 + (0.22 if source else 0)
        fig = plt.figure(figsize=(W, Hh), dpi=DPI); bgc = {"canvas": d.c("canvas"), "surface": d.c("surface"), "clear": d.c("canvas")}[background]; fig.patch.set_facecolor(bgc); fig.patch.set_alpha(0 if background == "clear" else 1)
        fig.text(0.3 / W, (Hh - 0.3) / Hh, title, fontproperties=fonts.mpl_props(d.font("display"), d.pairing["display_weight"], 19), color=d.c("ink"), va="top", linespacing=1.12)
        cx0, cy1 = 0.3, Hh - 0.34 - 0.12 - 0.36 * tlines - 0.2; cw_in = W - 0.6; cy0 = cy1 - cardh
        def poly(pts_in, color, z=1): fig.add_artist(plt.Polygon([(x / W, y / Hh) for x, y in pts_in], closed=True, facecolor=color, edgecolor="none", transform=fig.transFigure, zorder=z))
        R = d.r("lg") * (W * DPI / 1920) / DPI; poly(rounded_pts(cx0, cy0, cx0 + cw_in, cy1, R, R), d.c("surface"))
        xs = [cx0 + pad]
        for j in range(len(h) - 1): xs.append(xs[-1] + cw[j] + gap)
        # spread any spare width across the gaps so the table fills its surface
        spare = cw_in - 2 * pad - inner
        xs = [x + spare * j / max(len(h) - 1, 1) for j, x in enumerate(xs)]
        hy = cy1 - head / 2 - 0.02
        for j, name in enumerate(h): fig.text((xs[j] + (cw[j] if num[j] else 0)) / W, hy / Hh, name, fontproperties=fp("text", 500, 11), color=d.c("muted"), va="center", ha="right" if num[j] else "left")
        top = cy1 - head
        for i, row in enumerate(cells):
            ycen = top - rowh * (i + 0.5)
            if i == highlight_row: poly(rounded_pts(cx0 + 0.12, ycen - rowh / 2 + 0.04, cx0 + cw_in - 0.12, ycen + rowh / 2 - 0.04, (rowh - 0.08) / 2, (rowh - 0.08) / 2), d.c("accent_soft"), 2)
            elif i < len(cells) - 1 and i + 1 != highlight_row:
                fig.add_artist(plt.Line2D([(cx0 + pad) / W, (cx0 + cw_in - pad) / W], [(ycen - rowh / 2) / Hh] * 2, color=d.c("line"), lw=1.0, transform=fig.transFigure, zorder=2))
            for j, c in enumerate(row):
                isb = hi.get(j) == i; col = d.c("accent") if (isb and cl.contrast(d.c("accent"), d.c("surface")) >= 4.5) else d.c("ink")
                fig.text((xs[j] + (cw[j] if num[j] else 0)) / W, ycen / Hh, c, fontproperties=fp("text", 700 if isb else (600 if i == highlight_row else 400), 12.5), color=col, va="center", ha="right" if num[j] else "left", zorder=5)
        if source: fig.text(0.3 / W, 0.14 / Hh, source, fontproperties=fp("text", 400, 9), color=d.c("muted"), va="bottom")
        fig.savefig(out, facecolor=fig.get_facecolor(), transparent=background == "clear", dpi=DPI); plt.close(fig)
        if card: round_corners(out, int(d.r("lg") * (W * DPI / 1920)))
        return ToolResponse(output=dict(ok=True, path=ws.rel(out), rows=len(r), columns=len(h)), files=[str(out)])

    return tc
