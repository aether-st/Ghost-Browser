"""Управление Tor: Linux-first, честный статус, обход блокировок.

Что было не так в исходной версии
---------------------------------
* Качался и запускался ``tor.exe`` — бинарник для Windows. На Linux он просто
  не запускается, но приложение всё равно писало «Tor запущен на 127.0.0.1:9050».
* Статус-бар был захардкожен: «🧅 Tor включён» независимо от реальности.
* Скачивание архива шло без проверки контрольной суммы.
* Ждали фиксированные ``time.sleep(2)`` вместо реального bootstrap.

Как сделано теперь
------------------
* Бэкенды: уже запущенный Tor (``EXTERNAL``) либо системный бинарник ``tor``
  (``BINARY``). Никаких Windows-бинарников и автоскачивания без проверки.
* ``EXTERNAL`` никогда не останавливается — это чужой процесс, возможно
  Tor Browser пользователя.
* :attr:`TorStatus.verified` становится ``True`` только после того, как запрос
  реально прошёл через SOCKS-прокси и вернул ``IsTor: true``.
* Обход блокировок: если рядом лежит ``tor/snowflake-client``, подключение
  идёт через мост Snowflake. Это нужно там, где Tor блокируют по DPI:
  прямой коннект к реле проходит TCP, но TLS-рукопожатие «повисает».
  Порядок попыток — сначала напрямую, потом через мост.
"""

from __future__ import annotations

import os
import shutil
import signal
import socket
import stat
import subprocess
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from core import paths

#: Эндпоинт, который отдаёт JSON с полем ``IsTor``.
DEFAULT_CHECK_URL = "https://check.torproject.org/api/ip"

#: Сколько ждать, пока SOCKS-порт начнёт отвечать (bootstrap может быть долгим).
DEFAULT_BOOTSTRAP_TIMEOUT = 90.0

#: Прямое подключение проверяем быстрее: если Tor заблокирован DPI, ждать
#: полторы минуты бессмысленно — лучше сразу пробовать мост.
DIRECT_TIMEOUT = 35.0

#: Публичный мост Snowflake (то же значение, что в torrc-defaults Tor Browser).
SNOWFLAKE_BRIDGE = "Bridge snowflake 192.0.2.3:80 2B280B23E1107BB62ABFC40DDCC8824814F80A72"
SNOWFLAKE_BROKER = "https://snowflake-broker.torproject.net/"
SNOWFLAKE_ICE = "stun:stun.l.google.com:19302"

#: Имена исполняемых файлов плагинов транспортов в каталоге ``tor/``.
PT_CLIENTS = {
    "snowflake": ("snowflake-client", "snowflake"),
    "obfs4": ("obfs4proxy", "lyrebird"),
}


class TorBackend(str, Enum):
    """Откуда взялся Tor."""

    NONE = "none"
    EXTERNAL = "external"
    BINARY = "binary"


class TorTransport(str, Enum):
    """Как соединяться с сетью Tor."""

    DIRECT = "direct"
    SNOWFLAKE = "snowflake"
    OBFS4 = "obfs4"


TRANSPORT_LABELS = {
    TorTransport.DIRECT: "напрямую",
    TorTransport.SNOWFLAKE: "через мост Snowflake",
    TorTransport.OBFS4: "через мост obfs4",
}


@dataclass
class TorStatus:
    """Состояние Tor. Единственный источник правды для интерфейса."""

    backend: TorBackend = TorBackend.NONE
    running: bool = False
    verified: bool = False
    socks_host: str = "127.0.0.1"
    socks_port: int = 9050
    exit_ip: str | None = None
    detail: str = ""
    checked_at: float | None = None
    transport: TorTransport = TorTransport.DIRECT

    # ------------------------------------------------------------------
    @property
    def proxy_url(self) -> str:
        """URL прокси. ``socks5h`` — DNS тоже идёт через Tor (нет утечки DNS)."""
        return f"socks5h://{self.socks_host}:{self.socks_port}"

    @property
    def trustworthy(self) -> bool:
        """Можно ли считать соединение анонимным. Только running + verified."""
        return self.running and self.verified

    def label(self) -> str:
        """Честный текст для статус-бара."""
        if not self.running:
            if self.backend is TorBackend.NONE:
                return "🧅 Tor: НЕ НАЙДЕН — трафик заблокирован"
            return "🧅 Tor: остановлен"
        if self.verified:
            ip = self.exit_ip or "?"
            return f"🧅 Tor: работает (выход {ip}, {TRANSPORT_LABELS[self.transport]})"
        return "🧅 Tor: запущен, но НЕ ПОДТВЕРЖДЁН"

    def severity(self) -> str:
        """Цвет для индикатора: ``ok`` / ``warn`` / ``error``."""
        if self.trustworthy:
            return "ok"
        if self.running:
            return "warn"
        return "error"


def tcp_port_open(host: str, port: int, timeout: float = 0.4) -> bool:
    """Слушает ли кто-нибудь порт (быстрая проверка без трафика)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        return sock.connect_ex((host, port)) == 0


def is_executable_file(path: Path) -> bool:
    """Существующий обычный файл с правом на исполнение."""
    try:
        mode = path.stat().st_mode
    except OSError:
        return False
    return stat.S_ISREG(mode) and bool(mode & stat.S_IXUSR)


def find_free_port(host: str = "127.0.0.1") -> int:
    """Свободный локальный порт (ядро выделяет и сразу отпускает)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def default_socks_port() -> int:
    """Порт SOCKS по умолчанию.

    Можно переопределить переменной ``GHOST_SOCKS_PORT`` — это нужно и
    пользователю (занятый порт), и тестам (чтобы не зависеть от чужого Tor,
    уже слушающего 9050).
    """
    raw = os.environ.get("GHOST_SOCKS_PORT")
    if raw:
        try:
            port = int(raw)
            if 0 < port < 65536:
                return port
        except ValueError:
            pass
    return 9050


def tail_file(path: Path | None, lines: int = 3) -> str:
    """Последние строки файла — для объяснения причины сбоя."""
    if path is None:
        return ""
    try:
        content = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    interesting = [line for line in content if "[warn]" in line or "[err]" in line]
    chosen = (interesting or content)[-lines:]
    return " | ".join(line.strip() for line in chosen)


class TorManager:
    """Поднять/остановить Tor и честно ответить, работает ли он."""

    def __init__(
        self,
        socks_host: str = "127.0.0.1",
        socks_port: int | None = None,
        *,
        binary: str | None = None,
        check_url: str = DEFAULT_CHECK_URL,
        bootstrap_timeout: float = DEFAULT_BOOTSTRAP_TIMEOUT,
        include_bundled: bool = True,
        transport: str = "auto",
        bridges: list[str] | None = None,
    ) -> None:
        self.socks_host = socks_host
        #: Порт SOCKS: аргумент → GHOST_SOCKS_PORT → 9050.
        self.socks_port = socks_port if socks_port is not None else default_socks_port()
        self.check_url = check_url
        self.bootstrap_timeout = bootstrap_timeout
        self.binary_override = binary
        #: Искать ли ``tor/tor`` рядом с проектом. Отключается в тестах,
        #: чтобы наличие локального бинарника не влияло на результат.
        self.include_bundled = include_bundled
        #: ``auto`` — сначала напрямую, затем мост (если клиент есть на месте).
        self.transport = transport
        #: Строки мостов obfs4, заданные пользователем.
        self.bridges = bridges or []

        self.process: subprocess.Popen[bytes] | None = None
        self.backend: TorBackend = TorBackend.NONE
        self.status: TorStatus = TorStatus(
            socks_host=socks_host, socks_port=socks_port
        )
        self.log_path: Path | None = None
        self.snowflake_log: Path | None = None
        #: PID процесса Tor, который запустили (или усыновили) мы сами.
        self.owned_pid: int | None = None
        self.owned_torrc: Path | None = None

    # ==================================================================
    # Учёт «своего» процесса Tor
    # ==================================================================
    def _write_pid(self, pid: int, torrc: Path) -> None:
        """Запомнить PID и torrc запущенного Tor."""
        try:
            paths.ensure_private_dir(paths.state_dir())
            paths.tor_pid_file().write_text(f"{pid}\n{torrc}\n", encoding="utf-8")
        except OSError:
            pass

    def _read_pid(self) -> tuple[int, str] | None:
        """Прочитать PID и torrc прошлого запуска."""
        try:
            raw = paths.tor_pid_file().read_text(encoding="utf-8").splitlines()
        except OSError:
            return None
        if not raw:
            return None
        try:
            pid = int(raw[0].strip())
        except ValueError:
            return None
        torrc = raw[1].strip() if len(raw) > 1 else ""
        return pid, torrc

    def _clear_pid(self) -> None:
        try:
            paths.tor_pid_file().unlink()
        except OSError:
            pass

    def _is_our_tor(self, pid: int, torrc: str) -> bool:
        """Точно ли этот процесс — наш Tor.

        Проверяем командную строку через ``/proc``: она должна содержать наш
        бинарник и наш torrc. Это защита от того, чтобы по устаревшему PID
        не убить чужой процесс.
        """
        try:
            raw = Path(f"/proc/{pid}/cmdline").read_bytes()
        except OSError:
            return False
        cmdline = raw.replace(b"\x00", b" ").decode("utf-8", "replace")
        binary = self.find_binary()
        if binary is None:
            return False
        if str(binary) not in cmdline:
            return False
        if torrc and torrc not in cmdline:
            return False
        return True

    def _adopt_previous(self) -> bool:
        """Подхватить свой Tor, оставшийся от прошлого запуска приложения."""
        stored = self._read_pid()
        if stored is None:
            return False
        pid, torrc = stored
        if not self._is_our_tor(pid, torrc):
            self._clear_pid()
            return False
        self.owned_pid = pid
        self.owned_torrc = Path(torrc) if torrc else None
        return True

    # ==================================================================
    # Поиск того, чем запускать
    # ==================================================================
    def project_tor_dir(self) -> Path:
        return paths.project_root() / "tor"

    def find_binary(self) -> Path | None:
        """Найти исполняемый файл ``tor``.

        Порядок: явный аргумент → ``GHOST_TOR_BINARY`` → ``PATH`` →
        ``./tor/tor`` рядом с проектом. Файлы ``*.exe`` игнорируются всегда.
        """
        candidates: list[Path] = []
        if self.binary_override:
            candidates.append(Path(self.binary_override))
        env_binary = os.environ.get("GHOST_TOR_BINARY")
        if env_binary:
            candidates.append(Path(env_binary).expanduser())

        in_path = shutil.which("tor")
        if in_path:
            candidates.append(Path(in_path))

        if self.include_bundled:
            candidates.append(self.project_tor_dir() / "tor")

        for candidate in candidates:
            if candidate.suffix.lower() == ".exe":
                # Windows-бинарник на Linux бесполезен — раньше именно это
                # и запускалось, из-за чего Tor «работал» только на бумаге.
                continue
            if is_executable_file(candidate):
                return candidate
        return None

    def find_pt_client(self, transport: TorTransport | str) -> Path | None:
        """Найти клиент pluggable transport (snowflake/obfs4) в ``tor/``."""
        key = transport.value if isinstance(transport, TorTransport) else str(transport)
        for name in PT_CLIENTS.get(key, ()):
            for candidate in (
                self.project_tor_dir() / name,
                Path(shutil.which(name) or ""),
            ):
                if candidate and is_executable_file(candidate):
                    return candidate
        return None

    def available_transports(self) -> list[TorTransport]:
        """Какие транспорты реально можно использовать."""
        available = [TorTransport.DIRECT]
        if self.find_pt_client(TorTransport.SNOWFLAKE):
            available.append(TorTransport.SNOWFLAKE)
        if self.find_pt_client(TorTransport.OBFS4) and self.bridges:
            # obfs4 требует строки мостов: их выдают на bridges.torproject.org.
            available.append(TorTransport.OBFS4)
        return available

    def transport_order(self) -> list[TorTransport]:
        """Порядок попыток подключения с учётом настройки ``transport``."""
        available = self.available_transports()
        if self.transport in ("direct", TorTransport.DIRECT.value):
            return [TorTransport.DIRECT]
        if self.transport in ("snowflake", TorTransport.SNOWFLAKE.value):
            return [TorTransport.SNOWFLAKE] if TorTransport.SNOWFLAKE in available else [
                TorTransport.DIRECT
            ]
        if self.transport in ("obfs4", TorTransport.OBFS4.value):
            return [TorTransport.OBFS4] if TorTransport.OBFS4 in available else [
                TorTransport.DIRECT
            ]
        # auto: напрямую, затем обход блокировки.
        ordered = [TorTransport.DIRECT]
        ordered += [t for t in available if t is not TorTransport.DIRECT]
        return ordered

    def describe_environment(self) -> str:
        """Что мы видим в системе — для диагностики и справки."""
        binary = self.find_binary()
        lines = [
            f"ОС-платформа: {os.uname().sysname if hasattr(os, 'uname') else os.name}",
            f"Запущенный Tor на {self.socks_host}:{self.socks_port}: "
            f"{'да' if tcp_port_open(self.socks_host, self.socks_port) else 'нет'}",
            f"Бинарник tor: {binary if binary else 'не найден'}",
        ]
        for transport in (TorTransport.SNOWFLAKE, TorTransport.OBFS4):
            client = self.find_pt_client(transport)
            lines.append(
                f"Клиент {transport.value}: {client if client else 'не найден'}"
            )
        lines.append(f"Настройка транспорта: {self.transport}")
        lines.append(f"Порядок попыток: {', '.join(t.value for t in self.transport_order())}")
        return "\n".join(lines)

    def install_hint(self) -> str:
        """Инструкция, если Tor не найден. Без автоскачивания бинарников."""
        return (
            "Tor не найден. Ghost Browser не скачивает Tor-бинарники из интернета:\n"
            "клиент, загруженный без проверки подписи, — готовый канал для подмены\n"
            "трафика.\n\n"
            "Вариант 1 (рекомендуется) — системный пакет:\n"
            "    Debian/Ubuntu:  sudo apt install tor\n"
            "    Fedora:         sudo dnf install tor\n"
            "    Arch:           sudo pacman -S tor\n"
            "  Затем:  sudo systemctl enable --now tor\n\n"
            "Вариант 2 — без прав root, из подписанного репозитория дистрибутива:\n"
            "    ./scripts/fetch_tor.sh\n"
            "  Скрипт скачает пакеты tor и snowflake-client и положит их в tor/.\n\n"
            "Вариант 3 — Tor Browser: запустите его, и Ghost Browser\n"
            "  подключится к уже работающему SOCKS-прокси на порту 9050.\n\n"
            "Вариант 4 — указать путь вручную:\n"
            "    GHOST_TOR_BINARY=/путь/к/tor python main.py\n"
        )

    # ==================================================================
    # Жизненный цикл
    # ==================================================================
    def detect(self) -> TorStatus:
        """Определить состояние, ничего не запуская."""
        if tcp_port_open(self.socks_host, self.socks_port):
            # Порт занят. Это может быть чужой Tor (Tor Browser, systemd)
            # или наш собственный, оставшийся от прошлого запуска.
            if self._adopt_previous():
                self.backend = TorBackend.BINARY
                self.status = TorStatus(
                    backend=TorBackend.BINARY,
                    running=True,
                    verified=False,
                    socks_host=self.socks_host,
                    socks_port=self.socks_port,
                    detail=(
                        "Подхвачен Tor, запущенный прошлым сеансом Ghost Browser "
                        f"(PID {self.owned_pid}). Будет остановлен при выходе."
                    ),
                )
                return self.status

            self.backend = TorBackend.EXTERNAL
            self.status = TorStatus(
                backend=TorBackend.EXTERNAL,
                running=True,
                verified=False,
                socks_host=self.socks_host,
                socks_port=self.socks_port,
                detail=(
                    "Найден уже запущенный Tor (системная служба или Tor Browser). "
                    "Проверка выхода ещё не выполнялась."
                ),
            )
            return self.status

        binary = self.find_binary()
        if binary:
            self.backend = TorBackend.BINARY
            detail = f"Найден {binary}, но он не запущен."
            extra = [
                t.value for t in self.transport_order() if t is not TorTransport.DIRECT
            ]
            if extra:
                detail += f" Доступен обход блокировки: {', '.join(extra)}."
            self.status = TorStatus(
                backend=TorBackend.BINARY,
                running=False,
                verified=False,
                socks_host=self.socks_host,
                socks_port=self.socks_port,
                detail=detail,
            )
            return self.status

        self.backend = TorBackend.NONE
        self.status = TorStatus(
            backend=TorBackend.NONE,
            running=False,
            verified=False,
            socks_host=self.socks_host,
            socks_port=self.socks_port,
            detail=self.install_hint(),
        )
        return self.status

    # ------------------------------------------------------------------
    def _torrc_lines(self, transport: TorTransport) -> list[str]:
        """Содержимое torrc для выбранного транспорта."""
        lines = [
            "# Сгенерировано Ghost Browser",
            f"SocksPort {self.socks_host}:{self.socks_port}",
            f"DataDirectory {paths.ensure_private_dir(paths.tor_state_dir() / 'data')}",
            f"Log notice file {paths.tor_log_file()}",
            "AvoidDiskWrites 1",
        ]
        if transport is TorTransport.DIRECT:
            return lines

        client = self.find_pt_client(transport)
        if client is None:
            return lines  # клиента нет — остаёмся на прямом подключении

        lines.append("UseBridges 1")
        if transport is TorTransport.SNOWFLAKE:
            self.snowflake_log = paths.state_dir() / "snowflake.log"
            lines.append(
                "ClientTransportPlugin snowflake exec "
                f"{client} -url {SNOWFLAKE_BROKER} -ice {SNOWFLAKE_ICE} "
                f"-log {self.snowflake_log}"
            )
            lines.append(SNOWFLAKE_BRIDGE)
        else:  # obfs4
            lines.append(f"ClientTransportPlugin obfs4 exec {client}")
            lines.extend(self.bridges)
        return lines

    def _write_torrc(self, transport: TorTransport) -> Path:
        """Сгенерировать torrc для запускаемого нами Tor."""
        tor_state = paths.ensure_private_dir(paths.tor_state_dir())
        self.log_path = paths.tor_log_file()
        torrc = tor_state / "torrc"
        torrc.write_text(
            "\n".join([*self._torrc_lines(transport), ""]), encoding="utf-8"
        )
        try:
            os.chmod(torrc, 0o600)
        except OSError:
            pass
        return torrc

    def wait_for_port(self, timeout: float | None = None) -> bool:
        """Ждать, пока SOCKS-порт начнёт отвечать (реальный bootstrap)."""
        deadline = time.monotonic() + (timeout or self.bootstrap_timeout)
        while time.monotonic() < deadline:
            if self.process is not None and self.process.poll() is not None:
                # Tor упал — ждать бессмысленно.
                return False
            if tcp_port_open(self.socks_host, self.socks_port, timeout=0.5):
                return True
            time.sleep(0.5)
        return False

    def _timeout_for(self, transport: TorTransport) -> float:
        """Прямое подключение проверяем быстрее, мост — терпеливее."""
        if transport is TorTransport.DIRECT:
            return min(self.bootstrap_timeout, DIRECT_TIMEOUT)
        return self.bootstrap_timeout

    def start_with(self, transport: TorTransport) -> TorStatus:
        """Запустить Tor с конкретным транспортом."""
        binary = self.find_binary()
        if binary is None:
            return self.status

        torrc = self._write_torrc(transport)
        try:
            self.process = subprocess.Popen(
                [str(binary), "-f", str(torrc)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                cwd=str(torrc.parent),
                start_new_session=True,
            )
        except OSError as exc:
            return TorStatus(
                backend=TorBackend.NONE,
                running=False,
                detail=f"Не удалось запустить {binary}: {exc}",
                socks_host=self.socks_host,
                socks_port=self.socks_port,
                transport=transport,
            )

        self.backend = TorBackend.BINARY
        self.owned_pid = self.process.pid
        self.owned_torrc = torrc
        self._write_pid(self.process.pid, torrc)
        if not self.wait_for_port(self._timeout_for(transport)):
            code = self.process.poll() if self.process else None
            reason = tail_file(self.log_path)
            self._terminate_process()
            return TorStatus(
                backend=TorBackend.BINARY,
                running=False,
                socks_host=self.socks_host,
                socks_port=self.socks_port,
                transport=transport,
                detail=(
                    f"Tor не открыл SOCKS-порт {self.socks_host}:{self.socks_port} "
                    f"за {self._timeout_for(transport):.0f} с "
                    f"({TRANSPORT_LABELS[transport]}, код выхода: {code})."
                    + (f" Лог: {reason}" if reason else f" Лог: {self.log_path}")
                ),
            )

        return TorStatus(
            backend=TorBackend.BINARY,
            running=True,
            verified=False,
            socks_host=self.socks_host,
            socks_port=self.socks_port,
            transport=transport,
            detail=f"Tor запущен {TRANSPORT_LABELS[transport]}, проверяем выход.",
        )

    def _terminate_process(self) -> None:
        """Остановить запущенный (или усыновлённый) нами процесс Tor."""
        if self.process is not None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
            self.process = None
        elif self.owned_pid is not None:
            # Процесс остался от прошлого сеанса: объекта Popen у нас нет.
            try:
                os.kill(self.owned_pid, signal.SIGTERM)
                for _ in range(20):  # до 5 секунд на корректное завершение
                    time.sleep(0.25)
                    try:
                        os.kill(self.owned_pid, 0)
                    except ProcessLookupError:
                        break  # завершился сам
                else:
                    os.kill(self.owned_pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError, OSError):
                pass
        self.owned_pid = None
        self.owned_torrc = None
        self._clear_pid()

    def start(self) -> TorStatus:
        """Поднять Tor, перебирая транспорты по порядку.

        В заблокированной сети прямой коннект «повисает» на TLS-рукопожатии,
        поэтому после него автоматически пробуется мост Snowflake.
        """
        current = self.detect()
        if current.running:
            return current

        if self.find_binary() is None:
            return self.status

        last = self.status
        for transport in self.transport_order():
            status = self.start_with(transport)
            if status.running:
                self.status = status
                return status
            last = status
        self.status = last
        return last

    def stop(self) -> None:
        """Остановить Tor, но только если запустили его мы сами."""
        if self.backend is TorBackend.EXTERNAL:
            # Это чужой процесс (Tor Browser или systemd). Не трогаем.
            self.status = TorStatus(
                backend=TorBackend.EXTERNAL,
                running=tcp_port_open(self.socks_host, self.socks_port),
                verified=False,
                detail="Внешний Tor не останавливается приложением.",
                socks_host=self.socks_host,
                socks_port=self.socks_port,
            )
            return

        self._terminate_process()
        self.backend = TorBackend.NONE
        self.status = TorStatus(
            backend=TorBackend.NONE,
            running=False,
            verified=False,
            detail="Tor остановлен.",
            socks_host=self.socks_host,
            socks_port=self.socks_port,
        )

    # ==================================================================
    # Проверка: реально ли трафик идёт через Tor
    # ==================================================================
    def verify(self, timeout: float = 20.0) -> TorStatus:
        """Проверить выход через SOCKS-прокси.

        ``verified`` станет ``True`` только если запрос действительно прошёл
        через прокси и эндпоинт подтвердил ``IsTor: true``. При любой
        неопределённости остаётся ``False`` — лучше «не подтверждено»,
        чем ложное «анонимен».
        """
        self.status.checked_at = time.time()

        if not tcp_port_open(self.socks_host, self.socks_port, timeout=1.0):
            self.status.running = False
            self.status.verified = False
            self.status.detail = (
                f"SOCKS-прокси {self.socks_host}:{self.socks_port} не отвечает."
            )
            return self.status

        self.status.running = True
        try:
            import requests
        except ImportError:
            self.status.verified = False
            self.status.detail = "Модуль requests не установлен — проверка невозможна."
            return self.status

        try:
            import socks  # noqa: F401  (PySocks: нужен requests для socks5h)
        except ImportError:
            self.status.verified = False
            self.status.detail = (
                "Не установлен PySocks — requests не умеет SOCKS. "
                "Установите: pip install PySocks"
            )
            return self.status

        session = requests.Session()
        # trust_env=False — чтобы переменные окружения HTTP_PROXY/NO_PROXY
        # не увели запрос в обход Tor.
        session.trust_env = False
        session.proxies = {"http": self.status.proxy_url, "https": self.status.proxy_url}
        session.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64)"

        try:
            response = session.get(self.check_url, timeout=timeout)
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:  # noqa: BLE001 - сеть бывает любой
            self.status.verified = False
            self.status.exit_ip = None
            self.status.detail = (
                f"Tor слушает порт, но подтвердить выход не удалось: "
                f"{type(exc).__name__}: {exc}. "
                "Это может быть блокировка check.torproject.org в вашей сети."
            )
            return self.status

        is_tor = bool(payload.get("IsTor"))
        exit_ip = payload.get("IP")
        self.status.exit_ip = exit_ip if isinstance(exit_ip, str) else None
        self.status.verified = is_tor
        if is_tor:
            self.status.detail = (
                f"Выход через Tor подтверждён: {self.status.exit_ip} "
                f"({TRANSPORT_LABELS[self.status.transport]})"
            )
        else:
            self.status.detail = (
                "Прокси ответил, но это НЕ выходной узел Tor "
                f"(IP {self.status.exit_ip}). Трафик не анонимен."
            )
        return self.status

    def ensure(self, *, verify: bool = True) -> TorStatus:
        """Полный цикл: найти/запустить и (опционально) проверить."""
        status = self.start()
        if verify and status.running:
            status = self.verify()
        return status
