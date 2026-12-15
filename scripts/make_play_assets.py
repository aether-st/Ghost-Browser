#!/usr/bin/env python3
"""Собрать графику для карточки Google Play.

Требования магазина:

* иконка — 512×512, PNG, до 1 МБ;
* feature graphic — 1024×500, PNG/JPEG;
* скриншоты — с реального устройства.

Иконка и feature graphic рисуются из ``assets/logo.png`` на фирменном тёмном
фоне, поэтому не содержат прозрачности (Play её не любит в иконке магазина).

Запуск:
    python scripts/make_play_assets.py
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

OUT_DIR = PROJECT_ROOT / "docs" / "play"
SHOTS_DIR = OUT_DIR / "screenshots"

BG = "#07070C"
PANEL = "#0F1018"
ACCENT = "#00FF41"
ACCENT_DIM = "#1F3A2A"
TEXT_DIM = "#5F8F70"
WARN = "#FFB000"


def make_icon(size: int = 512) -> Path:
    """Иконка магазина: логотип на тёмном фоне, без альфы."""
    from PySide6.QtCore import Qt, QRectF
    from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

    canvas = QPixmap(size, size)
    canvas.fill(QColor(BG))

    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Тонкая рамка в цвет акцента — фирменный признак.
    painter.setPen(QColor(ACCENT_DIM))
    painter.drawRect(1, 1, size - 2, size - 2)

    logo = QPixmap(str(PROJECT_ROOT / "assets" / "logo.png"))
    if not logo.isNull():
        target = int(size * 0.72)
        scaled = logo.scaled(
            target,
            target,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        painter.drawPixmap(
            (size - scaled.width()) // 2,
            (size - scaled.height()) // 2,
            scaled,
        )
    painter.end()

    # Приводим к RGB (без альфы): Play просит непрозрачную иконку.
    flat = QImage(canvas.size(), QImage.Format.Format_RGB32)
    flat.fill(QColor(BG))
    painter = QPainter(flat)
    painter.drawPixmap(0, 0, canvas)
    painter.end()

    target_path = OUT_DIR / "icon-512.png"
    flat.save(str(target_path), "PNG")
    return target_path


def make_feature(width: int = 1024, height: int = 500) -> Path:
    """Feature graphic: сетка, логотип, название и подпись."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap

    canvas = QPixmap(width, height)
    canvas.fill(QColor(BG))

    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    painter.setPen(QPen(QColor(0, 255, 65, 16), 1))
    for x in range(0, width, 32):
        painter.drawLine(x, 0, x, height)
    for y in range(0, height, 32):
        painter.drawLine(0, y, width, y)

    painter.setPen(QPen(QColor(ACCENT_DIM), 2))
    painter.drawRect(1, 1, width - 2, height - 2)

    logo = QPixmap(str(PROJECT_ROOT / "assets" / "logo.png"))
    left = 60
    if not logo.isNull():
        scaled = logo.scaledToHeight(300, Qt.TransformationMode.SmoothTransformation)
        painter.drawPixmap(left, (height - scaled.height()) // 2, scaled)
        left += scaled.width() + 48

    painter.setPen(QColor(ACCENT))
    font = QFont("monospace", 34, QFont.Weight.Bold)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 3)
    painter.setFont(font)
    painter.drawText(left, 190, "GHOST BROWSER")

    painter.setFont(QFont("monospace", 15))
    painter.setPen(QColor(TEXT_DIM))
    painter.drawText(left, 235, "Tor · приватность · тёмная тема")

    painter.setFont(QFont("monospace", 12))
    painter.setPen(QColor(WARN))
    painter.drawText(left, 275, "PRE-RELEASE 0.9.0")

    painter.end()
    target_path = OUT_DIR / "feature-1024x500.png"
    canvas.save(str(target_path), "PNG")
    return target_path


def copy_screenshots() -> list[Path]:
    """Скопировать скриншоты, снятые с эмулятора через adb."""
    candidates = [
        Path("/tmp/android_main.png"),
        Path("/tmp/android_page.png"),
        Path("/tmp/android_onboarding.png"),
    ]
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    copied: list[Path] = []
    for index, source in enumerate((p for p in candidates if p.exists()), start=1):
        target = SHOTS_DIR / f"screenshot-{index}.png"
        shutil.copyfile(source, target)
        copied.append(target)
    return copied


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])

    results = [make_icon(512), make_feature(1024, 500)]
    results.extend(copy_screenshots())

    for path in results:
        size_kb = path.stat().st_size // 1024
        print(f"{path.relative_to(PROJECT_ROOT)}  {size_kb} КиБ")
    if not SHOTS_DIR.exists() or not any(SHOTS_DIR.iterdir()):
        print(
            "Скриншоты не найдены: снимите их с устройства "
            "(adb exec-out screencap -p > /tmp/android_main.png)",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
