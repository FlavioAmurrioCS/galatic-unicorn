"""Minimal non-blocking ntfy JSON stream client for MicroPython.

Uses HTTP/1.0 so the server answers without chunked encoding: the body is
plain newline-delimited JSON. Call poll() frequently from the main loop; it
never blocks for long once connected.
"""

import gc
import json
import socket
import time

import tls  # MicroPython's TLS core (ssl is a thin wrapper around it)


class NtfyStream:
    def __init__(self, host, port, topic, token=None, timeout_s=120):
        self.host = host
        self.port = port
        self.topic = topic
        self.token = token
        self.timeout_ms = timeout_s * 1000
        self.sock = None
        self.buf = b""
        self.last_id = None  # id of the last message seen
        self.last_time = None  # unix time of the last event seen (any kind)
        self.last_rx = time.ticks_ms()
        self.in_body = False
        self.backoff = 1
        self.next_try = time.ticks_ms()
        self.last_ok = time.ticks_ms()  # last time the stream was confirmed open

    @property
    def connected(self):
        return self.sock is not None

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
        self.sock = None
        self.buf = b""
        self.in_body = False

    def _connect(self):
        path = "/" + self.topic + "/json"
        # Resume after the last message so nothing sent during an outage is lost.
        # Before any message arrives, fall back to the time of the last event.
        if self.last_id:
            path += "?since=" + self.last_id
        elif self.last_time:
            path += "?since=%d" % self.last_time
        gc.collect()  # the TLS handshake needs a large free block
        addr = socket.getaddrinfo(self.host, self.port, 0, socket.SOCK_STREAM)[0][-1]
        raw = socket.socket()
        s = None
        try:
            raw.settimeout(15)
            raw.connect(addr)
            ctx = tls.SSLContext(tls.PROTOCOL_TLS_CLIENT)
            # No CA bundle on the board. verify_mode exists on the device but not in the stubs.
            ctx.verify_mode = tls.CERT_NONE  # pyrefly: ignore[missing-attribute]  # ty: ignore[missing-attribute]
            s = ctx.wrap_socket(raw, server_hostname=self.host)
            req = "GET %s HTTP/1.0\r\nHost: %s\r\nUser-Agent: galactic-unicorn\r\n" % (
                path,
                self.host,
            )
            if self.token:
                req += "Authorization: Bearer %s\r\n" % self.token
            s.write((req + "\r\n").encode())
            s.setblocking(False)
        except Exception:
            # Free the socket now: the board only has a handful of them.
            for sock in (s, raw):
                if sock is not None:
                    try:
                        sock.close()
                    except Exception:
                        pass
            raise
        self.sock = s
        self.last_rx = time.ticks_ms()
        print("ntfy: connected", path)

    def _fail(self, err):
        print("ntfy: error", repr(err))
        self.close()
        self.next_try = time.ticks_add(time.ticks_ms(), self.backoff * 1000)
        self.backoff = min(self.backoff * 2, 60)

    def poll(self):
        """Return a list of new message dicts (possibly empty)."""
        now = time.ticks_ms()
        if not self.sock:
            if time.ticks_diff(now, self.next_try) < 0:
                return []
            try:
                self._connect()
            except Exception as e:
                self._fail(e)
            return []

        try:
            data = self.sock.read(1024)
        except OSError as e:
            if e.args and e.args[0] in (11, 110):  # EAGAIN / ETIMEDOUT: no data yet
                data = None
            else:
                self._fail(e)
                return []

        if data is None:
            if time.ticks_diff(now, self.last_rx) > self.timeout_ms:
                self._fail("stream timeout")
            return []
        if data == b"":
            self._fail("closed by server")
            return []

        self.last_rx = now
        self.buf += data
        out = []
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1)
            line = line.strip()
            if not self.in_body:
                if not line:  # blank line ends the HTTP headers
                    self.in_body = True
                elif line.startswith(b"HTTP/") and b" 200" not in line:
                    self._fail(line)
                    return out
                continue
            if not line:
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            # open / keepalive / message: the stream is healthy.
            self.last_ok = now
            if ev.get("time"):
                self.last_time = ev["time"]
            if ev.get("event") == "open":
                self.backoff = 1
            elif ev.get("event") == "message":
                self.last_id = ev.get("id")
                out.append(ev)
        return out
