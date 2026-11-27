"""Media tools: contact sheets, before/after panels, slideshow video, and frame sampling of a video so a model that cannot watch video can still see it."""
from __future__ import annotations
import json, re, subprocess
import numpy as np
from . import design as dz, fonts
from ._core import ToolCollection, ToolResponse, Workspace, err, parse_json

IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def _safe_existing(ws, rel: str):
    """Resolve an existing file in the workspace, checking artifacts/<rel> for bare workflow deliverable names."""
    return ws.existing(rel)


def _open(ws, rel):
    from PIL import Image
    p = _safe_existing(ws, rel)
    if not p.is_file() or p.suffix.lower() not in IMG_EXT: raise FileNotFoundError(rel)
    return Image.open(p).convert("RGB")


def video_info(path) -> dict:
    """Duration, size, fps and audio presence from the ffmpeg banner (no ffprobe needed)."""
    import imageio_ffmpeg
    r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-i", str(path)], capture_output=True, text=True, timeout=60); s = r.stderr
    d = re.search(r"Duration: (\d+):(\d+):([\d.]+)", s); v = re.search(r"Video: .*?, (\d{2,5})x(\d{2,5})", s); f = re.search(r"([\d.]+) fps", s)
    return dict(duration_s=(int(d[1]) * 3600 + int(d[2]) * 60 + float(d[3])) if d else None, width=int(v[1]) if v else None, height=int(v[2]) if v else None,
                fps=float(f[1]) if f else None, has_audio="Audio:" in s, has_video="Video:" in s)


def read_frames(path, times, size=None):
    """Decode the frames nearest the requested times. Reads sequentially; fine for clips of a few minutes."""
    import imageio_ffmpeg
    info = video_info(path); fps = info["fps"] or 25.0; want = sorted({max(0, int(round(t * fps))) for t in times}); got = {}
    gen = imageio_ffmpeg.read_frames(str(path)); meta = next(gen); W, H = meta["size"]; k = 0; last = None
    for buf in gen:
        last = buf
        if k in want: got[k] = np.frombuffer(buf, np.uint8).reshape(H, W, 3).copy()
        k += 1
        if k > want[-1] and len(got) == len(want): break
    gen.close()
    if last is not None:
        for w in want:
            if w not in got: got[w] = np.frombuffer(last, np.uint8).reshape(H, W, 3).copy()
    return [(i / fps, got[i]) for i in want], info


def build(root) -> ToolCollection:
    ws = root if isinstance(root, Workspace) else Workspace(root); tc = ToolCollection()

    @tc
    def make_contact_sheet(path: str, image_paths_json: str, columns: int = 4, labels_json: str = "", tile_width: int = 480, theme: str = "ink") -> ToolResponse:
        """Arrange several images in a labelled grid so they can be compared at a glance. Use it to review many outputs in one look.

        Args:
            path: Output PNG path inside the workspace.
            image_paths_json: JSON list of image paths inside the workspace (2 to 48 images).
            columns: Number of columns, 1 to 8.
            labels_json: Optional JSON list of captions, one per image.
            tile_width: Width in pixels of each tile (160 to 960).
            theme: Theme for the sheet background and captions. Defaults to ink so frames read well against the dark.
        """
        from PIL import Image, ImageDraw
        try: out = ws.out(path, ".png")
        except ValueError as e: return err("bad_path", str(e))
        paths, e = parse_json(image_paths_json, "image_paths_json")
        if e: return e
        if not isinstance(paths, list) or not 2 <= len(paths) <= 48: return err("bad_count", "give between 2 and 48 image paths")
        if not 1 <= columns <= 8 or not 160 <= tile_width <= 960: return err("bad_option", "columns 1-8, tile_width 160-960")
        labels = []
        if labels_json:
            labels, e = parse_json(labels_json, "labels_json")
            if e: return e
            if len(labels) != len(paths): return err("bad_labels", "labels must match the number of images")
        try: ims = [_open(ws, p) for p in paths]
        except (FileNotFoundError, ValueError) as e: return err("image_not_found", f"cannot open image: {e}")
        try: dd = dz.resolve(ws, theme)
        except ValueError as e: return err("bad_option", str(e))
        th = int(max(im.height * tile_width / im.width for im in ims)); pad = 14; cap = 34 if labels else 0; rows = (len(ims) + columns - 1) // columns; rad = max(8, tile_width // 28)
        sheet = Image.new("RGB", (columns * (tile_width + pad) + pad, rows * (th + cap + pad) + pad), dd.c("canvas")); d = ImageDraw.Draw(sheet); font = fonts.pil(dd.font("text"), 500, 18)
        for i, im in enumerate(ims):
            h = int(im.height * tile_width / im.width); x = pad + (i % columns) * (tile_width + pad); y = pad + (i // columns) * (th + cap + pad)
            tile = im.resize((tile_width, h)); m = Image.new("L", tile.size, 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, tile.width - 1, tile.height - 1], rad, fill=255); sheet.paste(tile, (x, y + cap), m)
            if labels: d.text((x + 4, y + 6), str(labels[i])[:60], fill=dd.c("muted"), font=font)
        sheet.save(out)
        return ToolResponse(output=dict(ok=True, path=ws.rel(out), images=len(ims), size=list(sheet.size)), files=[str(out)])

    @tc
    def make_before_after(path: str, before_path: str, after_path: str, before_label: str = "Before", after_label: str = "After", title: str = "", theme: str = "fog", style_json: str = "") -> ToolResponse:
        """Place two images side by side as rounded cards with quiet labels, for example the baseline design next to the optimised one.

        Args:
            path: Output PNG path inside the workspace.
            before_path: Image for the left side.
            after_path: Image for the right side.
            before_label: Caption for the left image.
            after_label: Caption for the right image (set in the accent colour).
            title: Optional headline above both images, ideally a sentence that states the difference.
            theme: Built-in theme (fog, ink, moss, petal) or a saved custom theme.
            style_json: Optional one-off token overrides, for example {"accent": "#E5484D", "radius_scale": 1.4}.
        """
        from PIL import Image, ImageDraw
        try: out = ws.out(path, ".png"); a = _open(ws, before_path); b = _open(ws, after_path); d = dz.resolve(ws, theme, style_json)
        except (FileNotFoundError, ValueError) as e: return err("bad_input", str(e))
        h = min(a.height, b.height, 900); a = a.resize((int(a.width * h / a.height), h)); b = b.resize((int(b.width * h / b.height), h))
        pad = 40; top = 150 if title else 96; W = a.width + b.width + pad * 3; H = h + top + pad
        S = 2; sheet = Image.new("RGB", (W * S, H * S), d.c("canvas")); dr = ImageDraw.Draw(sheet)
        rad = int(min(d.r("lg"), 40) * S)
        def put(im, x):
            im = im.resize((im.width * S, im.height * S)); m = Image.new("L", im.size, 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, im.width - 1, im.height - 1], rad, fill=255); sheet.paste(im, (x * S, top * S), m)
        f1 = fonts.pil(d.font("display"), d.pairing["display_weight"], 44 * S); f2 = fonts.pil(d.font("text"), 500, 26 * S)
        if title: dr.text((pad * S, 36 * S), title, fill=d.c("ink"), font=f1)
        dr.text((pad * S, (top - 46) * S), before_label, fill=d.c("muted"), font=f2); dr.text(((a.width + pad * 2) * S, (top - 46) * S), after_label, fill=d.c("accent"), font=f2)
        put(a, pad); put(b, a.width + pad * 2); sheet.resize((W, H), Image.LANCZOS).save(out)
        return ToolResponse(output=dict(ok=True, path=ws.rel(out)), files=[str(out)])

    @tc
    def make_video_from_images(path: str, image_paths_json: str, seconds_per_image: float = 2.0, fps: int = 24) -> dict:
        """Turn an ordered list of still slides into an mp4 SLIDESHOW (holds each image 0.2-30s, no audio).
        NEVER use this for animation or simulation frame sequences — use make_video_from_frames instead.

        Args:
            path: Output .mp4 path inside the workspace.
            image_paths_json: JSON list of image paths inside the workspace (1 to 200).
            seconds_per_image: How long each slide stays on screen, 0.2 to 30.
            fps: Frames per second, 10 to 60.
        """
        import imageio_ffmpeg
        try: out = ws.out(path, ".mp4")
        except ValueError as e: return err("bad_path", str(e))
        paths, e = parse_json(image_paths_json, "image_paths_json")
        if e: return e
        if not isinstance(paths, list) or not 1 <= len(paths) <= 200: return err("bad_count", "give between 1 and 200 image paths")
        if not 0.2 <= seconds_per_image <= 30 or not 10 <= fps <= 60: return err("bad_option", "seconds_per_image 0.2-30, fps 10-60")
        try: ims = [_open(ws, p) for p in paths]
        except (FileNotFoundError, ValueError) as e: return err("image_not_found", f"cannot open image: {e}")
        W, H = (ims[0].width // 2) * 2, (ims[0].height // 2) * 2
        if W * H > 3840 * 2160: return err("too_large", "first image exceeds 4K; resize it first")
        w = imageio_ffmpeg.write_frames(str(out), (W, H), fps=fps, quality=7, macro_block_size=1); w.send(None); n = max(1, int(round(seconds_per_image * fps)))
        for im in ims:
            fr = np.ascontiguousarray(np.array(im.resize((W, H))))
            for _ in range(n): w.send(fr)
        w.close(); info = video_info(out)
        return dict(ok=True, path=ws.rel(out), duration_s=info["duration_s"], size=[W, H])

    @tc
    def make_video_from_frames(path: str, image_paths_json: str, fps: int = 24) -> dict:
        """Encode an ordered sequence of rendered frames into a smooth H.264 .mp4 video (1 image = 1 video frame, no slideshow hold).
        Use this instead of make_video_from_images whenever assembling simulation, rollout, or animation frames.

        Args:
            path: Output .mp4 path inside the workspace.
            image_paths_json: JSON list of frame image paths inside the workspace (2 to 2000).
            fps: Playback frame rate, 10 to 60 (default 24).
        """
        import imageio_ffmpeg
        try: out = ws.out(path, ".mp4")
        except ValueError as e: return err("bad_path", str(e))
        paths, e = parse_json(image_paths_json, "image_paths_json")
        if e: return e
        if not isinstance(paths, list) or not 2 <= len(paths) <= 2000: return err("bad_count", "give between 2 and 2000 frame paths")
        if not 10 <= fps <= 60: return err("bad_option", "fps 10-60")
        try: first = _open(ws, paths[0])
        except (FileNotFoundError, ValueError) as e: return err("image_not_found", f"cannot open frame: {e}")
        W, H = (first.width // 2) * 2, (first.height // 2) * 2
        if W <= 0 or H <= 0 or W * H > 3840 * 2160: return err("too_large", "invalid or >4K frame dimensions")
        w = imageio_ffmpeg.write_frames(str(out), (W, H), fps=fps, quality=8, macro_block_size=1, output_params=["-movflags", "+faststart"])
        w.send(None)
        try:
            for idx, p in enumerate(paths):
                im = first if idx == 0 else _open(ws, p)
                if im.size != (W, H):
                    im = im.resize((W, H))
                w.send(np.ascontiguousarray(np.array(im)))
        except (FileNotFoundError, ValueError) as e:
            w.close()
            return err("image_not_found", f"cannot open frame: {e}")
        w.close()
        info = video_info(out)
        return dict(ok=True, path=ws.rel(out), duration_s=info["duration_s"], frames=len(paths), fps=fps, size=[W, H])

    @tc
    def sample_video_frames(path: str, count: int = 8, sheet_path: str = "") -> ToolResponse:
        """Look inside a video or animated GIF: returns its facts (duration, size, fps, cadence/motion check) and a contact sheet of evenly spaced frames.
        Use it to verify smooth motion and start-to-end completion before delivering any video.

        Args:
            path: Video or GIF file inside the workspace (mp4, mov, webm, mkv, gif).
            count: Number of frames to sample, 2 to 24.
            sheet_path: Optional output PNG path for the sheet. Defaults to <video>_frames.png.
        """
        from PIL import Image, ImageDraw
        try: src = _safe_existing(ws, path)
        except ValueError as e: return err("bad_path", str(e))
        ext = src.suffix.lower()
        if not src.is_file() or ext not in (".mp4", ".mov", ".webm", ".mkv", ".gif"): return err("not_a_video", "path must be an existing mp4, mov, webm, mkv or gif file")
        if not 2 <= count <= 24: return err("bad_option", "count must be 2 to 24")
        if ext == ".gif":
            try:
                im = Image.open(src); n_frames = max(1, getattr(im, "n_frames", 1))
                dur_ms = im.info.get("duration") or 50
                dur = round(n_frames * dur_ms / 1000.0, 2)
                info = dict(duration_s=dur, width=im.width, height=im.height, fps=round(1000.0 / max(1, dur_ms), 1), has_audio=False, has_video=True)
                pick = sorted({int(i) for i in np.linspace(0, n_frames - 1, min(count, n_frames))})
                frames = []
                for idx in pick:
                    im.seek(idx); frames.append((round(idx * dur_ms / 1000.0, 2), np.array(im.convert("RGB"))))
            except Exception as e:
                return err("unreadable_video", str(e)[:200])
        else:
            try: info = video_info(src)
            except Exception as e: return err("unreadable_video", str(e)[:200])
            if not info["has_video"] or not info["duration_s"]: return err("unreadable_video", "no decodable video stream")
            dur = info["duration_s"]
            times = list(np.linspace(0, max(dur - 1.0 / (info["fps"] or 25), 0), count)); frames, _ = read_frames(src, times)
        default_sheet = ws.rel(src.with_suffix("")) + "_frames.png"
        if not sheet_path and getattr(ws, "_explicit_root", None) is None:
            try:
                from tools.tool_scope import tool_scope
                if tool_scope.temp_dir is not None:
                    default_sheet = f"temp/{src.stem}_frames.png"
            except Exception:
                pass
        out = ws.out(sheet_path or default_sheet, ".png")
        lum = np.array([f.mean() for _, f in frames]); diffs = np.array([np.abs(frames[i + 1][1].astype(np.int16) - frames[i][1].astype(np.int16)).mean() for i in range(len(frames) - 1)])
        issues = []
        if (lum < 12).mean() > 0.3: issues.append("more than 30 percent of sampled frames are near-black")
        if len(diffs) and diffs.mean() < 0.3: issues.append("sampled frames barely change: the video may be frozen or static")
        if len(diffs) and dur >= 6.0 and (diffs < 0.05).mean() >= 0.4:
            issues.append("many identical consecutive sampled frames (looks like a slow slideshow hold — encode full frame sequence with make_video_from_frames)")
        if not info["has_audio"]: issues.append("no audio track")
        if dur < 2: issues.append("shorter than 2 seconds")
        tw = 420; th = int(frames[0][1].shape[0] * tw / frames[0][1].shape[1]); cols = 4; rows = (len(frames) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * tw, rows * th), (20, 20, 20)); d = ImageDraw.Draw(sheet)
        for i, (tt, fr) in enumerate(frames):
            sheet.paste(Image.fromarray(fr).resize((tw, th)), ((i % cols) * tw, (i // cols) * th)); d.text(((i % cols) * tw + 6, (i // cols) * th + 4), f"{tt:.1f}s", fill=(255, 255, 255))
        sheet.save(out)
        return ToolResponse(output=dict(ok=True, sheet=ws.rel(out), **info, mean_motion=float(diffs.mean()) if len(diffs) else 0.0, issues=issues), files=[str(out)])

    return tc
