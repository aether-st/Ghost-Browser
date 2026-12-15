#!/usr/bin/env python3
"""Отрисовать превью оформления в PNG (без гонки со временем).

Сплэш и экран загрузки живут доли секунды, поэтому снять их скриншотом
неудобно. Здесь они рендерятся напрямую: ``QPixmap`` сплэша и ``grab()``
виджета экрана загрузки.

Запуск:
    python scripts/render_previews.py [каталог]
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main() -> int:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else PROJECT_ROOT / "docs"
    out_dir.mkdir(parents=True, exist_ok=True)

    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])  # noqa: F841

    from ui.overlay import LoadingScreen, splash_pixmap

    results: list[Path] = []

    splash_path = out_dir / "preview-splash.png"
    if splash_pixmap(640, 470).save(str(splash_path), "PNG"):
        results.append(splash_path)

    loader = LoadingScreen(art_width=320)
    loader.resize(900, 620)
    loader.set_hint("duckduckgo.com")
    loader_path = out_dir / "preview-loading.png"
    if loader.grab().save(str(loader_path), "PNG"):
        results.append(loader_path)

    for path in results:
        print(f"{path.relative_to(PROJECT_ROOT)}")
    if not results:
        print("Ничего не сохранено", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
