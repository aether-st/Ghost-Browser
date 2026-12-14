"""Проверка анонимности — только через SOCKS-прокси Tor.

Что было не так
---------------
Прежний код делал ``requests.get("https://api.ipify.org")`` **без прокси** —
то есть показывал пользователю его настоящий IP и подписывал это как
«проверку анонимности». А ``check_webrtc()`` вообще не проверял WebRTC:
он всегда возвращал ``{"leak": False}``.

Как сделано теперь
------------------
* Прямых запросов нет вообще: сессия всегда ходит через
  ``socks5h://127.0.0.1:9050`` (``h`` = DNS тоже через Tor).
* ``trust_env = False`` — переменные ``HTTP_PROXY`` / ``NO_PROXY`` из
  окружения не могут увести запрос в обход Tor.
* Если прокси недоступен, возвращается честная ошибка, а не «ваш IP».
* ``IsTor`` берётся из ответа эндпоинта, а не угадывается по строке
  «Congratulations» в HTML.

Проверка WebRTC удалена как фиктивная. Вместо неё WebRTC принудительно
отключается в браузере — см. :func:`core.fingerprint.webrtc_hardening_script`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from core.tor_manager import TorManager

#: Эндпоинты, отдающие JSON. Первый умеет сообщать ``IsTor``.
DEFAULT_ENDPOINTS: tuple[str, ...] = (
    "https://check.torproject.org/api/ip",
)


@dataclass
class AnonymityReport:
    """Результат проверки. ``ok`` — значит выход через Tor подтверждён."""

    ok: bool = False
    exit_ip: str | None = None
    is_tor: bool = False
    proxy: str = ""
    endpoint: str | None = None
    error: str | None = None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "exit_ip": self.exit_ip,
            "is_tor": self.is_tor,
            "proxy": self.proxy,
            "endpoint": self.endpoint,
            "error": self.error,
            "notes": list(self.notes),
        }

    def summary(self) -> str:
        if self.error:
            return f"❌ Проверка не выполнена: {self.error}"
        if self.ok:
            return f"✅ Выход через Tor подтверждён, IP: {self.exit_ip}"
        return (
            "⚠️ Прокси ответил, но это не выходной узел Tor "
            f"(IP {self.exit_ip}) — трафик НЕ анонимен"
        )


class AnonymityCheck:
    """Проверки, которые не могут утечь напрямую."""

    def __init__(
        self,
        tor: TorManager | None = None,
        *,
        endpoints: tuple[str, ...] = DEFAULT_ENDPOINTS,
        timeout: float = 15.0,
    ) -> None:
        self.tor = tor or TorManager()
        self.endpoints = endpoints
        self.timeout = timeout

    # ------------------------------------------------------------------
    @property
    def proxy_url(self) -> str:
        return self.tor.status.proxy_url

    def _session(self):
        """Сессия requests, жёстко привязанная к SOCKS-прокси Tor."""
        import requests
        import socks  # noqa: F401  PySocks

        session = requests.Session()
        session.trust_env = False  # игнорируем HTTP_PROXY/NO_PROXY из окружения
        proxy = self.proxy_url
        session.proxies = {"http": proxy, "https": proxy}
        session.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64)"
        return session

    # ------------------------------------------------------------------
    def check(self) -> AnonymityReport:
        """Проверить выход через Tor. Прямых запросов не делает никогда."""
        report = AnonymityReport(proxy=self.proxy_url)

        from core.tor_manager import tcp_port_open

        status = self.tor.status
        if not tcp_port_open(status.socks_host, status.socks_port, timeout=1.0):
            report.error = (
                f"SOCKS-прокси {status.socks_host}:{status.socks_port} недоступен. "
                "Проверка отменена: без Tor измерять нечего."
            )
            return report

        try:
            session = self._session()
        except ImportError as exc:
            report.error = (
                f"Нет зависимости для SOCKS-прокси ({exc}). "
                "Установите: pip install PySocks requests"
            )
            return report

        last_error: str | None = None
        for endpoint in self.endpoints:
            try:
                response = session.get(endpoint, timeout=self.timeout)
                response.raise_for_status()
                payload = response.json()
            except Exception as exc:  # noqa: BLE001
                last_error = f"{endpoint}: {type(exc).__name__}: {exc}"
                continue

            report.endpoint = endpoint
            exit_ip = payload.get("IP")
            report.exit_ip = exit_ip if isinstance(exit_ip, str) else None
            report.is_tor = bool(payload.get("IsTor"))
            report.ok = report.is_tor
            if not report.is_tor:
                report.notes.append(
                    "Эндпоинт вернул IsTor=false: соединение идёт не через Tor."
                )
            return report

        report.error = (
            f"Ни один эндпоинт проверки не ответил через Tor. Последняя ошибка: "
            f"{last_error}. Частая причина — check.torproject.org недоступен "
            "в вашей сети; это НЕ значит, что Tor не работает, но подтвердить "
            "анонимность в таком случае нельзя."
        )
        return report

    # ------------------------------------------------------------------
    def check_dns_leak(self) -> dict[str, Any]:
        """Проверить, что DNS-имена резолвит Tor, а не локальный резолвер.

        Метод ничего не запрашивает напрямую: имя передаётся прокси
        целиком (схема ``socks5h``), поэтому локальный DNS не участвует.
        Это утверждение о конфигурации, а не сетевой тест.
        """
        proxy_scheme = self.proxy_url.split("://", 1)[0]
        remote_dns = proxy_scheme == "socks5h"
        return {
            "remote_dns": remote_dns,
            "proxy": self.proxy_url,
            "note": (
                "DNS резолвится на стороне Tor (socks5h)"
                if remote_dns
                else "DNS может резолвиться локально — возможна утечка"
            ),
        }
