#!/usr/bin/env python3
"""Installed CLI browser-publication activity against a disposable HTTPS authority."""
import argparse
import errno
import http.server
import json
import os
import pathlib
import pty
import select
import signal
import ssl
import subprocess
import sys
import tempfile
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "modules/cli/tests"))
from ProgressHistoryPtyTest import reconstruct  # noqa: E402


class Authority(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    mode = "approved"
    polls = 0
    public_url = ""
    publications = 0

    def log_message(self, *_args):
        pass

    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length))
        if self.path == "/api/v1/authorizations":
            assert body["publisher"] == "example" and body["package"] == "sample"
            assert body["version"] == "1.0.0" and body["content_id"].startswith("sha256:")
            self.reply(201, {"authorization_url": self.public_url + "/authorize?code=TEST-123456",
                             "package_url": self.public_url + "/example/sample",
                             "code": "TEST-123456", "poll_token": "vixpoll_" + "a" * 64})
        elif self.path == "/api/v1/authorizations/poll":
            assert body["poll_token"] == "vixpoll_" + "a" * 64
            type(self).polls += 1
            if self.mode == "denied":
                self.reply(200, {"status": "denied"})
            elif type(self).polls < 2:
                self.reply(200, {"status": "pending"})
            else:
                self.reply(200, {"status": "approved", "publication_token": "browser-grant"})
        elif self.path == "/packages":
            assert self.headers.get("Authorization") == "Bearer browser-grant"
            assert body["protocol"] == "vix-package-publication-v1"
            type(self).publications += 1
            self.reply(201, {"status": "accepted"})
        else:
            self.reply(404, {"status": "not_found"})


def terminal_run(cli, cwd, env):
    master, slave = pty.openpty()
    try:
        proc = subprocess.Popen([str(cli), "publish"], cwd=cwd, env=env,
                                stdin=subprocess.DEVNULL, stdout=slave, stderr=slave)
    finally:
        os.close(slave)
    chunks = bytearray()
    observed_live = False
    deadline = time.monotonic() + 20
    try:
        while time.monotonic() < deadline:
            ready, _, _ = select.select([master], [], [], .2)
            if ready:
                try:
                    chunk = os.read(master, 65536)
                except OSError as error:
                    if error.errno == errno.EIO:
                        break
                    raise
                if not chunk:
                    break
                chunks.extend(chunk)
                if b"Waiting for authorization..." in chunks and proc.poll() is None:
                    observed_live = True
            elif proc.poll() is not None:
                break
        else:
            proc.kill()
            raise AssertionError(f"publication fixture exceeded deadline (polls={Authority.polls}): " + chunks.decode(errors="replace"))
        assert proc.wait(timeout=3) == 0, chunks.decode(errors="replace")
    finally:
        os.close(master)
    screen, _ = reconstruct(bytes(chunks))
    assert observed_live, "waiting activity was not visible while authorization was pending"
    assert screen.index("Waiting for authorization ") < screen.index("Authorization approved"), screen
    assert "Published example/sample@1.0.0" in screen, screen
    assert "https://localhost:" in screen and "/example/sample" in screen, screen
    return screen


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", type=pathlib.Path, required=True)
    args = parser.parse_args()
    cli = args.cli.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="vix-browser-publication-") as temp:
        root = pathlib.Path(temp)
        cert, key = root / "server.pem", root / "server.key"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-keyout", str(key), "-out", str(cert), "-subj", "/CN=localhost",
                        "-addext", "subjectAltName=DNS:localhost", "-days", "1"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Authority)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(str(cert), str(key))
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        Authority.public_url = f"https://localhost:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            project = root / "publisher"
            (project / "include").mkdir(parents=True)
            (project / "src").mkdir()
            (project / "vix.package.toml").write_text(
                'format = 1\n[package]\nsource = "registry"\nregistry = "vix"\n'
                'publisher = "example"\nname = "sample"\nversion = "1.0.0"\n'
                '[integration]\ntype = "native-vix"\ninclude-roots = ["include"]\n'
                '[[exports]]\nname = "core"\nproject-target = "sample_core"\n')
            (project / "vix.toml").write_text(
                'format = 1\n[project]\nname = "sample"\n[[targets]]\n'
                'name = "sample_core"\nkind = "static"\nsources = ["src/sample.cpp"]\n'
                '[targets.includes]\npublic = ["include"]\n')
            (project / "include/sample.hpp").write_text('#pragma once\nint sample();\n')
            (project / "src/sample.cpp").write_text('#include "sample.hpp"\nint sample(){return 42;}\n')
            config = root / "publishing.toml"
            config.write_text(f'format = 1\n[registries.vix]\nendpoint = "{Authority.public_url}"\n')
            env = os.environ.copy()
            for name in ("CI", "VIX_REGISTRY_TOKEN", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
                         "http_proxy", "https_proxy", "all_proxy"):
                env.pop(name, None)
            env.update({"HOME": str(root), "XDG_CONFIG_HOME": str(root / "config"),
                        "SSL_CERT_FILE": str(cert), "VIX_PUBLISH_CONFIG": str(config), "NO_COLOR": "1"})
            screen = terminal_run(cli, project, env)
            assert Authority.publications == 1 and Authority.polls == 2
            Authority.polls = 0
            verbose = subprocess.run([str(cli), "publish", "--verbose"], cwd=project, env=env,
                                     text=True, capture_output=True, timeout=20)
            assert verbose.returncode == 0, verbose.stdout + verbose.stderr
            assert "Waiting for authorization " in verbose.stdout
            assert "Content sha256:" in verbose.stdout
            assert Authority.public_url + "/example/sample" in verbose.stdout
            assert Authority.publications == 2
            Authority.mode = "denied"
            denied = subprocess.run([str(cli), "publish"], cwd=project, env=env,
                                    text=True, capture_output=True, timeout=12)
            assert denied.returncode != 0
            assert "Waiting for authorization " in denied.stdout
            assert "authorization was denied" in denied.stderr
            assert Authority.publications == 2
            print(json.dumps({"result": "PASS", "approved_polls": 2, "published": Authority.publications,
                              "history_line": next(line for line in screen.splitlines()
                                                   if line.startswith("Waiting for authorization "))}))
        finally:
            server.shutdown()
            thread.join(timeout=3)
            server.server_close()


if __name__ == "__main__":
    main()
