"""Cheap quality check for a robot course result (runs in milliseconds, before any render)."""
from __future__ import annotations


def check_course(res: dict) -> dict:
    issues, notes = [], []
    frames = res["trajectory"]["manifest"]["frames"]
    fps = res["trajectory"]["manifest"]["fps"]
    if res.get("fell_at") is not None:
        issues.append(f"the robot fell at {res['fell_at']:.1f} s (try speed 0.8, or a gentler course)")
    if not res.get("finished") and res.get("fell_at") is None:
        issues.append("time ran out before the last gate (raise seconds or speed)")
    if frames / fps < 4:
        issues.append("the clip is under 4 s")
    notes.append(f"{res['distance']:.1f} m, progress {res.get('progress', 0):.1f} gates")
    return {"ok": not issues, "issues": issues, "notes": notes}
