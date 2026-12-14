"""Виджеты верхней панели и строки состояния.

Отличия от исходной версии:

* добавлен индикатор состояния Tor с тремя цветами (зелёный — подтверждён,
  жёлтый — запущен без подтверждения, красный — не работает);
* добавлена кнопка «Проверить Tor» и чекбокс «Разрешить без Tor»;
* кнопки, у которых обработчик отсутствует, отключаются, а не молча ничего
  не делают (раньше, например, ``add_new_tab`` вызывался через
  ``clicked(bool)`` и получал ``False`` первым аргументом).
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QWidget,
)

from ui.styles import SEVERITY_COLORS


def _connect(button: QPushButton, handler) -> None:
    """Подключить кнопку, если обработчик существует.

    ``clicked`` передаёт ``bool``, поэтому аргумент отбрасывается явно.
    """
    if callable(handler):
        button.clicked.connect(lambda *_: handler())
    else:
        button.setEnabled(False)
        button.setToolTip("Обработчик не реализован")


def create_top_panel(parent) -> QWidget:
    """Верхняя панель: навигация, адресная строка, переключатели."""
    panel = QWidget()
    panel.setObjectName("topPanel")
    panel.setStyleSheet("background-color: #1a1a2e; padding: 5px;")
    layout = QHBoxLayout(panel)
    layout.setContentsMargins(10, 5, 10, 5)
    layout.setSpacing(6)

    # Логотип проекта слева от кнопок навигации.
    from ui.assets import logo_pixmap

    logo = QLabel()
    pixmap = logo_pixmap(26)
    if pixmap is not None:
        logo.setPixmap(pixmap)
        logo.setToolTip("Ghost Browser")
        layout.addWidget(logo)
        panel.logo = logo

    back_btn = QPushButton("◀")
    _connect(back_btn, getattr(parent, "go_back", None))
    forward_btn = QPushButton("▶")
    _connect(forward_btn, getattr(parent, "go_forward", None))
    refresh_btn = QPushButton("⟳")
    _connect(refresh_btn, getattr(parent, "refresh", None))
    home_btn = QPushButton("🏠")
    _connect(home_btn, getattr(parent, "go_home", None))

    url_bar = QLineEdit()
    url_bar.setPlaceholderText("Введите URL и нажмите Enter…")
    if callable(getattr(parent, "navigate", None)):
        url_bar.returnPressed.connect(parent.navigate)

    new_tab_btn = QPushButton("➕")
    _connect(new_tab_btn, getattr(parent, "add_new_tab", None))

    ghost_btn = QPushButton("👻 Призрак")
    ghost_btn.setCheckable(True)
    _connect(ghost_btn, getattr(parent, "toggle_ghost", None))

    clear_btn = QPushButton("🧹 Очистить")
    clear_btn.setStyleSheet("background-color: #ff0040; color: white;")
    _connect(clear_btn, getattr(parent, "clear_all", None))

    tor_btn = QPushButton("🔄 Проверить Tor")
    _connect(tor_btn, getattr(parent, "recheck_tor", None))

    clearnet_box = QCheckBox("Разрешить без Tor")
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


def create_status_panel(parent) -> QWidget:
    """Строка состояния с цветным индикатором Tor."""
    panel = QWidget()
    panel.setStyleSheet("background-color: #1a1a2e; padding: 2px;")
    layout = QHBoxLayout(panel)
    layout.setContentsMargins(10, 2, 10, 2)
    layout.setSpacing(8)

    indicator = QLabel("●")
    indicator.setStyleSheet(f"color: {SEVERITY_COLORS['error']}; font-size: 15px;")

    label = QLabel("Состояние Tor ещё не проверено")
    label.setStyleSheet("color: #00ff41; font-size: 11px;")
    label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    label.setTextInteractionFlags(Qt.TextSelectableByMouse)

    layout.addWidget(indicator)
    layout.addWidget(label, 1)

    def set_severity(severity: str) -> None:
        color = SEVERITY_COLORS.get(severity, SEVERITY_COLORS["error"])
        indicator.setStyleSheet(f"color: {color}; font-size: 15px;")

    def set_text(text: str) -> None:
        label.setText(text)

    panel.indicator = indicator
    panel.label = label
    panel.set_severity = set_severity
    panel.set_text = set_text
    return panel
