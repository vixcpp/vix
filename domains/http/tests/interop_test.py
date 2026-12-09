#!/usr/bin/env python3
"""Private, finite HTTP/HTTPS interoperability matrix; no production dependency."""
import argparse
import os
import queue
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
from pathlib import Path


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def credentials(folder, openssl, env):
    cert, key = folder / "interop-cert.pem", folder / "interop-key.pem"
    subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-sha256", "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1",
                    "-addext", "extendedKeyUsage=serverAuth", "-keyout", str(key),
                    "-out", str(cert)], env=env, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return cert, key


def external_reply(mode):
    if mode == "fixed64":
        body = b"s" * 65536
        return b"HTTP/1.1 200 OK\r\nContent-Length: 65536\r\n\r\n" + body
    if mode == "chunked64":
        chunks = b"".join(b"4000\r\n" + b"c" * 16384 + b"\r\n" for _ in range(4))
        return (b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n" +
                chunks + b"0\r\nX-End: yes\r\n\r\n")
    if mode == "head":
        return b"HTTP/1.1 200 OK\r\nContent-Length: 9\r\n\r\n"
    if mode == "204":
        return b"HTTP/1.1 204 No Content\r\n\r\n"
    if mode == "close":
        return b"HTTP/1.1 200 OK\r\nConnection: close\r\n\r\nclose"
    if mode == "incomplete":
        return b"HTTP/1.1 200 OK\r\nContent-Length: 10\r\n\r\nshort"
    raise ValueError(mode)


class ExternalServer:
    def __init__(self, protocol, mode, cert, key, tls_version):
        self.listener = socket.socket()
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(1)
        self.listener.settimeout(15)
        self.port = self.listener.getsockname()[1]
        self.protocol, self.mode = protocol, mode
        self.cert, self.key, self.tls_version = cert, key, tls_version
        self.request = None
        self.error = None
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        try:
            conn, _ = self.listener.accept()
            with conn:
                conn.settimeout(15)
                if self.protocol == "https":
                    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                    context.load_cert_chain(self.cert, self.key)
                    value = (ssl.TLSVersion.TLSv1_2 if self.tls_version == "12"
                             else ssl.TLSVersion.TLSv1_3)
                    context.minimum_version = context.maximum_version = value
                    conn = context.wrap_socket(conn, server_side=True)
                with conn:
                    data = bytearray()
                    while b"\r\n\r\n" not in data:
                        part = conn.recv(8192)
                        require(part, "request header truncated")
                        data.extend(part)
                    header, body = bytes(data).split(b"\r\n\r\n", 1)
                    length = 0
                    for line in header.split(b"\r\n"):
                        if line.lower().startswith(b"content-length:"):
                            length = int(line.split(b":", 1)[1].strip())
                    while len(body) < length:
                        part = conn.recv(min(8192, length - len(body)))
                        require(part, "request body truncated")
                        body += part
                    self.request = (header.split(b" ", 1)[0].decode(), len(body))
                    conn.sendall(external_reply(self.mode))
                    if self.protocol == "https" and self.mode != "incomplete":
                        conn.settimeout(0.5)
                        try:
                            conn.unwrap()  # send a valid TLS close_notify
                        except (ssl.SSLError, OSError):
                            pass  # Vix may retire a complete framed exchange first
        except Exception as error:
            self.error = error
        finally:
            self.listener.close()

    def finish(self, allow_error=False):
        self.thread.join(17)
        require(not self.thread.is_alive(), "external server timeout")
        if not allow_error:
            require(self.error is None, f"external server error: {self.error}")


class ExternalBatchServer:
    def __init__(self, count, cert, key, protocol="https"):
        self.count = count
        self.protocol = protocol
        self.listener = socket.socket()
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(8)
        self.listener.settimeout(30)
        self.port = self.listener.getsockname()[1]
        self.context = None
        if protocol == "https":
            self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self.context.load_cert_chain(cert, key)
            self.context.minimum_version = self.context.maximum_version = ssl.TLSVersion.TLSv1_3
        self.error = None
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        try:
            for _ in range(self.count):
                raw, _ = self.listener.accept()
                with raw:
                    raw.settimeout(15)
                    connection = (self.context.wrap_socket(raw, server_side=True)
                                  if self.context else raw)
                    try:
                        request = bytearray()
                        while b"\r\n\r\n" not in request:
                            part = connection.recv(8192)
                            require(part, "batch request truncated")
                            request.extend(part)
                        connection.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nOK")
                    finally:
                        if connection is not raw:
                            connection.close()
        except Exception as error:
            self.error = error
        finally:
            self.listener.close()

    def finish(self):
        self.thread.join(120)
        require(not self.thread.is_alive(), "batch server timeout")
        require(self.error is None, f"batch server error: {self.error}")


def vix_client(peer, protocol, method, body_size, cert, identity_kind, identity,
               tls_version, expected):
    server = ExternalServer(protocol, peer, cert, KEY, tls_version)
    command = [PEER, "client", protocol, str(server.port), method, str(body_size),
               str(cert), identity_kind, identity, tls_version]
    result = subprocess.run(command, env=ENV, text=True, capture_output=True, timeout=18)
    server.finish()
    require(result.returncode == 0,
            f"Vix client exit {result.returncode}: {result.stdout!r} {result.stderr}")
    require(result.stdout.strip() == expected,
            f"Vix client {protocol}/{peer}/{method}: {result.stdout!r}, expected {expected!r}")
    require(server.request == (method, body_size), f"external request: {server.request}")


def vix_server(protocol, method, status, response_size, request_size, cert, key,
               tls_version, identity, python_tls_client=False,
               peer_close="reciprocal"):
    port = free_port()
    command = [PEER, "server", protocol, str(port), str(status), str(response_size),
               str(cert), str(key), "unused", tls_version]
    process = subprocess.Popen(command, env=ENV, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, bufsize=1)
    try:
        ready_line = queue.Queue(maxsize=1)
        ready_reader = threading.Thread(
            target=lambda: ready_line.put(process.stdout.readline()), daemon=True)
        ready_reader.start()
        try:
            ready = ready_line.get(timeout=15)
        except queue.Empty:
            ready = ""
        require(ready.strip() == "READY", "Vix server not ready")
        if python_tls_client:
            context = ssl.create_default_context(cafile=str(cert))
            value = (ssl.TLSVersion.TLSv1_2 if tls_version == "12"
                     else ssl.TLSVersion.TLSv1_3)
            context.minimum_version = context.maximum_version = value
            with socket.create_connection(("127.0.0.1", port), timeout=15) as raw:
                with context.wrap_socket(raw, server_hostname=identity) as client:
                    client.settimeout(15)
                    request = (f"{method} /interop HTTP/1.1\r\nHost: {identity}\r\n"
                               f"Content-Length: {request_size}\r\n"
                               "Connection: close\r\n\r\n").encode()
                    client.sendall(request + b"v" * request_size)
                    received = bytearray()
                    while b"\r\n\r\n" not in received:
                        part = client.recv(8192)
                        require(part, "Python TLS client received truncated headers")
                        received.extend(part)
                    headers, body = bytes(received).split(b"\r\n\r\n", 1)
                    require(headers.startswith(f"HTTP/1.1 {status} ".encode()),
                            "Python TLS client status mismatch")
                    expected_body_size = 0 if method == "HEAD" else response_size
                    while len(body) < expected_body_size:
                        part = client.recv(min(8192, expected_body_size - len(body)))
                        require(part, "Python TLS client received truncated body")
                        body += part
                    require(len(body) == expected_body_size,
                            f"Python TLS client response size {len(body)} != {expected_body_size}")
                    if peer_close == "reciprocal":
                        client.unwrap()
                    elif peer_close == "held_open":
                        # The server must finish after sending its own alert,
                        # while this authenticated client is still connected.
                        process.wait(timeout=3)
                        require(process.returncode == 0,
                                f"server waited for peer close: {process.returncode}")
                    else:
                        require(peer_close == "transport_close", "unknown peer close mode")
        else:
            url = f"{protocol}://{identity}:{port}/interop"
            output = Path(TEMP) / "curl-body"
            curl = shutil.which("curl")
            require(curl is not None, "curl executable is required for external-client cases")
            command = [curl, "--noproxy", "*", "--http1.1", "--max-time", "15",
                       "-sS", "-o", str(output), "-w", "%{http_code}"]
            if protocol == "https":
                command += ["--cacert", str(cert), "--resolve",
                            f"{identity}:{port}:127.0.0.1"]
                command += (["--tlsv1.2", "--tls-max", "1.2"] if tls_version == "12"
                            else ["--tlsv1.3", "--tls-max", "1.3"])
            if method == "HEAD":
                command += ["-I"]
            elif request_size:
                payload = Path(TEMP) / "curl-payload"
                payload.write_bytes(b"v" * request_size)
                command += ["-X", method, "--data-binary", "@" + str(payload)]
            command += [url]
            result = subprocess.run(command, env=ENV, text=True, capture_output=True, timeout=18)
            require(result.returncode == 0, f"curl exit {result.returncode}: {result.stderr}")
            require(result.stdout[-3:] == str(status), f"curl status: {result.stdout!r}")
            if method != "HEAD":
                require(output.stat().st_size == response_size,
                        f"curl response size {output.stat().st_size} != {response_size}")
        stdout, stderr = process.communicate(timeout=18)
        require(process.returncode == 0, f"Vix server exit {process.returncode}: {stderr}")
        require(f"REQUEST {method} {request_size}" in stdout,
                f"Vix server request: {stdout!r}")
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--peer", required=True)
    parser.add_argument("--openssl", required=True)
    parser.add_argument("--probe-curl-204", action="store_true")
    parser.add_argument("--memory-probe", type=int, default=0)
    parser.add_argument("--memory-probe-protocol", choices=("http", "https"),
                        default="https")
    args = parser.parse_args()
    PEER = args.peer
    ENV = os.environ.copy()
    openssl_root = Path(args.openssl).parent.parent
    if os.name == "nt":
        ENV["PATH"] = str(Path(args.openssl).parent) + os.pathsep + ENV.get("PATH", "")
    elif sys.platform == "darwin":
        openssl_lib = str(openssl_root / "lib")
        ENV["DYLD_LIBRARY_PATH"] = openssl_lib + os.pathsep + ENV.get("DYLD_LIBRARY_PATH", "")
    else:
        openssl_lib = str(openssl_root / "lib64")
        ENV["LD_LIBRARY_PATH"] = openssl_lib + os.pathsep + ENV.get("LD_LIBRARY_PATH", "")
    with tempfile.TemporaryDirectory(prefix="vix-http-interop-") as TEMP:
        config = Path(TEMP) / "openssl.cnf"
        config.write_text("[req]\ndistinguished_name = req_dn\n[req_dn]\n", encoding="utf-8")
        ENV["OPENSSL_CONF"] = str(config)
        cert, KEY = credentials(Path(TEMP), args.openssl, ENV)
        # Only the OpenSSL command-line fixture generator needs this file.
        ENV.pop("OPENSSL_CONF")
        if args.probe_curl_204:
            vix_server("https", "GET", 204, 0, 0, cert, KEY,
                       "12", "localhost")
            print("PROBE curl received HTTPS 204; Vix server completed local TLS closure")
            raise SystemExit(0)
        if args.memory_probe:
            require(args.memory_probe <= 2000, "memory probe is bounded to 2000 exchanges")
            server = ExternalBatchServer(args.memory_probe, cert, KEY,
                                         args.memory_probe_protocol)
            command = [PEER, "client_batch", args.memory_probe_protocol,
                       str(server.port), "GET",
                       str(args.memory_probe), str(cert), "dns", "localhost", "13"]
            result = subprocess.run(command, env=ENV, text=True, capture_output=True,
                                    timeout=120)
            server.finish()
            print(result.stdout, end="", flush=True)
            require(result.returncode == 0,
                    f"batch peer exit {result.returncode}: {result.stderr}")
            raise SystemExit(0)
        cases = [
            ("http", "fixed64", "GET", 0, "dns", "localhost", "13", "OK 200 65536"),
            ("http", "chunked64", "POST", 65536, "dns", "localhost", "13", "OK 200 65536"),
            ("http", "head", "HEAD", 0, "dns", "localhost", "13", "OK 200 0"),
            ("http", "204", "GET", 0, "dns", "localhost", "13", "OK 204 0"),
            ("http", "close", "GET", 0, "dns", "localhost", "13", "OK 200 5"),
            ("http", "incomplete", "GET", 0, "dns", "localhost", "13", "FAIL"),
            ("https", "fixed64", "GET", 0, "dns", "localhost", "12", "OK 200 65536"),
            ("https", "chunked64", "POST", 65536, "ip", "127.0.0.1", "13", "OK 200 65536"),
            ("https", "head", "HEAD", 0, "dns", "localhost", "13", "OK 200 0"),
            ("https", "204", "GET", 0, "dns", "localhost", "12", "OK 204 0"),
            ("https", "incomplete", "GET", 0, "dns", "localhost", "13", "FAIL"),
        ]
        passed = 0
        for case in cases:
            expected = case[-1]
            if expected == "FAIL":
                server = ExternalServer(case[0], case[1], cert, KEY, case[6])
                command = [PEER, "client", case[0], str(server.port), case[2],
                           str(case[3]), str(cert), case[4], case[5], case[6]]
                result = subprocess.run(command, env=ENV, text=True, capture_output=True,
                                        timeout=18)
                server.finish()
                require(result.returncode == 0 and result.stdout.startswith("FAIL "),
                        f"incomplete response accepted: {result.stdout!r} {result.stderr!r}")
            else:
                vix_client(case[1], case[0], case[2], case[3], cert,
                           case[4], case[5], case[6], expected)
            passed += 1
            print(f"PASS Vix-client/{case[0]}/{case[1]}/{case[6]}", flush=True)
        for kind, identity in [("dns", "wrong.local"), ("ip", "127.0.0.2")]:
            server = ExternalServer("https", "fixed64", cert, KEY, "13")
            command = [PEER, "client", "https", str(server.port), "GET", "0",
                       str(cert), kind, identity, "13"]
            result = subprocess.run(command, env=ENV, text=True, capture_output=True,
                                    timeout=18)
            server.finish(allow_error=True)
            require(result.returncode == 0 and result.stdout.strip() == "FAIL vix.tls 2",
                    f"mismatched {kind} identity accepted: {result.stdout!r}")
            passed += 1
            print(f"PASS Vix-client/https/{kind}-mismatch", flush=True)
        # Independent curl client against Vix's single-request server.
        for case in [
            ("http", "GET", 200, 65536, 0, "13", "localhost"),
            ("http", "POST", 200, 2, 65536, "13", "localhost"),
            ("http", "HEAD", 200, 65536, 0, "13", "localhost"),
            ("http", "GET", 204, 0, 0, "13", "localhost"),
            ("https", "GET", 200, 65536, 0, "12", "localhost"),
            ("https", "POST", 200, 2, 65536, "13", "127.0.0.1", True),
            ("https", "HEAD", 200, 65536, 0, "13", "localhost", True),
            ("https", "GET", 204, 0, 0, "12", "localhost", True),
        ]:
            # Python's reciprocal close remains a separate TLS protocol case.
            python_client = (len(case) > 7 and case[7]) or (
                os.name == "nt" and case[0] == "https")
            vix_server(*case[:5], cert, KEY, case[5], case[6], python_client)
            passed += 1
            peer_name = "python-client" if python_client else "curl-client"
            print(f"PASS {peer_name}/{case[0]}/{case[1]}/{case[5]}", flush=True)
        for version in ("12", "13"):
            for method, status, size in (("GET", 204, 0),
                                         ("HEAD", 200, 65536),
                                         ("GET", 200, 65536)):
                for close in ("transport_close", "held_open"):
                    vix_server("https", method, status, size, 0, cert, KEY,
                               version, "localhost", True, close)
                    passed += 1
                    print(f"PASS python-client/https/{method}/{status}/{version}/{close}",
                          flush=True)
        print(f"PASS {passed}/{passed} external interoperability cases", flush=True)
