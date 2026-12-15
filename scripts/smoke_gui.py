#!/usr/bin/env python3
"""Дымовой тест интерфейса.

Проверяет, что окно собирается, что логика fail-closed работает и что
визуальные элементы (логотип, чипы состояния, арт) на месте.

Особенности:

* настоящий Tor **не запускается** (``tor_enabled=False``) — тест не должен
  лезть в сеть и не должен оставлять после себя процессы;
* каждая проверка обёрнута в try/except, а в конце стоит страховочный таймер:
  исключение в колбэке не должно превращаться в вечно висящий процесс;
* Qt WebEngine не работает в режиме ``offscreen`` (падает с SIGILL), поэтому
  нужен реальный дисплей; иначе тест честно вернёт код 3 («пропущено»).

Запуск:
    python scripts/smoke_gui.py
    GHOST_SMOKE_PLATFORM=offscreen python scripts/smoke_gui.py   # принудительно

Код возврата: 0 — проверки пройдены, 1 — провал, 3 — нет дисплея (пропуск).
"""

from __future__ import annotations

import os
import sys
import traceback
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
    print(f"[{'OK  ' if condition else 'FAIL'}] {message}", flush=True)
    if not condition:
        FAILURES.append(message)


def guarded(label: str, func) -> None:
    """Выполнить проверку, не давая исключению уронить тест."""
    try:
        func()
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] {label}: исключение {type(exc).__name__}: {exc}", flush=True)
        traceback.print_exc()
        FAILURES.append(label)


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
    from core.settings import SettingsManager

    # Тест не поднимает Tor и не зависит от чужого Tor на 9050 (например, от
    # уже запущенного экземпляра браузера): берём заведомо свободный порт.
    import socket

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        free_port = probe.getsockname()[1]
    os.environ["GHOST_SOCKS_PORT"] = str(free_port)

    SettingsManager().update(
        {
            "tor_enabled": False,
            "verify_tor_on_start": False,
            "transport": "direct",
            "ghost_mode": True,
        }
    )

    from core.browser import GhostBrowserWindow

    window = GhostBrowserWindow()
    window.show()

    # ---- проверки, доступные сразу ------------------------------------
    check(window.traffic_blocked, "без Tor трафик заблокирован (fail-closed)")
    check(
        not window.tor_status.trustworthy,
        f"Tor не считается подтверждённым: {window.tor_status.label()!r}",
    )
    check(
        window.traffic_blocked == (not window.tor_status.trustworthy),
        "трафик блокируется ровно тогда, когда Tor не подтверждён",
    )
    check(window.tor_status.severity() == "error", "индикатор Tor красный (не работает)")
    check(
        window.tor.owned_pid is None and not window.tor.status.running,
        "тест не запускал собственный Tor",
    )
    check(window.profile.isOffTheRecord(), "профиль off-the-record (без диска)")

    guarded("иконка окна из assets/", lambda: check(
        not window.windowIcon().isNull(), "иконка окна подхвачена из assets/"
    ))
    check(
        isinstance(window.user_agent, str) and "Mozilla" in window.user_agent,
        f"User-Agent выставлен: {window.user_agent[:40]}…",
    )

    names = [script.name() for script in window.profile.scripts().toList()] \
        if hasattr(window.profile.scripts(), "toList") else []
    if not names:
        names = [
            window.profile.scripts().at(i).name()
            for i in range(window.profile.scripts().count())
        ]
    check(len(names) >= 2, f"внедрены JS-скрипты защиты: {', '.join(names)}")
    check(
        any("watermark" in name for name in names),
        "включён водяной знак с артом",
    )

    guarded("логотип в панели", lambda: check(
        window.top_panel.logo is not None
        and window.top_panel.logo.pixmap() is not None
        and not window.top_panel.logo.pixmap().isNull(),
        "логотип показан в верхней панели",
    ))

    guarded("значок маршрута", lambda: check(
        window.top_panel.state_chip.text() == "⛔",
        f"значок у адресной строки: {window.top_panel.state_chip.text()!r} (ожидался ⛔)",
    ))

    window.update_status()
    guarded("чипы состояния", lambda: check(
        window.status_panel.chips.layout().count() >= 2,
        f"в строке состояния чипов: {window.status_panel.chips.layout().count()}",
    ))
    check(
        "заблокирован" in window.status_panel.label.text(),
        f"статус сообщает о блокировке: {window.status_panel.label.text()!r}",
    )

    # ---- проверка заглушки на реальном переходе -------------------------
    #
    # Раньше здесь стоял фиксированный QTimer на 2.5 с, и тест был нестабилен:
    # на холодном старте Qt WebEngine страница не успевала закоммититься, и
    # view.url() возвращал пустую строку. Теперь ждём событие (появление URL),
    # опрашивая состояние таймером, — без гонки по времени.

    timers: list[QTimer] = []  # держим ссылки, иначе Qt соберёт таймеры

    def wait_until(predicate, then, timeout_ms: int = 20000, interval_ms: int = 150) -> None:
        """Дождаться условия, не блокируя цикл событий.

        Если условие не наступило за ``timeout_ms``, всё равно вызываем
        ``then``: проверки зафиксируют фактическое состояние и покажут его в
        отчёте, вместо того чтобы молча висеть.
        """
        waited = {"ms": 0}
        timer = QTimer()
        timer.setInterval(interval_ms)

        def tick() -> None:
            waited["ms"] += interval_ms
            try:
                ready = bool(predicate())
            except Exception:  # noqa: BLE001
                ready = False
            if ready or waited["ms"] >= timeout_ms:
                timer.stop()
                then()

        timer.timeout.connect(tick)
        timer.start()
        timers.append(timer)

    def current_view():
        return window.tabs.currentWidget().view

    def step_start_page() -> None:
        try:
            view = current_view()
            url = view.url().toString()
            check(
                "about:start" in url,
                f"новая вкладка открывает стартовую страницу (url={url!r})",
            )
            check(
                "вкладок" in window.status_panel.chips.layout().itemAt(0).widget().text(),
                "вкладка учтена в статусе",
            )
            # Пробуем уйти на внешний сайт — трафик заблокирован, ждём заглушку.
            window.load(view, "https://example.com/")
            wait_until(
                lambda: "about:blocked" in current_view().url().toString(),
                step_blocked,
                timeout_ms=10000,
            )
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            FAILURES.append(f"этап стартовой страницы: {type(exc).__name__}: {exc}")
            app.quit()

    def step_blocked() -> None:
        try:
            view = current_view()
            url = view.url().toString()
            check(
                "about:blocked" in url,
                f"переход без Tor упёрся в заглушку (url={url!r})",
            )
            check(
                "заблокирован" in window.status_panel.label.text(),
                "статус сообщает о блокировке трафика",
            )
            check(not window.tor.status.running, "Tor не запускался тестом")
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            FAILURES.append(f"этап заглушки: {type(exc).__name__}: {exc}")
        finally:
            app.quit()

    # Первое ожидание: страница новой вкладки должна получить URL.
    wait_until(
        lambda: current_view().url().toString() != "",
        step_start_page,
        timeout_ms=20000,
    )
    # Страховка: что бы ни случилось, тест не висит вечно.
    QTimer.singleShot(45000, app.quit)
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
