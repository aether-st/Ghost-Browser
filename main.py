#!/usr/bin/env python3
"""Ghost Browser — единственная точка входа.

Прежде в проекте было четыре конкурирующих запускалки: ``main.py`` (PySide6),
``real_browser.py`` (PyQt5), ``my_browser.py`` и ``ghost_browser_webview.py``
(pywebview). При этом ``requirements.txt`` ставил PyQt5, а ``main.py``
импортировал PySide6 — то есть не запускалось ничего. Лишние версии убраны
в ``legacy/``.

Запуск:
    python main.py              # браузер
    python main.py --doctor     # диагностика окружения (без GUI)
"""

from __future__ import annotations

import argparse
import os
import sys

from core.version import PRE_RELEASE_NOTICE, version_string

#: Флаги Chromium, которые закрывают утечки, не ломая обычные сайты.
BASE_CHROMIUM_FLAGS = (
    # Запрещает WebRTC использовать UDP в обход прокси — это и есть
    # основной способ узнать реальный IP мимо Tor.
    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
)

#: Отключает чтение canvas: мешает canvas-фингерпринтингу, но ломает
#: часть сайтов (карты, графики), поэтому только по настройке.
CANVAS_FLAG = "--disable-reading-from-canvas"


def build_chromium_flags(settings) -> list[str]:
    """Собрать список флагов Chromium под текущие настройки."""
    flags = list(BASE_CHROMIUM_FLAGS)
    if settings.get("canvas_disabled"):
        flags.append(CANVAS_FLAG)
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        # Chromium не стартует под root без этого флага (актуально в контейнерах).
        flags.append("--no-sandbox")
    return flags


def apply_environment(settings) -> list[str]:
    """Выставить переменные окружения ДО создания QApplication."""
    flags = build_chromium_flags(settings)
    existing = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "").strip()
    combined = " ".join([existing, *flags]).strip()
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = combined

    # Qt на Linux с включённым AT-SPI заваливает консоль одинаковыми строками
    # «qt.accessibility.atspi: Received text event for invalid interface»: мост
    # доступности получает события для объектов, у которых уже нет интерфейса.
    # Это шум, а не ошибка, но он мешает читать настоящие сообщения.
    # Гасим ТОЛЬКО эту категорию и не трогаем саму доступность: правила
    # пользователя сохраняются, наше добавляется к ним.
    rules = os.environ.get("QT_LOGGING_RULES", "").strip()
    if "qt.accessibility.atspi" not in rules:
        os.environ["QT_LOGGING_RULES"] = ";".join(
            part for part in (rules, "qt.accessibility.atspi=false") if part
        )

    # ВАЖНО: QTWEBENGINE_DISABLE_SANDBOX здесь не выставляется вообще.
    # Qt проверяет сам факт наличия этой переменной (а не её значение), поэтому
    # даже `QTWEBENGINE_DISABLE_SANDBOX=0` отключает песочницу Chromium —
    # в логе появляется «Sandboxing disabled by user». Песочница должна
    # оставаться включённой; снимать её вручную пользователь может сам.
    return flags


def apply_dark_palette(app) -> None:
    """Единая тёмная тема: меню, диалоги, подсказки — всё в одном стиле.

    Стилевой лист в ``ui/styles.py`` раскрашивает окно, но системные диалоги
    (QMessageBox, QFileDialog) берут цвета из палитры приложения.
    """
    from PySide6.QtGui import QColor, QPalette

    app.setStyle("Fusion")
    palette = QPalette()
    colors = {
        QPalette.ColorRole.Window: "#0a0a0f",
        QPalette.ColorRole.WindowText: "#00ff41",
        QPalette.ColorRole.Base: "#12121c",
        QPalette.ColorRole.AlternateBase: "#1a1a2e",
        QPalette.ColorRole.Text: "#00ff41",
        QPalette.ColorRole.Button: "#1a1a2e",
        QPalette.ColorRole.ButtonText: "#00ff41",
        QPalette.ColorRole.Highlight: "#00ff41",
        QPalette.ColorRole.HighlightedText: "#0a0a0f",
        QPalette.ColorRole.ToolTipBase: "#1a1a2e",
        QPalette.ColorRole.ToolTipText: "#00ff41",
        QPalette.ColorRole.PlaceholderText: "#5f8f70",
    }
    for role, value in colors.items():
        palette.setColor(role, QColor(value))
    app.setPalette(palette)


def doctor() -> int:
    """Показать реальное состояние окружения. Код возврата 0, если Tor есть."""
    from core import paths, sandbox
    from core.anonymity_check import AnonymityCheck
    from core.fingerprint import FingerprintManager
    from core.settings import SettingsManager
    from core.tor_manager import TorManager

    paths.ensure_app_dirs()
    settings = SettingsManager()
    tor = TorManager()
    status = tor.detect()

    print("=" * 62)
    print(f"Ghost Browser {version_string()} — диагностика")
    print("=" * 62)
    if PRE_RELEASE_NOTICE:
        print()
        print("!" * 62)
        print(PRE_RELEASE_NOTICE)
        print("!" * 62)
    print("\n[Каталоги приложения]")
    print(paths.describe())

    print("\n[Окружение Tor]")
    print(tor.describe_environment())
    print(f"Состояние: {status.label()}")
    print(f"Подробности: {status.detail}")

    print("\n[Песочница Chromium]")
    print(sandbox.describe())
    if sandbox.userns_available() is not True:
        print()
        print(sandbox.advice())

    print("\n[Ограничения маскировки]")
    print(FingerprintManager.limitations())

    print("\n[DNS]")
    print(AnonymityCheck(tor).check_dns_leak()["note"])

    if status.running:
        print("\n[Проверка выхода через SOCKS]")
        print(AnonymityCheck(tor).check().summary())
    else:
        print("\n[Проверка выхода через SOCKS]")
        print("Пропущена: Tor не запущен.")

    print("\n[Настройки]")
    for key, value in settings.as_dict().items():
        print(f"  {key} = {value}")

    print()
    if status.running:
        print("Итог: Tor доступен.")
        return 0
    print("Итог: Tor НЕДОСТУПЕН — браузер будет блокировать трафик.")
    print(tor.install_hint())
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ghost-browser",
        description="Ghost Browser — демонстрационный браузер с маршрутизацией через Tor.",
    )
    parser.add_argument(
        "--doctor",
        action="store_true",
        help="показать диагностику окружения и выйти (без графического интерфейса)",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"Ghost Browser {version_string()}",
    )
    args = parser.parse_args(argv)

    if args.doctor:
        return doctor()

    from core import paths
    from core.settings import SettingsManager

    paths.ensure_app_dirs()
    settings = SettingsManager()
    flags = apply_environment(settings)

    if os.environ.get("GHOST_DEBUG_FLAGS"):
        print(f"QTWEBENGINE_CHROMIUM_FLAGS={os.environ['QTWEBENGINE_CHROMIUM_FLAGS']}")

    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print(
            "Не установлен PySide6. Установите зависимости:\n"
            "    pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 2

    from core import sandbox
    from core.browser import GhostBrowserWindow
    from core.tor_manager import TorManager

    # Песочница Chromium строится на user-неймспейсах. Если система их
    # запрещает (Ubuntu 23.10+ с AppArmor), Qt WebEngine может упасть с SIGTRAP
    # без внятного сообщения — предупреждаем заранее.
    if sandbox.userns_available() is False:
        print()
        print("! " * 31)
        print("ВНИМАНИЕ: песочница Chromium недоступна на этой системе.")
        print(sandbox.advice())
        print("! " * 31)

    app = QApplication(sys.argv if argv is None else [sys.argv[0], *argv])
    app.setApplicationName("Ghost Browser")
    app.setApplicationVersion(version_string())
    apply_dark_palette(app)

    # Иконка и сплэш из логопакета проекта.
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QSplashScreen

    from ui.assets import icon_file
    from ui.overlay import splash_pixmap

    icon = icon_file()
    if icon is not None:
        app.setWindowIcon(QIcon(str(icon)))

    splash = QSplashScreen(splash_pixmap(640, 470, version_string()))
    splash.show()
    app.processEvents()

    window = GhostBrowserWindow()
    window.show()

    # Сплэш убираем, когда стартовая страница отрисована, но не раньше
    # MIN_SPLASH секунд (чтобы арт не мигал) и не позже MAX_SPLASH.
    import time

    started = time.monotonic()
    min_splash, max_splash = 1.6, 5.0

    def hide_splash() -> None:
        if splash.isVisible():
            splash.finish(window)

    def maybe_hide_splash(*_args) -> None:
        elapsed = time.monotonic() - started
        if elapsed >= min_splash:
            hide_splash()
        else:
            QTimer.singleShot(int((min_splash - elapsed) * 1000), hide_splash)

    first_tab = window.tabs.currentWidget()
    if first_tab is not None:
        first_tab.view.loadFinished.connect(maybe_hide_splash)
    QTimer.singleShot(int(max_splash * 1000), hide_splash)

    status = window.tor_status
    print(f"Ghost Browser {version_string()}")
    print(PRE_RELEASE_NOTICE)
    print(f"Chromium-флаги: {' '.join(flags) or '(нет)'}")
    print(f"Транспорты Tor: {', '.join(t.value for t in window.tor.transport_order())}")
    print(f"Состояние Tor на старте: {status.label()}")
    if not status.running:
        print(TorManager().install_hint())

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
