"""Вспомогательные серверы для тестов.

Здесь нет моков «на словах»: поднимаются настоящие локальные серверы.

* :class:`FakeSocks5Proxy` — минимальный SOCKS5-прокси, который запоминает,
  куда его просили подключиться. Именно он доказывает, что проверка Tor
  реально идёт через прокси, а не напрямую.
* :class:`FakeJsonServer` — HTTP-сервер, отдающий заданный JSON.
"""

from __future__ import annotations

import json
import re
import socket
import struct
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


def strip_docstrings(text: str) -> str:
    """Убрать тройные кавычки из исходника.

    Нужно статическим проверкам: в докстроках модулей намеренно описаны
    старые баги (``shutil.rmtree("~/.cache")``, ``check_webrtc`` и т.п.),
    и такие упоминания не должны считаться кодом.
    """
    return re.sub(r'""".*?"""', "", text, flags=re.S)


def recv_exactly(sock: socket.socket, count: int) -> bytes:
    """Прочитать ровно ``count`` байт (или меньше, если соединение закрыто)."""
    chunks: list[bytes] = []
    remaining = count
    while remaining > 0:
        chunk = sock.recv(remaining)
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


class FakeSocks5Proxy:
    """SOCKS5-прокси без аутентификации, только CONNECT."""

    def __init__(self) -> None:
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind(("127.0.0.1", 0))
        self.socket.listen(16)
        self.host, self.port = self.socket.getsockname()
        #: Куда просили подключиться: список (host, port).
        self.requests: list[tuple[str, int]] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> FakeSocks5Proxy:
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        try:
            self.socket.close()
        except OSError:
            pass
        if self._thread is not None:
            self._thread.join(timeout=2)

    def __enter__(self) -> FakeSocks5Proxy:
        return self.start()

    def __exit__(self, *exc_info) -> None:
        self.stop()

    # ------------------------------------------------------------------
    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                connection, _ = self.socket.accept()
            except OSError:
                return
            threading.Thread(
                target=self._handle, args=(connection,), daemon=True
            ).start()

    def _handle(self, connection: socket.socket) -> None:
        try:
            with connection:
                greeting = recv_exactly(connection, 2)
                if len(greeting) < 2 or greeting[0] != 0x05:
                    return
                methods = recv_exactly(connection, greeting[1])
                if len(methods) < greeting[1]:
                    return
                connection.sendall(b"\x05\x00")  # выбран метод «без аутентификации»

                header = recv_exactly(connection, 4)
                if len(header) < 4:
                    return
                _, command, _, address_type = header
                if command != 0x01:  # поддерживаем только CONNECT
                    connection.sendall(b"\x05\x07\x00\x01\x00\x00\x00\x00\x00\x00")
                    return

                if address_type == 0x01:  # IPv4
                    host = socket.inet_ntoa(recv_exactly(connection, 4))
                elif address_type == 0x03:  # доменное имя
                    length = recv_exactly(connection, 1)[0]
                    host = recv_exactly(connection, length).decode("idna", "ignore")
                elif address_type == 0x04:  # IPv6
                    host = socket.inet_ntop(socket.AF_INET6, recv_exactly(connection, 16))
                else:
                    connection.sendall(b"\x05\x08\x00\x01\x00\x00\x00\x00\x00\x00")
                    return

                port = struct.unpack(">H", recv_exactly(connection, 2))[0]
                self.requests.append((host, port))

                try:
                    upstream = socket.create_connection((host, port), timeout=5)
                except OSError:
                    connection.sendall(b"\x05\x05\x00\x01\x00\x00\x00\x00\x00\x00")
                    return

                with upstream:
                    connection.sendall(b"\x05\x00\x00\x01\x00\x00\x00\x00\x00\x00")
                    self._relay(connection, upstream)
        except OSError:
            return

    @staticmethod
    def _relay(left: socket.socket, right: socket.socket) -> None:
        """Двусторонняя перекачка байт до закрытия любой из сторон."""
        done = threading.Event()

        def pump(source: socket.socket, target: socket.socket) -> None:
            try:
                while not done.is_set():
                    data = source.recv(65536)
                    if not data:
                        break
                    target.sendall(data)
            except OSError:
                pass
            finally:
                done.set()

        first = threading.Thread(target=pump, args=(left, right), daemon=True)
        first.start()
        pump(right, left)
        first.join(timeout=2)


class FakeJsonServer:
    """HTTP-сервер, отдающий фиксированный JSON на любой путь."""

    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.requests = 0

        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self) -> None:  # noqa: N802 - API http.server
                outer.requests += 1
                body = json.dumps(outer.payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args) -> None:  # тишина в выводе тестов
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.host, self.port = self.server.server_address
        self._thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/api/ip"

    def start(self) -> FakeJsonServer:
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2)

    def __enter__(self) -> FakeJsonServer:
        return self.start()

    def __exit__(self, *exc_info) -> None:
        self.stop()


class IsolatedHome:
    """Временный HOME/XDG, чтобы тесты не трогали настоящие данные."""

    def __init__(self, tmp_path) -> None:
        self.tmp_path = tmp_path
        self._saved: dict[str, str | None] = {}

    def __enter__(self) -> IsolatedHome:
        import os

        keys = (
            "HOME",
            "XDG_DATA_HOME",
            "XDG_CONFIG_HOME",
            "XDG_CACHE_HOME",
            "XDG_STATE_HOME",
        )
        for key in keys:
            self._saved[key] = os.environ.get(key)
        os.environ["HOME"] = str(self.tmp_path)
        for key in keys[1:]:
            os.environ.pop(key, None)
        return self

    def __exit__(self, *exc_info) -> None:
        import os

        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
