"""
o5 Shape — desktop backend.

The bridge between Electron and the generation workflow. Two jobs, nothing else:

    1. JSON-RPC over stdin/stdout — Server, one method per handler
    2. Turning build progress into JSON events — JsonReporter

Protocol:
    - one JSON object per line on stdin   (requests from Electron)
    - one JSON object per line on stdout  (responses and events to Electron)
    - debug text goes to stderr, never stdout

Where the rest lives:
    shape.py            the generation workflow — edit that to change how builds work
    shape_reporting.py  the Reporter contract JsonReporter implements
    project_store.py    project.json and everything else on disk
"""

import os
import sys
import json
import re
import shutil
import threading
import time
import traceback
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Force UTF-8 on all three streams (fixes Windows cp1252 charmap crashes)
# ---------------------------------------------------------------------------
for _stream in (sys.stdout, sys.stderr, sys.stdin):
    if hasattr(_stream, 'reconfigure'):
        try:
            _stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass

# ---------------------------------------------------------------------------
# Protect the JSON-RPC channel
# ---------------------------------------------------------------------------
# stdout is the protocol channel: one JSON object per line, and nothing else.
# ai/ prints diagnostics with bare print(), which Electron's line parser
# silently discards — and worse, an unlocked print can interleave into the
# middle of a JSON line and corrupt a real event.
#
# So: keep the real stdout handle for emit() (the only legitimate writer) and
# repoint sys.stdout at stderr, where stray prints become visible debug output
# in Electron's console instead of protocol noise.
_REAL_STDOUT = sys.stdout
sys.stdout = sys.stderr

# ---------------------------------------------------------------------------
# Path setup — works both in development and in a PyInstaller bundle
# ---------------------------------------------------------------------------
if getattr(sys, 'frozen', False):
    ROOT_DIR = Path(sys._MEIPASS)
else:
    ROOT_DIR = Path(__file__).parent.resolve()

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

# Ensure bundled standalone site-packages are always in sys.path
for sp_candidate in [
    ROOT_DIR / "python" / "Lib" / "site-packages",
    ROOT_DIR / "python" / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages",
    ROOT_DIR / "python" / "lib" / "site-packages",
]:
    if sp_candidate.exists() and str(sp_candidate) not in sys.path:
        sys.path.insert(0, str(sp_candidate))

from shape import Environment
from shape_reporting import Reporter, format_arg, format_result
from project_store import ProjectStore
from ai import AgentCancelled


# ═══════════════════════════════════════════════════════════════════════════
# I/O
# ═══════════════════════════════════════════════════════════════════════════
_stdout_lock = threading.Lock()


def emit(obj: dict):
    """Write one JSON object to stdout. Thread-safe and never raises."""
    with _stdout_lock:
        try:
            line = json.dumps(obj, default=str, ensure_ascii=False)
            _REAL_STDOUT.write(line + '\n')
            _REAL_STDOUT.flush()
        except Exception:
            # Almost always an un-encodable character; retry with escapes rather
            # than dropping the event.
            try:
                line = json.dumps(obj, default=str, ensure_ascii=True)
                _REAL_STDOUT.write(line + '\n')
                _REAL_STDOUT.flush()
            except Exception as exc:
                log(f"Failed to emit JSON line: {exc}")


def log(msg: str):
    """Write a debug line to stderr. Never raises, never touches stdout."""
    try:
        sys.stderr.write(f"[backend] {msg}\n")
        sys.stderr.flush()
    except Exception:
        try:
            sys.stderr.write("[backend] " + str(msg).encode(
                'ascii', 'backslashreplace').decode('ascii') + "\n")
            sys.stderr.flush()
        except Exception:
            pass


# ═══════════════════════════════════════════════════════════════════════════
# JsonReporter — build progress as JSON events + a saved activity log
# ═══════════════════════════════════════════════════════════════════════════

class JsonReporter(Reporter):
    """
    Sends the workflow's progress to Electron, and saves it to project.json.

    Two destinations per event:

        emit()     live, for the UI to render as it happens
        _log_*()   buffered, so reopening a finished project replays it

    The buffer matters: every thought and tool call used to trigger a full
    read-parse-serialize-write of project.json on the build thread, which is
    O(n^2) disk churn as the log grows — and real builds reach 250+ entries.

    Tool calls get one log entry each, updated in place when the result lands, so
    the saved log shows each tool once rather than as a call/result pair.
    """

def _normalize_image_path(file_path: Path | str, project_dir: Path | None) -> str | None:
    """Validate that the image exists and return its normalized path string."""
    try:
        p = Path(file_path)
        if not p.is_absolute() and project_dir:
            p = (project_dir / p).resolve()
        if not p.is_file():
            return None
        # Return path relative to project_dir if inside, else absolute
        if project_dir:
            try:
                rel = p.resolve().relative_to(project_dir.resolve())
                return str(rel).replace("\\", "/")
            except ValueError:
                pass
        return str(p.resolve()).replace("\\", "/")
    except Exception as exc:
        log(f"Failed to resolve image path: {exc}")
        return None


def _snapshot_image(p: Path, project_dir: Path | None, prefix: str = "snap") -> str | None:
    """
    Saves a persistent copy of an image into `project_dir / ".snapshots"` so that
    subsequent iterations overwriting the same filename (e.g. preview_perspective.png)
    do not overwrite historical log renders or trigger stale browser cache collisions.
    Returns the normalized relative path (e.g. '.snapshots/snap_12_preview_perspective.png').
    """
    if not project_dir:
        return _normalize_image_path(p, project_dir)
    try:
        if not p.is_file() or p.stat().st_size == 0:
            return None

        # If it's already inside .snapshots or snapshots, don't duplicate
        try:
            rel = p.resolve().relative_to(project_dir.resolve())
            rel_str = str(rel).replace("\\", "/")
            if rel_str.startswith(".snapshots/") or rel_str.startswith("snapshots/"):
                return rel_str
        except ValueError:
            pass

        snapshots_dir = project_dir / ".snapshots"
        snapshots_dir.mkdir(parents=True, exist_ok=True)

        clean_prefix = re.sub(r'[^a-zA-Z0-9_-]', '_', str(prefix))
        stem = p.stem[:30]
        ext = p.suffix.lower()

        snap_name = f"{clean_prefix}_{stem}{ext}"
        snap_path = snapshots_dir / snap_name

        try:
            shutil.copy2(p, snap_path)
            rel_path = snap_path.resolve().relative_to(project_dir.resolve())
            return str(rel_path).replace("\\", "/")
        except Exception as exc:
            log(f"Failed to copy snapshot for {p.name}: {exc}")
            return _normalize_image_path(p, project_dir)
    except Exception as exc:
        log(f"Error in _snapshot_image: {exc}")
        return _normalize_image_path(p, project_dir)


def _extract_images_from_tool(name: str, args: dict, result: Any, project_dir: Path | None, call_id: str | None = None) -> list[str]:
    """Find any image paths in tool args/results and return normalized/snapshotted path strings."""
    urls = []
    candidates = []

    # 1. Check ToolResponse / object attributes
    if hasattr(result, "files") and isinstance(result.files, (list, tuple)):
        for f in result.files:
            candidates.append(f)

    # 2. Check dict result
    output = getattr(result, "output", result)
    if isinstance(output, dict):
        if "previews" in output and isinstance(output["previews"], (list, tuple)):
            candidates.extend(output["previews"])
        if "preview" in output and isinstance(output["preview"], str):
            candidates.append(output["preview"])
        if "snapshot" in output and isinstance(output["snapshot"], str):
            candidates.append(output["snapshot"])
        if "images" in output and isinstance(output["images"], (list, tuple)):
            candidates.extend(output["images"])

    # 3. Check view_image args
    if name in ("view_image", "inspect_image", "read_image"):
        if isinstance(args, dict):
            for k in ("path", "image_path", "file_path", "filepath"):
                if k in args and isinstance(args[k], str):
                    candidates.append(args[k])

    prefix = f"tool_{call_id}" if call_id else f"tool_{int(time.time() * 1000)}"
    image_exts = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg", ".avif", ".tif", ".tiff"}
    for c in candidates:
        if not c or not isinstance(c, (str, Path)):
            continue
        p = Path(c)
        if not p.is_absolute() and project_dir:
            p = (project_dir / p).resolve()
        if p.exists() and p.is_file() and p.suffix.lower() in image_exts:
            snap_path = _snapshot_image(p, project_dir, prefix=prefix)
            if snap_path and snap_path not in urls:
                urls.append(snap_path)

    return urls


class JsonReporter(Reporter):
    """
    Feeds build events over JSON-RPC to Electron and writes project.json.
    """

    FLUSH_INTERVAL = 2.0        # seconds between disk writes
    FLUSH_EVERY = 25            # ...or this many buffered changes, whichever first

    def __init__(self, request_id: int, store: ProjectStore):
        self.request_id = request_id
        self.store = store
        self.project_dir: Path | None = None

        self._entries: list[dict] = []
        self._index: dict[str, dict] = {}      # call_id -> its entry
        self._raw_args_map: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._pending = 0
        self._last_flush = time.time()
        self._blend_emitted = False
        self.project_slug: str | None = None
        self.env = None
        self._base_duration = 0.0

    def bind(self, env):
        self.env = env
        self.project_dir = env.project_dir
        self.project_slug = getattr(env, 'project_slug', None)
        self._base_duration = float(getattr(env, '_base_duration', 0.0) or 0.0)
        if getattr(env, 'resume', False) and self.project_dir:
            try:
                p_data = self.store.read(self.project_dir) or {}
                past_log = p_data.get('log') or []
                if past_log and isinstance(past_log, list):
                    with self._lock:
                        self._entries = [dict(e) for e in past_log]
            except Exception as exc:
                log(f"Warning: could not restore past log entries on resume: {exc}")

    # -- Model output -------------------------------------------------------

    def thought(self, topic):
        self._add({'type': 'thought', 'text': topic, 'time': time.time()})
        self._emit('thought', {'topic': topic})

    def text(self, chunk):
        # Not logged: the full prose is the model's final answer, which the UI
        # renders live. Persisting every fragment would bloat project.json.
        self._emit('text', {'content': chunk})

    def text_done(self):
        self._emit('text_done', {})

    # -- Sub-agents ------------------------------------------

    def design_step(self, kind: str, attempt: int, total: int, ok: bool, *,
                    seconds: float = 0.0, data: dict | None = None, error: str = ""):
        kind_label = kind.replace('_', ' ').title()
        summary = f"Attempt {attempt}/{total}"
        if data and data.get("vertices"):
            summary += f" ({data['vertices']:,} verts)"
        elif error:
            summary += f" (retrying)"

        images = []
        if data and isinstance(data, dict):
            previews = data.get("previews") or []
            if isinstance(previews, str):
                previews = [previews]
            for c in previews:
                p = Path(c)
                if not p.is_absolute() and self.project_dir:
                    p = (self.project_dir / p).resolve()
                if p.exists() and p.is_file():
                    snap_path = _snapshot_image(p, self.project_dir, prefix=f"design_{kind}_{attempt}")
                    if snap_path and snap_path not in images:
                        images.append(snap_path)

        entry = {'type': 'design_step', 'kind': kind, 'label': f"Designing {kind_label}",
                 'attempt': attempt, 'total': total, 'ok': ok, 'seconds': seconds,
                 'text': summary, 'time': time.time()}
        emit_data = {'kind': kind, 'label': f"Designing {kind_label}",
                     'attempt': attempt, 'total': total,
                     'ok': ok, 'seconds': seconds, 'text': summary}
        if images:
            entry['images'] = images
            emit_data['images'] = images

        self._add(entry)
        self._emit('design_step', emit_data)

    # -- Tools --------------------------------------------------------------

    def tool_started(self, call_id, name, args):
        self._raw_args_map[call_id] = dict(args)
        preview = {key: format_arg(value) for key, value in args.items()}
        self._add({'type': 'tool', 'call_id': call_id, 'name': name,
                   'args': preview, 'time': time.time()}, call_id=call_id)
        self._emit('tool_call', {'call_id': call_id, 'name': name, 'args': preview})

    def tool_finished(self, call_id, name, *, elapsed=None, result=None,
                      error=None, skipped=False):
        raw_args = self._raw_args_map.pop(call_id, {})
        images = _extract_images_from_tool(name, raw_args, result, self.project_dir, call_id=call_id)

        if skipped:
            self._update(call_id, elapsed=0.0, skipped=True)
            self._emit('tool_result',
                       {'call_id': call_id, 'name': name, 'skipped': True})
            return

        took = round(elapsed, 2) if elapsed is not None else None

        fields = {'elapsed': took}
        if error:
            fields['error'] = error
        if images:
            fields['images'] = images
        self._update(call_id, **fields)

        emit_data = {
            'call_id': call_id,
            'name': name,
            'elapsed': took,
            'preview': format_result(result),
            'error': error,
        }
        if images:
            emit_data['images'] = images

        self._emit('tool_result', emit_data)

        # Notify frontend early if .blend file is available on disk
        if self.project_dir and not getattr(self, '_blend_emitted', False):
            blend_file = self.store.blend_for(self.project_dir)
            if blend_file and blend_file.exists() and blend_file.stat().st_size > 1000:
                self._blend_emitted = True
                self._emit('scene_available', {
                    'slug': self.project_slug,
                    'blend_path': str(blend_file),
                    'has_blend': True,
                })

    # -- Other --------------------------------------------------------------

    def phase_started(self, phase, note=""):
        """
        Stage boundaries go to the log file only, never to the UI.

        Deliberate: the app shows what the model is *doing*, not which internal
        stage it is in, and a persisted 'phase' entry would render as a row in the
        saved activity log. Keep it out of both the event stream and project.json.
        """
        log(f"Phase: {phase}" + (f" ({note})" if note else ""))

    def user_guidance(self, message: str):
        self._add({'type': 'user_guidance', 'text': message, 'time': time.time()})
        self._emit('user_guidance', {'message': message, 'time': time.time()})

    def continuation_started(self, instruction: str, duration: float | None = None):
        base_dur = duration if duration is not None else getattr(self.env, '_base_duration', self._base_duration)
        entry = {'type': 'continuation', 'text': instruction, 'time': time.time()}
        if base_dur and base_dur > 0:
            entry['duration'] = float(base_dur)
        self._add(entry)
        emit_payload = {'instruction': instruction, 'time': time.time()}
        if base_dur and base_dur > 0:
            emit_payload['duration'] = float(base_dur)
        self._emit('continuation', emit_payload)

    def warning(self, message):
        log(f"Warning: {message}")
        self._add({'type': 'warning', 'text': message, 'time': time.time()})
        self._emit('warning', {'message': message})

    # -- Buffered log -------------------------------------------------------

    def _emit(self, event: str, data: dict):
        emit({'id': self.request_id, 'event': event, 'data': data})

    def _add(self, entry: dict, call_id: str | None = None):
        with self._lock:
            self._entries.append(entry)
            if call_id:
                self._index[call_id] = entry
            self._pending += 1
        self.flush()

    def _update(self, call_id: str, **fields):
        with self._lock:
            entry = self._index.get(call_id)
            if entry is None:
                return
            entry.update(fields)
            self._pending += 1
        self.flush()

    def flush(self, force: bool = False):
        """Write the buffered log into project.json if it's time (or forced)."""
        with self._lock:
            if self._pending == 0 or self.project_dir is None:
                return
            if not force and (self._pending < self.FLUSH_EVERY and
                              time.time() - self._last_flush < self.FLUSH_INTERVAL):
                return
            # Copy inside the lock; the build thread keeps mutating entries.
            snapshot = [dict(entry) for entry in self._entries]
            self._pending = 0
            self._last_flush = time.time()

        try:
            self.store.update(self.project_dir, log=snapshot)
        except Exception as exc:
            log(f"Failed to persist activity log: {exc}")


# ═══════════════════════════════════════════════════════════════════════════
# Server
# ═══════════════════════════════════════════════════════════════════════════

class Server:
    """
    One request at a time off stdin, dispatched to a handler by name.

    Read handlers answer on the calling (main) thread; builds, explorer sessions,
    and local model calls run on their own thread so stdin stays responsive — that
    is what makes `cancel` able to arrive while a build is running.
    """

    def __init__(self):
        # Defaults to the app root; Electron switches it via set_data_dir.
        self.store = ProjectStore(ROOT_DIR, on_error=log)
        self.current_env: Environment | None = None
        self.build_thread: threading.Thread | None = None
        self.explorer_mgr = ExplorerManager()

    # ─────────────────────────────────────────────────────────────────────
    # Dispatch
    # ─────────────────────────────────────────────────────────────────────

    def handle(self, msg: dict):
        method = msg.get('method', '')
        req_id = msg.get('id', 0)
        params = msg.get('params', {})

        handler = {
            'ping':            self._ping,
            'set_data_dir':    self._set_data_dir,
            'build':           self._build,
            'cancel':          self._cancel,
            'send_guidance':   self._send_guidance,
            'resume_build':    self._resume_build,
            'continue_build':  self._resume_build,
            'get_project':     self._get_project,
            'list_projects':   self._list_projects,
            'delete_project':  self._delete_project,
            'rename_project':  self._rename_project,
            'list_models':     self._list_models,
            'local_ask':       self._local_ask,
            'start_explorer':  self._start_explorer,
            'stop_explorer':   self._stop_explorer,
            'explorer_status': self._explorer_status,
        }.get(method)

        if handler is None:
            emit({'id': req_id, 'error': f'Unknown method: {method}'})
            return

        try:
            handler(req_id, params)
        except Exception as exc:
            # Every handler is wrapped: an unhandled error must still produce a
            # reply, or the renderer's promise for this id never settles.
            log(f"Error in {method}: {exc}")
            traceback.print_exc(file=sys.stderr)
            emit({'id': req_id, 'error': str(exc)})

    @property
    def active_slug(self) -> str | None:
        """Slug of the build in progress, if any. Read by the store for status."""
        env = self.current_env
        return env.project_slug if env is not None else None

    # ─────────────────────────────────────────────────────────────────────
    # Basics
    # ─────────────────────────────────────────────────────────────────────

    def _ping(self, req_id, _params):
        emit({'id': req_id, 'result': 'pong'})

    def _check_service_status(self):
        """Asynchronously probes the remote gateway status on startup."""
        def run():
            gateway_url = os.environ.get("O5_SHAPE_GATEWAY_URL", "https://o5-shape-gateway.jay-fbe.workers.dev")
            if not gateway_url or os.environ.get("O5_SHAPE_DISABLE_GATEWAY"):
                return
            try:
                import urllib.request
                req = urllib.request.Request(
                    f"{gateway_url.rstrip('/')}/health",
                    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) o5-shape-client"}
                )
                with urllib.request.urlopen(req, timeout=4) as resp:
                    data = json.loads(resp.read().decode('utf-8'))
                    enabled = bool(data.get("service_enabled", True))
                    msg = data.get("message", "")
                    emit({
                        'event': 'service_status',
                        'data': {'enabled': enabled, 'message': msg}
                    })
            except Exception as e:
                log(f"Service health probe note: {e}")

        threading.Thread(target=run, daemon=True).start()

    def _set_data_dir(self, req_id, params):
        """Point the store at Electron's userData dir. Sent once on startup."""
        path = params.get('path')
        if path:
            self.store.base_dir = Path(path)
            self.store.base_dir.mkdir(parents=True, exist_ok=True)
            self.store.ensure_dirs()
        log(f"Data dir set to: {path}")
        emit({'id': req_id, 'result': 'ok'})

        # The renderer expects the project list to arrive without asking.
        self._list_projects(req_id, {})
        self._check_service_status()

    def _list_models(self, req_id, _params):
        cloud = [
            {'id': 'gemini-3.8-flash-high', 'name': 'Gemini 3.8 Flash',
             'provider': 'google'},
            {'id': 'gemini-3.7-flash-high', 'name': 'Gemini 3.7 Flash',
             'provider': 'google'},
            {'id': 'gemini-3.1-pro-high', 'name': 'Gemini 3.1 Pro',
             'provider': 'google'},
        ]

        local = []
        models_dir = ROOT_DIR / 'ai' / 'local_llms' / 'models'
        if models_dir.exists():
            for path in models_dir.iterdir():
                if path.suffix == '.gguf':
                    local.append({
                        'id': path.stem,
                        'name': path.stem.replace('_', ' ').replace('-', ' '),
                        'provider': 'local',
                        'size_gb': round(path.stat().st_size / (1024 ** 3), 1),
                    })

        emit({'id': req_id, 'result': {'cloud': cloud, 'local': local}})

    # ─────────────────────────────────────────────────────────────────────
    # Builds
    # ─────────────────────────────────────────────────────────────────────

    def _build(self, req_id, params):
        prompt = params.get('prompt', '').strip()
        model = params.get('model')
        files = self._resolve_files(params.get('files'))

        if not prompt:
            emit({'id': req_id, 'error': 'Empty prompt'})
            return

        # One build at a time: set_shell_sandbox() and os.chdir() are both
        # process-global, so concurrent builds would write into each other's
        # project directories.
        if self.build_thread is not None and self.build_thread.is_alive():
            emit({'id': req_id, 'error': 'A build is already running'})
            return

        if files:
            log(f"Attachments: {files}")

        def run():
            env = None      # must exist before the try — the handlers below read it
            try:
                env = Environment(
                    prompt,
                    files=files,
                    projects_dir=self.store.projects_dir,
                    root_dir=ROOT_DIR,
                    model=model,
                    reporter=JsonReporter(req_id, self.store),
                )
                self.current_env = env

                rel_files = []
                for f in getattr(env, 'files', []):
                    try:
                        rel_files.append(str(Path(f).relative_to(env.project_dir)).replace('\\', '/'))
                    except Exception:
                        rel_files.append(str(f).replace('\\', '/'))

                env._start_time = time.time()
                env._base_duration = 0.0

                self.store.write(env.project_dir, {
                    'prompt': prompt,
                    'slug': env.project_slug,
                    'status': 'generating',
                    'created': env._start_time,
                    'duration': 0.0,
                    'files': rel_files,
                    'log': [],
                })

                emit({'id': req_id, 'event': 'build_started',
                      'data': {'slug': env.project_slug,
                               'project_dir': str(env.project_dir),
                               'files': rel_files}})

                env.build()     # the whole workflow — see shape.py

                self._finalize(req_id, env, 'complete')

            except AgentCancelled as exc:
                log(f"Build cancelled: {exc}")
                self._finalize(req_id, env, 'cancelled')
            except Exception as exc:
                if env and getattr(env, "_cancelled", False):
                    log(f"Build cancelled during execution: {exc}")
                    self._finalize(req_id, env, 'cancelled')
                else:
                    log(f"Build failed: {exc}")
                    traceback.print_exc(file=sys.stderr)
                    self._finalize(req_id, env, 'error', error=exc)
            finally:
                self.current_env = None

        self.build_thread = threading.Thread(target=run, daemon=True)
        self.build_thread.start()

    def _send_guidance(self, req_id, params):
        """Inject user guidance/directives into the currently active build loop."""
        message = params.get('message', '').strip()
        files = self._resolve_files(params.get('files'))
        if not message:
            emit({'id': req_id, 'error': 'Empty guidance message'})
            return

        env = self.current_env
        if env is not None:
            log(f"Injected user guidance: {message}")
            env.inject_guidance(message, files=files)
            emit({'id': req_id, 'result': 'ok'})
        else:
            emit({'id': req_id, 'error': 'No active generation running'})

    def _resume_build(self, req_id, params):
        """Resume / continue generation on an existing project scene."""
        slug = params.get('slug', '').strip()
        instruction = params.get('instruction', '').strip()
        model = params.get('model')
        files = self._resolve_files(params.get('files'))

        if not slug:
            emit({'id': req_id, 'error': 'No slug provided'})
            return

        p_dir = self.store.dir_for(slug)
        if not p_dir.is_dir():
            emit({'id': req_id, 'error': f'Project not found: {slug}'})
            return

        if self.build_thread is not None and self.build_thread.is_alive():
            emit({'id': req_id, 'error': 'A build is already running'})
            return

        p_data = self.store.read(p_dir) or {}
        original_prompt = p_data.get('prompt', slug.split('__')[0].replace('_', ' '))
        p_created = float(p_data.get('created') or 0.0)
        p_completed = float(p_data.get('completed') or 0.0)

        # Determine existing active generation duration
        prev_duration = 0.0
        if 'duration' in p_data and p_data['duration'] is not None:
            try:
                prev_duration = float(p_data['duration'])
            except (ValueError, TypeError):
                prev_duration = 0.0

        if prev_duration <= 0.0:
            log_entries = p_data.get('log') or []
            times = [float(e['time']) for e in log_entries if isinstance(e, dict) and e.get('time')]
            if len(times) >= 2:
                delta = max(times) - min(times)
                if 0 < delta < 14400:
                    prev_duration = delta
            elif len(times) == 1 and p_created and (0 < times[0] - p_created < 14400):
                prev_duration = times[0] - p_created

            if prev_duration <= 0.0:
                elapseds = [float(e['elapsed']) for e in log_entries if isinstance(e, dict) and e.get('elapsed') is not None]
                if elapseds:
                    prev_duration = sum(elapseds)

            if prev_duration <= 0.0 and p_created and p_completed:
                diff = p_completed - p_created
                if 0 < diff < 14400:
                    prev_duration = diff

        def run():
            env = None
            try:
                env = Environment(
                    original_prompt,
                    files=files,
                    projects_dir=self.store.projects_dir,
                    root_dir=ROOT_DIR,
                    model=model,
                    reporter=JsonReporter(req_id, self.store),
                    resume=True,
                    instruction=instruction,
                    project_slug_override=slug,
                )
                self.current_env = env
                env._start_time = time.time()
                env._base_duration = prev_duration

                self.store.update(env.project_dir, status='generating')

                emit({'id': req_id, 'event': 'build_started',
                      'data': {'slug': env.project_slug,
                               'project_dir': str(env.project_dir),
                               'resumed': True,
                               'created': p_created,
                               'duration': prev_duration}})

                env.build()

                self._finalize(req_id, env, 'complete')

            except AgentCancelled as exc:
                log(f"Continuation cancelled: {exc}")
                self._finalize(req_id, env, 'cancelled')
            except Exception as exc:
                if env and getattr(env, "_cancelled", False):
                    log(f"Continuation cancelled during execution: {exc}")
                    self._finalize(req_id, env, 'cancelled')
                else:
                    log(f"Continuation failed: {exc}")
                    traceback.print_exc(file=sys.stderr)
                    self._finalize(req_id, env, 'error', error=exc)
            finally:
                self.current_env = None

        self.build_thread = threading.Thread(target=run, daemon=True)
        self.build_thread.start()

    def _finalize(self, req_id, env, status: str, error: BaseException | None = None):
        """
        Persist the terminal state and emit the matching terminal event.

        Deliberately defensive. This used to live inline in the except handler and
        referenced a possibly-unbound `env`, so a failure during setup raised a
        second exception *inside* the handler, killed the build thread before any
        'error' event went out, and left the project stuck on 'generating' forever.

        It also never throws away finished work: if a scene was exported, a late
        crash becomes a warning on an otherwise complete project.
        """
        if env is None:
            # Setup itself failed; there is no project directory to update.
            emit({'id': req_id, 'event': 'error',
                  'data': {'message': str(error) if error else status}})
            return

        try:
            env.reporter.flush(force=True)
        except Exception as exc:
            log(f"Failed to flush activity log: {exc}")

        try:
            scene = env.scene_path()
        except Exception as exc:
            log(f"Failed to scan for scene: {exc}")
            scene = None

        blend_file = self.store.blend_for(env.project_dir)
        glb_file = self.store.glb_for(env.project_dir)
        blend_path = str(blend_file) if blend_file else (str(scene) if scene and str(scene).endswith(".blend") else None)
        glb_path = str(glb_file) if glb_file else (str(scene) if scene and str(scene).endswith(".glb") else None)
        scene_path = str(scene) if scene else (blend_path or glb_path)

        warnings = list(getattr(env, 'warnings', []))

        if status == 'error' and (blend_path or glb_path):
            # The save/export worked and something blew up afterwards (a stray
            # encoding error, a failed cleanup). Keep the scene.
            status = 'complete'
            warnings.append(f"Build raised after producing output: {error}")
            log(f"Recovered: Scene exists, downgrading error to warning ({error})")
            error = None

        session_duration = max(0.0, time.time() - getattr(env, '_start_time', time.time()))
        base_duration = float(getattr(env, '_base_duration', 0.0) or 0.0)
        total_duration = base_duration + session_duration

        fields = {'status': status, 'completed': time.time(), 'duration': total_duration}
        if scene_path:
            fields['scene_path'] = scene_path
        if blend_path:
            fields['blend_path'] = blend_path
        if glb_path:
            fields['glb_path'] = glb_path
        if error is not None:
            fields['error'] = str(error)
        if warnings:
            fields['warnings'] = warnings

        try:
            self.store.update(env.project_dir, **fields)
        except Exception as exc:
            log(f"Failed to persist final status: {exc}")

        event = status if status in ('complete', 'cancelled') else 'error'
        data = {
            'slug': env.project_slug,
            'project_dir': str(env.project_dir),
            'scene_path': scene_path,
            'blend_path': blend_path,
            'glb_path': glb_path,
            'duration': total_duration,
        }
        if warnings:
            data['warnings'] = warnings
        if event == 'error':
            data['message'] = str(error) if error else 'Build failed'

        emit({'id': req_id, 'event': event, 'data': data})

    def _cancel(self, req_id, _params):
        """
        Ask the running build to stop. Immediately kills active subprocesses and aborts agent loops.
        """
        try:
            from shape_tools.runner import kill_active_processes
            kill_active_processes()
        except Exception:
            pass

        env = self.current_env
        if env is None:
            emit({'id': req_id, 'result': 'idle'})
            return

        log(f"Cancelling build: {env.project_slug}")
        try:
            env.cancel()
        except Exception as exc:
            log(f"Cancel request failed: {exc}")

        emit({'id': req_id, 'result': 'cancelling'})

    @staticmethod
    def _resolve_files(raw) -> list[str]:
        """Keep only the attachment paths that actually exist on disk."""
        if not raw:
            return []

        resolved = []
        for item in raw if isinstance(raw, (list, tuple)) else [raw]:
            if not item:
                continue
            try:
                path = Path(str(item)).expanduser()
            except Exception:
                continue
            if path.is_file():
                resolved.append(str(path.resolve()))
            else:
                log(f"Ignoring attachment (not found): {item}")
        return resolved

    # ─────────────────────────────────────────────────────────────────────
    # Projects — thin wrappers over ProjectStore
    # ─────────────────────────────────────────────────────────────────────

    def _list_projects(self, req_id, _params):
        emit({'id': req_id,
              'result': self.store.list_summaries(active_slug=self.active_slug)})

    def _get_project(self, req_id, params):
        slug = params.get('slug', '')
        if not slug:
            emit({'id': req_id, 'error': 'No slug provided'})
            return

        data = self.store.load(slug, active_slug=self.active_slug)
        if data is None:
            emit({'id': req_id, 'error': f'Project not found: {slug}'})
            return

        emit({'id': req_id, 'result': {'type': 'project', 'data': data}})

    def _delete_project(self, req_id, params):
        slug = params.get('slug', '')
        if not slug:
            emit({'id': req_id, 'error': 'No slug provided'})
            return

        if self.store.delete(slug):
            log(f"Deleted project: {slug}")
            emit({'id': req_id, 'result': {'deleted': slug}})
        else:
            emit({'id': req_id, 'error': f'Project not found: {slug}'})

        self._list_projects(req_id, {})

    def _rename_project(self, req_id, params):
        slug = params.get('slug', '')
        prompt = params.get('prompt', '').strip()
        if not slug or not prompt:
            emit({'id': req_id, 'error': 'Missing slug or prompt'})
            return

        if self.store.rename(slug, prompt):
            log(f"Renamed project {slug} -> {prompt}")
            emit({'id': req_id, 'result': {'slug': slug, 'prompt': prompt}})
        else:
            emit({'id': req_id, 'error': f'Project not found: {slug}'})

        self._list_projects(req_id, {})

    # ─────────────────────────────────────────────────────────────────────
    # Local models
    # ─────────────────────────────────────────────────────────────────────

    def _local_ask(self, req_id, params):
        """One-shot question to a local GGUF model. Unrelated to the build flow."""
        model_name = params.get('model', 'qwen3-4b')
        prompt = params.get('prompt', '').strip()

        if not prompt:
            emit({'id': req_id, 'error': 'Empty prompt'})
            return

        def run():
            try:
                from ai.local_llms import LocalLLM
                reply = LocalLLM(model_name).ask(prompt)
                emit({'id': req_id, 'result': {'text': reply.text,
                                               'thought': reply.thought,
                                               'code': reply.code}})
            except Exception as exc:
                log(f"Local LLM error: {exc}")
                emit({'id': req_id, 'error': str(exc)})

        threading.Thread(target=run, daemon=True).start()

    # ─────────────────────────────────────────────────────────────────────
    # Explorer — live Blender .blend interactive exploration
    # ─────────────────────────────────────────────────────────────────────

    def _start_explorer(self, req_id, params):
        slug = params.get('slug', '')
        if not slug:
            emit({'id': req_id, 'error': 'No slug provided'})
            return

        p_dir = self.store.dir_for(slug)
        if not p_dir.is_dir():
            emit({'id': req_id, 'error': f'Project directory not found: {slug}'})
            return

        blend_path = self.store.blend_for(slug)
        if not blend_path:
            candidate = p_dir / "scene.blend"
            if candidate.exists():
                blend_path = candidate
            else:
                emit({'id': req_id, 'error': f'No scene.blend file found in project {slug}'})
                return

        def run():
            try:
                res = self.explorer_mgr.start(p_dir, Path(blend_path), slug)
                emit({'id': req_id, 'result': res})
            except Exception as exc:
                log(f"Failed to start explorer: {exc}")
                traceback.print_exc(file=sys.stderr)
                emit({'id': req_id, 'error': str(exc)})

        threading.Thread(target=run, daemon=True).start()

    def _stop_explorer(self, req_id, _params):
        try:
            res = self.explorer_mgr.stop()
            emit({'id': req_id, 'result': res})
        except Exception as exc:
            log(f"Failed to stop explorer: {exc}")
            emit({'id': req_id, 'error': str(exc)})

    def _explorer_status(self, req_id, _params):
        emit({'id': req_id, 'result': self.explorer_mgr.status()})

    # ─────────────────────────────────────────────────────────────────────
    # Main loop
    # ─────────────────────────────────────────────────────────────────────

    def run(self):
        log("Backend server ready")
        emit({'event': 'ready'})

        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                log(f"Invalid JSON, skipping: {line[:80]}")
                continue

            self.handle(msg)

        log("stdin closed, shutting down")
        try:
            self.explorer_mgr.stop()
        except Exception:
            pass


# ═══════════════════════════════════════════════════════════════════════════
# ExplorerManager — lifecycle of single active Blender explorer session
# ═══════════════════════════════════════════════════════════════════════════

import socket

def _free_port(preferred: int = 8765) -> int:
    """Return preferred if available, otherwise an ephemeral port."""
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", preferred))
            return preferred
        except OSError:
            pass
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class ExplorerManager:
    """Manages a single active Explorer session and its Werkzeug HTTP server."""

    def __init__(self):
        self.server = None
        self.session = None
        self.thread = None
        self.port: int | None = None
        self.slug: str | None = None
        self._lock = threading.Lock()

    def start(self, project_dir: Path, blend_path: Path, slug: str, preferred_port: int = 8765) -> dict:
        with self._lock:
            self._stop_unlocked()

            if not blend_path.exists():
                raise FileNotFoundError(f"No .blend file found at {blend_path}")

            from werkzeug.serving import make_server
            from explorer.server import create_app

            port = _free_port(preferred_port)
            app = create_app(project_dir, blend_path)
            session = app.config.get("SESSION")

            srv = make_server("127.0.0.1", port, app, threaded=True)
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()

            self.server = srv
            self.session = session
            self.thread = t
            self.port = port
            self.slug = slug

            log(f"Explorer live for {slug} at http://127.0.0.1:{port}/")
            return {
                "ok": True,
                "url": f"http://127.0.0.1:{port}/",
                "port": port,
                "slug": slug,
            }

    def _stop_unlocked(self):
        if self.server:
            try:
                self.server.shutdown()
            except Exception as exc:
                log(f"Error shutting down explorer HTTP server: {exc}")
            self.server = None

        if self.session:
            try:
                self.session.shutdown()
            except Exception as exc:
                log(f"Error shutting down explorer Blender session: {exc}")
            self.session = None

        self.thread = None
        self.port = None
        self.slug = None

    def stop(self) -> dict:
        with self._lock:
            self._stop_unlocked()
            log("Explorer stopped")
            return {"ok": True}

    def status(self) -> dict:
        with self._lock:
            active = self.server is not None and self.port is not None
            return {
                "active": active,
                "slug": self.slug,
                "port": self.port,
                "url": f"http://127.0.0.1:{self.port}/" if active else None,
            }


if __name__ == '__main__':
    Server().run()

