"""QA tools: look at an image, trace every number in a text back to source data, and check colour contrast. These are the checks that stop
an agent from shipping a blank chart, an invented statistic or unreadable text."""
from __future__ import annotations
import html, json, math, re
from pathlib import Path
import numpy as np
from ._core import ToolCollection, ToolResponse, Workspace, contrast, err, finite, hex_rgb, parse_json

NUM = re.compile(r"(?<![\w.])[-−]?\d[\d,]*\.?\d*(?:[eE][-+]?\d+)?")
MAX_TEXT = 200_000


def numbers_in(text: str):
    """(value, decimals_shown, is_percent, context) for each number in the text."""
    out = []
    for m in NUM.finditer(text):
        raw = m.group(0).replace(",", "").replace("−", "-")
        try: v = float(raw)
        except ValueError: continue
        dec = len(raw.split(".")[1].split("e")[0].split("E")[0]) if "." in raw else 0
        pct = text[m.end():m.end() + 2].lstrip().startswith("%")
        out.append((v, dec, pct, text[max(0, m.start() - 28):m.end() + 18].replace("\n", " ")))
    return out


def source_numbers(obj, acc=None):
    acc = [] if acc is None else acc
    if isinstance(obj, bool) or obj is None: return acc
    if isinstance(obj, (int, float)):
        if math.isfinite(obj): acc.append(float(obj))
    elif isinstance(obj, dict):
        for v in obj.values(): source_numbers(v, acc)
    elif isinstance(obj, (list, tuple)):
        for v in obj: source_numbers(v, acc)
    elif isinstance(obj, str):
        for v, *_ in numbers_in(obj): acc.append(v)
    return acc


def supported(v, dec, pct, pool, tol):
    """A displayed number is supported if rounding some source number to the displayed precision reproduces it (also as a percent or per-mille)."""
    scale = 10 ** -dec if dec else 1.0
    for s in pool:
        for cand in ((s, s * 100) if (pct or abs(s) <= 1.0) else (s,)):
            if round(cand, dec) == round(v, dec) or abs(cand - v) <= max(abs(v) * tol / 100, 0.5 * scale * 1.001): return True
    return False


def extract_text(p: Path) -> str:
    ext = p.suffix.lower()
    if ext == ".pptx":
        from pptx import Presentation
        parts = []
        for i, sl in enumerate(Presentation(str(p)).slides, 1):
            for sh in sl.shapes:
                if sh.has_text_frame: parts.append(sh.text_frame.text)
                if getattr(sh, "has_table", False) and sh.has_table:
                    for row in sh.table.rows: parts.append(" | ".join(c.text for c in row.cells))
            if sl.has_notes_slide: parts.append(sl.notes_slide.notes_text_frame.text)
        return "\n".join(parts)
    if ext == ".docx":
        import docx
        d = docx.Document(str(p)); return "\n".join([q.text for q in d.paragraphs] + [" | ".join(c.text for c in r.cells) for t in d.tables for r in t.rows])
    if ext in (".html", ".htm"):
        t = re.sub(r"(?is)<(script|style).*?</\1>", " ", p.read_text(errors="ignore")); return html.unescape(re.sub(r"<[^>]+>", " ", t))
    if ext in (".md", ".txt", ".csv", ".json"): return p.read_text(errors="ignore")
    raise ValueError(f"unsupported file type {ext}")


def trace(text, sources, tol, ignore_small):
    pool = source_numbers(sources); bad = []; checked = 0
    for v, dec, pct, ctx in numbers_in(text[:MAX_TEXT]):
        if ignore_small and float(v).is_integer() and 0 <= v <= 10 and not pct: continue
        if 1900 <= v <= 2100 and float(v).is_integer(): continue
        checked += 1
        if not supported(v, dec, pct, pool, tol): bad.append(dict(number=v, context=ctx.strip()))
    return dict(ok=True, checked=checked, unsupported=bad[:40], n_unsupported=len(bad), passed=not bad, source_values=len(pool))


def build(root) -> ToolCollection:
    ws = root if isinstance(root, Workspace) else Workspace(root); tc = ToolCollection()

    @tc
    def inspect_image(path: str) -> ToolResponse:
        """Check an image file before using it and attach it so you can look at it. Reports size, whether it is blank or nearly blank, whether content
        touches the edges (clipping), and whether the resolution is enough for a slide.

        Args:
            path: Image file inside the workspace (png, jpg, webp).
        """
        from PIL import Image
        try: p = ws.existing(path)
        except ValueError as e: return err("bad_path", str(e))
        if not p.is_file() or p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".bmp"): return err("not_an_image", "path must be an existing png, jpg, webp or bmp file")
        if p.stat().st_size > 40_000_000: return err("too_large", "image is larger than 40 MB")
        im = Image.open(p).convert("RGB"); a = np.asarray(im, dtype=np.float32); H, W = a.shape[:2]; bg = np.median(np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]]), axis=0)
        ink = (np.abs(a - bg).max(axis=2) > 24); frac = float(ink.mean()); b = max(2, int(0.01 * min(H, W)))
        edge = dict(top=bool(ink[:b].any()), bottom=bool(ink[-b:].any()), left=bool(ink[:, :b].any()), right=bool(ink[:, -b:].any()))
        issues = []
        if frac < 0.004: issues.append("image is blank or nearly blank")
        if W < 1000 and H < 560: issues.append("low resolution for a full-width slide (aim for 1600 px wide or more)")
        if any(edge.values()) and frac > 0.004: issues.append("content touches the image edge: " + ", ".join(k for k, v in edge.items() if v) + " (possible clipping)")
        return ToolResponse(output=dict(ok=True, path=ws.rel(p), width=W, height=H, aspect=round(W / H, 3), content_fraction=round(frac, 4), mean_brightness=round(float(a.mean()), 1),
                                        background_rgb=[int(x) for x in bg], issues=issues), files=[str(p)])

    @tc
    def check_numbers(text: str, sources_json: str, tolerance_percent: float = 0.5, ignore_small_integers: bool = True) -> dict:
        """Trace every number in a piece of text back to source data. A number passes if a source value rounds to it (also as a percentage). Anything
        else is returned as unsupported: an invented or mistyped figure. Run it on every report, slide text and summary before delivering.

        Args:
            text: The text to check, such as a report section or the words on a slide.
            sources_json: JSON holding the real data (results, metrics, tables); any nesting. All numbers inside are the allowed pool.
            tolerance_percent: Extra relative tolerance, 0 to 5, on top of rounding to the displayed precision.
            ignore_small_integers: Skip plain integers 0 to 10 (list counts, "3 stages") and years.
        """
        s, e = parse_json(sources_json, "sources_json")
        if e: return e
        if not 0 <= tolerance_percent <= 5: return err("bad_option", "tolerance_percent must be between 0 and 5")
        if len(text) > MAX_TEXT: return err("too_long", f"text longer than {MAX_TEXT} characters; check it in parts or use check_file_numbers")
        return trace(text, s, tolerance_percent, ignore_small_integers)

    @tc
    def check_file_numbers(path: str, sources_json: str, tolerance_percent: float = 0.5, ignore_small_integers: bool = True) -> dict:
        """Same as check_numbers, but reads the text from a finished file (pptx including notes and tables, docx, html, md, txt), so the final deliverable itself is checked.

        Args:
            path: File inside the workspace.
            sources_json: JSON holding the real data; all numbers inside are the allowed pool.
            tolerance_percent: Extra relative tolerance, 0 to 5.
            ignore_small_integers: Skip plain integers 0 to 10 and years.
        """
        try: p = ws.existing(path)
        except ValueError as e: return err("bad_path", str(e))
        if not p.is_file(): return err("file_not_found", path)
        s, e = parse_json(sources_json, "sources_json")
        if e: return e
        try: text = extract_text(p)
        except Exception as ex: return err("unreadable_file", str(ex)[:200])
        r = trace(text, s, tolerance_percent, ignore_small_integers); r["path"] = ws.rel(p); return r

    @tc
    def check_contrast(foreground_hex: str, background_hex: str, large_text: bool = False) -> dict:
        """Check whether a text colour is readable on a background colour (WCAG contrast ratio).

        Args:
            foreground_hex: Text colour such as #1B1F24.
            background_hex: Background colour such as #FFFFFF.
            large_text: True for text of 24 px or more (or 19 px bold), which needs a lower ratio.
        """
        try: fg, bg = hex_rgb(foreground_hex), hex_rgb(background_hex)
        except Exception: return err("bad_color", "colours must look like #RRGGBB")
        r = contrast(fg, bg); need = 3.0 if large_text else 4.5
        return dict(ok=True, ratio=round(r, 2), required=need, passes=r >= need)

    return tc
