"""Песочница Chromium: можно ли её построить на этой системе.

Chromium изолирует вкладки через **непривилегированные user-неймспейсы**.
Начиная с Ubuntu 23.10 AppArmor может запрещать их создание произвольным
программам (``kernel.apparmor_restrict_unprivileged_userns=1``). Тогда
Qt WebEngine печатает «No usable sandbox!» и в зависимости от системы либо
работает без песочницы, либо падает с SIGTRAP — для пользователя это выглядит
так:

    Ловушка трассировки/останова (образ памяти сброшен на диск) python3 main.py

Модуль **только диагностирует**. Он не выключает песочницу сам: решение
«запускать без неё» принимает человек, и это должно быть осознанным — без
песочницы вредоносная страница получает больше прав.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

#: Флаги unshare() из <sched.h>.
CLONE_NEWUSER = 0x10000000
CLONE_NEWNS = 0x00020000

#: Проверка идёт в дочернем процессе: unshare() в своём процессе переместил бы
#: нас в новый неймспейс, а нам нужно только узнать, разрешено ли это.
#:
#: Одного CLONE_NEWUSER недостаточно: AppArmor на Ubuntu разрешает создать
#: user-неймспейс, но запрещает CAP_SYS_ADMIN внутри него. Chromium же без
#: этой возможности песочницу построить не может. Поэтому вторым шагом
#: пробуем создать mount-неймспейс — он требует CAP_SYS_ADMIN в новом
#: user-неймспейсе, то есть проверяет ровно то, что нужно Chromium.
_PROBE = (
    "import ctypes, sys;"
    "libc = ctypes.CDLL('libc.so.6', use_errno=True);"
    f"user_ok = libc.unshare({CLONE_NEWUSER}) == 0;"
    f"mount_ok = user_ok and libc.unshare({CLONE_NEWNS}) == 0;"
    "sys.exit(0 if mount_ok else 1)"
)

#: Файл sysctl, по которому Ubuntu ограничивает user-неймспейсы.
RESTRICTION_FILE = Path("/proc/sys/kernel/apparmor_restrict_unprivileged_userns")


def _read_sysctl(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def restriction_enabled() -> bool:
    """Включено ли ограничение AppArmor на непривилегированные userns."""
    return _read_sysctl(RESTRICTION_FILE) == "1"


def userns_available(timeout: float = 10.0) -> bool | None:
    """Можно ли построить песочницу Chromium. ``None`` — проверить не удалось.

    Проверяем два шага: создание user-неймспейса и возможность использовать
    CAP_SYS_ADMIN внутри него (создание mount-неймспейса). Второй шаг важен:
    AppArmor на Ubuntu пропускает первый и запрещает второй.
    """
    if sys.platform != "linux":
        return True
    try:
        result = subprocess.run(  # noqa: S603 - запускаем свой же интерпретатор
            [sys.executable, "-c", _PROBE],
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.returncode == 0


def apparmor_profile(interpreter: str | None = None) -> str:
    """Готовый AppArmor-профиль, разрешающий песочницу для этого запуска.

    Профиль разрешает только создание user-неймспейса и оставляет процесс
    неограниченным в остальном — так рекомендует Ubuntu для приложений на
    Chromium, которые запускаются не из системного каталога.

    Путь берётся **разрешённым по симлинкам**: AppArmor сопоставляет профиль
    с реально запущенным файлом. Pyenv подставляет ``bin/python3``, а ядро
    видит ``bin/python3.12`` — с неразрешённым путём профиль не сработает.
    """
    target = os.path.realpath(interpreter or sys.executable)
    return (
        "# Разрешить Chromium-песочнице Ghost Browser создавать user-неймспейсы.\n"
        "# Установка (нужен root):\n"
        "#   sudo cp ghost-browser.apparmor /etc/apparmor.d/ghost-browser\n"
        "#   sudo apparmor_parser -r /etc/apparmor.d/ghost-browser\n"
        "\n"
        "abi <abi/4.0>,\n"
        "include <tunables/global>\n"
        "\n"
        f"profile ghost-browser {target} flags=(unconfined) {{\n"
        "  userns,\n"
        "  include if exists <local/ghost-browser>\n"
        "}\n"
    )


def describe() -> str:
    """Короткое описание состояния песочницы для диагностики."""
    if sys.platform != "linux":
        return "не Linux — песочница Chromium строится иначе, проверка не нужна"
    available = userns_available()
    if available is True:
        return "user-неймспейсы доступны — песочница Chromium поднимется"
    reason = (
        "AppArmor ограничивает непривилегированные user-неймспейсы"
        if restriction_enabled()
        else "создать user-неймспейс не удалось"
    )
    if available is None:
        return f"проверка не удалась, но известно, что {reason}"
    return f"НЕДОСТУПНА: {reason}"


def advice() -> str:
    """Что делать, если песочница недоступна. Печатается в диагностике."""
    return (
        "Без песочницы Qt WebEngine может упасть с SIGTRAP\n"
        "  («Ловушка трассировки/останова, образ памяти сброшен на диск»).\n"
        "\n"
        "Вариант 1 — сохранить песочницу (рекомендуется). Добавить AppArmor-профиль:\n"
        "\n"
        + "\n".join("    " + line for line in apparmor_profile().splitlines() if line.strip())
        + "\n"
        "\n"
        "Вариант 2 — запустить без песочницы (быстро, но защита вкладок слабее):\n"
        f"    QTWEBENGINE_CHROMIUM_FLAGS=--no-sandbox {Path(sys.executable).name} main.py\n"
    )
