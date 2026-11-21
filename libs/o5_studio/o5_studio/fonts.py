"""Bundled typefaces (all SIL Open Font License, latin subset, in assets/fonts) and four pairings chosen for different jobs. Every renderer in the
toolkit (matplotlib, Pillow, LibreOffice previews, HTML) uses these exact files, so output looks the same on any machine."""
from __future__ import annotations
import base64, io, shutil
from functools import lru_cache
from pathlib import Path

DIR = Path(__file__).resolve().parent / "assets" / "fonts"
WEIGHTS = (400, 500, 600, 700)
FAMILIES = {"Figtree": "Figtree", "Fraunces": "Fraunces", "Bricolage Grotesque": "BricolageGrotesque", "Onest": "Onest", "Outfit": "Outfit", "Geist": "Geist", "Geist Mono": "GeistMono"}

PAIRINGS = {
    "studio": dict(display="Figtree", text="Figtree", mono="Geist Mono", tracking=-0.025, display_weight=700, leading=1.04,
                   character="Calm, round, friendly and precise. One family, so it reads as a single voice. The default: use it unless the content calls for something else."),
    "editorial": dict(display="Fraunces", text="Figtree", mono="Geist Mono", tracking=-0.015, display_weight=600, leading=1.06,
                      character="A soft, high-contrast serif for headlines over a clean sans. Warm and premium. Best for narrative, essays and long-form reports."),
    "grotesk": dict(display="Bricolage Grotesque", text="Onest", mono="Geist Mono", tracking=-0.03, display_weight=700, leading=1.02,
                    character="A characterful grotesque with ink-trap detail over a soft, legible text face. Modern and a little opinionated. Good for product and launch material."),
    "geometric": dict(display="Outfit", text="Geist", mono="Geist Mono", tracking=-0.02, display_weight=600, leading=1.04,
                      character="Circular geometry over a neutral, exact text face. Cool and technical. Best for engineering, data and benchmarks."),
}


def pairing(name_or_family: str) -> dict:
    """A pairing by name, or any single installed family name (used for display and text) so an agent can bring its own font."""
    if name_or_family in PAIRINGS: return dict(PAIRINGS[name_or_family], name=name_or_family)
    return dict(display=name_or_family, text=name_or_family, mono="Geist Mono", tracking=-0.02, display_weight=700, leading=1.05, character="custom family", name=name_or_family)


def has(family: str) -> bool:
    return family in FAMILIES and (DIR / FAMILIES[family]).is_dir()


def nearest_weight(w: int) -> int:
    return min(WEIGHTS, key=lambda x: abs(x - w))


def path(family: str, weight: int = 400):
    """TTF file for a bundled family and weight (snapped to the nearest available weight), or None for a family that is not bundled."""
    if not has(family): return None
    d = DIR / FAMILIES[family]; w = nearest_weight(weight)
    for cand in (w, 500, 400):
        p = d / f"{FAMILIES[family]}-{cand}.ttf"
        if p.exists(): return p
    return None


@lru_cache(maxsize=None)
def pil(family: str, weight: int, px: int):
    from PIL import ImageFont
    p = path(family, weight)
    if p is None:                                            # a family we do not bundle: fall back to the text face so measuring stays conservative
        p = path("Figtree", weight)
    return ImageFont.truetype(str(p), int(px))


def register_matplotlib():
    """Make every bundled face known to matplotlib under its own family name; returns the names."""
    from matplotlib import font_manager as fm
    names = set()
    for d in DIR.glob("*/*.ttf"):
        fm.fontManager.addfont(str(d)); names.add(fm.FontProperties(fname=str(d)).get_name())
    return sorted(names)


def mpl_props(family: str, weight: int, size: float):
    from matplotlib import font_manager as fm
    p = path(family, weight)
    return fm.FontProperties(fname=str(p), size=size) if p else fm.FontProperties(family="sans-serif", size=size, weight=weight)


def install_for_render(home: Path):
    """Copy the bundled faces into <home>/.fonts so LibreOffice (which reads fontconfig) can render decks with them."""
    dst = Path(home) / ".fonts"; dst.mkdir(parents=True, exist_ok=True)
    for f in DIR.glob("*/*.ttf"): shutil.copy(f, dst / f.name)


@lru_cache(maxsize=None)
def woff_b64(family: str, weight: int) -> str:
    """The face as a base64 WOFF, ready to embed in a self-contained HTML file."""
    from fontTools.ttLib import TTFont
    p = path(family, weight)
    if p is None: return ""
    f = TTFont(str(p)); f.flavor = "woff"; buf = io.BytesIO(); f.save(buf); return base64.b64encode(buf.getvalue()).decode()
