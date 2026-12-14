"""Экран загрузки и сплэш с артом проекта.

Зачем отдельный виджет вместо накладки поверх страницы: QWebEngineView
рисуется в отдельном нативном слое, и обычный виджет-«оверлей» поверх него
может не отрисоваться. Поэтому вкладка собрана как ``QStackedLayout`` из двух
страниц — сама страница и экран загрузки. Пока грузится, показывается второй;
это надёжно работает на всех платформах.

Тема всегда тёмная: фон ``#0a0a0f``, неоновый текст.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from ui.assets import art_pixmap
from ui.styles import SEVERITY_COLORS

BACKGROUND = "#0a0a0f"
ACCENT = SEVERITY_COLORS["ok"]


class LoadingScreen(QWidget):
    """Тёмный экран с артом и надписью «Загрузка…»."""

    def __init__(self, parent=None, art_width: int = 320) -> None:
        super().__init__(parent)
        self.setAutoFillBackground(True)
        self.setStyleSheet(f"background-color: {BACKGROUND};")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)
        layout.addStretch(1)

        self.art = QLabel(self)
        self.art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = art_pixmap(art_width)
        if pixmap is not None:
            self.art.setPixmap(pixmap)
        else:
            self.art.setText("👻")
            self.art.setStyleSheet(f"font-size: 72px; color: {ACCENT};")
        layout.addWidget(self.art)

        self.title = QLabel("ЗАГРУЗКА…", self)
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setStyleSheet(
            f"color: {ACCENT}; font-family: monospace; font-size: 15px;"
            "letter-spacing: 3px;"
        )
        layout.addWidget(self.title)

        self.hint = QLabel("", self)
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint.setStyleSheet("color: #5f8f70; font-family: monospace; font-size: 11px;")
        layout.addWidget(self.hint)

        layout.addStretch(1)

    def set_hint(self, text: str) -> None:
        """Подпись под надписью загрузки (например, адрес или причина)."""
        self.hint.setText(text)

    def set_title(self, text: str) -> None:
        self.title.setText(text)


class DelayedLoader:
    """Показывать экран загрузки не сразу, а с задержкой.

    Мгновенные переходы не должны мигать экраном: если страница успела
    загрузиться быстрее задержки, экран вообще не появится.
    """

    def __init__(self, show_callback, hide_callback, delay_ms: int = 350) -> None:
        self._show = show_callback
        self._hide = hide_callback
        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.setInterval(delay_ms)
        self._timer.timeout.connect(self._on_timeout)
        self._pending = False

    def _on_timeout(self) -> None:
        if self._pending:
            self._show()

    def start(self) -> None:
        self._pending = True
        self._timer.start()

    def cancel(self) -> None:
        """Загрузка завершилась: если экран не успел появиться — не показываем."""
        self._pending = False
        self._timer.stop()
        self._hide()


def splash_pixmap(width: int = 640, height: int = 460) -> QPixmap:
    """Собрать картинку сплэша: тёмный фон, арт, название и «ЗАГРУЗКА…»."""
    canvas = QPixmap(width, height)
    canvas.fill(QColor(BACKGROUND))

    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Рамка в стиле терминала.
    painter.setPen(QColor(ACCENT))
    painter.drawRect(1, 1, width - 2, height - 2)

    art = art_pixmap(280)
    top = 28
    if art is not None:
        scaled = art.scaledToWidth(
            min(280, width - 80), Qt.TransformationMode.SmoothTransformation
        )
        painter.drawPixmap((width - scaled.width()) // 2, top, scaled)
        top += scaled.height() + 18
    else:
        top += 80

    painter.setPen(QColor(ACCENT))
    title_font = QFont("monospace", 22, QFont.Weight.Bold)
    title_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 4)
    painter.setFont(title_font)
    painter.drawText(0, top, width, 34, Qt.AlignmentFlag.AlignHCenter, "GHOST BROWSER")

    painter.setFont(QFont("monospace", 11))
    painter.setPen(QColor("#5f8f70"))
    painter.drawText(
        0,
        top + 42,
        width,
        20,
        Qt.AlignmentFlag.AlignHCenter,
        "ЗАГРУЗКА…  ·  Tor, приватность, тёмная тема",
    )

    painter.end()
    return canvas
