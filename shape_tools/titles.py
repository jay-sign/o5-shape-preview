"""Title and result cards for a finished film: a clean opening card with the question and a closing card with the headline numbers.

Cards use the same look as the reports and decks (cool white canvas, ink text, ultramarine accent), so a film, its report and its deck read
as one piece of work. The original film is kept; the carded one replaces it where the user looks.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

CANVAS, INK, MUTED, ACCENT = "#F2F4F8", "#10131A", "#5E6881", "#4B3FE0"
_FONTS = Path(__file__).resolve().parents[1] / "libs" / "o5_studio" / "o5_studio" / "assets" / "fonts"


def _font(size: int, bold: bool = False):
    from PIL import ImageFont
    for name in (("Figtree-700.ttf" if bold else "Figtree-400.ttf"), "Figtree-500.ttf"):
        try:
            return ImageFont.truetype(str(_FONTS / "Figtree" / name), size)
        except OSError:
            continue
    return ImageFont.load_default()


def _wrap(draw, text: str, font, width: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if draw.textlength(trial, font=font) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    return lines + ([cur] if cur else [])


def title_card(size: tuple[int, int], title: str, subtitle: str = "") -> "Image":
    from PIL import Image, ImageDraw
    w, h = size
    im = Image.new("RGB", size, CANVAS)
    d = ImageDraw.Draw(im)
    pad = int(w * 0.09)
    big = _font(max(28, int(h * 0.075)), True)
    small = _font(max(16, int(h * 0.036)))
    lines = _wrap(d, title, big, w - 2 * pad)[:4]
    y = int(h * 0.5 - (len(lines) * big.size * 1.2) / 2)
    d.rectangle([pad, y - int(h * 0.07), pad + int(w * 0.07), y - int(h * 0.07) + max(4, int(h * 0.008))], fill=ACCENT)
    for ln in lines:
        d.text((pad, y), ln, font=big, fill=INK)
        y += int(big.size * 1.2)
    if subtitle:
        d.text((pad, y + int(h * 0.025)), subtitle, font=small, fill=MUTED)
    return im


def result_card(size: tuple[int, int], finding: str, numbers: list[dict]) -> "Image":
    from PIL import Image, ImageDraw
    w, h = size
    im = Image.new("RGB", size, CANVAS)
    d = ImageDraw.Draw(im)
    pad = int(w * 0.09)
    mid = _font(max(22, int(h * 0.052)), True)
    small = _font(max(14, int(h * 0.032)))
    num_font = _font(max(34, int(h * 0.11)), True)
    lines = _wrap(d, finding, mid, w - 2 * pad)[:3]
    y = int(h * 0.14)
    for ln in lines:
        d.text((pad, y), ln, font=mid, fill=INK)
        y += int(mid.size * 1.25)
    nums = [n for n in numbers if isinstance(n, dict)][:4]
    if nums:
        col_w = (w - 2 * pad) // len(nums)
        top = int(h * 0.58)
        for i, n in enumerate(nums):
            x = pad + i * col_w
            d.rectangle([x, top - int(h * 0.04), x + int(col_w * 0.18), top - int(h * 0.04) + max(3, int(h * 0.006))], fill=ACCENT)
            val = str(n.get("value", ""))
            font = num_font
            while d.textlength(val, font=font) > col_w - 24 and font.size > 18:
                font = _font(font.size - 4, True)
            d.text((x, top), val, font=font, fill=INK)
            lab = _wrap(d, str(n.get("label", "")), small, col_w - 24)[:3]
            ly = top + int(font.size * 1.25)
            for ln in lab:
                d.text((x, ly), ln, font=small, fill=MUTED)
                ly += int(small.size * 1.3)
    return im


def _probe(video: Path) -> tuple[int, int, float]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate", "-of", "csv=p=0", str(video)],
                         capture_output=True, text=True, timeout=60).stdout.strip().split(",")
    num, _, den = out[2].partition("/")
    return int(out[0]), int(out[1]), float(num) / float(den or 1)


def add_cards(video: Path, title: str, subtitle: str = "", finding: str = "", numbers: list[dict] | None = None,
              keep_raw_in: Path | None = None, intro_s: float = 2.0, outro_s: float = 3.5) -> bool:
    """Replace `video` with title card + film + result card. Returns False (leaving the film as it was) if anything goes wrong."""
    if not shutil.which("ffmpeg") or not video.is_file():
        return False
    try:
        w, h, fps = _probe(video)
        w, h = w - w % 2, h - h % 2
        from tools.scratch import scratch
        with scratch("cards_") as td:
            td = Path(td)
            parts = []
            if title:
                title_card((w, h), title, subtitle).save(td / "intro.png")
                parts.append(("intro.png", intro_s))
            body = td / "body.mp4"
            shutil.copy2(video, body)
            parts_after = []
            if finding or numbers:
                result_card((w, h), finding, numbers or []).save(td / "outro.png")
                parts_after.append(("outro.png", outro_s))
            inputs, filt, n = [], [], 0
            for name, secs in parts:
                inputs += ["-loop", "1", "-framerate", f"{fps:g}", "-t", f"{secs}", "-i", str(td / name)]
                filt.append(f"[{n}:v]scale={w}:{h},setsar=1,format=yuv420p,fade=t=out:st={secs - 0.4}:d=0.4[v{n}]"); n += 1
            inputs += ["-i", str(body)]
            filt.append(f"[{n}:v]scale={w}:{h},setsar=1,format=yuv420p,fps={fps:g}[v{n}]"); n += 1
            for name, secs in parts_after:
                inputs += ["-loop", "1", "-framerate", f"{fps:g}", "-t", f"{secs}", "-i", str(td / name)]
                filt.append(f"[{n}:v]scale={w}:{h},setsar=1,format=yuv420p,fade=t=in:st=0:d=0.4[v{n}]"); n += 1
            graph = ";".join(filt) + ";" + "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[out]"
            out = td / "carded.mp4"
            r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", graph, "-map", "[out]", "-c:v", "libx264",
                                "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "20", "-movflags", "+faststart", str(out)],
                               capture_output=True, text=True, timeout=600)
            if r.returncode or not out.is_file() or out.stat().st_size < 2000:
                return False
            if keep_raw_in is not None:
                keep_raw_in.mkdir(parents=True, exist_ok=True)
                shutil.copy2(video, keep_raw_in / f"{video.stem}_raw.mp4")
            shutil.copy2(out, video)
        return True
    except Exception:
        return False
