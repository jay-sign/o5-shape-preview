"""Launcher that runs an experiment script with a write/spawn/network guard.

Usage (internal): ``python script_guard.py <script.py> [args...]`` with
  O5_WRITE_ROOTS  os.pathsep-joined directories the script may write in
  O5_DENY_ROOTS   os.pathsep-joined directories inside those that stay read-only (the pinned world)

A ``sys.addaudithook`` hook refuses file writes, deletes, renames, permission changes and links
outside the allowed roots, and refuses spawning processes and network access. Reads are unrestricted except for
credential stores and key files. Worker commands may start helper programs, but never shells or file/network utilities.
This stops accidents and sloppy generated code from touching the project, other experiments or the
system. It is not a hostile-code sandbox (ctypes and native extensions can bypass audit hooks).
"""
from __future__ import annotations

import os
import runpy
import sys

def _canonical(path) -> str:
    # Some Windows filesystem providers return unresolved '..' segments from
    # realpath. Collapse them before checking containment, and compare case
    # consistently with the underlying Windows filesystem.
    return os.path.normcase(os.path.normpath(os.path.realpath(os.fsdecode(path))))


_roots = [_canonical(p) for p in os.environ.get("O5_WRITE_ROOTS", "").split(os.pathsep) if p]
_deny = [_canonical(p) for p in os.environ.get("O5_DENY_ROOTS", "").split(os.pathsep) if p]
_SECRET_PARTS = {".credentials", "credentials", ".ssh", ".aws", ".gnupg"}
_SECRET_FILES = {"ai_config.json", "compute_config.json", "projects_registry.json", "credentials_data.json"}
_NO_SPAWN = {"sh", "bash", "zsh", "dash", "fish", "ksh", "csh", "tcsh", "cmd", "cmd.exe", "powershell", "powershell.exe", "pwsh",
             "rm", "rmdir", "del", "mv", "cp", "chmod", "chown", "curl", "wget", "ssh", "scp", "nc", "ncat", "sudo"}
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC


def _under(path: str, root: str) -> bool:
    return path == root or path.startswith(root + os.sep)


def _check(target, action: str) -> None:
    if isinstance(target, int) or target is None:
        return
    if os.fsdecode(target) == os.devnull:
        return
    try:
        real = _canonical(target)
    except (TypeError, ValueError):
        return
    if any(_under(real, d) for d in _deny):
        raise PermissionError(f"[o5-guard] {action} denied: {real} is the pinned world (read-only). Put changes under overlays/.")
    if not any(_under(real, r) for r in _roots):
        raise PermissionError(f"[o5-guard] {action} denied: {real} is outside this experiment. Write inside the experiment folder or temp/.")


# read-only system queries that library loaders make; nothing else may start a process
_HARMLESS_PROBES = {"ldconfig", "uname", "getconf", "ldd", "lsb_release"}


def _first_cmd(args: tuple) -> str:
    argv = args[1] if len(args) > 1 else None
    if len(args) > 0 and args[0] is not None:
        return str(args[0])
    if isinstance(argv, (list, tuple)) and argv:
        return str(argv[0] or "")
    if isinstance(argv, str) and argv.strip():
        import shlex
        try:
            parts = shlex.split(argv, posix=False)
            if parts:
                return parts[0].strip('"').strip("'")
        except ValueError:
            return argv.strip().split()[0].strip('"').strip("'")
    return ""


def _is_library_probe(args: tuple) -> bool:
    argv = args[1] if len(args) > 1 and isinstance(args[1], (list, tuple)) else []
    cmd0 = _first_cmd(args)
    if os.path.basename(cmd0) in _HARMLESS_PROBES:
        return True
    # Allow bundled imageio_ffmpeg executable resolved explicitly by script_runner
    allowed_ffmpeg = os.environ.get("O5_FFMPEG_EXE")
    if allowed_ffmpeg and cmd0:
        try:
            if os.path.realpath(cmd0) == os.path.realpath(allowed_ffmpeg):
                return True
        except (TypeError, ValueError, OSError):
            pass
    # glfw checks the version of the shared library it found by running the interpreter on a fixed snippet
    return len(argv) == 3 and argv[1] == "-c" and "glfwGetVersion" in str(argv[2]) and "ctypes.CDLL(filename)" in str(argv[2])


def _is_secret(path) -> bool:
    if isinstance(path, int) or path is None:
        return False
    try:
        real = os.path.realpath(os.fsdecode(path))
    except (TypeError, ValueError):
        return False
    low = [p.lower() for p in real.replace("\\", "/").split("/")]
    name = low[-1] if low else ""
    return (
        bool(set(low) & _SECRET_PARTS)
        or name in _SECRET_FILES
        or name.startswith(".env")
        or name.endswith((".pem", ".key", ".p12", ".pfx"))
    )


def _hook(event: str, args: tuple) -> None:
    if event == "open":
        path, mode, flags = args[0], args[1], args[2]
        if _is_secret(path):
            raise PermissionError("[o5-guard] credentials and key files cannot be opened from a script.")
        writing = bool(flags & _WRITE_FLAGS) if isinstance(flags, int) else any(c in str(mode or "") for c in "wax+")
        if writing:
            _check(path, "write")
    elif event in ("os.remove", "os.rmdir", "os.mkdir", "os.chmod", "os.chown", "os.truncate", "os.utime", "os.mkfifo", "shutil.rmtree"):
        _check(args[0], event.split(".")[-1])
    elif event in ("os.rename", "os.symlink", "os.link", "shutil.copyfile", "shutil.move", "shutil.copytree"):
        if event in ("os.rename", "shutil.move"):
            _check(args[0], "move from")
        _check(args[1], "write")
    elif os.environ.get("O5_ALLOW_SPAWN") == "1" and event in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork", "os.forkpty"):
        # worker commands may start helper programs (ffmpeg, blender) and worker processes of their own interpreter;
        # a shell string, file/network utility, or inline python -c would step around the write confinement above.
        cmd0 = _first_cmd(args)
        base = os.path.basename(cmd0).lower()
        if event == "os.system" or base in _NO_SPAWN:
            raise PermissionError("[o5-guard] shells and file or network utilities cannot be started from a script. Call the library or program directly.")
        if event == "subprocess.Popen" and not _is_library_probe(args):
            argv = args[1] if len(args) > 1 and isinstance(args[1], (list, tuple)) else []
            is_py = (
                base in ("python", "python.exe", "python3", "python3.exe", "py", "py.exe")
                or base.startswith("python3.")
                or (cmd0 and os.path.realpath(cmd0) == os.path.realpath(sys.executable))
            )
            if is_py and any(str(a) == "-c" or str(a).startswith("-c") or str(a) == "-" for a in argv[1:3]):
                raise PermissionError("[o5-guard] inline Python subprocesses (-c/stdin) are not allowed from a guarded script.")
        return
    elif event == "subprocess.Popen" and _is_library_probe(args):
        return    # library loaders (ctypes.util.find_library, glfw's version check; both run when importing mujoco on Linux)
    elif event in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork", "os.forkpty"):
        raise PermissionError(f"[o5-guard] starting processes is not allowed in run_script ({event}). Use the dedicated workflows for rendering and heavy compute.")
    elif event in ("socket.connect", "socket.getaddrinfo", "socket.bind"):
        raise PermissionError("[o5-guard] network access is not allowed in run_script. Fetch data with the web tools before the script runs and read it from a file.")


_INSTALLED = False


def install_guard(write_roots: list[str] | tuple[str, ...], deny_roots: list[str] | tuple[str, ...] = ()) -> None:
    """Install the write/spawn/network audit hook in-process for worker sandboxes."""
    global _roots, _deny, _INSTALLED
    _roots = [_canonical(str(p)) for p in write_roots if p]
    _deny = [_canonical(str(p)) for p in deny_roots if p]
    if not _INSTALLED:
        _INSTALLED = True
        sys.addaudithook(_hook)


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("usage: script_guard.py <script.py> [args...]")
    script = os.path.abspath(sys.argv[1])
    sys.argv = [script, *sys.argv[2:]]
    if os.environ.get("O5_NO_SCRIPT_PATH") != "1":      # internal launchers must not shadow packages (kernel/mujoco.py vs mujoco)
        sys.path.insert(0, os.path.dirname(script))
    install_guard(_roots, _deny)
    runpy.run_path(script, run_name="__main__")


if __name__ == "__main__":
    main()
