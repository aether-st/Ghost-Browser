"""Экран загрузки и сплэш с артом проекта.

Зачем отдельный виджет вместо накладки поверх страницы: QWebEngineView
рисуется в отдельном нативном слое, и обычный виджет-«оверлей» поверх него
может не отрисоваться. Поэтому вкладка собрана как ``QStackedLayout`` из двух
страниц — сама страница и экран загрузки. Пока грузится, показывается второй;
это надёжно работает на всех платформах.

Визуально это тот же стиль, что и в окне: почти чёрный фон, неоновый акцент,
моноширинный шрифт, арт проекта по центру и «живая» анимация многоточия.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from ui.assets import art_pixmap
from ui.styles import ACCENT, ACCENT_DIM, BG, PANEL, TEXT_DIM, WARN

#: Кадры анимации многоточия.
_DOTS = ("", " ·", " · ·", " · · ·")


class LoadingScreen(QWidget):
    """Тёмный экран с артом и «ЗАГРУЗКА…» вместо белого мигания страницы."""

    def __init__(self, parent=None, art_width: int = 300) -> None:
        super().__init__(parent)
        self.setAutoFillBackground(True)
        self.setStyleSheet(f"background-color: {BG};")
        self._frame = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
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

        self.title = QLabel("ЗАГРУЗКА", self)
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setStyleSheet(
            f"color: {ACCENT}; font-family: monospace; font-size: 14px;"
            "letter-spacing: 4px;"
        )
        layout.addWidget(self.title)

        self.hint = QLabel("", self)
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint.setStyleSheet(f"color: {TEXT_DIM}; font-family: monospace; font-size: 11px;")
        layout.addWidget(self.hint)

        layout.addStretch(1)

        # Анимация многоточия: экран не выглядит «зависшим».
        self._timer = QTimer(self)
        self._timer.setInterval(320)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self) -> None:
        self._frame = (self._frame + 1) % len(_DOTS)
        self.title.setText(f"ЗАГРУЗКА{_DOTS[self._frame]}")

    def set_hint(self, text: str) -> None:
        """Подпись под надписью загрузки (например, адрес)."""
        self.hint.setText(text)

    def set_title(self, text: str) -> None:
        self.title.setText(text)

    def stop_animation(self) -> None:
        self._timer.stop()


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


def splash_pixmap(width: int = 640, height: int = 470, version: str = "") -> QPixmap:
    """Собрать сплэш: тёмный фон в сетку, арт, название, версия и подпись."""
    canvas = QPixmap(width, height)
    canvas.fill(QColor(BG))

    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Сетка в стиле терминала.
    painter.setPen(QPen(QColor(0, 255, 65, 14), 1))
    for x in range(0, width, 26):
        painter.drawLine(x, 0, x, height)
    for y in range(0, height, 26):
        painter.drawLine(0, y, width, y)

    # Рамка и акцентная линия снизу.
    painter.setPen(QPen(QColor(ACCENT_DIM), 1))
    painter.drawRect(1, 1, width - 2, height - 2)
    painter.setPen(QPen(QColor(ACCENT), 2))
    painter.drawLine(30, height - 34, width - 30, height - 34)

    art = art_pixmap(280)
    top = 30
    if art is not None:
        scaled = art.scaledToWidth(
            min(260, width - 80), Qt.TransformationMode.SmoothTransformation
        )
        painter.drawPixmap((width - scaled.width()) // 2, top, scaled)
        top += scaled.height() + 20
    else:
        top += 90

    painter.setPen(QColor(ACCENT))
    title_font = QFont("monospace", 21, QFont.Weight.Bold)
    title_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 4)
    painter.setFont(title_font)
    painter.drawText(0, top, width, 32, Qt.AlignmentFlag.AlignHCenter, "GHOST BROWSER")

    painter.setFont(QFont("monospace", 10))
    painter.setPen(QColor(TEXT_DIM))
    painter.drawText(
        0,
        top + 38,
        width,
        20,
        Qt.AlignmentFlag.AlignHCenter,
        "Tor  ·  приватность  ·  тёмная тема",
    )

    # Версия и статус pre-release — чтобы не было иллюзий о стабильности.
    if version:
        painter.setPen(QColor(WARN))
        painter.drawText(
            0, top + 62, width, 18,
            Qt.AlignmentFlag.AlignHCenter, f"версия {version}",
        )

    painter.setPen(QColor(ACCENT))
    painter.drawText(
        0,
        height - 26,
        width,
        18,
        Qt.AlignmentFlag.AlignHCenter,
        "ЗАГРУЗКА…",
    )

    painter.end()
    return canvas
