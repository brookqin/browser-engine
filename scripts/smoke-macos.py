#!/usr/bin/env python3
"""Check a signed macOS sidecar against a synthetic local page and fresh profile."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"<!doctype html><title>PlaybookEngineSmoke</title><p>local fixture</p>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def smoke(exe):
    with tempfile.TemporaryDirectory(prefix="be-", dir="/tmp") as tmp, \
            ThreadingHTTPServer(("127.0.0.1", 0), Page) as server, \
            socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        path = Path(tmp)
        sock = path / "e.sock"
        profile = path / "profile"
        profile.mkdir()
        Thread(target=server.serve_forever, daemon=True).start()
        env = dict(os.environ, OPENCODE_BROWSER_PROFILE=str(profile), OPENCODE_RUNE_OTEL="0")
        try:
            with (path / "engine.log").open("w+") as log:
                proc = subprocess.Popen([exe, "--socket", str(sock), "--lang", "en-US"],
                                        env=env, stdout=log, stderr=log)
                try:
                    deadline = time.monotonic() + 30
                    while True:
                        try:
                            client.connect(str(sock))
                            break
                        except (FileNotFoundError, ConnectionRefusedError):
                            if proc.poll() is not None or time.monotonic() >= deadline:
                                raise RuntimeError("Engine socket did not become ready")
                            time.sleep(0.15)

                    def send(msg):
                        client.sendall(json.dumps(msg).encode() + b"\n")

                    send(dict(type="hello", mach_service=None, pid=os.getpid(), prompts=True,
                              extensions=False, download_save=True))
                    with client.makefile("rb") as stream:
                        deadline = time.monotonic() + 30
                        while time.monotonic() < deadline:
                            client.settimeout(max(0.1, deadline - time.monotonic()))
                            line = stream.readline(2**20)
                            if not line:
                                break
                            msg = json.loads(line)
                            if msg["type"] == "ready":
                                send(dict(type="open_tab", tab_id=1,
                                          url=f"http://127.0.0.1:{server.server_port}/",
                                          width_pt=640, height_pt=480, scale=1, focused=True))
                            if (msg["type"] == "tab_update"
                                    and msg.get("tab", {}).get("title") == "PlaybookEngineSmoke"):
                                send(dict(type="shutdown"))
                                if proc.wait(timeout=12) != 0:
                                    raise RuntimeError("Engine reported a non-zero exit")
                                print("IPC handshake, local page, and shutdown passed.")
                                return
                    raise RuntimeError("Local page title was not received")
                except Exception:
                    log.seek(0)
                    print(log.read()[-8000:], file=sys.stderr)
                    raise
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                        try:
                            proc.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            proc.wait()
        finally:
            server.shutdown()


if __name__ == "__main__":
    smoke(sys.argv[1])
