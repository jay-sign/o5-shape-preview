"""Design tools: let an agent see the options, pull the tokens into its own code, define a new look, and check a palette. This is the no-gatekeeping layer:
everything the other tools do by default can be inspected here and changed."""
from __future__ import annotations
import json, re
from . import colorlab as cl, design as dz, fonts
from ._core import ToolCollection, Workspace, err, parse_json

NAME = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")


def build(root) -> ToolCollection:
    ws = root if isinstance(root, Workspace) else Workspace(root); tc = ToolCollection()

    @tc
    def list_design_options() -> dict:
        """List every built-in theme, font pairing, radius step, type scale and the design rules, plus any custom themes saved in this workspace. Call this once before
        choosing a look. Every chart, table, deck and report tool takes theme and style_json, so any option here can be used or overridden.
        """
        out = dz.catalogue(); saved = ws.root / "themes"
        out["saved_themes"] = sorted(p.stem for p in saved.glob("*.json")) if saved.is_dir() else []
        out["how_to_customise"] = ("Pass style_json to any tool, e.g. {\"accent\": \"#E5484D\", \"font\": \"editorial\", \"radius_scale\": 1.4}. Allowed keys: colours "
                                   + ", ".join(dz.COLOR_KEYS) + ", mode, font (pairing name or any family name), display, text, radius_scale (0 to 2.5), palette (list of hex). "
                                   "Use make_theme to save a look for reuse by name.")
        return dict(ok=True, **out)

    @tc
    def get_design_tokens(theme: str = "fog", style_json: str = "", format: str = "json") -> dict:
        """Return a theme's resolved tokens so hand-written code (HTML, React, SVG, slides built another way) matches the rest of the output exactly.

        Args:
            theme: Built-in theme or a saved custom theme name.
            style_json: Optional one-off token overrides, same keys as make_theme.
            format: json (all tokens, fonts, radii, type scales, chart palette, sequential ramp), css (custom properties with the font files embedded, light and dark pair),
                or css_light (the same without embedding fonts, for a smaller snippet that loads fonts elsewhere).
        """
        try: d = dz.resolve(ws, theme, style_json)
        except ValueError as e: return err("bad_option", str(e))
        if format == "json": return dict(ok=True, **d.to_dict(), warnings=d.check())
        if format in ("css", "css_light"):
            css = d.css(embed_fonts=(format == "css")); return dict(ok=True, format=format, size_kb=round(len(css) / 1024), css=css, warnings=d.check())
        return err("bad_option", "format is json, css or css_light")

    @tc
    def make_theme(name: str, accent: str, base: str = "fog", font: str = "", radius_scale: float = 1.0, colors_json: str = "", palette_json: str = "", mode: str = "") -> dict:
        """Save a custom theme to themes/<name>.json so every tool can use it by name. Give it one brand colour and it derives a validated chart palette; override any token you care about.
        The result reports contrast and colour-blind-safety warnings so a weak combination is fixed rather than shipped.

        Args:
            name: Lowercase theme name, letters, digits, - and _ (2 to 32 characters).
            accent: The brand colour as #RRGGBB. It is used sparingly, for emphasis only.
            base: Built-in theme to start from: fog, ink, moss or petal. Sets neutrals and light or dark mode.
            font: A pairing name (studio, editorial, grotesk, geometric) or leave empty to keep the base pairing.
            radius_scale: 0 is square, 1 is the default, up to 2.5 is very round.
            colors_json: Optional JSON object of token overrides such as {"canvas": "#FAF7F2", "ink": "#1A1A1A"}.
            palette_json: Optional JSON list of 2 to 8 chart colours. Leave empty to generate a validated palette from the accent.
            mode: Optional light or dark. Leave empty to follow the base.
        """
        if not NAME.match(name or ""): return err("bad_name", "name must be 2-32 characters: lowercase letters, digits, - and _, starting with a letter")
        if name in dz.THEMES: return err("bad_name", f"'{name}' is a built-in theme; choose another name")
        if base not in dz.THEMES: return err("bad_option", f"base is one of {sorted(dz.THEMES)}")
        if not cl.is_hex(accent): return err("bad_color", "accent must be #RRGGBB")
        if font and font not in fonts.PAIRINGS: return err("bad_option", f"font is one of {sorted(fonts.PAIRINGS)}")
        cols = {"accent": "#" + accent.strip().lstrip("#").upper()}
        if colors_json:
            c, e = parse_json(colors_json, "colors_json")
            if e: return e
            if not isinstance(c, dict) or any(k not in dz.COLOR_KEYS + ("on_accent", "accent_soft") or not cl.is_hex(v) for k, v in c.items()): return err("bad_colors", f"colors_json keys must be in {list(dz.COLOR_KEYS)} with #RRGGBB values")
            cols.update({k: "#" + v.strip().lstrip("#").upper() for k, v in c.items()})
        saved = dict(base=base, colors=cols, font=font or dz.THEMES[base].get("font", "studio"), radius_scale=radius_scale)
        if mode:
            if mode not in ("light", "dark"): return err("bad_option", "mode is light or dark")
            saved["colors"]["mode"] = mode
        if palette_json:
            p, e = parse_json(palette_json, "palette_json")
            if e: return e
            if not isinstance(p, list) or not 2 <= len(p) <= 8 or not all(cl.is_hex(x) for x in p): return err("bad_palette", "palette_json must be a list of 2 to 8 #RRGGBB colours")
            saved["palette"] = ["#" + x.strip().lstrip("#") for x in p]
        if not isinstance(radius_scale, (int, float)) or not 0 <= radius_scale <= 2.5: return err("bad_option", "radius_scale is 0 to 2.5")
        try: d = dz.resolve(ws, base, json.dumps(dict(**{k: v for k, v in cols.items()}, font=saved["font"], radius_scale=radius_scale, **({"palette": saved["palette"]} if "palette" in saved else {}))))
        except ValueError as e: return err("bad_option", str(e))
        p = ws.safe(f"themes/{name}.json"); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(saved, indent=1))
        return dict(ok=True, theme=name, path=ws.rel(p), chart_palette=d.palette(6), warnings=d.check(), message=f"use theme='{name}' in any chart, table, deck, report or media tool")

    @tc
    def check_palette(colors_json: str, mode: str = "light", surface: str = "") -> dict:
        """Check a categorical chart palette against colour-blind simulations, lightness band and contrast with the surface. Use it before shipping custom series colours.

        Args:
            colors_json: JSON list of #RRGGBB colours in series order (2 to 8).
            mode: light or dark: the surface the chart sits on.
            surface: Optional surface colour as #RRGGBB. Defaults to white (light) or a near-black (dark).
        """
        c, e = parse_json(colors_json, "colors_json")
        if e: return e
        if not isinstance(c, list) or not 2 <= len(c) <= 8 or not all(cl.is_hex(x) for x in c): return err("bad_palette", "give 2 to 8 #RRGGBB colours")
        if mode not in ("light", "dark"): return err("bad_option", "mode is light or dark")
        if surface and not cl.is_hex(surface): return err("bad_color", "surface must be #RRGGBB")
        v = cl.validate_categorical(["#" + x.lstrip("#") for x in c], mode, ("#" + surface.lstrip("#")) if surface else None)
        fails = [k for k in v["checks"] if k["status"] == "fail"]
        return dict(ok=True, passes=not fails, failures=fails, checks=v["checks"], suggestion=("use make_theme with your accent to get a validated palette" if fails else ""))

    return tc
