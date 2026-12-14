#!/usr/bin/env python3
"""Дымовой тест интерфейса.

Проверяет, что окно действительно собирается и что логика fail-closed
работает: без Tor браузер не выпускает трафик и показывает заглушку.

Про платформу: Qt WebEngine не работает в режиме ``offscreen`` — процесс
падает с SIGILL на этапе отрисовки (проверено). Поэтому тест использует
реальный дисплей (X11/Wayland), а при его отсутствии честно сообщает
«пропущено» и возвращает код 3, а не делает вид, что всё хорошо.

Запуск:
    python scripts/smoke_gui.py            # с реальным дисплеем
    GHOST_SMOKE_PLATFORM=xcb python ...    # принудительно указать платформу

Код возврата: 0 — проверки пройдены, 1 — провал, 3 — нет дисплея (пропуск).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

SKIPPED = 3

#: Принудительная платформа — только если попросили явно.
if os.environ.get("GHOST_SMOKE_PLATFORM"):
    os.environ["QT_QPA_PLATFORM"] = os.environ["GHOST_SMOKE_PLATFORM"]

FAILURES: list[str] = []


def has_display() -> bool:
    """Есть ли дисплей, на котором Qt WebEngine способен отрисоваться."""
    if os.environ.get("QT_QPA_PLATFORM"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def check(condition: bool, message: str) -> None:
    """Зафиксировать результат проверки."""
    status = "OK  " if condition else "FAIL"
    print(f"[{status}] {message}")
    if not condition:
        FAILURES.append(message)


def main() -> int:
    if not has_display():
        print(
            "ПРОПУЩЕНО: нет дисплея (DISPLAY/WAYLAND_DISPLAY не заданы).\n"
            "Qt WebEngine не работает в offscreen-режиме, поэтому проверка\n"
            "интерфейса возможна только на машине с графической сессией."
        )
        return SKIPPED

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    app.setApplicationName("Ghost Browser smoke")

    from core import paths
    from core.browser import GhostBrowserWindow

    window = GhostBrowserWindow()
    window.show()

    # Проверки, доступные сразу после создания окна.
    check(window.traffic_blocked, "без Tor трафик заблокирован (fail-closed)")
    check(
        "НЕ НАЙДЕН" in window.tor_status.label(),
        f"статус честно сообщает об отсутствии Tor: {window.tor_status.label()!r}",
    )
    check(window.profile.isOffTheRecord(), "профиль off-the-record (без диска)")
    check(
        not window.windowIcon().isNull(),
        "иконка окна подхвачена из assets/",
    )
    check(
        isinstance(window.user_agent, str) and "Mozilla" in window.user_agent,
        f"User-Agent выставлен: {getattr(window, 'user_agent', None)!r}",
    )
    script_count = window.profile.scripts().count()
    check(script_count == 2, f"внедрено JS-скриптов защиты: {script_count} (ожидалось 2)")
    check(
        window.top_panel.logo is not None and not window.top_panel.logo.pixmap().isNull(),
        "логотип показан в верхней панели",
    )
    check(
        window.update_status() is None,
        "строка состояния собирается без ошибок",
    )

    # Даём странице-заглушке загрузиться и проверяем адрес.
    def finish() -> None:
        view = window.tabs.currentWidget()
        url = view.url().toString() if view is not None else ""
        check(
            "about:blocked" in url,
            f"открыта заглушка вместо сайта (url={url!r})",
        )
        check("вкладок: 1" in window.status_panel.label.text(), "вкладка учтена в статусе")
        app.quit()

    QTimer.singleShot(2500, finish)
    app.exec()

    print()
    if FAILURES:
        print(f"Провалено проверок: {len(FAILURES)}")
        for item in FAILURES:
            print(f"  - {item}")
        return 1
    print("Все проверки интерфейса пройдены.")
    print(f"Каталоги теста: {paths.data_dir()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
