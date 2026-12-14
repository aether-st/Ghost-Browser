"""TorManager: поиск бинарника, честный статус, реальная проверка выхода."""

from __future__ import annotations

import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core.tor_manager import TorBackend, TorManager, TorStatus
from tests.support import FakeJsonServer, FakeSocks5Proxy, IsolatedHome


def make_executable(path: Path, mode: int = 0o755) -> Path:
    path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    path.chmod(mode)
    return path


class TestFindBinary(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self._home = IsolatedHome(self.tmp)
        self._home.__enter__()
        # Убираем PATH и переменную окружения, чтобы тест был детерминирован.
        patcher = mock.patch.dict(
            os.environ, {"PATH": "", "GHOST_TOR_BINARY": ""}, clear=False
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self) -> None:
        self._home.__exit__(None, None, None)
        self._tmp.cleanup()

    def test_ignores_windows_binary(self) -> None:
        """``tor.exe`` — прошлый баг: на Linux он не запускается."""
        exe = make_executable(self.tmp / "tor.exe", 0o755)
        self.assertIsNone(TorManager(binary=str(exe)).find_binary())

    def test_finds_executable(self) -> None:
        binary = make_executable(self.tmp / "tor")
        self.assertEqual(TorManager(binary=str(binary)).find_binary(), binary)

    def test_rejects_non_executable(self) -> None:
        plain = self.tmp / "tor"
        plain.write_text("не бинарник", encoding="utf-8")
        plain.chmod(0o644)
        self.assertIsNone(TorManager(binary=str(plain)).find_binary())

    def test_rejects_directory(self) -> None:
        directory = self.tmp / "tor"
        directory.mkdir()
        self.assertIsNone(TorManager(binary=str(directory)).find_binary())

    def test_env_variable_is_used(self) -> None:
        binary = make_executable(self.tmp / "tor-custom")
        with mock.patch.dict(os.environ, {"GHOST_TOR_BINARY": str(binary)}):
            self.assertEqual(TorManager().find_binary(), binary)


class TestDetectAndStatus(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self._home = IsolatedHome(self.tmp)
        self._home.__enter__()

    def tearDown(self) -> None:
        self._home.__exit__(None, None, None)
        self._tmp.cleanup()

    def test_detects_external_tor(self) -> None:
        with FakeSocks5Proxy() as proxy:
            status = TorManager(socks_port=proxy.port).detect()
        self.assertTrue(status.running)
        self.assertEqual(status.backend, TorBackend.EXTERNAL)
        self.assertFalse(status.verified, "без проверки выхода verified обязан быть False")

    def test_no_tor_means_not_running(self) -> None:
        with socket.socket() as probe:  # заведомо свободный порт
            probe.bind(("127.0.0.1", 0))
            free_port = probe.getsockname()[1]
        with mock.patch.dict(os.environ, {"PATH": "", "GHOST_TOR_BINARY": ""}):
            status = TorManager(socks_port=free_port).detect()
        self.assertFalse(status.running)
        self.assertEqual(status.backend, TorBackend.NONE)
        self.assertIn("НЕ НАЙДЕН", status.label())
        self.assertEqual(status.severity(), "error")

    def test_stop_does_not_kill_external_tor(self) -> None:
        """Чужой Tor (Tor Browser, systemd) останавливать нельзя."""
        proxy = FakeSocks5Proxy().start()
        try:
            manager = TorManager(socks_port=proxy.port)
            manager.detect()
            manager.stop()
            self.assertTrue(
                manager.status.running,
                "внешний Tor должен продолжать работать",
            )
        finally:
            proxy.stop()

    def test_label_is_honest_when_unverified(self) -> None:
        status = TorStatus(running=True, verified=False)
        self.assertIn("НЕ ПОДТВЕРЖДЁН", status.label())
        self.assertEqual(status.severity(), "warn")
        self.assertFalse(status.trustworthy)

    def test_trustworthy_requires_both_flags(self) -> None:
        self.assertFalse(TorStatus(running=True, verified=False).trustworthy)
        self.assertFalse(TorStatus(running=False, verified=True).trustworthy)
        self.assertTrue(TorStatus(running=True, verified=True).trustworthy)

    def test_install_hint_has_no_autodownload(self) -> None:
        hint = TorManager().install_hint()
        self.assertIn("apt install tor", hint)
        self.assertNotIn("tor-win32", hint)


class TestVerify(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self._home = IsolatedHome(self.tmp)
        self._home.__enter__()

    def tearDown(self) -> None:
        self._home.__exit__(None, None, None)
        self._tmp.cleanup()

    def test_verify_goes_through_proxy_and_confirms(self) -> None:
        with FakeJsonServer({"IsTor": True, "IP": "185.220.101.7"}) as server, \
                FakeSocks5Proxy() as proxy:
            manager = TorManager(socks_port=proxy.port, check_url=server.url)
            status = manager.verify(timeout=10)

            self.assertTrue(status.verified)
            self.assertEqual(status.exit_ip, "185.220.101.7")
            self.assertTrue(status.trustworthy)
            # Главное доказательство: запрос ушёл именно через прокси.
            self.assertTrue(proxy.requests, "запрос не прошёл через SOCKS-прокси")
            self.assertEqual(proxy.requests[0][1], server.port)

    def test_verify_rejects_non_tor_exit(self) -> None:
        """Прокси ответил, но IsTor=false — значит, трафик не анонимен."""
        with FakeJsonServer({"IsTor": False, "IP": "203.0.113.5"}) as server, \
                FakeSocks5Proxy() as proxy:
            manager = TorManager(socks_port=proxy.port, check_url=server.url)
            status = manager.verify(timeout=10)

        self.assertFalse(status.verified)
        self.assertFalse(status.trustworthy)
        self.assertIn("НЕ выходной узел", status.detail)

    def test_verify_without_proxy_is_honest(self) -> None:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            free_port = probe.getsockname()[1]

        manager = TorManager(socks_port=free_port, check_url="http://127.0.0.1:1/api/ip")
        status = manager.verify(timeout=2)

        self.assertFalse(status.verified)
        self.assertFalse(status.running)
        self.assertIn("не отвечает", status.detail)

    def test_verify_network_failure_does_not_claim_success(self) -> None:
        """Прокси жив, но эндпоинт недоступен → «не подтверждено», не «ок»."""
        with FakeSocks5Proxy() as proxy:
            manager = TorManager(
                socks_port=proxy.port,
                check_url="http://127.0.0.1:9/api/ip",  # порт-«чёрная дыра»
            )
            status = manager.verify(timeout=5)

        self.assertTrue(status.running)
        self.assertFalse(status.verified)
        self.assertIn("подтвердить выход не удалось", status.detail)
        self.assertEqual(status.severity(), "warn")


if __name__ == "__main__":
    unittest.main()
