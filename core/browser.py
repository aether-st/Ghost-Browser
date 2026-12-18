"""Главное окно Ghost Browser.

Что умеет:

* маршрутизация через Tor с **fail-closed**: пока Tor не подтверждён, трафик
  не выпускается наружу (проверка и в адресной строке, и на уровне навигации);
* поиск из адресной строки (если введён не адрес, а запрос);
* стартовая страница новой вкладки, страницы ошибок, ссылки `target="_blank"`
  открываются в новой вкладке;
* горячие клавиши, индикатор загрузки, скачивание файлов, полный экран;
* честный статус Tor, который нельзя подделать строкой в коде.

Историю правок удобно смотреть по названиям разделов ниже.
"""

from __future__ import annotations

import re
import sys
from urllib.parse import quote_plus
from PySide6.QtCore import Qt

from PySide6.QtCore import QStandardPaths, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QIcon, QKeySequence, QPixmap
from PySide6.QtNetwork import QNetworkProxy
from PySide6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineScript,
    QWebEngineSettings,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QMainWindow,
    QProgressBar,
    QStackedLayout,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core import paths
from core.anonymity_check import AnonymityCheck
from core.encryption import EncryptionManager
from core.fingerprint import (
    FingerprintManager,
    permission_deny_script,
    watermark_script,
    webrtc_hardening_script,
)
from core.ghost_mode import GhostMode
from core.history import HistoryStore
from core.privacy import PrivacyManager
from core.passwords import PasswordStore
from core.settings import SettingsManager
from core.tor_manager import TRANSPORT_LABELS, TorManager, TorStatus
from core.version import version_string
from ui.overlay import DelayedLoader, LoadingScreen
from ui.styles import (
    ACCENT,
    DANGER,
    HACKER_STYLE,
    TEXT_DIM,
    WARN,
    blocked_page_html,
    error_page_html,
    start_page_html,
)
from ui.widgets import create_status_panel, create_top_panel

#: Порт, на который не стоит ни один слушатель: прокси на него блокирует трафик.
BLOCKED_PORT = 9

#: Внутренние адреса страниц.
START_URL = "about:start"
BLOCKED_URL = "about:blocked"
ERROR_URL = "about:error"

#: Поисковик по умолчанию (можно переопределить в настройках).
DEFAULT_SEARCH = "https://duckduckgo.com/?q={query}"

_IP_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?$")
_HOST_RE = re.compile(r"^[^\s/?#]+\.[A-Za-z]{2,}(?::\d+)?$")


def looks_like_url(text: str) -> bool:
    """Похоже ли введённое на адрес, а не на поисковый запрос.

    >>> looks_like_url("github.com")
    True
    >>> looks_like_url("как приготовить борщ")
    False
    """
    candidate = text.strip()
    if not candidate:
        return False
    if candidate.startswith(("about:", "data:", "file:", "view-source:")):
        return True
    if "://" in candidate:
        return True
    if any(char.isspace() for char in candidate):
        return False
    host = candidate.split("/", 1)[0]
    if host in ("localhost",) or host.startswith("localhost:"):
        return True
    if _IP_RE.match(host):
        return True
    return bool(_HOST_RE.match(host))


def _proxy_type(name: str, fallback: str):
    """Достать enum типа прокси (имена менялись между версиями Qt)."""
    proxy_type = getattr(QNetworkProxy, "ProxyType", QNetworkProxy)
    return getattr(proxy_type, name, getattr(proxy_type, fallback, None))


class TorProbeWorker(QThread):
    """Фоновая проверка Tor, чтобы не морозить интерфейс."""

    probed = Signal(object)

    def __init__(self, tor: TorManager, verify: bool = True, parent=None) -> None:
        super().__init__(parent)
        self.tor = tor
        self.verify = verify

    def run(self) -> None:  # noqa: D102 - Qt-хук
        try:
            status = self.tor.ensure(verify=self.verify)
        except Exception as exc:  # noqa: BLE001 - поток не должен падать молча
            status = TorStatus(
                running=False,
                verified=False,
                detail=f"Ошибка при работе с Tor: {type(exc).__name__}: {exc}",
                socks_host=self.tor.socks_host,
                socks_port=self.tor.socks_port,
            )
        self.probed.emit(status)


class GhostWebPage(QWebEnginePage):
    """Страница: отклоняет разрешения, открывает новые вкладки, держит fail-closed."""

    def __init__(self, profile: QWebEngineProfile, window, view=None, parent=None) -> None:
        # В Qt6 у QWebEnginePage больше нет метода view() — он был только в Qt5.
        # Представление нужно хуку acceptNavigationRequest, чтобы показать экран
        # блокировки, поэтому держим ссылку на него сами. Родитель по Qt —
        # отдельный параметр: ссылка на представление не обязана быть QObject.
        super().__init__(profile, parent)
        self._window = window
        self._view = view

        # Разрешения и полный экран: подключаем сразу, страница их только отклоняет.
        if hasattr(self, "permissionRequested"):
            self.permissionRequested.connect(self._deny_permission)
        if hasattr(self, "featurePermissionRequested"):
            self.featurePermissionRequested.connect(self._deny_feature)
        if hasattr(self, "fullScreenRequested"):
            self.fullScreenRequested.connect(self._on_fullscreen)

    def view(self) -> QWebEngineView | None:
        """Представление этой страницы (в Qt6 его приходится хранить самим)."""
        return self._view

    # --- разрешения ----------------------------------------------------
    def _deny_permission(self, permission) -> None:
        try:
            permission.deny()
        except Exception:  # noqa: BLE001
            pass

    def _deny_feature(self, url, feature) -> None:
        try:
            policy = getattr(
                QWebEnginePage, "PermissionPolicy", QWebEnginePage
            ).PermissionDeniedByUser
            self.setFeaturePermission(url, feature, policy)
        except Exception:  # noqa: BLE001
            pass

    # --- полный экран --------------------------------------------------
    def _on_fullscreen(self, request) -> None:
        try:
            request.accept()
            self._window.set_fullscreen(bool(request.toggleOn()))
        except Exception:  # noqa: BLE001
            pass

    # --- новые вкладки --------------------------------------------------
    def createWindow(self, window_type):  # noqa: N802 - Qt-хук
        """Открыть ссылку в новой вкладке (``target="_blank"``, Ctrl+клик).

        Без этого Qt WebEngine игнорирует такие ссылки — они просто не работают.
        """
        background = window_type == QWebEnginePage.WebWindowType.WebBrowserBackgroundTab
        tab = self._window.add_new_tab(START_URL, switch=not background)
        return tab.page()

    # --- защита от выхода в сеть без Tor --------------------------------
    def acceptNavigationRequest(self, url, nav_type, is_main_frame):  # noqa: N802
        """Последний барьер: не пускать http(s) наружу при заблокированном трафике.

        Проверка в адресной строке покрывает ручной ввод, но не клики по
        ссылкам внутри страницы. Этот хук закрывает и их.
        """
        if (
            is_main_frame
            and url.scheme() in ("http", "https")
            and self._window.traffic_blocked
        ):
            self._window.show_blocked(self.view())
            return False
        return super().acceptNavigationRequest(url, nav_type, is_main_frame)


class BrowserTab(QWidget):
    """Вкладка: страница и тёмный экран загрузки с артом.

    Экран загрузки — не накладка поверх страницы, а вторая страница
    ``QStackedLayout``. Так надёжнее: QWebEngineView рисуется в отдельном
    нативном слое, и обычный виджет поверх него может не отрисоваться.
    """

    def __init__(self, profile: QWebEngineProfile, window, parent=None) -> None:
        super().__init__(parent)
        self.view = QWebEngineView(self)
        page = GhostWebPage(profile, window, view=self.view, parent=self.view)
        self.view.setPage(page)
        self.loader = LoadingScreen(self)

        self.stack = QStackedLayout(self)
        self.stack.setContentsMargins(0, 0, 0, 0)
        self.stack.addWidget(self.view)
        self.stack.addWidget(self.loader)
        self.stack.setCurrentWidget(self.view)

        # Мгновенные переходы не должны мигать экраном загрузки.
        self.loader_delay = DelayedLoader(self.show_loader, self.show_view)

    def show_loader(self) -> None:
        self.stack.setCurrentWidget(self.loader)

    def show_view(self) -> None:
        self.stack.setCurrentWidget(self.view)

    def page(self):
        """Страница вкладки (нужно для ``createWindow``)."""
        return self.view.page()

    def is_loading_screen(self) -> bool:
        return self.stack.currentWidget() is self.loader


def protocol_summary(store, settings) -> str:
    """Короткое описание состояния протокола для диалога (пусто, если всё чисто)."""
    parts: list[str] = []
    if not bool(settings.get("passwords_enabled", True)):
        parts.append("Режим одной сессии: пароли не сохраняются на диск.")
    else:
        days = int(settings.get("idle_wipe_days") or 0)
        if days > 0:
            parts.append(f"Автоудаление через {days} дн. без использования.")
        if bool(settings.get("wipe_on_unclean_shutdown", True)):
            parts.append("Стирание при некорректном завершении работы.")
    if store.last_wipe_reason:
        parts.append(f"При последней проверке: {store.last_wipe_reason}.")
    return " ".join(parts)


class GhostBrowserWindow(QMainWindow):
    """Окно браузера."""

    def __init__(self) -> None:
        super().__init__()

        paths.ensure_app_dirs()

        # --- сервисы ---------------------------------------------------
        self.settings = SettingsManager()
        self.encryption = EncryptionManager()
        self.history = HistoryStore(encryption=self.encryption)
        self.ghost = GhostMode(self.history, active=bool(self.settings.get("ghost_mode")))
        # ПСИБП: пароли шифруются и лежат ОТДЕЛЬНО от истории/настроек.
        self.passwords = PasswordStore(encryption=self.encryption)
        self._password_wipe_note = ""
        if bool(self.settings.get("passwords_enabled", True)):
            reason = self.passwords.enforce_idle_protocol(
                int(self.settings.get("idle_wipe_days") or 0),
                wipe_on_unclean=bool(self.settings.get("wipe_on_unclean_shutdown", True)),
            )
            if reason:
                self._password_wipe_note = f"ПСИБП: пароли удалены ({reason})"
            else:
                self.passwords.load()
            self.passwords.mark_unclean()  # штатный выход снимет флаг
        else:
            # Режим одной сессии: на диске паролей не держим вовсе.
            self.passwords.panic_erase()
        self.fingerprint = FingerprintManager()
        self.tor = TorManager(
            transport=str(self.settings.get("transport") or "auto"),
            bridges=list(self.settings.get("bridges") or []),
        )
        self.anonymity = AnonymityCheck(self.tor)
        self.privacy = PrivacyManager()

        self.tor_status = self.tor.detect()
        self.allow_clearnet = bool(self.settings.get("allow_clearnet"))
        #: Тёмная тема для самих страниц (Chromium ForceDarkMode).
        self.force_dark = bool(self.settings.get("force_dark"))
        #: Логотип-арт фоном на каждой странице.
        self.watermark = bool(self.settings.get("watermark"))
        self._probe: TorProbeWorker | None = None
        self._loading = False

        # --- оформление ------------------------------------------------
        self.setWindowTitle("👻 Ghost Browser")
        self.setGeometry(100, 100, 1400, 800)
        self.setStyleSheet(HACKER_STYLE)
        self._apply_window_icon()

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.top_panel = create_top_panel(self)
        self.status_panel = create_status_panel(self)

        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self._on_tab_changed)

        self.progress = QProgressBar()
        self.progress.setMaximumHeight(4)
        self.progress.setStyleSheet("background: transparent;")
        self.progress.hide()

        layout.addWidget(self.top_panel)
        layout.addWidget(self.tabs)
        layout.addWidget(self.progress)
        layout.addWidget(self.status_panel)

        # --- профиль и сеть --------------------------------------------
        self.profile = self._build_profile()
        self._build_menu()
        self._apply_proxy()

        self.top_panel.ghost_btn.setChecked(self.ghost.is_active())
        self.top_panel.clearnet_box.setChecked(self.allow_clearnet)

        self.add_new_tab(START_URL)

        if self.settings.get("tor_enabled"):
            self.recheck_tor()
        else:
            self.update_status()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_status)
        self.timer.start(2000)

    # ==================================================================
    # Иконка, меню, горячие клавиши
    # ==================================================================
    def _apply_window_icon(self) -> None:
        from ui.assets import icon_file

        icon = icon_file()
        if icon is not None:
            self.setWindowIcon(QIcon(str(icon)))

    def _add_action(self, menu, title: str, handler, shortcut: str | None = None):
        """Добавить пункт меню с горячей клавишей."""
        action = QAction(title, self)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
            action.setShortcutContext(
                  Qt.ShortcutContext.ApplicationShortcut
                             )
        action.triggered.connect(lambda *_: handler())
        menu.addAction(action)
        return action

    def _build_menu(self) -> None:
        menu = self.menuBar()

        tabs_menu = menu.addMenu("🗂 Вкладки")
        self._add_action(tabs_menu, "Новая вкладка", self.add_new_tab, "Ctrl+T")
        self._add_action(tabs_menu, "Закрыть вкладку", self._close_current_tab, "Ctrl+W")
        tabs_menu.addSeparator()
        self._add_action(tabs_menu, "Выход", self.close, "Ctrl+Q")

        nav_menu = menu.addMenu("🧭 Переход")
        self._add_action(nav_menu, "Назад", self.go_back, "Alt+Left")
        self._add_action(nav_menu, "Вперёд", self.go_forward, "Alt+Right")
        self._add_action(nav_menu, "Обновить", self.refresh, "Ctrl+R")
        self._add_action(nav_menu, "Остановить", self.stop, "Esc")
        self._add_action(nav_menu, "Домой", self.go_home, "Alt+Home")
        nav_menu.addSeparator()
        self._add_action(
            nav_menu, "Адресная строка", self.focus_url_bar, "Ctrl+L"
        )

        privacy_menu = menu.addMenu("👻 Приватность")
        self._add_action(privacy_menu, "Призрачный режим", self.toggle_ghost, "Ctrl+G")
        self._add_action(
            privacy_menu, "Очистить следы", self.clear_all, "Ctrl+Shift+Delete"
        )

        tor_menu = menu.addMenu("🧅 Tor")
        self._add_action(tor_menu, "Проверить Tor сейчас", self.recheck_tor, "Ctrl+Shift+R")
        self._add_action(
            tor_menu, "Что делать, если Tor не установлен", self._show_tor_help
        )

        passwords_menu = menu.addMenu("🔑 Пароли")
        self._add_action(passwords_menu, "Менеджер паролей…", self._show_password_manager)
        self._add_action(passwords_menu, "Добавить пароль…", self._add_password_dialog)
        passwords_menu.addSeparator()
        self._add_action(
            passwords_menu,
            "⛔ Паническое стирание паролей",
            self._panic_erase_passwords,
            "Ctrl+Shift+Backspace",
        )
        self._add_action(
            passwords_menu, "Настроить ПСИБП…", self._show_password_protocol_settings
        )

        help_menu = menu.addMenu("❓ Справка")
        self._add_action(help_menu, "О программе", self._show_about)
        self._add_action(help_menu, "Что НЕ защищено", self._show_limits)

    def focus_url_bar(self) -> None:
        self.top_panel.url_bar.setFocus()
        self.top_panel.url_bar.selectAll()

    def _show_tor_help(self) -> None:
        from PySide6.QtWidgets import QMessageBox

        QMessageBox.information(self, "Tor", self._tor_help_text())

    def _tor_help_text(self) -> str:
        binary = self.tor.find_binary()
        if binary is not None:
            return f"Бинарник Tor найден: {binary}\n\n{self.tor.status.detail}"
        return self.tor.install_hint()

    def _show_about(self) -> None:
        """О программе. Прежняя версия молча не открывалась при битом арте,
        огромном изображении или отсутствии шрифтов — теперь диалог robust:
        artwork подгружается только если он адекватного размера, любое
        исключение логируется, окно показывается в любом случае."""
        from PySide6.QtCore import Qt as _Qt
        from PySide6.QtWidgets import QMessageBox

        box = QMessageBox(self)
        box.setWindowTitle("О Ghost Browser")
        # В некоторых сборках PySide6 enum TextFormat не доступен как атрибут
        # QMessageBox — используем Qt.RichText, который есть всегда.
        try:
            box.setTextFormat(_Qt.TextFormat.RichText)
        except AttributeError:
            box.setTextFormat(_Qt.RichText)
        box.setIcon(QMessageBox.Icon.NoIcon)
        from core.version import PRE_RELEASE_NOTICE, about_line

        box.setText(
            f"<h3>👻 Ghost Browser {version_string()}</h3>"
            "<p>Браузер на PySide6 с маршрутизацией трафика через Tor.</p>"
            f"<p><b>{PRE_RELEASE_NOTICE}</b></p>"
        )
        box.setInformativeText(
            "Это учебный проект. Он <b>не даёт 90% анонимности</b> и не заменяет "
            "Tor Browser.\n\n"
            "Что работает: маршрутизация через Tor, блокировка трафика без Tor, "
            "отключение WebRTC, очистка только своих данных, зашифрованные "
            "история и пароли с протоколом автоудаления (ПСИБП).\n"
            "Что не работает: защита от fingerprinting, изоляция вкладок, "
            "защита от вредоносных скриптов."
        )
        # Арт для окна — только уменьшенная версия (assets/icons/art-*.png).
        # Оригинальный logo-art.png весит ~1 МБ; его масштабирование внутри
        # QMessageBox на слабых машинах подвешивало всё приложение — окно
        # «не открывалось». Плюс любая ошибка здесь больше не должна глушить
        # диалог.
        try:
            from ui.assets import scaled_art_pixmap

            pixmap = scaled_art_pixmap(max_height=180)
            if pixmap is not None and not pixmap.isNull():
                box.setIconPixmap(pixmap)
        except Exception:  # noqa: BLE001 - диалог важнее картинки
            pass
        try:
            box.exec()
        except Exception as exc:  # noqa: BLE001
            self.status_panel.set_text(f"Не удалось показать «О программе»: {exc}")

    # ==================================================================
    # 🔑 Пароли: менеджер и протокол ПСИБП
    # ==================================================================
    def _add_password_dialog(self) -> None:
        """Добавить/заменить пароль для сайта (по текущему хосту вкладки)."""
        from PySide6.QtCore import QUrl
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QLineEdit

        dialog = QDialog(self)
        dialog.setWindowTitle("Добавить пароль")
        form = QFormLayout(dialog)
        host = ""
        view = self._current_view()
        if view is not None:
            host = QUrl(view.url()).host()
        site = QLineEdit(host)
        login = QLineEdit()
        password = QLineEdit()
        password.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Сайт:", site)
        form.addRow("Логин:", login)
        form.addRow("Пароль:", password)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if site.text().strip() and password.text():
            self.passwords.add(site.text(), login.text(), password.text())
            self.status_panel.set_text(f"🔑 Сохранено для {site.text().strip().lower()}")

    def _show_password_manager(self) -> None:
        """Список сохранённых сайтов; удаление по кнопке. Пароли не показываются."""
        from PySide6.QtWidgets import (
            QDialog,
            QHBoxLayout,
            QListWidget,
            QMessageBox,
            QPushButton,
            QVBoxLayout,
        )

        dialog = QDialog(self)
        dialog.setWindowTitle("Менеджер паролей")
        dialog.resize(520, 360)
        layout = QVBoxLayout(dialog)
        note = protocol_summary(self.passwords, self.settings)
        if note:
            from PySide6.QtWidgets import QLabel

            hint = QLabel(note)
            hint.setWordWrap(True)
            layout.addWidget(hint)
        listing = QListWidget()
        entries = self.passwords.entries()
        for item in entries:
            listing.addItem(f"{item['site']}   ({item['login'] or 'без логина'})")
        if not entries:
            listing.addItem("— пусто —")
        layout.addWidget(listing)

        row = QHBoxLayout()
        delete_btn = QPushButton("🗑 Удалить выбранный")
        erase_btn = QPushButton("⛔ Стереть все пароли")
        close_btn = QPushButton("Закрыть")

        def _delete_selected() -> None:
            current = listing.currentRow()
            if 0 <= current < len(entries):
                self.passwords.delete(entries[current]["site"])
                QMessageBox.information(dialog, "Готово", "Запись удалена.")
                dialog.accept()

        def _erase_all() -> None:
            confirm = QMessageBox.question(
                dialog,
                "Паническое стирание",
                "Затереть ВСЕ пароли без возможности восстановления?",
            )
            if confirm == QMessageBox.StandardButton.Yes:
                self.passwords.panic_erase()
                QMessageBox.information(dialog, "Готово", "Хранилище паролей стёрто.")
                dialog.accept()

        delete_btn.clicked.connect(_delete_selected)
        erase_btn.clicked.connect(_erase_all)
        close_btn.clicked.connect(dialog.reject)
        row.addWidget(delete_btn)
        row.addWidget(erase_btn)
        row.addStretch(1)
        row.addWidget(close_btn)
        layout.addLayout(row)
        dialog.exec()

    def _panic_erase_passwords(self) -> None:
        """Горячая клавиша защиты от компромата: стереть всё мгновенно."""
        from PySide6.QtWidgets import QMessageBox

        confirm = QMessageBox.question(
            self,
            "⛔ Паническое стирание",
            "Будут немедленно затёрты ВСЕ сохранённые пароли (с перезаписью "
            "нулями и ротацией ключа). Отменить будет нельзя.",
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        self.passwords.panic_erase()
        self.status_panel.set_text("⛔ Хранилище паролей затёрто")

    def _show_password_protocol_settings(self) -> None:
        """Настройка протокола ПСИБП: хранение, idle-дни, реакция на крах ПК."""
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import (
            QCheckBox,
            QDialog,
            QDialogButtonBox,
            QFormLayout,
            QSpinBox,
        )

        dialog = QDialog(self)
        dialog.setWindowTitle("Протокол сохранения и безопасности паролей")
        form = QFormLayout(dialog)
        enabled = QCheckBox("Хранить пароли между запусками")
        enabled.setChecked(bool(self.settings.get("passwords_enabled", True)))
        days = QSpinBox()
        days.setRange(0, 365)
        days.setValue(int(self.settings.get("idle_wipe_days") or 0))
        days.setSuffix(" дн.")
        days.setToolTip("0 — не удалять по простою")
        unclean = QCheckBox("Стирать пароли после выключения/краха ПК")
        unclean.setChecked(bool(self.settings.get("wipe_on_unclean_shutdown", True)))
        form.addRow(enabled)
        form.addRow("Автоудаление, если не заходил:", days)
        form.addRow(unclean)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(dialog.accept)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self.settings.update(
            {
                "passwords_enabled": enabled.isChecked(),
                "idle_wipe_days": days.value(),
                "wipe_on_unclean_shutdown": unclean.isChecked(),
            }
        )
        self.status_panel.set_text("🔑 Протокол ПСИБП обновлён")

    def _show_limits(self) -> None:
        from PySide6.QtWidgets import QMessageBox

        from core.fingerprint import FingerprintManager

        QMessageBox.warning(
            self,
            "Что НЕ защищено",
            "1. Отпечаток браузера: canvas, WebGL, шрифты, таймзона, экран.\n"
            "   Qt WebEngine хорошо различим, и это не маскируется.\n"
            "2. Изоляция вкладок: все вкладки делят один профиль.\n"
            "3. Вредоносный JS: отдельной защиты нет.\n"
            "4. Скачанные файлы остаются на диске.\n"
            "5. Скомпрометированный Tor не спасёт.\n\n"
            + FingerprintManager.limitations()
        )

    # ==================================================================
    # Профиль и сеть
    # ==================================================================
    def _build_profile(self) -> QWebEngineProfile:
        """OTR-профиль: кэш в памяти, без постоянных куки и словарей."""
        profile = QWebEngineProfile(self)  # без storageName → off-the-record
        profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
        profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies
        )
        for setter, value in (
            ("setSpellCheckEnabled", False),
            ("setPersistentStoragePath", ""),
        ):
            method = getattr(profile, setter, None)
            if callable(method):
                try:
                    method(value)
                except Exception:  # noqa: BLE001
                    pass

        # User-Agent задаётся ДО создания страниц.
        self.user_agent = self.fingerprint.apply(profile)
        self._install_scripts(profile)

        if hasattr(profile, "downloadRequested"):
            profile.downloadRequested.connect(self._on_download_requested)
        return profile

    def _install_scripts(self, profile: QWebEngineProfile) -> None:
        """JS-защита внедряется до исполнения кода сайта."""
        sources = {
            "ghost-webrtc.js": webrtc_hardening_script(),
            "ghost-permissions.js": permission_deny_script(),
        }
        if self.watermark:
            from ui.assets import art_data_uri

            art = art_data_uri(480)
            if art:
                try:
                    opacity = float(self.settings.get("watermark_opacity") or 0.08)
                except (TypeError, ValueError):
                    opacity = 0.08
                sources["ghost-watermark.js"] = watermark_script(
                    art, opacity=max(0.01, min(0.5, opacity))
                )

        injection = QWebEngineScript.InjectionPoint.DocumentCreation
        world = QWebEngineScript.ScriptWorldId.MainWorld
        for name, source in sources.items():
            script = QWebEngineScript()
            script.setName(name)
            script.setSourceCode(source)
            script.setInjectionPoint(injection)
            script.setWorldId(world)
            script.setRunsOnSubFrames(True)
            profile.scripts().insert(script)

    def _apply_proxy(self) -> None:
        """Tor подтверждён → SOCKS; иначе блокировка или явный обход."""
        if self.tor_status.trustworthy:
            proxy = QNetworkProxy(
                _proxy_type("Socks5Proxy", "Socks5Proxy"),
                self.tor_status.socks_host,
                self.tor_status.socks_port,
            )
        elif self.allow_clearnet:
            proxy = QNetworkProxy(_proxy_type("NoProxy", "DefaultProxy"))
        else:
            proxy = QNetworkProxy(
                _proxy_type("Socks5Proxy", "Socks5Proxy"), "127.0.0.1", BLOCKED_PORT
            )
        QNetworkProxy.setApplicationProxy(proxy)

    @property
    def traffic_blocked(self) -> bool:
        return not self.tor_status.trustworthy and not self.allow_clearnet

    # ==================================================================
    # Вкладки
    # ==================================================================
    def add_new_tab(self, url: str | None = None, switch: bool = True) -> BrowserTab:
        """Открыть вкладку. По умолчанию — стартовая страница."""
        tab = BrowserTab(self.profile, self, self)
        view = tab.view
        view.setProperty("ghost_kind", "")

        settings = view.settings()
        for attribute, value in (
            (QWebEngineSettings.WebAttribute.WebRTCPublicInterfacesOnly, True),
            (QWebEngineSettings.WebAttribute.PluginsEnabled, False),
            (QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, True),
            (QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, True),
            # Тёмная тема страниц: Chromium перекрашивает светлые сайты.
            (QWebEngineSettings.WebAttribute.ForceDarkMode, self.force_dark),
        ):
            try:
                settings.setAttribute(attribute, value)
            except Exception:  # noqa: BLE001
                pass

        view.loadStarted.connect(lambda v=view: self._on_load_started(v))
        view.loadProgress.connect(self.progress.setValue)
        view.loadFinished.connect(lambda ok, v=view: self._on_load_finished(v, ok))
        view.titleChanged.connect(lambda title, v=view: self._on_title_changed(v, title))
        view.urlChanged.connect(lambda qurl, v=view: self._on_url_changed(v, qurl))

        index = self.tabs.addTab(tab, "Новая вкладка")
        if switch:
            self.tabs.setCurrentIndex(index)

        self.load(view, url or START_URL)
        return tab

    def _close_current_tab(self) -> None:
        self.close_tab(self.tabs.currentIndex())

    def close_tab(self, index: int) -> None:
        """Закрыть вкладку; последнюю не закрываем, а возвращаем на старт."""
        if index < 0:
            return
        if self.tabs.count() > 1:
            widget = self.tabs.widget(index)
            self.tabs.removeTab(index)
            if widget is not None:
                widget.deleteLater()
        else:
            tab = self._current_tab()
            if tab is not None:
                self.load(tab.view, START_URL)

    def _current_tab(self) -> BrowserTab | None:
        widget = self.tabs.currentWidget()
        return widget if isinstance(widget, BrowserTab) else None

    def _current_view(self) -> QWebEngineView | None:
        tab = self._current_tab()
        return tab.view if tab is not None else None

    def _tab_for_view(self, view: QWebEngineView) -> BrowserTab | None:
        """Найти вкладку по её странице."""
        for index in range(self.tabs.count()):
            widget = self.tabs.widget(index)
            if isinstance(widget, BrowserTab) and widget.view is view:
                return widget
        return None

    def _tab_index(self, view: QWebEngineView) -> int:
        tab = self._tab_for_view(view)
        return self.tabs.indexOf(tab) if tab is not None else -1

    def _on_tab_changed(self, index: int) -> None:
        self._sync_url_bar()
        self.update_status()

    # ==================================================================
    # Загрузка страниц
    # ==================================================================
    def load(self, view: QWebEngineView, url: str) -> None:
        """Единая точка загрузки: решает, что показать вместо адреса."""
        target = (url or START_URL).strip()
        view.setProperty("ghost_target", target)
        if target in (START_URL, "about:newtab", ""):
            self._show_start_page(view)
            return
        if self.traffic_blocked and not target.startswith("about:"):
            self.show_blocked(view)
            return
        view.setUrl(QUrl(target))

    def _show_start_page(self, view: QWebEngineView) -> None:
        from ui.assets import art_data_uri, logo_data_uri

        view.setProperty("ghost_kind", "start")
        status = self.tor_status
        if status.running and status.verified:
            line = f"Tor подтверждён · выход {status.exit_ip or '?'}"
        elif status.running:
            line = "Tor запущен, выход ещё не подтверждён"
        elif self.allow_clearnet:
            line = "⚠️ работа БЕЗ Tor — IP виден сайтам"
        else:
            line = "Tor не активен — переходы по ссылкам блокируются"
        view.setHtml(
            start_page_html(
                logo_data_uri(),
                line,
                status.trustworthy,
                art_data_uri(480),
            ),
            QUrl(START_URL),
        )

    def show_blocked(self, view: QWebEngineView | None) -> None:
        """Заглушка fail-closed с логотипом."""
        from ui.assets import logo_data_uri

        view = view or self._current_view()
        if view is None:
            return
        view.setProperty("ghost_kind", "blocked")
        view.setHtml(blocked_page_html(logo_data_uri()), QUrl(BLOCKED_URL))
        self.update_status()

    def _show_error_page(self, view: QWebEngineView, url: str, reason: str) -> None:
        from ui.assets import logo_data_uri

        view.setProperty("ghost_kind", "error")
        view.setHtml(
            error_page_html(url, reason, logo_data_uri()), QUrl(ERROR_URL)
        )

    def _on_load_started(self, view: QWebEngineView) -> None:
        tab = self._tab_for_view(view)
        if tab is not None:
            hint = view.url().toString()
            tab.loader.set_hint(hint[:70] if hint and not hint.startswith("about:") else "")
            tab.loader_delay.start()
        if view is self._current_view():
            self._loading = True
            self.progress.show()
            self.update_status()

    def _on_load_finished(self, view: QWebEngineView, ok: bool) -> None:
        """Заголовок вкладки, история и страница ошибки."""
        self.progress.hide()
        tab = self._tab_for_view(view)
        if tab is not None:
            tab.loader_delay.cancel()  # убрать экран загрузки, если он успел появиться
        if view is self._current_view():
            self._loading = False

        kind = view.property("ghost_kind")
        url = view.url().toString()

        if not ok and kind not in ("blocked", "error") and url.startswith("http"):
            self._show_error_page(
                view, url, "соединение не установлено или запрос отклонён"
            )
        else:
            view.setProperty("ghost_kind", "")

        index = self._tab_index(view)
        if index != -1:
            title = view.title() or "Новая вкладка"
            self.tabs.setTabText(index, title[:28])

        if self.ghost.is_active():
            self.update_status()
            return
        if url.startswith("http"):
            self.ghost.record_visit(url, view.title())

        self.update_status()

    def _on_title_changed(self, view: QWebEngineView, title: str) -> None:
        index = self._tab_index(view)
        if index != -1 and title:
            self.tabs.setTabText(index, title[:28])
        if view is self._current_view():
            self.setWindowTitle(f"{title} — 👻 Ghost Browser" if title else "👻 Ghost Browser")

    def _on_url_changed(self, view: QWebEngineView, qurl: QUrl) -> None:
        if view is self._current_view():
            self._sync_url_bar()

    def _sync_url_bar(self) -> None:
        """Адресная строка: внутренние страницы показываем пустой строкой."""
        view = self._current_view()
        if view is None:
            return
        url = view.url().toString()
        if url.startswith("about:") or url.startswith("data:") or not url:
            self.top_panel.url_bar.clear()
        else:
            self.top_panel.url_bar.setText(url)
        self.top_panel.url_bar.setPlaceholderText(
            "Адрес или поисковый запрос…"
        )

    # ==================================================================
    # Навигация
    # ==================================================================
    def _to_url(self, raw: str) -> str:
        """Превратить ввод в адрес: адрес как есть, иначе — поиск."""
        text = raw.strip()
        if looks_like_url(text):
            return text if "://" in text else "https://" + text
        template = self.settings.get("search_engine") or DEFAULT_SEARCH
        if "{query}" not in template:
            template = DEFAULT_SEARCH
        return template.format(query=quote_plus(text))

    def navigate(self) -> None:
        raw = self.top_panel.url_bar.text().strip()
        if not raw:
            return
        view = self._current_view()
        if view is None:
            return
        self.load(view, self._to_url(raw))

    def go_back(self) -> None:
        view = self._current_view()
        if view is not None:
            view.back()

    def go_forward(self) -> None:
        view = self._current_view()
        if view is not None:
            view.forward()

    def refresh(self) -> None:
        """Обновить страницу. Внутренние страницы перерисовываем, а не reload()."""
        view = self._current_view()
        if view is None:
            return
        kind = view.property("ghost_kind")
        if kind == "start":
            self._show_start_page(view)
        elif kind == "blocked":
            self.show_blocked(view)
        elif kind == "error":
            # Повторяем адрес, который не открылся.
            self.load(view, view.property("ghost_target") or START_URL)
        else:
            view.reload()

    def stop(self) -> None:
        view = self._current_view()
        if view is not None:
            view.stop()
        self.progress.hide()
        self._loading = False
        self.update_status()

    def go_home(self) -> None:
        view = self._current_view()
        if view is not None:
            self.load(view, START_URL)

    # ==================================================================
    # Tor
    # ==================================================================
    def recheck_tor(self) -> None:
        """Запустить проверку Tor в фоне (интерфейс не блокируется)."""
        if self._probe is not None and self._probe.isRunning():
            return
        self.status_panel.set_text("🧅 Подключаю Tor… это может занять до минуты")
        self.status_panel.set_severity("warn")
        self.top_panel.tor_btn.setEnabled(False)

        self._probe = TorProbeWorker(
            self.tor, verify=bool(self.settings.get("verify_tor_on_start")), parent=self
        )
        self._probe.probed.connect(self._on_tor_probed)
        self._probe.finished.connect(lambda: self.top_panel.tor_btn.setEnabled(True))
        self._probe.start()

    def _all_views(self) -> list[QWebEngineView]:
        """Все страницы всех вкладок."""
        views: list[QWebEngineView] = []
        for index in range(self.tabs.count()):
            widget = self.tabs.widget(index)
            if isinstance(widget, BrowserTab):
                views.append(widget.view)
        return views

    def _restore_blocked_tabs(self) -> None:
        """Заменить заглушки на стартовую страницу, когда сеть снова доступна."""
        for view in self._all_views():
            if view.property("ghost_kind") == "blocked":
                self._show_start_page(view)

    def _on_tor_probed(self, status: object) -> None:
        if isinstance(status, TorStatus):
            self.tor_status = status
        self._apply_proxy()
        self.update_status()

        # Если вкладки показывали заглушку, а Tor поднялся — открываем старт.
        if self.tor_status.trustworthy:
            self._restore_blocked_tabs()

    def set_allow_clearnet(self, allowed: bool) -> None:
        """Разрешить или запретить работу без Tor."""
        self.allow_clearnet = bool(allowed)
        self.settings.set("allow_clearnet", self.allow_clearnet)
        self._apply_proxy()
        if self.allow_clearnet and not self.tor_status.trustworthy:
            self._restore_blocked_tabs()
        self.update_status()

    # ==================================================================
    # Приватность
    # ==================================================================
    def toggle_ghost(self) -> None:
        active = self.ghost.toggle()
        self.settings.set("ghost_mode", active)
        self.top_panel.ghost_btn.setChecked(active)
        self.update_status()

    def clear_all(self) -> None:
        """Очистить следы: только собственные каталоги приложения."""
        self.privacy = PrivacyManager(self.profile)
        self.privacy.clear_browser_data()
        self.history.clear()
        removed = self.privacy.clear_disk()
        count = len([item for item in removed if not item.startswith("ПРОПУЩЕНО")])
        self.status_panel.set_text(f"🧹 Очищено каталогов Ghost Browser: {count}")
        QTimer.singleShot(2500, self.update_status)

    # ==================================================================
    # Скачивание и полный экран
    # ==================================================================
    def _download_dir(self):
        from pathlib import Path

        configured = self.settings.get("download_dir")
        if configured:
            return Path(configured).expanduser()
        location = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation
        )
        return Path(location) if location else Path.home() / "Downloads"

    def _on_download_requested(self, item) -> None:
        """Принять скачивание в каталог загрузок."""
        try:
            directory = self._download_dir()
            directory.mkdir(parents=True, exist_ok=True)
            item.setDownloadDirectory(str(directory))
        except Exception:  # noqa: BLE001
            pass
        try:
            name = item.downloadFileName() or "download"
            item.setDownloadFileName(name)
        except Exception:  # noqa: BLE001
            name = "download"
        item.accept()
        self.status_panel.set_text(f"⬇️ Скачивание: {name}")

    def set_fullscreen(self, enabled: bool) -> None:
        """Скрыть панели в полноэкранном режиме страницы."""
        self.top_panel.setVisible(not enabled)
        self.status_panel.setVisible(not enabled)
        self.menuBar().setVisible(not enabled)
        if enabled:
            self.showFullScreen()
        else:
            self.showNormal()

    # ==================================================================
    # Статус
    # ==================================================================
    def _route_indicator(self) -> tuple[str, str]:
        """Значок у адресной строки: куда реально уходит трафик."""
        status = self.tor_status
        if status.trustworthy:
            return "🧅", ACCENT
        if self.allow_clearnet and not status.trustworthy:
            return "⚠", WARN
        if status.running:
            return "◍", WARN
        return "⛔", DANGER

    def update_status(self) -> None:
        """Строка состояния из реальных данных, без захардкоженных утверждений."""
        status = self.tor_status

        # Основная строка — состояние Tor; чипы справа — короткая сводка.
        message = status.label()
        if self._loading:
            message += "  ·  загрузка…"
        if self.traffic_blocked:
            # Самое важное — в первой строке, а не только в чипе.
            message += "  ·  ⛔ трафик заблокирован"
        elif self.allow_clearnet and not status.trustworthy:
            message += "  ·  ⚠ трафик идёт без Tor"
        self.status_panel.set_text(message)

        chips: list[tuple[str, str]] = [(f"вкладок {self.tabs.count()}", TEXT_DIM)]
        if self.ghost.is_active():
            chips.append(("👻 призрак: следов нет", ACCENT))
        else:
            chips.append(("👻 история пишется", WARN))
        if self.traffic_blocked:
            chips.append(("⛔ трафик заблокирован", DANGER))
        elif self.allow_clearnet and not status.trustworthy:
            chips.append(("⚠ без Tor: IP виден", WARN))
        elif status.trustworthy:
            chips.append((TRANSPORT_LABELS.get(status.transport, "Tor"), ACCENT))
        if getattr(self, "_password_wipe_note", ""):
            chips.append(("🔑 " + self._password_wipe_note, WARN))
        self.status_panel.set_chips(chips)

        if self.allow_clearnet and not status.trustworthy:
            severity = "warn"
        else:
            severity = status.severity()
        self.status_panel.set_severity(severity)
        self.top_panel.ghost_btn.setChecked(self.ghost.is_active())

        # Значок у адресной строки: виден маршрут, не читая строку статуса.
        icon, color = self._route_indicator()
        self.top_panel.state_chip.setText(icon)
        self.top_panel.state_chip.setStyleSheet(
            f"color: {color}; font-size: 15px; padding: 0 2px;"
        )

    # ==================================================================
    def closeEvent(self, event) -> None:  # noqa: N802 - Qt-хук
        """Закрытие: при желании почистить следы и остановить свой Tor."""
        try:
            # ПСИБП: штатный выход снимает флаг «краха»; режим одной сессии
            # затирает пароли с диска прямо здесь.
            self.passwords.mark_clean()
            if not bool(self.settings.get("passwords_enabled", True)):
                self.passwords.panic_erase()
            if self.settings.get("auto_clear"):
                PrivacyManager(self.profile).clear_browser_data()
                if self.ghost.is_active():
                    self.history.clear()
                    PrivacyManager(self.profile).clear_disk()
            self.settings.save()
        finally:
            self.tor.stop()
            if self._probe is not None and self._probe.isRunning():
                self._probe.wait(3000)
        event.accept()


def run() -> int:
    """Точка входа приложения."""
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    window = GhostBrowserWindow()
    window.show()
    return app.exec()
