"""Colour science for the design system: OKLab/OKLCH maths, colour-vision-deficiency simulation, the categorical-palette validator (same gates as the
dataviz skill: lightness band, chroma floor, adjacent CVD separation, normal-vision floor, contrast), a palette generator that starts from any accent,
and one-hue sequential ramps. Pure Python, no dependencies."""
from __future__ import annotations
import math

BAND = {"light": (0.43, 0.77), "dark": (0.48, 0.67)}
CHROMA_FLOOR, CVD_TARGET, CVD_FLOOR, NORMAL_FLOOR, CONTRAST_MIN = 0.10, 8.0, 6.0, 15.0, 3.0
MACHADO = {"protan": [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
           "deutan": [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]],
           "tritan": [[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.303900]]}


def hex2srgb(h): h = h.strip().lstrip("#"); return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
def s2lin(c): return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
def lin2s(c): c = max(0.0, min(1.0, c)); return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
def lin(h): return tuple(s2lin(c) for c in hex2srgb(h))
def srgb2hex(rgb): return "#" + "".join(f"{int(round(max(0, min(1, c)) * 255)):02x}" for c in rgb)
def is_hex(v): return isinstance(v, str) and len(v.strip().lstrip("#")) == 6 and all(c in "0123456789abcdefABCDEF" for c in v.strip().lstrip("#"))


def lum(h): r, g, b = lin(h); return 0.2126 * r + 0.7152 * g + 0.0722 * b
def contrast(a, b): x, y = sorted((lum(a), lum(b)), reverse=True); return (x + 0.05) / (y + 0.05)


def lin2oklab(r, g, b):
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b; m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b; s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l, m, s = l ** (1 / 3), m ** (1 / 3), s ** (1 / 3)
    return 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s, 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s


def oklab2lin(L, a, b):
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3; m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3; s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s, -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)


def oklch(h): L, a, b = lin2oklab(*lin(h)); return L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def from_oklch(L, C, H, clip=True):
    a, b = C * math.cos(math.radians(H)), C * math.sin(math.radians(H)); r, g, bl = oklab2lin(L, a, b)
    if not clip and any(c < -0.001 or c > 1.001 for c in (r, g, bl)): return None
    return srgb2hex((lin2s(r), lin2s(g), lin2s(bl)))


def simulate(h, kind):
    r, g, b = lin(h); M = MACHADO[kind]
    return tuple(max(0.0, min(1.0, M[i][0] * r + M[i][1] * g + M[i][2] * b)) for i in range(3))


def delta_e(h1, h2, kind=None):
    a = lin2oklab(*(simulate(h1, kind) if kind else lin(h1))); b = lin2oklab(*(simulate(h2, kind) if kind else lin(h2))); return 100 * math.dist(a, b)


def mix(a, b, t):
    """Blend two hex colours in linear light (t = 0 gives a, 1 gives b). Good for tints and soft surfaces."""
    x, y = lin(a), lin(b); return srgb2hex(tuple(lin2s(x[i] * (1 - t) + y[i] * t) for i in range(3)))


def on_color(bg, light="#FFFFFF", dark="#11141B"):
    """Whichever of two text colours reads better on bg."""
    return light if contrast(light, bg) >= contrast(dark, bg) else dark


def validate_categorical(palette, mode="light", surface=None, pairs="adjacent") -> dict:
    surface = surface or ("#fcfcfb" if mode == "light" else "#1a1a19"); lo, hi = BAND[mode]; n = len(palette); checks = []; ok = True
    off = [c for c in palette if not lo <= oklch(c)[0] <= hi]; ok &= not off; checks.append(dict(name="lightness band", status="pass" if not off else "fail", detail=f"outside L {lo}-{hi}: {off}" if off else f"all inside L {lo}-{hi}"))
    lowc = [c for c in palette if oklch(c)[1] < CHROMA_FLOOR]; ok &= not lowc; checks.append(dict(name="chroma floor", status="pass" if not lowc else "fail", detail=f"reads gray: {lowc}" if lowc else f"all >= {CHROMA_FLOOR}"))
    pl = [(i, j) for i in range(n) for j in range(i + 1, n)] if pairs == "all" else [(i, i + 1) for i in range(n - 1)]
    worst = min(((delta_e(palette[i], palette[j], k), palette[i], palette[j], k) for k in ("protan", "deutan") for i, j in pl), default=(99, "", "", ""))
    st = "pass" if worst[0] >= CVD_TARGET else ("floor" if worst[0] >= CVD_FLOOR else "fail"); ok &= st != "fail"
    checks.append(dict(name="colour-vision separation", status=st, detail=f"worst {pairs} pair {worst[1]} / {worst[2]} dE {worst[0]:.1f} ({worst[3]}); target {CVD_TARGET:g}, floor {CVD_FLOOR:g}"))
    nw = min(((delta_e(palette[i], palette[j]), palette[i], palette[j]) for i, j in pl), default=(99, "", "")); st = "pass" if nw[0] >= NORMAL_FLOOR else "fail"; ok &= st == "pass"
    checks.append(dict(name="normal-vision floor", status=st, detail=f"worst {pairs} pair {nw[1]} / {nw[2]} dE {nw[0]:.1f}; floor {NORMAL_FLOOR:g}"))
    lowct = [(c, round(contrast(c, surface), 2)) for c in palette if contrast(c, surface) < CONTRAST_MIN]
    checks.append(dict(name="contrast vs surface", status="pass" if not lowct else "relief", detail=("below 3:1, so direct labels or a table are required: " + str(lowct)) if lowct else "all >= 3:1"))
    return dict(passed=bool(ok), mode=mode, surface=surface, checks=checks)


# The validated reference hues, in the reference order (blue, orange, aqua, yellow, magenta, green, violet, red), stepped for each surface.
REF = {"light": ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"],
       "dark": ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#008300", "#9085e9", "#e66767"]}


def fit_to_band(color, mode="light"):
    """Move a colour's lightness into the chart band for the mode, keeping hue and chroma (reduced if needed to stay in gamut)."""
    L, C, H = oklch(color); lo, hi = BAND[mode]; L2 = min(max(L, lo + 0.01), hi - 0.01)
    if abs(L2 - L) < 1e-6: return color
    while C > 0.02:
        h = from_oklch(L2, C, H, clip=False)
        if h: return h
        C *= 0.94
    return from_oklch(L2, 0.0, H)


def generate_categorical(accent, n=6, mode="light", surface=None, min_gap=20.0) -> list[str]:
    """Chart colours that start with the accent. The rest come from the validated reference hues: any hue too close to the accent is dropped, then the
    longest ordering whose neighbouring pairs clear the colour-vision and normal-vision gates is chosen, preferring the reference order. The first colour
    is the accent itself, so a one-series chart is on brand and a multi-series chart stays safe."""
    surface = surface or ("#fcfcfb" if mode == "light" else "#1a1a19"); accent = fit_to_band(accent, mode); pool = [c for c in REF[mode] if delta_e(c, accent) >= min_gap]; best = [accent]
    def ok(a, b): return min(delta_e(a, b, "protan"), delta_e(a, b, "deutan")) >= CVD_TARGET and delta_e(a, b) >= NORMAL_FLOOR + 4
    def dfs(path, rest):
        nonlocal best
        if len(path) > len(best): best = list(path)
        if len(path) >= n: return
        for i, c in enumerate(rest):
            if ok(path[-1], c):
                dfs(path + [c], rest[:i] + rest[i + 1:])
                if len(best) >= n: return
    dfs([accent], pool)
    return best[:n]


def sequential(accent, n=7, mode="light") -> list[str]:
    """One-hue ramp from the accent: light to dark on a light surface, dark to light on a dark surface, so 'more' is always the more visible end."""
    L0, C0, H = oklch(accent); hi, lo = (0.95, 0.36) if mode == "light" else (0.30, 0.86); out = []
    for i in range(n):
        t = i / (n - 1); L = hi + (lo - hi) * t; C = min(C0 * (0.25 + 0.95 * t) if mode == "light" else C0 * (0.35 + 0.9 * t), 0.2)
        h = None
        while h is None and C > 0.005: h = from_oklch(L, C, H, clip=False); C *= 0.92
        out.append(h or from_oklch(L, 0.0, H))
    return out
