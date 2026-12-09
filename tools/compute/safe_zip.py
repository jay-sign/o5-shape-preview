"""Path-traversal-safe zip packaging and extraction helpers for remote compute jobs."""
from __future__ import annotations

import fnmatch
from pathlib import Path, PurePosixPath
import stat
import zipfile


DEFAULT_EXCLUDES = (
    "__pycache__",
    ".git",
    ".venv",
    "node_modules",
    ".snapshots",
    ".DS_Store",
)


def _should_skip(rel_parts: tuple[str, ...], excludes: tuple[str, ...]) -> bool:
    for part in rel_parts:
        if part.endswith(".pyc"):
            return True
        if any(part == pat or fnmatch.fnmatchcase(part, pat) for pat in excludes):
            return True
    return False


def pack_job_bundle(
    zip_path: Path,
    *,
    files: dict[str, Path] | None = None,
    dirs: dict[str, Path] | None = None,
    bytes_map: dict[str, bytes] | None = None,
    excludes: tuple[str, ...] = DEFAULT_EXCLUDES,
) -> Path:
    """Create a zip archive from explicit archive paths -> disk paths/bytes cleanly."""
    zip_path = Path(zip_path)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arc_name, raw_bytes in (bytes_map or {}).items():
            clean = _clean_arc_name(arc_name)
            zf.writestr(clean, raw_bytes)
        for arc_name, src in (files or {}).items():
            src_path = Path(src)
            if src_path.is_file():
                zf.write(src_path, _clean_arc_name(arc_name))
        for arc_prefix, src_dir in (dirs or {}).items():
            root = Path(src_dir)
            if not root.is_dir():
                continue
            raw_pref = str(arc_prefix or "").strip("/")
            prefix = "" if raw_pref in ("", ".") else _clean_arc_name(raw_pref).rstrip("/")
            for item in sorted(root.rglob("*")):
                if not item.is_file():
                    continue
                rel = item.relative_to(root)
                if _should_skip(rel.parts, excludes):
                    continue
                arc = f"{prefix}/{rel.as_posix()}" if prefix else rel.as_posix()
                zf.write(item, arc)
    return zip_path


def _clean_arc_name(name: str) -> str:
    norm = str(name or "").replace("\\", "/").lstrip("/")
    pure = PurePosixPath(norm)
    if not norm or pure.is_absolute() or ".." in pure.parts:
        raise ValueError(f"Unsafe archive entry path: {name!r}")
    return pure.as_posix()


def unpack_zip_safe(zip_path: Path, dest_dir: Path) -> list[str]:
    """Safely extract zip contents into dest_dir, rejecting path traversal and symlinks."""
    dest_root = Path(dest_dir).resolve()
    dest_root.mkdir(parents=True, exist_ok=True)
    extracted: list[str] = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            # Reject POSIX symlinks (mode 0o120000)
            mode = (info.external_attr >> 16) & 0o170000
            if mode == stat.S_IFLNK:
                continue
            clean = _clean_arc_name(info.filename)
            target = (dest_root / clean).resolve()
            try:
                target.relative_to(dest_root)
            except ValueError as exc:
                raise ValueError(f"Zip entry escapes destination directory: {info.filename!r}") from exc
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target.open("wb") as dst:
                while True:
                    chunk = src.read(65536)
                    if not chunk:
                        break
                    dst.write(chunk)
            extracted.append(clean)
    return extracted


__all__ = ["pack_job_bundle", "unpack_zip_safe"]
