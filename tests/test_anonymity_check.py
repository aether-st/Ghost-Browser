"""AnonymityCheck: проверки не должны утекать напрямую.

Прежний код делал ``requests.get("https://api.ipify.org")`` без прокси и
показывал пользователю его настоящий IP, называя это проверкой анонимности.
"""

from __future__ import annotations

import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core.anonymity_check import AnonymityCheck
from core.tor_manager import TorManager
from tests.support import FakeJsonServer, FakeSocks5Proxy, IsolatedHome, strip_docstrings


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


class TestAnonymityCheck(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self._home = IsolatedHome(self.tmp)
        self._home.__enter__()

    def tearDown(self) -> None:
        self._home.__exit__(None, None, None)
        self._tmp.cleanup()

    def test_check_confirms_tor_through_proxy(self) -> None:
        with FakeJsonServer({"IsTor": True, "IP": "185.220.101.7"}) as server, \
                FakeSocks5Proxy() as proxy:
            tor = TorManager(socks_port=proxy.port)
            tor.detect()
            check = AnonymityCheck(tor, endpoints=(server.url,))
            report = check.check()

            self.assertTrue(report.ok)
            self.assertEqual(report.exit_ip, "185.220.101.7")
            self.assertTrue(report.is_tor)
            self.assertTrue(proxy.requests, "запрос не прошёл через прокси")

    def test_no_direct_request_when_proxy_is_down(self) -> None:
        """Ключевой тест: без Tor не должно быть ни одного прямого запроса."""
        with FakeJsonServer({"IsTor": True, "IP": "185.220.101.7"}) as server:
            tor = TorManager(socks_port=free_port())
            check = AnonymityCheck(tor, endpoints=(server.url,))
            report = check.check()

            self.assertFalse(report.ok)
            self.assertIsNone(report.exit_ip)
            self.assertIn("недоступен", report.error or "")
            self.assertEqual(
                server.requests,
                0,
                "был сделан прямой запрос в обход Tor — это утечка IP",
            )

    def test_report_is_not_ok_when_exit_is_not_tor(self) -> None:
        with FakeJsonServer({"IsTor": False, "IP": "203.0.113.5"}) as server, \
                FakeSocks5Proxy() as proxy:
            tor = TorManager(socks_port=proxy.port)
            tor.detect()
            report = AnonymityCheck(tor, endpoints=(server.url,)).check()

        self.assertFalse(report.ok)
        self.assertIn("НЕ анонимен", report.summary())

    def test_endpoint_failure_produces_honest_error(self) -> None:
        with FakeSocks5Proxy() as proxy:
            tor = TorManager(socks_port=proxy.port)
            tor.detect()
            report = AnonymityCheck(
                tor, endpoints=("http://127.0.0.1:9/api/ip",), timeout=5
            ).check()

        self.assertFalse(report.ok)
        self.assertIsNotNone(report.error)
        self.assertIn("Ни один эндпоинт", report.error or "")

    def test_session_ignores_environment_proxies(self) -> None:
        """HTTP_PROXY/NO_PROXY из окружения не должны уводить запрос в обход."""
        tor = TorManager(socks_port=free_port())
        with mock.patch.dict(os.environ, {"HTTP_PROXY": "http://127.0.0.1:1234"}):
            session = AnonymityCheck(tor)._session()
        self.assertFalse(session.trust_env)
        self.assertEqual(
            session.proxies["https"], f"socks5h://127.0.0.1:{tor.socks_port}"
        )

    def test_proxy_url_uses_remote_dns(self) -> None:
        """``socks5h`` — чтобы DNS-имена резолвил Tor, а не локальный резолвер."""
        tor = TorManager(socks_port=9050)
        self.assertTrue(tor.status.proxy_url.startswith("socks5h://"))
        self.assertTrue(AnonymityCheck(tor).check_dns_leak()["remote_dns"])

    def test_no_web_direct_call_in_source(self) -> None:
        """В модуле не должно остаться запросов без настроенного прокси."""
        source = strip_docstrings(
            (Path("core") / "anonymity_check.py").read_text(encoding="utf-8")
        )
        self.assertNotIn("api.ipify.org", source)
        self.assertNotIn("check_webrtc", source)


if __name__ == "__main__":
    unittest.main()
