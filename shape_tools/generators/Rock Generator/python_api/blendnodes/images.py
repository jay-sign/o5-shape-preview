"""Rebuild image datablocks for a generated package.

Node graphs reference images by datablock name, and ``runtime.resolve_ref``
looks them up in ``bpy.data.images``. If nothing has created them the reference
resolves to None and the node silently loses its texture — which is how an
otherwise-perfect rebuild ends up rendering flat grey.

``tools/export_images.py`` writes the pixel data next to the generated package
(lifting it out of the .blend's packed blocks, so the original F:\\ or D:\\ paths
are irrelevant). This module loads it back.

Images that were neither packed nor still present on disk cannot be recovered
from the .blend at all; those are created as visibly-magenta placeholders of the
right size and recorded in the report, because a loud placeholder is easier to
diagnose than a missing reference.
"""

import os

import bpy


def build_images(specs, base_dir, report=None, reuse=True):
    """Create/load every image in ``specs``. Returns {name: bpy.types.Image}.

    base_dir
        Directory holding the exported pixel files, i.e. the ``images``
        subdirectory of the generated package.
    """
    out = {}
    for spec in specs:
        name = spec["name"]

        if reuse and name in bpy.data.images:
            out[name] = bpy.data.images[name]
            continue

        source = spec.get("source", "FILE")
        if source in ("VIEWER",):
            # Render Result / Viewer Node are render-time artifacts, not assets.
            if report is not None:
                report.notes.append(f"image {name!r}: VIEWER source, not rebuilt")
            continue

        img = _load(spec, base_dir, report)
        if img is None:
            continue

        # Load names the datablock after the file; force the original name so
        # that reference-by-name resolution finds it.
        if img.name != name:
            existing = bpy.data.images.get(name)
            if existing is not None and existing is not img:
                bpy.data.images.remove(existing)
            img.name = name

        _apply_settings(img, spec, report)
        out[name] = img
    return out


def _load(spec, base_dir, report):
    """Load from the exported sidecar, else the recorded path, else placeholder."""
    name = spec["name"]

    rel = spec.get("file")
    if rel:
        path = os.path.join(base_dir, rel)
        if os.path.isfile(path):
            try:
                return bpy.data.images.load(path, check_existing=False)
            except RuntimeError as exc:
                if report is not None:
                    report.notes.append(f"image {name!r}: load failed ({exc})")

    # No sidecar: the image was not packed. Its original absolute path is the
    # only lead, and on another machine it usually will not exist.
    orig = spec.get("filepath") or ""
    if orig:
        resolved = bpy.path.abspath(orig)
        if os.path.isfile(resolved):
            try:
                return bpy.data.images.load(resolved, check_existing=False)
            except RuntimeError:
                pass
        if report is not None:
            report.missing_refs.append(
                f"image {name!r}: not packed in source .blend and "
                f"{orig!r} does not exist here")

    return _placeholder(spec, report)


def _placeholder(spec, report):
    """A magenta stand-in, so the failure is visible rather than silent."""
    name = spec["name"]
    w, h = (spec.get("size") or [1024, 1024])[:2] or [1024, 1024]
    img = bpy.data.images.new(name, width=max(int(w), 1), height=max(int(h), 1),
                              alpha=True, float_buffer=False)
    img.generated_color = (1.0, 0.0, 1.0, 1.0)
    if report is not None:
        report.notes.append(
            f"image {name!r}: unrecoverable, magenta placeholder "
            f"{img.size[0]}x{img.size[1]}")
    return img


def _apply_settings(img, spec, report):
    """Restore colour management and the handful of settings that affect looks.

    Colorspace matters as much as the pixels: a normal map read as sRGB is
    wrong in a way that is easy to miss and hard to trace.
    """
    cs = spec.get("colorspace")
    if cs:
        try:
            img.colorspace_settings.name = cs
        except TypeError:
            if report is not None:
                report.notes.append(
                    f"image {img.name!r}: colorspace {cs!r} unavailable in "
                    f"this build, left at {img.colorspace_settings.name!r}")
    for attr in ("alpha_mode", "use_half_precision"):
        if spec.get(attr) is not None:
            try:
                setattr(img, attr, spec[attr])
            except (AttributeError, TypeError):
                pass
