import http.server
import threading

import pytest

from tools.web_tools import WebClient


@pytest.fixture
def server(monkeypatch):
    # Ensure ambient proxy env vars on the machine do not intercept 127.0.0.1 test requests.
    for key in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self):
            if self.path == "/old":
                self.send_response(301); self.send_header("Location", "/new"); self.end_headers()
            elif self.path == "/loop":
                self.send_response(302); self.send_header("Location", "/loop"); self.end_headers()
            elif self.path == "/big":
                self.send_response(200); self.end_headers(); self.wfile.write(b"x" * 5000)
            else:
                self.send_response(200); self.send_header("Content-Type", "text/plain"); self.end_headers()
                self.wfile.write(b"hello")
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_redirects_are_followed(server):
    c = WebClient(allow_private_network=True)
    r = c.get(server + "/old", retries=0)
    assert r["success"] and r["content"] == "hello"


def test_redirect_loop_is_reported(server):
    r = WebClient(allow_private_network=True).get(server + "/loop", retries=0)
    assert not r["success"] and "redirect" in r["error"]


def test_redirect_into_private_network_is_blocked_by_default(server):
    r = WebClient().get(server + "/old", retries=0)
    assert not r["success"] and "private" in r["error"]


def test_download_follows_redirects_and_leaves_no_partial_file(server, tmp_path):
    c = WebClient(allow_private_network=True)
    ok = c.download(server + "/old", str(tmp_path / "a.txt"))
    assert ok["success"] and (tmp_path / "a.txt").read_bytes() == b"hello"
    bad = c.download(server + "/big", str(tmp_path / "b.bin"), max_bytes=100)
    assert not bad["success"]
    assert not (tmp_path / "b.bin").exists() and not (tmp_path / "b.bin.part").exists()
    (tmp_path / "keep.txt").write_text("precious")
    c.download(server + "/big", str(tmp_path / "keep.txt"), max_bytes=100)
    assert (tmp_path / "keep.txt").read_text() == "precious"
