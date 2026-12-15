#!/usr/bin/env python3
"""Подготовить ресурсы Android из логопакета проекта.

Делает то, что нельзя получить копированием:

* нарезает ``ic_launcher.png`` под все плотности экрана (mipmap-*);
* кладёт уменьшенный арт в ``assets/watermark.png`` — его WebView отдаёт
  как картинку для водяного знака, не выходя в сеть.

Запуск:
    python scripts/make_android_icons.py
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ANDROID_RES = PROJECT_ROOT / "android" / "app" / "src" / "main" / "res"
ANDROID_ASSETS = PROJECT_ROOT / "android" / "app" / "src" / "main" / "assets"

#: Плотность экрана → размер иконки в пикселях.
MIPMAPS = {
    "mdpi": 48,
    "hdpi": 72,
    "xhdpi": 96,
    "xxhdpi": 144,
    "xxxhdpi": 192,
}

#: Арт для водяного знака: 480 px хватает для телефона, вес ~200 КБ.
WATERMARK_SOURCE = PROJECT_ROOT / "assets" / "icons" / "art-480.png"
WATERMARK_FALLBACK = PROJECT_ROOT / "assets" / "logo-art.png"


def main() -> int:
    logo = PROJECT_ROOT / "assets" / "logo.png"
    if not logo.exists():
        print(f"Нет логотипа: {logo}", file=sys.stderr)
        return 1

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])

    image = QImage(str(logo))
    if image.isNull():
        print(f"Не удалось прочитать {logo}", file=sys.stderr)
        return 1

    written: list[Path] = []
    for density, size in MIPMAPS.items():
        target_dir = ANDROID_RES / f"mipmap-{density}"
        target_dir.mkdir(parents=True, exist_ok=True)
        scaled = image.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        target = target_dir / "ic_launcher.png"
        if not scaled.save(str(target), "PNG"):
            print(f"Не удалось сохранить {target}", file=sys.stderr)
            return 1
        written.append(target)

    ANDROID_ASSETS.mkdir(parents=True, exist_ok=True)
    source = WATERMARK_SOURCE if WATERMARK_SOURCE.exists() else WATERMARK_FALLBACK
    if source.exists():
        watermark = ANDROID_ASSETS / "watermark.png"
        shutil.copyfile(source, watermark)
        written.append(watermark)
    else:
        print("Арт не найден — водяной знак останется без картинки", file=sys.stderr)

    for path in written:
        print(f"{path.relative_to(PROJECT_ROOT)}  {path.stat().st_size // 1024} КиБ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
