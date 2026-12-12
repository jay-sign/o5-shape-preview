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
    world.py            the generation workflow and AI orchestration
    shape_reporting.py  the Reporter contract JsonReporter implements
    project_store.py    project.json and everything else on disk
"""

import os
import sys
import hashlib
import json
import re
import shutil
import threading
import time
import traceback
from pathlib import Path
from typing import Any
from uuid import uuid4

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

# Deferred imports: world and ai import heavy physics/ML engines (which take 7-8s to initialize).
# Importing them on-demand inside build/resume makes server startup instantaneous (~0.15s).
from project import Project
from shape_reporting import Reporter, format_arg, format_result
from project_store import ProjectStore
from shape_naming import derive_world_name, extract_world_name_from_design
from utils.json_utils import safe_json_dumps
from workflows.registry import default_registry


# ═══════════════════════════════════════════════════════════════════════════
# I/O
# ═══════════════════════════════════════════════════════════════════════════
_stdout_lock = threading.Lock()


def emit(obj: dict):
    """Write one JSON object to stdout. Thread-safe and never raises."""
    with _stdout_lock:
        try:
            line = safe_json_dumps(obj, default=str, ensure_ascii=False)
            _REAL_STDOUT.write(line + '\n')
            _REAL_STDOUT.flush()
        except Exception:
            # Almost always an un-encodable character; retry with escapes rather
            # than dropping the event.
            try:
                line = safe_json_dumps(obj, default=str, ensure_ascii=True)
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

def _activity_detail(value, max_chars: int = 12000) -> str:
    """Serialize one expanded tool input/result without letting a log explode."""
    if value is None:
        return ""
    if isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value, ensure_ascii=False, indent=2, default=str)
        except Exception:
            text = repr(value)
    if len(text) > max_chars:
        text = text[:max_chars] + "\n… [detail shortened]"
    return text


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


_WORLD_REQUEST = re.compile(
    r"^\s*(?:please\s+)?(?:create|build|make|generate|new|replace|rebuild|regenerate|redo|set\s*up)\s+"
    r"(?:me\s+)?(?:a\s+|an\s+|the\s+|my\s+)?(?:new\s+|fresh\s+|different\s+)?"
    r"(?:scene|world|environment)\b", re.I)


def _is_world_request(prompt: str | None) -> bool:
    """True when the prompt is asking to (re)build the project's world rather than run an experiment in it."""
    return bool(_WORLD_REQUEST.match(prompt or ""))


_CONTINUATION_RE = re.compile(
    r"^\s*(?:please\s+)?(?:continue|resume|keep\s+going|carry\s+on|go\s+on|finish(?:\s+it|\s+this|\s+up)?|"
    r"pick\s+up\s+where\s+(?:you|we)\s+left\s+off|try\s+again)(?:\s+please)?[\s.!?]*$",
    re.I,
)


def _is_continuation_request(prompt: str | None) -> bool:
    """True when a short message is asking to continue an existing experiment rather than start a brand-new one."""
    return bool(_CONTINUATION_RE.match((prompt or "").strip()))


SNAPSHOT_KEEP = 300


def _prune_snapshots(directory: Path, keep: int = SNAPSHOT_KEEP) -> None:
    """Keep only the newest `keep` snapshots so the log's image history cannot grow without bound."""
    try:
        files = [f for f in directory.iterdir() if f.is_file()]
        if len(files) <= keep:
            return
        files.sort(key=lambda f: f.stat().st_mtime)
        for old in files[: len(files) - keep]:
            try:
                old.unlink()
            except OSError:
                pass
    except OSError:
        pass


def _snapshot_image(p: Path, project_dir: Path | None, prefix: str = "snap", exp_dir: Path | None = None) -> str | None:
    """
    Saves a persistent copy of an image into `.snapshots` so that
    subsequent iterations overwriting the same filename (e.g. preview_perspective.png)
    do not overwrite historical log renders or trigger stale browser cache collisions.
    When exp_dir is provided, saves inside exp_dir / ".snapshots" and returns the path
    relative to project_dir (e.g. 'experiments/<id>/.snapshots/snap_...').
    """
    target_dir = exp_dir if (exp_dir and Path(exp_dir).is_dir()) else project_dir
    if not target_dir:
        return _normalize_image_path(p, project_dir)
    try:
        if not p.is_file() or p.stat().st_size == 0:
            return None

        # If it's already inside .snapshots or snapshots, don't duplicate
        try:
            rel = p.resolve().relative_to(target_dir.resolve())
            rel_str = str(rel).replace("\\", "/")
            if rel_str.startswith(".snapshots/") or rel_str.startswith("snapshots/"):
                if project_dir and target_dir != project_dir:
                    try:
                        return str(p.resolve().relative_to(project_dir.resolve())).replace("\\", "/")
                    except ValueError:
                        pass
                return rel_str
        except ValueError:
            pass

        snapshots_dir = target_dir / ".snapshots"
        snapshots_dir.mkdir(parents=True, exist_ok=True)

        clean_prefix = re.sub(r'[^a-zA-Z0-9_-]', '_', str(prefix))
        stem = p.stem[:30]
        ext = p.suffix.lower()
        # Unique per source file and version, so two long names sharing a 30-char stem never collide.
        try:
            st = p.stat()
            ident = f"{p.resolve()}|{st.st_mtime_ns}|{st.st_size}"
        except OSError:
            ident = str(p)
        digest = hashlib.sha1(ident.encode("utf-8", "replace")).hexdigest()[:8]
        snap_name = f"{clean_prefix}_{stem}_{digest}{ext}"
        snap_path = snapshots_dir / snap_name

        try:
            if not snap_path.exists():
                shutil.copy2(p, snap_path)
                _prune_snapshots(snapshots_dir)
            if project_dir:
                try:
                    rel_proj = snap_path.resolve().relative_to(project_dir.resolve())
                    return str(rel_proj).replace("\\", "/")
                except ValueError:
                    pass
            rel_path = snap_path.resolve().relative_to(target_dir.resolve())
            return str(rel_path).replace("\\", "/")
        except Exception as exc:
            log(f"Failed to copy snapshot for {p.name}: {exc}")
            return _normalize_image_path(p, project_dir)
    except Exception as exc:
        log(f"Error in _snapshot_image: {exc}")
        return _normalize_image_path(p, project_dir)


def _produced_artifacts(result: Any) -> list[str]:
    """File names a tool says it created in the experiment's artifacts folder (workflows return JSON with `artifacts`/`video`).

    The UI uses this to show each video or chart under the turn and tool call that made it."""
    output = getattr(result, "output", result)
    if isinstance(output, str):
        text = output.strip()
        if not text.startswith("{"):
            return []
        try:
            output = json.loads(text)
        except ValueError:
            return []
    if not isinstance(output, dict):
        return []
    names: list[str] = []
    for key in ("artifacts", "files", "produced"):
        val = output.get(key)
        if isinstance(val, (list, tuple)):
            names.extend(str(v) for v in val if isinstance(v, str))
    for key in ("video", "video_path", "rendered_video"):
        if isinstance(output.get(key), str):
            names.append(output[key])
    out: list[str] = []
    for n in names:
        base = n.replace("\\", "/").split("/")[-1]
        if base and base not in out:
            out.append(base)
    return out[:40]


def _extract_images_from_tool(name: str, args: dict, result: Any, project_dir: Path | None, call_id: str | None = None, exp_dir: Path | None = None) -> list[str]:
    """Find any image/media paths in tool args/results and return normalized/snapshotted path strings."""
    urls = []
    candidates = []
    arg_candidates: list[str] = []   # named by the model, so they must stay inside the project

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
        if "video" in output and isinstance(output["video"], str):
            candidates.append(output["video"])
        if "video_path" in output and isinstance(output["video_path"], str):
            candidates.append(output["video_path"])
        if "rendered_video" in output and isinstance(output["rendered_video"], str):
            candidates.append(output["rendered_video"])
        if "path" in output and isinstance(output["path"], str):
            candidates.append(output["path"])

    # 3. Check tool args
    if isinstance(args, dict):
        for k in ("path", "image_path", "video_path", "file_path", "filepath", "source_blend", "source", "file"):
            if k in args and isinstance(args[k], str):
                arg_candidates.append(args[k])
        if "files" in args and isinstance(args["files"], (list, tuple)):
            for f in args["files"]:
                if isinstance(f, str):
                    arg_candidates.append(f)

    prefix = f"tool_{call_id}" if call_id else f"tool_{int(time.time() * 1000)}"
    image_exts = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg", ".avif", ".tif", ".tiff"}
    video_exts = {".mp4", ".webm", ".mov", ".mkv", ".avi"}

    for c in [*candidates, *arg_candidates]:
        if not c or not isinstance(c, (str, Path)):
            continue
        p = Path(c)
        if not p.is_absolute():
            base_dir = exp_dir if (exp_dir and Path(exp_dir).is_dir()) else project_dir
            if base_dir:
                p = (base_dir / p).resolve()
        if c in arg_candidates and c not in candidates and project_dir is not None:
            try:
                p.resolve().relative_to(Path(project_dir).resolve())
            except ValueError:
                continue
        if p.exists() and p.is_file():
            ext = p.suffix.lower()
            if ext in image_exts:
                snap_path = _snapshot_image(p, project_dir, prefix=prefix, exp_dir=exp_dir)
                if snap_path and snap_path not in urls:
                    urls.append(snap_path)
            elif ext in video_exts:
                norm_path = _normalize_image_path(p, project_dir)
                if norm_path and norm_path not in urls:
                    urls.append(norm_path)

    return urls


def _user_message(error: Any) -> str:
    """Translate low-level provider/auth errors into accurate user-facing guidance."""
    text = str(error)
    if text.startswith("No valid credentials found") or "All credentials and models exhausted" in text:
        return (
            "You are not signed in to the configured model provider or all provider accounts reached quota limits. "
            "By default o5 Shape uses Antigravity (`gemini-4-hydrogen-medium`) with automatic backup to zero-login Gemini Web. "
            "Check your network connection or provider credentials and try again."
        )
    if "signed-out sessions cannot run Imagen" in text:
        return (
            "Image generation via Gemini Web requires signed-in cookies. "
            "Run `python ai/auth/gemini_web_auth.py` to add optional cookies, or retry without image generation."
        )
    if "HTTP 401:" in text or "HTTP 403:" in text:
        return (
            f"The model provider rejected the session ({text}). Retry in a moment to refresh or rotate sessions, "
            "or check your configured provider credentials."
        )
    if "HTTP 429:" in text:
        return "The model provider rate-limited the request (HTTP 429). Pause briefly and try again."
    return text


class JsonReporter(Reporter):
    """
    Sends the workflow's progress to Electron, and saves it to project.json.

    Two destinations per event:

        emit()     live, for the UI to render as it happens
        _log_*()   buffered, so reopening a finished project replays it

    The buffer matters: every thought and tool call used to trigger a full
    read-parse-serialize-write of project.json on the build thread, which is
    O(n^2) disk churn as the log grows, and real builds reach 250+ entries.

    Tool calls get one log entry each, updated in place when the result lands, so
    the saved log shows each tool once rather than as a call/result pair.
    """

    FLUSH_INTERVAL = 2.0        # base seconds between disk writes (grows with the log, see _interval)
    PROJECT_LOG_LIMIT = 400     # project.json keeps a recent summary; the full log lives in the experiment's activity.json
    FLUSH_EVERY = 25            # ...or this many buffered changes, whichever first

    def __init__(self, request_id: int, store: ProjectStore):
        self.request_id = request_id
        self.store = store
        self.project_dir: Path | None = None

        self._entries: list[dict] = []
        self._index: dict[str, dict] = {}      # call_id -> its entry
        self._experiment_entries: list[dict] | None = None
        self._experiment_index: dict[str, dict] = {}
        self._raw_args_map: dict[str, dict] = {}
        self._experiment_log_path: Path | None = None
        self._lock = threading.Lock()
        self._pending = 0
        self._last_flush = time.time()
        self._blend_emitted = False
        self._last_artifacts_sig: tuple | None = None
        self._artifacts_lock = threading.Lock()
        self.project_slug: str | None = None
        self.experiment_id: str | None = None
        self.experiment_dir: Path | None = None
        self.experiment_chat = False
        self.workflow_id: str | None = None
        self.run_id: str | None = None
        self.env = None
        self._base_duration = 0.0
        self._accumulated_text: list[str] = []
        self._segment_text: list[str] = []   # the model message currently streaming (saved as one entry)
        self._turn = 0                        # number of user_turn entries so far; stamped on every entry

    def bind(self, env):
        self.env = env
        self.project_dir = env.project_dir
        self.project_slug = getattr(env, 'project_slug', None)
        self._base_duration = float(getattr(env, '_base_duration', 0.0) or 0.0)
        if bool(getattr(env, 'is_resumed', False)) and self.project_dir:
            try:
                p_data = self.store.read(self.project_dir) or {}
                past_log = p_data.get('log') or []
                if past_log and isinstance(past_log, list):
                    with self._lock:
                        self._entries = [dict(e) for e in past_log]
                        self._index = {
                            e.get('call_id'): e for e in self._entries
                            if isinstance(e, dict) and e.get('call_id')
                        }
                        self._turn = sum(1 for e in self._entries if isinstance(e, dict) and e.get('type') == 'user_turn')
            except Exception as exc:
                log(f"Warning: could not restore past log entries on resume: {exc}")

    def bind_experiment(self, experiment):
        """Scope the activity stream to the experiment that is currently running."""
        prev_experiment_id = self.experiment_id
        new_experiment_id = getattr(experiment, 'id', None)
        self.experiment_dir = Path(experiment.dir)
        self.experiment_id = new_experiment_id
        self._experiment_log_path = Path(experiment.dir) / "activity.json"
        try:
            previous = None
            if self._experiment_log_path.is_file():
                loaded = json.loads(self._experiment_log_path.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    previous = [dict(entry) for entry in loaded if isinstance(entry, dict)]
            else:
                legacy_path = Path(experiment.dir) / "chat.json"
                if legacy_path.is_file():
                    legacy = json.loads(legacy_path.read_text(encoding="utf-8"))
                    if isinstance(legacy.get("log"), list):
                        previous = [dict(entry) for entry in legacy["log"] if isinstance(entry, dict)]
        except Exception as exc:
            log(f"Warning: could not restore experiment activity log: {exc}")
            previous = None

        with self._lock:
            if previous is not None:
                self._experiment_entries = previous
                self._turn = sum(1 for e in previous if e.get('type') == 'user_turn')
            elif bool(getattr(self.env, "is_resumed", False)):
                # A legacy project log is aggregate data, so don't mislabel it
                # as activity for this experiment when no scoped log exists.
                self._experiment_entries = []
            else:
                # A fresh run can have useful world-generation events before
                # World creates and binds its Experiment object.
                self._experiment_entries = list(self._entries)
                self._turn = sum(1 for e in self._experiment_entries if e.get('type') == 'user_turn')
            self._experiment_index = {
                entry.get("call_id"): entry for entry in self._experiment_entries
                if entry.get("call_id")
            }

        # Persist early events too, including any world-generation work that
        # happened before the experiment folder was created.
        self._persist_experiment_activity()

        on_bound = getattr(self.env, "_on_experiment_bound", None)
        if callable(on_bound):
            try:
                on_bound(experiment)
            except Exception as exc:
                log(f"Warning: experiment conversation migration hook failed: {exc}")

        if (
            prev_experiment_id in (None, 'world_setup')
            and new_experiment_id
            and new_experiment_id != 'world_setup'
        ):
            if not bool(getattr(self.env, "is_resumed", False)) and self.project_dir:
                try:
                    existing_proj = self.store.read(self.project_dir, filename="project.json") or {}
                    proj_updates = {}
                    if self._entries:
                        proj_updates["log"] = []
                    if existing_proj.get("status") == "generating":
                        has_world = self.store.primary_world_path(self.project_dir) is not None
                        proj_updates["status"] = "complete" if has_world else "ready"
                    if proj_updates:
                        self.store.update(self.project_dir, filename="project.json", **proj_updates)
                except Exception:
                    pass
            if self.project_slug:
                exp_title = ""
                try:
                    meta = self.store.read(self.experiment_dir, filename="experiment.json") or {}
                    exp_title = str(meta.get("title") or meta.get("prompt") or "").strip()
                    if meta.get("status") != "generating":
                        self.store.update(self.experiment_dir, filename="experiment.json", status="generating")
                except Exception:
                    pass
                self._emit('chat_rebound', {
                    'slug': self.project_slug,
                    'old_experiment_id': prev_experiment_id or 'world_setup',
                    'experiment_id': new_experiment_id,
                    'chat_id': new_experiment_id,
                    'experiment_path': str(self.experiment_dir),
                    'title': exp_title,
                    'is_world': False,
                })
            self.emit_artifacts_snapshot(force=True)

    # -- Model output -------------------------------------------------------

    def thought(self, topic):
        self._add({'type': 'thought', 'text': topic, 'time': time.time()})
        self._emit('thought', {'topic': topic})

    def text(self, chunk):
        if not chunk:
            return
        with self._lock:
            self._accumulated_text.append(str(chunk))
            self._segment_text.append(str(chunk))
        self._emit('text', {'content': chunk})

    def flush_text(self):
        """Save the message the model just wrote as its own log entry, so the transcript keeps
        what was said between tool calls in order (tools group between messages)."""
        with self._lock:
            body = ''.join(self._segment_text).strip()
            self._segment_text = []
        if body:
            self._add({'type': 'assistant_text', 'text': body, 'time': time.time()})

    def get_accumulated_text(self) -> str:
        with self._lock:
            return ''.join(self._accumulated_text)

    def get_clean_summary_text(self) -> str:
        """Return final summary prose, excluding leaked transient error banners and intermediate dumps."""
        _noise = {
            "I encountered an error doing what you asked. Could you try again?",
            "Sorry, something went wrong. Please try your request again.",
            "I seem to be encountering an error. Can I try something else for you?",
        }
        with self._lock:
            entries = list(self._experiment_entries if self._experiment_entries is not None else self._entries)
            raw_acc = ''.join(self._accumulated_text)

        if entries:
            last_tool_idx = -1
            for idx, e in enumerate(entries):
                if isinstance(e, dict) and e.get('type') == 'tool':
                    last_tool_idx = idx
            tail_segments = [
                str(e.get('text') or '').strip()
                for e in entries[last_tool_idx + 1:]
                if isinstance(e, dict) and e.get('type') == 'assistant_text'
                and str(e.get('text') or '').strip() not in _noise
            ]
            if tail_segments:
                return "\n\n".join(s for s in tail_segments if s)
            all_segments = [
                str(e.get('text') or '').strip()
                for e in entries
                if isinstance(e, dict) and e.get('type') == 'assistant_text'
                and str(e.get('text') or '').strip() not in _noise
            ]
            if all_segments:
                return all_segments[-1]

        cleaned = raw_acc.strip()
        for msg in _noise:
            cleaned = cleaned.replace(msg, "").strip()
        return cleaned

    def emit_artifacts_snapshot(self, *, force: bool = False) -> list[dict]:
        """Scan active experiment or project deliverables and emit ``artifacts_updated`` on disk changes."""
        store = getattr(self, 'store', None)
        project_dir = getattr(self, 'project_dir', None)
        if not store or not project_dir:
            return []
        project_path = Path(project_dir)
        if not project_path.is_dir():
            return []
        exp_dir_val = getattr(self, 'experiment_dir', None)
        exp_path = Path(exp_dir_val) if exp_dir_val else None
        is_exp = exp_path is not None and exp_path.is_dir() and exp_path != project_path

        try:
            artifacts_list = (
                store.scan_experiment_artifacts(project_path, exp_path)
                if is_exp else store.scan_world_artifacts(project_path)
            )
        except Exception:
            return []

        sig = tuple((a.get('relative_path'), a.get('size', 0), a.get('mtime_ms', 0)) for a in artifacts_list)
        lock = getattr(self, '_artifacts_lock', None) or getattr(self, '_lock', None)
        if lock is not None:
            with lock:
                if not force and sig == getattr(self, '_last_artifacts_sig', None):
                    return artifacts_list
                self._last_artifacts_sig = sig
        else:
            if not force and sig == getattr(self, '_last_artifacts_sig', None):
                return artifacts_list
            self._last_artifacts_sig = sig

        scan_dir = exp_path if is_exp else project_path
        blend_file = store.blend_for(scan_dir) or (store.blend_for(project_path) if is_exp else None)
        glb_file = store.glb_for(scan_dir) or (store.glb_for(project_path) if is_exp else None)
        primary_world = store.primary_world_path(project_path)
        exp_id = getattr(self, 'experiment_id', None) or ('world_setup' if not is_exp else exp_path.name)
        self._emit('artifacts_updated', {
            'slug': getattr(self, 'project_slug', None) or project_path.name,
            'experiment_id': exp_id,
            'chat_id': exp_id,
            'experiment_path': str(scan_dir),
            'project_dir': str(project_path),
            'artifacts_list': artifacts_list,
            'artifacts': [a['name'] for a in artifacts_list],
            'has_blend': blend_file is not None,
            'blend_path': str(blend_file) if blend_file else None,
            'has_glb': glb_file is not None,
            'glb_path': str(glb_file) if glb_file else None,
            'has_scene': bool(blend_file or glb_file or primary_world),
        })
        return artifacts_list

    def text_done(self):
        self.flush_text()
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
                if not p.is_absolute():
                    base = self.experiment_dir if (self.experiment_dir and self.experiment_dir.is_dir()) else self.project_dir
                    if base:
                        p = (base / p).resolve()
                if p.exists() and p.is_file():
                    snap_path = _snapshot_image(p, self.project_dir, prefix=f"design_{kind}_{attempt}", exp_dir=self.experiment_dir)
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
        self.emit_artifacts_snapshot()

    # -- Tools --------------------------------------------------------------

    def tool_started(self, call_id, name, args):
        self.flush_text()
        self._raw_args_map[call_id] = dict(args)
        preview = {key: format_arg(value) for key, value in args.items()}
        input_detail = _activity_detail(args)
        started_at = time.time()
        media_paths = _extract_images_from_tool(name, dict(args), None, self.project_dir, call_id=call_id, exp_dir=self.experiment_dir)
        entry_data = {'type': 'tool', 'call_id': call_id, 'name': name,
                      'args': preview, 'input': input_detail,
                      'status': 'running', 'time': started_at}
        if media_paths:
            entry_data['images'] = media_paths
        self._add(entry_data, call_id=call_id)
        emit_payload = {'call_id': call_id, 'name': name, 'args': preview,
                        'input': input_detail, 'time': started_at}
        if media_paths:
            emit_payload['images'] = media_paths
        self._emit('tool_call', emit_payload)

    def tool_finished(self, call_id, name, *, elapsed=None, result=None,
                      error=None, skipped=False):
        raw_args = self._raw_args_map.pop(call_id, {})
        images = _extract_images_from_tool(name, raw_args, result, self.project_dir, call_id=call_id, exp_dir=self.experiment_dir)

        if skipped:
            self._update(call_id, elapsed=0.0, skipped=True, status='skipped')
            self._emit('tool_result',
                       {'call_id': call_id, 'name': name, 'skipped': True})
            return

        took = round(elapsed, 2) if elapsed is not None else None
        result_preview = format_result(result) if result is not None else ''
        if len(result_preview) > 4000:
            result_preview = result_preview[:4000] + '…'
        result_detail = _activity_detail(getattr(result, 'output', result))

        produced = _produced_artifacts(result)
        fields = {
            'elapsed': took,
            'status': 'failed' if error else 'done',
            'preview': result_preview,
            'result_detail': result_detail,
        }
        if error:
            fields['error'] = error
        if images:
            fields['images'] = images
        if produced:
            fields['produced'] = produced
        self._update(call_id, **fields)

        emit_data = {
            'call_id': call_id,
            'name': name,
            'elapsed': took,
            'preview': result_preview,
            'result_detail': result_detail,
            'error': error,
        }
        if images:
            emit_data['images'] = images
        if produced:
            emit_data['produced'] = produced

        self._emit('tool_result', emit_data)
        self.emit_artifacts_snapshot()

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
        log(f"Phase: {phase}" + (f" ({note})" if note else ""))
        self._add({'type': 'phase', 'phase': phase, 'note': note, 'active': True, 'time': time.time()})
        self._emit('phase_started', {'phase': phase, 'note': note, 'active': True})

    def phase_ended(self, phase=None, ok=True):
        self._emit('phase_ended', {'phase': phase, 'ok': bool(ok), 'time': time.time()})

    def phase_progress(self, phase, note="", detail="", progress=None):
        payload = {'phase': phase, 'note': note, 'detail': detail, 'progress': progress, 'time': time.time()}
        self._emit('phase_progress', payload)

    def step_progress(self, call_id=None, name="", detail="", progress=None, eta_s=None):
        payload = {'call_id': call_id, 'name': name, 'detail': detail, 'progress': progress, 'eta_s': eta_s, 'time': time.time()}
        self._emit('step_progress', payload)

    def draft_ready(self, name, path, note="Draft"):
        self._emit('draft_ready', {'name': name, 'path': path, 'note': note, 'time': time.time()})

    def review_updated(self, review_data: dict):
        self._add({'type': 'review', 'review': review_data, 'time': time.time()})
        self._emit('review_updated', {'review': review_data})

    def user_turn(self, prompt: str, files: list[str] | None = None):
        entry = {'type': 'user_turn', 'text': prompt, 'time': time.time()}
        if files:
            entry['files'] = files
        self._add(entry)
        self._emit('user_turn', {'prompt': prompt, 'files': files or [], 'time': time.time()})

    def user_guidance(self, message: str, files: list[str] | None = None):
        entry = {'type': 'user_guidance', 'text': message, 'time': time.time()}
        if files:
            entry['files'] = files
        self._add(entry)
        self._emit('user_guidance', {'message': message, 'files': files or [], 'time': time.time()})

    def ask_question(self, q_data: dict):
        log(f"Waiting for user input: {q_data.get('question') or q_data.get('prompt')}")
        entry = {
            'type': 'ask',
            'msg_type': q_data.get('type') or 'ask',
            'isHeavy': bool(q_data.get('isHeavy')),
            'remember': bool(q_data.get('remember')),
            'id': q_data.get('id'),
            'question': q_data.get('question') or q_data.get('prompt'),
            'prompt': q_data.get('prompt') or q_data.get('question'),
            'options': q_data.get('options') or [],
            'status': 'waiting_input',
            'time': q_data.get('time') or time.time(),
        }
        self._add(entry, call_id=q_data.get('id'))
        self._emit('ask_question', q_data)

    def question_answered(self, q_id: str, answer: str):
        log(f"User answered question {q_id}: {answer}")
        self._update(q_id, status='answered', answer=answer)
        self._emit('question_answered', {'id': q_id, 'answer': answer})

    def continuation_started(self, instruction: str, duration: float | None = None, files: list[str] | None = None):
        base_dur = duration if duration is not None else getattr(self.env, '_base_duration', self._base_duration)
        entry = {'type': 'continuation', 'text': instruction, 'time': time.time()}
        if files:
            entry['files'] = files
        if base_dur and base_dur > 0:
            entry['duration'] = float(base_dur)
        self._add(entry)
        emit_payload = {'instruction': instruction, 'files': files or [], 'time': time.time()}
        if base_dur and base_dur > 0:
            emit_payload['duration'] = float(base_dur)
        self._emit('continuation', emit_payload)

    def warning(self, message):
        log(f"Warning: {message}")
        self._add({'type': 'warning', 'text': message, 'time': time.time()})
        self._emit('warning', {'message': message})

    # Older call sites (and workflows) use these names; they all surface the same warning.
    warn = warning
    log_warning = warning

    # -- Buffered log -------------------------------------------------------

    def _emit(self, event: str, data: dict):
        payload = dict(data)
        if self.run_id:
            payload.setdefault('run_id', self.run_id)
        if self._turn > 0:
            payload.setdefault('turn', self._turn)
        emit({'id': self.request_id, 'event': event, 'data': payload})

    def _add(self, entry: dict, call_id: str | None = None):
        with self._lock:
            if entry.get('type') == 'user_turn':
                self._turn += 1
            entry.setdefault('turn', self._turn)
            self._entries.append(entry)
            if self._experiment_entries is not None:
                self._experiment_entries.append(entry)
            if call_id:
                self._index[call_id] = entry
                if self._experiment_entries is not None:
                    self._experiment_index[call_id] = entry
            self._pending += 1
            force_flush = entry.get('type') in (
                'user_turn', 'user_guidance', 'continuation', 'assistant_text', 'ask', 'review', 'warning'
            )
        self.flush(force=force_flush)

    def _update(self, call_id: str, **fields):
        with self._lock:
            entries = []
            for entry in (self._index.get(call_id), self._experiment_index.get(call_id)):
                if entry is not None and all(entry is not existing for existing in entries):
                    entries.append(entry)
            if not entries:
                return
            for entry in entries:
                entry.update(fields)
            self._pending += 1
            force_flush = 'status' in fields
        self.flush(force=force_flush)

    def _persist_experiment_activity(self, snapshot=None):
        if not self._experiment_log_path:
            return
        if snapshot is None:
            with self._lock:
                if self._experiment_entries is None:
                    return
                snapshot = [dict(entry) for entry in self._experiment_entries]
        try:
            from atomic_io import write_text_atomic
            write_text_atomic(self._experiment_log_path, safe_json_dumps(snapshot, indent=2) + "\n", encoding="utf-8")
        except Exception as exc:
            log(f"Failed to persist experiment activity log: {exc}")

    def _interval(self) -> float:
        """Rewriting the whole log gets costlier as it grows, so write less often: 2s, +1s per 150 entries, max 10s."""
        size = len(self._experiment_entries if self._experiment_entries is not None else self._entries)
        return min(10.0, self.FLUSH_INTERVAL + size / 150.0)

    def flush(self, force: bool = False):
        """Write the buffered log into project.json (for world_setup) or experiment activity.json."""
        with self._lock:
            if self._pending == 0 or self.project_dir is None:
                return
            if not force and (self._pending < self.FLUSH_EVERY and
                              time.time() - self._last_flush < self._interval()):
                return
            # Copy inside the lock; once scoped to an experiment, keep project.json["log"] isolated.
            project_activity_snapshot = (
                [dict(entry) for entry in self._entries]
                if self._experiment_log_path is None else None
            )
            experiment_activity_snapshot = (
                [dict(entry) for entry in self._experiment_entries]
                if self._experiment_entries is not None else None
            )
            snapshot = (
                [
                    {key: value for key, value in entry.items() if key not in ('input', 'result_detail')}
                    for entry in project_activity_snapshot
                ]
                if project_activity_snapshot is not None else None
            )
            self._pending = 0
            self._last_flush = time.time()

        if snapshot is not None:
            try:
                self.store.update(self.project_dir, log=snapshot)
            except Exception as exc:
                log(f"Failed to persist activity log: {exc}")

        if self._experiment_log_path and experiment_activity_snapshot is not None:
            self._persist_experiment_activity(experiment_activity_snapshot)

        self.emit_artifacts_snapshot(force=bool(force))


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
        self.workflow_registry = default_registry()
        self.current_env: Any | None = None
        self.build_thread: threading.Thread | None = None
        self._build_lock = threading.Lock()
        self.current_run_id: str | None = None
        self._early_guidance: list[dict[str, Any]] = []
        self._early_guidance_run_id: str | None = None
        self._early_cancel_run_id: str | None = None
        self._early_guidance_lock = threading.Lock()
        self.service_enabled = True
        self.explorer_mgr = ExplorerManager()
        self._auth_flows_lock = threading.Lock()
        self._auth_flows: dict[str, Any] = {}

    def _watch_artifacts(self, stop_event: threading.Event, reporter: Any) -> None:
        """Poll active run outputs on disk so the Artifacts panel updates within ~1s."""
        while not stop_event.wait(1.0):
            try:
                if reporter and hasattr(reporter, 'emit_artifacts_snapshot'):
                    reporter.emit_artifacts_snapshot()
            except Exception:
                pass

    def _start_build_thread(self, target, run_id: str, workflow_id: str | None, req_id: int, fail_fn):
        """Atomically verify no build is active, clear cancel state, and launch the worker thread."""
        from shape_tools.runner import reset_cancelled
        with self._build_lock:
            if self.build_thread is not None and self.build_thread.is_alive():
                if self.current_env is None or getattr(self.current_env, '_cancelled', False):
                    self.build_thread.join(timeout=2.0)
                if self.build_thread.is_alive():
                    return fail_fn('A build is already running')
            reset_cancelled()
            self._arm_early_guidance(run_id)
            self.build_thread = threading.Thread(target=target, daemon=True)
            self.build_thread.start()
        return {'started': True, 'workflow_id': workflow_id, 'run_id': run_id, 'job_id': req_id}

    def _arm_early_guidance(self, run_id: str) -> None:
        """Prepare early-steering and early-cancel buffers before emitting build_started."""
        with self._early_guidance_lock:
            self._early_guidance = []
            self._early_guidance_run_id = run_id
            self._early_cancel_run_id = None
            self.current_run_id = run_id

    def _bind_active_env(self, run_id: str, env: Any) -> None:
        """Atomically bind the active build World and flush any early steering or early cancel."""
        with self._early_guidance_lock:
            self.current_env = env
            self.current_run_id = run_id
            pending = list(self._early_guidance) if self._early_guidance_run_id == run_id else []
            early_cancel = (self._early_cancel_run_id == run_id)
            if self._early_guidance_run_id == run_id:
                self._early_guidance.clear()
            if early_cancel:
                self._early_cancel_run_id = None
        if early_cancel and env is not None and hasattr(env, 'cancel'):
            log("Applying buffered early cancel before build loop start")
            env.cancel()
        if env is not None and hasattr(env, 'inject_guidance'):
            for item in pending:
                log(f"Flushing buffered early user guidance: {item['message']}")
                env.inject_guidance(item['message'], files=item.get('files') or [])

    def _clear_active_env(self, run_id: str) -> None:
        """Clear active build references and report any unconsumed steering for run_id."""
        unconsumed: list[dict[str, Any]] = []
        with self._early_guidance_lock:
            is_owner = (self.current_run_id == run_id)
            env = self.current_env if is_owner else None
            if is_owner:
                self.current_env = None
                self.current_run_id = None
            if self._early_guidance_run_id == run_id:
                unconsumed.extend(self._early_guidance)
                self._early_guidance.clear()
                self._early_guidance_run_id = None
            if self._early_cancel_run_id == run_id:
                self._early_cancel_run_id = None
        if env is not None and hasattr(env, '_drain_pending_guidance'):
            try:
                unconsumed.extend(env._drain_pending_guidance() or [])
            except Exception:
                pass
        if unconsumed:
            emit({
                'id': 0,
                'event': 'guidance_unconsumed',
                'data': {'run_id': run_id, 'items': unconsumed},
            })

        # Warm up heavy simulation modules in background so user builds start immediately
        def _warmup():
            try:
                from world import World
                from ai import AgentCancelled
            except Exception:
                pass
        threading.Thread(target=_warmup, daemon=True).start()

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
            'experiment_message': self._experiment_chat_message,
            'cancel':          self._cancel,
            'send_guidance':   self._send_guidance,
            'cancel_guidance': self._cancel_guidance,
            'resume_build':    self._resume_build,
            'continue_build':  self._resume_build,
            'get_project':     self._get_project,
            'list_projects':   self._list_projects,
            'delete_project':  self._delete_project,
            'rename_project':  self._rename_project,
            'create_project':  self._create_project,
            'open_project':    self._open_project,
            'list_chats':      self._list_chats,
            'list_experiments': self._list_chats,
            'new_chat':        self._new_chat,
            'new_experiment':  self._new_chat,
            'get_chat':        self._get_chat,
            'get_experiment':  self._get_chat,
            'delete_chat':     self._delete_chat,
            'delete_experiment': self._delete_chat,
            'start_explorer':  self._start_explorer,
            'stop_explorer':   self._stop_explorer,
            'explorer_status': self._explorer_status,
            'get_compute_config': self._get_compute_config,
            'set_compute_config': self._set_compute_config,
            'test_compute_connection': self._test_compute_connection,
            'get_ai_config': self._get_ai_config,
            'set_ai_config': self._set_ai_config,
            'start_provider_auth': self._start_provider_auth,
            'cancel_provider_auth': self._cancel_provider_auth,
            'submit_gemini_web_cookies': self._submit_gemini_web_cookies,
            'set_active_provider_account': self._set_active_provider_account,
            'remove_provider_account': self._remove_provider_account,
            'get_app_info':    self._get_app_info,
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
        if env is None:
            return None
        return getattr(env, 'project_slug', None) or getattr(getattr(env, 'project', None), 'slug', None) or getattr(env, 'slug', None)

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
                    self.service_enabled = enabled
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
            self.store.projects_dir.mkdir(parents=True, exist_ok=True)
            os.environ.setdefault("O5_CREDS_DIR", str(self.store.base_dir / ".credentials"))
            def _bg_migrate():
                try:
                    self.store.migrate_all(active_slug=self.active_slug)
                    self._list_projects(0, {})
                except Exception as exc:
                    log(f"Background migration warning: {exc}")
            threading.Thread(target=_bg_migrate, daemon=True).start()
        log(f"Data dir set to: {path}")
        emit({'id': req_id, 'result': 'ok'})

        # The renderer expects the project list to arrive without asking.
        self._list_projects(0, {})
        self._emit_ai_config_updated()
        self._check_service_status()
        threading.Thread(target=self._backfill_account_avatars, daemon=True).start()

    def _backfill_account_avatars(self):
        if os.environ.get("O5_ISOLATE_CREDS", "").strip().lower() in ("1", "true", "yes"):
            return
        try:
            from ai.auth.antigravity_auth import backfill_antigravity_avatar
            from ai.config_store import resolve_provider_creds_dirs
            updated = False
            for d in resolve_provider_creds_dirs("ANTIGRAVITY", base_dir=self.store.base_dir):
                if not d.is_dir():
                    continue
                for path in sorted(d.glob("*.json")):
                    try:
                        if backfill_antigravity_avatar(path):
                            updated = True
                    except Exception:
                        pass
            if updated:
                self._emit_ai_config_updated()
        except Exception:
            pass

    def _get_app_info(self, req_id, _params):
        emit({
            'id': req_id,
            'result': {
                'data_dir': str(self.store.base_dir),
                'projects_dir': str(self.store.projects_dir),
                'creds_dir': str(Path(os.environ.get('O5_CREDS_DIR') or (self.store.base_dir / '.credentials'))),
            },
        })

    def _emit_ai_config_updated(self, cfg: dict[str, Any] | None = None):
        try:
            from ai.config_store import masked_ai_config
            snap = masked_ai_config(cfg, base_dir=self.store.base_dir)
            emit({'event': 'ai_config_updated', 'data': snap})
            return snap
        except Exception as exc:
            log(f"Failed to build AI config snapshot: {exc}")
            return None

    def _get_ai_config(self, req_id, _params):
        from ai.config_store import masked_ai_config
        snap = masked_ai_config(base_dir=self.store.base_dir)
        emit({'id': req_id, 'result': snap})

    def _set_ai_config(self, req_id, params):
        from ai import clear_provider_cooldowns
        from ai.config_store import masked_ai_config, save_ai_config
        try:
            cfg = save_ai_config(params or {}, base_dir=self.store.base_dir)
            clear_provider_cooldowns()
            snap = masked_ai_config(cfg, base_dir=self.store.base_dir)
            emit({'id': req_id, 'result': snap})
            emit({'event': 'ai_config_updated', 'data': snap})
        except Exception as exc:
            emit({'id': req_id, 'error': str(exc)})

    def _set_active_provider_account(self, req_id, params):
        from ai import clear_provider_cooldowns
        from ai.config_store import set_active_provider_account
        p = params or {}
        try:
            snap = set_active_provider_account(
                p.get('provider'),
                p.get('email') or p.get('filename') or '',
                base_dir=self.store.base_dir,
            )
            clear_provider_cooldowns()
            emit({'id': req_id, 'result': snap})
            emit({'event': 'ai_config_updated', 'data': snap})
        except Exception as exc:
            emit({'id': req_id, 'error': str(exc)})

    def _remove_provider_account(self, req_id, params):
        from ai import clear_provider_cooldowns
        from ai.config_store import remove_provider_account
        p = params or {}
        try:
            removed, snap = remove_provider_account(
                p.get('provider'),
                p.get('email') or p.get('filename') or '',
                base_dir=self.store.base_dir,
            )
            clear_provider_cooldowns()
            emit({'id': req_id, 'result': {'removed': removed, 'config': snap}})
            emit({'event': 'ai_config_updated', 'data': snap})
        except Exception as exc:
            emit({'id': req_id, 'error': str(exc)})

    def _submit_gemini_web_cookies(self, req_id, params):
        p = params or {}
        def _worker():
            try:
                from ai import clear_provider_cooldowns
                from ai.auth.gemini_web_auth import verify_and_save_cookies
                from ai.config_store import masked_ai_config, save_ai_config
                raw_cookies = p.get('cookies')
                email_hint = str(p.get('email') or '').strip()
                avatar_url = str(p.get('avatar_url') or '').strip()
                verify = bool(p.get('verify', True))
                cred = verify_and_save_cookies(
                    raw_cookies,
                    base_dir=self.store.base_dir,
                    email_hint=email_hint,
                    avatar_url=avatar_url,
                    verify=verify,
                )
                updates: dict[str, Any] = {'gemini_web': {'primary_account': cred.email}}
                if p.get('activate'):
                    updates['client_type'] = 'GEMINI-WEB'
                cfg = save_ai_config(updates, base_dir=self.store.base_dir)
                clear_provider_cooldowns()
                snap = masked_ai_config(cfg, base_dir=self.store.base_dir)
                emit({'id': req_id, 'result': {'ok': True, 'email': cred.email, 'config': snap}})
                emit({'event': 'ai_config_updated', 'data': snap})
            except Exception as exc:
                emit({'id': req_id, 'error': str(exc)})
        threading.Thread(target=_worker, daemon=True).start()

    def _start_provider_auth(self, req_id, params):
        from ai.config_store import normalize_provider
        p = params or {}
        provider = normalize_provider(p.get('provider'))
        if provider not in ('ANTIGRAVITY', 'CODEX'):
            emit({'id': req_id, 'error': f'Browser OAuth is only used for Antigravity or Codex (got {provider}).'})
            return

        timeout_sec = float(p.get('timeout_sec') or 180.0)
        port_override = p.get('port')

        # Cancel any prior pending OAuth flow for this provider so the callback port is free
        with self._auth_flows_lock:
            stale = [fid for fid, entry in self._auth_flows.items() if entry.get('provider') == provider]
            stale_handles = [self._auth_flows.pop(fid)['handle'] for fid in stale]
        for old in stale_handles:
            try:
                old.cancel()
            except Exception:
                pass

        try:
            if provider == 'ANTIGRAVITY':
                from ai.auth.antigravity_auth import REDIRECT_PORT, start_antigravity_oauth
                handle = start_antigravity_oauth(
                    base_dir=self.store.base_dir,
                    timeout_sec=timeout_sec,
                    port=int(port_override) if port_override is not None else REDIRECT_PORT,
                )
            else:
                from ai.auth.codex_auth import REDIRECT_PORT, start_codex_oauth
                handle = start_codex_oauth(
                    base_dir=self.store.base_dir,
                    timeout_sec=timeout_sec,
                    port=int(port_override) if port_override is not None else REDIRECT_PORT,
                )
        except Exception as exc:
            emit({'id': req_id, 'error': str(exc)})
            return

        flow_id = f"auth_{uuid4().hex[:12]}"
        with self._auth_flows_lock:
            self._auth_flows[flow_id] = {'provider': provider, 'handle': handle}

        def _await_worker():
            from ai import clear_provider_cooldowns
            from ai.auth._oauth_loopback import OAuthCancelledError
            from ai.config_store import masked_ai_config, save_ai_config
            try:
                res = handle.await_result()
                sec_key = 'antigravity' if provider == 'ANTIGRAVITY' else 'codex'
                updates: dict[str, Any] = {sec_key: {'primary_account': res['email']}}
                if p.get('activate'):
                    updates['client_type'] = provider
                cfg = save_ai_config(updates, base_dir=self.store.base_dir)
                clear_provider_cooldowns()
                snap = masked_ai_config(cfg, base_dir=self.store.base_dir)
                emit({
                    'event': 'provider_auth_result',
                    'data': {
                        'flow_id': flow_id,
                        'provider': provider,
                        'ok': True,
                        'email': res['email'],
                        'plan_type': res.get('plan_type', ''),
                        'config': snap,
                    },
                })
                emit({'event': 'ai_config_updated', 'data': snap})
            except Exception as exc:
                emit({
                    'event': 'provider_auth_result',
                    'data': {
                        'flow_id': flow_id,
                        'provider': provider,
                        'ok': False,
                        'cancelled': isinstance(exc, OAuthCancelledError),
                        'error': str(exc),
                    },
                })
            finally:
                with self._auth_flows_lock:
                    self._auth_flows.pop(flow_id, None)

        threading.Thread(target=_await_worker, daemon=True).start()
        emit({
            'id': req_id,
            'result': {
                'flow_id': flow_id,
                'provider': provider,
                'auth_url': handle.auth_url,
                'port': handle.port,
            },
        })

    def _cancel_provider_auth(self, req_id, params):
        p = params or {}
        flow_id = str(p.get('flow_id') or '').strip()
        provider = str(p.get('provider') or '').strip().upper()
        cancelled_count = 0
        handles = []
        with self._auth_flows_lock:
            if flow_id:
                entry = self._auth_flows.pop(flow_id, None)
                if entry:
                    handles.append(entry['handle'])
            elif provider:
                fids = [fid for fid, entry in self._auth_flows.items() if entry.get('provider') == provider]
                for fid in fids:
                    handles.append(self._auth_flows.pop(fid)['handle'])
            else:
                for entry in self._auth_flows.values():
                    handles.append(entry['handle'])
                self._auth_flows.clear()
        for h in handles:
            try:
                h.cancel()
                cancelled_count += 1
            except Exception:
                pass
        emit({'id': req_id, 'result': {'cancelled': cancelled_count > 0, 'count': cancelled_count}})

    def _get_compute_config(self, req_id, _params):
        from tools.compute import load_config, masked_config
        cfg = load_config(self.store.base_dir)
        emit({'id': req_id, 'result': masked_config(cfg)})

    def _set_compute_config(self, req_id, params):
        from tools.compute import clear_provider, masked_config, save_config
        try:
            if (params or {}).get('disconnect'):
                cfg = clear_provider((params or {}).get('provider'), base_dir=self.store.base_dir)
            else:
                cfg = save_config(params or {}, base_dir=self.store.base_dir)
            if self.current_env is not None and hasattr(self.current_env, 'compute_policy'):
                self.current_env.compute_policy = cfg.get('policy')
            emit({'id': req_id, 'result': masked_config(cfg)})
        except Exception as exc:
            emit({'id': req_id, 'error': str(exc)})

    def _test_compute_connection(self, req_id, params):
        def _probe():
            try:
                from tools.compute import test_connection
                res = test_connection(params or None, base_dir=self.store.base_dir)
                emit({'id': req_id, 'result': res})
            except Exception as exc:
                emit({'id': req_id, 'error': str(exc)})
        threading.Thread(target=_probe, daemon=True).start()

    def _experiment_chat_message(self, req_id, params):
        """Unified conversational entry point: routes message turns to the Main Chat Agent."""
        return self._build(req_id, params)

    def _pick_continuation_experiment(self, exp_dirs: list[Path]) -> str | None:
        """Pick the best existing experiment to continue (preferring interrupted/cancelled/failed runs)."""
        if not exp_dirs:
            return None
        candidates = []
        priority_statuses = {"interrupted", "cancelled", "error", "failed", "needs_attention", "generating"}
        for d in exp_dirs:
            meta = self.store.read(d, filename="experiment.json") or {}
            status = str(meta.get("status") or "").lower()
            is_incomplete = 1 if status in priority_statuses else 0
            try:
                ts = float(meta.get("completed") or meta.get("created") or d.stat().st_mtime)
            except OSError:
                ts = 0.0
            candidates.append((is_incomplete, ts, d.name))
        candidates.sort(reverse=True)
        return candidates[0][2]

    # Builds
    # ─────────────────────────────────────────────────────────────────────

    def _build(self, req_id, params):
        prompt = params.get('prompt', '').strip()
        model = params.get('model')
        client_type = params.get('client_type')
        mode = str(params.get('mode') or '').strip().lower()   # optional 'world' | 'experiment' from the UI
        project_param = params.get('project', '').strip()
        files = self._resolve_files(params.get('files'))
        workflow_id = str(params.get('workflow_id') or '').strip() or None
        workflow = self.workflow_registry.get(workflow_id) if workflow_id else None
        requested_experiment_id = str(params.get('experiment_id') or '').strip() or None
        from_experiment_chat = bool(params.get('from_experiment_chat'))
        compute_policy = params.get('compute_policy')
        run_id = str(params.get('run_id') or f"run_{uuid4().hex[:16]}")

        def fail_start(message):
            emit({'id': req_id, 'event': 'error', 'data': {'message': message}, 'error': message})
            return {'started': False, 'error': message}

        if workflow_id and workflow is None:
            return fail_start(f'Unknown workflow: {workflow_id}')

        if not self.service_enabled:
            return fail_start('The generation service is currently disabled.')

        if not prompt:
            return fail_start('Empty prompt')

        if files:
            log(f"Attachments: {files}")

        def run():
            from world import World
            from ai import AgentCancelled
            runner = None
            experiment = None
            cleanup_dir = None
            created_new_project = False
            target_cleanup_exp_id = requested_experiment_id if requested_experiment_id and requested_experiment_id != 'world_setup' else None
            try:
                # Resolve world (project)
                proj_data = {}
                if project_param and self.store.dir_for(project_param).is_dir():
                    project_slug = project_param
                    proj_data = self.store.read(self.store.dir_for(project_slug), filename="project.json") or {}
                    world_name = project_slug
                else:
                    proj = self.store.create_project(prompt, prompt=prompt)
                    project_slug = proj['slug']
                    world_name = project_slug
                    created_new_project = True
                project_dir = self.store.dir_for(project_slug)
                cleanup_dir = project_dir

                explicit_world_setup = (requested_experiment_id == 'world_setup')

                # Check if this is an experiment prompt
                if workflow:
                    is_exp = workflow.kind == 'experiment'
                elif explicit_world_setup:
                    is_exp = False
                elif project_param and self.store.dir_for(project_param).is_dir():
                    if mode in ('world', 'experiment'):
                        is_exp = mode == 'experiment'      # the UI said so explicitly
                    else:
                        is_exp = not _is_world_request(prompt)
                else:
                    is_exp = False

                experiment_id = None if explicit_world_setup else requested_experiment_id
                if not experiment_id and is_exp and not explicit_world_setup:
                    exp_dir_base = project_dir / "experiments"
                    existing_dirs = [child for child in exp_dir_base.iterdir() if child.is_dir() and not child.name.startswith('.')] if exp_dir_base.is_dir() else []
                    existing_ids = [child.name for child in existing_dirs]
                    if existing_dirs and _is_continuation_request(prompt):
                        experiment_id = self._pick_continuation_experiment(existing_dirs)
                    if not experiment_id:
                        from project import _new_experiment_id
                        experiment_id = _new_experiment_id(prompt, existing_ids)
                        self.store.create_experiment(project_slug, prompt=prompt, experiment_id=experiment_id)

                continuing_exp_chat = False
                prior_exp_duration = 0.0
                exp_prompt_title = ""
                if experiment_id:
                    exp_dir = project_dir / "experiments" / experiment_id
                    if exp_dir.is_dir():
                        existing_exp_meta = self.store.read(exp_dir, filename="experiment.json") or {}
                        existing_chat_meta = self.store.read(exp_dir, filename="chat.json") or {}
                        continuing_exp_chat = bool(
                            (exp_dir / "conversation.json").is_file()
                            or (exp_dir / "activity.json").is_file()
                            or existing_chat_meta.get("log")
                            or existing_exp_meta.get("completed")
                            or existing_exp_meta.get("status") in ("complete", "needs_attention", "interrupted", "cancelled", "error")
                        )
                        if continuing_exp_chat:
                            prior_exp_duration = float(
                                existing_exp_meta.get("duration") or existing_chat_meta.get("duration") or 0.0
                            )
                            exp_prompt_title = str(
                                existing_exp_meta.get("prompt") or existing_chat_meta.get("prompt") or ""
                            ).strip()
                        self.store.update(exp_dir, filename="experiment.json", status="generating")
                        self.store.update(exp_dir, filename="chat.json", status="generating")
                if not experiment_id:
                    self.store.update(project_dir, filename="project.json", status="generating")
                target_cleanup_exp_id = experiment_id

                continuing_world_chat = bool(
                    explicit_world_setup
                    and project_param
                    and (
                        bool(proj_data.get('log'))
                        or bool(proj_data.get('completed'))
                        or (project_dir / 'conversation.json').is_file()
                    )
                )
                prior_world_duration = float(proj_data.get('duration') or 0.0) if continuing_world_chat else 0.0
                continuing_chat = continuing_world_chat or continuing_exp_chat
                prior_duration = prior_world_duration if continuing_world_chat else prior_exp_duration

                effective_exp_id = experiment_id or 'world_setup'

                reporter = JsonReporter(req_id, self.store)
                reporter.project_dir = project_dir
                reporter.project_slug = project_slug
                reporter.workflow_id = workflow_id
                reporter.run_id = run_id
                reporter.experiment_id = effective_exp_id
                reporter.experiment_chat = from_experiment_chat

                blend_file = self.store.blend_for(project_dir)
                glb_file = self.store.glb_for(project_dir)
                primary_world = self.store.primary_world_path(project_dir)
                has_scene = primary_world is not None

                # Emit build_started IMMEDIATELY at t=0 so UI opens the experiment tab and streams logs
                build_started_data = {
                    'slug': project_slug,
                    'name': project_slug,
                    'experiment_id': effective_exp_id,
                    'chat_id': effective_exp_id,  # backward-compat alias
                    'is_world': not is_exp,
                    'prompt': prompt,
                    'experiment_prompt': exp_prompt_title or prompt,
                    'project_dir': str(project_dir),
                    'has_scene': has_scene,
                    'scene_path': str(primary_world) if primary_world else None,
                    'has_blend': blend_file is not None,
                    'blend_path': str(blend_file) if blend_file else None,
                    'has_glb': glb_file is not None,
                    'glb_path': str(glb_file) if glb_file else None,
                    'files': files,
                    'run_id': run_id,
                    'experiment_chat': from_experiment_chat,
                    'workflow_id': workflow_id,
                }
                if continuing_chat:
                    build_started_data['resumed'] = True
                    if prior_duration > 0:
                        build_started_data['duration'] = prior_duration
                emit({'id': req_id, 'event': 'build_started', 'data': build_started_data})

                world = World(
                    project_dir,
                    reporter=reporter,
                    compute_policy=compute_policy,
                    compute_config_dir=self.store.base_dir,
                    model=model,
                    client_type=client_type,
                )
                if continuing_chat:
                    world.is_resumed = True
                    world._base_duration = prior_duration
                world._start_time = time.time()
                runner = world
                reporter.bind(world)

                experiment = None
                if experiment_id:
                    experiment = world.project.experiment(experiment_id)
                    reporter.bind_experiment(experiment)
                self._bind_active_env(run_id, world)

                # Primary Conversational Interface: MainAgent
                effective_prompt = (
                    f"[Requested workflow tool `{workflow.tool_name}` (id={workflow.id})]\n\n{prompt}"
                    if workflow is not None else prompt
                )
                stop_watch = threading.Event()
                watcher = threading.Thread(
                    target=self._watch_artifacts,
                    args=(stop_watch, reporter),
                    daemon=True,
                )
                watcher.start()
                try:
                    reply = world.chat(effective_prompt, files=files, experiment_id=experiment_id)
                finally:
                    stop_watch.set()
                    watcher.join(timeout=1.5)
                active_exp = getattr(world, '_active_experiment', None) or experiment

                final_status = (
                    'complete'
                    if not active_exp or getattr(active_exp, 'review_approved', True)
                    else 'needs_attention'
                )
                self._finalize(req_id, world, final_status, experiment=active_exp)

            except AgentCancelled as exc:
                log(f"Build cancelled: {exc}")
                self._finalize(req_id, runner, 'cancelled', experiment=experiment or getattr(runner, '_active_experiment', None))
            except Exception as exc:
                if runner and getattr(runner, "_cancelled", False):
                    log(f"Build cancelled during execution: {exc}")
                    self._finalize(req_id, runner, 'cancelled', experiment=experiment or getattr(runner, '_active_experiment', None))
                else:
                    log(f"Build failed: {exc}")
                    traceback.print_exc(file=sys.stderr)
                    self._finalize(req_id, runner, 'error', error=exc, experiment=experiment or getattr(runner, '_active_experiment', None))
            finally:
                if runner is None and cleanup_dir is not None:
                    # Failed before the world existed: reset only the target that started generating.
                    try:
                        if target_cleanup_exp_id:
                            exp_dir = cleanup_dir / "experiments" / target_cleanup_exp_id
                            if exp_dir.is_dir():
                                self.store.update(exp_dir, filename="experiment.json", status='error')
                                self.store.update(exp_dir, filename="chat.json", status='error')
                        if not target_cleanup_exp_id or created_new_project:
                            self.store.update(cleanup_dir, filename="project.json", status='error')
                    except Exception as exc:
                        log(f"Could not reset status after failed start: {exc}")
                self._clear_active_env(run_id)
                self._list_projects(0, {})

        return self._start_build_thread(run, run_id, workflow_id, req_id, fail_start)

    def _send_guidance(self, req_id, params):
        """Inject user guidance/directives into the currently active build loop."""
        message = str(params.get('message') or '').strip()
        files = self._resolve_files(params.get('files'))
        if not message and not files:
            emit({'id': req_id, 'error': 'Empty guidance message'})
            return
        effective_message = message or 'Use the attached files as additional references for the current build.'

        buffered = False
        with self._early_guidance_lock:
            env = self.current_env
            if (
                env is None
                and self._early_guidance_run_id
                and self.build_thread is not None
                and self.build_thread.is_alive()
            ):
                self._early_guidance.append({'message': effective_message, 'files': files})
                buffered = True

        if env is not None:
            log(f"Injected user guidance: {effective_message}")
            if hasattr(env, 'inject_guidance'):
                env.inject_guidance(effective_message, files=files)
            emit({'id': req_id, 'result': 'ok'})
        elif buffered:
            log(f"Buffered early user guidance before env bind: {effective_message}")
            emit({'id': req_id, 'result': 'ok'})
        else:
            emit({'id': req_id, 'error': 'No active generation running'})

    def _cancel_guidance(self, req_id, params):
        """Cancel a pending user guidance directive before it is consumed."""
        message = str(params.get('message') or '').strip()
        removed_early = False
        with self._early_guidance_lock:
            env = self.current_env
            if self._early_guidance:
                before = len(self._early_guidance)
                self._early_guidance = [
                    g for g in self._early_guidance
                    if g.get('message') != message
                ]
                removed_early = len(self._early_guidance) < before
        if env is not None and hasattr(env, 'cancel_guidance'):
            env.cancel_guidance(message)
            emit({'id': req_id, 'result': 'ok'})
        elif removed_early:
            emit({'id': req_id, 'result': 'ok'})
        else:
            emit({'id': req_id, 'result': 'no_op'})

    def _resume_build(self, req_id, params):
        """Resume / continue generation on an existing project scene."""
        slug = str(params.get('slug') or '').strip()
        experiment_id = str(params.get('experiment_id') or params.get('chat_id') or '').strip()
        instruction = str(params.get('instruction') or '').strip()
        model = params.get('model')
        client_type = params.get('client_type')
        files = self._resolve_files(params.get('files'))
        workflow_id = str(params.get('workflow_id') or '').strip() or None
        from_experiment_chat = bool(params.get('from_experiment_chat'))
        compute_policy = params.get('compute_policy')
        run_id = str(params.get('run_id') or f"run_{uuid4().hex[:16]}")

        def fail(message):
            emit({'id': req_id, 'event': 'error', 'data': {'message': message}, 'error': message})
            return {'started': False, 'error': message}

        if not self.service_enabled:
            return fail('The generation service is currently disabled.')

        if not slug:
            return fail('No slug provided')

        p_dir = self.store.dir_for(slug)
        if not p_dir.is_dir():
            return fail(f'Project not found: {slug}')

        def run():
            from world import World
            from ai import AgentCancelled
            runner = None
            experiment = None
            try:
                reporter = JsonReporter(req_id, self.store)
                reporter.project_dir = p_dir
                reporter.project_slug = slug
                reporter.experiment_id = experiment_id or None
                reporter.experiment_chat = from_experiment_chat
                reporter.workflow_id = workflow_id
                reporter.run_id = run_id

                # Emit build_started immediately on resume so UI opens the experiment tab
                experiment_manifest = self.store.read(p_dir / 'experiments' / experiment_id, filename='experiment.json') if experiment_id else {}
                emit({'id': req_id, 'event': 'build_started',
                      'data': {'slug': slug,
                               'name': slug,
                               'experiment_id': experiment_id,
                               'chat_id': experiment_id,
                               'project_dir': str(p_dir),
                               'resumed': True,
                               'prompt': instruction,
                               'experiment_prompt': (experiment_manifest or {}).get('prompt') or instruction,
                               'files': files,
                               'run_id': run_id,
                               'workflow_id': workflow_id,
                               'experiment_chat': from_experiment_chat}})

                world = World(
                    p_dir,
                    reporter=reporter,
                    compute_policy=compute_policy,
                    compute_config_dir=self.store.base_dir,
                    model=model,
                    client_type=client_type,
                )
                world.is_resumed = True
                world._start_time = time.time()
                runner = world
                reporter.bind(world)
                target_exp = experiment_id if (experiment_id and experiment_id not in ("001", "world_setup")) else None
                if target_exp:
                    experiment = world.project.experiment(target_exp)
                    reporter.bind_experiment(experiment)
                self._bind_active_env(run_id, world)

                if instruction:
                    reporter.continuation_started(instruction, files=files)

                target_exp_dir = (p_dir / "experiments" / target_exp) if target_exp else None
                has_contract = bool(
                    target_exp_dir and (
                        (target_exp_dir / "experiment.md").is_file()
                        or (target_exp_dir / "design.md").is_file()
                    )
                )
                stop_watch = threading.Event()
                watcher = threading.Thread(
                    target=self._watch_artifacts,
                    args=(stop_watch, reporter),
                    daemon=True,
                )
                watcher.start()
                try:
                    if target_exp and not has_contract:
                        world.chat(
                            instruction or "Continue cleanly from where we left off.",
                            files=files,
                            experiment_id=target_exp,
                        )
                        experiment = getattr(world, "_active_experiment", None) or world.project.experiment(target_exp)
                    else:
                        experiment = world.resume(
                            target_exp,
                            instruction=instruction if instruction else None,
                            files=files,
                        )
                finally:
                    stop_watch.set()
                    watcher.join(timeout=1.5)

                final_status = (
                    'complete'
                    if not experiment or getattr(experiment, 'review_approved', True)
                    else 'needs_attention'
                )
                self._finalize(req_id, world, final_status, experiment=experiment)

            except AgentCancelled as exc:
                log(f"Continuation cancelled: {exc}")
                self._finalize(req_id, runner, 'cancelled', experiment=experiment or getattr(runner, '_active_experiment', None))
            except Exception as exc:
                if runner and getattr(runner, "_cancelled", False):
                    log(f"Continuation cancelled during execution: {exc}")
                    self._finalize(req_id, runner, 'cancelled', experiment=experiment or getattr(runner, '_active_experiment', None))
                else:
                    log(f"Continuation failed: {exc}")
                    traceback.print_exc(file=sys.stderr)
                    self._finalize(req_id, runner, 'error', error=exc, experiment=experiment or getattr(runner, '_active_experiment', None))
            finally:
                self._clear_active_env(run_id)
                self._list_projects(0, {})

        return self._start_build_thread(run, run_id, workflow_id, req_id, fail)

    def _finalize(self, req_id, env, status: str, experiment: Any = None, error: BaseException | None = None):
        """
        Persist the terminal state and emit the matching terminal event.
        """
        if env is None:
            emit({'id': req_id, 'event': 'error',
                  'data': {'message': _user_message(error) if error else status}})
            return

        reporter = getattr(env, 'reporter', None)
        if reporter and hasattr(reporter, 'flush'):
            try:
                reporter.flush(force=True)
            except Exception as exc:
                log(f"Failed to flush activity log: {exc}")

        from world import World
        if isinstance(env, World):
            project_dir = env.project.dir
            # Registered external projects may have a collision-safe route key
            # that differs from their folder basename.  Preserve that key in
            # every event and UI update.
            slug = getattr(reporter, 'project_slug', None) or project_dir.name
            has_scene = env.has_world
            blend_file = self.store.blend_for(project_dir)
            glb_file = self.store.glb_for(project_dir)
            primary_world = self.store.primary_world_path(project_dir) if has_scene else None
            scene_path = str(primary_world) if primary_world else None

            if experiment is None and getattr(env, '_active_experiment', None) is not None:
                experiment = env._active_experiment
            elif experiment is None and reporter and getattr(reporter, 'experiment_id', None) not in (None, 'world_setup'):
                try:
                    experiment = env.project.experiment(reporter.experiment_id)
                except Exception:
                    experiment = None

            exp_id = experiment.id if experiment else (getattr(reporter, 'experiment_id', None) or 'world_setup')
            if reporter and hasattr(reporter, 'phase_ended'):
                reporter.phase_ended(ok=(status == 'complete'))
            exp_dir_path = Path(experiment.dir) if (experiment and hasattr(experiment, 'dir')) else None
            if exp_dir_path and exp_dir_path.is_dir():
                artifacts_list = self.store.scan_experiment_artifacts(project_dir, exp_dir_path)
            else:
                artifacts_list = self.store.scan_world_artifacts(project_dir)
            artifacts = [a['name'] for a in artifacts_list]

            session_duration = max(0.0, time.time() - getattr(env, '_start_time', time.time()))
            base_duration = float(getattr(env, '_base_duration', 0.0) or 0.0)
            total_duration = round(base_duration + session_duration, 2)

            event = status if status in ('complete', 'cancelled', 'needs_attention') else 'error'
            data = {
                'slug': slug,
                'chat_id': exp_id,
                'experiment_id': exp_id,
                'experiment_path': str(exp_dir_path) if exp_dir_path else str(project_dir),
                'is_world': not bool(experiment),
                'project_dir': str(project_dir),
                'has_scene': has_scene,
                'scene_path': scene_path,
                'blend_path': str(blend_file) if blend_file else None,
                'glb_path': str(glb_file) if glb_file else None,
                'artifacts': artifacts,
                'artifacts_list': artifacts_list,
                'duration': total_duration,
                'fallback': bool(getattr(env, 'used_fallback', False)),
            }
            if getattr(reporter, 'experiment_chat', False):
                data['experiment_chat'] = True
            if getattr(reporter, 'workflow_id', None):
                data['workflow_id'] = reporter.workflow_id
            if getattr(reporter, 'run_id', None):
                data['run_id'] = reporter.run_id
            if error is not None:
                data['message'] = _user_message(error)

            fields = {'status': status, 'completed': time.time(), 'duration': total_duration}
            if getattr(reporter, 'run_id', None):
                fields['run_id'] = reporter.run_id
            reporter = getattr(env, 'reporter', None)
            if reporter and hasattr(reporter, 'get_clean_summary_text'):
                acc_text = reporter.get_clean_summary_text()
            elif reporter and hasattr(reporter, 'get_accumulated_text'):
                acc_text = reporter.get_accumulated_text()
            else:
                acc_text = ""
            if acc_text:
                fields['text'] = acc_text
                fields['answer'] = {'summary': acc_text}
            if scene_path:
                fields['scene_path'] = scene_path
            if blend_file:
                fields['blend_path'] = str(blend_file)
            if glb_file:
                fields['glb_path'] = str(glb_file)
            fields['has_scene'] = bool(has_scene)
            fields['has_blend'] = bool(blend_file is not None)
            fields['has_glb'] = bool(glb_file is not None)
            if error is not None:
                fields['error'] = str(error)
            try:
                if experiment and hasattr(experiment, 'dir') and Path(experiment.dir).is_dir():
                    exp_path = Path(experiment.dir)
                    existing_exp = self.store.read(exp_path, filename="experiment.json") or {}
                    existing_chat = self.store.read(exp_path, filename="chat.json") or {}
                    self.store.update(exp_path, filename="experiment.json", **fields)
                    chat_fields = dict(fields)
                    chat_id_val = existing_chat.get("id") or existing_exp.get("id") or getattr(experiment, "id", None)
                    if chat_id_val:
                        chat_fields.setdefault("id", chat_id_val)
                        chat_fields.setdefault("experiment_id", existing_exp.get("experiment_id") or chat_id_val)
                        chat_fields.setdefault("chat_id", existing_chat.get("chat_id") or chat_id_val)
                    chat_prompt = existing_chat.get("prompt") or existing_exp.get("prompt")
                    if chat_prompt:
                        chat_fields["prompt"] = chat_prompt
                    chat_title = existing_chat.get("title") or existing_exp.get("title")
                    if chat_title:
                        chat_fields["title"] = chat_title
                    chat_created = existing_chat.get("created") or existing_exp.get("created")
                    if chat_created:
                        chat_fields["created"] = chat_created
                    self.store.update(exp_path, filename="chat.json", **chat_fields)
                    # Keep world_setup's chat log, duration, and status isolated from experiment runs.
                    existing_proj = self.store.read(project_dir, filename="project.json") or {}
                    proj_fields = {
                        k: v for k, v in fields.items()
                        if k in ('scene_path', 'blend_path', 'glb_path', 'has_scene', 'has_blend', 'has_glb')
                    }
                    if existing_proj.get('status') in ('generating', 'interrupted') or not existing_proj.get('status'):
                        proj_fields['status'] = 'complete' if (has_scene or existing_proj.get('log')) else 'ready'
                    if proj_fields:
                        self.store.update(project_dir, **proj_fields)
                else:
                    self.store.update(project_dir, **fields)
            except Exception as exc:
                log(f"Failed to update project metadata: {exc}")

            emit({'id': req_id, 'event': event, 'data': data})
            return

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
            status = 'complete'
            warnings.append(f"Build raised after producing output: {error}")
            log(f"Recovered: Scene exists, downgrading error to warning ({error})")
            error = None

        session_duration = max(0.0, time.time() - getattr(env, '_start_time', time.time()))
        base_duration = float(getattr(env, '_base_duration', 0.0) or 0.0)
        total_duration = base_duration + session_duration

        fields = {'status': status, 'completed': time.time(), 'duration': total_duration}
        reporter = getattr(env, 'reporter', None)
        if reporter and hasattr(reporter, 'get_accumulated_text'):
            acc_text = reporter.get_accumulated_text()
            if acc_text:
                fields['text'] = acc_text
                fields['answer'] = {'summary': acc_text}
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

        parent_slug = getattr(env, 'parent_slug', getattr(env, 'project_slug', None))
        exp_id = (
            getattr(experiment, 'id', None)
            or getattr(reporter, 'experiment_id', None)
            or getattr(env, 'experiment_id', None)
            or getattr(env, 'chat_id', None)
        )

        try:
            exp_dir = getattr(experiment, 'dir', None) or getattr(getattr(env, 'experiment', None), 'dir', None)
            if not exp_dir and parent_slug and exp_id:
                cand = self.store.dir_for(parent_slug) / "experiments" / exp_id
                if cand.is_dir():
                    exp_dir = cand
            if exp_dir and Path(exp_dir).is_dir():
                exp_path = Path(exp_dir)
                existing_exp = self.store.read(exp_path, filename="experiment.json") or {}
                existing_chat = self.store.read(exp_path, filename="chat.json") or {}
                self.store.update(exp_path, filename="experiment.json", **fields)
                chat_fields = dict(fields)
                chat_id_val = existing_chat.get("id") or existing_exp.get("id") or exp_id
                if chat_id_val:
                    chat_fields.setdefault("id", chat_id_val)
                    chat_fields.setdefault("experiment_id", existing_exp.get("experiment_id") or chat_id_val)
                    chat_fields.setdefault("chat_id", existing_chat.get("chat_id") or chat_id_val)
                chat_prompt = existing_chat.get("prompt") or existing_exp.get("prompt")
                if chat_prompt:
                    chat_fields["prompt"] = chat_prompt
                if existing_chat.get("created") or existing_exp.get("created"):
                    chat_fields["created"] = existing_chat.get("created") or existing_exp.get("created")
                self.store.update(exp_path, filename="chat.json", **chat_fields)
                proj_fields = {
                    k: v for k, v in fields.items()
                    if k in ('scene_path', 'blend_path', 'glb_path', 'has_scene', 'has_blend', 'has_glb')
                }
                existing_proj = self.store.read(env.project_dir, filename="project.json") or {}
                if existing_proj.get('status') in ('generating', 'interrupted') or not existing_proj.get('status'):
                    proj_fields['status'] = 'complete' if (scene_path or existing_proj.get('log')) else 'ready'
                if proj_fields:
                    self.store.update(env.project_dir, **proj_fields)
            else:
                self.store.update(env.project_dir, **fields)
        except Exception as exc:
            log(f"Failed to persist final status: {exc}")

        event = status if status in ('complete', 'cancelled', 'needs_attention') else 'error'
        data = {
            'slug': parent_slug,
            'experiment_id': exp_id,
            'chat_id': exp_id,
            'project_dir': str(env.project_dir),
            'scene_path': scene_path,
            'blend_path': blend_path,
            'glb_path': glb_path,
            'duration': total_duration,
            'fallback': bool(getattr(env, 'used_fallback', False)),
        }
        if getattr(reporter, 'experiment_chat', False):
            data['experiment_chat'] = True
        if getattr(reporter, 'workflow_id', None):
            data['workflow_id'] = reporter.workflow_id
        if getattr(reporter, 'run_id', None):
            data['run_id'] = reporter.run_id
        if warnings:
            data['warnings'] = warnings
        if event == 'error':
            data['message'] = _user_message(error) if error else 'Build failed'

        emit({'id': req_id, 'event': event, 'data': data})

    def _cancel(self, req_id, _params):
        """
        Ask the running simulation to stop. Immediately kills active subprocesses and aborts agent loops.
        """
        try:
            from shape_tools.runner import kill_active_processes
            kill_active_processes()
        except Exception:
            pass
        try:
            from tools.shell_tools import kill_all_jobs
            kill_all_jobs()
        except Exception:
            pass
        try:
            from tools.script_runner import kill_active_scripts
            kill_active_scripts()
        except Exception:
            pass

        with self._early_guidance_lock:
            runner = self.current_env
            if runner is None:
                if self.build_thread is not None and self.build_thread.is_alive() and self._early_guidance_run_id:
                    self._early_cancel_run_id = self._early_guidance_run_id
                    emit({'id': req_id, 'result': 'cancelling'})
                    return
                emit({'id': req_id, 'result': 'idle'})
                return

        slug = getattr(runner, 'project_slug', None) or getattr(getattr(runner, 'project', None), 'name', 'current')
        log(f"Cancelling simulation: {slug}")
        try:
            if hasattr(runner, '_answer_event'):
                runner._answer_event.set()
            if hasattr(runner, 'cancel'):
                runner.cancel()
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
        if self.active_slug == slug:
            emit({'id': req_id, 'error': 'Cannot delete a project while a generation is active. Stop the run first.'})
            return

        action = self.store.delete(slug, delete_files=bool(params.get('delete_files')))
        if action:
            log(f"{action.title()} project: {slug}")
            emit({'id': req_id, 'result': {'deleted': slug, 'action': action}})
        else:
            emit({'id': req_id, 'error': f'Project not found: {slug}'})

        self._list_projects(0, {})

    def _rename_project(self, req_id, params):
        slug = params.get('slug', '')
        prompt = params.get('prompt', '').strip()
        if not slug or not prompt:
            emit({'id': req_id, 'error': 'Missing slug or prompt'})
            return

        new_slug = self.store.rename(slug, prompt)
        if new_slug:
            log(f"Renamed project {slug} -> {new_slug}")
            emit({'id': req_id, 'result': {'slug': slug, 'new_slug': new_slug, 'prompt': new_slug}})
        else:
            emit({'id': req_id, 'error': f'Project not found: {slug}'})

        self._list_projects(0, {})

    def _create_project(self, req_id, params):
        path = params.get('path', '')
        if path:
            return self._open_project(req_id, params)
        name = params.get('name', 'New Project')
        result = self.store.create_project(name)
        emit({'id': req_id, 'result': {'type': 'open_project', 'project': result, 'slug': result.get('slug')}})
        self._list_projects(0, {})  # refresh sidebar

    def _open_project(self, req_id, params):
        target_path = params.get('path', '')
        name = params.get('name', '')
        if not target_path:
            emit({'id': req_id, 'error': 'No path provided'})
            return
        p_dir = Path(target_path).resolve()
        try:
            p_dir.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            emit({'id': req_id, 'error': f'Failed to access directory: {exc}'})
            return

        proj_name = name or p_dir.name.replace('_', ' ')
        try:
            from project import Project
            manifest_path = p_dir / "project.json"
            existing_manifest = None
            if manifest_path.is_file():
                try:
                    existing_manifest = json.loads(manifest_path.read_text(encoding="utf-8", errors="replace"))
                except Exception:
                    existing_manifest = None

            is_legacy_manifest = (
                isinstance(existing_manifest, dict)
                and existing_manifest.get("kind") != "o5-shape-preview-project"
                and any(key in existing_manifest for key in ("prompt", "status", "log", "files", "completed", "duration"))
            )
            if is_legacy_manifest and not (p_dir / "experiments").is_dir():
                # Migrate before Project creates experiments/, which would
                # otherwise make ProjectStore mistake this legacy folder for a
                # modern project and skip its chat/log migration.
                self.store.migrate_project(p_dir)

            # Preserve an existing project's stored title unless the user
            # explicitly supplied a replacement name.
            project_name = name or (None if existing_manifest is not None else proj_name)
            Project(p_dir, name=project_name)
        except Exception as exc:
            log(f"Project init note: {exc}")

        entry = self.store.register_project(p_dir, name=proj_name)
        summary = self.store.summary(p_dir, slug_override=entry.get('slug'))
        emit({'id': req_id, 'result': {'type': 'open_project', 'project': summary, 'entry': entry, 'slug': summary.get('slug') or entry.get('slug')}})
        self._list_projects(0, {})

    def _list_chats(self, req_id, params):
        project = params.get('project', '')
        experiments = self.store.list_experiment_summaries(project)
        emit({'id': req_id, 'result': {'type': 'experiments', 'project': project, 'data': experiments, 'experiments': experiments, 'chats': experiments}})

    def _new_chat(self, req_id, params):
        project = params.get('project', '')
        prompt = params.get('prompt', '')
        experiment = self.store.create_experiment(project, prompt=prompt)
        exp_id = experiment.get('experiment_id') or experiment.get('id')
        emit({'id': req_id, 'result': {'type': 'new_experiment', 'project': project, 'experiment_id': exp_id, 'chat_id': exp_id}})

    def _get_chat(self, req_id, params):
        project = params.get('project', '')
        exp_id = params.get('experiment_id') or params.get('chat_id', '')
        data = None
        if project:
            if exp_id in ('world_setup', 'base_world', 'world') or not exp_id:
                data = self.store.load_world(project)
            if not data:
                data = self.store.load_experiment(project, exp_id)
        if not data and exp_id:
            for p in self.store.list_summaries():
                p_slug = p.get('slug')
                if p_slug and p_slug != project:
                    candidate = self.store.load_experiment(p_slug, exp_id)
                    if candidate:
                        data = candidate
                        break
        if data:
            emit({'id': req_id, 'result': {'type': 'experiment', 'data': data}})
        else:
            emit({'id': req_id, 'error': f'Experiment {exp_id} not found in {project}'})

    def _delete_chat(self, req_id, params):
        project = params.get('project', '')
        exp_id = params.get('experiment_id') or params.get('chat_id', '')
        ok = self.store.delete_experiment(project, exp_id)
        emit({'id': req_id, 'result': 'ok' if ok else 'not_found'})
        self._list_projects(0, {})

    # ─────────────────────────────────────────────────────────────────────
    # Explorer — live Blender .blend interactive exploration
    # ─────────────────────────────────────────────────────────────────────

    def _start_explorer(self, req_id, params):
        slug = params.get('slug') or params.get('project_slug') or ''
        explicit_blend = params.get('blend_path')

        # If an explicit absolute blend path was passed, resolve directory from it if needed
        blend_path = None
        if explicit_blend:
            candidate_bp = Path(explicit_blend)
            if candidate_bp.is_file():
                blend_path = candidate_bp

        p_dir = None
        if slug:
            candidate_dir = self.store.dir_for(slug)
            if candidate_dir.is_dir():
                p_dir = candidate_dir

        if not p_dir and blend_path:
            p_dir = blend_path.parent
            if not slug:
                slug = p_dir.name

        if not slug:
            emit({'id': req_id, 'error': 'No slug provided', 'slug': ''})
            return

        if not p_dir or not p_dir.is_dir():
            emit({'id': req_id, 'error': f'Project directory not found: {slug}', 'slug': slug})
            return

        if not blend_path:
            if explicit_blend and (p_dir / explicit_blend).is_file():
                blend_path = p_dir / explicit_blend
            else:
                blend_path = self.store.blend_for(slug) or self.store.blend_for(p_dir)

        if not blend_path:
            for candidate in [
                p_dir / "scene.blend",
                p_dir / "source" / "world.blend",
                p_dir / "source" / "scene.blend",
            ]:
                if candidate.exists():
                    blend_path = candidate
                    break

        if not blend_path or not blend_path.exists():
            from kernel.world_forms import explain
            emit({'id': req_id, 'error': "The 3D explorer needs the world as a Blender scene. " + explain(p_dir, "blender"), 'slug': slug})
            return

        def run():
            try:
                res = self.explorer_mgr.start(p_dir, Path(blend_path), slug)
                emit({'id': req_id, 'result': res, 'slug': slug})
            except Exception as exc:
                log(f"Failed to start explorer: {exc}")
                traceback.print_exc(file=sys.stderr)
                emit({'id': req_id, 'error': str(exc), 'slug': slug})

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
    """Return preferred if available and bindable without SO_REUSEADDR hijacking, otherwise an ephemeral port."""
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                probe.bind(("127.0.0.1", port))
                return probe.getsockname()[1]
            except OSError:
                continue
    raise OSError("Could not allocate a free loopback port")


class ExplorerManager:
    """Manages a single active Explorer session and its Werkzeug HTTP server."""

    def __init__(self):
        self.server = None
        self.session = None
        self.thread = None
        self.port: int | None = None
        self.slug: str | None = None
        self.auth_token: str | None = None
        self._lock = threading.Lock()

    def _url(self) -> str | None:
        if self.port is None:
            return None
        tok = f"?token={self.auth_token}" if self.auth_token else ""
        return f"http://127.0.0.1:{self.port}/{tok}"

    def start(self, project_dir: Path, blend_path: Path, slug: str, preferred_port: int = 8765) -> dict:
        with self._lock:
            # Re-use existing live explorer session if already running for the exact same project
            if self.slug == slug and self.server is not None and self.port is not None:
                try:
                    with socket.create_connection(("127.0.0.1", self.port), timeout=0.2):
                        url = self._url()
                        log(f"Explorer already running for {slug} at http://127.0.0.1:{self.port}/")
                        return {
                            "ok": True,
                            "url": url,
                            "port": self.port,
                            "slug": slug,
                        }
                except OSError:
                    pass

            self._stop_unlocked()

            if not blend_path.exists():
                raise FileNotFoundError(f"No .blend file found at {blend_path}")

            import secrets
            from werkzeug.serving import make_server
            from explorer.server import create_app

            token = secrets.token_urlsafe(24)
            app = create_app(project_dir, blend_path, auth_token=token)
            session = app.config.get("SESSION")

            srv = None
            for candidate_port in (preferred_port, 0):
                try:
                    srv = make_server("127.0.0.1", candidate_port, app, threaded=True)
                    break
                except OSError:
                    continue
            if srv is None:
                raise OSError("Unable to bind Explorer HTTP server on loopback")
            port = srv.server_port
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()

            # Ensure socket is actively accepting connections before returning to caller
            import time
            accepted = False
            for _ in range(30):
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                        accepted = True
                        break
                except OSError:
                    time.sleep(0.05)

            if not accepted:
                log(f"Warning: Explorer HTTP server on port {port} did not accept test connection within 1.5s")

            self.server = srv
            self.session = session
            self.thread = t
            self.port = port
            self.slug = slug
            self.auth_token = token

            url = self._url()
            log(f"Explorer live for {slug} at http://127.0.0.1:{port}/")
            return {
                "ok": True,
                "url": url,
                "port": port,
                "slug": slug,
            }

    def _stop_unlocked(self):
        if self.server:
            try:
                self.server.shutdown()
            except Exception as exc:
                log(f"Error shutting down explorer HTTP server: {exc}")
            try:
                self.server.server_close()
            except Exception:
                pass
            self.server = None

        if self.session:
            try:
                self.session.shutdown()
            except Exception as exc:
                log(f"Error shutting down explorer Blender session: {exc}")
            self.session = None

        if self.thread and self.thread.is_alive():
            try:
                self.thread.join(timeout=1.0)
            except Exception:
                pass
        self.thread = None
        self.port = None
        self.slug = None
        self.auth_token = None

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
                "url": self._url() if active else None,
            }


if __name__ == '__main__':
    Server().run()

