# o5 Shape: handover

Read this first, then `design.md` (the vision) and `README.md` (the tool list). Branch `feat/lab-workflows`, repo `jay-sign/o5-shape-preview`. Last full test run: 249 passed (about 3.5 minutes).

## 1. What this is

A desktop app (Electron + React) with a Python backend. The user works in a **project** that owns a reusable **world**. In that world they run **experiments**. A **main agent** talks to the user and starts **workflows**. Results come back as videos, charts, data, a report and a slide deck.

```
Electron/React (src/renderer) <-- JSON-RPC over stdin/stdout --> server.py (backend)
                                                                      |
                                              workflows/main_agent.py (the chat agent + its tools)
                                                |-- run_experiment: Designer -> frozen contract -> Worker -> Reviewer
                                                |-- kit workflows: each runs its own agent (workflows/_kit_agent.py)
                                                `-- fixed workflows: seismic, flood, ballistics, traffic, ...
```

## 2. Decisions the owner has made (do not re-litigate)

- **Kits are not standalone functions.** A kit (`kits/<name>/`: PLAYBOOK.md, references/, typed code, a quality check) is the equipment of a workflow. Every kit workflow runs **its own agent**: the main agent calls it with a `brief`; the agent reads the playbook and references, runs a draft, looks, adjusts, runs the final.
- **Six overlapping legacy workflows were retired** (drop_impact, domino_cascade, creature_evolution, society_simulation, origin_of_life, outbreak_response). Do not bring them back; their kit-based replacements are impact_damage, chain_reaction, creature_morphology, society_rules, origin_complexity, city_outbreak.
- **The world is optional and not rigid.** We generate one when the user has none; the user may bring their own (`import_world`: .xml, .blend, .glb, .png, .svg) or their own robot (`references/humanoid_body.xml`).
- **Worlds are not "just XML".** A world exists in several forms (mjcf, blender, gltf, raster2d, svg2d) described by `world.json`. Never assume `world.xml`; ask `kernel/world_forms.py`.
- **Every experiment and demo works on its own copy of the world.** The project world is changed only by `promote_world` with the user's confirmation. A test enforces this for the demos.
- **Credentials and OAuth client IDs: do not touch.** The auth code (`ai/auth/`) and the Cloudflare gateway (`server/`) work for the owner as they are.
- **Working style the owner asked for:** do the work yourself (no sub-agents), say yes and find a way, never work around a permission denial (ask instead), and finish things properly.

## 3. Map of the repo

| Path | What lives there |
|---|---|
| `workflows/` | One file per workflow. `base.py` (BaseWorkflow, WorkflowContext), `registry.py` (the list), `main_agent.py` (chat agent and its non-workflow tools), `_lab.py` (Session: progress, artifacts, headline), `_kit_agent.py` (kit agent runner), `_world_service.py` (the one place a project world is written) |
| `kits/` | Eleven kits (alien, blender_physics, chain_reaction, creature_morphology, crowd, ecosystem, impact, origin, outbreak, robot, society). `kits/base.py` has Kit, references and presets |
| `kernel/` | Engine-free core: worlds (`world_forms`, `world_manifest`, `world_bundle`, `world_import`, `world_2d`, `mjcf_to_gltf`, `city_world`), runs ledger, overlays, lab models |
| `libs/` | `agentforge` (RL, evolution, multi-agent), `cityflow` (OSM, traffic), `evolab` (evolving worlds), `o5_studio` (charts, decks, reports) |
| `shape_tools/` | Blender side: film, replay, export, lighting, materials, generators |
| `tools/` | Agent tools (files, vision, charts, scripts), the script guard, scratch dirs, tool scope |
| `prompts/` | System prompts: `main_agent.md`, `experiment_designer.md`, `worker.md`, `reviewer.md`, `kit_agent.md` |
| `ai/` | Model client, Agent and ToolKit, auth. `model_config.py` picks the model (`O5_MODEL`) |
| `project.py`, `project_store.py`, `world.py` | Projects, experiments, paths |
| `server.py` | The desktop backend (JSON-RPC and progress events) |
| `src/renderer/` | The React UI |
| `server/` | Cloudflare Worker for credentials and the kill switch (leave alone) |
| `build_backend.py`, `scripts/`, `electron-builder.yml`, `packaging_guide.md` | Packaging |
| `tests/` | 40 test files; `conftest.py` restores tool scope after every test |

## 4. How the important parts work

**Main agent → workflows.** `registry.default_registry()` lists workflows. For each, the main agent gets a tool named `wf.tool_name`. If a workflow sets `kit = "<name>"`, the tool is built by `_kit_agent.kit_agent_tool` (takes `brief`); otherwise it is the workflow's own typed `as_tool`. The routing guide in the main prompt is generated from each workflow's one-line `routing`.

**Kit agent.** Its tools are the workflow's typed engine function (renamed as the agent's simulate tool) and `read_reference`. Max 6 engine runs per call. The last successful run is returned, with the agent's summary. If the agent cannot start, the workflow runs with defaults and says so. The agent loop is reused from `ExperimentSimulationWorkflow._execute_agent_loop`.

**3-stage pipeline (`run_experiment`).** Designer writes `experiment.md` (the contract). `_contract.py` validates and freezes it. Worker executes it. Reviewer checks against it and can send it back. The pinned world is read-only; changes are overlays.

**Session (`_lab.py`).** `plan({phase: weight})`, `progress(text, fraction)` (monotonic bar, time-left estimate), `draft_ready`, `check_cancel`, `headline(...)` (saved to `headline.json`; `build_results_report` turns it into an HTML report and a .pptx deck). Every kit workflow uses it.

**Worlds.** Tools: `generate_world` (3D, Blender), `generate_world_2d` (maze/rooms/terrain/streets), `generate_world_from_place` (OSM place, template or demo city), `import_world`, `export_world` (glb), `promote_world`. Replacing an existing world always asks the user. Old files go to the world history folder.

**Write boundary.** Experiments write only inside themselves (and their app-data folders). `tools/script_guard.py` audits scripts; it allows a few read-only library probes (ldconfig, uname, ...) and the glfw version check.

**Packaging.** `build_backend.py` assembles sources (including `kits/` and `libs/`) and compiles to `.pyc` with `optimize=1`. That level keeps docstrings, which is required: tool descriptions come from docstrings. `tests/test_bundle_layout.py` guards this.

## 5. Running things

```bash
# tests (the full suite takes about 3.5 min; run it in the background and poll the file)
setsid nohup timeout 900 python3 -m pytest tests -q > /tmp/full.txt 2>&1 &
python3 -m pytest tests/test_kit_agent.py -q          # one file

npm run dev                                            # the app
npm run pack                                           # Windows installer (see packaging_guide.md)
```

- Headless Linux rendering: `MUJOCO_GL=egl` (set by `libs_path.ensure_gl_backend`).
- Model: `O5_MODEL` env var, default in `model_config.py`.
- The cloud dev container has **no Blender** and **no OpenStreetMap network access**; anything needing them is only testable on the owner's machine (the `demo` city works offline).

**UI check without Electron.** `scripts/ui-check/` runs the real renderer against the real backend in a headless browser and takes screenshots (see its README). It already found and fixed: experiments named "Exp 01 Action", `headline.json` shown as a user file, "Explore 3D" offered on a 2D world (it opened a spinner forever), "Create 3D environment" on a 2D project, and a server folder path shown as the sign-in error. Image thumbnails (`media://`) and model replies cannot be checked this way.

## 6. Rules that tests enforce

- Workflows must not import each other (`tests/test_workflow_independence.py`); shared code goes in `_lab`, `_kit_agent`, `_world_service`, `base`, `registry` or a library.
- Every workflow has a routing line and binds as a tool with a schema; the three anchors (`generate_world`, `run_experiment`, `run_visual_physics`) stay registered.
- Every kit has a playbook, a check and search tags.
- Demos never change the project's own world.
- The bundle contains kits and libs, and docstrings survive compilation.

## 7. Gotchas that cost time

- Do not overwrite an existing test file with a redirect; add a new file or append.
- A foreground command is cut at 2 minutes. Run long things in the background.
- Tests that bind the tool scope leak it unless `conftest.py` restores it (it does now).
- Chart tool `make_line_chart` wants `series_json` as an object `{name: {x:[..], y:[..]}}`, not a list. A workflow once passed a list and silently produced no chart; check a chart tool's return value.
- Commit messages end with these two lines:
  `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>` and `Claude-Session: https://claude.ai/code/session_01AJRkT6L9T7b3uyqjgEGfC5`

## 8. What is done

Phases 0-3 of the completion plan are finished: bundler and packaging fixes, repo hygiene, headless GL, kit references and film presets, headline → report and deck for every demo, planned progress with time left, stop keeps results, retirement of six legacy workflows, tests for the legacy workflows that stay, kit agents, per-experiment world copies, user robot body, 2D worlds, glTF export from physics, OSM places as worlds.

## 9. What is left

**Needs the owner's computer (phase 4, cannot be checked from the cloud container):**
1. Run the real app and click through every screen (home, project, experiment, chat, artifacts, explorer); fix what looks wrong. The headless tour in `scripts/ui-check/` already covered the layout and data flow; the desktop pass is for thumbnails, the 3D explorer, drag and drop, file pickers and sign-in.
2. Run the real main-agent loop with the real model on each demo and read the transcripts. In particular check the new kit agents: do they draft, look, adjust and finish within 6 runs? Tune `prompts/kit_agent.md` and the playbooks from what you see.
3. Cinematic renders: Blender is needed. Check quality of the final films (robot, chain reaction, impact, creature) and the reports/decks.
4. Packaged installer: `npm run pack`, install on a clean machine, run one demo from the installed app.

**Known gaps and ideas (not blocking):**
- Robot story mode (`story=True`) uses the trained checkpoints on the bundled body only; a user robot body applies to the normal course.
- The trained walk skill was fitted to the bundled humanoid; a much more detailed body would need `python -m kits.robot.train_walk`.
- A `.blend` cannot be made from a physics-only world without Blender.
- `run_visual_physics` (Blender physics kit) has its own pipeline and is not a kit-agent workflow.
- The UI still has display labels for the retired workflow tools; they only matter for old saved logs.
- Planned but unverified in the UI: showing 2D worlds in the project view beyond the image, and a way to browse world history.

## 10. Adding a workflow

Follow the eight steps at the end of `design.md` ("Adding a workflow"). In this codebase that means: a file in `workflows/`, `kit = "<name>"` and a `routing` line, a kit folder with PLAYBOOK, check and references, register it in `registry.py`, add it to `tests/test_demo_workflows.py` (run, progress, headline, write boundary), and a README row.

## Audit notes (tools and workflows)

Fixed in the deep audit; tests are in `tests/test_audit_tools.py` and neighbours.
- `read_file_chunk` served stale text after a file changed (cache now keyed on mtime and size) and is capped at 600 lines per call.
- `calc` could hang on `comb`/`factorial`/huge powers; now bounded.
- Web tools: policy refusals are not retried; long content is clipped (`max_chars`); relative links in `scrape_page` resolve.
- `move_file` could delete the only copy (same path, or a failed overwrite); `find_files` now matches `src/**/*.py`; `replace_in_file` refuses an ambiguous target.
- Artifact writers obey the pinned-world rule; kit agent no longer shares its draft budget and last result across calls.
- Reporter warnings were sent to methods that do not exist (`warn`, `log_warning`); chart/video failures in lab workflows now surface as warnings.
- Chat history past 100 messages goes to `conversation_archive.jsonl` (with `history_truncated`), memory is preserved.
- Workflow tools go through `workflows/_args.py:forgiving` (negative seeds, ValueError becomes a refusal).
- Range checks added: flood, seismic, chain reaction, visual physics (unknown `action` no longer becomes a cube drop; a missing `source_blend` is refused).
- Review loop is one shared method (`_review_and_revise`) for run and resume.
Not changed: web tools for the Designer/Worker, `calc` for the Reviewer (decision for the owner).
