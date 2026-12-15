#!/usr/bin/env python3
"""Нарезать иконки приложения из ``assets/logo.png``.

Запуск (нужен PySide6):
    python scripts/make_icons.py

Результат: ``assets/icons/ghost-<размер>.png`` и ``assets/icon.ico``.
Скрипт идемпотентный — можно перезапускать после замены логотипа.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Qt без дисплея: конвертация картинок не требует графической сессии.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

SIZES = (512, 256, 128, 64, 48, 32, 16)

#: Ширины производных арта: 320 — водяной знак на страницах,
#: 640 — сплэш при запуске. Оригинал весит ~1 МБ, в страницы его вшивать нельзя.
ART_WIDTHS = (320, 480, 640)


def _scaled_from(image: QImage, width: int) -> QImage:
    """Уменьшить картинку до нужной ширины с сохранением пропорций."""
    return image.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)


def main() -> int:
    source = PROJECT_ROOT / "assets" / "logo.png"
    if not source.exists():
        print(f"Нет файла {source}", file=sys.stderr)
        return 1

    # QImage работает без QApplication, но QtWebEngine-импорты в проекте
    # ожидают созданного приложения — создаём, чтобы не было сюрпризов.
    app = QApplication.instance() or QApplication([])  # noqa: F841

    image = QImage(str(source))
    if image.isNull():
        print(f"Не удалось прочитать {source}", file=sys.stderr)
        return 1

    out_dir = PROJECT_ROOT / "assets" / "icons"
    out_dir.mkdir(parents=True, exist_ok=True)

    for size in SIZES:
        scaled = image.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        target = out_dir / f"ghost-{size}.png"
        if not scaled.save(str(target), "PNG"):
            print(f"Не удалось сохранить {target}", file=sys.stderr)
            return 1
        print(f"{target.relative_to(PROJECT_ROOT)}  {scaled.width()}x{scaled.height()}")

    # ICO собираем из самой крупной версии.
    biggest = QImage(str(out_dir / f"ghost-{max(SIZES)}.png"))
    ico_path = PROJECT_ROOT / "assets" / "icon.ico"
    if biggest.save(str(ico_path), "ICO"):
        print(f"{ico_path.relative_to(PROJECT_ROOT)}")

    # Производные арта: водяной знак и сплэш.
    art_source = PROJECT_ROOT / "assets" / "logo-art.png"
    if art_source.exists():
        art = QImage(str(art_source))
        if art.isNull():
            print(f"Не удалось прочитать {art_source}", file=sys.stderr)
        else:
            for width in ART_WIDTHS:
                scaled = _scaled_from(art, width)
                target = out_dir / f"art-{width}.png"
                if scaled.save(str(target), "PNG"):
                    print(
                        f"{target.relative_to(PROJECT_ROOT)}  "
                        f"{scaled.width()}x{scaled.height()}"
                    )
    else:
        print(f"Арт не найден: {art_source.name} (пропускаю)", file=sys.stderr)

    print(f"Готово. Исходник: {source.name} ({image.width()}x{image.height()})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
