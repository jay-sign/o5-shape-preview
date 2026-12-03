"""CLI entrypoint for o5 Shape BYOC remote worker:

    python -m cloud_worker --tunnel
    python -m cloud_worker --host 0.0.0.0 --port 8420 --token mysecret
"""
from __future__ import annotations

import argparse
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time

from tools.compute.config import encode_pairing_string

from .server import create_app_server


def _detect_lan_ip() -> str:
    """Best-effort non-loopback LAN IPv4 address for direct pairing URLs."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(0.5)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except Exception:
        pass
    return "127.0.0.1"


def _start_cloudflared(port: int) -> tuple[subprocess.Popen | None, str]:
    cf = shutil.which("cloudflared")
    if not cf:
        print("[o5-worker] Note: 'cloudflared' not found on PATH; running on local URL only.", file=sys.stderr)
        return None, ""
    proc = subprocess.Popen(
        [cf, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    url_found = ""
    pat = re.compile(r"https://[a-zA-Z0-9.-]+\.trycloudflare\.com")
    deadline = time.time() + 25.0

    def _reader():
        nonlocal url_found
        assert proc.stdout is not None
        for line in proc.stdout:
            m = pat.search(line)
            if m and not url_found:
                url_found = m.group(0)

    t = threading.Thread(target=_reader, daemon=True)
    t.start()
    while not url_found and time.time() < deadline:
        if proc.poll() is not None:
            break
        time.sleep(0.25)
    return proc, url_found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Start the o5 Shape BYOC Remote Compute Worker.")
    parser.add_argument("--host", default=os.environ.get("O5_WORKER_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("O5_WORKER_PORT", "8420")))
    parser.add_argument("--token", default=os.environ.get("O5_TOKEN", ""))
    parser.add_argument("--label", default=os.environ.get("O5_WORKER_LABEL", ""))
    parser.add_argument("--tunnel", action="store_true", default=os.environ.get("O5_TUNNEL", "") == "1")
    args = parser.parse_args(argv)

    token = args.token.strip() or secrets.token_urlsafe(24)
    srv, mgr = create_app_server(host=args.host, port=args.port, token=token, label=args.label)
    actual_port = srv.server_address[1]
    caps = mgr.capabilities
    label = args.label or caps.get("gpu") or "Remote Server"

    tunnel_proc = None
    lan_ip = _detect_lan_ip()
    public_url = f"http://{lan_ip}:{actual_port}"
    if args.tunnel:
        tunnel_proc, cf_url = _start_cloudflared(actual_port)
        if cf_url:
            public_url = cf_url
        else:
            print(
                f"[o5-worker] Tunnel unavailable; fell back to LAN endpoint http://{lan_ip}:{actual_port}. "
                f"Ensure port {actual_port} is reachable or install 'cloudflared'.",
                file=sys.stderr,
            )

    pairing = encode_pairing_string(public_url, token, label=label)
    print("\n============================================================")
    print("  o5 Shape Compute Worker Ready")
    print(f"  Hardware : {caps.get('gpu')} | CPU: {caps.get('cpu_cores')} cores")
    print(f"  Blender  : {caps.get('blender') or 'none'} | PyTorch: {caps.get('torch') or 'none'} | MuJoCo: {caps.get('mujoco') or 'none'}")
    print(f"  Endpoint : {public_url}")
    print(f"  Pairing  : {pairing}")
    print("============================================================\n")
    sys.stdout.flush()

    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()
        if tunnel_proc and tunnel_proc.poll() is None:
            tunnel_proc.terminate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
