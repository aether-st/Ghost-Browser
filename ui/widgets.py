"""Виджеты верхней панели и строки состояния.

Визуальный стиль: тёмная панель, моноширинный шрифт, тонкие рамки,
неоново-зелёный акцент. Строка состояния разделена на «чипы» — состояние
Tor, призрак, вкладки, блокировка трафика — чтобы читалось с одного взгляда.

Публичный интерфейс панелей (используется окном):

* ``top_panel.url_bar``, ``.ghost_btn``, ``.tor_btn``, ``.clearnet_box``,
  ``.clear_btn``, ``.state_chip``
* ``status_panel.set_text()``, ``.set_severity()``, ``.set_chips()``
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QWidget,
)

from ui.styles import ACCENT_DIM, BORDER, SEVERITY_COLORS, SURFACE, TEXT, TEXT_DIM, WARN


def _connect(button: QPushButton, handler) -> None:
    """Подключить кнопку, если обработчик существует.

    ``clicked`` передаёт ``bool``, поэтому аргумент отбрасывается явно.
    """
    if callable(handler):
        button.clicked.connect(lambda *_: handler())
    else:
        button.setEnabled(False)
        button.setToolTip("Обработчик не реализован")


def _separator() -> QFrame:
    """Вертикальная черта-разделитель в панели."""
    line = QFrame()
    line.setFrameShape(QFrame.Shape.VLine)
    line.setFixedWidth(1)
    line.setStyleSheet(f"background-color: {BORDER}; border: none;")
    return line


def _nav_button(text: str, tooltip: str, handler) -> QPushButton:
    """Компактная кнопка навигации со значком."""
    button = QPushButton(text)
    button.setObjectName("navButton")
    button.setToolTip(tooltip)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    _connect(button, handler)
    return button


def create_top_panel(parent) -> QWidget:
    """Верхняя панель: навигация, адресная строка, переключатели."""
    panel = QWidget()
    panel.setObjectName("topPanel")
    layout = QHBoxLayout(panel)
    layout.setContentsMargins(10, 7, 10, 7)
    layout.setSpacing(6)

    # Логотип и разделитель — визуальный «якорь» панели.
    from ui.assets import logo_pixmap

    logo = QLabel()
    pixmap = logo_pixmap(24)
    if pixmap is not None:
        logo.setPixmap(pixmap)
        logo.setToolTip("Ghost Browser")
    else:
        logo.setText("👻")
        logo.setStyleSheet("font-size: 16px;")
    layout.addWidget(logo)
    panel.logo = logo
    layout.addWidget(_separator())

    back_btn = _nav_button("◀", "Назад (Alt+←)", getattr(parent, "go_back", None))
    forward_btn = _nav_button("▶", "Вперёд (Alt+→)", getattr(parent, "go_forward", None))
    refresh_btn = _nav_button("⟳", "Обновить (Ctrl+R)", getattr(parent, "refresh", None))
    home_btn = _nav_button("🏠", "Домой (Alt+Home)", getattr(parent, "go_home", None))

    # Индикатор состояния соединения прямо перед адресной строкой.
    state_chip = QLabel("⛔")
    state_chip.setObjectName("stateChip")
    state_chip.setToolTip("Состояние маршрута через Tor")
    panel.state_chip = state_chip

    url_bar = QLineEdit()
    url_bar.setObjectName("urlBar")
    url_bar.setPlaceholderText("Адрес или поисковый запрос…")
    url_bar.setClearButtonEnabled(True)
    if callable(getattr(parent, "navigate", None)):
        url_bar.returnPressed.connect(parent.navigate)

    new_tab_btn = _nav_button("➕", "Новая вкладка (Ctrl+T)", getattr(parent, "add_new_tab", None))

    ghost_btn = QPushButton("👻 Призрак")
    ghost_btn.setCheckable(True)
    ghost_btn.setToolTip("Призрачный режим: не писать историю (Ctrl+G)")
    ghost_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    _connect(ghost_btn, getattr(parent, "toggle_ghost", None))

    tor_btn = QPushButton("🧅 Tor")
    tor_btn.setObjectName("primaryButton")
    tor_btn.setToolTip("Проверить Tor и переподключиться (Ctrl+Shift+R)")
    tor_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    _connect(tor_btn, getattr(parent, "recheck_tor", None))

    clear_btn = QPushButton("🧹")
    clear_btn.setObjectName("dangerButton")
    clear_btn.setToolTip("Очистить следы Ghost Browser (Ctrl+Shift+Delete)")
    clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    _connect(clear_btn, getattr(parent, "clear_all", None))

    clearnet_box = QCheckBox("без Tor")
    clearnet_box.setToolTip(
        "Снять блокировку трафика, когда Tor не работает.\n"
        "Ваш реальный IP станет виден сайтам. По умолчанию выключено."
    )
    if callable(getattr(parent, "set_allow_clearnet", None)):
        clearnet_box.toggled.connect(parent.set_allow_clearnet)
    else:
        clearnet_box.setEnabled(False)

    layout.addWidget(back_btn)
    layout.addWidget(forward_btn)
    layout.addWidget(refresh_btn)
    layout.addWidget(home_btn)
    layout.addWidget(state_chip)
    layout.addWidget(url_bar, 1)
    layout.addWidget(new_tab_btn)
    layout.addWidget(ghost_btn)
    layout.addWidget(tor_btn)
    layout.addWidget(clear_btn)
    layout.addWidget(clearnet_box)

    panel.url_bar = url_bar
    panel.ghost_btn = ghost_btn
    panel.tor_btn = tor_btn
    panel.clearnet_box = clearnet_box
    panel.clear_btn = clear_btn
    return panel


def _chip(text: str, color: str) -> QLabel:
    """Небольшая цветная «таблетка» для строки состояния."""
    label = QLabel(text)
    label.setStyleSheet(
        f"color: {color};"
        f"background-color: {SURFACE};"
        f"border: 1px solid {BORDER};"
        "border-radius: 8px;"
        "padding: 1px 8px;"
        "font-size: 10.5px;"
    )
    return label


def create_status_panel(parent) -> QWidget:
    """Строка состояния: индикатор, текст и чипы справа."""
    panel = QWidget()
    panel.setObjectName("statusPanel")
    layout = QHBoxLayout(panel)
    layout.setContentsMargins(10, 3, 10, 3)
    layout.setSpacing(8)

    indicator = QLabel("●")
    indicator.setObjectName("severityDot")
    indicator.setStyleSheet(f"color: {SEVERITY_COLORS['error']};")

    label = QLabel("Состояние Tor ещё не проверено")
    label.setObjectName("statusText")
    label.setStyleSheet(f"color: {TEXT};")
    label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

    chips = QWidget()
    chips_layout = QHBoxLayout(chips)
    chips_layout.setContentsMargins(0, 0, 0, 0)
    chips_layout.setSpacing(6)

    layout.addWidget(indicator)
    layout.addWidget(label, 1)
    layout.addWidget(chips)

    def set_severity(severity: str) -> None:
        color = SEVERITY_COLORS.get(severity, SEVERITY_COLORS["error"])
        indicator.setStyleSheet(f"color: {color};")

    def set_text(text: str) -> None:
        label.setText(text)

    def set_chips(items) -> None:
        """Перерисовать чипы: список пар ``(текст, цвет)``."""
        while chips_layout.count():
            item = chips_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        for text, color in items:
            chips_layout.addWidget(_chip(text, color))

    panel.indicator = indicator
    panel.label = label
    panel.chips = chips
    panel.set_severity = set_severity
    panel.set_text = set_text
    panel.set_chips = set_chips
    return panel
