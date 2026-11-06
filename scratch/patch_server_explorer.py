import pathlib

path = pathlib.Path(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\server.py")
raw = path.read_text(encoding="utf-8")
crlf = "\r\n" in raw
sep = "\r\n" if crlf else "\n"

old_block = '''def _free_port(preferred: int = 8765) -> int:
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
            import importlib
            import explorer.server
            try:
                importlib.reload(explorer.server)
            except Exception:
                pass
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
        self.slug = None'''

new_block = '''def _free_port(preferred: int = 8765) -> int:
    """Return preferred if available and bindable, otherwise an ephemeral port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind(("127.0.0.1", preferred))
            return preferred
        except OSError:
            pass
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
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
            # Re-use existing live explorer session if already running for the exact same project
            if self.slug == slug and self.server is not None and self.port is not None:
                try:
                    with socket.create_connection(("127.0.0.1", self.port), timeout=0.2):
                        log(f"Explorer already running for {slug} at http://127.0.0.1:{self.port}/")
                        return {
                            "ok": True,
                            "url": f"http://127.0.0.1:{self.port}/",
                            "port": self.port,
                            "slug": slug,
                        }
                except OSError:
                    pass

            self._stop_unlocked()

            if not blend_path.exists():
                raise FileNotFoundError(f"No .blend file found at {blend_path}")

            from werkzeug.serving import make_server
            import importlib
            import explorer.server
            try:
                importlib.reload(explorer.server)
            except Exception:
                pass
            from explorer.server import create_app

            port = _free_port(preferred_port)
            app = create_app(project_dir, blend_path)
            session = app.config.get("SESSION")

            srv = make_server("127.0.0.1", port, app, threaded=True)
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
        self.slug = None'''

norm_old = sep.join(old_block.splitlines())
norm_new = sep.join(new_block.splitlines())

assert norm_old in raw, "Old block not found in server.py"
raw = raw.replace(norm_old, norm_new, 1)
path.write_text(raw, encoding="utf-8")
print("Successfully patched server.py ExplorerManager!")
