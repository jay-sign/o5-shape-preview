"""The design system. One set of tokens drives every chart, table, slide and report, so output is coherent without the agent making a single taste decision,
and every token can be overridden, so nothing is locked.

Principles encoded here (and checked by the tools that use them)
  - Minimal and curvy: generous radii in a hierarchy (nested radius = outer radius minus padding), no shadows, tone instead of borders, lots of space.
  - One memorable moment per piece; everything else quiet. Accent is used sparingly and always for emphasis, never decoration.
  - Type does the work: one or two families, a modular scale, tight tracking on display sizes, relaxed leading on text.
  - Colour is computed: neutrals are tinted to the theme, chart colours come from validated hues that clear the colour-vision gates.
"""
from __future__ import annotations
import json
from pathlib import Path
from . import colorlab as cl, fonts

THEMES = {
    "fog": dict(mode="light", character="Cool mist, deep ink, one soft steel-blue accent. The default: precise, calm, modern.", pair="ink",
                canvas="#F2F4F8", surface="#FFFFFF", surface2="#E8EBF2", ink="#10131A", ink2="#3A4152", muted="#5E6881", line="#DCE1EB", accent="#3A67A8", good="#12805C", warn="#9A6200", bad="#C2332F"),
    "ink": dict(mode="dark", character="Deep blue-black with a lifted soft blue. For evening readers, demos and dark UIs.", pair="fog",
                canvas="#0D1017", surface="#161A23", surface2="#1E2330", ink="#F1F3F8", ink2="#C3C9D6", muted="#8E97AB", line="#272D3B", accent="#5B8FD6", good="#3CC79A", warn="#E0A23A", bad="#F2766F"),
    "moss": dict(mode="light", character="Sage paper, forest ink, emerald accent. Grounded and natural: sustainability, biology, materials.", pair="ink",
                 canvas="#EDF2EE", surface="#FFFFFF", surface2="#E1E9E3", ink="#0F1B15", ink2="#34463B", muted="#58705F", line="#D2DDD5", accent="#0B7F59", good="#12805C", warn="#9A6200", bad="#C2332F"),
    "petal": dict(mode="light", character="Soft rose-lilac, plum ink, raspberry accent. Warm and human: people, education, consumer.", pair="ink",
                  canvas="#F8F0F4", surface="#FFFFFF", surface2="#F0E3EA", ink="#1D1119", ink2="#4A3944", muted="#7A5F6E", line="#EADCE4", accent="#C42B77", good="#12805C", warn="#9A6200", bad="#B42A2A"),
}
RADII_PX = dict(xs=8, sm=14, md=22, lg=32, xl=48, pill=999)               # at a 1920 px canvas; slides scale these
SPACE = (4, 8, 12, 16, 24, 32, 48, 64, 96, 128)                            # 4/8 grid
SLIDE_PT = dict(display=60, title=38, heading=28, body=22, small=16, caption=13)   # slide type scale (about x1.3 steps)
WEB_PX = dict(display=64, h1=44, h2=32, h3=24, body=18, small=14, micro=12)
COLOR_KEYS = ("canvas", "surface", "surface2", "ink", "ink2", "muted", "line", "accent", "good", "warn", "bad")


class Design:
    """Resolved tokens for one look. Build with resolve(); read colours with .c('accent'), fonts with .font(role), radii with .r('lg')."""

    def __init__(self, name, tok, pair_name="studio", radius_scale=1.0, palette=None, custom=None):
        self.name, self.tok, self.pairing, self.radius_scale, self.custom = name, dict(tok), fonts.pairing(pair_name), float(radius_scale), custom or {}
        self.mode = tok["mode"]; t = self.tok
        t.setdefault("accent_soft", cl.mix(t["canvas"], t["accent"], 0.13 if self.mode == "light" else 0.22)); t.setdefault("on_accent", cl.on_color(t["accent"]))
        t.setdefault("on_surface", t["ink"]); t.setdefault("pair", "ink" if self.mode == "light" else "fog")
        self._palette = palette

    # colours -----------------------------------------------------------------------------------------------------------------------------------------
    def c(self, token):
        """A colour by token name ('accent', 'on-accent', 'muted', ...) or a literal #hex."""
        if isinstance(token, str) and token.startswith("#"): return token
        k = str(token).replace("-", "_")
        if k not in self.tok: raise KeyError(f"unknown colour token '{token}'. Tokens: {sorted(k for k in self.tok if k not in ('mode', 'character', 'pair'))}")
        return self.tok[k]

    @property
    def surface_for_charts(self): return self.tok["surface"]

    def palette(self, n=6):
        if self._palette: return list(self._palette)[:n]
        return cl.generate_categorical(self.tok["accent"], max(n, 6), self.mode, self.tok["surface"])[:n]

    def sequential(self, n=7): return cl.sequential(self.tok["accent"], n, self.mode)

    # type and shape ----------------------------------------------------------------------------------------------------------------------------------
    def font(self, role="text"):
        """Family for a role: display, text or mono."""
        return self.pairing.get(role) or self.pairing["text"]

    def r(self, name="lg", scale=1.0):
        """A corner radius in px (1920 px canvas) for a named step, multiplied by the theme's radius scale."""
        return RADII_PX[name] * self.radius_scale * scale if name != "pill" else 999

    def r_in(self, name, canvas_in):
        """The radius in inches for a slide of canvas_in inches wide (13.333 for 16:9)."""
        return min(self.r(name), 400) / 1920 * canvas_in

    # outputs -----------------------------------------------------------------------------------------------------------------------------------------
    def to_dict(self):
        t = {k: v for k, v in self.tok.items() if k not in ("character",)}
        return dict(name=self.name, mode=self.mode, character=self.tok.get("character", ""), colors=t, fonts=dict(self.pairing), radius_px={k: round(self.r(k)) for k in RADII_PX},
                    radius_scale=self.radius_scale, space=list(SPACE), slide_type_pt=SLIDE_PT, web_type_px=WEB_PX, chart_palette=self.palette(8), sequential=self.sequential(7))

    def check(self) -> list[dict]:
        """Design-level warnings: text contrast, accent usability, palette gates."""
        t, out = self.tok, []
        def need(a, b, ratio, what):
            r = cl.contrast(t[a] if a in t else a, t[b] if b in t else b)
            if r < ratio: out.append(dict(severity="warn", message=f"{what}: contrast {r:.1f}:1 is below {ratio}:1"))
        need("ink", "canvas", 7, "ink on canvas"); need("ink", "surface", 7, "ink on surface"); need("ink2", "surface", 4.5, "secondary ink on surface"); need("muted", "canvas", 4.5, "muted text on canvas")
        need("muted", "surface", 4.5, "muted text on surface"); need("on_accent", "accent", 4.5, "text on accent fills"); need("accent", "surface", 3, "accent used as a mark or large text on surface")
        v = cl.validate_categorical(self.palette(6), self.mode, t["surface"])
        for chk in v["checks"]:
            if chk["status"] == "fail": out.append(dict(severity="warn", message=f"chart palette {chk['name']}: {chk['detail']}"))
        return out

    def css(self, embed_fonts=True, with_dark_pair=True, scope=":root") -> str:
        """CSS custom properties (and @font-face with the font files embedded) for hand-built pages, so they match every other output."""
        def block(d, sel):
            tk = d.tok; v = [f"--{k.replace('_', '-')}:{tk[k]}" for k in ("canvas", "surface", "surface2", "ink", "ink2", "muted", "line", "accent", "accent_soft", "on_accent", "good", "warn", "bad")]
            v += [f"--series-{i + 1}:{c}" for i, c in enumerate(d.palette(8))] + [f"--seq-{i + 1}:{c}" for i, c in enumerate(d.sequential(7))]
            return f"{sel}{{{';'.join(v)}}}"
        out = []
        if embed_fonts:
            seen = set()
            for role, ws_ in (("display", (self.pairing["display_weight"],)), ("text", (400, 500, 600))):
                fam = self.font(role)
                for w in ws_:
                    if (fam, w) in seen or not fonts.has(fam): continue
                    seen.add((fam, w)); out.append(f"@font-face{{font-family:'{fam}';font-weight:{w};font-style:normal;font-display:swap;src:url(data:font/woff;base64,{fonts.woff_b64(fam, w)}) format('woff')}}")
        out.append(block(self, scope)); r = ";".join(f"--r-{k}:{'999px' if k == 'pill' else str(round(self.r(k))) + 'px'}" for k in RADII_PX)
        out.append(f"{scope}{{{r};--font-display:'{self.font('display')}',system-ui,sans-serif;--font-text:'{self.font('text')}',system-ui,sans-serif;--font-mono:'{self.font('mono')}',ui-monospace,monospace;--track-display:{self.pairing['tracking']}em;--lead-display:{self.pairing['leading']}}}")
        if with_dark_pair and self.tok.get("pair") in THEMES:
            ot = dict(THEMES[self.tok["pair"]])
            if self.tok["accent"] != THEMES.get(self.name, {}).get("accent"):          # a branded or overridden accent follows into the paired look, fitted to its lightness band
                ot["accent"] = cl.fit_to_band(self.tok["accent"], ot["mode"]); ot["accent_soft"] = cl.mix(ot["canvas"], ot["accent"], 0.22 if ot["mode"] == "dark" else 0.13); ot["on_accent"] = cl.on_color(ot["accent"])
            other = Design(self.tok["pair"], ot, self.pairing["name"] if self.pairing["name"] in fonts.PAIRINGS else "studio", self.radius_scale, self._palette)
            sel_media = f":root:not([data-theme='{self.mode}'])" if scope == ":root" else scope
            out.append(f"@media (prefers-color-scheme:{other.mode}){{{block(other, sel_media if self.mode == 'light' else scope)}}}") if self.mode == "light" else None
            out.append(block(other, f"{scope}[data-theme='{other.mode}']"))
        return "\n".join(x for x in out if x)


def _load_custom(ws, name):
    p = ws.safe(f"themes/{name}.json") if ws is not None else None
    return json.loads(p.read_text()) if p is not None and p.exists() else None


def resolve(ws, theme: str = "fog", style_json: str = "") -> Design:
    """Resolve a built-in theme name or a saved custom theme, then apply one-off overrides from style_json. Raises ValueError with a helpful message on bad input."""
    spec = THEMES.get(theme); custom = None
    if spec is None:
        saved = _load_custom(ws, theme) if theme else None
        if saved is None: raise ValueError(f"unknown theme '{theme}'. Built-in: {sorted(THEMES)}; saved themes live in themes/<name>.json (make_theme creates them)")
        base = dict(THEMES[saved["base"]]); base.update({k: v for k, v in saved.get("colors", {}).items()}); spec, custom = base, saved
        pair_name, scale, pal = saved.get("font", "studio"), saved.get("radius_scale", 1.0), saved.get("palette")
    else: pair_name, scale, pal = "studio", 1.0, None
    over = {}
    if style_json:
        try: over = json.loads(style_json)
        except Exception as e: raise ValueError(f"style_json is not valid JSON: {str(e)[:120]}")
        if not isinstance(over, dict): raise ValueError("style_json must be a JSON object")
    spec = dict(spec); bad = [k for k in over if k not in COLOR_KEYS + ("mode", "on_accent", "accent_soft", "font", "display", "text", "radius_scale", "palette")]
    if bad: raise ValueError(f"unknown style keys {bad}. Allowed: {list(COLOR_KEYS) + ['mode', 'on_accent', 'accent_soft', 'font', 'display', 'text', 'radius_scale', 'palette']}")
    for k in COLOR_KEYS + ("on_accent", "accent_soft"):
        if k in over:
            if not cl.is_hex(over[k]): raise ValueError(f"style '{k}' must be a #RRGGBB colour")
            spec[k] = "#" + over[k].strip().lstrip("#").upper()
    if "mode" in over:
        if over["mode"] not in ("light", "dark"): raise ValueError("mode must be light or dark")
        spec["mode"] = over["mode"]
    if "accent" in over and "palette" not in over: pal = None
    if "palette" in over:
        if not isinstance(over["palette"], list) or not over["palette"] or not all(cl.is_hex(x) for x in over["palette"]): raise ValueError("palette must be a list of #RRGGBB colours")
        pal = ["#" + x.lstrip("#") for x in over["palette"]]
    if "radius_scale" in over:
        if not isinstance(over["radius_scale"], (int, float)) or not 0 <= over["radius_scale"] <= 2.5: raise ValueError("radius_scale must be a number from 0 (square) to 2.5 (very round)")
        scale = over["radius_scale"]
    if "font" in over: pair_name = str(over["font"])
    d = Design(theme, spec, pair_name, scale, pal, custom)
    if "display" in over: d.pairing["display"] = str(over["display"])
    if "text" in over: d.pairing["text"] = str(over["text"])
    return d


def catalogue() -> dict:
    return dict(themes={k: dict(mode=v["mode"], character=v["character"], accent=v["accent"], canvas=v["canvas"]) for k, v in THEMES.items()},
                font_pairings={k: dict(display=v["display"], text=v["text"], character=v["character"]) for k, v in fonts.PAIRINGS.items()},
                radius_steps=dict(RADII_PX), slide_type_pt=SLIDE_PT, web_type_px=WEB_PX,
                rules=["Spend emphasis in one place per slide, chart or page: one accent element, everything else in ink and muted.",
                       "Nested corners: an inner radius equals the outer radius minus the padding between them. Never put one radius on everything.",
                       "Use tone (canvas, surface, surface2) for grouping instead of borders or shadows.",
                       "Write headlines as sentences that state the finding. Sentence case. No all-caps labels.",
                       "Keep lines under about 70 characters. Display type is tight (negative tracking), text type is relaxed (leading 1.4 to 1.5).",
                       "Chart colours come from the theme palette in order. Never cycle. Past six series, fold into 'Other' or small multiples.",
                       "Text wears text colours (ink, ink2, muted), never a series colour."])
