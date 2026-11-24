# UI check (no Electron needed)

Runs the **real renderer** (`out/renderer`, from `npm run build`) against the **real Python backend** (`server.py`) in a headless
browser. `harness.cjs` plays Electron's main process (the `window.api` bridge); `scenario.cjs` is a tour that seeds a project and
takes screenshots. Model replies and Blender are not involved; `media://` thumbnails only exist in Electron, so images show as icons here.

```bash
npm run build
PLAYWRIGHT_PATH=/path/to/node_modules/playwright node scripts/ui-check/harness.cjs scripts/ui-check/scenario.cjs
# screenshots go to $UI_SHOTS (default /tmp/uitest); the harness prints page errors and backend stderr
```
