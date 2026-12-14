"""Протокол «защита от компромата»: автосмёртка следов при простое.

Идея: если браузер не запускали N настраиваемых дней, все сохраняемые
следы (пароли, история, ключ шифрования, кэш профилей) затираются ещё до
того, как окно успеет открыться. Плюс отдельный триггер — некорректное
завершение работы (выключение/крах ПК): сессия помечается «грязной» при
старте и снимается только при штатном закрытии окна.

Модуль не зависит от Qt — его можно вызывать из тестов и из ``main.py``
до создания QApplication.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

from core import paths


def last_launch_ts() -> float | None:
    """Когда приложение последний раз запускалось (по метке состояния)."""
    try:
        return time.time() - (paths.state_dir() / "heartbeat").stat().st_mtime
    except (FileNotFoundError, OSError):
        return None


def heartbeat() -> None:
    """Обновить метку запуска/активности."""
    paths.ensure_private_dir(paths.state_dir())
    fd = os.open(paths.state_dir() / "heartbeat", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.close(fd)


def scrub_everything(encryption=None) -> list[str]:
    """Затереть ВСЕ следы приложения: пароли, историю, ключ, кэш, профили.

    Возвращает список удалённых путей. Ключ ротируется в последнюю очередь,
    чтобы зашифрованные файлы остались нечитаемыми, даже если их восстановят
    из корзины/бэкапа.
    """
    from core.passwords import _wipe_file  # внутренний хелпер — тот же протокол

    removed: list[str] = []
    for target in (paths.passwords_file(), paths.history_file()):
        if _wipe_file(Path(target)):
            removed.append(str(target))

    # Кэш и профили WebEngine — целиком, но только «наши» каталоги
    # (remove_tree сам откажется трогать что-либо вне них).
    from core.privacy import UnsafeDeleteError, is_safe_to_delete, remove_tree
    from core.paths import profiles_dir  # noqa: F401 - документация намерения

    candidates = [
        paths.cache_dir(),
        paths.profiles_dir(),
        paths.state_dir() / "QtWebEngine",
    ]
    for target in candidates:
        try:
            if target.exists() and is_safe_to_delete(target) and remove_tree(target):
                removed.append(str(target))
        except UnsafeDeleteError:
            continue

    # Ротация ключа: старые токены истории/паролей становятся мусором.
    if encryption is not None:
        try:
            encryption.rotate_key()
            removed.append("key(rotated)")
        except OSError:
            pass
    heartbeat()
    return removed


def enforce_idle_scrub(days: int, *, wipe_on_unclean: bool = True, encryption=None) -> str:
    """Вызывать ДО открытия окна. Возвращает причину стирки или "".

    * ``days <= 0`` — дневной триггер выключен;
    * «грязная» прошлая сессия (выключение ПК) → полная стирка;
    * не запускался больше ``days`` дней → полная стирка.
    """
    unclean = wipe_on_unclean and _unclean_flag().exists()
    gap = last_launch_ts()
    stale = days > 0 and gap is not None and gap > days * 86400
    if not (unclean or stale):
        return ""
    reason = "некорректное завершение работы" if unclean else f"нет запусков более {days} дн."
    scrub_everything(encryption=encryption)
    return reason


def _unclean_flag() -> Path:
    return paths.state_dir() / "session.unclean"


def mark_session_open() -> None:
    """При старте окна: сессия «открыта». Если процесс умрёт — флаг останется."""
    paths.ensure_private_dir(_unclean_flag().parent)
    fd = os.open(_unclean_flag(), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.close(fd)


def mark_session_closed() -> None:
    """При штатном закрытии окна: следов нет, флаг снимаем."""
    try:
        _unclean_flag().unlink()
    except FileNotFoundError:
        pass
