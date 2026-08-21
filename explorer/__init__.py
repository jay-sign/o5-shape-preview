"""Walk around a saved ``scene.blend``, rendered on demand by Blender itself.

The browser is a viewport and nothing more: it captures pointer-lock mouse-look
and WASD, sends a camera pose, and displays the frame that comes back. Every
pixel is rendered by ``bpy`` - there is no rasterised proxy, no glTF, and nothing
approximating the materials.

Run it against a project directory::

    ../../.venv/Scripts/python.exe -m explorer projects/<slug>

Three processes, because ``bpy`` is a process-global singleton and
``bpy.ops.render.render()`` blocks:

* :mod:`explorer.web` in the browser - input, the progressive ladder, display.
* :mod:`explorer.server` - Flask, one worker per session, latest-wins coalescing.
* :mod:`explorer.worker` - one long-lived ``bpy`` process with the file open and
  **warm**. Warmth is the whole game: the first EEVEE frame costs ~6.7 s in
  shader compilation and every frame after it costs ~0.55 s, so a
  process-per-frame design would be twelve times slower forever.

:mod:`explorer.protocol` and :mod:`explorer.camera` are ``bpy``-free and shared.
"""

from __future__ import annotations

__all__ = ["camera", "protocol", "server", "worker"]
