"""Command line for the Stadium Night study.

    python -m cityflow.stadium_night --demo
    python -m cityflow.stadium_night --query "Sawai Mansingh Stadium, Jaipur" --stress

The second form needs a network connection to OpenStreetMap, so run it on your own machine. Output: one HTML file."""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from .event import make_stadium_district, run_event, run_stress, PLANS
from .stadium_page import build_stadium_page


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="cityflow.stadium_night", description=__doc__.split("\n\n")[0])
    ap.add_argument("--demo", action="store_true", help="use the built-in invented district (no network)")
    ap.add_argument("--query", help='place to look up, e.g. "Sawai Mansingh Stadium, Jaipur"')
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--radius", type=float, default=1700.0, help="metres of city around the stadium (default 1700)")
    ap.add_argument("--name", help="display name of the stadium")
    ap.add_argument("--attendance", type=int, help="people in the stadium (default: 85%% of capacity)")
    ap.add_argument("--capacity", type=int)
    ap.add_argument("--plans", nargs="*", default=None, choices=list(PLANS), help="plans to compare (default: all)")
    ap.add_argument("--duration", type=float, default=4200.0, help="simulated seconds, including the 240 s warm-up")
    ap.add_argument("--stress", action="store_true", help="also re-run every plan under five bad-night variants (adds several minutes)")
    ap.add_argument("--out", default="stadium_night.html")
    a = ap.parse_args(argv)
    say = lambda m: print(f"  {m}", flush=True)
    t0 = time.time()
    if a.demo or not (a.query or a.lat is not None):
        city = make_stadium_district()
        if a.attendance:
            from .event import stadium_of, set_stadium
            st = stadium_of(city)
            st.attendance = a.attendance
            set_stadium(city, st)
    else:
        from .site import fetch_site
        print("Loading the place…")
        city = fetch_site(a.query, a.lat, a.lon, a.radius, a.name, a.attendance, a.capacity, progress=say)
    print("Simulating the plans…")
    study = run_event(city, plans=a.plans, duration=a.duration, progress=say)
    if a.stress:
        print("Stress-testing…")
        run_stress(study, plans=a.plans, progress=say)
    print("Writing the page…")
    out = build_stadium_page(study, Path(a.out))
    print(f"Done in {time.time() - t0:.0f} s: {out}  ({out.stat().st_size / 1e6:.1f} MB). Open it in a browser.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
