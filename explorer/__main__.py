"""``python -m explorer <scene.blend | project-dir>`` - serve it and open a browser.

    python -m explorer path/to/kitchen.blend
    python -m explorer projects/window_wall_plants_realist_not__89864d

A directory argument means ``<dir>/scene.blend``, which is the Shape convention.
Any other ``.blend`` can be named directly. If the file is missing but a
``scene.py`` sits beside it - the case for anything built before the ``.blend``
became the deliverable - the page offers to build it, or ``--build`` does it up
front.
"""

from __future__ import annotations

import argparse
import secrets
import socket
import sys
import threading
import webbrowser
from pathlib import Path

EXP_ROOT = Path(__file__).resolve().parents[1]
if str(EXP_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP_ROOT))

from explorer.server import Session, serve  # noqa: E402


def _free_port(preferred: int) -> int:
    """``preferred`` if it is free, otherwise whatever the OS hands out."""
    for port in (preferred, 0):
        with socket.socket() as probe:
            try:
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                probe.bind(("127.0.0.1", port))
                return probe.getsockname()[1]
            except OSError:
                continue
    raise OSError("No free loopback port available")


def _resolve(raw: str) -> tuple[Path, Path]:
    """Turn one argument into ``(directory, blend)``.

    Accepts a ``.blend`` at any path, a directory holding ``scene.blend``, or - as
    a convenience inside the Shape repo - a bare slug under ``projects/``.

    The directory is resolved separately and not just inferred for display: frames
    are written to ``<dir>/.explorer/frames`` and a rebuild looks for
    ``<dir>/scene.py``, so it has to be the file's own directory rather than the
    working directory the command happened to be run from.
    """
    given = Path(raw).expanduser()
    for candidate in (given, EXP_ROOT / given, EXP_ROOT / "projects" / raw):
        if candidate.is_file() and candidate.suffix.lower() == ".blend":
            return candidate.parent.resolve(), candidate.resolve()
        if candidate.is_dir():
            return candidate.resolve(), (candidate / "scene.blend").resolve()

    # A .blend that does not exist *yet* is still a usable answer as long as its
    # directory does - that is the build-it-from-scene.py path, and refusing here
    # would mean the only way to reach it is to create an empty file by hand.
    if given.suffix.lower() == ".blend" and given.parent.is_dir():
        return given.parent.resolve(), given.resolve()

    hint = ""
    projects = EXP_ROOT / "projects"
    if projects.is_dir():
        names = sorted(p.name for p in projects.glob("*") if p.is_dir())
        if names:
            hint = f"\n\navailable under {projects}:\n  " + "\n  ".join(names)
    raise SystemExit(f"no such .blend or directory: {raw}{hint}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m explorer",
        description="Walk around a .blend, rendered on demand by Blender itself.",
    )
    parser.add_argument("target", help="a .blend file, or a directory holding scene.blend")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--build", action="store_true",
                        help="run the directory's scene.py first, even if the .blend exists")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)

    project, blend = _resolve(args.target)
    script = project / "scene.py"
    # scene.py writes scene.blend by name, so building cannot produce a file called
    # anything else. Saying so beats building the wrong file and reporting success.
    buildable = blend.name == "scene.blend"

    if args.build and not buildable:
        print(f"--build runs {script.name}, which writes scene.blend, not {blend.name}",
              file=sys.stderr)
        return 1

    if args.build or (not blend.exists() and script.exists() and buildable):
        why = "asked for --build" if args.build else f"no {blend.name} yet"
        print(f"building {blend.name} from {script.name} ({why}); this runs the full scene")
        report = Session(project, blend).build()
        print(f"  {'built' if report['ok'] else 'FAILED'}  {report['bytes']:,} bytes")
        if not report["ok"]:
            print(report["error"] or "(no error reported)")
            print(report["log"][-3000:])
            return 1

    if not blend.exists():
        print(f"{blend} does not exist", file=sys.stderr)
        if script.exists():
            print(f"  {script.name} is there - run again with --build", file=sys.stderr)
        return 1

    port = _free_port(args.port)
    token = secrets.token_urlsafe(24)
    url = f"http://{args.host}:{port}/?token={token}"
    print(f"\n  {blend}  ({blend.stat().st_size:,} bytes)")
    print(f"\n  {url}\n")
    print("  click the frame to capture the mouse, WASD to move, Esc to release")
    print("  the first EEVEE frame pays shader compilation; every one after it is warm\n")

    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    try:
        serve(project, host=args.host, port=port, blend=blend, auth_token=token)
    except KeyboardInterrupt:
        print("\nstopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
