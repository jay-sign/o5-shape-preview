"""A tiny synthesised score so videos are not silent: slow pad chords, a soft pulse, light reverb. Pure numpy."""
from __future__ import annotations

import wave

import numpy as np

SR = 32000
_CHORDS = [(220.00, 261.63, 329.63, 392.00), (196.00, 246.94, 293.66, 392.00), (174.61, 220.00, 261.63, 329.63), (196.00, 246.94, 293.66, 369.99)]


def score(seconds: float, seed: int = 3, path: str | None = None, level: float = 0.5) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    seg = 8.0
    for k in range(int(seconds / seg) + 2):
        c = _CHORDS[k % len(_CHORDS)]
        s0 = int(k * seg * SR)
        if s0 >= n:
            break
        L = int((seg + 2.5) * SR)
        tt = np.arange(L) / SR
        env = np.minimum(1, tt / 2.5) * np.minimum(1, (seg + 2.5 - tt) / 2.5)
        ch = np.zeros(L)
        for f in c:
            for det in (-0.4, 0.0, 0.5):
                ch += np.sin(2 * np.pi * (f + det) * tt + rng.uniform(0, 6)) * 0.12
            ch += np.sin(2 * np.pi * f * 2 * tt) * 0.03
        e = min(L, n - s0)
        out[s0:s0 + e] += (ch * env)[:e]
    # soft bells on a pentatonic scale
    pent = [440.0, 493.88, 587.33, 659.25, 783.99, 880.0]
    for b in np.arange(3.0, seconds - 2, 2.0):
        f = pent[int(rng.integers(len(pent)))]
        s0 = int(b * SR)
        L = int(2.6 * SR)
        tt = np.arange(L) / SR
        bell = (np.sin(2 * np.pi * f * tt) + .35 * np.sin(2 * np.pi * f * 2.76 * tt)) * np.exp(-tt * 2.2) * 0.07
        e = min(L, n - s0)
        out[s0:s0 + e] += bell[:e]
    # reverb: a few decaying echoes
    rv = np.zeros_like(out)
    for d, g in ((0.11, .35), (0.23, .28), (0.37, .2), (0.61, .14)):
        k = int(d * SR)
        rv[k:] += out[:-k] * g
    out = out + rv
    out *= level / max(1e-9, np.abs(out).max())
    fade = int(1.5 * SR)
    out[:fade] *= np.linspace(0, 1, fade)
    out[-fade:] *= np.linspace(1, 0, fade)
    if path:
        with wave.open(path, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes((out * 32000).astype(np.int16).tobytes())
    return out


def add_score(video: str, out: str, seed: int = 3) -> str:
    """Mux the synthesised score under a silent video (needs ffmpeg and ffprobe)."""
    import os
    import shutil
    import subprocess
    import tempfile
    ffmpeg_exe = shutil.which("ffmpeg")
    if not ffmpeg_exe:
        try:
            import imageio_ffmpeg
            ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            ffmpeg_exe = "ffmpeg"
    ffprobe_exe = shutil.which("ffprobe") or "ffprobe"
    try:
        dur = float(subprocess.check_output([ffprobe_exe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video]).decode().strip())
    except Exception:
        dur = 10.0
    wav = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
    score(dur + 0.2, seed=seed, path=wav)
    subprocess.run([ffmpeg_exe, "-y", "-loglevel", "error", "-i", video, "-i", wav, "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", out], check=True)
    os.unlink(wav)
    return out
